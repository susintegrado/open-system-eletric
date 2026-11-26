# Hermes Orchestrator

Multi-Agent Orchestrator for ONS-SIN Ramp Forecasting and Operational Decision Support.

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                    HERMES MASTER ORCHESTRATOR                    │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐  ┌────────┐ │
│  │ Kanban/SQL  │  │  Scheduler  │  │  MCP Server │  │ Guard  │ │
│  │  (jobs.db)  │  │ (APScheduler)│  │ (stdio/HTTP)│  │(GPU/CPU)│ │
│  └─────────────┘  └─────────────┘  └─────────────┘  └────────┘ │
└─────────────────────────────────────────────────────────────────┘
         │                    │                    │
    ┌────┴────┐          ┌────┴────┐          ┌────┴────┐
    ▼         ▼          ▼         ▼          ▼         ▼
┌────────┐ ┌────────┐ ┌────────┐ ┌────────┐ ┌────────┐ ┌────────┐
│ DATA   │ │ PRE-   │ │FORECAST│ │ GIS &  │ │DECISION│ │SENTINEL│
│SOURCING│ │PROCESS │ │ING     │ │MAPPING │ │SUPPORT │ │GUARD   │
└────────┘ └────────┘ └────────┘ └────────┘ └────────┘ └────────┘
```

## Components

### 1. Master Orchestrator (`src/orchestrator/`)
- **Job Queue**: Async priority queue with dependencies, retries, scheduling
- **MCP Server**: Model Context Protocol server (stdio + HTTP+SSE)
- **Scheduler**: APScheduler with persistent SQLite job store

### 2. Data Sourcing Agents (`src/agents/data_sourcing/`)
- **ONS Agent**: CKAN portal + apicarga.ons.org.br (carga, geração, EAR/ENA, restrições)
- **Meteo Agent**: ERA5/ERA5-Land (CDS API), INMET (BDMEP), NSRDB (NREL)
- **SIGEL Agent**: ANEEL WFS/WMS (usinas, linhas, subestações)

### 3. Preprocessing Agents (`src/agents/preprocessing/`)
- **Sync & Clean**: Deduplication, gap detection, timezone normalization, outlier flagging
- **Feature Engineering**: Spatial interpolation (k-d tree), Hellmann wind shear, PVLib POA irradiance, Quantile Mapping + MOS bias correction

### 4. Forecasting Agents (`src/agents/forecasting/`)
- **Quantile Regression**: LightGBM Quantile (P10/P50/P90) com calibração conformal heterocedástica contínua
- **Time-Series Baseline**: SARIMA sazonal com Filtro de Kalman 1-passo
- **Ramp Detection (OpSDA)**: Detecção e categorização de rampas (UP/DOWN) sob tolerância temporal ±2h e limiares estatísticos P95 congelados *a priori*
- *Roadmap (Pesquisa Futura)*: Arquiteturas neurais para séries temporais (PatchTST, Informer, CNN+LSTM) e runtime ONNX em GPU pool

### 5. GIS & Mapping Agents (`src/agents/gis_mapping/`)
- **Map State Agent**: Asset layers (clustering), transmission lines, WebSocket push
- **Climate Vector Agent**: Wind particles (Deck.gl), GOES cloud animation, NSRDB irradiance heatmap

### 5. Decision Support Agents (`src/agents/decision_support/`)
- **Grid Safety**: PyPSA N-1 contingency analysis, bottleneck detection
- **Dispatch Recommender**: HiGHS LP optimization for ramp compensation
- **CMO Optimizer**: NEWAVE/DECOMP/DESSEM integration

### 6. Cross-Cutting Services
- **Sentinel Guard**: Prompt injection detection, PII redaction, rate limiting
- **Token Router**: LLM fallback chain (Groq → Ollama → Z.ai → OpenRouter)
- **Session Manager**: MCP session state, WebSocket connection pool

## Quick Start

### Prerequisites
- Python 3.11+
- uv (recommended) or pip
- Optional: NVIDIA GPU with CUDA for ONNX Runtime GPU

### Installation

```bash
# Clone and enter directory
cd hermes-orchestrator

# Create virtual environment and install
uv venv
source .venv/bin/activate
uv pip install -e ".[dev]"

# Copy environment template
cp .env.example .env
# Edit .env with your API keys

# Initialize database
alembic upgrade head

# Run development server
uv run uvicorn src.main:app --reload --port 8000
```

### Running with MCP (stdio)

```bash
# For local development with MCP client
uv run python -m src.mcp.server
```

### Running with Docker

```bash
# Build and run
docker-compose up -d

# View logs
docker-compose logs -f
```

## Configuration

Copy `.env.example` to `.env` and configure:

| Variable | Description | Required |
|----------|-------------|----------|
| `DATABASE_URL` | SQLite (default) or PostgreSQL | Yes |
| `ONS_API_TOKEN` | ONS CKAN/API token | Yes |
| `CDSAPI_KEY` | ECMWF CDS API key for ERA5 | Yes |
| `NSRDB_API_KEY` | NREL API key for NSRDB | Yes |
| `GROQ_API_KEY` | Groq API key (LLM fallback) | Optional |
| `MAX_CONCURRENT_INFERENCE` | GPU inference concurrency | Default: 2 |

## Project Structure

```
hermes-orchestrator/
├── src/
│   ├── main.py                 # FastAPI app entry point
│   ├── config.py               # Pydantic settings
│   ├── database.py             # SQLAlchemy async engine/session
│   ├── models/
│   │   └── database.py         # SQLAlchemy models
│   ├── orchestrator/
│   │   └── job_queue.py        # Async job queue with deps/retries
│   ├── mcp/
│   │   └── server.py           # MCP server (tools + resources)
│   ├── agents/
│   │   ├── data_sourcing/      # ONS, Meteo, SIGEL agents
│   │   ├── preprocessing/      # Sync/Clean, Feature Engineering
│   │   ├── forecasting/        # Model Server, Inference agents
│   │   ├── gis_mapping/        # Map State, Climate Vector
│   │   ├── decision_support/   # Grid Safety, Dispatch, CMO
│   │   └── pipeline.py         # Pipeline orchestration
│   ├── mcp/
│   │   └── server.py           # MCP server implementation
│   └── utils/                  # Utilities (cache, rate limiter, etc.)
├── alembic/                    # Database migrations
├── models/onnx/                # ONNX model files (gitignored)
├── data/                       # Data directories (gitignored)
│   ├── raw/                    # Raw source data
│   ├── clean/                  # Cleaned data
│   ├── features/               # Engineered features
│   └── forecasts/              # Forecast outputs
├── tests/                      # Pytest tests
├── alembic.ini                 # Alembic config
├── pyproject.toml              # Project config
├── .env.example                # Environment template
├── Dockerfile                  # Docker image
├── docker-compose.yml          # Multi-service deployment
├── .github/workflows/          # CI/CD pipelines
└── README.md                   # This file
```

## API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/health` | GET | Health check |
| `/metrics` | GET | Prometheus metrics |
| `/jobs` | POST | Enqueue new job |
| `/jobs/{id}` | GET | Get job status |
| `/jobs` | GET | List jobs with filters |
| `/forecasts` | GET | Query forecasts |
| `/ramp-events` | GET | Query ramp events |
| `/recommendations` | GET | Query dispatch recommendations |
| `/agents` | GET | List agent states |
| `/mcp` | MCP | MCP protocol (stdio/HTTP) |

## MCP Tools

| Tool | Description |
|------|-------------|
| `get_forecast` | Get ramp forecast for subsystem/horizon |
| `get_recommendations` | Get dispatch recommendations |
| `get_grid_status` | Grid safety status (N-1, bottlenecks) |
| `get_pipeline_health` | Pipeline stage health |
| `trigger_job` | Trigger orchestrator job |
| `get_job_status` | Get job status |
| `list_jobs` | List jobs with filters |
| `get_ramp_events` | Query detected ramp events |

## Development

### Running Tests

```bash
# All tests
uv run pytest

# With coverage
uv run pytest --cov=src --cov-report=html

# Specific test types
uv run pytest -m unit
uv run pytest -m integration
uv run pytest -m ml
```

### Code Quality

```bash
# Lint
uv run ruff check src/

# Format
uv run ruff format src/

# Type check
uv run mypy src/
```

### Pre-commit Hooks

```bash
pre-commit install
pre-commit run --all-files
```

## Deployment

### Docker Compose (Development)

```yaml
# docker-compose.yml includes:
# - hermes-orchestrator (FastAPI + MCP)
# - ollama (local LLM)
# - prometheus + grafana (monitoring)
```

### Production Considerations

1. **MCP Transport**: Use HTTP+SSE for production (`MCP_TRANSPORT=http`)
2. **Database**: Migrate to PostgreSQL for production
3. **GPU**: Ensure NVIDIA Container Toolkit for GPU inference
4. **Secrets**: Use Docker secrets or HashiCorp Vault
4. **Monitoring**: Prometheus + Grafana dashboards included

## Models

Place ONNX models in `models/onnx/`:
- `patchtst_1h.onnx`, `patchtst_4h.onnx`
- `informer_1h.onnx`, `informer_4h.onnx`
- `lightgbm_quantile.pkl` (joblib)
- `scaler.pkl` (StandardScaler)

## License

MIT License - see LICENSE file for details.

## Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Run tests and linting
5. Submit a pull request

## Support

For issues and questions, please open a GitHub issue.