"""
Hermes Orchestrator - Database Models
SQLAlchemy 2.0 models for jobs, telemetry, agent state, and forecasts.
"""
from datetime import datetime, timezone
from typing import Optional, List
from sqlalchemy import (
    String, Text, Integer, DateTime, JSON, Index, ForeignKey, Enum as SQLEnum, Boolean,
    CheckConstraint, UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
import enum
import uuid
from ulid import ULID


class JobStatus(str, enum.Enum):
    PENDING = "pending"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"
    DEAD = "dead"


class AgentStatus(str, enum.Enum):
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    DOWN = "down"
    STARTING = "starting"


class Base(DeclarativeBase):
    pass


class Job(Base):
    __tablename__ = "jobs"

    id: Mapped[str] = mapped_column(String(26), primary_key=True)  # ULID
    domain: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    agent: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    action: Mapped[str] = mapped_column(String(50), nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False)
    result: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[JobStatus] = mapped_column(
        SQLEnum(JobStatus), nullable=False, default=JobStatus.PENDING, index=True
    )
    priority: Mapped[int] = mapped_column(Integer, default=5)
    depends_on: Mapped[Optional[List[str]]] = mapped_column(JSON, nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    max_retries: Mapped[int] = mapped_column(Integer, default=3)
    timeout_sec: Mapped[int] = mapped_column(Integer, default=300)
    scheduled_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)

    # Relationships
    telemetry: Mapped[List["Telemetry"]] = relationship(back_populates="job", cascade="all, delete-orphan")

    __table_args__ = (
        Index("ix_jobs_status_scheduled", "status", "scheduled_at"),
        Index("ix_jobs_domain_agent", "domain", "agent"),
    )

    def __repr__(self) -> str:
        return f"<Job(id={self.id}, domain={self.domain}, agent={self.agent}, status={self.status.value})>"


class Telemetry(Base):
    __tablename__ = "telemetry"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[str] = mapped_column(String(26), ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    metric: Mapped[str] = mapped_column(String(100), nullable=False)
    value: Mapped[float] = mapped_column(nullable=False)
    tags: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow, index=True)

    job: Mapped["Job"] = relationship(back_populates="telemetry")

    __table_args__ = (
        Index("ix_telemetry_job_metric", "job_id", "metric"),
        Index("ix_telemetry_recorded", "recorded_at"),
    )

    def __repr__(self) -> str:
        return f"<Telemetry(job_id={self.job_id}, metric={self.metric}, value={self.value})>"


class AgentState(Base):
    __tablename__ = "agent_state"

    agent_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    domain: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    status: Mapped[AgentStatus] = mapped_column(
        SQLEnum(AgentStatus), nullable=False, default=AgentStatus.STARTING
    )
    last_heartbeat: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_run: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    consecutive_failures: Mapped[int] = mapped_column(Integer, default=0)
    metadata_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow)

    def __repr__(self) -> str:
        return f"<AgentState(agent_id={self.agent_id}, status={self.status.value})>"


class Forecast(Base):
    __tablename__ = "forecasts"

    id: Mapped[str] = mapped_column(String(26), primary_key=True, default=lambda: str(ULID()))  # ULID
    asset_id: Mapped[str] = mapped_column(
        String(50), nullable=False, index=True, server_default="unknown"
    )
    asset_type: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default="unknown"
    )
    subsystem: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    horizon: Mapped[str] = mapped_column(String(10), nullable=False, index=True)
    model: Mapped[str] = mapped_column(String(50), nullable=False)
    timestamp_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    p10_mw: Mapped[float] = mapped_column(nullable=False)
    p50_mw: Mapped[float] = mapped_column(nullable=False)
    p90_mw: Mapped[float] = mapped_column(nullable=False)
    quantile_loss: Mapped[Optional[float]] = mapped_column(nullable=True)
    metadata_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)

    __table_args__ = (
        Index("ix_forecasts_subsys_horizon_time", "subsystem", "horizon", "timestamp_utc"),
        Index("ix_forecasts_model_time", "model", "timestamp_utc"),
        Index("ix_forecasts_asset_time", "asset_id", "timestamp_utc"),
    )

    def __repr__(self) -> str:
        return f"<Forecast(id={self.id}, asset={self.asset_id}, subsystem={self.subsystem}, horizon={self.horizon}, model={self.model})>"


class RampEvent(Base):
    __tablename__ = "ramp_events"

    id: Mapped[str] = mapped_column(String(26), primary_key=True)  # ULID
    subsystem: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(20), nullable=False)  # RAMP_UP, RAMP_DOWN
    severity: Mapped[str] = mapped_column(String(20), nullable=False)  # NOMINAL, WARNING, CRITICAL
    start_time_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    end_time_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    delta_power_mw: Mapped[float] = mapped_column(nullable=False)
    ramp_rate_mw_min: Mapped[float] = mapped_column(nullable=False)
    primary_driver: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    suggested_actions: Mapped[Optional[List[dict]]] = mapped_column(JSON, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="detected")  # detected, acknowledged, acted_upon
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    asset_id: Mapped[str] = mapped_column(String(50), nullable=True, index=True)

    __table_args__ = (
        Index("ix_ramp_events_subsys_time", "subsystem", "start_time_utc"),
        Index("ix_ramp_events_status", "status"),
    )

    def __repr__(self) -> str:
        return f"<RampEvent(id={self.id}, subsystem={self.subsystem}, type={self.event_type}, severity={self.severity})>"


class Recommendation(Base):
    __tablename__ = "recommendations"

    id: Mapped[str] = mapped_column(String(26), primary_key=True)  # ULID
    ramp_event_id: Mapped[str] = mapped_column(String(26), ForeignKey("ramp_events.id", ondelete="CASCADE"), index=True)
    asset_id: Mapped[str] = mapped_column(String(50), nullable=False)
    asset_name: Mapped[str] = mapped_column(String(100), nullable=False)
    asset_type: Mapped[str] = mapped_column(String(20), nullable=False)  # HYDRO, BESS, THERMAL
    action: Mapped[str] = mapped_column(String(50), nullable=False)  # RAMP_UP, DISCHARGE, etc.
    mw: Mapped[float] = mapped_column(nullable=False)
    response_time_min: Mapped[float] = mapped_column(nullable=False)
    cost_estimate: Mapped[Optional[float]] = mapped_column(nullable=True)
    confidence: Mapped[float] = mapped_column(nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending, executed, cancelled
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    executed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    ramp_event: Mapped["RampEvent"] = relationship(backref="recommendations")

    __table_args__ = (
        Index("ix_recommendations_ramp_event", "ramp_event_id"),
        Index("ix_recommendations_status", "status"),
    )

    def __repr__(self) -> str:
        return f"<Recommendation(id={self.id}, asset={self.asset_name}, mw={self.mw})>"


class MPCRecommendation(Base):
    """MPC Optimization recommendations with economic metrics and scenario analysis."""
    __tablename__ = "mpc_recommendations"

    id: Mapped[str] = mapped_column(String(26), primary_key=True)  # ULID
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    horizon: Mapped[str] = mapped_column(String(20), nullable=False)  # e.g., "1h", "6h"
    source: Mapped[str] = mapped_column(String(50), default="mpc_optimization")
    
    # First-stage recommended actions (robust across scenarios)
    battery_charge_kw: Mapped[Optional[float]] = mapped_column(nullable=True)
    battery_charge_kw_p10: Mapped[Optional[float]] = mapped_column(nullable=True)
    battery_charge_kw_p90: Mapped[Optional[float]] = mapped_column(nullable=True)
    battery_discharge_kw: Mapped[Optional[float]] = mapped_column(nullable=True)
    hydro_turbine_flow_lps: Mapped[Optional[float]] = mapped_column(nullable=True)
    hydro_pump_power_kw: Mapped[Optional[float]] = mapped_column(nullable=True)
    grid_import_kw: Mapped[Optional[float]] = mapped_column(nullable=True)
    grid_import_kw_p10: Mapped[Optional[float]] = mapped_column(nullable=True)
    grid_import_kw_p90: Mapped[Optional[float]] = mapped_column(nullable=True)
    grid_export_kw: Mapped[Optional[float]] = mapped_column(nullable=True)
    
    # Economic metrics
    expected_cost: Mapped[Optional[float]] = mapped_column(nullable=True)
    cost_cvar_95: Mapped[Optional[float]] = mapped_column(nullable=True)
    cost_std: Mapped[Optional[float]] = mapped_column(nullable=True)
    deterministic_cost: Mapped[Optional[float]] = mapped_column(nullable=True)
    savings_vs_baseline: Mapped[Optional[float]] = mapped_column(nullable=True)
    savings_vs_conventional: Mapped[Optional[float]] = mapped_column(nullable=True)
    savings_percent_vs_baseline: Mapped[Optional[float]] = mapped_column(nullable=True)
    
    # MPC configuration used
    prediction_horizon_hours: Mapped[int] = mapped_column(nullable=False)
    num_scenarios: Mapped[int] = mapped_column(nullable=False)
    risk_aversion: Mapped[Optional[float]] = mapped_column(nullable=True)  # 0-1
    
    # Confidence and metadata
    confidence: Mapped[str] = mapped_column(String(20), default="high")  # high, medium, low
    num_scenarios_used: Mapped[int] = mapped_column(nullable=False)
    computation_time_seconds: Mapped[float] = mapped_column(nullable=False)
    
    # Full actions JSON for frontend
    actions_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow, index=True)

    __table_args__ = (
        Index("ix_mpc_recommendations_source", "source"),
    )

    def __repr__(self) -> str:
        return f"<MPCRecommendation(id={self.id}, timestamp={self.timestamp}, cost={self.expected_cost})>"


class GridBottleneck(Base):
    """Grid N-1 contingency bottlenecks"""

    __tablename__ = "grid_bottlenecks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    element_id: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    element_type: Mapped[str] = mapped_column(String(20), nullable=False)  # line | transformer
    voltage_kv: Mapped[int] = mapped_column(Integer, nullable=False)
    loading_pct: Mapped[float] = mapped_column(nullable=False)
    contingency_element: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    severity: Mapped[str] = mapped_column(String(20), nullable=False)
    subsystem: Mapped[str] = mapped_column(String(10), nullable=False, index=True)
    forecast_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    scenario: Mapped[str] = mapped_column(String(10), nullable=False)  # P50 | P90
    extra_metadata: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    __table_args__ = (
        Index("idx_bottlenecks_lookup", "subsystem", "forecast_timestamp", "scenario"),
        Index("idx_bottlenecks_severity", "severity"),
    )


class MeteoCheckpoint(Base):
    """Checkpoint tracking for meteorological data ingestion"""

    __tablename__ = "meteo_checkpoints"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    last_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    records_fetched: Mapped[int] = mapped_column(Integer, default=0)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    __table_args__ = (
        Index("idx_meteo_checkpoint_source_time", "source", "last_timestamp"),
    )


class DataSourceFile(Base):
    """Immutable provenance record for a downloaded source-file version."""

    __tablename__ = "data_source_files"

    id: Mapped[str] = mapped_column(String(26), primary_key=True)  # ULID
    dataset_key: Mapped[str] = mapped_column(String(100), nullable=False)
    resource_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    source_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    source_row_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    source_updated_at_raw: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    source_time_basis: Mapped[str] = mapped_column(
        String(40), nullable=False, default="unconfirmed"
    )
    load_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="downloaded", index=True
    )
    metadata_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    observations: Mapped[List["GenerationObservation"]] = relationship(
        back_populates="source_file"
    )
    load_observations: Mapped[List["LoadObservation"]] = relationship(
        back_populates="source_file"
    )

    __table_args__ = (
        UniqueConstraint(
            "dataset_key", "sha256", name="uq_data_source_files_dataset_sha256"
        ),
        CheckConstraint("file_size_bytes >= 0", name="ck_data_source_files_size_nonnegative"),
        CheckConstraint(
            "source_row_count IS NULL OR source_row_count >= 0",
            name="ck_data_source_files_rows_nonnegative",
        ),
        Index("ix_data_source_files_dataset_status", "dataset_key", "load_status"),
    )


class GenerationObservation(Base):
    """Curated hourly generation observation, versioned by source-file hash."""

    __tablename__ = "generation_observations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_file_id: Mapped[str] = mapped_column(
        String(26), ForeignKey("data_source_files.id", ondelete="RESTRICT"), nullable=False
    )
    source_timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), nullable=False
    )
    subsystem: Mapped[str] = mapped_column(String(10), nullable=False)
    technology: Mapped[str] = mapped_column(String(30), nullable=False)
    aggregation_level: Mapped[str] = mapped_column(String(40), nullable=False)
    transform_version: Mapped[str] = mapped_column(String(40), nullable=False)
    value_mwmed: Mapped[Optional[float]] = mapped_column(nullable=True)
    source_component_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    missing_component_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    negative_component_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    quality_status: Mapped[str] = mapped_column(String(20), nullable=False)
    quality_flags: Mapped[List[str]] = mapped_column(JSON, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    source_file: Mapped["DataSourceFile"] = relationship(back_populates="observations")

    __table_args__ = (
        UniqueConstraint(
            "source_file_id",
            "source_timestamp",
            "subsystem",
            "technology",
            "aggregation_level",
            "transform_version",
            name="uq_generation_observations_source_time_series_version",
        ),
        CheckConstraint(
            "source_component_count >= 0",
            name="ck_generation_observations_source_components_nonnegative",
        ),
        CheckConstraint(
            "missing_component_count >= 0 AND missing_component_count <= source_component_count",
            name="ck_generation_observations_missing_components_valid",
        ),
        CheckConstraint(
            "negative_component_count >= 0 AND negative_component_count <= source_component_count",
            name="ck_generation_observations_negative_components_valid",
        ),
        CheckConstraint(
            "quality_status IN ('complete', 'incomplete')",
            name="ck_generation_observations_quality_status",
        ),
        Index(
            "ix_generation_observations_lookup",
            "subsystem",
            "technology",
            "source_timestamp",
        ),
        Index(
            "ix_generation_observations_source_time",
            "source_file_id",
            "source_timestamp",
        ),
    )


class ValidationRun(Base):
    """Record of one execution of the multi-source validation contract."""

    __tablename__ = "validation_runs"

    id: Mapped[str] = mapped_column(String(26), primary_key=True)  # ULID
    dataset_key: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    contract_version: Mapped[str] = mapped_column(String(40), nullable=False)
    # Configuração congelada da rodada (ex: definição de rampa/limiar — F1.5).
    config_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    finished_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    checks_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    passed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    __table_args__ = (
        Index("ix_validation_runs_dataset_time", "dataset_key", "started_at"),
    )


class LoadObservation(Base):
    """Curated demand observation by voltage level and consumer class."""

    __tablename__ = "load_observations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_file_id: Mapped[str] = mapped_column(
        String(26), ForeignKey("data_source_files.id", ondelete="RESTRICT"), nullable=False
    )
    source_timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), nullable=False
    )
    subsystem: Mapped[str] = mapped_column(String(10), nullable=False)
    voltage_level: Mapped[str] = mapped_column(String(10), nullable=False)  # AT, MT, BT
    consumer_class: Mapped[str] = mapped_column(
        String(30), nullable=False
    )  # industrial, comercial, residencial, evento, outro
    aggregation_level: Mapped[str] = mapped_column(String(40), nullable=False)
    transform_version: Mapped[str] = mapped_column(String(40), nullable=False)
    value_mwmed: Mapped[Optional[float]] = mapped_column(nullable=True)
    source_component_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    missing_component_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    negative_component_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    quality_status: Mapped[str] = mapped_column(String(20), nullable=False)
    quality_flags: Mapped[List[str]] = mapped_column(JSON, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    source_file: Mapped["DataSourceFile"] = relationship(back_populates="load_observations")

    __table_args__ = (
        UniqueConstraint(
            "source_file_id",
            "source_timestamp",
            "subsystem",
            "voltage_level",
            "consumer_class",
            "aggregation_level",
            name="uq_load_observations_source_time_series",
        ),
        CheckConstraint(
            "quality_status IN ('complete', 'incomplete')",
            name="ck_load_observations_quality_status",
        ),
        Index(
            "ix_load_observations_lookup",
            "subsystem",
            "voltage_level",
            "consumer_class",
            "source_timestamp",
        ),
    )


# ──────────────────────────────────────────────────────────────
# NZB — NetZero Brasil Platform Models
# ──────────────────────────────────────────────────────────────

class NZBScenario(Base):
    """Cenários da plataforma NetZero Brasil ingeridos."""
    __tablename__ = "nzb_scenarios"

    id: Mapped[str] = mapped_column(String(26), primary_key=True, default=lambda: str(ULID()))  # ULID
    scenario_id: Mapped[str] = mapped_column(String(40), nullable=False, unique=True, index=True)
    scenario_name: Mapped[str] = mapped_column(String(255), nullable=False)
    n_rows: Mapped[int] = mapped_column(Integer, nullable=False)
    imported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    source_file_id: Mapped[str] = mapped_column(
        String(26), ForeignKey("data_source_files.id", ondelete="RESTRICT"), nullable=False
    )
    stored_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="staged", index=True
    )  # staged|cleaned|analysed|used
    metadata_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    source_file: Mapped["DataSourceFile"] = relationship()

    __table_args__ = (
        UniqueConstraint("scenario_id", name="uq_nzb_scenarios_scenario_id"),
    )

    def __repr__(self) -> str:
        return f"<NZBScenario(id={self.id}, scenario_id={self.scenario_id[:8]}..., name={self.scenario_name[:40]})>"


class NZBScenarioSelection(Base):
    """Os 39 parâmetros (IDs 1-39) e suas opções por cenário NZB."""
    __tablename__ = "nzb_scenario_selections"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    scenario_id: Mapped[str] = mapped_column(
        String(40), ForeignKey("nzb_scenarios.scenario_id", ondelete="CASCADE"), nullable=False, index=True
    )
    parameter_id: Mapped[str] = mapped_column(String(10), nullable=False)  # '1'..'39'
    option_code: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    option_value: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)

    __table_args__ = (
        UniqueConstraint("scenario_id", "parameter_id", name="uq_nzb_scenario_selections_scenario_param"),
        Index("ix_nzb_scenario_selections_param", "parameter_id"),
    )

    def __repr__(self) -> str:
        return f"<NZBScenarioSelection(scenario={self.scenario_id[:8]}..., param={self.parameter_id}, option={self.option_code})>"


class NZBOverview(Base):
    """Indicadores-síntese por cenário × território (BR + 27 UFs)."""
    __tablename__ = "nzb_overview"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    scenario_id: Mapped[str] = mapped_column(
        String(40), ForeignKey("nzb_scenarios.scenario_id", ondelete="CASCADE"), nullable=False, index=True
    )
    territory: Mapped[str] = mapped_column(String(5), nullable=False, index=True)  # 'BR' ou UF
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    accumulated_emissions_h: Mapped[Optional[float]] = mapped_column(nullable=True)
    gdp_growth: Mapped[Optional[float]] = mapped_column(nullable=True)
    energy_cost_ratio: Mapped[Optional[float]] = mapped_column(nullable=True)
    income_per_job: Mapped[Optional[float]] = mapped_column(nullable=True)
    employed_pop: Mapped[Optional[float]] = mapped_column(nullable=True)
    land_use_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    metadata_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    __table_args__ = (
        UniqueConstraint("scenario_id", "territory", name="uq_nzb_overview_scenario_territory"),
        Index("ix_nzb_overview_year", "year"),
    )

    def __repr__(self) -> str:
        return f"<NZBOverview(scenario={self.scenario_id[:8]}..., territory={self.territory}, year={self.year})>"


class NZBCapacitySeries(Base):
    """Expansão de capacidade por tecnologia (núcleo F1 - validação operacional)."""
    __tablename__ = "nzb_capacity_series"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    scenario_id: Mapped[str] = mapped_column(
        String(40), ForeignKey("nzb_scenarios.scenario_id", ondelete="CASCADE"), nullable=False, index=True
    )
    subsystem: Mapped[str] = mapped_column(String(10), nullable=False, index=True)  # NE, etc.
    technology: Mapped[str] = mapped_column(String(30), nullable=False, index=True)  # wind|solar|battery|gas|hydro|...
    year: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    installed_capacity_mw: Mapped[Optional[float]] = mapped_column(nullable=True)
    generation_mwh: Mapped[Optional[float]] = mapped_column(nullable=True)
    capacity_additions_mw: Mapped[Optional[float]] = mapped_column(nullable=True)

    __table_args__ = (
        UniqueConstraint(
            "scenario_id", "subsystem", "technology", "year", name="uq_nzb_capacity_series_scenario_tech_year"
        ),
        Index("ix_nzb_capacity_series_scenario_tech", "scenario_id", "technology"),
    )

    def __repr__(self) -> str:
        return f"<NZBCapacitySeries(scenario={self.scenario_id[:8]}..., tech={self.technology}, year={self.year}, cap={self.installed_capacity_mw})>"


class NZBNetRamp(Base):
    """Projeção de rampa líquida por cenário (núcleo F2 - curva do pato + BESS)."""
    __tablename__ = "nzb_net_ramp"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    scenario_id: Mapped[str] = mapped_column(
        String(40), ForeignKey("nzb_scenarios.scenario_id", ondelete="CASCADE"), nullable=False, index=True
    )
    subsystem: Mapped[str] = mapped_column(String(10), nullable=False, index=True)
    horizon_year: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    hour_of_day: Mapped[int] = mapped_column(Integer, nullable=False)  # 0..23
    g_solar_mw: Mapped[Optional[float]] = mapped_column(nullable=True)
    g_wind_mw: Mapped[Optional[float]] = mapped_column(nullable=True)
    carga_mw: Mapped[Optional[float]] = mapped_column(nullable=True)
    net_ramp_mw: Mapped[Optional[float]] = mapped_column(nullable=True)
    metadata_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    __table_args__ = (
        UniqueConstraint(
            "scenario_id", "subsystem", "horizon_year", "hour_of_day", name="uq_nzb_net_ramp_scenario_hour"
        ),
    )

    def __repr__(self) -> str:
        return f"<NZBNetRamp(scenario={self.scenario_id[:8]}..., year={self.horizon_year}, h={self.hour_of_day}, net_ramp={self.net_ramp_mw})>"


class NZBCrosswalkZone(Base):
    """Mapeamento 27 zonas administrativas NZB ↔ subsistemas SIN/UF."""
    __tablename__ = "nzb_crosswalk_zone"

    nzb_zone_admin: Mapped[str] = mapped_column(String(30), primary_key=True)
    nzb_basin: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    sin_subsystem: Mapped[str] = mapped_column(String(10), nullable=False, index=True)
    uf: Mapped[Optional[str]] = mapped_column(String(5), nullable=True, index=True)
    mac_from_sin: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    __table_args__ = (
        Index("ix_nzb_crosswalk_sin", "sin_subsystem"),
        Index("ix_nzb_crosswalk_uf", "uf"),
    )

    def __repr__(self) -> str:
        return f"<NZBCrosswalkZone(admin={self.nzb_zone_admin}, sin={self.sin_subsystem}, uf={self.uf})>"



class SINZone(Base):
    """As 7 zonas de transmissão equivalentes do modelo MACRO / ONS (E005, Mass Report Fig. 65)."""
    __tablename__ = "sin_zones"

    id: Mapped[str] = mapped_column(String(10), primary_key=True)  # N, NE, SE, S, ITA, BM, IMP
    name: Mapped[str] = mapped_column(String(50), nullable=False)
    zone_type: Mapped[str] = mapped_column(String(20), nullable=False)  # SUBSYSTEM | INTERCONNECTION_HUB | GENERATION_HUB
    inertia_constant_h: Mapped[float] = mapped_column(nullable=False, default=4.5)
    max_export_mw: Mapped[float] = mapped_column(nullable=False)
    max_import_mw: Mapped[float] = mapped_column(nullable=False)

    def __repr__(self) -> str:
        return f"<SINZone(id={self.id}, name={self.name}, type={self.zone_type})>"


class SINIntertie(Base):
    """Troncos de intercâmbio entre as 7 zonas do SIN (Mass Report Tables 45-47, pp. 142-146)."""
    __tablename__ = "sin_interties"

    id: Mapped[str] = mapped_column(String(50), primary_key=True)  # FNIMP, FNEN, FNESE, FNS, RSUL, FSUL, FITSE, FBMSE
    from_zone: Mapped[str] = mapped_column(String(10), ForeignKey("sin_zones.id"), nullable=False, index=True)
    to_zone: Mapped[str] = mapped_column(String(10), ForeignKey("sin_zones.id"), nullable=False, index=True)
    voltage_kv: Mapped[int] = mapped_column(Integer, nullable=False)  # 500, 765, 800 (HVDC)
    capacity_mw: Mapped[float] = mapped_column(nullable=False)
    ptdf_factor_ne_export: Mapped[float] = mapped_column(nullable=False, default=0.0)  # sensibilidade nó IMP / escoamento NE

    def __repr__(self) -> str:
        return f"<SINIntertie(id={self.id}, {self.from_zone}->{self.to_zone}, cap={self.capacity_mw} MW)>"


class HydroBasinZone(Base):
    """As 15 bacias hidrográficas implementadas no MACRO (E004, Mass Report p. 22 / Table 67 p. 275; nota E003 16 bacias na Table 39 p. 125)."""
    __tablename__ = "hydro_basin_zones"

    id: Mapped[str] = mapped_column(String(30), primary_key=True)  # bacia_amazonas, bacia_sao_francisco, ...
    display_name: Mapped[str] = mapped_column(String(100), nullable=False)
    subsystem: Mapped[str] = mapped_column(String(10), nullable=False, index=True)
    installed_capacity_gw: Mapped[float] = mapped_column(nullable=False)
    storage_capacity_hm3: Mapped[float] = mapped_column(nullable=False)
    min_ecological_flow_m3s: Mapped[float] = mapped_column(nullable=False)
    max_ramp_rate_mw_h: Mapped[float] = mapped_column(nullable=False)

    def __repr__(self) -> str:
        return f"<HydroBasinZone(id={self.id}, subsystem={self.subsystem}, cap={self.installed_capacity_gw} GW)>"


class UserRole(str, enum.Enum):
    ADMIN = "admin"
    OPERATOR = "operator"
    VIEWER = "viewer"
    SERVICE = "service"  # For service-to-service communication


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    role: Mapped[UserRole] = mapped_column(SQLEnum(UserRole), default=UserRole.VIEWER, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_superuser: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_login: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow)

    def __repr__(self) -> str:
        return f"<User(id={self.id}, email={self.email}, role={self.role.value})>"


class TokenBlacklist(Base):
    __tablename__ = "token_blacklist"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    token_jti: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)

    __table_args__ = (
        Index("ix_token_blacklist_expires", "expires_at"),
    )

    def __repr__(self) -> str:
        return f"<TokenBlacklist(jti={self.token_jti[:10]}..., expires={self.expires_at})>"

class EvaluationMetricsSnapshot(Base):
    """Snapshot persistido de metricas do holdout e auditoria cientifica (Single Source of Truth)."""
    __tablename__ = "evaluation_metrics_snapshots"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    run_tag: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    n_holdout_hours: Mapped[int] = mapped_column(Integer, nullable=False)
    n_ramp_events: Mapped[int] = mapped_column(Integer, nullable=False)
    n_onset_window_pm3h: Mapped[int] = mapped_column(Integer, nullable=False)
    n_duration_envelope_pm1h: Mapped[int] = mapped_column(Integer, nullable=False)
    n_overlap_up_down_hours: Mapped[int] = mapped_column(Integer, nullable=False)
    global_metrics_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    ramp_metrics_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    contingency_metrics_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    conditional_coverage_json: Mapped[dict] = mapped_column(JSON, nullable=False)

    def __repr__(self) -> str:
        return f"<EvaluationMetricsSnapshot(tag={self.run_tag}, holdout_hours={self.n_holdout_hours})>"


class HourlyNetRampSnapshot(Base):
    """Snapshot horario materializado de rampa liquida (net = (wind + solar + hydro) - load) para /system/net-ramp < 50 ms (Sec. 3H)."""
    __tablename__ = "hourly_net_ramp_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    subsystem: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    source_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    wind_mwmed: Mapped[Optional[float]] = mapped_column(nullable=True)
    solar_mwmed: Mapped[Optional[float]] = mapped_column(nullable=True)
    hydro_mwmed: Mapped[Optional[float]] = mapped_column(nullable=True)
    load_mwmed: Mapped[Optional[float]] = mapped_column(nullable=True)
    net_mwmed: Mapped[Optional[float]] = mapped_column(nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )

    __table_args__ = (
        UniqueConstraint("subsystem", "source_timestamp", name="uq_hourly_net_ramp_subsys_ts"),
        Index("ix_hourly_net_ramp_subsys_ts", "subsystem", "source_timestamp"),
    )

    def __repr__(self) -> str:
        return f"<HourlyNetRampSnapshot(subsystem={self.subsystem}, ts={self.source_timestamp}, net={self.net_mwmed})>"



# ========== Market Domain Models (F1-T3 — Aditivos) ==========

class MarketPrice(Base):
    """
    Preços oficiais de mercado (PLD_HORARIO, PLD_SOMBRA — CCEE Dados Abertos) com contrato
    obrigatório de metadados de tempo real (event_time, publish_time, collected_time,
    source_version, freshness, license).
    """
    __tablename__ = "market_prices"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    submarket: Mapped[str] = mapped_column(String(20), nullable=False, index=True)  # SE_CO, S, NE, N
    price_type: Mapped[str] = mapped_column(String(30), nullable=False, index=True)  # PLD_HORARIO, PLD_SOMBRA
    value_brl_mwh: Mapped[float] = mapped_column(nullable=False)
    unit: Mapped[str] = mapped_column(String(20), nullable=False, server_default="R$/MWh")
    event_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    publish_time: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    collected_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    source_version: Mapped[str] = mapped_column(String(100), nullable=False)
    source_name: Mapped[str] = mapped_column(String(100), nullable=False, server_default="CCEE Dados Abertos")
    source_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    sha256: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    timezone_basis: Mapped[str] = mapped_column(String(40), nullable=False, server_default="America/Sao_Paulo")
    license: Mapped[str] = mapped_column(String(120), nullable=False, server_default="CC-BY-4.0 CCEE Dados Abertos")
    quality_status: Mapped[str] = mapped_column(String(30), nullable=False, server_default="complete")
    freshness: Mapped[str] = mapped_column(String(20), nullable=False, server_default="recente")
    metadata_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    quantiles_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)

    __table_args__ = (
        UniqueConstraint("submarket", "price_type", "event_time", "source_version", name="uq_market_prices_sub_type_ts_ver"),
        Index("ix_market_prices_sub_ts", "submarket", "event_time"),
    )


class MarketForwardCurve(Base):
    """Curva forward comercial (BBCE Connect / Dcide) — permanece vazia até credencial comercial ativa."""
    __tablename__ = "market_forward"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    submarket: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    product_code: Mapped[str] = mapped_column(String(50), nullable=False, index=True)  # CON, INC50, etc.
    tenor_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    tenor_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    price_brl_mwh: Mapped[float] = mapped_column(nullable=False)
    event_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    publish_time: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    collected_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    source_version: Mapped[str] = mapped_column(String(100), nullable=False)
    source_name: Mapped[str] = mapped_column(String(100), nullable=False, server_default="BBCE Connect")
    freshness: Mapped[str] = mapped_column(String(20), nullable=False, server_default="indisponivel")
    license: Mapped[str] = mapped_column(String(120), nullable=False, server_default="Comercial Restrita")


class CurtailmentEvent(Base):
    """ONS constrained-off event with raw reason, operating curves, and claim status."""
    __tablename__ = "curtailment_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    subsystem: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    source_type: Mapped[str] = mapped_column(String(20), nullable=False, index=True)  # WIND, SOLAR
    plant_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    ceg: Mapped[Optional[str]] = mapped_column(String(40), nullable=True, index=True)
    reason_code: Mapped[str] = mapped_column(String(40), nullable=False)  # ENERGETICO, PARECER_ACESSO, CONFIABILIDADE, INDISPONIBILIDADE_EXTERNA
    reason_code_raw: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)  # ENE, PAR, CNF, REL
    curtailed_mwmed: Mapped[float] = mapped_column(nullable=False)
    available_mwmed: Mapped[Optional[float]] = mapped_column(nullable=True)
    limited_mwmed: Mapped[Optional[float]] = mapped_column(nullable=True)
    verified_mwmed: Mapped[Optional[float]] = mapped_column(nullable=True)
    event_duration_minutes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    restriction_origin: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    restriction_description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    connection_point: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    compensation_regime: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    eligibility_status: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    eligibility_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    non_reimbursable_mwh: Mapped[Optional[float]] = mapped_column(nullable=True)
    reimbursable_mwh: Mapped[Optional[float]] = mapped_column(nullable=True)
    access_restriction: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    technical_noncompliance: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    event_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    publish_time: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    collected_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    source_version: Mapped[str] = mapped_column(String(100), nullable=False)
    sha256: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    freshness: Mapped[str] = mapped_column(String(20), nullable=False, server_default="recente")


class MarketAssetCatalog(Base):
    """Catálogo regulatório de usinas (ANEEL SIGA / ONS) separado da telemetria operacional."""
    __tablename__ = "asset_catalog"

    ceg: Mapped[str] = mapped_column(String(40), primary_key=True)
    plant_name: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    subsystem: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    uf: Mapped[Optional[str]] = mapped_column(String(5), nullable=True, index=True)
    source_type: Mapped[str] = mapped_column(String(30), nullable=False, index=True)  # WIND, SOLAR, HYDRO, THERMAL, BESS
    operation_phase: Mapped[str] = mapped_column(String(40), nullable=False, server_default="Operação")
    granted_capacity_kw: Mapped[float] = mapped_column(nullable=False)
    supervised_capacity_kw: Mapped[Optional[float]] = mapped_column(nullable=True)
    latitude: Mapped[Optional[float]] = mapped_column(nullable=True)
    longitude: Mapped[Optional[float]] = mapped_column(nullable=True)
    event_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    publish_time: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    collected_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    source_version: Mapped[str] = mapped_column(String(100), nullable=False)
    source_name: Mapped[str] = mapped_column(String(100), nullable=False, server_default="ANEEL SIGA")
    license: Mapped[str] = mapped_column(String(120), nullable=False, server_default="Dados Abertos ANEEL")
    freshness: Mapped[str] = mapped_column(String(20), nullable=False, server_default="recente")


class MarketSourceHealth(Base):
    """Estado auditável de cada fonte de dados do módulo Mercado (Dashboard 13 — Fontes e Qualidade)."""
    __tablename__ = "source_health"

    source_key: Mapped[str] = mapped_column(String(60), primary_key=True)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    category: Mapped[str] = mapped_column(String(50), nullable=False)  # observacao_operacional, programacao_operador, previsao_meteorologica, preco_oficial, curva_comercial
    provider_org: Mapped[str] = mapped_column(String(80), nullable=False)
    cadence_expected: Mapped[str] = mapped_column(String(60), nullable=False)
    requires_credentials: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    credential_env_var: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    credential_configured: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False)  # conectado, em_preparacao, atrasado, falha
    freshness: Mapped[str] = mapped_column(String(20), nullable=False)  # recente, atrasado, revisado, indisponivel
    last_event_time: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_publish_time: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_collected_time: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    source_version: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    license: Mapped[str] = mapped_column(String(140), nullable=False)
    official_url: Mapped[str] = mapped_column(Text, nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )



class MeteoRunArchive(Base):
    """Arquivo imutável de runs meteorológicos por vintage (F3-T1: ECMWF Open Data, NOAA GFS, GOES-19/18)."""
    __tablename__ = "meteo_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    provider: Mapped[str] = mapped_column(String(40), nullable=False, index=True)  # ECMWF_OPEN_DATA, NOAA_GFS, GOES_19_EAST, GOES_18_WEST
    cycle_utc: Mapped[str] = mapped_column(String(30), nullable=False, index=True)  # ex: 2026-11-01T00:00:00Z (00z/06z/12z/18z)
    previous_cycle_utc: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    ensemble_member_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    product_name: Mapped[str] = mapped_column(String(80), nullable=False)
    subsystem_scope: Mapped[str] = mapped_column(String(30), nullable=False, server_default="ALL")
    event_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    publish_time: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    collected_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    source_version: Mapped[str] = mapped_column(String(100), nullable=False)
    source_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    archive_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    license: Mapped[str] = mapped_column(String(120), nullable=False, server_default="ECMWF CC-BY-4.0 / NOAA Public Domain")
    freshness: Mapped[str] = mapped_column(String(20), nullable=False, server_default="recente")
    metadata_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)

    __table_args__ = (
        UniqueConstraint("provider", "cycle_utc", "product_name", "sha256", name="uq_meteo_runs_prov_cycle_prod_sha"),
        Index("ix_meteo_runs_provider_event", "provider", "event_time"),
    )


class MarketDecisionJournalEntry(Base):
    """Diário auditável de decisão operacional/comercial do Mercado (F5-T3 — Dashboard 12)."""
    __tablename__ = "market_decision_journal"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    subsystem: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    alert_category: Mapped[str] = mapped_column(String(40), nullable=False)  # RAMPA_LIQUIDA, PRECO_PLD, CURTAILMENT, BESS_RESERVA
    trigger_reference: Mapped[str] = mapped_column(String(120), nullable=False)
    action_taken: Mapped[str] = mapped_column(Text, nullable=False)
    responsible_operator: Mapped[str] = mapped_column(String(80), nullable=False)
    observed_outcome: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    snapshot_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    sha256_snapshot: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    event_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )


class MarketHydrology(Base):
    """Hidrologia oficial ONS (EAR, ENA, CMO por subsistema) — Dashboard 5 e Dashboard 2."""
    __tablename__ = "market_hydrology"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    subsystem: Mapped[str] = mapped_column(String(20), nullable=False, index=True)  # SE, S, NE, N
    event_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    ear_pct: Mapped[float] = mapped_column(nullable=False)  # Energia Armazenada (% do reservatório máximo)
    ear_mwmes: Mapped[Optional[float]] = mapped_column(nullable=True)  # MWmês armazenados
    ena_mwmed: Mapped[float] = mapped_column(nullable=False)  # Energia Natural Afluente (MWmed)
    ena_pct_mlt: Mapped[float] = mapped_column(nullable=False)  # % da Média de Longo Termo
    cmo_brl_mwh: Mapped[Optional[float]] = mapped_column(nullable=True)  # Custo Marginal de Operação oficial ONS (R$/MWh)
    forecast_ear_pct: Mapped[Optional[float]] = mapped_column(nullable=True)
    forecast_ena_mwmed: Mapped[Optional[float]] = mapped_column(nullable=True)
    forecast_ena_pct_mlt: Mapped[Optional[float]] = mapped_column(nullable=True)
    forecast_source_version: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    source_version: Mapped[str] = mapped_column(String(100), nullable=False, server_default="ons-ear-ena-v1")
    sha256: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    freshness: Mapped[str] = mapped_column(String(20), nullable=False, server_default="recente")
    collected_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )

    __table_args__ = (
        UniqueConstraint("subsystem", "event_time", name="uq_market_hydrology_sub_event"),
        Index("ix_market_hydrology_sub_time", "subsystem", "event_time"),
    )


class MarketPortfolioContract(Base):
    """Contratos de carteira para simulação de exposição CCEE, risco e mark-to-market — Dashboard 6 e 9."""
    __tablename__ = "market_portfolio_contracts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    contract_name: Mapped[str] = mapped_column(String(120), nullable=False)
    contract_type: Mapped[str] = mapped_column(String(40), nullable=False)  # PPA_SOLAR, PPA_WIND, PPA_HYDRO, ACL_COMPRA, ACL_VENDA, CCEAR
    subsystem: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    volume_mwmed: Mapped[float] = mapped_column(nullable=False)  # Volume contratado em MWmédio
    strike_price_brl_mwh: Mapped[float] = mapped_column(nullable=False)  # Preço base do contrato R$/MWh
    start_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    end_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    counterparty: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    flexibility_pct: Mapped[float] = mapped_column(nullable=False, default=0.0)  # Tolerância modulação ±%
    hourly_profile_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )


class MarketRetailTariff(Base):
    """Tarifas homologadas ANEEL por distribuidora e histórico de bandeiras — Dashboard 11."""
    __tablename__ = "market_retail_tariffs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    distributor_code: Mapped[str] = mapped_column(String(30), nullable=False, index=True)  # CPFL_PAULISTA, ENEL_SP, CEMIG, COPEL, COELBA, etc.
    distributor_name: Mapped[str] = mapped_column(String(120), nullable=False)
    subsystem: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    uf: Mapped[str] = mapped_column(String(5), nullable=False)
    consumer_class: Mapped[str] = mapped_column(String(40), nullable=False)  # A4_VERDE, A4_AZUL, A3_AZUL, B3_COMERCIAL
    tusd_ponta_mwh: Mapped[float] = mapped_column(nullable=False)  # R$/MWh
    tusd_fora_ponta_mwh: Mapped[float] = mapped_column(nullable=False)  # R$/MWh
    te_ponta_mwh: Mapped[float] = mapped_column(nullable=False)  # R$/MWh
    te_fora_ponta_mwh: Mapped[float] = mapped_column(nullable=False)  # R$/MWh
    bandeira_vigente: Mapped[str] = mapped_column(String(30), nullable=False, server_default="VERDE")
    adicional_bandeira_mwh: Mapped[float] = mapped_column(nullable=False, server_default="0.0")
    event_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    source_name: Mapped[str] = mapped_column(String(100), nullable=False, server_default="ANEEL Tarifas Homologadas")


class MarketOperatorSchedule(Base):
    """Observed operator schedules from public ONS PDO/DESSEM datasets."""
    __tablename__ = "market_operator_schedules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    operator: Mapped[str] = mapped_column(String(20), nullable=False, index=True)  # ONS, CCEE
    schedule_type: Mapped[str] = mapped_column(String(30), nullable=False, index=True)  # PDO, DESSEM
    subsystem: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    metric_code: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    asset_code: Mapped[str] = mapped_column(String(100), nullable=False, server_default="SUBSYSTEM")
    asset_name: Mapped[Optional[str]] = mapped_column(String(250), nullable=True)
    asset_type: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)  # WIND, SOLAR, HYDRO, THERMAL
    period_number: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    value: Mapped[float] = mapped_column(nullable=False)
    unit: Mapped[str] = mapped_column(String(20), nullable=False)
    event_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    publish_time: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    collected_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    source_version: Mapped[str] = mapped_column(String(150), nullable=False)
    source_name: Mapped[str] = mapped_column(String(100), nullable=False, server_default="ONS Dados Abertos")
    source_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    sha256: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    freshness: Mapped[str] = mapped_column(String(20), nullable=False, server_default="recente")
    metadata_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)

    __table_args__ = (
        UniqueConstraint(
            "operator", "schedule_type", "subsystem", "metric_code", "asset_code",
            "event_time", "source_version", name="uq_market_operator_schedule_versioned",
        ),
        Index("ix_market_operator_schedule_lookup", "operator", "schedule_type", "subsystem", "event_time"),
    )


class SubstationVerticalLoad(Base):
    """Substation import/export telemetry used to detect reverse flow and MMGD pressure."""
    __tablename__ = "substation_vertical_load"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    substation_code: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    substation_name: Mapped[str] = mapped_column(String(160), nullable=False)
    subsystem: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    event_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    net_load_mw: Mapped[float] = mapped_column(nullable=False)
    embedded_generation_mw: Mapped[Optional[float]] = mapped_column(nullable=True)
    reverse_flow: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    source_version: Mapped[str] = mapped_column(String(100), nullable=False)
    source_name: Mapped[str] = mapped_column(String(100), nullable=False)
    collected_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    metadata_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)

    __table_args__ = (
        UniqueConstraint("substation_code", "event_time", "source_version", name="uq_substation_vertical_load_versioned"),
    )


class BessOptimizationRun(Base):
    """Persisted input/output snapshot for a BESS optimization run."""
    __tablename__ = "bess_optimization_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    subsystem: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    model_version: Mapped[str] = mapped_column(String(80), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="completed")
    input_snapshot_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    dispatch_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    revenue_breakdown_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    objective_value_brl: Mapped[Optional[float]] = mapped_column(nullable=True)
    perfect_foresight_capture_pct: Mapped[Optional[float]] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc), index=True
    )


class MeteoBasinVintage(Base):
    """Weather/hydrology forecast values by basin and immutable model cycle."""
    __tablename__ = "meteo_basin_vintages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    basin_id: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    provider: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    cycle_utc: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    target_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    variable: Mapped[str] = mapped_column(String(40), nullable=False)
    value: Mapped[float] = mapped_column(nullable=False)
    unit: Mapped[str] = mapped_column(String(20), nullable=False)
    source_version: Mapped[str] = mapped_column(String(100), nullable=False)
    source_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    sha256: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    collected_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    metadata_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)

    __table_args__ = (
        UniqueConstraint("basin_id", "provider", "cycle_utc", "target_time", "variable", name="uq_meteo_basin_vintage_value"),
        Index("ix_meteo_basin_vintage_lookup", "basin_id", "target_time", "variable"),
    )


class ModelSkillScoreboard(Base):
    """Out-of-sample skill metrics and validation-gate state by model/window."""
    __tablename__ = "model_skill_scoreboard"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    model_key: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    target_key: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    subsystem: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    window_days: Mapped[int] = mapped_column(Integer, nullable=False)
    period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    metrics_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    gate_status: Mapped[str] = mapped_column(String(30), nullable=False, default="pending")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )

    __table_args__ = (
        UniqueConstraint(
            "model_key", "target_key", "subsystem", "window_days", "period_start", "period_end",
            name="uq_model_skill_scoreboard_window",
        ),
    )
