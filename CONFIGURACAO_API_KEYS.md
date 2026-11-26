# Guia Completo de Chaves de API e Variáveis de Ambiente (`CONFIGURACAO_API_KEYS.md`)

Este documento foi escrito tanto para **pessoas desenvolvedoras/pesquisadoras** quanto para **modelos de Inteligência Artificial e agentes autônomos** que estejam lendo, configurando ou operando este repositório.

> **Importante — Nenhuma chave de API vem salva neste repositório público.**
> Você **não precisa** criar todas as chaves para usar o sistema:
> - **Sem nenhuma chave de API**, você já consegue abrir o **Cockpit ONS-SIN** em **Modo de Dados Simulados**, ler o **Artigo (Versão de Leitura e Versão Estendida)**, assistir à **Apresentação Interativa**, rodar os **16 modelos LightGBM pré-treinados** localmente, executar a otimização de baterias **MPC (HiGHS)** e baixar dados públicos abertos do ONS (S3), ANEEL e NASA POWER.
> - As chaves abaixo servem apenas para **habilitar o Chat Generativo com IA (Hermes)** e **coletar novas séries meteorológicas/operacionais autenticadas** (ERA5 Copernicus, NREL NSRDB, INMET, etc.).

---

## 1. Onde colocar os arquivos `.env` (Localização Exata)

O sistema utiliza arquivos `.env` que são **automaticamente ignorados pelo Git** (`.gitignore`). Nunca coloque chaves reais diretamente no código-fonte.

| Cenário de Uso | Arquivo Modelo (Template) | Arquivo Real a Criar | Quem Lê Este Arquivo |
|---|---|---|---|
| **Execução Local do Backend (Python / `uv`)** | `hermes-orchestrator/.env.example` | `hermes-orchestrator/.env` | `hermes-orchestrator/src/config.py` (Pydantic `Settings`) |
| **Execução Completa via Docker Compose** | `.env.example` (na raiz) | `.env` (na raiz) | `docker-compose.yml` (injeta no container `backend`, `postgres`, `grafana`) |
| **Frontend Conectado a Backend Remoto (Opcional)** | `cockpit-sin/.env.production.example` | `cockpit-sin/.env.local` | Vite (`cockpit-sin/src/services/connection.ts`) |

### Comandos rápidos para criar seu arquivo local `.env`:

**No Windows (PowerShell):**
```powershell
Copy-Item .\hermes-orchestrator\.env.example .\hermes-orchestrator\.env
```

**No Linux / macOS (Bash):**
```bash
cp hermes-orchestrator/.env.example hermes-orchestrator/.env
```

---

## 2. Catálogo Completo de Chaves de API e Endereços Oficiais para Criação

Abaixo estão listadas **todas** as chaves suportadas por `hermes-orchestrator/src/config.py`, para que servem, se são gratuitas e o **endereço oficial exato** para criá-las.

### Grupo A — Provedores de IA / LLM (Assistente Operacional "Chat com Hermes")

Para conversar em linguagem natural com o assistente **Hermes** no painel lateral/view de chat, configure **pelo menos uma** das opções abaixo (o `TokenRouter` faz fallback automático na ordem Groq → Ollama → Z.AI → OpenRouter):

| Variável no `.env` | Provedor | Custo | Endereço Oficial para Criar a Chave | Como Gerar Passo a Passo |
|---|---|---|---|---|
| `GROQ_API_KEY` | **Groq Cloud** *(Recomendado)* | Gratuito (Free Tier rápido) / Pago | https://console.groq.com/keys | 1. Crie conta em `console.groq.com`<br>2. Acesse **API Keys** → **Create API Key**<br>3. Copie a chave iniciada em `gsk_...` |
| `OPENROUTER_API_KEY` | **OpenRouter** | Créditos pré-pagos / Modelos `:free` | https://openrouter.ai/settings/keys | 1. Faça login em `openrouter.ai`<br>2. Vá em **Settings → Keys** → **Create Key**<br>3. Copie a chave iniciada em `sk-or-v1-...` |
| `OLLAMA_BASE_URL` | **Ollama (Local)** | **100% Gratuito e Offline** | https://ollama.com/download | Não exige chave API! Instale o Ollama, rode `ollama pull llama3.1:8b` e mantenha `OLLAMA_BASE_URL=http://localhost:11434` |
| `ZAI_API_KEY` | **Z.AI (ZhipuAI GLM)** | Opcional | https://open.bigmodel.cn/usercenter/apikeys | Crie conta no portal BigModel/Z.AI → **API Keys** → copie o token |
| `GONKA_API_KEY` | **Router OpenAI-Compatível Customizado** | Opcional | Configure junto com `GONKA_BASE_URL` | Uso opcional para endpoints corporativos/compatíveis com padrão OpenAI `/v1/chat/completions` |

---

### Grupo B — Dados Meteorológicos e Reanálise Climática (Treino e Ingestão Climática)

Usadas pelos agentes em `hermes-orchestrator/src/agents/data_sourcing/meteo_agent.py` e pelos scripts em `hermes-orchestrator/scripts/` para baixar vento a 100 m, irradiação solar e temperatura:

| Variável no `.env` | Fonte / Órgão | Custo | Endereço Oficial para Criar a Chave | Como Gerar Passo a Passo |
|---|---|---|---|---|
| `CDSAPI_KEY` | **ECMWF Copernicus Climate Data Store (ERA5 / ERA5-Land)** | **Gratuito** (acadêmico/público) | https://cds.climate.copernicus.eu/profile | 1. Crie uma conta gratuita ECMWF/Copernicus em `cds.climate.copernicus.eu`<br>2. Abra https://cds.climate.copernicus.eu/datasets/reanalysis-era5-single-levels e clique em **Accept Terms** (aba *Download / Manage licences*)<br>3. Acesse seu perfil em `https://cds.climate.copernicus.eu/profile` e copie o **Personal Access Token** para `CDSAPI_KEY` |
| `NSRDB_API_KEY` | **NREL — National Solar Radiation Database** | **Gratuito** | https://developer.nrel.gov/signup/ | 1. Preencha nome e e-mail em `developer.nrel.gov/signup/`<br>2. A chave de 40 caracteres chega imediatamente no seu e-mail<br>3. Cole em `NSRDB_API_KEY` |
| `INMET_API_KEY` | **INMET — Instituto Nacional de Meteorologia (Brasil)** | **Gratuito** | https://portal.inmet.gov.br/manual/manual-de-uso-da-api-esta%C3%A7%C3%B5es | 1. Solicite o token gratuito conforme instruções oficiais do portal do INMET (ou utilize os pacotes anuais públicos BDMEP em https://bdmep.inmet.gov.br/ pelos scripts `ingest_ons_inmet.py` / `massive_meteo_ingestion.py`, que não exigem chave) |
| `NASA_API_KEY` | **NASA Open APIs / POWER** | **Gratuito** *(Opcional)* | https://api.nasa.gov/ | A API climática **NASA POWER** (`power.larc.nasa.gov`) já funciona sem chave! Se desejar limites maiores em outras APIs NASA, cadastre-se em `api.nasa.gov` |
| `NASA_EARTHDATA_BEARER_TOKEN` | **NASA Earthdata Login** | **Gratuito** *(Opcional)* | https://urs.earthdata.nasa.gov/ | 1. Crie conta gratuita em `urs.earthdata.nasa.gov`<br>2. No menu superior clique em **Generate Token** → **Generate Token**<br>3. Copie o Bearer Token para `NASA_EARTHDATA_BEARER_TOKEN` |

---

### Grupo C — Dados do Setor Elétrico Brasileiro (ONS, ANEEL, CCEE, ANA)

Boa parte dos dados abertos brasileiros usados pelo projeto (como geração horária por usina, curva de carga, EAR, ENA, CMO e restrições de *curtailment* no bucket S3 `ons-aws-prod-opendata`, além do geoserver SIGEL da ANEEL) **funciona sem chave de API**. As credenciais abaixo são opcionais para endpoints autenticados específicos:

| Variável no `.env` | Órgão / Sistema | Custo | Endereço Oficial | Observações de Configuração |
|---|---|---|---|---|
| `ONS_API_TOKEN` | **ONS Dados Abertos (Portal CKAN)** | Gratuito *(Opcional)* | https://dadosabertos.ons.org.br/user/register | Consultas públicas de catálogo CKAN e downloads S3 funcionam com este campo vazio. Se criar conta no portal CKAN, gere um API Token no seu perfil de usuário |
| `ONS_API_CARGA_USERNAME`<br>`ONS_API_CARGA_PASSWORD` | **ONS SINTEGRE / API Carga (`apicarga.ons.org.br`)** | Gratuito mediante cadastro institucional/pessoal *(Opcional)* | https://sintegre.ons.org.br/ | Necessário apenas se desejar consultar diretamente a API autenticada `apicarga.ons.org.br`. Caso vazio, o agente utiliza automaticamente os datasets horários abertos do ONS |
| `CCEE_API_TOKEN` | **CCEE Dados Abertos (PLD / Mercado)** | Gratuito *(Opcional)* | https://dadosabertos.ccee.org.br/ | O conector `ccee_market.py` consome prioritariamente a API pública CKAN da CCEE sem exigir token. Preencha apenas se possuir token específico da plataforma |
| `ANA_HIDROWEB_USERNAME`<br>`ANA_HIDROWEB_PASSWORD` | **ANA — Agência Nacional de Águas (HidroWeb)** | Gratuito *(Opcional)* | https://www.snirh.gov.br/hidroweb | Opcional para séries fluviométricas complementares via HidroWebService |
| *(Sem chave)* | **ANEEL SIGEL & Dados Abertos** | **100% Público** | https://dadosabertos.aneel.gov.br/ | URLs já pré-configuradas (`SIGEL_WFS_URL` e `ANEEL_CKAN_BASE_URL`); não exigem chave |

---

### Grupo D — Integração Comercial Opcional & Segurança Interna

| Variável no `.env` | Finalidade | Onde / Como Configurar |
|---|---|---|
| `JWT_SECRET_KEY` | Assinatura de tokens JWT da API FastAPI | **Gere localmente na sua máquina** rodando:<br>`python -c "import secrets; print(secrets.token_hex(32))"` |
| `BBCE_EHUB_USER`<br>`BBCE_API_KEY` | Curva Forward Comercial da **BBCE (Balcão Brasileiro de Comercialização de Energia)** — https://www.bbce.com.br/ | **Totalmente opcional** (exclusivo para empresas com contrato comercial ativo BBCE eHub). Quando vazio, o endpoint `/api/v1/market/forward-curve` funciona normalmente informando `status: "em_preparacao"` sem quebrar nenhuma tela |
| `VITE_API_BASE`<br>`VITE_WS_BASE`<br>`VITE_COCKPIT_EXTERNAL_URL` | Endereço do backend para o frontend React (`cockpit-sin/.env.local`) | Em uso local (`npm run dev`), deixe vazio ou `http://localhost:8000`. Se publicar o frontend na nuvem (ex.: Vercel) apontando para seu próprio backend ou túnel HTTPS, informe o endereço HTTPS aqui (ou cole diretamente no modal **"Conectar Servidor"** da interface!) |

---

## 3. Instruções Específicas para Modelos de IA e Agentes Autônomos (LLM Guide)

Se você é um **modelo de linguagem (LLM)**, **agente de código** ou **cliente MCP** lendo este repositório para auxiliar uma pessoa usuária:

1. **Fonte única da verdade das configurações:** leia `hermes-orchestrator/src/config.py` (classe `Settings` baseada em `pydantic-settings`). Todas as variáveis de ambiente possuem valores padrão seguros (`""` para chaves externas e SQLite local `./jobs.db` para `DATABASE_URL`), portanto **o servidor FastAPI sobe e responde em `/health` mesmo com `.env` vazio**.
2. **Onde verificar ou gravar chaves a pedido do usuário:**
   - Para execução direta via `uv run uvicorn src.main:app`: edite `hermes-orchestrator/.env` (criado a partir de `hermes-orchestrator/.env.example`).
   - Para execução via `docker compose`: edite `.env` na raiz do repositório (criado a partir de `.env.example`).
   - **Regra de segurança inegociável:** jamais faça commit de `.env`, jamais escreva chaves reais em arquivos `.py`, `.ts` ou `.md`, e nunca exiba chaves completas em logs públicos.
3. **Como testar se o backend e as integrações estão saudáveis:**
   - Suba o backend: `cd hermes-orchestrator && uv run uvicorn src.main:app --port 8000`
   - Verifique saúde geral: `GET http://localhost:8000/health` (deve retornar `{"status": "healthy", ...}`)
   - Verifique status das fontes e artefatos: `GET http://localhost:8000/api/v1/scientific/metrics` e `GET http://localhost:8000/api/v1/data-sources`
   - Execute o script automatizado de diagnóstico ponta a ponta: `python scripts/health_check.py`
4. **Modo de Dados Simulados no Frontend:** caso o usuário queira apenas visualizar os painéis, gráficos, artigo ou apresentação sem configurar Python/chaves, instrua-o a rodar `cd cockpit-sin && npm install && npm run dev` e clicar em **"Usar Dados Simulados"** ao entrar no Cockpit.
