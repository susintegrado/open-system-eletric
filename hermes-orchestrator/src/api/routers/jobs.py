from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from src.auth import get_current_active_user
from src.api.deps import get_db_session
from src.models.database import Job
from src.orchestrator.job_queue import job_queue

router = APIRouter(tags=["jobs"])


@router.post("/jobs", status_code=201)
async def create_job(
    domain: str = Query(...),
    agent: str = Query(...),
    action: str = Query(...),
    payload: dict = Body(...),
    priority: int = Query(5),
    depends_on: Optional[List[str]] = Query(None),
    scheduled_at: Optional[str] = Query(None),
    max_retries: int = Query(3),
    timeout_sec: int = Query(300),
    current_user = Depends(get_current_active_user),
):
    """Enqueue a new job. Requires authentication."""
    scheduled = None
    if scheduled_at:
        scheduled = datetime.fromisoformat(scheduled_at)

    job_id = await job_queue.enqueue(
        domain=domain,
        agent=agent,
        action=action,
        payload=payload,
        priority=priority,
        depends_on=depends_on,
        scheduled_at=scheduled,
        max_retries=max_retries,
        timeout_sec=timeout_sec,
    )
    return {"job_id": job_id, "status": "pending"}


@router.get("/jobs/{job_id}")
async def get_job(
    job_id: str,
    current_user = Depends(get_current_active_user),
):
    job = await job_queue.get_job(job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    return {
        "id": job.id,
        "domain": job.domain,
        "agent": job.agent,
        "action": job.action,
        "status": job.status,
        "payload": job.payload,
        "result": job.result,
        "error": job.error,
        "retry_count": job.retry_count,
        "created_at": job.created_at.isoformat() if job.created_at else None,
        "started_at": job.started_at.isoformat() if job.started_at else None,
        "completed_at": job.completed_at.isoformat() if job.completed_at else None,
    }


@router.get("/jobs")
async def list_jobs(
    status: str = None,
    domain: str = None,
    agent: str = None,
    limit: int = 100,
    offset: int = 0,
    current_user = Depends(get_current_active_user),
):
    jobs = await job_queue.list_jobs(
        status=status,
        domain=domain,
        agent=agent,
        limit=limit,
    )
    return [
        {
            "id": j.id,
            "domain": j.domain,
            "agent": j.agent,
            "action": j.action,
            "status": j.status,
            "created_at": j.created_at.isoformat() if j.created_at else None,
        }
        for j in jobs
    ]


@router.get("/queue/stats")
async def queue_stats(
    current_user = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Get queue statistics."""
    status_counts = {}
    for status_val in ["pending", "running", "done", "failed", "dead"]:
        count_result = await db.execute(
            select(func.count(Job.id)).where(Job.status == status_val)
        )
        status_counts[status_val] = count_result.scalar() or 0
    return {
        "jobs_by_status": status_counts,
        "workers": job_queue.max_concurrent,
    }
