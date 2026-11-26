"""
Hermes Orchestrator - WebSocket Telemetry Endpoint (Fase 5)
Real-time push for frontend telemetry updates.
"""

import asyncio
import json
from datetime import datetime
from typing import Dict, List, Optional, Set
import structlog

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends, Query
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from src.config import settings
from src.database import get_session
from src.models.database import (
    GenerationObservation, Forecast, RampEvent, Recommendation,
    GridBottleneck, DataSourceFile
)
from src.orchestrator.pipeline_scheduler import pipeline_scheduler

logger = structlog.get_logger(__name__)

router = APIRouter()


class TelemetryWebSocketManager:
    """Manages WebSocket connections for real-time telemetry push."""

    def __init__(self):
        self.active_connections: Dict[str, Set[WebSocket]] = {}
        self.client_info: Dict[WebSocket, Dict] = {}

    async def connect(self, websocket: WebSocket, client_id: str, subscriptions: List[str]):
        await websocket.accept()
        if client_id not in self.active_connections:
            self.active_connections[client_id] = set()
        self.active_connections[client_id].add(websocket)
        self.client_info[websocket] = {
            "client_id": client_id,
            "subscriptions": set(subscriptions),
            "connected_at": datetime.utcnow(),
        }
        logger.info("ws_connected", client_id=client_id, subscriptions=subscriptions)

    def disconnect(self, websocket: WebSocket):
        for client_id, connections in self.active_connections.items():
            if websocket in connections:
                connections.remove(websocket)
                if not connections:
                    del self.active_connections[client_id]
                break
        if websocket in self.client_info:
            client_id = self.client_info[websocket]["client_id"]
            logger.info("ws_disconnected", client_id=client_id)
            del self.client_info[websocket]

    async def broadcast(self, message: dict, subscription: str = None):
        """Broadcast message to all connected clients with matching subscription."""
        message_str = json.dumps(message)
        disconnected = []

        for client_id, connections in self.active_connections.items():
            for ws in connections:
                client_subs = self.client_info.get(ws, {}).get("subscriptions", set())
                if subscription is None or subscription in self.client_info[ws]["subscriptions"]:
                    try:
                        await ws.send_text(json.dumps(message))
                    except Exception:
                        disconnected.append((ws, client_id))

        for ws, client_id in disconnected:
            self.disconnect(ws)

    async def send_personal(self, message: dict, client_id: str):
        """Send message to specific client."""
        if client_id in self.active_connections:
            message_str = json.dumps(message)
            for ws in self.active_connections[client_id]:
                try:
                    await ws.send_text(json.dumps(message))
                except Exception:
                    pass


telemetry_manager = TelemetryWebSocketManager()


async def get_telemetry_snapshot(db: AsyncSession) -> dict:
    """Get current telemetry snapshot for push updates."""
    # Latest generation observation
    latest_gen = await db.execute(
        select(GenerationObservation)
        .where(GenerationObservation.subsystem == "NE")
        .order_by(GenerationObservation.source_timestamp.desc())
        .limit(1)
    )
    latest_gen = latest_gen.scalars().first()

    # Active ramps
    active_ramps = await db.execute(
        select(RampEvent)
        .where(RampEvent.status.in_(["detected", "acknowledged"]))
        .order_by(RampEvent.start_time_utc.desc())
        .limit(5)
    )
    active_ramps = active_ramps.scalars().all()

    # Pipeline status
    pipeline_jobs = await pipeline_scheduler.scheduler.get_jobs()

    # System health
    health = {
        "status": "healthy",
        "timestamp": datetime.utcnow().isoformat(),
    }

    return {
        "timestamp": datetime.utcnow().isoformat(),
        "generation": {
            "latest_mwmed": latest_gen.value_mwmed if latest_gen else None,
            "latest_timestamp": latest_gen.source_timestamp.isoformat() if latest_gen else None,
            "quality_status": latest_gen.quality_status if latest_gen else None,
        },
        "active_ramps": [
            {
                "id": r.id,
                "type": r.event_type,
                "severity": r.severity,
                "ramp_mw": r.ramp_mw,
                "ramp_rate_mw_min": r.ramp_rate_mw_min,
                "start_time": r.start_time_utc.isoformat(),
            }
            for r in active_ramps
        ],
        "pipeline_jobs": [
            {
                "id": job.id,
                "name": job.name,
                "next_run": job.next_run_time.isoformat() if job.next_run_time else None,
            }
            for job in pipeline_scheduler.scheduler.get_jobs()
        ],
        "health": health,
    }


# Background task for periodic telemetry push
telemetry_task: Optional[asyncio.Task] = None


async def telemetry_push_task():
    """Background task to push telemetry updates every 30 seconds."""
    global telemetry_task
    while True:
        try:
            await asyncio.sleep(30)
            async with get_session() as db:
                snapshot = await get_telemetry_snapshot(db)

            message = {
                "type": "telemetry_update",
                "data": snapshot,
                "timestamp": datetime.utcnow().isoformat(),
            }
            await telemetry_ws_manager.broadcast(message, "telemetry")
        except asyncio.CancelledError:
            break
        except Exception as e:
            logger.error("telemetry_push_error", error=str(e))
            await asyncio.sleep(5)


def start_telemetry_push():
    """Start the background telemetry push task."""
    global telemetry_task
    if telemetry_task is None or telemetry_task.done():
        telemetry_task = asyncio.create_task(telemetry_push_task())
        logger.info("telemetry_push_task_started")


def stop_telemetry_push():
    """Stop the background telemetry push task."""
    global telemetry_task
    if telemetry_task and not telemetry_task.done():
        telemetry_task.cancel()
        logger.info("telemetry_push_task_stopped")


# WebSocket endpoint
@router.websocket("/ws/telemetry")
async def websocket_telemetry(
    websocket: WebSocket,
    client_id: str = Query(...),
    subscriptions: str = Query("all"),
):
    """WebSocket endpoint for real-time telemetry push."""
    subscriptions = subscriptions.split(",") if subscriptions != "all" else ["all"]
    await telemetry_manager.connect(websocket, client_id, subscriptions.split(","))

    try:
        # Send initial snapshot
        async with get_session() as db:
            snapshot = await get_telemetry_snapshot(db)
        await websocket.send_text(json.dumps({"type": "snapshot", "data": snapshot}))

        # Keep connection alive, handle ping/pong
        while True:
            try:
                data = await websocket.receive_text()
                msg = json.loads(data)
                if msg.get("type") == "ping":
                    await websocket.send_text(json.dumps({"type": "pong", "timestamp": datetime.utcnow().isoformat()}))
                elif msg.get("type") == "subscribe":
                    # Update subscriptions
                    if websocket in telemetry_manager.client_info:
                        telemetry_manager.client_info[websocket]["subscriptions"] = set(msg.get("subscriptions", []))
            except WebSocketDisconnect:
                break
            except json.JSONDecodeError:
                continue
    except WebSocketDisconnect:
        pass
    except Exception as e:
        logger.error("ws_error", client_id=client_id, error=str(e))
    finally:
        telemetry_manager.disconnect(websocket)