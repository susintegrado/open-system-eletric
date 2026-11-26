"""
Hermes Orchestrator - Continuous Pipeline Scheduler (Fase 5 + P4)
APScheduler-based recurring jobs for continuous data ingestion, processing,
meteo vintage archiving, and market open-data synchronization.
"""

import asyncio
from datetime import datetime, timedelta
from typing import Optional, Dict, Any
import structlog
from ulid import ULID

from sqlalchemy import select, func

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from apscheduler.triggers.cron import CronTrigger

from src.config import settings
from src.orchestrator.job_queue import job_queue
from src.utils.logging import get_logger
from src.services.mpc_integration import run_mpc_with_hermes_forecasts, MPCIntegrationConfig
from src.database import get_session
from src.models.database import MPCRecommendation, GenerationObservation, LoadObservation

logger = structlog.get_logger(__name__)


# ==========================================
# MULTI-TARGET SUPPORT (F1.2)
# ==========================================
# Mapeia asset_type (contrato ACTIVE_TARGETS) -> tabela/condição usada pelo guard de dados.
# IMPORTANTE: valores de technology correspondem às strings reais no banco (verificadas).
ASSET_TECHNOLOGY = {
    "WIND": "Eólica",
    "SOLAR": "Solar fotovoltaica",
    "HYDRO": "Hidrelétrica",
}
# LOAD não vive em generation_observations, mas em load_observations (por classe/voltagem).


async def _target_has_data(subsystem: str, asset_type: str) -> bool:
    """Guard de segurança F1.2: verifica se existe observação com dados para o alvo.

    Nunca enfileira inferência de um alvo sem dados — evita gravar modelo sem treino.
    WIND/SOLAR/HYDRO são checados em generation_observations; LOAD em load_observations.
    """
    subsys = str(subsystem).strip().upper()
    asset = str(asset_type).strip().upper()
    try:
        async with get_session() as session:
            if asset == "LOAD":
                stmt = select(func.count()).select_from(LoadObservation).where(
                    LoadObservation.subsystem == subsys
                )
            else:
                tech = ASSET_TECHNOLOGY.get(asset)
                if tech is None:
                    logger.error("guard_unknown_asset_type", subsystem=subsys, asset_type=asset)
                    return False
                stmt = select(func.count()).select_from(GenerationObservation).where(
                    GenerationObservation.subsystem == subsys,
                    GenerationObservation.technology == tech,
                )
            total = (await session.execute(stmt)).scalar_one()
            return bool(total and total > 0)
    except Exception as e:
        logger.error("guard_data_check_failed", subsystem=subsys, asset_type=asset, error=str(e))
        return False


class ContinuousPipelineScheduler:
    """
    Manages recurring jobs for continuous data pipeline:
    - Incremental data ingestion (ONS, ERA5, INMET, NSRDB)
    - Feature engineering refresh
    - Model inference & ramp detection
    - Alert generation and chat context update
    - Meteo vintages archiving (P4.1) & Market public sources sync (P4.2–P4.4)
    """

    def __init__(self):
        self.scheduler = AsyncIOScheduler(timezone=settings.SCHEDULER_TIMEZONE)
        self._started = False

    async def start(self):
        """Start the scheduler and register all recurring jobs."""
        if self.scheduler.running:
            return

        # ==========================================
        # HIGH-FREQUENCY JOBS (every 15 minutes)
        # ==========================================

        # ONS Real-time data ingestion (every 15 min)
        self.scheduler.add_job(
            self._ingest_ons_realtime,
            trigger=IntervalTrigger(minutes=15),
            id="ingest_ons_realtime",
            name="ONS Real-time Ingestion",
            max_instances=1,
            coalesce=True,
            misfire_grace_time=300,
        )

        # ERA5/ECMWF reanalysis update (every 15 min during day)
        self.scheduler.add_job(
            self._ingest_era5_recent,
            trigger=IntervalTrigger(minutes=15),
            id="ingest_era5_recent",
            name="ERA5 Recent Update",
            max_instances=1,
            coalesce=True,
            misfire_grace_time=300,
        )

        # INMET automatic stations (every 15 min)
        self.scheduler.add_job(
            self._ingest_inmet_recent,
            trigger=IntervalTrigger(minutes=15),
            id="ingest_inmet_recent",
            name="INMET Recent Update",
            max_instances=1,
            coalesce=True,
            misfire_grace_time=300,
        )

        # NSRDB/GOES satellite (every 15 min during daylight)
        self.scheduler.add_job(
            self._ingest_nsrdb_recent,
            trigger=IntervalTrigger(minutes=15),
            id="ingest_nsrdb_recent",
            name="NSRDB Recent Update",
            max_instances=1,
            coalesce=True,
            misfire_grace_time=300,
        )

        # ==========================================
        # HOURLY JOBS
        # ==========================================

        # Full feature engineering refresh (hourly)
        self.scheduler.add_job(
            self._run_feature_engineering,
            trigger=IntervalTrigger(hours=1),
            id="feature_engineering_hourly",
            name="Feature Engineering Refresh",
            max_instances=1,
            coalesce=True,
            misfire_grace_time=600,
        )

        # Model inference for next horizons (hourly)
        self.scheduler.add_job(
            self._run_model_inference,
            trigger=IntervalTrigger(hours=1),
            id="model_inference_hourly",
            name="Model Inference Hourly",
            max_instances=1,
            coalesce=True,
            misfire_grace_time=600,
        )

        # Ramp detection (hourly, after inference)
        self.scheduler.add_job(
            self._run_ramp_detection,
            trigger=IntervalTrigger(hours=1),
            id="ramp_detection_hourly",
            name="Ramp Detection Hourly",
            max_instances=1,
            coalesce=True,
            misfire_grace_time=600,
        )

        # Grid safety / N-1 analysis (hourly)
        self.scheduler.add_job(
            self._run_grid_safety,
            trigger=IntervalTrigger(hours=1),
            id="grid_safety_hourly",
            name="Grid Safety N-1 Analysis",
            max_instances=1,
            coalesce=True,
            misfire_grace_time=600,
        )

        # ==========================================
        # MPC OPTIMIZATION (hourly, after inference & ramp detection)
        # ==========================================
        self.scheduler.add_job(
            self._run_mpc_optimization,
            trigger=IntervalTrigger(hours=1),
            id="mpc_optimization_hourly",
            name="MPC Optimization with Hermes Forecasts",
            max_instances=1,
            coalesce=True,
            misfire_grace_time=600,
        )

        # ==========================================
        # DAILY JOBS (early morning)
        # ==========================================

        # Full historical backfill check (02:00)
        self.scheduler.add_job(
            self._daily_backfill_check,
            trigger=CronTrigger(hour=2, minute=0, timezone=settings.SCHEDULER_TIMEZONE),
            id="daily_backfill_check",
            name="Daily Backfill Check",
            max_instances=1,
            misfire_grace_time=3600,
        )

        # Model retraining check (weekly, Sunday 03:00)
        self.scheduler.add_job(
            self._check_model_retrain,
            trigger=CronTrigger(day_of_week="sun", hour=3, minute=0, timezone=settings.SCHEDULER_TIMEZONE),
            id="weekly_model_retrain_check",
            name="Weekly Model Retrain Check",
            max_instances=1,
            misfire_grace_time=86400,
        )

        # SIGEL/ANEEL data refresh (daily 04:00)
        self.scheduler.add_job(
            self._refresh_sigel_data,
            trigger=CronTrigger(hour=4, minute=0, timezone=settings.SCHEDULER_TIMEZONE),
            id="sigel_daily_refresh",
            name="SIGEL Daily Refresh",
            max_instances=1,
            misfire_grace_time=86400,
        )

        # ==========================================
        # MARKET & METEO VINTAGES JOBS (P4.1 - P4.4)
        # ==========================================

        # P4.1: Archive operational meteo vintages every 6 hours (00z/06z/12z/18z)
        self.scheduler.add_job(
            self._archive_meteo_vintages_6h,
            trigger=CronTrigger(hour="0,6,12,18", minute=5, timezone=settings.SCHEDULER_TIMEZONE),
            id="archive_meteo_vintages_6h",
            name="Meteo Vintages Archive (6h)",
            max_instances=1,
            coalesce=True,
            misfire_grace_time=3600,
        )

        # P4.2: ONS Market Summary + Curtailment Open Data daily sync (06:00)
        self.scheduler.add_job(
            self._sync_ons_market_daily,
            trigger=CronTrigger(hour=6, minute=0, timezone=settings.SCHEDULER_TIMEZONE),
            id="market_ons_daily_sync",
            name="ONS Market Summary and Curtailment Daily Sync",
            max_instances=1,
            misfire_grace_time=3600,
        )

        # Fetch after the PDO publication window and again after the ONS CMO
        # dataset's evening refresh.
        self.scheduler.add_job(
            self._sync_ons_pdo_dessem_daily,
            trigger=CronTrigger(hour="16,19", minute=10, timezone=settings.SCHEDULER_TIMEZONE),
            id="market_ons_pdo_dessem_daily_sync",
            name="ONS PDO and DESSEM Daily Sync",
            max_instances=1,
            coalesce=True,
            misfire_grace_time=3600,
        )

        # P4.3: CCEE PLD Historical & Daily sync (08:00)
        self.scheduler.add_job(
            self._sync_ccee_pld_daily,
            trigger=CronTrigger(hour=8, minute=0, timezone=settings.SCHEDULER_TIMEZONE),
            id="market_ccee_pld_daily_sync",
            name="CCEE PLD Horario Daily Sync",
            max_instances=1,
            misfire_grace_time=3600,
        )

        # P4.4: BBCE Forward Curve daily sync (10:00)
        self.scheduler.add_job(
            self._sync_bbce_forward_daily,
            trigger=CronTrigger(hour=10, minute=0, timezone=settings.SCHEDULER_TIMEZONE),
            id="market_bbce_daily_sync",
            name="BBCE Forward Curve Daily Sync",
            max_instances=1,
            misfire_grace_time=3600,
        )

        # P4.5+: Active observability watchdog for MarketSourceHealth freshness > 6h (every 30 min)
        self.scheduler.add_job(
            self._monitor_market_source_freshness,
            trigger=IntervalTrigger(minutes=30),
            id="market_source_freshness_watchdog",
            name="Market Source Freshness Watchdog (>6h)",
            max_instances=1,
            coalesce=True,
            misfire_grace_time=600,
        )

        # ==========================================
        # REAL-TELEMETRY PUSH (every 30 seconds)
        # ==========================================
        self.scheduler.add_job(
            self._push_telemetry_update,
            trigger=IntervalTrigger(seconds=30),
            id="push_telemetry_update",
            name="Telemetry Push",
            max_instances=1,
            coalesce=True,
            misfire_grace_time=60,
        )

        self.scheduler.start()
        logger.info("continuous_pipeline_scheduler_started", jobs=len(self.scheduler.get_jobs()))

    async def stop(self):
        """Stop the scheduler gracefully."""
        if self.scheduler.running:
            self.scheduler.shutdown(wait=True)
            logger.info("continuous_pipeline_scheduler_stopped")

    # ==========================================
    # JOB IMPLEMENTATIONS
    # ==========================================

    async def _ingest_ons_realtime(self):
        """Fetch latest ONS real-time data (15-min increments)."""
        logger.info("ingest_ons_realtime_start")
        try:
            job_id = await job_queue.enqueue(
                domain="data_sourcing",
                agent="ons_agent",
                action="fetch_realtime",
                payload={"lookback_hours": 2},
                priority=3,
            )
            logger.info("ingest_ons_realtime_enqueued", job_id=job_id)
        except Exception as e:
            logger.error("ingest_ons_realtime_failed", error=str(e))

    async def _ingest_era5_recent(self):
        """Fetch latest ERA5 reanalysis data."""
        logger.info("ingest_era5_recent_start")
        try:
            job_id = await job_queue.enqueue(
                domain="data_sourcing",
                agent="meteo_agent",
                action="fetch_recent",
                payload={"hours_back": 6, "variables": ["u100", "v100", "ssrd", "t2m"]},
                priority=3,
            )
            logger.info("ingest_era5_recent_enqueued", job_id=job_id)
        except Exception as e:
            logger.error("ingest_era5_recent_failed", error=str(e))

    async def _ingest_inmet_recent(self):
        """Fetch latest INMET automatic station data."""
        logger.info("ingest_inmet_recent_start")
        try:
            job_id = await job_queue.enqueue(
                domain="data_sourcing",
                agent="meteo_agent",
                action="fetch_inmet_recent",
                payload={"hours_back": 6},
                priority=3,
            )
            logger.info("ingest_inmet_recent_enqueued", job_id=job_id)
        except Exception as e:
            logger.error("ingest_inmet_recent_failed", error=str(e))

    async def _ingest_nsrdb_recent(self):
        """Fetch latest NSRDB/GOES satellite data."""
        logger.info("ingest_nsrdb_recent_start")
        try:
            job_id = await job_queue.enqueue(
                domain="data_sourcing",
                agent="meteo_agent",
                action="fetch_nsrdb_recent",
                payload={"hours_back": 6},
                priority=3,
            )
            logger.info("ingest_nsrdb_recent_enqueued", job_id=job_id)
        except Exception as e:
            logger.error("ingest_nsrdb_recent_failed", error=str(e))

    async def _run_feature_engineering(self):
        """Refresh feature engineering for latest data."""
        logger.info("feature_engineering_hourly_start")
        try:
            job_id = await job_queue.enqueue(
                domain="preprocessing",
                agent="feature_engine",
                action="run_incremental",
                payload={"lookback_hours": 48},
                priority=2,
            )
            logger.info("feature_engineering_hourly_enqueued", job_id=job_id)
        except Exception as e:
            logger.error("feature_engineering_hourly_failed", error=str(e))

    async def _run_model_inference(self):
        """Run model inference for every active (subsystem, asset_type) target.

        F1.2: itera sobre settings.ACTIVE_TARGETS (não mais loop fixo NE/15m/4h).
        Horário único '1h' nesta fase (15m/4h não treinaram). Guard de dados:
        alvos sem observação no banco NÃO são enfileirados (erro claro registrado).
        """
        logger.info("model_inference_hourly_start")
        for target in settings.ACTIVE_TARGETS:
            subsystem = target.get("subsystem")
            asset_type = target.get("asset_type")
            # Guard de segurança: nunca inferir alvo sem dados observados.
            if not await _target_has_data(subsystem, asset_type):
                logger.error(
                    "model_inference_skipped_no_data",
                    subsystem=subsystem,
                    asset_type=asset_type,
                    reason="nenhuma observação no banco para o target",
                )
                continue
            try:
                job_id = await job_queue.enqueue(
                    domain="forecasting",
                    agent="forecast_agent",
                    action="run_quantile_inference",
                    payload={
                        "horizon": "1h",
                        "subsystem": subsystem,
                        "asset_type": asset_type,
                    },
                    priority=2,
                )
                logger.info(
                    "model_inference_enqueued",
                    horizon="1h",
                    subsystem=subsystem,
                    asset_type=asset_type,
                    job_id=job_id,
                )
            except Exception as e:
                logger.error(
                    "model_inference_hourly_failed",
                    subsystem=subsystem,
                    asset_type=asset_type,
                    error=str(e),
                )

    async def _run_ramp_detection(self):
        """Run ramp detection on latest predictions for every active target.

        F1.2: passa subsystem/asset_type de cada alvo com lookback 24h e duração mínima 60min.
        """
        logger.info("ramp_detection_hourly_start")
        for target in settings.ACTIVE_TARGETS:
            subsystem = target.get("subsystem")
            asset_type = target.get("asset_type")
            # Guard consistente com a inferência: alvo sem dados também pulado na rampa.
            if not await _target_has_data(subsystem, asset_type):
                logger.error(
                    "ramp_detection_skipped_no_data",
                    subsystem=subsystem,
                    asset_type=asset_type,
                    reason="nenhuma observação no banco para o target",
                )
                continue
            try:
                job_id = await job_queue.enqueue(
                    domain="forecasting",
                    agent="ramp_detection",
                    action="detect",
                    payload={
                        "subsystem": subsystem,
                        "asset_type": asset_type,
                        "lookback_hours": 24,
                        "min_duration_min": 60,
                    },
                    priority=2,
                )
                logger.info(
                    "ramp_detection_hourly_enqueued",
                    subsystem=subsystem,
                    asset_type=asset_type,
                    job_id=job_id,
                )
            except Exception as e:
                logger.error(
                    "ramp_detection_hourly_failed",
                    subsystem=subsystem,
                    asset_type=asset_type,
                    error=str(e),
                )

    async def _run_grid_safety(self):
        """Run N-1 contingency analysis."""
        logger.info("grid_safety_hourly_start")
        try:
            job_id = await job_queue.enqueue(
                domain="decision_support",
                agent="grid_safety",
                action="analyze",
                payload={"scenario": "current"},
                priority=1,
            )
            logger.info("grid_safety_hourly_enqueued", job_id=job_id)
        except Exception as e:
            logger.error("grid_safety_hourly_failed", error=str(e))

    async def _run_mpc_optimization(self):
        """Run MPC optimization with Hermes forecasts (hourly job)."""
        logger.info("mpc_optimization_hourly_start")
        try:
            from src.services.mpc_integration import run_mpc_with_hermes_forecasts, MPCIntegrationConfig
            from src.database import get_session
            from src.models.database import MPCRecommendation
            from ulid import ULID
            import json
            
            # Configure MPC for economic optimization with our forecasts
            config = MPCIntegrationConfig(
                prediction_horizon_hours=6,  # 6-hour horizon for operational decisions
                num_scenarios=20,
                use_stochastic_mpc=True,
                solar_capacity_kw=5000.0,   # Match your system specs
                wind_capacity_kw=3000.0,
                hydro_capacity_kw=4000.0,
                battery_capacity_kwh=4000.0
            )
            
            # Run stochastic MPC optimization (sync entry point)
            result = run_mpc_with_hermes_forecasts(config=config, use_stochastic=True)
            
            # Extract recommendations for storage
            first_actions = None
            if result.recommended_actions:
                rec = result.recommended_actions[0]
                first_actions = rec.get("actions", {})
            
            # Persist to database
            async with get_session() as session:
                mpc_rec = MPCRecommendation(
                    id=str(ULID()),
                    timestamp=datetime.utcnow(),
                    horizon="1h",  # First-stage decisions are for the next hour
                    source="mpc_optimization",
                    battery_charge_kw=first_actions.get("battery_charge_kw"),
                    battery_charge_kw_p10=first_actions.get("battery_charge_kw_p10"),
                    battery_charge_kw_p90=first_actions.get("battery_charge_kw_p90"),
                    battery_discharge_kw=first_actions.get("battery_discharge_kw"),
                    hydro_turbine_flow_lps=first_actions.get("hydro_turbine_flow_lps"),
                    hydro_pump_power_kw=first_actions.get("hydro_pump_power_kw"),
                    grid_import_kw=first_actions.get("grid_import_kw"),
                    grid_import_kw_p10=first_actions.get("grid_import_kw_p10"),
                    grid_import_kw_p90=first_actions.get("grid_import_kw_p90"),
                    grid_export_kw=first_actions.get("grid_export_kw"),
                    expected_cost=result.expected_cost,
                    cost_cvar_95=result.cost_cvar_95,
                    cost_std=result.cost_std,
                    deterministic_cost=result.deterministic_result.summary.totalCostMpc,
                    savings_vs_baseline=result.deterministic_result.summary.savingsVsBaseline,
                    savings_vs_conventional=result.deterministic_result.summary.savingsVsConventional,
                    savings_percent_vs_baseline=result.deterministic_result.summary.savingsPercentVsBaseline,
                    prediction_horizon_hours=config.prediction_horizon_hours,
                    num_scenarios=config.num_scenarios,
                    risk_aversion=0.5,
                    confidence=result.recommended_actions[0].get("confidence", "high") if result.recommended_actions else "high",
                    num_scenarios_used=result.num_scenarios_used,
                    computation_time_seconds=result.computation_time_seconds,
                    actions_json=first_actions or {}
                )
                session.add(mpc_rec)
                await session.commit()
                logger.info("mpc_recommendation_persisted", id=mpc_rec.id)
            
            logger.info("mpc_optimization_completed", 
                       deterministic_cost=result.deterministic_result.summary.totalCostMpc,
                       expected_cost=result.expected_cost,
                       savings_pct=result.deterministic_result.summary.savingsPercentVsBaseline,
                       recommendations_count=1)
                       
        except Exception as e:
            logger.error("mpc_optimization_hourly_failed", error=str(e))
            # Don't let MPC failures break the scheduler

    async def _daily_backfill_check(self):
        """Verify data completeness for previous day."""
        logger.info("daily_backfill_check_start")
        try:
            job_id = await job_queue.enqueue(
                domain="preprocessing",
                agent="sync_clean",
                action="verify_completeness",
                payload={"date": (datetime.utcnow() - timedelta(days=1)).date().isoformat()},
                priority=3,
            )
            logger.info("daily_backfill_check_enqueued", job_id=job_id)
        except Exception as e:
            logger.error("daily_backfill_check_failed", error=str(e))

    async def _check_model_retrain(self):
        """Check if models need retraining based on drift metrics."""
        logger.info("weekly_model_retrain_check_start")
        # Implementation would check drift metrics, prediction accuracy decay
        logger.info("weekly_model_retrain_check_completed")

    async def _refresh_sigel_data(self):
        """Refresh SIGEL/ANEEL geospatial data."""
        logger.info("sigel_daily_refresh_start")
        try:
            job_id = await job_queue.enqueue(
                domain="data_sourcing",
                agent="sigel_agent",
                action="refresh_all",
                payload={},
                priority=4,
            )
            logger.info("sigel_daily_refresh_enqueued", job_id=job_id)
        except Exception as e:
            logger.error("sigel_daily_refresh_failed", error=str(e))

    async def _push_telemetry_update(self):
        """Push real-time telemetry to WebSocket clients."""
        # This will be called every 30 seconds by the scheduler
        # Actual WebSocket push is handled by the WebSocket endpoint
        pass

    async def _archive_meteo_vintages_6h(self):
        """P4.1: Archive operational meteorological vintages every 6 hours (00z/06z/12z/18z)."""
        logger.info("archive_meteo_vintages_6h_start")
        try:
            from scripts.dev.archive_meteo_runs import archive_operational_meteo_vintages
            res = await archive_operational_meteo_vintages(probe_network=True)
            logger.info("archive_meteo_vintages_6h_completed", count=len(res))
        except Exception as e:
            logger.error("archive_meteo_vintages_6h_failed", error=str(e))

    async def _sync_ons_market_daily(self):
        """P4.2: Sync ONS Market Summary and Constrained-Off Open Data daily at 06:00."""
        logger.info("market_ons_daily_sync_start")
        try:
            from src.agents.market import sync_ons_market_summary, ingest_ons_curtailment_open_data
            async with get_session() as session:
                await sync_ons_market_summary(session)
                await ingest_ons_curtailment_open_data(session)
            logger.info("market_ons_daily_sync_completed")
        except Exception as e:
            logger.error("market_ons_daily_sync_failed", error=str(e))

    async def _sync_ons_pdo_dessem_daily(self):
        """P4.2b: Sync public ONS PDO and DESSEM CMO files after daily publications."""
        logger.info("market_ons_pdo_dessem_daily_sync_start")
        try:
            from src.agents.market import ingest_ons_pdo_dessem, sync_ons_market_summary
            async with get_session() as session:
                result = await ingest_ons_pdo_dessem(session)
                await sync_ons_market_summary(session)
            logger.info("market_ons_pdo_dessem_daily_sync_completed", result=result)
        except Exception as e:
            logger.error("market_ons_pdo_dessem_daily_sync_failed", error=str(e))

    async def _sync_ccee_pld_daily(self):
        """P4.3: Sync CCEE PLD Horario daily at 08:00."""
        logger.info("market_ccee_pld_daily_sync_start")
        try:
            from src.agents.market import ingest_ccee_pld_historical
            async with get_session() as session:
                await ingest_ccee_pld_historical(session)
            logger.info("market_ccee_pld_daily_sync_completed")
        except Exception as e:
            logger.error("market_ccee_pld_daily_sync_failed", error=str(e))

    async def _sync_bbce_forward_daily(self):
        """P4.4: Sync BBCE Forward Curve daily at 10:00 (when credentials exist)."""
        logger.info("market_bbce_daily_sync_start")
        try:
            from src.agents.market import sync_bbce_forward_curve
            async with get_session() as session:
                await sync_bbce_forward_curve(session)
            logger.info("market_bbce_daily_sync_completed")
        except Exception as e:
            logger.error("market_bbce_daily_sync_failed", error=str(e))

    async def _monitor_market_source_freshness(self) -> list[dict]:
        """Active observability check: detects connected MarketSourceHealth rows with age > 6h."""
        from datetime import timezone
        from sqlalchemy import select
        from src.models.database import MarketSourceHealth

        stale: list[dict] = []
        now_utc = datetime.now(timezone.utc)
        try:
            async with get_session() as session:
                rows = (await session.execute(select(MarketSourceHealth))).scalars().all()
                for r in rows:
                    if r.status == "conectado" and r.last_collected_time:
                        col_dt = r.last_collected_time
                        if col_dt.tzinfo is None:
                            col_dt = col_dt.replace(tzinfo=timezone.utc)
                        age_h = round((now_utc - col_dt).total_seconds() / 3600.0, 2)
                        new_freshness = "recente" if age_h <= 6.0 else "defasado"
                        if r.freshness != new_freshness:
                            r.freshness = new_freshness
                        if age_h > 6.0:
                            alert = {
                                "source_key": r.source_key,
                                "display_name": r.display_name,
                                "age_hours": age_h,
                                "threshold_hours": 6.0,
                            }
                            stale.append(alert)
                            logger.warning(
                                "market_source_freshness_stale_alert",
                                source_key=r.source_key,
                                age_hours=age_h,
                                threshold_hours=6.0,
                            )
                await session.commit()
        except Exception as e:
            logger.error("market_source_freshness_watchdog_failed", error=str(e))
        return stale


# Global scheduler instance
pipeline_scheduler = ContinuousPipelineScheduler()
