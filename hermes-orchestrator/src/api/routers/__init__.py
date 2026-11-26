"""API routers package — each module exposes a `router` APIRouter."""
from src.api.routers.jobs import router as jobs_router
from src.api.routers.forecasts import router as forecasts_router
from src.api.routers.observations import router as observations_router
from src.api.routers.load_observations import router as load_observations_router
from src.api.routers.system import router as system_router
from src.api.routers.map import router as map_router
from src.api.routers.chat import router as chat_router
from src.api.routers.simulation import router as simulation_router
from src.api.routers.agents import router as agents_router
from src.api.routers.scientific import router as scientific_router
from src.api.routers.catalog import router as catalog_router
from src.api.routers.nzb import router as nzb_router
from src.api.routers.market import router as market_router

__all__ = [
    "jobs_router",
    "forecasts_router",
    "observations_router",
    "load_observations_router",
    "system_router",
    "map_router",
    "chat_router",
    "simulation_router",
    "agents_router",
    "scientific_router",
    "catalog_router",
    "nzb_router",
    "market_router",
]
