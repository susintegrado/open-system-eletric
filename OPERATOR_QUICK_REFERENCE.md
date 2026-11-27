# Open System Electric — Quick Reference Card (Operator)

> **Projeto:** Open System Electric — Cockpit ONS-SIN & Hermes Orchestrator  
> **Repo:** `open-system-eletric/` | **Autor:** Luiz Antonio Goes Junior | **Licença:** MIT

---

## 🚀 Início Rápido (3 Modos)

| Modo | Comando | Requisitos |
|------|---------|------------|
| **A — Frontend Only (Simulado)** | `cd cockpit-sin && npm install && npm run dev` | Node 20+ |
| **B — Local Completo** | Ver abaixo | Python 3.11+, uv, Node 20+ |
| **C — Docker Produção** | `cp .env.example .env && docker compose up -d --build` | Docker + chaves no `.env` |

### Modo B — Passo a Passo
```bash
# Terminal 1: Backend
cd hermes-orchestrator
cp .env.example .env
uv sync --all-extras
uv run alembic upgrade head
uv run python populate_db.py
uv run uvicorn src.main:app --reload --port 8000

# Terminal 2: Frontend
cd cockpit-sin
npm install
npm run dev -- --port 3000
# Acesse http://localhost:3000 → "Conectar Servidor Online"
```

---

## 🔑 Chaves de API — Onde Criar (Resumo)

### IA / LLM (configure **pelo menos 1**)
| Variável | Provedor | Link | Grátis? |
|----------|----------|------|---------|
| `GROQ_API_KEY` | Groq Cloud ⭐ | <https://console.groq.com/keys> | Sim (Free Tier) |
| `OPENROUTER_API_KEY` | OpenRouter | <https://openrouter.ai/settings/keys> | Créditos / `:free` |
| `OLLAMA_BASE_URL` | Ollama Local | <https://ollama.com/download> | **100% Offline** |
| `ZAI_API_KEY` | Z.AI / GLM | <https://open.bigmodel.cn/usercenter/apikeys> | Opcional |
| `GONKA_API_KEY` | Gonka Router | `GONKA_BASE_URL=https://api.gonkarouter.io/v1` | Opcional |

### Meteorologia / Clima
| Variável | Fonte | Link | Grátis? |
|----------|-------|------|---------|
| `CDSAPI_KEY` | ECMWF Copernicus ERA5 | <https://cds.climate.copernicus.eu/profile> | **Sim** (acadêmico) |
| `NSRDB_API_KEY` | NREL Solar Radiation | <https://developer.nrel.gov/signup/> | **Sim** |
| `INMET_API_KEY` | INMET Brasil | <https://portal.inmet.gov.br/manual/manual-de-uso-da-api-esta%C3%A7%C3%B5es> | **Sim** |
| `NASA_API_KEY` | NASA POWER | <https://api.nasa.gov/> | Opcional (POWER sem chave) |

### Setor Elétrico BR (maioria funciona **sem chave**)
| Variável | Órgão | Link | Obrigatório? |
|----------|-------|------|--------------|
| `ONS_API_TOKEN` | ONS Dados Abertos | <https://dadosabertos.ons.org.br/user/register> | Não (S3 público) |
| `ONS_API_CARGA_*` | ONS SINTEGRE | <https://sintegre.ons.org.br/> | Não |
| `CCEE_API_TOKEN` | CCEE Dados Abertos | <https://dadosabertos.ccee.org.br/> | Não |
| `ANA_HIDROWEB_*` | ANA HidroWeb | <https://www.snirh.gov.br/hidroweb> | Não |
| — | ANEEL SIGEL | <https://dadosabertos.aneel.gov.br/> | **Público total** |

### Segurança / Comercial
| Variável | Como Gerar |
|----------|------------|
| `JWT_SECRET_KEY` | `python -c "import secrets; print(secrets.token_hex(32))"` |
| `BBCE_EHUB_USER` / `BBCE_API_KEY` | Só com contrato BBCE ativo |

---

## 📁 Arquivos `.env` — Onde Colocar

| Cenário | Template | Arquivo Real |
|---------|----------|--------------|
| Backend `uv` local | `hermes-orchestrator/.env.example` | `hermes-orchestrator/.env` |
| Docker Compose | `.env.example` (raiz) | `.env` (raiz) |
| Frontend remoto | `cockpit-sin/.env.production.example` | `cockpit-sin/.env.local` |

---

## 🤖 Modelos Pré-Treinados (Já Inclusos)

```
hermes-orchestrator/models/
├── {N,NE,S,SE}_WIND/     # 4 × Eólica
├── {N,NE,S,SE}_SOLAR/    # 4 × Solar
├── {N,NE,S,SE}_HYDRO/    # 4 × Hidro
├── {N,NE,S,SE}_LOAD/     # 4 × Carga
└── era5/                 # Referência ERA5
```
**Cada pasta:** `lightgbm_q10.pkl`, `lightgbm_q50.pkl`, `lightgbm_q90.pkl`, `model_info.json`, `width_model.pkl` (conformal)

---

## 🌐 Endpoints Principais (Backend :8000)

| Endpoint | Descrição |
|----------|-----------|
| `GET /health` | Health check |
| `GET /docs` | Swagger UI |
| `GET /api/v1/scientific/metrics` | Métricas holdout (cobertura, MAE, ramp skill) |
| `GET /api/v1/data-sources` | Status fontes (ONS, INMET, ERA5, etc.) |
| `POST /api/v1/forecast/` | Inferência 16 alvos P10/P50/P90 + calibração |
| `POST /api/v1/dispatch/bess` | MPC estocástico HiGHS (baterias + hidro) |
| `GET /api/v1/market/forward-curve` | Curva forward BBCE |
| `POST /api/v1/chat` | Chat Hermes (TokenRouter) |

---

## ✅ Verificação Rápida

```bash
# Frontend
cd cockpit-sin && npm test && npm run build

# Backend
cd hermes-orchestrator && uv run pytest tests/ -v

# Ponta a ponta (backend + frontend rodando)
python scripts/health_check.py

# Regenerar artigos no frontend
python hermes-orchestrator/scripts/build_article_data.py
```

---

## 📚 Documentos-Chave no Repo

| Arquivo | Conteúdo |
|---------|----------|
| `README.md` | Visão geral completa |
| `CONFIGURACAO_API_KEYS.md` | **Guia detalhado chaves API** (links, passos) |
| `AGENTS.md` | Instruções para IAs/agentes |
| `DEPLOY.md` | Deploy Docker produção |
| `Documentos/ARTIGO_LEITURA.md` | Artigo acessível (~4 pág) |
| `Documentos/ARTIGO_COMPLETO_FINAL.md` | Manuscrito científico completo |
| `Documentos/apresentacao/index.html` | Apresentação 6 slides / 10 min |

---

## ⚠️ Segurança (Não Negociável)

1. **NUNCA** commite `.env` com chaves reais
2. **NUNCA** ponha chaves em código, logs, docs públicos
3. Use `.env.example` → `.env` local (gitignored)
4. Produção: use Vault / AWS Secrets Manager / etc.
5. `JWT_SECRET_KEY` única por ambiente

---

## 🔧 Skill para Hermes Agent

Carregue no Hermes: `skill_view(name="open-system-electric-operator")`  
Arquivo completo: `SKILL_OPEN_SYSTEM_ELECTRIC_OPERATOR.md` na raiz do projeto.

---

> **Dica:** Modo "Dados Simulados" no frontend roda **100% offline** — ideal para demo, estudo do artigo, apresentação e testes de UI sem configurar nada.