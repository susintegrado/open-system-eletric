"""
Hermes Orchestrator - Configuration Settings
"""
import os
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


_PROJECT_ROOT: Path = Path(__file__).resolve().parents[1]
_SAFE_DB_PATH: Path = Path.home() / ".energetico" / "jobs.db"
_DEFAULT_DB_PATH: Path = _SAFE_DB_PATH if _SAFE_DB_PATH.exists() else (_PROJECT_ROOT / "jobs.db")


def get_jobs_db_path() -> Path:
    """Retorna o caminho seguro do jobs.db (fora do OneDrive quando presente)."""
    env_override = os.getenv("JOBS_DB_PATH")
    if env_override:
        return Path(env_override)
    if _SAFE_DB_PATH.exists():
        return _SAFE_DB_PATH
    return _PROJECT_ROOT / "jobs.db"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    # ==========================================
    # DATABASE
    # ==========================================
    DATABASE_URL: str = f"sqlite+aiosqlite:///{_DEFAULT_DB_PATH.as_posix()}"

    @property
    def db_path(self) -> Path:
        """Caminho absoluto do arquivo SQLite jobs.db."""
        return get_jobs_db_path()

    # ==========================================
    # MCP SERVER
    # ==========================================
    MCP_TRANSPORT: Literal["stdio", "http"] = "stdio"
    MCP_HTTP_HOST: str = "0.0.0.0"
    MCP_HTTP_PORT: int = 8001

    # ==========================================
    # MCP CLIENT (stdio - sem porta TCP)
    # ==========================================
    MCP_CLIENT_ENABLED: bool = True
    MCP_CLIENT_STARTUP_TIMEOUT_SEC: int = 60

    # ==========================================
    # EXTERNAL APIs
    # ==========================================
    # ONS / CKAN & API Carga
    ONS_API_TOKEN: str = ""
    ONS_CKAN_BASE_URL: str = "https://dadosabertos.ons.org.br"
    ONS_API_CARGA_BASE_URL: str = "https://apicarga.ons.org.br/prd"
    ONS_API_CARGA_USERNAME: str = ""
    ONS_API_CARGA_PASSWORD: str = ""
    ONS_S3_BUCKET: str = "ons-aws-prod-opendata"

    # ECMWF CDS API (ERA5)
    CDSAPI_URL: str = "https://cds.climate.copernicus.eu/api"
    CDSAPI_KEY: str = ""

    # NREL NSRDB API
    NSRDB_API_KEY: str = ""
    NSRDB_BASE_URL: str = "https://developer.nrel.gov/api/nsrdb/v2"

    # NASA APIs
    NASA_API_KEY: str = ""
    NASA_EARTHDATA_BEARER_TOKEN: str = ""

    # INMET
    INMET_BASE_URL: str = "https://apitempo.inmet.gov.br"
    INMET_API_KEY: str = ""

    # ANEEL SIGEL & SIGA
    SIGEL_WFS_URL: str = "https://sigel.aneel.gov.br/geoserver/wfs"
    ANEEL_CKAN_BASE_URL: str = "https://dadosabertos.aneel.gov.br"

    # CCEE Dados Abertos & Plataforma de Integração (Mercado)
    CCEE_CKAN_BASE_URL: str = "https://dadosabertos.ccee.org.br"
    CCEE_API_TOKEN: str = ""

    # ANA HidroWeb Service
    ANA_HIDROWEB_BASE_URL: str = "https://www.ana.gov.br/hidrowebservice"
    ANA_HIDROWEB_USERNAME: str = ""
    ANA_HIDROWEB_PASSWORD: str = ""

    # BBCE Connect / EHUB (Curva Forward Comercial)
    BBCE_BASE_URL: str = "https://api.bbce.com.br"
    BBCE_EHUB_USER: str = ""
    BBCE_API_KEY: str = ""

    # ==========================================
    # NZB — NetZero Brasil Platform
    # ==========================================
    NZB_BASE_URL: str = "https://plataforma.netzero.eco.br"
    NZB_MAX_SCENARIOS: int = 20  # seed inicial; 0 = todos
    NZB_TERRITORIES: str = "BR,AC,AL,AM,AP,BA,CE,DF,ES,GO,MA,MG,MS,MT,PA,PB,PE,PI,PR,RJ,RN,RO,RR,RS,SC,SE,SP,TO"

    # ==========================================
    # LLM Fallback Chain (Token Router)
    # ==========================================
    GROQ_API_KEY: str = ""
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    ZAI_API_KEY: str = ""
    OPENROUTER_API_KEY: str = ""

    # Gonka router (custom, OpenAI-compatible) — minimax provider
    GONKA_BASE_URL: str = "https://api.gonkarouter.io/v1"
    GONKA_API_KEY: str = ""

    # ==========================================
    # MODEL SERVING
    # ==========================================
    MAX_CONCURRENT_INFERENCE: int = 2
    MODEL_REGISTRY_PATH: Path = Path("./models/onnx")
    SCALER_PATH: Path = Path("./models/onnx/scaler.pkl")
    ONNX_PROVIDERS: list[str] = ["CUDAExecutionProvider", "CPUExecutionProvider"]
    INFERENCE_TIMEOUT_SEC: int = 30

    # Instance attributes - ensure they exist on the settings instance
    model_registry_path: Path = Path("./models/onnx")
    model_scaler_path: Path = Path("./models/onnx/scaler.pkl")
    onnx_providers_list: list[str] = ["CUDAExecutionProvider", "CPUExecutionProvider"]
    max_concurrent_inference: int = 2
    inference_timeout_sec: int = 30

    def model_post_init(self, __context):
        """Ensure instance attributes are set after Pydantic initialization."""
        super().model_post_init(__context)
        object.__setattr__(self, 'model_registry_path', self.MODEL_REGISTRY_PATH)
        object.__setattr__(self, 'model_scaler_path', self.SCALER_PATH)
        object.__setattr__(self, 'onnx_providers_list', self.ONNX_PROVIDERS)
        object.__setattr__(self, 'max_concurrent_inference', self.MAX_CONCURRENT_INFERENCE)
        object.__setattr__(self, 'inference_timeout_sec', self.INFERENCE_TIMEOUT_SEC)

    # ==========================================
    # SCHEDULER
    # ==========================================
    SCHEDULER_TIMEZONE: str = "America/Sao_Paulo"

    # ==========================================
    # MULTI-TARGET FORECASTING (F1.2)
    # ==========================================
    DEFAULT_ACTIVE_TARGETS: list[dict[str, str]] = Field(
        default_factory=lambda: [
            {"subsystem": "N", "asset_type": "WIND"},
            {"subsystem": "NE", "asset_type": "WIND"},
            {"subsystem": "S", "asset_type": "WIND"},
            {"subsystem": "SE", "asset_type": "WIND"},
            {"subsystem": "N", "asset_type": "SOLAR"},
            {"subsystem": "NE", "asset_type": "SOLAR"},
            {"subsystem": "S", "asset_type": "SOLAR"},
            {"subsystem": "SE", "asset_type": "SOLAR"},
            {"subsystem": "N", "asset_type": "HYDRO"},
            {"subsystem": "NE", "asset_type": "HYDRO"},
            {"subsystem": "S", "asset_type": "HYDRO"},
            {"subsystem": "SE", "asset_type": "HYDRO"},
            {"subsystem": "N", "asset_type": "LOAD"},
            {"subsystem": "NE", "asset_type": "LOAD"},
            {"subsystem": "S", "asset_type": "LOAD"},
            {"subsystem": "SE", "asset_type": "LOAD"},
        ]
    )

    @property
    def ACTIVE_TARGETS(self) -> list[dict[str, str]]:
        """Alvos ativos de previsão (16 especialistas 4x4)."""
        return self.DEFAULT_ACTIVE_TARGETS

    # ==========================================
    # OBSERVABILITY
    # ==========================================
    OTEL_EXPORTER_PROMETHEUS_PORT: int = 9464
    LOG_LEVEL: str = "INFO"
    STRUCTLOG_JSON: bool = True

    # ==========================================
    # RESOURCE LIMITS
    # ==========================================
    GPU_MEMORY_FRACTION: float = 0.8
    CPU_POOL_WORKERS: int = 4
    DISK_IO_THROTTLE_MB_S: int = 100

    # ==========================================
    # RATE LIMITS (requests per minute)
    # ==========================================
    ONS_RATE_LIMIT: int = 30
    CDS_RATE_LIMIT: int = 120
    NSRDB_RATE_LIMIT: int = 1000

    # ==========================================
    # FEATURE ENGINEERING
    # ==========================================
    INTERPOLATION_METHOD: Literal["bilinear", "idw"] = "bilinear"
    WIND_SHEAR_MODEL: Literal["hellmann", "log"] = "hellmann"
    BIAS_CORRECTION_METHOD: Literal["quantile_mapping_mos", "linear"] = "quantile_mapping_mos"

    # ==========================================
    # FORECASTING
    # ==========================================
    DEFAULT_HORIZONS_MINUTES: list[int] = Field(default_factory=lambda: [15, 30, 60, 120, 240])
    QUANTILES: list[float] = Field(default_factory=lambda: [0.1, 0.5, 0.9])
    NOWCAST_WINDOW_MINUTES: int = 30
    INTRADAY_ROLLING_MINUTES: int = 15

    # ==========================================
    # DECISION SUPPORT
    # ==========================================
    GRID_SAFETY_VOLTAGE_THRESHOLD_KV: int = 230
    N1_CHECK_CACHE_TTL_SECONDS: int = 300
    DISPATCH_LP_SOLVER: Literal["highs", "cbc"] = "highs"

    # ==========================================
    # SECURITY
    # ==========================================
    SENTINEL_PROMPT_INJECTION_THRESHOLD: float = 0.7
    SENTINEL_PII_REDACTION: bool = True
    RATE_LIMIT_DEFAULT: int = 60  # per minute per client
    JWT_SECRET_KEY: str = "dev-secret-change-in-production"  # Override in .env
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # ==========================================
    # MAP SETTINGS
    # ==========================================
    MAP_ASSETS_WS_INTERVAL_SEC: int = 30
    MAP_TRANSMISSION_WS_INTERVAL_SEC: int = 900
    MAP_WEATHER_WS_INTERVAL_SEC: int = 300

    # ==========================================
    # INFERENCE
    # ==========================================
    ONNX_PROVIDERS: list[str] = Field(default_factory=lambda: ["CUDAExecutionProvider", "CPUExecutionProvider"])
    INFERENCE_TIMEOUT_SEC: int = 30


settings = Settings()

object.__setattr__(settings, 'model_registry_path', settings.MODEL_REGISTRY_PATH)
object.__setattr__(settings, 'model_scaler_path', settings.SCALER_PATH)
object.__setattr__(settings, 'onnx_providers_list', settings.ONNX_PROVIDERS)
object.__setattr__(settings, 'max_concurrent_inference', settings.MAX_CONCURRENT_INFERENCE)
object.__setattr__(settings, 'inference_timeout_sec', settings.INFERENCE_TIMEOUT_SEC)
