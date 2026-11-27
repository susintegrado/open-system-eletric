---
name: open-system-electric-operator
description: Use when operating the Open System Electric — Cockpit ONS-SIN & Hermes Orchestrator. Provides complete API key catalog, environment setup, execution modes, and operational procedures for operators and AI agents.
category: devops
version: "1.0.0"
author: Luiz Antonio Goes Junior
tags: [open-source, energy-forecasting, SIN, ONS, Hermes, FastAPI, React, LightGBM]
---

# Open System Electric — Operator Skill

> **Projeto:** Open System Electric — Cockpit ONS-SIN & Hermes Orchestrator  
> **Repositório:** `open-system-eletric/`  
> **Autor:** Luiz Antonio Goes Junior  
> **Licença:** MIT (código) / CC BY 4.0 (dados públicos ONS, Copernicus, ANEEL, INMET)

---

## 1. Visão Geral do Sistema

| Componente | Tecnologia | Descrição |
|------------|------------|-----------|
| **Cockpit ONS-SIN** (`cockpit-sin/`) | React 19 + TypeScript + Vite + ECharts 6 + TailwindCSS + KaTeX | Frontend web interativo com artigo científico, apresentação (6 slides/10min), painel operacional do SIN, previsão de rampas (16 alvos 4×4), otimização MPC+BESS |
| **Hermes Orchestrator** (`hermes-orchestrator/`) | Python 3.12 + FastAPI + SQLAlchemy 2.0 + LightGBM + HiGHS + MCP | Backend multiagente: ingestão ONS/ANEEL/CCEE/INMET/ERA5/NSRDB, features, inferência quantílica (P10/P50/P90), calibração conformal, chat operacional LLM |
| **Documentos** (`Documentos/`) | Markdown + HTML | Artigo Leitura (~4 pág), Artigo Completo (manuscrito), Apresentação Interativa |

---

## 2. Três Modos de Execução

### Opção A — Modo Rápido (Frontend Only + Dados Simulados)
```bash
cd cockpit-sin
npm install
npm run dev
# Abre http://localhost:5173 → Clique "Acessar" → "Usar Dados Simulados"
```
✅ **Zero chaves de API**, zero backend, 100% navegador.

### Opção B — Execução Completa Local (Backend + Frontend)
```bash
# Terminal 1 — Backend
cd hermes-orchestrator
cp .env.example .env
uv sync --all-extras
uv run alembic upgrade head
uv run python populate_db.py
uv run uvicorn src.main:app --reload --port 8000

# Terminal 2 — Frontend
cd cockpit-sin
npm install
npm run dev -- --port 3000
# Acesse http://localhost:3000 → "Conectar Servidor Online" (detecta localhost:8000)
```

### Opção C — Docker Compose (Stack Produção)
```bash
cp .env.example .env
# Edite .env: POSTGRES_PASSWORD, GRAFANA_PASSWORD, JWT_SECRET_KEY, chaves opcionais
docker compose up -d --build
```
Inclui: PostgreSQL 16, Redis 7, Backend, Frontend, Prometheus, Grafana, Alertmanager, Nginx, Ollama opcional.

---

## 3. Catálogo Completo de Chaves de API e Endereços

> **Regra de Ouro:** **Nenhuma chave vem no repositório.** Copie `.env.example` → `.env` e preencha apenas o que precisar. O sistema roda com `.env` vazio (SQLite + modelos pré-treinados + Dados Simulados).

### 3.1 Arquivos de Ambiente (Localização Exata)

| Cenário | Template | Arquivo Real | Lido Por |
|---------|----------|--------------|----------|
| Backend Local (`uv`) | `hermes-orchestrator/.env.example` | `hermes-orchestrator/.env` | `hermes-orchestrator/src/config.py` |
| Docker Compose | `.env.example` (raiz) | `.env` (raiz) | `docker-compose.yml` → containers |
| Frontend Remoto | `cockpit-sin/.env.production.example` | `cockpit-sin/.env.local` | Vite (`cockpit-sin/src/services/connection.ts`) |

---

### Grupo A — Provedores de IA / LLM (Chat Operacional Hermes)

| Variável | Provedor | Custo | Onde Criar | Formato da Chave |
|----------|----------|-------|------------|------------------|
| `GROQ_API_KEY` | **Groq Cloud** ⭐ Recomendado | Free Tier rápido / Pago | <https://console.groq.com/keys> | `gsk_...` |
| `OPENROUTER_API_KEY` | **OpenRouter** | Créditos / Modelos `:free` | <https://openrouter.ai/settings/keys> | `sk-or-v1-...` |
| `OLLAMA_BASE_URL` | **Ollama (Local)** | **100% Gratuito/Offline** | <https://ollama.com/download> | `http://localhost:11434` (sem chave) |
| `ZAI_API_KEY` | **Z.AI / ZhipuAI GLM** | Opcional | <https://open.bigmodel.cn/usercenter/apikeys> | token |
| `GONKA_API_KEY` | **Router OpenAI-Compatível Custom** | Opcional | Configure com `GONKA_BASE_URL` | `sk-...` |
| `GONKA_BASE_URL` | — | — | — | `https://api.gonkarouter.io/v1` |

> **TokenRouter (fallback automático):** Groq → Ollama → Z.AI → OpenRouter → Gonka

---

### Grupo B — Dados Meteorológicos e Reanálise Climática

| Variável | Fonte | Custo | Onde Criar | Observações |
|----------|-------|-------|------------|-------------|
| `CDSAPI_KEY` | **ECMWF Copernicus CDS (ERA5/ERA5-Land)** | **Gratuito** (acadêmico) | <https://cds.climate.copernicus.eu/profile> | 1. Criar conta → 2. Aceitar termos em dataset ERA5 → 3. Copiar Personal Access Token |
| `CDSAPI_URL` | — | — | — | `https://cds.climate.copernicus.eu/api` |
| `NSRDB_API_KEY` | **NREL NSRDB (Irradiação Solar)** | **Gratuito** | <https://developer.nrel.gov/signup/> | Chave de 40 chars chega por e-mail |
| `NSRDB_BASE_URL` | — | — | — | `https://developer.nrel.gov/api/nsrdb/v2` |
| `INMET_API_KEY` | **INMET (Estações Automáticas)** | **Gratuito** | <https://portal.inmet.gov.br/manual/manual-de-uso-da-api-esta%C3%A7%C3%B5es> | Ou use BDMEP anual público (scripts não exigem chave) |
| `INMET_BASE_URL` | — | — | — | `https://apitempo.inmet.gov.br` |
| `NASA_API_KEY` | **NASA Open APIs / POWER** | Gratuito (opcional) | <https://api.nasa.gov/> | NASA POWER já funciona sem chave |
| `NASA_EARTHDATA_BEARER_TOKEN` | **NASA Earthdata Login** | Gratuito (opcional) | <https://urs.earthdata.nasa.gov/> | Generate Token no perfil |

---

### Grupo C — Setor Elétrico Brasileiro (ONS, ANEEL, CCEE, ANA)

| Variável | Órgão/Sistema | Custo | Onde Criar | Observações |
|----------|---------------|-------|------------|-------------|
| `ONS_API_TOKEN` | **ONS Dados Abertos (CKAN)** | Gratuito (opcional) | <https://dadosabertos.ons.org.br/user/register> | S3 público (`ons-aws-prod-opendata`) funciona sem token |
| `ONS_CKAN_BASE_URL` | — | — | — | `https://dadosabertos.ons.org.br` |
| `ONS_S3_BUCKET` | — | — | — | `ons-aws-prod-opendata` |
| `ONS_API_CARGA_USERNAME` | **ONS SINTEGRE / API Carga** | Gratuito c/ cadastro (opcional) | <https://sintegre.ons.org.br/> | Para endpoints autenticados tempo real |
| `ONS_API_CARGA_PASSWORD` | — | — | — | — |
| `ONS_API_CARGA_BASE_URL` | — | — | — | `https://apicarga.ons.org.br/prd` |
| `CCEE_API_TOKEN` | **CCEE Dados Abertos (PLD/Mercado)** | Gratuito (opcional) | <https://dadosabertos.ccee.org.br/> | CKAN público já funciona sem token |
| `CCEE_CKAN_BASE_URL` | — | — | — | `https://dadosabertos.ccee.org.br` |
| `ANA_HIDROWEB_USERNAME` | **ANA HidroWeb** | Gratuito (opcional) | <https://www.snirh.gov.br/hidroweb> | Séries fluviométricas complementares |
| `ANA_HIDROWEB_PASSWORD` | — | — | — | — |
| `ANA_HIDROWEB_BASE_URL` | — | — | — | `https://www.ana.gov.br/hidrowebservice` |
| *(Sem chave)* | **ANEEL SIGEL & Dados Abertos** | **100% Público** | <https://dadosabertos.aneel.gov.br/> | URLs pré-config: `SIGEL_WFS_URL`, `ANEEL_CKAN_BASE_URL` |

---

### Grupo D — Segurança Interna & Integração Comercial

| Variável | Finalidade | Como Gerar / Configurar |
|----------|------------|-------------------------|
| `JWT_SECRET_KEY` | Assinatura tokens JWT FastAPI | `python -c "import secrets; print(secrets.token_hex(32))"` |
| `JWT_ALGORITHM` | Algoritmo JWT | `HS256` (padrão) |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Expiração access token | `30` |
| `REFRESH_TOKEN_EXPIRE_DAYS` | Expiração refresh token | `7` |
| `BBCE_EHUB_USER` | **BBCE eHub** (Curva Forward) | **Apenas c/ contrato comercial ativo** <https://www.bbce.com.br/> |
| `BBCE_API_KEY` | — | — |
| `BBCE_BASE_URL` | — | `https://api.bbce.com.br` |
| `VITE_API_BASE` | Frontend → Backend URL | Local: `http://localhost:8000` / Produção: sua URL HTTPS |
| `VITE_WS_BASE` | Frontend → Backend WebSocket | Local: `ws://localhost:8000` / Produção: `wss://...` |
| `VITE_COCKPIT_EXTERNAL_URL` | URL pública do frontend | Opcional, ou use modal "Conectar Servidor" na UI |

---

## 4. Modelos Pré-Treinados (Já Inclusos em `hermes-orchestrator/models/`)

```
models/
├── N_WIND/     NE_WIND/     S_WIND/     SE_WIND/      # 4 subsistemas × Eólica
├── N_SOLAR/    NE_SOLAR/    S_SOLAR/    SE_SOLAR/     # 4 subsistemas × Solar
├── N_HYDRO/    NE_HYDRO/    S_HYDRO/    SE_HYDRO/     # 4 subsistemas × Hidro
├── N_LOAD/     NE_LOAD/     S_LOAD/     SE_LOAD/      # 4 subsistemas × Carga
└── era5/                                        # Modelo referência ERA5
```

Cada pasta contém: `lightgbm_q10.pkl`, `lightgbm_q50.pkl`, `lightgbm_q90.pkl`, `model_info.json`, `width_model.pkl` (calibração conformal), `isotonic_q*.pkl` (alguns).

**Total: 16 especialistas × 3 quantis = 48 modelos LightGBM + calibração.**

---

## 5. Endpoints Principais da API (Backend na porta 8000)

| Endpoint | Método | Descrição |
|----------|--------|-----------|
| `/health` | GET | Health check — retorna `{"status": "healthy", ...}` |
| `/docs` | GET | Swagger UI interativo |
| `/api/v1/scientific/metrics` | GET | Métricas de validação holdout (cobertura, MAE, ramp skill) |
| `/api/v1/data-sources` | GET | Status das fontes de dados (ONS, INMET, ERA5, etc.) |
| `/api/v1/forecast/` | POST | Inferência 16 alvos (P10/P50/P90) + calibração |
| `/api/v1/dispatch/bess` | POST | Otimização MPC estocástica com HiGHS (baterias + hidro) |
| `/api/v1/market/forward-curve` | GET | Curva forward BBCE (ou `em_preparacao` sem chave) |
| `/api/v1/chat` | POST | Chat operacional Hermes (usa TokenRouter) |
| `/mcp` | — | Servidor MCP (stdio/HTTP) para ferramentas |

---

## 6. Comandos de Verificação e Saúde

```bash
# Frontend
cd cockpit-sin
npm install
npm test          # Vitest
npm run build     # Build produção (Vite + TypeScript)

# Backend
cd hermes-orchestrator
uv sync --all-extras
uv run pytest tests/ -v

# Diagnóstico ponta a ponta (backend :8000 + frontend :3000 rodando)
python scripts/health_check.py

# Regenerar bundles dos artigos no frontend após editar Documentos/
python hermes-orchestrator/scripts/build_article_data.py
```

---

## 7. Estrutura de Dados e Manifestos (Já Inclusos)

```
hermes-orchestrator/data/
├── metadata/
│   ├── inmet_manifest.json
│   ├── ons_carga_manifest.json
│   ├── ons_cmo_pld_manifest.json
│   ├── ons_disponibilidade_manifest.json
│   ├── ons_ear_manifest.json
│   ├── ons_ena_manifest.json
│   ├── ons_geracao_manifest.json
│   ├── ons_geracao_usina_2_manifest.json
│   ├── ons_geracao_usina_2_quality.json
│   ├── ons_intercambio_int_manifest.json
│   ├── ons_intercambio_manifest.json
│   ├── ons_reservatorios_manifest.json
│   ├── dataset_treino_era5_info.json
│   ├── dataset_treino_meteo_info.json
│   ├── era5_conditional_coverage.json
│   ├── era5_holdout_forecasts.parquet
│   ├── era5_holdout_ramp_metrics.json
│   ├── era5_holdout_ramp_skill.json
│   ├── features_era5_ne_manifest.json
│   ├── frozen_metrics_v2.json
│   ├── manuscript_audit_metrics.json
│   ├── multitarget_holdout_ramp_metrics.json
│   ├── net_load_ramp_analysis.json
│   ├── sarima_baseline_results.json
│   └── sarima_holdout_forecasts.parquet
└── processed/
    └── (métricas e previsões do holdout para abas científicas/mercado)
```

---

## 8. Scripts Principais de Pipeline (`hermes-orchestrator/scripts/`)

| Script | Função |
|--------|--------|
| `build_article_data.py` | Compila `Documentos/*.md` → `cockpit-sin/src/data/*.ts` |
| `generate_article_figures.py` | Gera as 18 figuras científicas (PNG) |
| `train_pipeline.py` | Pipeline completo de treino dos 16 modelos |
| `train_multitarget.py` | Treino multi-alvo (F1.2) |
| `train_quantile_era5.py` | Treino quantil ERA5 |
| `process_era5_features.py` | Features ERA5/ERA5-Land |
| `process_era5_land_features.py` | Features ERA5-Land específicas |
| `ramp_skill_score.py` | Métrica Ramp Skill Score |
| `split_conformal_period.py` | Partição cronológica para calibração conformal |
| `sarima_baseline.py` | Baseline SARIMA + Kalman |
| `rebuild_dataset_era5.py` | Reconstrução dataset ERA5 |
| `regenerate_generation_manifest.py` | Regenera manifestos geração ONS |
| `populate_db.py` | Popula SQLite com dados de demonstração |
| `populate_recommendations.py` | Popula recomendações operacionais |

---

## 9. Monitoramento e Observabilidade (Docker Compose)

| Serviço | Porta | Credenciais Padrão (altere no `.env`) |
|---------|-------|----------------------------------------|
| **Grafana** | 3000 | `admin` / `GRAFANA_PASSWORD` |
| **Prometheus** | 9090 | — |
| **Alertmanager** | 9093 | — |
| **Loki** | 3100 | — |
| **Nginx** | 80/443 | Proxy reverso |
| **Ollama** | 11434 | Opcional (`docker-compose.yml` profile) |

Dashboards provisionados em `monitoring/grafana/dashboards/` e `provisioning/`.

---

## 10. Checklist Rápido para Operador Novo

- [ ] Clone o repositório
- [ ] **Modo rápido:** `cd cockpit-sin && npm install && npm run dev` → teste "Dados Simulados"
- [ ] **Modo completo:** Configure `.env` em `hermes-orchestrator/` (copie de `.env.example`)
- [ ] Gere `JWT_SECRET_KEY`: `python -c "import secrets; print(secrets.token_hex(32))"`
- [ ] Adicione **pelo menos 1 chave LLM** (`GROQ_API_KEY` recomendado — free tier)
- [ ] Opcional: adicione chaves meteorológicas (`CDSAPI_KEY`, `NSRDB_API_KEY`, `INMET_API_KEY`)
- [ ] Opcional: adicione chaves setor elétrico (`ONS_API_TOKEN`, `CCEE_API_TOKEN`)
- [ ] Rode `uv sync --all-extras && uv run alembic upgrade head && uv run python populate_db.py`
- [ ] Suba backend: `uv run uvicorn src.main:app --reload --port 8000`
- [ ] Verifique `/health` e `/docs`
- [ ] Suba frontend em outro terminal: `cd cockpit-sin && npm run dev -- --port 3000`
- [ ] Conecte no frontend: "Conectar Servidor Online"
- [ ] Rode `python scripts/health_check.py` para diagnóstico completo

---

## 11. Referências Rápidas (Links Úteis)

| Documento | Localização |
|-----------|-------------|
| **README Principal** | `README.md` |
| **Guia Completo de Chaves API** | `CONFIGURACAO_API_KEYS.md` |
| **Guia para Agentes/IA** | `AGENTS.md` |
| **Deploy Produção** | `DEPLOY.md` |
| **Artigo Leitura (4 pág)** | `Documentos/ARTIGO_LEITURA.md` |
| **Artigo Completo (manuscrito)** | `Documentos/ARTIGO_COMPLETO_FINAL.md` |
| **Apresentação 6 slides** | `Documentos/apresentacao/index.html` |
| **Roteiro Apresentação** | `Documentos/apresentacao/ROTEIRO_E_SLIDES_10MIN.md` |
| **Config Backend (Pydantic)** | `hermes-orchestrator/src/config.py` |
| **Template .env Backend** | `hermes-orchestrator/.env.example` |
| **Template .env Docker** | `.env.example` (raiz) |
| **Template .env Frontend** | `cockpit-sin/.env.production.example` |

---

## 12. Notas de Segurança (Inegociáveis)

1. **NUNCA** faça commit de arquivos `.env` com chaves reais
2. **NUNCA** escreva chaves reais em `.py`, `.ts`, `.md`, logs públicos
3. **SEMPRE** use `.env.example` como template e `.env` local (gitignored)
4. Chaves de produção → use gerenciador de segredos (Vault, AWS Secrets Manager, etc.)
5. `JWT_SECRET_KEY` **deve** ser única por ambiente (gere nova a cada deploy)

---

## 13. Suporte e Contribuição

- **Issues:** Use GitHub Issues do repositório
- **Discussões:** GitHub Discussions
- **Licença:** MIT (código) — dados públicos mantêm licenças originais dos órgãos
- **Autor:** Luiz Antonio Goes Junior

---

> **Dica:** Este skill pode ser carregado no Hermes Agent via `skill_view(name="open-system-electric-operator")` para consultas rápidas durante operação. Para agentes autônomos, leia também `AGENTS.md` e `CONFIGURACAO_API_KEYS.md` na raiz.