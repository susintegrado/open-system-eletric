from typing import List, Optional
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.deps import get_db_session
from src.auth import get_current_active_user
from src.models.database import AgentState

router = APIRouter(tags=["agents"])


@router.get("/agents")
async def list_agents(
    db: AsyncSession = Depends(get_db_session),
):
    result = await db.execute(select(AgentState))
    agents = result.scalars().all()
    return [
        {
            "agent_id": a.agent_id,
            "domain": a.domain,
            "status": a.status,
            "last_heartbeat": a.last_heartbeat.isoformat() if a.last_heartbeat else None,
            "last_run": a.last_run.isoformat() if a.last_run else None,
            "consecutive_failures": a.consecutive_failures,
        }
        for a in agents
    ]


@router.post("/agents/{agent_id}/heartbeat")
async def agent_heartbeat(
    agent_id: str,
    domain: str,
    status: str = "healthy",
    current_user = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db_session),
):
    agent = await db.get(AgentState, agent_id)
    if not agent:
        agent = AgentState(agent_id=agent_id, domain=domain)
        db.add(agent)

    agent.status = status
    agent.last_heartbeat = datetime.utcnow()
    await db.commit()

    return {"status": "ok"}