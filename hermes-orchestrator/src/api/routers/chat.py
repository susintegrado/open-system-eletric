from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
import json

from src.api.deps import get_db_session
from src.auth import get_current_active_user
from src.agents.hermes_agent import hermes_agent
from src.models.database import Forecast, RampEvent, Recommendation, GenerationObservation, DataSourceFile

router = APIRouter(tags=["chat"])


async def _load_hermes_snapshot(
    db: AsyncSession,
    requested_subsystem: str,
    horizon: str,
) -> dict:
    """Read a compact factual snapshot for the deterministic Hermes assistant."""
    source_subsystem = "NE"

    # Get first page for metadata
    from src.api.routers.observations import get_generation_observations
    
    first_page = await get_generation_observations(
        subsystem=source_subsystem,
        technology="Eólica",
        start=None,
        end=None,
        limit=1,
        offset=0,
        db=db,
    )
    total = first_page["page"]["total"]
    
    last_page = await get_generation_observations(
        subsystem=source_subsystem,
        technology="Eólica",
        start=None,
        end=None,
        limit=1,
        offset=max(total - 1, 0),
        db=db,
    )
    latest = last_page["data"][0] if last_page["data"] else None

    forecast_count = int(
        (await db.execute(select(func.count()).select_from(Forecast).where(Forecast.subsystem == source_subsystem))).scalar_one()
    )
    ramp_count = int(
        (await db.execute(select(func.count()).select_from(RampEvent).where(RampEvent.subsystem == source_subsystem))).scalar_one()
    )
    pending_count = int(
        (await db.execute(
            select(func.count()).select_from(Recommendation).where(Recommendation.status == "pending")
        )).scalar_one()
    )
    quality = first_page["quality"]
    
    return {
        "requested_subsystem": requested_subsystem,
        "available_subsystem": source_subsystem,
        "horizon": horizon,
        "observation_count": total,
        "complete_count": quality["complete_observations"],
        "incomplete_count": quality["incomplete_observations"],
        "missing_components": quality["missing_components"],
        "negative_components": quality["negative_components"],
        "first_timestamp": quality["first_timestamp"],
        "last_timestamp": quality["last_timestamp"],
        "latest_timestamp": latest["source_timestamp"] if latest else None,
        "latest_value_mwmed": latest["value_mwmed"] if latest else None,
        "latest_quality_status": latest["quality_status"] if latest else None,
        "source_time_basis": first_page["series"]["source_time_basis"],
        "forecast_count": forecast_count,
        "ramp_event_count": ramp_count,
        "pending_recommendation_count": pending_count,
    }


class ChatMessageRequest(BaseModel):
    role: str
    content: str
    timestamp: Optional[str] = None
    metadata: Optional[dict] = None


class ChatRequest(BaseModel):
    messages: List[ChatMessageRequest]
    context: Optional[dict] = None
    stream: bool = True


from pydantic import BaseModel

@router.post("/chat/stream")
async def chat_stream(
    request: ChatRequest,
    db: AsyncSession = Depends(get_db_session),
):
    """Stream chat response from Hermes agent via SSE."""
    from fastapi.responses import StreamingResponse
    import json
    import asyncio
    
    async def generate():
        context = request.context or {}
        subsystem = str(context.get("subsystem", "NE"))
        horizon = str(context.get("horizon", "1h"))
        view = str(context.get("view", "HERMES"))

        snapshot = await _load_hermes_snapshot(db, subsystem, horizon)
        user_msg = request.messages[-1].content if request.messages else ""

        # Real LLM (HermesAgent) com snapshot factual como contexto.
        llm_context = {
            "subsystem": subsystem,
            "horizon": horizon,
            "view": view,
            "generation_data": json.dumps(
                {
                    "observations": snapshot["observation_count"],
                    "last_timestamp": snapshot["latest_timestamp"],
                    "last_value_mwmed": snapshot["latest_value_mwmed"],
                    "complete": snapshot["complete_count"],
                    "incomplete": snapshot["incomplete_count"],
                    "missing_components": snapshot["missing_components"],
                    "negative_components": snapshot["negative_components"],
                    "source_time_basis": snapshot["source_time_basis"],
                },
                ensure_ascii=False,
            ),
        }

        stream_gen = await hermes_agent.process_message(
            user_msg,
            context=llm_context,
            stream=True,
        )

        async for chunk in stream_gen:
            yield f"data: {json.dumps({'content': chunk, 'done': False})}\n\n"

        context_data = {
            "series": {
                "subsystem": snapshot["available_subsystem"],
                "observations": snapshot["observation_count"],
                "complete": snapshot["complete_count"],
                "incomplete": snapshot["incomplete_count"],
                "last_timestamp": snapshot["last_timestamp"],
                "last_value_mwmed": snapshot["latest_value_mwmed"],
                "source_time_basis": snapshot["source_time_basis"],
            },
            "forecast_count": snapshot["forecast_count"],
            "ramp_event_count": snapshot["ramp_event_count"],
            "pending_recommendation_count": snapshot["pending_recommendation_count"],
            "view": view,
        }

        yield f"data: {json.dumps({'content': '', 'done': True, 'metadata': context_data})}\n\n"
    
    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/chat/message")
async def chat_message(
    request: ChatRequest,
    db: AsyncSession = Depends(get_db_session),
):
    """Non-streaming fallback using the real HermesAgent (LLM + tools)."""
    context = request.context or {}
    subsystem = str(context.get("subsystem", "NE"))
    horizon = str(context.get("horizon", "1h"))
    snapshot = await _load_hermes_snapshot(db, subsystem, horizon)
    user_message = request.messages[-1].content if request.messages else ""

    # Use real HermesAgent (LLM + tools) instead of deterministic builder
    llm_context = {
        "subsystem": subsystem,
        "horizon": horizon,
        "generation_data": json.dumps(
            {
                "observations": snapshot["observation_count"],
                "last_timestamp": snapshot["latest_timestamp"],
                "last_value_mwmed": snapshot["latest_value_mwmed"],
                "complete": snapshot["complete_count"],
                "incomplete": snapshot["incomplete_count"],
                "missing_components": snapshot["missing_components"],
                "negative_components": snapshot["negative_components"],
                "source_time_basis": snapshot["source_time_basis"],
            },
            ensure_ascii=False,
        ),
    }

    response = await hermes_agent.process_message(
        user_message,
        context=llm_context,
        stream=False,
    )

    return {
        "response": response,
        "context": {
            "subsystem": subsystem,
            "horizon": horizon,
            "generation": {
                "observations": snapshot["observation_count"],
                "last_timestamp": snapshot["last_timestamp"],
                "last_value_mwmed": snapshot["latest_value_mwmed"],
                "forecasts": snapshot["forecast_count"],
                "ramp_events": snapshot["ramp_event_count"],
            },
        },
    }