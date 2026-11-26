"""
Hermes Orchestrator - GIS & Mapping Agents Package
Lazy imports for optional dependencies (geopandas).
"""
# Lazy imports for optional dependencies
_MAP_STATE_AGENT = None
_CLIMATE_VECTOR_AGENT = None

def _load_map_state():
    global _MAP_STATE_AGENT
    if _MAP_STATE_AGENT is None:
        from .map_agents import MapStateAgent, run_map_state
        globals()['_MAP_STATE_AGENT'] = MapStateAgent
        globals()['_RUN_MAP_STATE'] = run_map_state
    return _MAP_STATE_AGENT, _RUN_MAP_STATE

def _load_climate_vector():
    global _CLIMATE_VECTOR_AGENT
    if _CLIMATE_VECTOR_AGENT is None:
        from .map_agents import ClimateVectorAgent, run_climate_vector
        globals()['_CLIMATE_VECTOR_AGENT'] = ClimateVectorAgent
        globals()['_RUN_CLIMATE_VECTOR'] = run_climate_vector
    return _CLIMATE_VECTOR_AGENT, _RUN_CLIMATE_VECTOR

# Lazy access properties
class _LazyMapStateAgent:
    def __getattr__(self, name):
        agent_class, _ = _load_map_state()
        return getattr(agent_class, name)

class _LazyRunMapState:
    def __call__(self, *args, **kwargs):
        _, run_fn = _load_map_state()
        return run_fn(*args, **kwargs)

class _LazyClimateVectorAgent:
    def __getattr__(self, name):
        agent_class, _ = _load_climate_vector()
        return getattr(agent_class, name)

class _LazyRunClimateVector:
    def __call__(self, *args, **kwargs):
        _, run_fn = _load_climate_vector()
        return run_fn(*args, **kwargs)

# Lazy-loaded agents
MapStateAgent = _LazyMapStateAgent()
run_map_state = _LazyRunMapState()

ClimateVectorAgent = _LazyClimateVectorAgent()
run_climate_vector = _LazyRunClimateVector()

__all__ = [
    "MapStateAgent",
    "ClimateVectorAgent",
    "run_map_state",
    "run_climate_vector",
]