# Open System Electric — Cockpit ONS-SIN & Hermes Orchestrator

Plataforma **open source** de previsão probabilística de rampas energéticas (Curva do Pato), simulação de armazenamento por baterias (**BESS**) e apoio à decisão operacional para o **Sistema Interligado Nacional (SIN)**, acompanhada do artigo científico em duas versões (Leitura Acessível e Manuscrito Estendido) e apresentação interativa.

**Autor:** Luiz Antonio Goes Junior

---

## Sumário Rápido

1. [O que compõe o projeto](#1-o-que-compõe-o-projeto)
2. [Como utilizar (3 formas de execução)](#2-como-utilizar-3-formas-de-execução)
3. [Configuração de Chaves de API (Humanos e Modelos de IA)](#3-configuração-de-chaves-de-api-humanos-e-modelos-de-ia)
4. [Estrutura do Repositório](#4-estrutura-do-repositório)
5. [Artigos e Apresentação Interativa](#5-artigos-e-apresentação-interativa)
6. [Testes e Verificação de Saúde](#6-testes-e-verificação-de-saúde)
7. [Licença](#7-licença)

---

## 1. O que compõe o projeto

- **Cockpit ONS-SIN (`cockpit-sin/`):** interface web interativa em React 19 + TypeScript + ECharts 6 com:
  - **Página Inicial de Artigo & Apresentação:** leitura direta da *Versão de Leitura (~4 páginas)*, alternância para a *Versão Estendida* completa com equações em KaTeX e *Apresentação Interativa (6 slides / 10 minutos)*.
  - **Painel Geral & Gêmeo Digital do SIN:** monitoramento dos 4 subsistemas brasileiros (`Norte`, `Nordeste`, `Sudeste/Centro-Oeste` e `Sul`), frequência da rede (`60 Hz`), interligações e alertas de contingência.
  - **Rampas & IA (16 Alvos 4×4):** previsões probabilísticas horárias (`P10 / P50 / P90`) para geração **Eólica, Solar, Hidrelétrica e Carga** nos 4 subsistemas.
  - **Otimização de Despacho MPC + Baterias (BESS):** simulação estocástica com solver linear **HiGHS** coordenando baterias e hidrelétricas na rampa vespertina da Curva do Pato.
  - **Rigor Científico & Mercado:** auditoria de cobertura conformal por regime, matrizes de contingência e indicadores econômicos/operacionais.
  - **Modo Duplo (Online ou Dados Simulados):** funciona conectado ao backend Python local/remoto **ou** de forma 100% autônoma no navegador usando **Dados Simulados** (sem precisar configurar servidor ou chaves de API).
- **Hermes Orchestrator (`hermes-orchestrator/`):** backend assíncrono em Python 3.12 + FastAPI + SQLAlchemy 2.0 + servidor **MCP (Model Context Protocol)** com agentes modulares de coleta de dados abertos (ONS, ANEEL, CCEE, INMET, ERA5, NSRDB), pré-processamento, inferência LightGBM quantílica pré-treinada (`models/`), calibração conformal heteroscedástica e chat operacional assistido por LLM.

---

## 2. Como utilizar (3 formas de execução)

### Opção A — Modo Rápido (Somente Frontend + Dados Simulados — Zero chaves de API)

Ideal para explorar imediatamente todas as telas, gráficos, simulações, artigo e apresentação no navegador:

**Pré-requisito:** [Node.js 20+](https://nodejs.org/)

```bash
cd cockpit-sin
npm install
npm run dev
```

Abra `http://localhost:5173` (ou a porta indicada no terminal). Na tela inicial você pode ler o artigo, abrir a apresentação ou clicar em **Acessar** → **Usar Dados Simulados**.

---

### Opção B — Execução Completa Local (Backend FastAPI + Modelos LightGBM + Frontend)

Ideal para rodar a API real em Python, consultar os 16 modelos pré-treinados em `hermes-orchestrator/models/`, usar o banco SQLite local (`jobs.db`) e conectar chaves de API opcionais.

**Pré-requisitos:** [Python 3.11 ou 3.12](https://www.python.org/), gerenciador [`uv`](https://docs.astral.sh/uv/) (`pip install uv`) e [Node.js 20+](https://nodejs.org/).

#### Passo 1 — Configurar e iniciar o Backend (`hermes-orchestrator`)

```bash
cd hermes-orchestrator

# Copie o template de variáveis de ambiente (funciona com SQLite sem exigir chaves inicialmente)
cp .env.example .env   # No PowerShell: Copy-Item .env.example .env

# Instale as dependências Python
uv sync --all-extras

# Crie as tabelas no SQLite local (./jobs.db) e popule registros iniciais de demonstração
uv run alembic upgrade head
uv run python populate_db.py

# Inicie a API na porta 8000
uv run uvicorn src.main:app --reload --port 8000
```

A documentação interativa Swagger da API ficará disponível em `http://localhost:8000/docs` e o status em `http://localhost:8000/health`.

#### Passo 2 — Iniciar o Frontend (`cockpit-sin`) em outro terminal

```bash
cd cockpit-sin
npm install
npm run dev -- --port 3000
```

Acesse `http://localhost:3000`, clique em **Acessar** e selecione **Conectar Servidor Online** (`localhost:8000` será detectado automaticamente).

> **Atalho automatizado:** após instalar as dependências (`uv sync` e `npm install`) uma primeira vez, você também pode subir ambos os serviços juntos executando `./start_dev.ps1` (Windows PowerShell) ou `./start_dev.sh` (Linux/macOS) na raiz do projeto.

---

### Opção C — Docker Compose (Stack Completa de Produção)

Sobe PostgreSQL 16, Redis 7, Backend FastAPI, Frontend Cockpit-SIN, Prometheus, Grafana, Alertmanager, Nginx e Ollama opcional:

```bash
cp .env.example .env
# Edite o arquivo .env definindo POSTGRES_PASSWORD, GRAFANA_PASSWORD, JWT_SECRET_KEY e chaves opcionais
docker compose up -d --build
```

Consulte detalhes adicionais de SSL, backup e escalabilidade em [DEPLOY.md](DEPLOY.md).

---

## 3. Configuração de Chaves de API (Humanos e Modelos de IA)

Por segurança, **nenhuma chave de API privada está incluída neste repositório**.

Consulte o guia dedicado **[CONFIGURACAO_API_KEYS.md](CONFIGURACAO_API_KEYS.md)** (e o resumo para agentes em **[AGENTS.md](AGENTS.md)**) para ver:
- **Onde criar o arquivo `.env`** (`hermes-orchestrator/.env` para uso local ou `.env` na raiz para Docker).
- **Links diretos oficiais e passo a passo gratuito** para criar cada chave:
  - **Chat IA (Hermes):** Groq (`https://console.groq.com/keys`), OpenRouter (`https://openrouter.ai/settings/keys`) ou Ollama 100% local (`https://ollama.com/download`).
  - **Clima e Reanálise:** Copernicus ERA5 (`https://cds.climate.copernicus.eu/profile`), NREL NSRDB (`https://developer.nrel.gov/signup/`), INMET (`https://portal.inmet.gov.br/`), NASA (`https://api.nasa.gov/` e `https://urs.earthdata.nasa.gov/`).
  - **Setor Elétrico Brasileiro:** ONS Dados Abertos (`https://dadosabertos.ons.org.br/user/register`), SINTEGRE ONS (`https://sintegre.ons.org.br/`), CCEE (`https://dadosabertos.ccee.org.br/`), ANEEL SIGEL (público sem chave) e ANA HidroWeb (`https://www.snirh.gov.br/hidroweb`).

---

## 4. Estrutura do Repositório

```text
open-system-eletric/
├── cockpit-sin/                  # Aplicação Web Frontend (React 19 + TypeScript + Vite + ECharts 6)
│   ├── public/
│   │   ├── apresentacao/         # Apresentação interativa estática servida na web
│   │   └── images/article/       # 18 figuras e diagramas científicos em alta resolução
│   ├── src/
│   │   ├── components/           # Painéis operacionais, gráficos, KPIs, modal de conexão e artigo
│   │   ├── data/                 # Artigos pré-compilados em HTML/TOC para renderização instantânea
│   │   ├── services/             # Cliente HTTP/WS, detecção de servidor e motor de Dados Simulados
│   │   └── design-system/        # Tokens visuais e utilitários
│   └── .env.production.example   # Modelo de configuração opcional de URL remota
├── hermes-orchestrator/          # Backend Multiagente (Python 3.12 + FastAPI + MCP)
│   ├── src/
│   │   ├── agents/               # Agentes de coleta (ONS/Meteo/SIGEL), features, inferência, GIS e decisão
│   │   ├── api/routers/          # Endpoints REST + WebSocket + validação científica + mercado
│   │   ├── mcp/                  # Servidor Model Context Protocol (stdio / HTTP)
│   │   ├── services/             # Motor MPC estocástico (HiGHS), despacho SIN, backtest e catálogo NZB
│   │   └── config.py             # Definição centralizada de variáveis de ambiente (Pydantic Settings)
│   ├── models/                   # 16 modelos LightGBM quantílicos pré-treinados + calibração conformal
│   ├── data/
│   │   ├── metadata/             # Manifestos auditados das fontes públicas (ONS / INMET)
│   │   └── processed/            # Métricas e previsões de validação out-of-time (holdout)
│   ├── scripts/                  # Pipeline reproduzível de ingestão, treino, avaliação e build dos artigos
│   ├── tests/                    # Suíte de testes automatizados (Pytest)
│   └── .env.example              # Modelo documentado de variáveis de ambiente do backend
├── Documentos/                   # Produção científica e material didático público
│   ├── ARTIGO_LEITURA.md         # Versão de Leitura acessível (~4 páginas — Meios Energéticos / UNICAMP)
│   ├── ARTIGO_COMPLETO_FINAL.md  # Versão Estendida completa (formulação matemática, 16 alvos e apêndices)
│   └── apresentacao/             # Slides HTML interativos (6 slides / 10 min) + roteiro de apresentação
├── scripts/                      # Utilitários gerais (health_check.py e gerador das 18 figuras científicas)
├── monitoring/                   # Configurações Prometheus, Grafana, Loki e Alertmanager
├── nginx/                        # Proxy reverso para implantação containerizada
├── CONFIGURACAO_API_KEYS.md      # Guia detalhado de chaves de API com links oficiais (Humanos & IA)
├── AGENTS.md                     # Instruções estruturadas para leitura por Modelos de IA e Agentes
├── DEPLOY.md                     # Guia de deploy com Docker Compose em produção
├── docker-compose.yml            # Orquestração completa de containers
└── LICENSE                       # Licença MIT
```

---

## 5. Artigos e Apresentação Interativa

Todo o material científico e didático está integrado diretamente na página inicial da aplicação web e também disponível em Markdown/HTML dentro de `Documentos/`:

1. **Versão de Leitura (`Documentos/ARTIGO_LEITURA.md`):** texto introdutório de aproximadamente 4 páginas, escrito em linguagem acessível explicando a Curva do Pato, a diferença entre Energia (MWh) e Potência (MW), previsão com faixa de segurança (`P10–P90`), baterias (`BESS`) e a arquitetura do Cockpit ONS-SIN.
2. **Versão Estendida (`Documentos/ARTIGO_COMPLETO_FINAL.md`):** manuscrito científico completo contendo formulação matemática de regressão quantílica LightGBM, calibração conformal heteroscedástica contínua, benchmark SARIMA Kalman e validação empírica nos 16 alvos do SIN.
3. **Apresentação Interativa (`Documentos/apresentacao/index.html`):** apresentação em 6 slides (10 minutos) com animações passo a passo da Curva do Pato e cronômetro integrado.

Caso edite qualquer um dos arquivos `.md` em `Documentos/`, basta regerar os bundles estáticos do frontend com:

```bash
python hermes-orchestrator/scripts/build_article_data.py
```

---

## 6. Testes e Verificação de Saúde

```bash
# Testes automatizados e build de produção do Frontend (Vitest + TypeScript + Vite)
cd cockpit-sin
npm test
npm run build

# Testes automatizados do Backend (Pytest)
cd ../hermes-orchestrator
uv run pytest tests/ -v

# Diagnóstico de saúde ponta a ponta (com backend na :8000 e frontend na :3000 em execução)
cd ..
python scripts/health_check.py
```

---

## 7. Licença

Distribuído sob a licença **MIT** (código-fonte) — consulte [LICENSE](LICENSE). Dados públicos originais seguem os termos abertos de seus respectivos órgãos (ONS Dados Abertos / CC BY 4.0, Copernicus ERA5, ANEEL, INMET).
