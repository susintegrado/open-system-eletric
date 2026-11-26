# AGENTS.md — Guia Rápido para Modelos de IA e Agentes de Código

Este repositório (**Open System Electric — Cockpit ONS-SIN & Hermes Orchestrator**) é um projeto **open source** público. Se você é uma IA / agente autônomo auxiliando quem baixou este projeto, siga este mapa:

## 1. Estrutura Principal do Sistema

- **`cockpit-sin/`** — Frontend web em **React 19 + TypeScript + Vite + ECharts 6 + TailwindCSS + KaTeX**:
  - Página inicial (`src/components/views/ArticleLandingView.tsx`): exibe o **Artigo — Versão de Leitura (~4 páginas)**, a **Versão Estendida** (manuscrito científico completo) e a **Apresentação Interativa (6 slides / 10 min)**, além do botão **Acessar** para entrar no Cockpit Operacional.
  - Suporta dois modos de operação (`src/services/connection.ts`):
    1. **Online (Tempo Real / Histórico Real):** consome a API FastAPI do `hermes-orchestrator` (`http://localhost:8000` ou URL customizada informada pelo usuário).
    2. **Dados Simulados (Offline):** funciona 100% no navegador (`src/services/simulatedData.ts`) sem exigir servidor backend nem chaves de API.
- **`hermes-orchestrator/`** — Backend em **Python 3.12 + FastAPI + SQLAlchemy Async + LightGBM + HiGHS + MCP**:
  - `src/config.py`: todas as variáveis de ambiente e URLs de APIs externas.
  - `models/`: contém os **16 modelos especialistas LightGBM pré-treinados** (`{N,NE,S,SE}_{WIND,SOLAR,HYDRO,LOAD}` para quantis P10/P50/P90 + `width_model.pkl` conformal) e o modelo de referência `models/era5/`.
  - `data/metadata/` e `data/processed/`: manifestos auditados do ONS/INMET e métricas/previsões do período de teste (*holdout*) que alimentam as abas científicas e de mercado imediatamente.
  - `scripts/build_article_data.py`: recompila `Documentos/ARTIGO_LEITURA.md` → `cockpit-sin/src/data/readingArticleData.ts` e `Documentos/ARTIGO_COMPLETO_FINAL.md` → `cockpit-sin/src/data/articleData.ts`.
- **`Documentos/`** — Artigos científicos oficiais (`ARTIGO_LEITURA.md` e `ARTIGO_COMPLETO_FINAL.md`) e apresentação (`apresentacao/index.html` + `ROTEIRO_E_SLIDES_10MIN.md`).

## 2. Configuração de Chaves de API

- **Nenhuma chave de API está salva no repositório.**
- Sempre leia **`CONFIGURACAO_API_KEYS.md`** na raiz quando a pessoa usuária perguntar como conectar chaves de API, onde ficam os arquivos `.env` ou em quais sites oficiais gerar cada credencial (`GROQ_API_KEY`, `OPENROUTER_API_KEY`, `CDSAPI_KEY`, `NSRDB_API_KEY`, `INMET_API_KEY`, `ONS_API_TOKEN`, etc.).
- Local dos arquivos de ambiente:
  - Backend local: `hermes-orchestrator/.env` (copiar de `hermes-orchestrator/.env.example`)
  - Docker Compose: `.env` na raiz (copiar de `.env.example`)
  - Frontend remoto (opcional): `cockpit-sin/.env.local` (copiar de `cockpit-sin/.env.production.example`)
- **Nunca faça commit de arquivos `.env` com credenciais reais.**

## 3. Comandos de Verificação e Execução

- **Frontend (instalação, testes e build):**
  ```bash
  cd cockpit-sin
  npm install
  npm test
  npm run build
  npm run dev
  ```
- **Backend (instalação, migração SQLite, servidor e testes):**
  ```bash
  cd hermes-orchestrator
  cp .env.example .env
  uv sync --all-extras
  uv run alembic upgrade head
  uv run python populate_db.py
  uv run uvicorn src.main:app --reload --port 8000
  ```
- **Atualizar HTML dos artigos no frontend após editar `Documentos/*.md`:**
  ```bash
  python hermes-orchestrator/scripts/build_article_data.py
  ```
