"""
Hermes Orchestrator - Data Sourcing Agents Package
Lazy imports for optional dependencies (geopandas, cdsapi, etc.) - TRULY lazy.
"""
# Core agents (no external deps)
from .ons_agent import ONSAgent, fetch_ons_data

# Optional agents - TRULY lazy load (no import until attribute access)
_SIGEL_AGENT_CLASS = None
_FETCH_SIGEL_DATA = None
_METEO_AGENT_CLASS = None
_FETCH_METEO_DATA = None
_NZB_AGENT_CLASS = None
_FETCH_NZB_DATA = None

# Module references to avoid re-import
_SIGEL_MODULE = None
_METEO_MODULE = None
_NZB_MODULE = None


def _load_sigel():
    """Load SIGEL module and cache it."""
    global _SIGEL_MODULE, _SIGEL_AGENT_CLASS, _FETCH_SIGEL_DATA
    if _SIGEL_MODULE is None:
        from . import sigel_agent
        _SIGEL_MODULE = sigel_agent
        _SIGEL_AGENT_CLASS = sigel_agent.SIGELAgent
        _FETCH_SIGEL_DATA = sigel_agent.fetch_sigel_data
    return _SIGEL_AGENT_CLASS, _FETCH_SIGEL_DATA


def _load_meteo():
    """Load Meteo module and cache it."""
    global _METEO_MODULE, _METEO_AGENT_CLASS, _FETCH_METEO_DATA
    if _METEO_MODULE is None:
        from . import meteo_agent
        _METEO_MODULE = meteo_agent
        _METEO_AGENT_CLASS = meteo_agent.MeteoAgent
        _FETCH_METEO_DATA = meteo_agent.fetch_meteo_data
    return _METEO_AGENT_CLASS, _FETCH_METEO_DATA


def _load_nzb():
    """Load NZB (NetZero Brasil) ingestion module and cache it."""
    global _NZB_MODULE, _NZB_AGENT_CLASS, _FETCH_NZB_DATA
    if _NZB_MODULE is None:
        from . import nzb_ingest
        _NZB_MODULE = nzb_ingest
        _NZB_AGENT_CLASS = nzb_ingest.NZBIngestAgent
        _FETCH_NZB_DATA = nzb_ingest.fetch_nzb_data
    return _NZB_AGENT_CLASS, _FETCH_NZB_DATA


# Lazy access properties - TRULY lazy (only import on attribute access)
class _LazySIGELAgent:
    def __getattr__(self, name):
        agent_class, _ = _load_sigel()
        return getattr(agent_class, name)


class _LazyFetchSigelData:
    def __call__(self, *args, **kwargs):
        _, fetch_fn = _load_sigel()
        return fetch_fn(*args, **kwargs)


class _LazyMeteoAgent:
    def __getattr__(self, name):
        agent_class, _ = _load_meteo()
        return getattr(agent_class, name)


class _LazyFetchMeteoData:
    def __call__(self, *args, **kwargs):
        _, fetch_fn = _load_meteo()
        return fetch_fn(*args, **kwargs)


class _LazyNZBAgent:
    def __getattr__(self, name):
        agent_class, _ = _load_nzb()
        return getattr(agent_class, name)


class _LazyFetchNZBData:
    def __call__(self, *args, **kwargs):
        _, fetch_fn = _load_nzb()
        return fetch_fn(*args, **kwargs)


# Core agents (always available)
from .ons_agent import ONSAgent, fetch_ons_data

# Lazy-loaded agents
SIGELAgent = _LazySIGELAgent()
fetch_sigel_data = _LazyFetchSigelData()

MeteoAgent = _LazyMeteoAgent()
fetch_meteo_data = _LazyFetchMeteoData()

NZBIngestAgent = _LazyNZBAgent()
fetch_nzb_data = _LazyFetchNZBData()

# Exported symbols
__all__ = [
    "ONSAgent",
    "fetch_ons_data",
    "SIGELAgent",
    "fetch_sigel_data",
    "MeteoAgent",
    "fetch_meteo_data",
    "NZBIngestAgent",
    "fetch_nzb_data",
]