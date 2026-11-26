"""
Hermes Orchestrator - Pipeline Agent
Orchestrates the full pipeline: data sourcing -> preprocessing -> feature engineering -> forecasting -> decision support.
"""
import asyncio
from datetime import datetime, timedelta
from typing import Dict, Any, List
import structlog
from ulid import ULID

from src.config import settings
from src.orchestrator.job_queue import JobQueue

logger = structlog.get_logger(__name__)


class PipelineAgent:
    """Orchestrates the full pipeline via job queue."""
    
    def __init__(self, job_queue: 'JobQueue'):
        self.job_queue = job_queue
    
    async def run_full_pipeline(
        self,
        date: datetime = None,
        subsystems: List[str] = None,
        horizons: List[str] = None,
    ) -> Dict[str, Any]:
        """
        Run full pipeline for a given date.
        
        Creates a pipeline job with dependent sub-jobs:
        1. Data sourcing (ONS, Meteo, SIGEL) - parallel
        2. Sync & Clean - depends on sourcing
        3. Feature Engineering - depends on clean
        4. Forecasting (per horizon) - depends on features
        5. Decision Support - depends on forecasts
        """
        date = date or datetime.utcnow()
        subsystems = subsystems or ["SE_CO", "NE", "S", "N"]
        horizons = horizons or ["1h", "4h"]
        
        pipeline_id = str(ULID())
        logger.info("pipeline_started", pipeline_id=pipeline_id, date=date.isoformat())
        
        # Track job IDs for dependency management
        job_ids = {}
        
        # 1. Data Sourcing Jobs (parallel)
        sourcing_jobs = []
        
        # ONS Agent
        ons_job_id = await self.job_queue.enqueue(
            domain="data_sourcing",
            agent="ons_agent",
            action="fetch_carga",
            payload={"dataset": "carga", "date": date.isoformat()},
            priority=1,
        )
        sourcing_jobs.append(ons_job_id)
        job_ids["ons_carga"] = ons_job_id
        
        # Meteo Agents
        for source in ["era5", "era5_land", "inmet", "nsrdb"]:
            job_id = await self.job_queue.enqueue(
                domain="data_sourcing",
                agent="meteo_agent",
                action=f"fetch_{source}",
                payload={"source": source, "date": date.isoformat()},
                priority=1,
            )
            sourcing_jobs.append(job_id)
            job_ids[f"meteo_{source}"] = job_id
        
        # SIGEL Agent
        sigel_job_id = await self.job_queue.enqueue(
            domain="data_sourcing",
            agent="sigel_agent",
            action="full_sync",
            payload={"date": date.isoformat()},
            priority=1,
        )
        sourcing_jobs.append(sigel_job_id)
        job_ids["sigel"] = sigel_job_id
        
        # 2. Sync & Clean Job (depends on all sourcing)
        clean_job_id = await self.job_queue.enqueue(
            domain="preprocessing",
            agent="sync_clean",
            action="process_all_sources",
            payload={"date": date.isoformat()},
            priority=2,
            depends_on=sourcing_jobs,
        )
        job_ids["clean"] = clean_job_id
        
        # 3. Feature Engineering Job (depends on clean)
        feature_job_id = await self.job_queue.enqueue(
            domain="preprocessing",
            agent="feature_engine",
            action="build_features",
            payload={"date": date.isoformat()},
            priority=3,
            depends_on=[clean_job_id],
        )
        job_ids["features"] = feature_job_id
        
        # 4. Forecasting Jobs per horizon (depend on features)
        forecast_jobs = []
        for horizon in horizons:
            for model in ["patchtst", "informer", "lightgbm_quantile"]:
                job_id = await self.job_queue.enqueue(
                    domain="forecasting",
                    agent="forecast_agent",
                    action=f"infer_{model}",
                    payload={"model": model, "horizon": horizon, "date": date.isoformat()},
                    priority=4,
                    depends_on=[feature_job_id],
                )
                forecast_jobs.append(job_id)
                job_ids[f"forecast_{model}_{horizon}"] = job_id
        
        # 5. Decision Support Jobs (depend on forecasts)
        decision_job_id = await self.job_queue.enqueue(
            domain="decision_support",
            agent="decision_agent",
            action="recommend_dispatch",
            payload={"date": date.isoformat()},
            priority=5,
            depends_on=forecast_jobs,
        )
        job_ids["decision"] = decision_job_id
        
        # Grid Safety Job
        grid_job_id = await self.job_queue.enqueue(
            domain="decision_support",
            agent="grid_safety",
            action="check_n1_constraints",
            payload={"date": date.isoformat()},
            priority=5,
            depends_on=forecast_jobs,
        )
        job_ids["grid_safety"] = grid_job_id
        
        logger.info("pipeline_jobs_enqueued", pipeline_id=pipeline_id, total_jobs=len(job_ids))
        
        return {
            "pipeline_id": pipeline_id,
            "date": date.isoformat(),
            "job_ids": job_ids,
            "total_jobs": len(job_ids),
        }
    
    async def run_nowcasting_pipeline(self, interval_minutes: int = 5) -> Dict[str, Any]:
        """Run ultra-short-term nowcasting pipeline (0-30 min)."""
        pipeline_id = str(ULID())
        logger.info("nowcasting_pipeline_started", pipeline_id=pipeline_id)
        
        # Nowcasting runs every 5 minutes
        # 1. Fetch latest SCADA/SCADA data
        # 2. Fetch latest ERA5/GOES
        # 3. Run CNN + LightGBM nowcast model
        # 4. Detect ramp events
        # 5. Trigger alerts if needed
        
        nowcast_job_id = await self.job_queue.enqueue(
            domain="forecasting",
            agent="nowcast_agent",
            action="run_nowcast",
            payload={"interval_minutes": interval_minutes},
            priority=1,  # Highest priority
        )
        
        return {
            "pipeline_id": pipeline_id,
            "nowcast_job_id": nowcast_job_id,
            "interval_minutes": interval_minutes,
        }
    
    async def get_pipeline_status(self, pipeline_id: str) -> Dict[str, Any]:
        """Get status of all jobs in a pipeline."""
        # This would query the job queue for all related jobs
        # For now, return mock
        return {
            "pipeline_id": pipeline_id,
            "status": "running",
            "jobs_completed": 0,
            "jobs_total": 0,
        }


async def run_full_pipeline(payload: Dict) -> Dict[str, Any]:
    """Entry point for full pipeline job."""
    # This would be called with a JobQueue instance
    # For now, return mock
    return {
        "status": "pipeline_scheduled",
        "pipeline_id": str(ulid()),
    }


async def run_nowcasting_pipeline(payload: Dict) -> Dict[str, Any]:
    """Entry point for nowcasting pipeline job."""
    return {
        "status": "nowcast_started",
        "interval_minutes": payload.get("interval_minutes", 5),
    }