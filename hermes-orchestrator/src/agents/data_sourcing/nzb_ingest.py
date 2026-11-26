"""
Hermes Orchestrator - NZB (NetZero Brasil) Data Ingestion Agent
Fetches scenario data, indicators, overview, and capacity series from the NZB public API.
"""
import asyncio
import httpx
import pandas as pd
from datetime import datetime
from typing import Dict, Any, List, Optional
import structlog
from tenacity import retry, stop_after_attempt, wait_exponential_jitter, retry_if_exception_type

from sqlalchemy import select, func, and_, delete

from src.config import settings
from src.utils import CircuitBreaker, RateLimiter
from src.database import get_session
from src.models.database import (
    NZBScenario,
    NZBScenarioSelection,
    NZBOverview,
    NZBCapacitySeries,
    NZBNetRamp,
    NZBCrosswalkZone,
    DataSourceFile,
    GenerationObservation,
    LoadObservation,
)

logger = structlog.get_logger(__name__)

# NZB API Base URL
NZB_BASE_URL = "https://plataforma.netzero.eco.br"

# Rate limiter: NZB is public, but be polite (10 req/min)
NZB_RATE_LIMITER = RateLimiter(rate=10, per=60)
NZB_BREAKER = CircuitBreaker(failure_threshold=5, recovery_timeout=60)

# Default headers
DEFAULT_HEADERS = {
    "User-Agent": "Hermes-Orchestrator/1.0 (NZB Ingestion)",
    "Accept": "application/json",
}


class NZBIngestAgent:
    """Agent for fetching data from NetZero Brasil public API."""

    def __init__(self, base_url: str = NZB_BASE_URL):
        self.base_url = base_url.rstrip("/")
        self.client = httpx.AsyncClient(
            timeout=httpx.Timeout(connect=10.0, read=120.0, write=10.0, pool=10.0),
            limits=httpx.Limits(max_connections=5, max_keepalive_connections=3),
            headers=DEFAULT_HEADERS,
        )

    async def close(self):
        await self.client.aclose()

    async def _rate_limited_get(self, path: str, params: Dict = None) -> Dict:
        """Rate-limited GET with circuit breaker."""
        await NZB_RATE_LIMITER.acquire()

        async def _do_get():
            url = f"{self.base_url}{path}"
            response = await self.client.get(url, params=params)
            response.raise_for_status()
            return response.json()

        return await NZB_BREAKER.call(_do_get)

    # ========== SCENARIOS CATALOG ==========

    async def list_scenarios(self) -> List[Dict]:
        """GET /api/results/scenarios — lista de cenários com metadados."""
        logger.info("nzb_list_scenarios_start")
        data = await self._rate_limited_get("/api/results/scenarios")
        logger.info("nzb_list_scenarios_done", count=len(data) if isinstance(data, list) else 0)
        return data if isinstance(data, list) else []

    async def list_scenarios_detailed(self) -> List[Dict]:
        """GET /api/scenarios — cenários com selections (os 39 parâmetros).
        
        Note: This endpoint uses 'jobId' instead of 'scenarioId'. We need to cross-reference
        with list_scenarios() which has the scenarioId.
        """
        logger.info("nzb_list_scenarios_detailed_start")
        data = await self._rate_limited_get("/api/scenarios")
        logger.info("nzb_list_scenarios_detailed_done", count=len(data) if isinstance(data, list) else 0)
        return data if isinstance(data, list) else []

    # ========== SCENARIO DATA ==========

    async def fetch_cards(self, territory: str = "BR") -> List[Dict]:
        """GET /api/results/cards — métricas-síntese por cenário."""
        logger.info("nzb_fetch_cards_start", territory=territory)
        data = await self._rate_limited_get("/api/results/cards", {"territory": territory})
        logger.info("nzb_fetch_cards_done", count=len(data) if isinstance(data, list) else 0)
        return data if isinstance(data, list) else []

    async def fetch_overview(self, scenario_id: str, territory: str = "BR") -> Dict:
        """GET /api/results/overview — indicadores por cenário × território."""
        logger.info("nzb_fetch_overview_start", scenario_id=scenario_id[:8], territory=territory)
        data = await self._rate_limited_get(
            "/api/results/overview", {"scenarioId": scenario_id, "territory": territory}
        )
        logger.info("nzb_fetch_overview_done", scenario_id=scenario_id[:8], territory=territory)
        return data if isinstance(data, dict) else {}

    async def fetch_indicators(self, scenario_id: str) -> List[Dict]:
        """GET /api/results/indicators — catálogo de 47 variáveis em 11 grupos."""
        logger.info("nzb_fetch_indicators_start", scenario_id=scenario_id[:8])
        data = await self._rate_limited_get("/api/results/indicators", {"scenarioId": scenario_id})
        logger.info("nzb_fetch_indicators_done", scenario_id=scenario_id[:8], groups=len(data) if isinstance(data, list) else 0)
        return data if isinstance(data, list) else []

    async def fetch_series(
        self,
        scenario_id: str,
        variable_group: str,
        variable_names: List[str],
        models: List[str] = None,
        territory: str = "BR",
        classes: Dict[str, List[str]] = None,
        breakdown: str = None,
    ) -> Dict:
        """
        GET /api/results/series — séries temporais.
        Contrato descoberto no spike (23/10): variableGroup + variableName[] + model[] + territory + classes{} + breakdown.
        Ex: variable_group="Energy supply and use", variable_names=["Power installed capacity"],
            models=["Macro"], classes={"class1": ["Wind", "Solar photovoltaic"]}, breakdown="class1"
        """
        logger.info(
            "nzb_fetch_series_start", scenario_id=scenario_id[:8], group=variable_group, vars=variable_names
        )
        params = {"scenarioId": scenario_id, "variableGroup": variable_group}
        for v in variable_names:
            params.setdefault("variableName", []).append(v)
        if models:
            for m in models:
                params.setdefault("model", []).append(m)
        params["territory"] = territory
        if classes:
            for k, vals in classes.items():
                for v in vals:
                    params.setdefault(k, []).append(v)
        if breakdown:
            params["breakdown"] = breakdown

        data = await self._rate_limited_get("/api/results/series", params)
        logger.info("nzb_fetch_series_done", scenario_id=scenario_id[:8])
        return data if isinstance(data, dict) else {}

    # ========== PERSISTENCE ==========

    async def _get_or_create_source_file(self, scenario_id: str, scenario_name: str, n_rows: int) -> DataSourceFile:
        """Cria ou recupera registro de origem em data_source_files."""
        async with get_session() as session:
            from sqlalchemy import select
            from ulid import ULID
            result = await session.execute(
                select(DataSourceFile).where(
                    DataSourceFile.dataset_key == "nzb_scenario",
                    DataSourceFile.sha256 == scenario_id  # usar scenario_id como hash identificador
                )
            )
            existing = result.scalar_one_or_none()
            if existing:
                return existing

            sf = DataSourceFile(
                id=str(ULID()),
                dataset_key="nzb_scenario",
                resource_id=scenario_id,
                source_filename=f"nzb_scenario_{scenario_id}.json",
                source_url=f"{NZB_BASE_URL}/api/results/scenarios",
                sha256=scenario_id,  # pseudo-hash único por cenário
                file_size_bytes=0,  # será atualizado se necessário
                source_row_count=n_rows,
                source_updated_at_raw=datetime.now().isoformat(),
                retrieved_at=datetime.now(),
                source_time_basis="scenario_horizon",
                load_status="downloaded",
                metadata_json={"scenario_name": scenario_name},
            )
            session.add(sf)
            await session.flush()
            await session.refresh(sf)
            return sf

    async def persist_scenario(self, scen_data: Dict, source_file: DataSourceFile) -> NZBScenario:
        """Persiste cenário em nzb_scenarios."""
        async with get_session() as session:
            from sqlalchemy import select
            result = await session.execute(
                select(NZBScenario).where(NZBScenario.scenario_id == scen_data["scenarioId"])
            )
            existing = result.scalar_one_or_none()
            if existing:
                # update
                existing.scenario_name = scen_data.get("scenarioName", "")
                existing.n_rows = scen_data.get("rows", 0)
                existing.imported_at = datetime.fromisoformat(scen_data["importedAt"].replace("Z", "+00:00"))
                existing.source_file_id = source_file.id
                existing.status = "staged"
                existing.metadata_json = scen_data
                await session.flush()
                return existing

            scenario = NZBScenario(
                scenario_id=scen_data["scenarioId"],
                scenario_name=scen_data.get("scenarioName", ""),
                n_rows=scen_data.get("rows", 0),
                imported_at=datetime.fromisoformat(scen_data["importedAt"].replace("Z", "+00:00")),
                source_file_id=source_file.id,
                status="staged",
                metadata_json=scen_data,
            )
            session.add(scenario)
            await session.flush()
            await session.refresh(scenario)
            return scenario

    async def persist_selections(self, scenario_id: str, selections: Dict) -> List[NZBScenarioSelection]:
        """Persiste os 39 parâmetros (selections) do cenário."""
        if not selections:
            return []

        async with get_session() as session:
            from sqlalchemy import select, delete
            # limpar existentes
            await session.execute(
                delete(NZBScenarioSelection).where(NZBScenarioSelection.scenario_id == scenario_id)
            )

            records = []
            for param_id, value in selections.items():
                if isinstance(value, dict):
                    option_code = value.get("value", str(value))
                    option_value = value
                else:
                    option_code = str(value)
                    option_value = None

                sel = NZBScenarioSelection(
                    scenario_id=scenario_id,
                    parameter_id=str(param_id),
                    option_code=option_code,
                    option_value=option_value,
                )
                session.add(sel)
                records.append(sel)

            await session.flush()
            return records

    async def persist_overview(self, scenario_id: str, overview_data: Dict, territory: str) -> NZBOverview:
        """Persiste overview por cenário × território."""
        async with get_session() as session:
            from sqlalchemy import select
            result = await session.execute(
                select(NZBOverview).where(
                    NZBOverview.scenario_id == scenario_id,
                    NZBOverview.territory == territory
                )
            )
            existing = result.scalar_one_or_none()

            emissions = overview_data.get("emissions", {})
            economy = overview_data.get("economy", {})
            land_use = overview_data.get("landUse", [])

            if existing:
                existing.accumulated_emissions_h = emissions.get("accumulated")
                existing.gdp_growth = economy.get("gdpGrowth")
                existing.energy_cost_ratio = economy.get("energyCostRatio")
                existing.income_per_job = economy.get("incomePerJob")
                existing.employed_pop = economy.get("employedPopulation")
                existing.land_use_json = land_use
                existing.metadata_json = overview_data
                await session.flush()
                return existing

            overview = NZBOverview(
                scenario_id=scenario_id,
                territory=territory,
                year=overview_data.get("year", 2050),
                accumulated_emissions_h=emissions.get("accumulated"),
                gdp_growth=economy.get("gdpGrowth"),
                energy_cost_ratio=economy.get("energyCostRatio"),
                income_per_job=economy.get("incomePerJob"),
                employed_pop=economy.get("employedPopulation"),
                land_use_json=land_use,
                metadata_json=overview_data,
            )
            session.add(overview)
            await session.flush()
            await session.refresh(overview)
            return overview

    async def persist_capacity_series(self, scenario_id: str, series_data: List[Dict]) -> int:
        """
        Persiste nzb_capacity_series a partir de dados de 'Power installed capacity',
        'Power generation by type', 'Solar, wind and battery...additions'.
        Espera que series_data venha do endpoint /series já filtrado/agregado.
        """
        if not series_data:
            return 0

        async with get_session() as session:
            from sqlalchemy import select, delete
            await session.execute(
                delete(NZBCapacitySeries).where(NZBCapacitySeries.scenario_id == scenario_id)
            )

            count = 0
            for row in series_data:
                # Estrutura esperada: {scenarioId, variableName, model, year, value, subsystem?, technology?, ...}
                # O pipeline de agregação (preprocessing agent) deve normalizar antes de chamar isto.
                # Aqui assumimos formato já pronto: year, technology, subsystem, installed_capacity_mw, generation_mwh, capacity_additions_mw
                record = NZBCapacitySeries(
                    scenario_id=scenario_id,
                    subsystem=row.get("subsystem", "NE"),
                    technology=row.get("technology", "wind"),
                    year=row.get("year", 2025),
                    installed_capacity_mw=row.get("installed_capacity_mw"),
                    generation_mwh=row.get("generation_mwh"),
                    capacity_additions_mw=row.get("capacity_additions_mw"),
                )
                session.add(record)
                count += 1

            await session.flush()
            return count

    async def persist_net_ramp(self, scenario_id: str, ramp_data: List[Dict]) -> int:
        """Persiste nzb_net_ramp (perfil intradiário de rampa líquida)."""
        if not ramp_data:
            return 0

        async with get_session() as session:
            from sqlalchemy import select, delete
            await session.execute(
                delete(NZBNetRamp).where(NZBNetRamp.scenario_id == scenario_id)
            )

            count = 0
            for row in ramp_data:
                record = NZBNetRamp(
                    scenario_id=scenario_id,
                    subsystem=row.get("subsystem", "NE"),
                    horizon_year=row.get("horizon_year", 2035),
                    hour_of_day=row.get("hour_of_day", 0),
                    g_solar_mw=row.get("g_solar_mw"),
                    g_wind_mw=row.get("g_wind_mw"),
                    carga_mw=row.get("carga_mw"),
                    net_ramp_mw=row.get("net_ramp_mw"),
                    metadata_json=row.get("metadata", {}),
                )
                session.add(record)
                count += 1

            await session.flush()
            return count

    async def seed_crosswalk(self) -> int:
        """Popula nzb_crosswalk_zone com mapeamento 27 zonas NZB ↔ SIN/UF (uma vez)."""
        # Dados do Mass Report / metodologia
        crosswalk = [
            {"nzb_zone_admin": "AC", "sin_subsystem": "N", "uf": "AC"},
            {"nzb_zone_admin": "AL", "sin_subsystem": "NE", "uf": "AL"},
            {"nzb_zone_admin": "AM", "sin_subsystem": "N", "uf": "AM"},
            {"nzb_zone_admin": "AP", "sin_subsystem": "N", "uf": "AP"},
            {"nzb_zone_admin": "BA", "sin_subsystem": "NE", "uf": "BA"},
            {"nzb_zone_admin": "CE", "sin_subsystem": "NE", "uf": "CE"},
            {"nzb_zone_admin": "DF", "sin_subsystem": "SE", "uf": "DF"},
            {"nzb_zone_admin": "ES", "sin_subsystem": "SE", "uf": "ES"},
            {"nzb_zone_admin": "GO", "sin_subsystem": "SE", "uf": "GO"},
            {"nzb_zone_admin": "MA", "sin_subsystem": "NE", "uf": "MA"},
            {"nzb_zone_admin": "MG", "sin_subsystem": "SE", "uf": "MG"},
            {"nzb_zone_admin": "MS", "sin_subsystem": "S", "uf": "MS"},
            {"nzb_zone_admin": "MT", "sin_subsystem": "SE", "uf": "MT"},
            {"nzb_zone_admin": "PA", "sin_subsystem": "N", "uf": "PA"},
            {"nzb_zone_admin": "PB", "sin_subsystem": "NE", "uf": "PB"},
            {"nzb_zone_admin": "PE", "sin_subsystem": "NE", "uf": "PE"},
            {"nzb_zone_admin": "PI", "sin_subsystem": "NE", "uf": "PI"},
            {"nzb_zone_admin": "PR", "sin_subsystem": "S", "uf": "PR"},
            {"nzb_zone_admin": "RJ", "sin_subsystem": "SE", "uf": "RJ"},
            {"nzb_zone_admin": "RN", "sin_subsystem": "NE", "uf": "RN"},
            {"nzb_zone_admin": "RO", "sin_subsystem": "N", "uf": "RO"},
            {"nzb_zone_admin": "RR", "sin_subsystem": "N", "uf": "RR"},
            {"nzb_zone_admin": "RS", "sin_subsystem": "S", "uf": "RS"},
            {"nzb_zone_admin": "SC", "sin_subsystem": "S", "uf": "SC"},
            {"nzb_zone_admin": "SE", "sin_subsystem": "NE", "uf": "SE"},
            {"nzb_zone_admin": "SP", "sin_subsystem": "SE", "uf": "SP"},
            {"nzb_zone_admin": "TO", "sin_subsystem": "N", "uf": "TO"},
            # Extras: bacias hidro (15) e nós especiais
            {"nzb_zone_admin": "BACIA_AMAZONAS", "nzb_basin": "Amazonas", "sin_subsystem": "N"},
            {"nzb_zone_admin": "BACIA_PARANA", "nzb_basin": "Paraná", "sin_subsystem": "S"},
            {"nzb_zone_admin": "BACIA_TOCANTINS", "nzb_basin": "Tocantins", "sin_subsystem": "N"},
            {"nzb_zone_admin": "BACIA_SAO_FRANCISCO", "nzb_basin": "São Francisco", "sin_subsystem": "NE"},
            {"nzb_zone_admin": "BACIA_PARANAIBA", "nzb_basin": "Paranaíba", "sin_subsystem": "SE"},
            {"nzb_zone_admin": "ITAIPU", "sin_subsystem": "ITA", "mac_from_sin": True},
            {"nzb_zone_admin": "BELO_MONTE", "sin_subsystem": "BM", "mac_from_sin": True},
            {"nzb_zone_admin": "IMPERATRIZ", "sin_subsystem": "IMP", "mac_from_sin": True},
        ]

        async with get_session() as session:
            from sqlalchemy import select, delete
            await session.execute(delete(NZBCrosswalkZone))

            count = 0
            for row in crosswalk:
                record = NZBCrosswalkZone(
                    nzb_zone_admin=row["nzb_zone_admin"],
                    nzb_basin=row.get("nzb_basin"),
                    sin_subsystem=row["sin_subsystem"],
                    uf=row.get("uf"),
                    mac_from_sin=row.get("mac_from_sin", False),
                )
                session.add(record)
                count += 1

            await session.flush()
            return count


async def nzb_ingest_catalog(source: str = None, payload: Dict = None) -> Dict:
    """Job entrypoint: ingere catálogo de cenários + selections + overview + cards.
    Compatível com job_queue (assinatura source, payload) e chamada direta (sem args)."""
    agent = NZBIngestAgent()
    try:
        # 1. Listar cenários
        scenarios = await agent.list_scenarios()  # has scenarioId (UUID), scenarioName, rows, importedAt
        detailed = await agent.list_scenarios_detailed()  # has number, label, selections, jobId (== scenarioId)
        cards = await agent.fetch_cards("BR")  # has scenarioId, scenarioName, year, etc.

        # Build lookup for selections using jobId as key (jobId == scenarioId)
        selections_by_id = {s["jobId"]: s.get("selections", {}) for s in detailed}
        cards_by_id = {c["scenarioId"]: c for c in cards}

        results = {"scenarios": 0, "selections": 0, "overviews": 0, "errors": []}

        for scen in scenarios:
            try:
                sid = scen["scenarioId"]
                source_file = await agent._get_or_create_source_file(sid, scen.get("scenarioName", ""), scen.get("rows", 0))
                await agent.persist_scenario(scen, source_file)
                results["scenarios"] += 1

                # selections
                if sid in selections_by_id:
                    await agent.persist_selections(sid, selections_by_id[sid])
                    results["selections"] += 1

                # overview (território BR)
                overview = await agent.fetch_overview(sid, "BR")
                if overview:
                    await agent.persist_overview(sid, overview, "BR")
                    results["overviews"] += 1

            except Exception as e:
                logger.error("nzb_ingest_scenario_error", scenario_id=scen.get("scenarioId", "?"), error=str(e))
                results["errors"].append({"scenario_id": scen.get("scenarioId"), "error": str(e)})

        # seed crosswalk (idempotente)
        await agent.seed_crosswalk()

        logger.info("nzb_ingest_catalog_done", **results)
        return results
    finally:
        await agent.close()


async def nzb_ingest_capacity_series(source: str = None, payload: Dict = None, scenario_ids: List[str] = None, territory: str = "BR") -> Dict:
    """Job entrypoint: ingere séries de capacidade para cenários alvo (F1).
    Compatível com job_queue (source, payload) e chamada direta (scenario_ids, territory).

    Contrato /series descoberto no spike (23/10):
      variableGroup + variableName[] + model[] + territory + classes{} + breakdown{classN}
    Estratégia: uma chamada por variável com breakdown=class1 retorna todas as tecnologias.
    """
    # Suporte a payload vindo do job queue: {"scenario_ids": [...], "territory": "BR"}
    if scenario_ids is None and isinstance(payload, dict):
        scenario_ids = payload.get("scenario_ids") or payload.get("scenarioIds")
        territory = payload.get("territory", territory)
    agent = NZBIngestAgent()
    try:
        if scenario_ids is None:
            # buscar do banco cenários com status 'staged'
            from sqlalchemy import select
            async with get_session() as session:
                result = await session.execute(
                    select(NZBScenario.scenario_id).where(NZBScenario.status.in_(["staged", "cleaned", "analysed"]))
                )
                scenario_ids = [r[0] for r in result.fetchall()]

        results = {"scenarios": 0, "capacity_rows": 0, "errors": []}

        # Mapa de tecnologia NZB -> canonical (usado no modelo)
        TECH_CANONICAL = {
            "Wind": "wind",
            "Solar photovoltaic": "solar",
            "Battery storage": "battery",
            "Hydropower": "hydro",
            "Natural gas": "gas",
            "Coal": "coal",
            "Nuclear": "nuclear",
            "Hydrogen": "hydrogen",
        }

        VARIABLE_GROUP = "Energy supply and use"
        VARIABLES = ["Power installed capacity", "Power generation by type",
                     "Solar, wind and battery average annual capacity additions"]

        for sid in scenario_ids:
            try:
                results["scenarios"] += 1

                # 1. Capacidade instalada (GW -> MW)
                cap = await agent.fetch_series(
                    sid, VARIABLE_GROUP, ["Power installed capacity"], models=["Macro"],
                    territory=territory, breakdown="class1",
                )
                # 2. Geração por tipo (GWh -> MWh)
                gen = await agent.fetch_series(
                    sid, VARIABLE_GROUP, ["Power generation by type"], models=["Macro"],
                    territory=territory, breakdown="class1",
                )
                # 3. Adições médias anuais (GW -> MW)
                add = await agent.fetch_series(
                    sid, VARIABLE_GROUP, ["Solar, wind and battery average annual capacity additions"],
                    models=["Macro"], territory=territory, breakdown="class1",
                )

                # Construir linhas persistíveis
                cap_by_tech = {s["name"]: {p["year"]: p.get("sum", 0.0) for p in s["points"]} for s in cap.get("series", [])}
                gen_by_tech = {s["name"]: {p["year"]: p.get("sum", 0.0) for p in s["points"]} for s in gen.get("series", [])}
                add_by_tech = {s["name"]: {p["year"]: p.get("sum", 0.0) for p in s["points"]} for s in add.get("series", [])}
                years = cap.get("years", [])

                rows = []
                for tech_nzb, tech in TECH_CANONICAL.items():
                    for year in years:
                        rows.append({
                            "scenario_id": sid,
                            "subsystem": territory,
                            "technology": tech,
                            "year": year,
                            "installed_capacity_mw": cap_by_tech.get(tech_nzb, {}).get(year) * 1000 if cap_by_tech.get(tech_nzb, {}).get(year) is not None else None,
                            "generation_mwh": gen_by_tech.get(tech_nzb, {}).get(year) * 1000 if gen_by_tech.get(tech_nzb, {}).get(year) is not None else None,
                            "capacity_additions_mw": add_by_tech.get(tech_nzb, {}).get(year) * 1000 if add_by_tech.get(tech_nzb, {}).get(year) is not None else None,
                        })

                count = await agent.persist_capacity_series(sid, rows)
                results["capacity_rows"] += count

            except Exception as e:
                logger.error("nzb_ingest_capacity_scenario_error", scenario_id=sid[:8], error=str(e))
                results["errors"].append({"scenario_id": sid, "error": str(e)})

        logger.info("nzb_ingest_capacity_series_done", **results)
        return results
    finally:
        await agent.close()


# Compatibilidade com padrão do pacote
fetch_nzb_data = nzb_ingest_catalog


# ============================================================
# NZB Aggregation — Fase 3 (net ramp F2)
# ============================================================

class NZBAggregateAgent:
    """Agente que agrega capacity_series → net_ramp via fatores de capacidade e crosswalk."""

    def __init__(self):
        pass

    async def _get_crosswalk_uf_to_subsystem(self) -> Dict[str, str]:
        """Retorna mapa UF → subsistema SIN."""
        async with get_session() as session:
            result = await session.execute(
                select(NZBCrosswalkZone.uf, NZBCrosswalkZone.sin_subsystem).where(NZBCrosswalkZone.uf.isnot(None))
            )
            return {r[0]: r[1] for r in result.fetchall()}

    async def _get_capacity_for_scenario(self, scenario_id: str) -> List[Dict]:
        """Busca capacity_series para um cenário."""
        async with get_session() as session:
            result = await session.execute(
                select(NZBCapacitySeries).where(NZBCapacitySeries.scenario_id == scenario_id)
            )
            rows = result.scalars().all()
            return [{
                "technology": r.technology,
                "year": r.year,
                "installed_capacity_mw": r.installed_capacity_mw,
                "generation_mwh": r.generation_mwh,
                "capacity_additions_mw": r.capacity_additions_mw,
            } for r in rows]

    async def _get_recent_load_profile(self, subsystem: str) -> Dict[int, float]:
        """Obtém perfil médio de carga por hora do dia (últimos 90 dias)."""
        async with get_session() as session:
            result = await session.execute(
                select(
                    func.strftime('%H', LoadObservation.source_timestamp).label('hour'),
                    func.avg(LoadObservation.value_mwmed).label('avg_load')
                ).where(
                    and_(
                        LoadObservation.subsystem == subsystem,
                        LoadObservation.value_mwmed.isnot(None),
                        LoadObservation.source_timestamp >= func.date('now', '-90 days')
                    )
                ).group_by('hour')
            )
            return {int(r[0]): r[1] for r in result.fetchall()}

    async def _get_solar_wind_cf_by_hour(self, subsystem: str) -> Dict[int, Dict[str, float]]:
        """Obtém fator de capacidade médio por hora do dia para solar/eólica (últimos 90 dias)."""
        async with get_session() as session:
            # Solar
            solar = await session.execute(
                select(
                    func.strftime('%H', GenerationObservation.source_timestamp).label('hour'),
                    func.avg(GenerationObservation.value_mwmed).label('avg_gen')
                ).where(
                    and_(
                        GenerationObservation.subsystem == subsystem,
                        GenerationObservation.technology == "Solar fotovoltaica",
                        GenerationObservation.value_mwmed.isnot(None),
                        GenerationObservation.source_timestamp >= func.date('now', '-90 days')
                    )
                ).group_by('hour')
            )
            solar_by_hour = {int(r[0]): r[1] or 0 for r in solar.fetchall()}

            # Wind
            wind = await session.execute(
                select(
                    func.strftime('%H', GenerationObservation.source_timestamp).label('hour'),
                    func.avg(GenerationObservation.value_mwmed).label('avg_gen')
                ).where(
                    and_(
                        GenerationObservation.subsystem == subsystem,
                        GenerationObservation.technology == "Eólica",
                        GenerationObservation.value_mwmed.isnot(None),
                        GenerationObservation.source_timestamp >= func.date('now', '-90 days')
                    )
                ).group_by('hour')
            )
            wind_by_hour = {int(r[0]): r[1] or 0 for r in wind.fetchall()}

            # Normaliza para CF (divide pelo max diário de cada tech)
            solar_max = max(solar_by_hour.values()) if solar_by_hour else 1
            wind_max = max(wind_by_hour.values()) if wind_by_hour else 1

            result = {}
            for h in range(24):
                result[h] = {
                    "solar_cf": solar_by_hour.get(h, 0) / solar_max,
                    "wind_cf": wind_by_hour.get(h, 0) / wind_max,
                }
            return result

    async def aggregate_scenario(self, scenario_id: str) -> int:
        """Agrega um cenário → nzb_net_ramp."""
        capacity_rows = await self._get_capacity_for_scenario(scenario_id)
        if not capacity_rows:
            logger.warning("nzb_aggregate_no_capacity", scenario_id=scenario_id)
            return 0

        # Pesos por subsistema baseados na capacidade real observada max
        WIND_WEIGHTS = {"NE": 22298, "N": 418, "S": 2064, "SE": 252, "CO": 100}
        SOLAR_WEIGHTS = {"NE": 18081, "N": 3655, "S": 7189, "SE": 28541, "CO": 500}
        BATTERY_WEIGHTS = {"NE": 3161, "N": 100, "S": 100, "SE": 500, "CO": 100}

        # Capacidade fatores médios por subsistema/tecnologia
        CAPACITY_FACTORS = {
            "NE": {"wind": 0.48, "solar": 0.165, "hydro": 0.55},
            "N":  {"wind": 0.48, "solar": 0.14,  "hydro": 0.60},
            "S":  {"wind": 0.32, "solar": 0.16,  "hydro": 0.55},
            "SE": {"wind": 0.50, "solar": 0.15,  "hydro": 0.50},
            "CO": {"wind": 0.45, "solar": 0.17,  "hydro": 0.55},
        }

        SIN_SUBSYSTEMS = ["N", "NE", "S", "SE", "CO"]

        uf_to_sub = await self._get_crosswalk_uf_to_subsystem()

        # Distribui capacidade BR → Subsistema usando pesos
        capacity_by_sub_year = {}
        for row in capacity_rows:
            tech = row["technology"]
            year = row["year"]
            cap = row["installed_capacity_mw"] or 0

            if tech == "wind":
                weights = WIND_WEIGHTS
            elif tech == "solar":
                weights = SOLAR_WEIGHTS
            elif tech == "battery":
                weights = BATTERY_WEIGHTS
            else:
                continue

            total = sum(weights.values())
            for sub in SIN_SUBSYSTEMS:
                cap_sub = cap * (weights.get(sub, 100) / total)
                capacity_by_sub_year.setdefault(year, {}).setdefault(sub, {"wind": 0, "solar": 0, "battery": 0})
                capacity_by_sub_year[year][sub][tech] += cap_sub

        # Perfil de carga por subsistema
        load_profiles = {}
        for sub in SIN_SUBSYSTEMS:
            load_profiles[sub] = await self._get_recent_load_profile(sub)

        # CF intradiário por subsistema
        cf_profiles = {}
        for sub in SIN_SUBSYSTEMS:
            cf_profiles[sub] = await self._get_solar_wind_cf_by_hour(sub)

        # Gera net_ramp para anos
        years = sorted(capacity_by_sub_year.keys())
        rows_to_insert = []

        for year in years:
            for hour in range(24):
                for sub in SIN_SUBSYSTEMS:
                    cap_sub = capacity_by_sub_year[year][sub]
                    solar_cf = cf_profiles[sub][hour]["solar_cf"]
                    wind_cf = cf_profiles[sub][hour]["wind_cf"]

                    g_solar_mw = cap_sub["solar"] * solar_cf * CAPACITY_FACTORS[sub]["solar"]
                    g_wind_mw = cap_sub["wind"] * wind_cf * CAPACITY_FACTORS[sub]["wind"]

                    carga_mw = load_profiles[sub].get(hour, 0)
                    if carga_mw == 0:
                        avg_load = sum(load_profiles[sub].values()) / 24 if load_profiles[sub] else 10000
                        carga_mw = avg_load

                    net_power = g_solar_mw + g_wind_mw - carga_mw

                    rows_to_insert.append({
                        "scenario_id": scenario_id,
                        "subsystem": sub,
                        "horizon_year": year,
                        "hour_of_day": hour,
                        "g_solar_mw": g_solar_mw,
                        "g_wind_mw": g_wind_mw,
                        "carga_mw": carga_mw,
                        "net_ramp_mw": net_power,
                        "metadata_json": {
                            "capacity_wind_mw": cap_sub["wind"],
                            "capacity_solar_mw": cap_sub["solar"],
                            "capacity_battery_mw": cap_sub["battery"],
                            "solar_cf_hour": solar_cf,
                            "wind_cf_hour": wind_cf,
                        }
                    })

        # Persiste
        async with get_session() as session:
            await session.execute(
                delete(NZBNetRamp).where(NZBNetRamp.scenario_id == scenario_id)
            )
            for r in rows_to_insert:
                session.add(NZBNetRamp(**r))
            await session.flush()
            logger.info("nzb_aggregate_scenario_done", scenario_id=scenario_id[:8], rows=len(rows_to_insert))
            return len(rows_to_insert)


async def nzb_aggregate_net_ramp(source: str = None, payload: Dict = None, scenario_ids: List[str] = None) -> Dict:
    """Job entrypoint: agrega net ramp para cenários alvo (F2)."""
    if scenario_ids is None and isinstance(payload, dict):
        scenario_ids = payload.get("scenario_ids") or payload.get("scenarioIds")

    if scenario_ids is None:
        async with get_session() as session:
            from sqlalchemy import select
            result = await session.execute(
                select(NZBCapacitySeries.scenario_id).distinct()
            )
            scenario_ids = list(set(r[0] for r in result.fetchall()))

    results = {"scenarios": 0, "net_ramp_rows": 0, "errors": []}
    agent = NZBAggregateAgent()

    for sid in scenario_ids:
        try:
            count = await agent.aggregate_scenario(sid)
            results["scenarios"] += 1
            results["net_ramp_rows"] += count
        except Exception as e:
            logger.error("nzb_aggregate_error", scenario_id=sid[:8], error=str(e))
            results["errors"].append({"scenario_id": sid, "error": str(e)})

    logger.info("nzb_aggregate_done", **results)
    return results