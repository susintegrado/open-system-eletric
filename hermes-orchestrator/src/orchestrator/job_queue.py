"""
Hermes Orchestrator - Job Queue Service
Async priority queue with dependencies, retries, and scheduling.
"""
import asyncio
import time
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Callable, Optional
from ulid import ULID

from src.config import settings
from src.database import get_session
from src.models.database import Job, Telemetry, AgentState
from sqlalchemy import select, update, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession

from src.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass
class JobContext:
    """Runtime context for job execution."""
    job: Job
    session: AsyncSession
    start_time: float = field(default_factory=time.time)


class JobQueue:
    """
    Async job queue with:
    - Priority-based ordering (1=critical .. 10=low)
    - Dependency resolution (DAG via depends_on)
    - Retry with exponential backoff
    - Concurrency control per domain/agent
    - Persistent SQLite storage via SQLAlchemy
    """

    def __init__(self, max_concurrent: int = 10):
        self.max_concurrent = max_concurrent
        self._running: dict[str, asyncio.Task] = {}
        self._domain_semaphores: dict[str, asyncio.Semaphore] = defaultdict(
            lambda: asyncio.Semaphore(3)
        )
        self._agent_semaphores: dict[str, asyncio.Semaphore] = defaultdict(
            lambda: asyncio.Semaphore(1)
        )
        self._handlers: dict[tuple[str, str], Callable] = {}  # (domain, agent) -> handler
        self._shutdown = False
        self._worker_task: Optional[asyncio.Task] = None

    def register_handler(self, domain: str, agent: str, handler: Callable):
        """Register an async handler for a domain/agent combination."""
        self._handlers[(domain, agent)] = handler
        logger.info("handler_registered", domain=domain, agent=agent)

    async def enqueue(
        self,
        domain: str,
        agent: str,
        action: str,
        payload: dict,
        priority: int = 5,
        depends_on: Optional[list[str]] = None,
        max_retries: int = 3,
        timeout_sec: int = 300,
        scheduled_at: Optional[datetime] = None,
    ) -> str:
        """Add a job to the queue. Returns job ID."""
        job_id = str(ULID())
        job = Job(
            id=job_id,
            domain=domain,
            agent=agent,
            action=action,
            payload=payload,
            priority=priority,
            depends_on=depends_on or [],
            max_retries=max_retries,
            timeout_sec=timeout_sec,
            scheduled_at=scheduled_at,
            status="pending",
        )

        async with get_session() as session:
            session.add(job)
            await session.commit()

        logger.info("job_enqueued", job_id=job_id, domain=domain, agent=agent, action=action)
        return job_id

    async def get_job(self, job_id: str) -> Optional[Job]:
        """Get job by ID."""
        async with get_session() as session:
            result = await session.execute(select(Job).where(Job.id == job_id))
            return result.scalar_one_or_none()

    async def list_jobs(
        self,
        status: Optional[str] = None,
        domain: Optional[str] = None,
        agent: Optional[str] = None,
        limit: int = 100,
    ) -> list[Job]:
        """List jobs with optional filters."""
        async with get_session() as session:
            query = select(Job).order_by(Job.priority, Job.created_at)
            if status:
                query = query.where(Job.status == status)
            if domain:
                query = query.where(Job.domain == domain)
            if agent:
                query = query.where(Job.agent == agent)
            query = query.limit(limit)
            result = await session.execute(query)
            return list(result.scalars().all())

    async def start(self):
        """Start the worker loop."""
        if self._worker_task is not None:
            return
        self._shutdown = False
        self._worker_task = asyncio.create_task(self._worker_loop())
        logger.info("job_queue_started")

    async def stop(self, timeout: float = 30.0):
        """Stop the worker loop gracefully."""
        self._shutdown = True
        if self._worker_task:
            try:
                await asyncio.wait_for(self._worker_task, timeout=timeout)
            except asyncio.TimeoutError:
                self._worker_task.cancel()
                try:
                    await self._worker_task
                except asyncio.CancelledError:
                    pass
            self._worker_task = None
        # Wait for running jobs to complete
        if self._running:
            await asyncio.gather(*self._running.values(), return_exceptions=True)
        logger.info("job_queue_stopped")

    async def _worker_loop(self):
        """Main worker loop - polls for pending jobs and executes them."""
        while not self._shutdown:
            try:
                await self._process_pending()
            except Exception as e:
                logger.error("worker_loop_error", error=str(e))
            await asyncio.sleep(1)  # Poll interval

    async def _process_pending(self):
        """Find and execute ready jobs."""
        import sys
        print(f"DEBUG _process_pending: self._handlers id={id(self._handlers)}, keys={list(self._handlers.keys())}", flush=True)
        async with get_session() as session:
            # Find pending jobs that are scheduled and have dependencies met
            query = select(Job).where(
                and_(
                    Job.status == "pending",
                    or_(
                        Job.scheduled_at.is_(None),
                        Job.scheduled_at <= datetime.utcnow(),
                    ),
                )
            ).order_by(Job.priority, Job.created_at)

            result = await session.execute(query)
            pending_jobs = list(result.scalars().all())

        for job in pending_jobs:
            if self._shutdown:
                break
            if len(self._running) >= self.max_concurrent:
                break
            if job.id in self._running:
                continue

            # Check dependencies
            if not await self._dependencies_met(job):
                continue

            # Check domain/agent concurrency limits
            domain_sem = self._domain_semaphores[job.domain]
            agent_sem = self._agent_semaphores[f"{job.domain}.{job.agent}"]

            if domain_sem.locked() or agent_sem.locked():
                continue

            # Execute job
            task = asyncio.create_task(self._execute_job(job))
            self._running[job.id] = task
            task.add_done_callback(lambda t, jid=job.id: self._running.pop(jid, None))

    async def _dependencies_met(self, job: Job) -> bool:
        """Check if all job dependencies are completed successfully."""
        if not job.depends_on:
            return True

        async with get_session() as session:
            for dep_id in job.depends_on:
                result = await session.execute(
                    select(Job.status).where(Job.id == dep_id)
                )
                dep_status = result.scalar_one_or_none()
                if dep_status != "done":
                    return False
        return True

    async def _execute_job(self, job: Job):
        """Execute a single job with retries and telemetry."""
        import sys
        print(f"DEBUG _execute_job START: job.id={job.id}, job.domain={repr(job.domain)}, job.agent={repr(job.agent)}", flush=True)
        print(f"DEBUG _execute_job: self._handlers id={id(self._handlers)}, keys={list(self._handlers.keys())}", flush=True)
        handler = self._handlers.get((job.domain, job.agent))
        print(f"DEBUG _execute_job: handler lookup key=({repr(job.domain)}, {repr(job.agent)}), found={handler is not None}", flush=True)
        if not handler:
            print(f"DEBUG _execute_job: NO HANDLER FOUND, failing job", flush=True)
            await self._fail_job(job, f"No handler for {job.domain}.{job.agent}")
            return

        domain_sem = self._domain_semaphores[job.domain]
        agent_sem = self._agent_semaphores[f"{job.domain}.{job.agent}"]

        async with domain_sem, agent_sem:
            for attempt in range(job.max_retries + 1):
                if self._shutdown:
                    break

                async with get_session() as session:
                    # Update job status to running
                    await session.execute(
                        update(Job)
                        .where(Job.id == job.id)
                        .values(status="running", started_at=datetime.utcnow(), retry_count=attempt)
                    )
                    await session.commit()

                    # Refresh job
                    result = await session.execute(select(Job).where(Job.id == job.id))
                    job = result.scalar_one()

                ctx = JobContext(job=job, session=None, start_time=time.time())

                try:
                    # Execute handler with timeout
                    import sys
                    print(f"DEBUG _execute_job CALLING HANDLER: job.id={job.id}, job.payload={job.payload}, job.payload_type={type(job.payload)}", flush=True)
                    result = await asyncio.wait_for(
                        handler(ctx, job.payload),
                        timeout=job.timeout_sec,
                    )

                    # Success
                    async with get_session() as session:
                        await session.execute(
                            update(Job)
                            .where(Job.id == job.id)
                            .values(
                                status="done",
                                result=result,
                                completed_at=datetime.utcnow(),
                            )
                        )
                        # Record telemetry
                        latency_ms = (time.time() - ctx.start_time) * 1000
                        session.add(Telemetry(
                            job_id=job.id,
                            metric="latency_ms",
                            value=latency_ms,
                            tags={"domain": job.domain, "agent": job.agent, "action": job.action},
                        ))
                        await session.commit()

                    # Update agent state
                    await self._update_agent_state(job.domain, job.agent, "healthy")
                    logger.info("job_completed", job_id=job.id, latency_ms=latency_ms)
                    return

                except asyncio.TimeoutError:
                    error_msg = f"Job timeout after {job.timeout_sec}s"
                    logger.warning("job_timeout", job_id=job.id, attempt=attempt + 1)
                    await self._record_failure(job, error_msg, attempt)

                except Exception as e:
                    error_msg = f"{type(e).__name__}: {str(e)}"
                    logger.error("job_failed", job_id=job.id, error=error_msg, attempt=attempt + 1)
                    await self._record_failure(job, error_msg, attempt)

            # All retries exhausted
            await self._fail_job(job, f"Max retries ({job.max_retries}) exceeded")

    async def _record_failure(self, job: Job, error: str, attempt: int):
        """Record a failed attempt."""
        async with get_session() as session:
            await session.execute(
                update(Job)
                .where(Job.id == job.id)
                .values(error=error, retry_count=attempt + 1)
            )
            session.add(Telemetry(
                job_id=job.id,
                metric="error",
                value=1,
                tags={"domain": job.domain, "agent": job.agent, "error": error},
            ))
            await session.commit()

        # Exponential backoff before retry
        if attempt < job.max_retries:
            backoff = min(2 ** attempt * 5, 60)  # Max 60s
            await asyncio.sleep(backoff)

    async def _fail_job(self, job: Job, error: str):
        """Mark job as failed/dead."""
        status = "dead" if job.retry_count >= job.max_retries else "failed"
        async with get_session() as session:
            await session.execute(
                update(Job)
                .where(Job.id == job.id)
                .values(status=status, error=error, completed_at=datetime.utcnow())
            )
            await session.commit()
        await self._update_agent_state(job.domain, job.agent, "degraded")
        logger.error("job_failed_final", job_id=job.id, status=status, error=error)

    async def _update_agent_state(self, domain: str, agent: str, status: str):
        """Update agent health state."""
        agent_id = f"{domain}.{agent}"
        async with get_session() as session:
            result = await session.execute(
                select(AgentState).where(AgentState.agent_id == agent_id)
            )
            state = result.scalar_one_or_none()

            if state:
                state.status = status
                state.last_heartbeat = datetime.utcnow()
                state.last_run = datetime.utcnow()
                if status != "healthy":
                    state.consecutive_failures += 1
                else:
                    state.consecutive_failures = 0
            else:
                state = AgentState(
                    agent_id=agent_id,
                    domain=domain,
                    status=status,
                    last_heartbeat=datetime.utcnow(),
                    last_run=datetime.utcnow(),
                )
                session.add(state)
            await session.commit()


# Global job queue instance
job_queue = JobQueue()