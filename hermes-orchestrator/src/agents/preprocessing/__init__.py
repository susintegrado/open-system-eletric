"""
Hermes Orchestrator - Preprocessing Agents Package
Lazy imports for optional dependencies (geopandas).
"""
# Lazy imports for optional dependencies
_SYNC_CLEAN_AGENT = None
_FEATURE_ENGINE = None

def _load_sync_clean():
    global _SYNC_CLEAN_AGENT
    if _SYNC_CLEAN_AGENT is None:
        from .sync_clean import SyncCleanAgent, run_sync_clean, schedule_sync_clean
        globals()['_SYNC_CLEAN_AGENT'] = SyncCleanAgent
        globals()['_RUN_SYNC_CLEAN'] = run_sync_clean
        globals()['_SCHEDULE_SYNC_CLEAN'] = schedule_sync_clean
    return _SYNC_CLEAN_AGENT, _RUN_SYNC_CLEAN, _SCHEDULE_SYNC_CLEAN

def _load_feature_engine():
    global _FEATURE_ENGINE
    if _FEATURE_ENGINE is None:
        from .feature_engine import FeatureEngineeringAgent, run_feature_engineering, run_full_pipeline
        globals()['_FEATURE_ENGINE'] = FeatureEngineeringAgent
        globals()['_RUN_FEATURE_ENGINEERING'] = run_feature_engineering
        globals()['_RUN_FULL_PIPELINE'] = run_full_pipeline
    return _FEATURE_ENGINE, _RUN_FEATURE_ENGINEERING, _RUN_FULL_PIPELINE

# Lazy access properties
class _LazySyncCleanAgent:
    def __getattr__(self, name):
        agent_class, _, _ = _load_sync_clean()
        return getattr(agent_class, name)

class _LazyRunSyncClean:
    def __call__(self, *args, **kwargs):
        _, run_fn, _ = _load_sync_clean()
        return run_fn(*args, **kwargs)

class _LazyScheduleSyncClean:
    def __call__(self, *args, **kwargs):
        _, _, schedule_fn = _load_sync_clean()
        return schedule_fn(*args, **kwargs)

class _LazyFeatureEngineeringAgent:
    def __getattr__(self, name):
        agent_class, _, _ = _load_feature_engine()
        return getattr(agent_class, name)

class _LazyRunFeatureEngineering:
    def __call__(self, *args, **kwargs):
        _, run_fn, _ = _load_feature_engine()
        return run_fn(*args, **kwargs)

class _LazyRunFullPipeline:
    def __call__(self, *args, **kwargs):
        _, _, run_fn = _load_feature_engine()
        return run_fn(*args, **kwargs)

# Lazy-loaded agents
SyncCleanAgent = _LazySyncCleanAgent()
run_sync_clean = _LazyRunSyncClean()
schedule_sync_clean = _LazyScheduleSyncClean()

FeatureEngineeringAgent = _LazyFeatureEngineeringAgent()
run_feature_engineering = _LazyRunFeatureEngineering()
run_full_pipeline = _LazyRunFullPipeline()

__all__ = [
    "SyncCleanAgent",
    "run_sync_clean",
    "schedule_sync_clean",
    "FeatureEngineeringAgent",
    "run_feature_engineering",
    "run_full_pipeline",
]