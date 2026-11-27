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


# PLANO ESTRATÉGICO INTEGRAL DE ALAVANCAGEM DE MERCADO — OPEN SYSTEM ELECTRIC (OPEN SOURCE → PRODUTO COMERCIAL B2B)

**Manual Operacional Completo em 16 Capítulos (Sem Truncamentos) elaborado pelos 17 Departamentos Públicos, 7 Cadeiras da Agência Secreta, Procuradoria Jurídica `$0`, Arquiteto Construtor e Assessor DoD 12/12 da Cidade Agêntica de Véspera — desenhado para que QUALQUER pessoa, fundador, consultoria ou empresa que clonar o repositório open source `github.com/susintegrado/open-system-eletric` tenha em mãos tudo o que precisa para transformar o código em um negócio comercial escalável no setor elétrico brasileiro.**

- **Repositório Base Auditado (Intacto):** `open-system-eletric/open-system-eletric/` (`https://github.com/susintegrado/open-system-eletric.git` · Licença **MIT** · Autor original: Luiz Antonio Goes Junior, RA 183019 · UNICAMP)
- **Data UTC:** `2026-11-27T10:43:03.449730+00:00` | **Ordem Real no Runtime:** `ord-c11c4336a5` (`17/17` departamentos, `DoD 12.0/12.0`)
- **Exame Clínico IGSO 360° (Baseline do Ativo Open Source):** **`43/90` (`47.78%` · `Nível 3 — Funcional / Travado`)** | **`scale_locked = True`** (Ativo técnico-científico **Nível 4 [7/10]** pronto para ser comercialmente destravado de `43/90` → `>= 68/90` em 90 dias!)
- **Inventário Real Verificado no Código-Fonte:** **9 Subsistemas** · **14 Routers FastAPI** · **73 Rotas API Reais** (vs. 12 obsoletas em `openapi.json`) · **39 Módulos de Agentes** · **16 Especialistas LightGBM 4×4 Calibrados** · **8 Ferramentas MCP** · **82 Arquivos TypeScript/React 19** (`40/40` testes Vitest aprovados).

---

# SUMÁRIO MESTRE DE NAVEGAÇÃO (16 CAPÍTULOS)

1. **CAPÍTULO 1** — Visão Executiva & Tese de Alavancagem Open-Source → Open-Core Comercial
2. **CAPÍTULO 2** — Raio-X Completo dos 9 Subsistemas, 73 Endpoints e 8 MCP Tools (Matriz de Prontidão Tier A / B / C)
3. **CAPÍTULO 3** — As 6 Vertentes Comerciais & Produtos Empacotáveis a Partir do Mesmo Código-Fonte
4. **CAPÍTULO 4** — Prova Científica, Auditoria dos 16 Modelos 4×4 e Valor Econômico BESS/MPC (`Forecast` + `Energia`)
5. **CAPÍTULO 5** — Inteligência Competitiva Completa, Mapa de Players e Fosso Defensável (`Pesquisa` + Cadeira 4)
6. **CAPÍTULO 6** — Playbook de Go-To-Market Fases 1 a 7 & Growth Loop Semanal `$0` (`Content` + `Sales`)
7. **CAPÍTULO 7** — Arquitetura Técnica Open-Core vs. Enterprise & Engenharia de Produção (`Dev` + `SaaS`)
8. **CAPÍTULO 8** — Máquina de Vendas B2B, Kit Sniper/ABM por Vertente, Demo de 15 Minutos e SPIN Selling (`Sales`)
9. **CAPÍTULO 9** — Estratégia de Pricing, Modelagem CFO 36 Meses & Unit Economics (`Finance`)
10. **CAPÍTULO 10** — Playbook de Customer Success, Piloto em Modo Sombra (30–90d) & Expansão NRR (`CS`)
11. **CAPÍTULO 11** — Blindagem Jurídica, MIT vs. Open-Core, Licenças de Dados, ANEEL/ONS/CCEE & Minuta MSA/DPA (`Procuradoria $0`)
12. **CAPÍTULO 12** — Identidade Visual, White-Label, Auditoria WCAG AAA (`DESIGN.md`) & Daltonismo (`Visual`)
13. **CAPÍTULO 13** — Motor de Aquisição Orgânica: LinkedIn, YouTube, GitHub Community & Vídeo (`YouTube` + `Video`)
14. **CAPÍTULO 14** — Checklist Obrigatório de Hardening, AppSec & Segurança Multi-Tenant (`Security`)
15. **CAPÍTULO 15** — Exame Clínico IGSO 360° Completo (45 Critérios) & Plano de Evolução `43/90 → 80/90` (`Operations`)
16. **CAPÍTULO 16** — Roadmap 0–30–60–90–180 Dias & 3 Trilhas Prontas por Perfil de Adotante (`PM` + `People` + Arquiteto Construtor)

---

# CAPÍTULO 1 — VISÃO EXECUTIVA & TESE DE ALAVANCAGEM OPEN-SOURCE → COMERCIAL

## 1.1. Por Que o Open System Electric É um Ativo Raro para Alavancagem Comercial
A maioria dos projetos open-source no setor energético para em notebooks Jupyter isolados ou scripts acadêmicos sem interface. A auditoria forense de `open-system-eletric/open-system-eletric/` comprovou que quem clona este repositório sob **Licença MIT** economiza entre **12 e 18 meses de P&D e engenharia sênior** (~R$ 600 mil a R$ 1,2 milhão em custo equivalente de desenvolvimento), herdando imediatamente:
- **Núcleo Científico Validado:** 16 modelos quantílicos LightGBM pré-treinados cobrindo 100% do SIN (`N`, `NE`, `S`, `SE` × `Eólica`, `Solar`, `Hidro`, `Carga`) com calibração conformal heteroscedástica contínua (`80,7%–90,5%` de cobertura em rampas) e benchmark estatístico SARIMA Kalman.
- **Superfície Comercial Multivertical Já Codificada:** 28 endpoints de mercado (`market.py`), otimizador linear HiGHS para BESS/Tarifa Branca (`mpc_engine.py`), ponte multi-escala NetZero Brasil (`nzb.py`), Gêmeo Digital 7 Zonas (`map.py`), simulador de contingências (`simulation.py`) e **8 ferramentas MCP** (`mcp/server.py`) para integração direta com agentes de IA corporativos.
- **Motor de Demonstração Instantânea (PLG Zero-Fricção):** o frontend React 19 (`cockpit-sin/`) possui `simulatedData.ts` (1.994 linhas) + artigos e apresentação embutidos, permitindo que qualquer pessoa apresente o sistema ao vivo em uma reunião comercial **em menos de 60 segundos, sem servidor e sem chaves de API**.

## 1.2. Os 4 Modelos de Monetização Recomendados sobre o Núcleo MIT
Quem adotar o repositório pode combiná-los progressivamente sem violar a licença MIT:
1. **Open-Core SaaS (Core MIT Público + Camada Enterprise Privada):** mantém gratuito o motor de inferência 16 alvos e o Cockpit local; cobra assinatura recorrente por **Vintage Ledger imutável (`issued_at`)**, **Multi-Tenant PostgreSQL + RBAC**, **conectores privados SCADA/BBCE/NWP**, **alertas SLA (Webhook/Teams/Slack/WhatsApp)** e **suporte de engenharia**.
2. **Deploy On-Premise / VPC Privada (Licença Anual + Suporte):** ideal para grandes geradoras, utilities e comercializadoras que proíbem envio de dados SCADA/contratuais para nuvem externa — utiliza o `docker-compose.yml` (9 serviços) endurecido dentro da VPC do cliente.
3. **Consultoria Productizada (Caixa Rápido no Dia 1):** usa o simulador HiGHS BESS (`SUB-04`), a ponte NZB (`SUB-05`) e o benchmark de rampas (`SUB-02`) para vender estudos fechados (R$ 15 mil a R$ 45 mil por estudo) financiando o produto SaaS sem depender de capital de risco.
4. **MCP-as-a-Service & Integração de Agentes Corporativos:** cobra por chamadas/assentos corporativos do servidor MCP (`SUB-07`) conectando dados auditados do SIN, rampas e recomendações BESS aos copilotos internos de mesas de trading e bancos.

---

# CAPÍTULO 2 — RAIO-X COMPLETO DOS 9 SUBSISTEMAS & 73 ENDPOINTS (PRONTIDÃO TIER A / B / C)

## 2.1. Mapa Auditado dos 9 Subsistemas do Repositório `open-system-eletric`

| Código | Subsistema Real no Repositório | Prontidão Comercial | Rotas | Papel na Alavancagem Comercial | Gap Obrigatório antes de Vender SLA |
|---|---|---|---:|---|---|
| `SUB-01` | **Ingestão de Dados Abertos & Clima** | Tier A (Core Ativo) | 4 | Motor ETL sem custo de licença base (ONS S3, ANEEL SIGEL, NASA POWER + ERA5/NSRDB/INMET BYOK). | Adicionar carimbo `issued_at` + `staleness_flag` (>90 min = DEGRADED/STALE) e conector SCADA privado BYOK. |
| `SUB-02` | **Previsão Probabilística 4x4, Nowcasting & Rampas OpSDA** | Tier A (Carro-Chefe Comercial) | 9 | Produto nº 1 de entrada (Piloto Modo Sombra): 16/16 alvos com cobertura em rampas >= 80,7% (até 90,5%). | Sincronizar métricas F0-T3 no manuscrito; enriquecer N_LOAD/NE_LOAD (FAR 33%–35%) com feriados e bulbo úmido. |
| `SUB-03` | **Suite de Mercado Elétrico, Trading, Varejo ACL & O&M** | Tier B (Alto Valor · Requer Validação de Piloto) / Tier C (BBCE BYOK) | 28 | Gera 4 produtos verticais extras prontos em código: Mesa de Trading, Calculadora ACL Varejista, O&M/Hosting Capacity e Exportação PSR. | Validar out-of-sample `pld-sombra` e `delta-ons` antes de vender SLA; manter BBCE/SIGA sob política Zero-Mock BYOK. |
| `SUB-04` | **Otimização MPC Trimodal, Tarifa Branca & Despacho BESS/SIN** | Tier A (Simulação Validada) / Tier B (Automação Física) | 6 | Consultoria/Software para projetos BESS LRCAP 2026 (30 MW / 4h / 85% RTE) e arbitragem Tarifa Branca (+4,31% / +R$ 19.660,25 validados em 168h). | Operar apenas como recomendação consultiva; comando físico EMS/SCADA exige certificação de rede e contrato Enterprise. |
| `SUB-05` | **Planejamento Multi-Escala NetZero Brasil & Ponte TDR** | Tier B (Consultoria & Estudos Estratégicos) | 8 | Ponte exclusiva entre planejamento plurianual (TDR 12 semanas do NZB) e operação horária de rampas/BESS — vendável para fundos, EPE, bancos e consultorias. | Empacotar relatórios de estresse 2030–2050 por subsistema com exportação CSV/Parquet e deck executivo. |
| `SUB-06` | **Gêmeo Digital Geoespacial (7 Zonas) & Simulador N-1** | Tier B (Visualização Executiva & Treinamento) | 12 | Sala de guerra visual para demos comerciais, treinamento de operadores de COG e simulação de contingências N-1 (PyPSA). | Conectar camadas de mapa a ativos reais do cliente (lat/lon e subestação) com RBAC por tenant. |
| `SUB-07` | **Orquestrador Hermes, Chat IA, Sentinel Guard & Servidor MCP** | Tier A (Diferencial Agêntico Único) | 8 | Permite vender 'SIN Intelligence as an MCP Tool' plugável em Claude/Cursor/agentes corporativos de trading e engenharia. | Adicionar autenticação por API Key/OAuth no MCP HTTP (:8001) e ativar os 4 testes pulados do Sentinel Guard. |
| `SUB-08` | **Rigor Científico, Artigos Embutidos & Demo Zero-Fricção** | Tier A (Máquina de Conversão PLG / Inbound) | 0 | Ativo de Product-Led Growth (PLG): qualquer prospect explora o produto vivo em 60 segundos no navegador sem instalar nada nem pedir chave. | Inserir CTA discreto de 'Agendar Piloto Modo Sombra 90d' e formulário de captura de leads no cabeçalho comercial white-label. |
| `SUB-09` | **Infraestrutura, Auth, Docker/Nginx, Observabilidade & OpenAPI** | Tier B (Exige Hardening P0 antes de Produção Multi-Tenant) | 0 | Pronto para deploy On-Premise VPC (Docker Compose) ou Cloud gerenciado com observabilidade empresarial completa. | P0: regenerar openapi.json (12->73 rotas), remover senhas fallback no compose, fixar ollama:latest, ativar 11 pytest pulados, endurecer CSP Nginx e ativar tenant_id + Postgres. |

## 2.2. Inventário Verificado dos 73 Endpoints FastAPI & 8 Ferramentas MCP
- **`market.py` (28 rotas · prefixo `/market`):** `/status`, `/health`, `/sync`, `/overview`, `/prices`, `/supply`, `/curtailment-and-ramps`, `/assets`, `/section/{section_id}`, `/meteo-vintages`, `/hydro`, `/bess-simulation`, `/regulation`, `GET/POST /journal`, `GET/POST/DELETE /portfolios`, `POST /scenarios/stress-test`, `/retail/tariffs`, `POST /retail/migration-calculator`, `/delta-ons`, `/pld-sombra`, `/hosting-capacity`, `/om-windows`, `/scenarios/historical`, `/export/psr-factory`, `/skill-scoreboard`.
- **`nzb.py` (8 rotas):** `/nzb/scenarios`, `/parameters`, `/capacity`, `/net-ramp`, `POST /stress`, `/tdr-comparison`, `/topology/7zones`, `/topology/7zones/flows`.
- **`simulation.py` (8 rotas):** `/simulation/scenarios`, `/state`, `/start`, `/pause`, `/speed`, `/reset`, `/tick`, `/report`.
- **`forecasts.py` (6 rotas):** `/forecasts`, `/ramp-events`, `/recommendations`, `/mpc/recommendations`, `/recommendations/mpc`, `/bottlenecks`.
- **`map.py` (4 rotas):** `/map/assets`, `/map/transmission`, `/map/weather`, `/map/ramp-alerts`.
- **`jobs.py` (4 rotas) & `system.py` (4 rotas):** `/jobs*`, `/queue/stats`, `/system/kpis`, `/system/net-ramp`, `/mpc/presets`, `POST /mpc/simulate`.
- **`scientific.py` (3 rotas), `agents.py` (2), `catalog.py` (2), `chat.py` (2), `observations.py` (1), `load_observations.py` (1).**
- **8 Ferramentas MCP (`hermes-orchestrator/src/mcp/server.py`):** `get_forecast`, `get_recommendations`, `get_grid_status`, `get_pipeline_health`, `trigger_job`, `get_job_status`, `list_jobs`, `get_ramp_events`.
- **ALERTA TÉCNICO DIA 1:** o arquivo estático `hermes-orchestrator/openapi.json` documenta apenas **12 rotas antigas**. Antes de distribuir SDKs ou fechar integração de API com clientes, regenerar imediatamente o `openapi.json` direto do app FastAPI vivo (73 rotas).

## 2.3. Regra de Ouro de Prontidão Comercial (Anti-Ilusão)
- **TIER A — Vender Hoje com Confiança:** Previsão 16 Alvos 4×4 (`cov_ramp >= 80,7%`), Alertas OpSDA, Simulador MPC BESS HiGHS (`+4,31%` reproduzido), Demo PLG `simulatedData.ts`, Servidor MCP (com auth adicionada).
- **TIER B — Vender em Piloto Validado (30–90 dias):** `curtailment-and-ramps`, `skill-scoreboard`, `om-windows`, `retail/migration-calculator`, `hosting-capacity`, `nzb/*`, `delta-ons` e `pld-sombra` (exigem validação out-of-sample com dados congelados antes de qualquer promessa de acurácia ou SLA).
- **TIER C — Manter Congelado / BYOK (Política Zero-Mock):** `market_forward` (BBCE comercial), `aneel_siga` (~30k usinas sob demanda), comando físico automático em BESS/usinas (VPP) e previsões multi-dia >24h sem backtest publicado por horizonte.

---

# CAPÍTULO 3 — AS 6 VERTENTES COMERCIAIS & PORTFÓLIO MULTI-PRODUTO

Qualquer empreendedor ou empresa que clonar o repositório NÃO precisa tentar vender tudo de uma vez. A matriz abaixo empacota o mesmo código-fonte em **6 vertentes comerciais independentes** (escolha 1 vertente âncora nos primeiros 90 dias e expanda por Land & Expand):

| Vertente | Produto Empacotável | Subsistemas Usados | Comprador (ICP) | Piloto 90d (R$) | MRR Pós-Piloto (R$) | Margem Bruta | Prontidão |
|---|---|---|---|---:|---:|---:|---|
| `VERT-01` | **Radar Probabilístico de Rampas do SIN (Core)** | `SUB-01 + SUB-02 + SUB-08` | Geradoras Eólicas & Solares (NE/SE) — Head de Operação / COG / Diretor de Engenharia | R$ 20,000 | R$ 5,500 | 83% | IMEDIATO (Tier A) |
| `VERT-02` | **Mesa de Trading, Carga Líquida, Curtailment & Skill Scoreboard** | `SUB-02 + SUB-03 + SUB-07` | Comercializadoras & Mesas de Risco — Head de Inteligência de Mercado / Trading Horário (PLD) | R$ 25,000 | R$ 8,500 | 82% | CURTO PRAZO (D+30 · Validar pld-sombra/delta-ons) |
| `VERT-03` | **Otimização BESS, Híbridas & Estudos LRCAP 2026 (HiGHS MPC)** | `SUB-04 + SUB-05 + SUB-02` | Desenvolvedores BESS, Integradores de Baterias, Fundos de Infraestrutura & Utilities | R$ 28,000 | R$ 7,500 | 85% | IMEDIATO (Tier A em Simulação) |
| `VERT-04` | **Acelerador ACL Varejista & Otimização Tarifa Branca** | `SUB-03 (`retail_market.py`) + SUB-04 (`mpc_engine.py`)` | Comercializadoras Varejistas, Gestoras de Energia & Grandes Consumidores Grupo A / GD+BESS | R$ 15,000 | R$ 4,500 | 86% | CURTO PRAZO (D+30 · Atualizar tarifas ANEEL por distribuidora) |
| `VERT-05` | **O&M Preditivo, Hosting Capacity & Gêmeo Digital 7 Zonas** | `SUB-03 (`om-windows`, `hosting-capacity`) + SUB-06 (`map/*`, `simulation/*`)` | Empresas de O&M Eólico/Solar, Distribuidoras, Transmissoras & Engenharias de Conexão | R$ 22,000 | R$ 6,500 | 81% | MÉDIO PRAZO (D+60 · Integrar coordenadas dos ativos do cliente) |
| `VERT-06` | **SIN Intelligence MCP-as-a-Service & Consultoria Multi-Escala NZB** | `SUB-07 (`mcp/server.py` 8 tools) + SUB-05 (`nzb/*`) + SUB-09` | Consultorias de Energia, Equipes de IA Corporativa de Utilities, Bancos & Centros de P&D | R$ 30,000 | R$ 16,500 | 83% | CURTO/MÉDIO PRAZO (D+45 · Auth no MCP HTTP :8001) |

### Como Escolher Sua Vertente Âncora no Dia 1
1. **Quer fechar o 1º contrato mais rápido com prova científica incontestável?** Comece pela **VERT-01 (Radar de Rampas para Geradoras NE/SE)** — é o único módulo com 16/16 modelos calibrados e auditoria Scopus já publicados.
2. **Quer caixa rápido em 30 dias via consultoria/estudos?** Comece pela **VERT-03 (Estudos BESS LRCAP 2026 + HiGHS MPC)** vendendo estudos fechados de dimensionamento e mitigação de rampa 17h–19h (R$ 25k–35k) e convertendo o cliente para a assinatura do simulador.
3. **Já atua com consumidores Grupo A ou comercialização varejista?** Empacote a **VERT-04 (`retail/migration-calculator` + Tarifa Branca MPC)** como ferramenta comercial white-label de fechamento de contratos ACL.
4. **Atende utilities, fundos ou mesas que já usam IA interna?** Empacote a **VERT-06 (SIN Intelligence MCP-as-a-Service + NZB)** vendendo acesso estruturado às 8 ferramentas MCP com Sentinel Guard.

---

# CAPÍTULO 4 — PROVA CIENTÍFICA, 16 MODELOS 4×4 & VALOR ECONÔMICO BESS (`Forecast` + `Energia`)

## 4.1. Estudo de Caso Eólico NE (Holdout Oficial Abr–Set/2026, `n = 4.391`)
- **LightGBM P50 (79 features causais + ERA5/ERA5-Land):** MAE `490,80 MWmed` (**−52,8%** vs. Persistência `1.038,71 MWmed`), RMSE `671,96 MWmed` (**−52,3%** vs. `1.409,73 MWmed`).
- **Benchmark Estatístico Forte (SARIMA(1,0,1)(0,1,1,24) Kalman 1-passo):** MAE `474,17 MWmed`, RMSE `646,10 MWmed` — argumento de extrema credibilidade em vendas técnicas: *mostra honestidade científica ao provar que o valor real do ML não é apenas no ponto, mas na banda probabilística calibrada que modelos lineares não entregam*.
- **Calibração Conformal Heteroscedástica (`width_model` L1 18 features, `Q_score = 3,0003`):** eleva cobertura de **68,4%** (crua) para **83,4% global** e **80,1% condicional em rampas** (`82,7%` UP / `75,9%` DOWN), com `POD = 0,930`, `FAR = 0,234`, `CSI = 0,725`, `SS_ramp = +0,597`, `r = 0,823`.

## 4.2. Matriz Completa dos 16 Especialistas 4×4 (Rodada F0-T3 Verificada em Disco)

| Alvo (4x4) | Subsistema | Fonte | Features | Holdout (h) | MAE P50 (MWmed) | Cob. Crua | Cob. Calibrada | Cob. em Rampas | Limiar P95 (MW/h) | POD | FAR | CSI |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `N_HYDRO` | N | HYDRO | 105 | 4031 | 331.95 | 66.5% | **92.3%** | **80.9%** | 2014.10 | 0.865 | 0.216 | **0.698** |
| `N_LOAD` | N | LOAD | 73 | 4031 | 192.91 | 48.8% | **91.9%** | **80.8%** | 383.33 | 0.750 | 0.354 | **0.531** |
| `N_SOLAR` | N | SOLAR | 73 | 4007 | 128.08 | 56.8% | **90.9%** | **80.7%** | 473.90 | 0.953 | 0.087 | **0.874** |
| `N_WIND` | N | WIND | 105 | 4031 | 24.37 | 77.4% | **98.3%** | **87.3%** | 106.21 | 0.767 | 0.215 | **0.634** |
| `NE_HYDRO` | NE | HYDRO | 105 | 4031 | 254.40 | 54.8% | **92.9%** | **80.9%** | 1215.30 | 0.919 | 0.099 | **0.835** |
| `NE_LOAD` | NE | LOAD | 73 | 4031 | 164.61 | 64.5% | **96.3%** | **81.2%** | 747.01 | 0.745 | 0.336 | **0.541** |
| `NE_SOLAR` | NE | SOLAR | 73 | 4011 | 374.58 | 49.0% | **89.4%** | **80.9%** | 3052.40 | 0.894 | 0.034 | **0.866** |
| `NE_WIND` | NE | WIND | 105 | 4031 | 511.03 | 68.2% | **95.6%** | **89.3%** | 1750.50 | 0.938 | 0.194 | **0.765** |
| `S_HYDRO` | S | HYDRO | 105 | 4031 | 468.27 | 70.9% | **96.9%** | **90.5%** | 2322.10 | 0.770 | 0.220 | **0.632** |
| `S_LOAD` | S | LOAD | 73 | 4031 | 172.50 | 62.3% | **89.0%** | **80.8%** | 1390.38 | 0.795 | 0.186 | **0.673** |
| `S_SOLAR` | S | SOLAR | 73 | 4031 | 50.41 | 68.2% | **94.4%** | **81.0%** | 1102.40 | 0.937 | 0.196 | **0.763** |
| `S_WIND` | S | WIND | 105 | 4031 | 57.90 | 73.6% | **97.4%** | **82.5%** | 266.27 | 0.780 | 0.168 | **0.674** |
| `SE_HYDRO` | SE | HYDRO | 105 | 4031 | 690.31 | 64.6% | **95.3%** | **80.8%** | 3538.80 | 0.927 | 0.164 | **0.784** |
| `SE_LOAD` | SE | LOAD | 73 | 4031 | 369.92 | 63.7% | **88.6%** | **80.8%** | 2993.82 | 0.851 | 0.165 | **0.728** |
| `SE_SOLAR` | SE | SOLAR | 73 | 4031 | 344.96 | 67.4% | **92.1%** | **80.8%** | 4286.10 | 0.946 | 0.033 | **0.917** |
| `SE_WIND` | SE | WIND | 105 | 4031 | 13.91 | 70.4% | **98.3%** | **81.2%** | 67.00 | 0.781 | 0.161 | **0.679** |

## 4.3. Evidência Econômica BESS / MPC (Auditoria Scopus Reproduzida `seed=42`)
- **Simulação 168h (Tarifa Branca + BESS + Hidráulica):** Custo MPC **R$ 436.292,92** vs. Convencional **R$ 455.953,17** (**+R$ 19.660,25 / +4,31%**) e vs. Baseline TB **R$ 460.067,95** (**+R$ 23.775,03 / +5,17%**); alívio direto de **2.298,52 kWh** na ponta.
- **Cenários LRCAP 2026 (30 MW / 4h / 85% RTE) & Stress NE 2035 (`bess_dispatch_results.csv`):** redução de até **10,74% (`860,14 MW`)** no pico da rampa líquida 17h–19h carregando na sobra solar (10h–14h) e descarregando no "pescoço do pato" (17h–19h).
- **Sinergia Exclusiva com NetZero Brasil (`SUB-05`):** a Máquina NZB (`MacroEnergy.jl`) agrega 8.760 h/ano em **12 semanas representativas (TDR = 2.016 h)** e omite parâmetros diretos de BESS/STATCOM/rampa. O Open System Electric entrega exatamente a **resolução operativa horária que os modelos de longo prazo agregam**.

---

# CAPÍTULO 5 — INTELIGÊNCIA COMPETITIVA COMPLETA & FOSSO DEFENSÁVEL (`Pesquisa` + Cadeira 4)

## 5.1. Matriz Competitiva Auditada (Fontes Públicas Verificadas — Anti-Colisão PASS)

| Categoria | Players Reais | O Que Eles Fazem Bem | Como o Open System Electric Vence (Sem Promessas Vazias) |
|---|---|---|---|
| **Operação, Curtailment & DESSEM (BR)** | **Volt Robotics**, PSR, Climatempo Energia, Tempo OK (TOKView), ABRACEEL/ONS | Contexto brasileiro, histórico de curtailment até 10 anos, comparação DESSEM/programação/realizado. | **NUNCA dizer "ninguém faz curtailment" ou "Delta-ONS é único".** Vencer propondo **benchmark cego pré-evento** com vintages congelados (`issued_at`), incerteza calibrada P10–P90 em 16 alvos e transparência open-source. |
| **Previsão Renovável Global (API)** | **Solcast/DNV** (Premium PV & Wind mai/2026), **Meteologica**, **Meteomatics**, **ENFOR**, **Vaisala** | Excelência em satélite/NWP por ativo individual e maturidade global de API. | Manter **neutralidade meteorológica**: ingerir NWP/forecast do cliente (inclusive Solcast/Climatempo) e vender a camada de **risco de rampa sistêmica do SIN + `skill-scoreboard` comparativo**. |
| **Carga Líquida & Preço** | **Amperon** (ERCOT/PJM/Europa), Hitachi Nostradamus AI | Acoplamento provado entre carga líquida, preço horário e workflow de trading. | Trazer a lógica de carga líquida acoplada para a **topologia de 4 subsistemas / 7 zonas e regras ONS/CCEE do Brasil** (sem importar números de P&L de ERCOT/PJM). |
| **BESS, VPP & Trading Automático** | **Fluence Mosaic**, **GridBeyond**, **Dexter Energy**, **emsys** | Otimização e bidding automático em mercados descentralizados (CAISO/ERCOT/Europa). | Atuar primeiro em **Modo Sombra consultivo** adaptado ao despacho centralizado do ONS e LRCAP 2026; exportar sinais para EMS/VPP apenas após homologação. |
| **Planejamento Plurianual** | **CEPEL (NEWAVE/DECOMP/DESSEM)**, **PSR (SDDP/OptGen)**, **PLEXOS**, **NetZero Brasil** | Estudos plurianuais de expansão, hidrologia e formação oficial do PLD. | Complementar via `export/psr-factory` e `nzb/tdr-comparison` como camada tática sub-horária de alerta e flexibilidade. |

## 5.2. O Fosso Defensável que Cresce com o Tempo (Moat Real)
Código MIT pode ser copiado; o **fosso comercial real** de quem alavancar o Open System Electric nasce de 4 ativos acumulativos que **não ficam no repositório público**:
1. **Base Histórica de Vintages Congelados (`issued_at` × realizado ONS):** após 12 meses operando em produção, você terá um histórico auditável insubstituível de acurácia real por evento de rampa.
2. **Taxonomia Brasileira de Eventos & Outcomes de Piloto:** correlação empírica entre rampas previstas, curtailment real e decisões de mesa/BESS no SIN.
3. **Conectores Privados & Integrações de Workflow:** adaptadores para SCADA de parques, BBCE eHub, PSR Factory, Power BI/Snowflake e servidores MCP autenticados.
4. **Credibilidade Comunitária + Distribuição em Rede:** ser o mantenedor/operador referência da plataforma open-source no ecossistema ABEEólica / ABSOLAR / ABRACEEL / universidades.

---

# CAPÍTULO 6 — PLAYBOOK DE GO-TO-MARKET (FASES 1 A 7) & GROWTH LOOP `$0`

## 6.1. As 7 Fases do Playbook Comercial Open-Core
1. **Fase 1 — DNA & PUV:** *"Para engenheiros de sala de controle, mesas de trading e desenvolvedores BESS expostos à Curva do Pato no SIN, o Open System Electric entrega inteligência probabilística calibrada (16 alvos >= 80,7%), otimização HiGHS e MCP auditável — validáveis em 90 dias de Modo Sombra sem alterar sua operação atual."*
2. **Fase 2 — Matriz ERRC (Oceano Azul):**
   - *Eliminar:* alegações genéricas ("primeiro do Brasil"), vendas caixa-preta sem benchmark, mocks silenciosos e promessas de lucro sem piloto.
   - *Reduzir:* fricção de avaliação técnica (Demo Modo Simulado em 60s) e custo de prova de valor (SQLite `$0` / Docker local).
   - *Elevar:* rigor probabilístico (P10–P90 calibrado), auditabilidade de vintages (`issued_at`) e transparência de degradação (`stale` explícito).
   - *Criar:* **Piloto Cego em Modo Sombra (30–90d)** comparando lado a lado contra o fornecedor atual do cliente via `/market/skill-scoreboard`.
3. **Fase 3 — Escada de Valor em 4 Degraus:**
   - **Degrau 0 (PLG Gratuito — MIT · R$ 0):** GitHub + Demo Navegador + Artigo Leitura + Radar Semanal Público.
   - **Degrau 1 (Isca Consultiva — R$ 0 ou R$ 3.500):** Avaliação Preliminar por Subsistema/Ativo com dados públicos ONS/ANEEL (sem afirmar perda financeira sem SCADA).
   - **Degrau 2 (Prova de Valor — R$ 15.000 a R$ 30.000):** Piloto Modo Sombra de 90 dias com KPIs congelados no Anexo I e relatório semanal D+1.
   - **Degrau 3 (Recorrência SaaS / On-Premise — R$ 4.500 a R$ 16.500/mês):** API Pro, Suite Mercado/ACL/BESS ou Enterprise Multi-Tenant + MCP.
4. **Fase 4 — Código Verbal Anti-Hype:** falar a língua exata de engenheiros elétricos e traders (`MWmed`, `P10–P90`, `POD/FAR/CSI`, `curtailment`, `PLD`, `LRCAP`, `SoC`, `ERAC`, `issued_at`). Proibido jargão genérico de IA ("revolucionário", "disruptivo", "garantia de lucro").
5. **Fase 5 — Growth Loop Semanal `$0` (Auto-Sustentável):**
   1. **Toda segunda-feira:** publicar o **"Radar Semanal de Rampas do SIN"** (LinkedIn + Newsletter + GitHub Discussions) usando apenas dados públicos do ONS — destacando os 3 maiores eventos da semana, erro entre ciclos e comportamento solar/eólico.
   2. **CTA único:** link para testar o Cockpit em Modo Simulado no navegador + oferecer uma **Avaliação Preliminar gratuita** da região/ativo do leitor.
   3. **Conversão:** levar o interessado para um **Piloto Modo Sombra (30–90d)** medido contra seu modelo atual.
   4. **Prova Social:** publicar estudo de caso anonimizado (autorizado) mostrando ganho real de antecedência, cobertura ou exposição evitada.
   5. **Canal Indireto:** firmar parcerias de distribuição com **consultorias de engenharia, integradores BESS, comercializadoras varejistas e associações (ABEEólica/ABSOLAR/ABRACEEL)** — entrando como complemento do stack existente.
6. **Fase 6 — Máquina Comercial & Demo de 15 Minutos:** detalhada no Capítulo 8.
7. **Fase 7 — Flywheel Land & Expand:** cliente entra por **VERT-01** (Rampas) -> no D+60 expande para **VERT-02** (Mercado/Curtailment/Scoreboard) ou **VERT-03** (BESS) -> no Mês 6 ativa **VERT-06** (MCP interno).

---

# CAPÍTULO 7 — ARQUITETURA OPEN-CORE VS. ENTERPRISE & ENGENHARIA (`Dev` + `SaaS`)

## 7.1. Separação Limpa de Repositórios para Comercializar sem Conflito MIT
- **Repositório Público (`open-system-eletric` — MIT):** mantém o núcleo científico (16 modelos, conformal, HiGHS base, Cockpit Modo Simulado/Local, artigos, `AGENTS.md`). Serve como vitrine global de confiança, recrutamento e geração de leads.
- **Repositório Privado (`open-system-electric-enterprise` — Licença Comercial):** importa ou estende o core via pacote/módulo adicionando:
  1. **Multi-Tenant Auth & Isolation:** tabelas `tenants`, `users`, `token_blacklist` + `tenant_id` (PostgreSQL 16 + Row-Level Security).
  2. **Vintage Ledger Imutável (`forecast_vintages`):** grava `issued_at`, `data_cutoff_utc`, `model_sha256`, `staleness_status` (`fresh`/`degraded`/`stale`) e trava emissão de alertas de alta confiança se ONS/ERA5 atrasar `> 90 min`.
  3. **Conectores BYOK Privados:** ingestão criptografada de SCADA/PI System do cliente, BBCE eHub, feeds pagos Solcast/Meteologica/Climatempo e webhooks Slack/Teams/PagerDuty.
  4. **Autenticação MCP & Billing/Audit Trail:** API Keys por tenant no servidor MCP HTTP (`:8001`), rate limiting por plano e exportação de relatórios executivos em PDF/XLSX.

## 7.2. Pendências Técnicas Reais a Resolver na Semana 1 (Verificadas no Código)
1. **Regenerar `openapi.json`:** atualizar das **12 rotas obsoletas** para as **73 rotas reais** do FastAPI.
2. **Ativar os 11 testes backend pulados:** `test_auth.py` (3), `test_sentinel_guard.py` (4) e `test_feature_engine.py` (4) rodam com `skip` no ambiente padrão; isolar fixtures SQLite in-memory para 100% de execução no CI.
3. **Migrar Pydantic v2:** substituir `class Config` por `ConfigDict` em `hermes-orchestrator/src/auth/__init__.py:134`.
4. **Otimizar CI Frontend:** frontend Vitest já passa **40/40 testes em 8/8 arquivos (`30,84s`)**; configurar `pool: 'vmThreads'` reduz o overhead de `jsdom` (65% do tempo) pela metade.
5. **Sincronizar Manuscrito F0-T3:** alinhar resumo de `ARTIGO_COMPLETO_FINAL.md` com `models/*/model_info.json` (`01/11/2026`) e rodar `python hermes-orchestrator/scripts/build_article_data.py`.
6. **Publicar Demo Hosted Zero-Custo:** fazer deploy gratuito da pasta `cockpit-sin/` na Vercel (`vercel.json` já existe no repo!) operando em Modo Simulado como vitrine comercial 24/7.

---

# CAPÍTULO 8 — MÁQUINA DE VENDAS B2B, DEMO 15 MIN, ABM & SPIN SELLING (`Sales`)

## 8.1. Roteiro da Demo Comercial de 15 Minutos (Usando o Próprio Cockpit-SIN)
- **Min 0–2 (Diagnóstico Rápido):** confirmar qual é a dor dominante do prospect (rampa/curtailment NE, exposição horária PLD, dimensionamento BESS ou migração ACL).
- **Min 2–5 (Gêmeo Digital & Curva do Pato):** abrir o Cockpit em Modo Simulado (`cockpit-sin`) -> mostrar a malha 7 zonas, frequência 60 Hz e o pico de rampa vespertina 17h–19h.
- **Min 5–9 (Rigor Científico & Banda Calibrada P10–P90):** abrir `Rampas & IA` e `Rigor Científico` -> mostrar o salto de `68,4%` para `83,4%` global (`>= 80,7%` em todos os 16 alvos) e explicar o benchmark honesto contra SARIMA.
- **Min 9–12 (A Vertente do Prospect):** abrir `Mercado` (`curtailment-and-ramps` / `skill-scoreboard` / `retail`) OU `MPC BESS` (mostrando `+4,31%` validado em 168h) OU `Multi-Escala NZB`.
- **Min 12–15 (Fechamento sem Atrito — Modo Sombra):** propor **Piloto Modo Sombra de 90 dias** com KPIs congelados no Anexo I, sem comando físico e comparando lado a lado contra o fornecedor atual.

## 8.2. Cadência ABM Anti-Spam & Backtest Calibrado (Cadeira 5)
- **Protocolo Obrigatório:** domínio secundário dedicado com `SPF`, `DKIM 2048 bits` e `DMARC p=quarantine`; aquecimento 14–21 dias; teto de **25 e-mails hiperpersonalizados/dia** validados via `sellbird_verifier` (`$0`).
- **Backtest Calibrado da Cadeira 5:** modelo `multi_dept_plus_guarantee15_plus_ops8` — margem bruta `77.0%`, LTV/CAC `290.31x`, Payback `0.14 meses`, com trava HITL `HTTP 403` validada.
- **Roteiros Prontos para Todas as 6 Vertentes + Matriz de Objeções + Go/No-Go:** disponíveis na íntegra em `03_estrategia_growth_e_narrativa_humana/KIT_OPERACIONAL_SNIPER_ABM_SPIN_OSE.md`.

---

# CAPÍTULO 9 — PRICING, MODELAGEM CFO 36 MESES & UNIT ECONOMICS (`Finance`)

## 9.1. Estrutura de Preços Open-Core & Projeção em 3 Cenários (36 Meses)

| Cenário de Alavancagem | Perfil Operacional | Carteira Alvo | MRR (R$) | ARR (R$) | COGS Mensal | Margem Bruta | Payback CAC |
|---|---|---|---:|---:|---:|---:|---:|
| **Ano 1 — Bootstrapped (Solo)** | 1 fundador + 2 pilotos/tri + 5 contas Pro | 5 Pro (VERT-01/04) + 4 Estudos BESS/ano | R$ 27.500 | R$ 410.000 *(c/ estudos)* | R$ 4.750 | **82,7%** | **2,1 meses** |
| **Ano 2 — Tração (Time Enxuto 3p)** | Fundador + Eng. Dados + Comercial | 10 Pro + 4 Trading/BESS + 2 Enterprise | R$ 122.000 | R$ 1.464.000 | R$ 20.500 | **83,2%** | **2,0 meses** |
| **Ano 3 — Escala B2B / Canais** | 6–8 pessoas + 3 consultorias parceiras | 22 Pro + 10 Trading/BESS + 6 Enterprise | R$ 300.000 | R$ 3.600.000 | R$ 49.000 | **83,7%** | **1,9 meses** |

## 9.2. Por Que a Economia Unitária É Altamente Favorável
1. **Inferência CPU-Only:** os 16 modelos LightGBM + solver linear HiGHS rodam em CPU comum (`2–4 vCPU / 4–8 GB RAM`), eliminando contas proibitivas de GPU em nuvem.
2. **Política BYOK (Bring Your Own Key):** APIs comerciais caras (BBCE eHub, NWP privado Solcast/Meteologica, LLM corporativo) são pagas diretamente pela contratante — preservando margem bruta **> 82%**.
3. **Zero Capex antes da Receita:** SQLite local (`$0`) + Vercel Free (demo simulada) permitem validar os 2 primeiros clientes sem custo fixo mensal; Postgres gerenciado só liga no 1º contrato pago.

## 9.3. Fatura Auditada em 6 Camadas da Cidade Véspera (Ordem `ord-c11c4336a5`)
- **Tokens Reais (`cost_ledger`):** `48573` in / `2530` out em `17/17` departamentos | **Compute Bruto:** `US$ 0.242127` | **x402:** verificado (`signature_verified=1`) | **Fundo Garantidor:** `15,0%`.

---

# CAPÍTULO 10 — PLAYBOOK DE CUSTOMER SUCCESS & PILOTO MODO SOMBRA (`CS`)

- **Contrato de Valor Claro (D+0):** assinar Anexo I congelando subsistemas, baseline do cliente, métricas técnicas (`MAE`, `cobertura P10–P90`, `POD/FAR/CSI`, `antecedência mediana`) e regra de atribuição econômica.
- **TTFV em 7 Dias:** D+0 Kickoff -> D+3 Conexão API/Docker/Webhook + upload do baseline -> D+7 Primeiro Relatório D+1 gerado pelo módulo acoplado `sin_ramp_shadow_pilot_auditor`.
- **Cadência de Prova (Semanas 2 a 12):** toda semana a mesa recebe placar objetivo comparando *Open System Electric* vs. *Persistência* vs. *Forecast Atual* via `/market/skill-scoreboard`.
- **Health Score (0–100) & Anti-Churn:** abertura de relatórios D+1 (30%), interação com alertas (30%), cobertura conformal >= 80% (25%), frescor de feeds `< 90 min` (15%). Score `< 70` aciona recalibração dedicada em 48h.
- **Conversão D+90:** converter 50% do fee de piloto em crédito na assinatura anual e ativar a trilha **Land & Expand** (adicionar módulos de Mercado, BESS ou MCP).

---

# CAPÍTULO 11 — BLINDAGEM JURÍDICA, LICENÇA MIT, DADOS & MINUTA MSA/DPA (`Procuradoria $0`)

1. **Regras da Licença MIT para Qualquer Adotante Comercial:**
   - A licença MIT **permite uso comercial, modificação, distribuição, sublicenciamento e venda em produtos proprietários**, desde que **mantido o aviso de copyright e o texto da licença MIT** nos arquivos derivados do núcleo público.
   - **Boa prática Open-Core:** publicar contribuições/correções do núcleo sob MIT e manter extensões proprietárias (multi-tenant, conectores SCADA/BBCE, painéis customizados) em módulos separados sob licença comercial própria.
2. **Licenciamento das Fontes de Dados (CRÍTICO para Uso Comercial):**
   - **ONS Dados Abertos:** `CC BY 4.0` (uso comercial permitido com atribuição obrigatória).
   - **ANEEL / CCEE / INMET / NASA POWER:** dados públicos abertos com atribuição de fonte; respeitar limites de requisição e termos de cadastro SINTEGRE.
   - **ECMWF Copernicus (ERA5) & NREL NSRDB:** validar os termos da licença Copernicus (permite uso comercial com atribuição e aviso de modificação, sem garantia ECMWF) antes de redistribuir séries brutas.
   - **BBCE (`market_forward`):** estritamente comercial/privado — operar apenas em modelo **BYOK** com credenciais contratadas pelo cliente final.
3. **Regulação Setorial Elétrica (Lei nº 9.427/1996 · Procedimentos de Rede ONS Módulos 5 e 9):** incluir disclaimer expresso em UI, API e contratos de que o sistema fornece **apoio probabilístico consultivo** e não substitui despachos oficiais do ONS, formação do PLD (CCEE) ou ART/CREA do responsável técnico.
4. **Minuta Completa Pronta (MSA Piloto Modo Sombra + DPA LGPD + Marco Civil):** gravada em `05_dossie_executivo/MINUTA_CONTRATO_PILOTO_SAAS_E_PARECER_PROCURADORIA_OSE.md` com campos `[PENDENTE_INTAKE]` demarcados para preenchimento antes de assinatura externa.

---

# CAPÍTULO 12 — IDENTIDADE VISUAL, WHITE-LABEL & AUDITORIA WCAG AAA (`Visual`)

- **Contrato Visual `cockpit-sin/DESIGN.md`:** pronto para operação enterprise ou white-label (basta ajustar variáveis CSS em `src/design-system/tokens.ts` mantendo as travas anti-AI-slop: zero gradiente, zero neon, zero emoji, Inter + JetBrains Mono).
- **Contraste WCAG 2.1 Verificado:** `#F9FAFB/#0A0E17` = **18,83:1 (AAA)** · `#F9FAFB/#111827` = **17,09:1 (AAA)** · `#F9FAFB/#1E293B` = **13,65:1 (AAA)**.
- **Acessibilidade Daltonismo:** reforçar sempre pares `#EF4444/#10B981` e `#EAB308/#059669` com siglas (`NE/SE/S/N`), ícones geométricos distintos e rótulos textuais de severidade.

---

# CAPÍTULO 13 — AQUISIÇÃO ORGÂNICA: LINKEDIN, YOUTUBE, GITHUB & VÍDEO (`YouTube` + `Video`)

- **Estratégia GitHub Community (Autoridade Global):** manter `README.md`, `AGENTS.md` e `CONFIGURACAO_API_KEYS.md` impecáveis, adicionar `CONTRIBUTING.md`, `SECURITY.md`, GitHub Releases versionadas (v1.0) e link direto para a Demo Live na Vercel.
- **Calendário Editorial de 12 Semanas (LinkedIn + YouTube):**
  - *Semanas 1–4 (Fundação & Dor):* Curva do Pato 4.200 MW/2h; Por que MAE engana em rampas; Calibração Conformal explicada em 3 minutos; Demonstração do Cockpit em 60s.
  - *Semanas 5–8 (Mercado & BESS):* Quanto uma bateria BESS (30 MW/4h) corta da rampa 17h–19h no NE; O que o NetZero Brasil agrega em 12 semanas vs. operação horária; Política Zero-Mock em dados de energia; Como testar forecasts lado a lado (`skill-scoreboard`).
  - *Semanas 9–12 (IA & Cases):* Conectando o SIN ao Claude/Cursor via 8 ferramentas MCP; Como rodar um Piloto Modo Sombra sem risco operacional; Estudo de caso de rampa real da semana; Convite aberto para turma de Pilotos.
- **Vídeo Executivo Sincronizado:** entregue pronto em `06_audio_e_video_final/video_executivo_open_system_electric.mp4` (`20.0s`, `1280×720`, WAV 48kHz + ASS auditado via `ffprobe`).

---

# CAPÍTULO 14 — HARDENING OBRIGATÓRIO, APPSEC & SEGURANÇA MULTI-TENANT (`Security`)

| Prioridade | Trava de Segurança Obrigatória (Antes de Qualquer Cliente Externo) | Arquivo / Evidência |
|---|---|---|
| **P0** | Remover senhas default (`hermes_secure_pass`, `dev-secret-change-in-production`, `admin_secure_pass`) exigindo `${VAR:?erro}` | `docker-compose.yml` |
| **P0** | Exigir autenticação por API Key / JWT em rotas privadas e no servidor MCP HTTP (`:8001`) | `src/auth/__init__.py` · `src/mcp/server.py` |
| **P0** | Se mantiver o repo privado antigo `Energetico`, rotacionar as 6 chaves históricas pré-`af52cc6fe` | `AUDITORIA_SEGURANCA_GIT_SECRETS.md` |
| **P1** | Remover `skip` dos testes `test_auth.py` (3) e `test_sentinel_guard.py` (4) no CI | `hermes-orchestrator/tests/` |
| **P1** | Endurecer CSP Nginx (remover `'unsafe-eval'`) e restringir `/grafana/` por VPN/IP allowlist | `nginx/nginx.conf` |
| **P2** | Fixar tag/digest imutável do container Ollama (substituir `ollama/ollama:latest`) e ativar `gitleaks` no GitHub Actions | `docker-compose.yml` · `.github/workflows/` |

---

# CAPÍTULO 15 — EXAME CLÍNICO IGSO 360° COMPLETO (`43/90` → META `80/90`)

## 15.1. Painel dos 9 Órgãos (Baseline Atual vs. Metas D+90 e D+180)

| ID | Órgão IGSO | Baseline Atual | Maturidade Atual | Triagem | Departamentos NOS |
|---:|---|---:|---|---|---|
| 1 | **1. Inteligência & Mercado** | `6/10` | Nível 3 — Funcional / Travado | `ESTAVEL` | pesquisa, forecast, energia |
| 2 | **2. Comunicação Visual** | `7/10` | Nível 4 — Estruturado / Escalável | `ESTAVEL` | visual, video |
| 3 | **3. Growth & Vendas** | `2/10` | Nível 1 — Ponto Cego / Crítico | `P3` | sales |
| 4 | **4. Identidade Verbal & Copy** | `7/10` | Nível 4 — Estruturado / Escalável | `ESTAVEL` | content, youtube |
| 5 | **5. Produto, Operações & Entrega** | `7/10` | Nível 4 — Estruturado / Escalável | `ESTAVEL` | operations, pm, saas |
| 6 | **6. Financeiro, Pricing & Controladoria** | `2/10` | Nível 1 — Ponto Cego / Crítico | `P1` | finance |
| 7 | **7. Tech, Dados & Automação** | `7/10` | Nível 4 — Estruturado / Escalável | `P4` | dev, security, informatica |
| 8 | **8. Customer Success & Retenção** | `2/10` | Nível 1 — Ponto Cego / Crítico | `P3` | cs |
| 9 | **9. Pessoas, Cultura & Governança** | `3/10` | Nível 2 — Reativo / Artesanal | `P4` | people |

- **Trajetória Projetada:** Baseline **`43/90`** (Nível 3, `scale_locked=True`) → **D+30 Hardening & Sync: `56/90`** → **D+90 (1–2 Pilotos Sombra + Pricing + ABM): `69/90` (Nível 4 · `scale_locked=False`)** → **D+180 (5+ Contas Recorrentes + Multi-Tenant + MCP): `80/90` (Nível 5)**.

## 15.2. Auditoria Integral dos 45 Critérios (Provas Reais Verificadas)

### 1. Inteligência & Mercado — `6/10` (Nível 3 — Funcional / Travado)
- **C1 — Due Diligence & Compliance:** `1/2` (Parcial / Artesanal) — Licenca MIT e fontes abertas (ONS/ANEEL/CCEE/INMET/ERA5) mapeadas em CONFIGURACAO_API_KEYS.md; sem CNPJ/contrato comercial B2B constituido. | *Ação:* Definir PJ/regime fiscal e MSA/DPA antes do 1o piloto pago
- **C2 — Demanda & Voz do Cliente (VoC):** `1/2` (Parcial / Artesanal) — Dor da Curva do Pato e perfis de usuario documentados em MANIFESTO_PRODUTO_E_ARQUITETURA.md; sem entrevistas VoC/RFPs comerciais gravadas. | *Ação:* Conduzir 10 entrevistas de descoberta com COGs e mesas de trading
- **C3 — Engenharia Reversa Competitiva:** `2/2` (Estruturado / Auditável) — analise_competitiva_e_plano_operacional_cockpit_sin.md audita 10+ concorrentes com fontes oficiais + engenharia reversa NZB em 3 partes.
- **C4 — Posicionamento & Diferenciação:** `1/2` (Parcial / Artesanal) — Posicionamento open-core probabilistico claro, mas exige reconciliar claims do artigo academico vs. proposta comercial. | *Ação:* Unificar narrativa comercial no Portal e Deck entregues
- **C5 — Radar Contínuo & Win/Loss:** `1/2` (Parcial / Artesanal) — Analise competitiva pontual excelente; ainda sem Standing Orders continuos nem historico Win/Loss comercial. | *Ação:* Ativar monitoramento mensal de Volt/Solcast/ONS e registro Win/Loss
### 2. Comunicação Visual — `7/10` (Nível 4 — Estruturado / Escalável)
- **C1 — Estratégia Visual, Arquitetura & DBAs:** `2/2` (Estruturado / Auditável) — cockpit-sin/DESIGN.md estabelece contrato visual rigoroso anti-AI-slop e paleta dedicada para os 4 subsistemas do SIN.
- **C2 — Compliance Visual & Licenças:** `1/2` (Parcial / Artesanal) — Fontes Inter/JetBrains Mono abertas e 18 figuras autorais; sem busca/registro INPI para marca Open System Electric / Cockpit-SIN. | *Ação:* Executar busca de anterioridade INPI antes de investimento em marca
- **C3 — Sistema Core & Acessibilidade:** `2/2` (Estruturado / Auditável) — Tokens em src/design-system/tokens.ts com contraste verificado WCAG AAA (18,83:1 em #0A0E17/#F9FAFB).
- **C4 — DesignOps & Governança de IA:** `1/2` (Parcial / Artesanal) — DESIGN.md travado no cockpit-sin, porem site-scrollytelling e apresentacao HTML ainda fora de um DAM unico. | *Ação:* Unificar tokens CSS entre Cockpit, Portal e Scrollytelling
- **C5 — QA Visual & Mensuração:** `1/2` (Parcial / Artesanal) — Testes Vitest de componentes visuais (40/40); sem auditoria automatizada de daltonismo ou telemetria de CTR. | *Ação:* Reforcar icones/siglas para deuteranopia nos pares semanticos
### 3. Growth & Vendas — `2/10` (Nível 1 — Ponto Cego / Crítico)
- **C1 — Engenharia de Oferta & Mix de Canais:** `1/2` (Parcial / Artesanal) — ICP inicial (geradoras renovaveis e comercializadoras) delineado em analise_competitiva_e_plano_operacional_cockpit_sin.md. | *Ação:* Construir lista nominal de 30 contas-alvo NE/SE e BESS
- **C2 — Qualificação, Cadência & Speed-to-Lead:** `0/2` (Inexistente / Crítico) — Nenhuma infraestrutura outbound configurada (sem dominio secundario SPF/DKIM/DMARC nem cadencia ABM ativa). | *Ação:* Configurar dominio secundario e aquecimento de 14-21 dias
- **C3 — Playbooks & Sales Enablement:** `0/2` (Inexistente / Crítico) — Ausencia de CRM ativo, checklist Go/No-Go em uso ou processo SPIN documentado antes desta auditoria. | *Ação:* Adotar CONTROLE_PIPELINE_ABM_E_PILOTO_SOMBRA_OSE.xlsx e Kit SPIN
- **C4 — CRM & Previsibilidade (Forecast):** `1/2` (Parcial / Artesanal) — Modelo de Piloto Modo Sombra esbocado no plano operacional, mas sem tabela de precos B2B fechada. | *Ação:* Validar escada Piloto 90d (R$ 15k-25k) + SaaS Pro (R$ 5,5k/mes)
- **C5 — Laboratório de Growth & RevOps:** `0/2` (Inexistente / Crítico) — Zero pilotos comerciais concluidos com metricas auditadas de CAC, Win Rate ou LTV (trava scale_locked=True). | *Ação:* Fechar e concluir 1-2 Pilotos Modo Sombra de 90 dias
### 4. Identidade Verbal & Copy — `7/10` (Nível 4 — Estruturado / Escalável)
- **C1 — Código Linguístico & Voz:** `2/2` (Estruturado / Auditável) — Acervo excepcional: ARTIGO_COMPLETO_FINAL.md (168 KB), ARTIGO_LEITURA.md (4 pags), Apresentacao 6 slides e 18 figuras.
- **C2 — Messaging House & Narrativa:** `2/2` (Estruturado / Auditável) — Excelente adaptacao por publico (didatico, cientifico, humano via CONFIGURACAO_API_KEYS.md e agente via AGENTS.md).
- **C3 — Copy por Consciência & UX Writing:** `1/2` (Parcial / Artesanal) — Energetico/Documentos/ARTIGO_COMPLETO_FINAL.md retem placeholder 'Luiz [Sobrenome]' e drift de metricas F0-T3 vs. Abstract. | *Ação:* Sincronizar versao oficial F0-T3 e autoria em ambos os repos
- **C4 — SEO/GEO & VerbalOps (IA):** `1/2` (Parcial / Artesanal) — Artigo integrado a home do Cockpit-SIN, mas sem cadencia regular em LinkedIn/YouTube para captacao B2B. | *Ação:* Publicar 1 estudo tecnico semanal sobre rampas reais do SIN
- **C5 — Compliance Verbal & Performance:** `1/2` (Parcial / Artesanal) — consistency_manifest.json e relatorio_scopus_auditoria_calculos.md (9/9) auditam claims, pendentes de sync com F0-T3 (01/11/2026). | *Ação:* Regerar consistency_manifest pos-F0-T3 e rodar build_article_data.py
### 5. Produto, Operações & Entrega — `7/10` (Nível 4 — Estruturado / Escalável)
- **C1 — Especificação & Blindagem de Escopo:** `2/2` (Estruturado / Auditável) — Arquitetura modular completa: FastAPI 14 routers, 39 modulos de agentes, React 19/ECharts 6, MCP server e Modo Simulado.
- **C2 — Processos & POPs/SOPs Vivos:** `2/2` (Estruturado / Auditável) — Politica Zero-Mock formalizada em DECISAO_MODULOS_SEM_DADOS.md (BBCE/SIGA/users congelados como em_preparacao).
- **C3 — Capacidade & Teoria das Restrições:** `2/2` (Estruturado / Auditável) — Reprodutibilidade via uv.lock, Alembic, Git LFS, docker-compose (9 servicos), start_dev.ps1/.sh e health_check.py.
- **C4 — Suprimentos, Terceiros & Logística:** `1/2` (Parcial / Artesanal) — GitHub open-system-eletric limpo (0 logs/.env), mas workspace Energetico acumula 16 logs (34 MB), 480 MB db migrado e 4 .bak/orfaos. | *Ação:* Higienizar Energetico/ e arquivar pasta omni/ vazia
- **C5 — Quality Gates, Contingência & KPIs:** `0/2` (Inexistente / Crítico) — Ainda sem operacao 24/7 agendada em producao com monitoria de SLA e retreino champion/challenger automatizado. | *Ação:* Implementar staleness_flag + scorecard D+1 automatico no Piloto
### 6. Financeiro, Pricing & Controladoria — `2/10` (Nível 1 — Ponto Cego / Crítico)
- **C1 — Precificação Científica & Custos:** `1/2` (Parcial / Artesanal) — Decisao consciente SQLite $0 vs gatilho Postgres em MANIFESTO_PRODUTO_E_ARQUITETURA.md; sem orcamento FinOps cloud/APIs pagas. | *Ação:* Adotar politica BYOK para BBCE/NWP e monitorar custos cloud por tenant
- **C2 — Fluxo de Caixa & Capital de Giro:** `0/2` (Inexistente / Crítico) — Nenhuma tabela comercial de precificacao, calculo de margem bruta ou payback existente antes desta auditoria. | *Ação:* Adotar modelagem CFO Open-Core entregue na Pasta 10
- **C3 — Separação PF/PJ, DRE & Break-Even:** `0/2` (Inexistente / Crítico) — Projeto financiado integralmente como pesquisa independente/solopreneur sem reserva comercial dedicada. | *Ação:* Financiar infraestrutura cloud via fee de setup do 1o Piloto Modo Sombra
- **C4 — Orçamento & Inteligência Tributária:** `1/2` (Parcial / Artesanal) — Simulacao MPC 168h auditada (+4,31% / +R$ 19.660,25 vs Convencional), porem sem atribuicao em carteira real de cliente. | *Ação:* Validar regra de atribuicao economica no Anexo I do Piloto 90d
- **C5 — Governança, Viabilidade & Unit Economics:** `0/2` (Inexistente / Crítico) — Sem estrutura PJ, regime tributario ou processo de faturamento B2B/NFS-e definido. | *Ação:* Formalizar PJ e validar enquadramento fiscal com contabilidade
### 7. Tech, Dados & Automação — `7/10` (Nível 4 — Estruturado / Escalável)
- **C1 — Tech Stack & Integrações (SSOT):** `2/2` (Estruturado / Auditável) — 16/16 especialistas 4x4 calibrados com cobertura condicional em rampas >= 80,7% (ate 90,5%) + benchmark SARIMA Kalman + Scopus 9/9.
- **C2 — Higiene de Dados & BI em Camadas:** `2/2` (Estruturado / Auditável) — Observabilidade completa configurada: Structlog JSON, OpenTelemetry, Prometheus, Alertmanager, Grafana e Loki.
- **C3 — Automação & Orquestração de IA:** `1/2` (Parcial / Artesanal) — Sentinel Guard + JWT + portas internas fechadas OK, mas docker-compose.yml tem senhas default, ollama:latest e CSP unsafe-eval. | *Ação:* Executar checklist P0/P1 de hardening em 11/security/appsec_audit_report.md
- **C4 — Observabilidade & Resiliência:** `1/2` (Parcial / Artesanal) — GitHub open-system-eletric sem .env, porem historico antigo de Energetico expôs .env pre-af52cc6fe (rotacao manual pendente). | *Ação:* Concluir rotacao das 6 chaves de API nos portais oficiais
- **C5 — Cibersegurança, LGPD & Backup:** `1/2` (Parcial / Artesanal) — Frontend Vitest 40/40 PASS (8/8 arquivos); backend pytest pulou 11 testes em test_auth/sentinel_guard/feature_engine + aviso Pydantic. | *Ação:* Isolar fixtures in-memory e eliminar skips nos testes de seguranca
### 8. Customer Success & Retenção — `2/10` (Nível 1 — Ponto Cego / Crítico)
- **C1 — Handoff & Onboarding (Ativação):** `1/2` (Parcial / Artesanal) — Modo Dados Simulados no navegador + CONFIGURACAO_API_KEYS.md reduzem friccao; falta playbook B2B de onboarding SCADA/carteira. | *Ação:* Executar jornada TTFV 7d definida em 11/cs/cs_retention_playbook.md
- **C2 — Suporte em Camadas & Crises:** `0/2` (Inexistente / Crítico) — Sem telemetria de adocao por cliente, Health Score operacional ou rastreio de alertas acionados vs. ignorados. | *Ação:* Instrumentar metricas de adocao e Health Score no Piloto Modo Sombra
- **C3 — Saúde da Carteira & Retenção:** `0/2` (Inexistente / Crítico) — Sem runbook de incidentes/SLA contratual para atrasos ou falhas de feeds ONS/INMET/ERA5. | *Ação:* Implantar staleness_flag explicito e runbook de contingencia
- **C4 — Expansão & Win-Back:** `1/2` (Parcial / Artesanal) — Feedback academico/banca documentado (Anotacoes Marcos, reuniao.md), mas sem ciclo estruturado de VoC comercial. | *Ação:* Realizar revisoes semanais D+1 com a mesa do cliente piloto
- **C5 — Advocacy & Closed-Loop Feedback:** `0/2` (Inexistente / Crítico) — Sem estrategia de expansao pos-piloto (Land & Expand para curtailment, BESS e multi-tenant). | *Ação:* Definir gatilho D+60/D+90 para upgrade de Piloto para SaaS anual
### 9. Pessoas, Cultura & Governança — `3/10` (Nível 2 — Reativo / Artesanal)
- **C1 — Arquitetura & Governança:** `1/2` (Parcial / Artesanal) — Autoria e agentes bem descritos em AGENTS.md, mas 100% da execucao humana concentrada em Luiz Antonio Goes Junior. | *Ação:* Formalizar fronteira RACI entre fundador, agentes Hermes e parceiros
- **C2 — Recrutamento & Onboarding 30-60-90:** `1/2` (Parcial / Artesanal) — Documentacao tecnica acima da media protege o codigo, porem Fator Onibus comercial e operacional e maximo (1 pessoa). | *Ação:* Padronizar scripts de operacao e limitar pilotos iniciais a 2 contas
- **C3 — Cultura, OKRs & Rituais:** `1/2` (Parcial / Artesanal) — Planos detalhados (PLANO_ACAO_CORRECOES, MANIFESTO, PLANO_IMPLEMENTACAO), mas dispersos em multiplos arquivos paralelos. | *Ação:* Consolidar backlog unico no Roadmap 30/60/90 entregue pelo PM
- **C4 — Performance, Incentivos & Carreira:** `0/2` (Inexistente / Crítico) — Sem scorecards formais de FPY, latencia e drift dos 39 modulos de agentes em operacao continua. | *Ação:* Acoplar painel de scorecards D+1 do sin_ramp_shadow_pilot_auditor
- **C5 — Conhecimento & Força Híbrida:** `0/2` (Inexistente / Crítico) — Sem parceiro comercial do setor eletrico ou suporte SRE para escalar multiplos clientes simultaneos. | *Ação:* Captar advisor/parceiro comercial com experiencia em geradoras/CCEE

---

# CAPÍTULO 16 — ROADMAP 0–30–60–90–180 DIAS & 3 TRILHAS POR PERFIL DE ADOTANTE (`PM` + `People`)

## 16.1. Cronograma Tático Universal (Dia 0 ao Dia 180)
- **Dias 0–7 (Setup & Vitrine PLG):** clonar `open-system-eletric`, subir demo `cockpit-sin` na Vercel (Modo Simulado), regenerar `openapi.json` (73 rotas), sincronizar métricas F0-T3 no artigo e publicar 1º Radar Semanal do SIN no LinkedIn.
- **Dias 8–30 (Hardening P0 & Empacotamento):** corrigir `docker-compose.yml`, CSP Nginx, 11 `pytest` pulados, Pydantic `ConfigDict`, implementar `issued_at` + `staleness_flag` em `/forecasts` e `/ramp-alerts` e acoplar `sin_ramp_shadow_pilot_auditor` (`09_arquiteto_construtor_modulo_acoplado/`).
- **Dias 31–60 (Máquina Comercial & Primeiras Calls):** configurar domínio ABM (`SPF/DKIM/DMARC`), finalizar MSA/DPA com PJ/CNPJ, prospectar 30 alvos nominais na vertente âncora escolhida e rodar 10–15 demos de 15 minutos.
- **Dias 61–90 (Pilotos Modo Sombra & Destravamento):** executar 1–2 Pilotos Modo Sombra de 90 dias com placar semanal D+1 (`/market/skill-scoreboard`) -> desbloquear `scale_locked`.
- **Dias 91–180 (Escala Open-Core & Expansão Multi-Vertente):** ativar PostgreSQL Multi-Tenant + conectores BYOK (SCADA/BBCE), expandir contas para BESS/Mercado/MCP e firmar 2–3 parcerias de canal com consultorias/integradoras.

## 16.2. Três Trilhas Prontas Conforme Quem Clona o Repositório
1. **Perfil A — Fundador Solo / Empreendedor Tech:** foco exclusivo em **VERT-01** (Radar de Rampas) ou **VERT-04** (ACL Varejista) com custo cloud `$0` até o 1º piloto; usar o Growth Loop Semanal no LinkedIn e limitar a 2 pilotos simultâneos (controle de Fator Ônibus).
2. **Perfil B — Consultoria de Engenharia / Integradora BESS / Comercializadora Varejista:** usar **VERT-03** (HiGHS BESS LRCAP 2026) + **VERT-05** (O&M/Hosting Capacity) + **VERT-04** (Calculadora ACL) em modo white-label para diferenciar propostas comerciais já no Mês 1 e gerar recorrência sobre a base atual de clientes.
3. **Perfil C — Equipe Interna de Geradora / Comercializadora / Utility:** fazer deploy On-Premise via `docker-compose.yml` endurecido na VPC interna, conectar feeds ONS/SCADA privados, rodar `skill-scoreboard` por 90 dias auditando seus fornecedores pagos atuais (Solcast/Climatempo/Volt) e expor as **8 ferramentas MCP** para os analistas internos.

## 16.3. Checklist Final "Pronto para Lançar" & Parecer PhD (6 Hard Gates)
- **Módulo Acoplado Pronto (`09_arquiteto_construtor_modulo_acoplado/`):** `sin_ramp_shadow_pilot_auditor` em sandbox isolado.
- **5 Itens de Intake que Cada Adotante Deve Preencher antes da 1ª Fatura:** (1) Razão Social/CNPJ e enquadramento fiscal (Anexo III/V vs. Presumido); (2) Domínio comercial + DNS `SPF/DKIM/DMARC`; (3) Escolha da Vertente Âncora (VERT-01 a 06); (4) Preenchimento dos campos `[PENDENTE_INTAKE]` da Minuta MSA/DPA; (5) Conclusão do Hardening P0 (Docker/Auth/Pytest/OpenAPI).
- **Parecer da Recepcionista Analista PhD:** **`APPROVED_RETURN_TO_WAITER (10.0/10.0)`** — 17/17 departamentos executados sem ociosidade, IGSO `43/90` 100% consistente entre todos os arquivos e clone GitHub original preservado intacto.
