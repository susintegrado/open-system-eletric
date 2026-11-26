"""
Hermes Orchestrator - Main FastAPI Application
Refactored to use modular routers.
"""
import asyncio
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from src.config import settings
from src.database import init_db, close_db
from src.mcp.client_manager import mcp_client_manager
from src.orchestrator.job_queue import job_queue
from src.orchestrator.pipeline_scheduler import pipeline_scheduler
from src.api.telemetry_ws import router as telemetry_router, start_telemetry_push, stop_telemetry_push
from src.auth import auth_router
from src.api.routers import (
    jobs_router,
    forecasts_router,
    observations_router,
    load_observations_router,
    system_router,
    map_router,
    chat_router,
    simulation_router,
    agents_router,
    scientific_router,
    catalog_router,
    nzb_router,
    market_router,
)
from src.utils.logging import get_logger

logger = get_logger(__name__)


# ========== Handler Registration ==========

async def register_all_handlers():
    """Register all agent handlers with the job queue."""
    # Data Sourcing
    from src.agents.data_sourcing.ons_agent import register_ons_handlers
    from src.agents.data_sourcing.meteo_agent import fetch_meteo_data
    from src.agents.data_sourcing.sigel_agent import fetch_sigel_data
    from src.agents.data_sourcing.nzb_ingest import (
        nzb_ingest_catalog,
        nzb_ingest_capacity_series,
        nzb_aggregate_net_ramp,
    )
    from src.agents.data_sourcing.nzb_stress import nzb_stress_test
    from src.agents.data_sourcing.nzb_bess_dispatch import nzb_bess_dispatch

    register_ons_handlers(job_queue)
    job_queue.register_handler("data_sourcing", "meteo_agent", fetch_meteo_data)
    job_queue.register_handler("data_sourcing", "sigel_agent", fetch_sigel_data)
    job_queue.register_handler("nzb", "ingest_catalog", nzb_ingest_catalog)
    job_queue.register_handler("nzb", "ingest_capacity", nzb_ingest_capacity_series)
    job_queue.register_handler("nzb", "aggregate_net_ramp", nzb_aggregate_net_ramp)
    job_queue.register_handler("nzb", "stress_test", nzb_stress_test)
    job_queue.register_handler("nzb", "bess_dispatch", nzb_bess_dispatch)

    # Preprocessing
    from src.agents.preprocessing.sync_clean import run_sync_clean
    from src.agents.preprocessing.feature_engine import run_feature_engineering, run_full_pipeline

    job_queue.register_handler("preprocessing", "sync_clean", run_sync_clean)
    job_queue.register_handler("preprocessing", "feature_engine", run_feature_engineering)
    job_queue.register_handler("preprocessing", "pipeline", run_full_pipeline)

    # Forecasting
    from src.agents.forecasting.inference import run_inference, run_quantile_inference
    from src.agents.forecasting.nowcasting import run_nowcasting, run_sota_ensemble
    from src.agents.forecasting.ramp_detection import run_ramp_detection

    job_queue.register_handler("forecasting", "forecast_agent", run_inference)
    job_queue.register_handler("forecasting", "quantile_agent", run_quantile_inference)
    job_queue.register_handler("forecasting", "nowcast_agent", run_nowcasting)
    job_queue.register_handler("forecasting", "ensemble_agent", run_sota_ensemble)
    job_queue.register_handler("forecasting", "ramp_detection", run_ramp_detection)

    # Decision Support
    from src.agents.decision_support.decision_agents import run_grid_safety, run_dispatch_recommender, run_cmo_optimizer

    job_queue.register_handler("decision_support", "grid_safety", run_grid_safety)
    job_queue.register_handler("decision_support", "dispatch_recommender", run_dispatch_recommender)
    job_queue.register_handler("decision_support", "cmo_optimizer", run_cmo_optimizer)

    # GIS & Mapping
    from src.agents.gis_mapping.map_agents import run_map_state, run_climate_vector

    job_queue.register_handler("gis_mapping", "map_state", run_map_state)
    job_queue.register_handler("gis_mapping", "climate_vector", run_climate_vector)

    # Pipeline Orchestration
    from src.agents.pipeline import PipelineAgent

    pipeline_agent = PipelineAgent(job_queue)
    job_queue.register_handler("orchestrator", "pipeline", lambda ctx, payload: pipeline_agent.run_full_pipeline(**payload))
    job_queue.register_handler("orchestrator", "nowcasting_pipeline", lambda ctx, payload: pipeline_agent.run_nowcasting_pipeline(**payload))

    # Sentinel Guard (Security)
    from src.agents.sentinel_guard import register_sentinel_handlers

    register_sentinel_handlers(job_queue)

    logger.info("all_handlers_registered", count=len(job_queue._handlers))


# ========== FastAPI Lifespan ==========

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan: startup and shutdown."""
    logger.info("application_starting")

    # Initialize database
    await init_db()

    # Register all handlers
    await register_all_handlers()

    # Start job queue
    await job_queue.start()

    # Start continuous pipeline scheduler
    await pipeline_scheduler.start()

    # Initialize MCP client manager (stdio, sem conflito de porta)
    if settings.MCP_CLIENT_ENABLED:
        try:
            await asyncio.wait_for(
                mcp_client_manager.initialize(),
                timeout=settings.MCP_CLIENT_STARTUP_TIMEOUT_SEC,
            )
            logger.info(
                "mcp_client_ready",
                servers=mcp_client_manager.connected_servers,
            )
        except Exception as exc:  # noqa: BLE001 - degradacao graceful
            logger.warning("mcp_client_failed", error=str(exc))

    # Start telemetry push background task
    start_telemetry_push()

    logger.info("application_started")

    yield

    # Shutdown
    logger.info("application_shutting_down")
    stop_telemetry_push()
    await pipeline_scheduler.stop()
    await job_queue.stop()
    if settings.MCP_CLIENT_ENABLED and mcp_client_manager.is_initialized:
        try:
            await mcp_client_manager.shutdown()
        except Exception as exc:  # noqa: BLE001
            logger.warning("mcp_client_shutdown_failed", error=str(exc))
    await close_db()
    logger.info("application_stopped")


# ========== FastAPI App ==========

app = FastAPI(
    title="Hermes Orchestrator",
    description="Multi-Agent Orchestrator for ONS-SIN Ramp Forecasting and Operational Decision Support",
    version="0.1.0",
    lifespan=lifespan,
)

# CORS - Configure for production
allowed_origins = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:8000",
    "http://127.0.0.1:8000",
    "https://*.vercel.app",
]
if hasattr(settings, "CUSTOM_DOMAIN") and settings.CUSTOM_DOMAIN:
    allowed_origins.append(f"https://{settings.CUSTOM_DOMAIN}")

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_origin_regex=r"https://.*\.(vercel\.app|trycloudflare\.com)|http://(localhost|127\.0\.0\.1)(:\d+)?",
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "PATCH", "OPTIONS"],
    allow_headers=["*"],
    expose_headers=["X-Total-Count"],
    max_age=3600,
)


@app.middleware("http")
async def add_private_network_access_header(request, call_next):
    response = await call_next(request)
    response.headers["Access-Control-Allow-Private-Network"] = "true"
    return response

# ========== Include Routers ==========

# Auth router (protected)
app.include_router(auth_router)

# Telemetry router (WebSocket)
app.include_router(telemetry_router)

# API routers
app.include_router(jobs_router, prefix="/api/v1")
app.include_router(forecasts_router, prefix="/api/v1")
app.include_router(observations_router, prefix="/api/v1")
app.include_router(load_observations_router, prefix="/api/v1")
app.include_router(system_router, prefix="/api/v1")
app.include_router(map_router, prefix="/api/v1")
app.include_router(chat_router, prefix="/api/v1")
app.include_router(simulation_router, prefix="/api/v1")
app.include_router(agents_router, prefix="/api/v1")
app.include_router(scientific_router, prefix="/api/v1")
app.include_router(catalog_router, prefix="/api/v1")
app.include_router(nzb_router, prefix="/api/v1")
app.include_router(market_router, prefix="/api/v1")


# ========== Health & Metrics ==========

@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "version": "0.1.0",
        "service": "hermes-orchestrator",
    }


@app.get("/metrics")
async def metrics():
    """Prometheus metrics endpoint."""
    from prometheus_client import generate_latest, CONTENT_TYPE_LATEST
    from fastapi.responses import Response
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


# ========== Exception Handlers ==========

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error("unhandled_exception", path=request.url.path, error=str(exc), exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error"},
    )


# ========== MCP Server Mount ==========

if settings.MCP_TRANSPORT == "http":
    app.mount("/mcp", http_app)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "src.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_config=None,
    )
