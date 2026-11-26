"""
Hermes Orchestrator - MCP Server
Model Context Protocol server exposing tools and resources.
"""
from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import (
    Tool, Resource, TextContent,
    ListToolsResult, CallToolResult,
    ListResourcesResult, ReadResourceResult
)
from typing import Any, Dict, List
import json

from src.config import settings
from src.orchestrator.job_queue import job_queue
from src.database import get_session
from src.models.database import Job, Forecast, RampEvent, Recommendation, GridBottleneck, AgentState
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession


# ========== Tool Handlers ==========

async def list_tools() -> ListToolsResult:
    """List available MCP tools."""
    return ListToolsResult(
        tools=[
            Tool(
                name="get_forecast",
                description="Get ramp forecast for subsystem/horizon",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "subsystem": {"type": "string", "description": "Subsystem (SE, CO, NE, S, N)"},
                        "horizon_minutes": {"type": "integer", "description": "Forecast horizon in minutes"},
                        "model": {"type": "string", "description": "Model name (optional)"},
                        "limit": {"type": "integer", "default": 100},
                    },
                    "required": ["subsystem", "horizon_minutes"],
                },
            ),
            Tool(
                name="get_recommendations",
                description="Get dispatch recommendations for a ramp event",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "ramp_event_id": {"type": "string", "description": "Ramp event ID"},
                        "asset_id": {"type": "string", "description": "Filter by asset (optional)"},
                        "limit": {"type": "integer", "default": 50},
                    },
                    "required": ["ramp_event_id"],
                },
            ),
            Tool(
                name="get_grid_status",
                description="Get grid safety status (N-1, bottlenecks)",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "subsystem": {"type": "string", "description": "Subsystem filter (optional)"},
                        "scenario": {"type": "string", "description": "Scenario (P50 or P90)", "default": "P50"},
                        "limit": {"type": "integer", "default": 100},
                    },
                },
            ),
            Tool(
                name="get_pipeline_health",
                description="Get pipeline stage health status",
                inputSchema={"type": "object", "properties": {}},
            ),
            Tool(
                name="trigger_job",
                description="Trigger an orchestrator job",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "domain": {"type": "string", "description": "Domain (data_sourcing, preprocessing, forecasting, etc.)"},
                        "agent": {"type": "string", "description": "Agent name"},
                        "action": {"type": "string", "description": "Action to perform"},
                        "payload": {"type": "object", "description": "Job parameters"},
                        "priority": {"type": "integer", "default": 5},
                        "depends_on": {"type": "array", "items": {"type": "string"}},
                        "max_retries": {"type": "integer", "default": 3},
                        "timeout_sec": {"type": "integer", "default": 300},
                    },
                    "required": ["domain", "agent", "action", "payload"],
                },
            ),
            Tool(
                name="get_job_status",
                description="Get job status by ID",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "job_id": {"type": "string", "description": "Job ID"},
                    },
                    "required": ["job_id"],
                },
            ),
            Tool(
                name="list_jobs",
                description="List jobs with filters",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "status": {"type": "string"},
                        "domain": {"type": "string"},
                        "agent": {"type": "string"},
                        "limit": {"type": "integer", "default": 100},
                    },
                },
            ),
            Tool(
                name="get_ramp_events",
                description="Query detected ramp events",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "subsystem": {"type": "string"},
                        "severity": {"type": "string"},
                        "limit": {"type": "integer", "default": 100},
                    },
                },
            ),
        ]
    )


async def call_tool(name: str, arguments: Dict[str, Any]) -> CallToolResult:
    """Execute an MCP tool."""
    
    if name == "get_forecast":
        result = await _get_forecast(arguments)
    elif name == "get_recommendations":
        result = await _get_recommendations(arguments)
    elif name == "get_grid_status":
        result = await _get_grid_status(arguments)
    elif name == "get_pipeline_health":
        result = await _get_pipeline_health(arguments)
    elif name == "trigger_job":
        result = await _trigger_job(arguments)
    elif name == "get_job_status":
        result = await _get_job_status(arguments)
    elif name == "list_jobs":
        result = await _list_jobs(arguments)
    elif name == "get_ramp_events":
        result = await _get_ramp_events(arguments)
    else:
        raise ValueError(f"Unknown tool: {name}")
    
    return CallToolResult(content=result)


async def _get_forecast(args: Dict[str, Any]) -> List[TextContent]:
    """Get ramp forecast for subsystem/horizon."""
    subsystem = args["subsystem"]
    horizon_minutes = args["horizon_minutes"]
    model = args.get("model")
    limit = args.get("limit", 100)

    async with get_session() as db:
        stmt = select(Forecast).where(
            Forecast.subsystem == subsystem,
            Forecast.horizon_minutes == horizon_minutes,
        ).order_by(Forecast.timestamp_utc.desc()).limit(limit)

        if model:
            stmt = stmt.where(Forecast.model == model)

        result = await db.execute(stmt)
        forecasts = result.scalars().all()

    data = [
        {
            "id": f.id,
            "timestamp_utc": f.timestamp_utc.isoformat(),
            "asset_id": f.asset_id,
            "subsystem": f.subsystem,
            "asset_type": f.asset_type,
            "model": f.model,
            "horizon_minutes": f.horizon_minutes,
            "p10": f.p10,
            "p50": f.p50,
            "p90": f.p90,
            "ramp_probability": f.ramp_probability,
        }
        for f in forecasts
    ]

    return [TextContent(type="text", text=json.dumps(data, indent=2))]


async def _get_recommendations(args: Dict[str, Any]) -> List[TextContent]:
    """Get dispatch recommendations for a ramp event."""
    ramp_event_id = args["ramp_event_id"]
    asset_id = args.get("asset_id")
    limit = args.get("limit", 50)

    async with get_session() as db:
        stmt = select(Recommendation).where(
            Recommendation.ramp_event_id == ramp_event_id
        ).order_by(Recommendation.created_at.desc()).limit(limit)

        if asset_id:
            stmt = stmt.where(Recommendation.asset_id == asset_id)

        result = await db.execute(stmt)
        recs = result.scalars().all()

    data = [
        {
            "id": r.id,
            "ramp_event_id": r.ramp_event_id,
            "asset_id": r.asset_id,
            "action": r.action,
            "mw": r.mw,
            "response_time_min": r.response_time_min,
            "cost_estimate": r.cost_estimate,
            "confidence": r.confidence,
            "solver_status": r.status,
        }
        for r in recs
    ]

    return [TextContent(type="text", text=json.dumps(data, indent=2))]


async def _get_grid_status(args: Dict[str, Any]) -> List[TextContent]:
    """Get grid safety status (N-1, bottlenecks)."""
    subsystem = args.get("subsystem")
    scenario = args.get("scenario", "P50")
    limit = args.get("limit", 100)

    async with get_session() as db:
        stmt = select(GridBottleneck).where(
            GridBottleneck.scenario == scenario
        ).order_by(GridBottleneck.created_at.desc()).limit(limit)

        if subsystem:
            stmt = stmt.where(GridBottleneck.subsystem == subsystem)

        result = await db.execute(stmt)
        bottlenecks = result.scalars().all()

    data = [
        {
            "id": b.id,
            "element_id": b.element_id,
            "element_type": b.element_type,
            "voltage_kv": b.voltage_kv,
            "loading_pct": b.loading_pct,
            "contingency_element": b.contingency_element,
            "severity": b.severity,
            "subsystem": b.subsystem,
            "forecast_timestamp": b.forecast_timestamp.isoformat(),
            "scenario": b.scenario,
        }
        for b in bottlenecks
    ]

    return [TextContent(type="text", text=json.dumps(data, indent=2))]


async def _get_pipeline_health(args: Dict[str, Any]) -> List[TextContent]:
    """Get pipeline stage health status."""
    async with get_session() as db:
        # Agent states
        result = await db.execute(select(AgentState))
        agents = result.scalars().all()

        # Job counts by status
        from sqlalchemy import func
        status_counts = {}
        for status_val in ["pending", "running", "done", "failed", "dead"]:
            count_result = await db.execute(
                select(func.count(Job.id)).where(Job.status == status_val)
            )
            status_counts[status_val] = count_result.scalar() or 0

        # Recent job duration metrics
        recent_jobs = await db.execute(
            select(Job).where(Job.status == "done").order_by(Job.completed_at.desc()).limit(100)
        )
        completed_jobs = recent_jobs.scalars().all()

    data = {
        "agents": [
            {
                "agent_id": a.agent_id,
                "domain": a.domain,
                "status": a.status,
                "last_heartbeat": a.last_heartbeat.isoformat() if a.last_heartbeat else None,
                "last_run": a.last_run.isoformat() if a.last_run else None,
                "consecutive_failures": a.consecutive_failures,
            }
            for a in agents
        ],
        "jobs_by_status": status_counts,
        "recent_jobs": [
            {
                "id": j.id,
                "domain": j.domain,
                "agent": j.agent,
                "action": j.action,
                "duration_sec": (j.completed_at - j.started_at).total_seconds() if j.completed_at and j.started_at else None,
            }
            for j in completed_jobs
        ],
    }

    return [TextContent(type="text", text=json.dumps(data, indent=2))]


async def _trigger_job(args: Dict[str, Any]) -> List[TextContent]:
    """Trigger an orchestrator job."""
    job_id = await job_queue.enqueue(
        domain=args["domain"],
        agent=args["agent"],
        action=args["action"],
        payload=args["payload"],
        priority=args.get("priority", 5),
        depends_on=args.get("depends_on"),
        max_retries=args.get("max_retries", 3),
        timeout_sec=args.get("timeout_sec", 300),
    )

    data = {"job_id": job_id, "status": "pending"}
    return [TextContent(type="text", text=json.dumps(data, indent=2))]


async def _get_job_status(args: Dict[str, Any]) -> List[TextContent]:
    """Get job status by ID."""
    job_id = args["job_id"]
    job = await job_queue.get_job(job_id)

    if not job:
        return [TextContent(type="text", text=json.dumps({"error": "Job not found"}, indent=2))]

    data = {
        "id": job.id,
        "domain": job.domain,
        "agent": job.agent,
        "action": job.action,
        "status": job.status,
        "priority": job.priority,
        "result": job.result,
        "error": job.error,
        "retry_count": job.retry_count,
        "created_at": job.created_at.isoformat() if job.created_at else None,
        "started_at": job.started_at.isoformat() if job.started_at else None,
        "completed_at": job.completed_at.isoformat() if job.completed_at else None,
    }

    return [TextContent(type="text", text=json.dumps(data, indent=2))]


async def _list_jobs(args: Dict[str, Any]) -> List[TextContent]:
    """List jobs with filters."""
    status = args.get("status")
    domain = args.get("domain")
    agent = args.get("agent")
    limit = args.get("limit", 100)

    jobs = await job_queue.list_jobs(status=status, domain=domain, agent=agent, limit=limit)

    data = [
        {
            "id": j.id,
            "domain": j.domain,
            "agent": j.agent,
            "action": j.action,
            "status": j.status,
            "priority": j.priority,
            "created_at": j.created_at.isoformat() if j.created_at else None,
        }
        for j in jobs
    ]

    return [TextContent(type="text", text=json.dumps(data, indent=2))]


async def _get_ramp_events(args: Dict[str, Any]) -> List[TextContent]:
    """Query detected ramp events."""
    subsystem = args.get("subsystem")
    severity = args.get("severity")
    limit = args.get("limit", 100)

    async with get_session() as db:
        stmt = select(RampEvent).order_by(RampEvent.start_time_utc.desc()).limit(limit)

        if subsystem:
            stmt = stmt.where(RampEvent.subsystem == subsystem)
        if severity:
            stmt = stmt.where(RampEvent.severity == severity)

        result = await db.execute(stmt)
        events = result.scalars().all()

    data = [
        {
            "id": e.id,
            "event_id": e.event_id,
            "subsystem": e.subsystem,
            "asset_id": e.asset_id,
            "start_time_utc": e.start_time_utc.isoformat(),
            "end_time_utc": e.end_time_utc.isoformat(),
            "ramp_mw": e.ramp_mw,
            "ramp_rate_mw_min": e.ramp_rate_mw_min,
            "direction": e.direction,
            "severity": e.severity,
            "detected_by": e.detected_by,
        }
        for e in events
    ]

    return [TextContent(type="text", text=json.dumps(data, indent=2))]


# ========== Resource Handlers ==========

async def list_resources() -> ListResourcesResult:
    """List available MCP resources."""
    return ListResourcesResult(
        resources=[
            Resource(
                uri="hermes://config",
                name="Hermes Configuration",
                description="Current Hermes Orchestrator configuration",
                mimeType="application/json",
            ),
            Resource(
                uri="hermes://jobs/schema",
                name="Job Schema",
                description="Job queue schema definition",
                mimeType="application/json",
            ),
        ]
    )


async def read_resource(uri: str) -> ReadResourceResult:
    """Read an MCP resource."""
    if uri == "hermes://config":
        content = json.dumps({
            "database_url": settings.DATABASE_URL,
            "max_concurrent_inference": settings.MAX_CONCURRENT_INFERENCE,
            "model_registry_path": str(settings.MODEL_REGISTRY_PATH),
            "scheduler_timezone": settings.SCHEDULER_TIMEZONE,
            "rate_limits": {
                "ons": settings.ONS_RATE_LIMIT,
                "cds": settings.CDS_RATE_LIMIT,
                "nsrdb": settings.NSRDB_RATE_LIMIT,
            },
        }, indent=2)
        return ReadResourceResult(contents=[TextContent(type="text", text=content)])

    elif uri == "hermes://jobs/schema":
        content = json.dumps({
            "job": {
                "id": "string (ULID)",
                "domain": "string",
                "agent": "string",
                "action": "string",
                "payload": "object",
                "result": "object (optional)",
                "error": "string (optional)",
                "status": "string (pending|running|done|failed|dead)",
                "priority": "integer (1-10)",
                "depends_on": "array of job IDs",
                "retry_count": "integer",
                "max_retries": "integer",
                "timeout_sec": "integer",
                "scheduled_at": "datetime (optional)",
                "created_at": "datetime",
                "started_at": "datetime (optional)",
                "completed_at": "datetime (optional)",
            }
        }, indent=2)
        return ReadResourceResult(contents=[TextContent(type="text", text=content)])

    else:
        raise ValueError(f"Unknown resource: {uri}")


# ========== Create MCP Server ==========

mcp_server = Server(
    "hermes-orchestrator",
    on_list_tools=list_tools,
    on_call_tool=call_tool,
    on_list_resources=list_resources,
    on_read_resource=read_resource,
)


# HTTP app for MCP over HTTP+SSE
def create_http_app():
    """Create FastAPI app for MCP HTTP transport."""
    return mcp_server.streamable_http_app(
        streamable_http_path="/mcp",
        stateless_http=True,
    )


# Export http_app property for main.py
http_app = create_http_app()


async def run_stdio():
    """Run MCP server over stdio (for local development)."""
    async with stdio_server() as (read_stream, write_stream):
        await mcp_server.run(
            read_stream,
            write_stream,
            mcp_server.create_initialization_options(),
        )


if __name__ == "__main__":
    import asyncio
    asyncio.run(run_stdio())