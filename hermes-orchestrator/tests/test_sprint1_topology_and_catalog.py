"""
Sprint 1 Verification Tests (Plano Fase 2 v4.0):
- 3 novas tabelas de topologia (sin_zones, sin_interties, hydro_basin_zones)
- Migração Alembic fase2_001 aplicada com dados reais do Mass Report v1.0
- Catálogo curado de cenários e parâmetros NZB (nzb_catalog.py) sem rascunhos ("Cenário Teste N")
"""
import pytest
from sqlalchemy import select

from src.database import get_session
from src.models.database import (
    SINZone,
    SINIntertie,
    HydroBasinZone,
)
from src.services.nzb_catalog import (
    AUDIT_NOTE_ID3_OMITTED,
    CURATED_NZB_SCENARIOS,
    CURATED_TARGET_SCENARIO_IDS,
    HYDRO_BASINS_AUDIT_META,
    NZB_PARAMETERS_CATALOG,
    get_curated_scenarios_catalog,
    get_scenario_parameters_with_catalog,
    resolve_scenario_identifier,
)
from src.agents.data_sourcing.nzb_stress import TARGET_SCENARIOS


@pytest.mark.asyncio
async def test_sin_topology_tables_seeded():
    """Verifica as 3 tabelas novas populadas pela migração fase2_001."""
    async with get_session() as session:
        zones = (await session.execute(select(SINZone))).scalars().all()
        interties = (await session.execute(select(SINIntertie))).scalars().all()
        basins = (await session.execute(select(HydroBasinZone))).scalars().all()

    # 7 zonas equivalentes (N, NE, SE, S, IMP, ITA, BM)
    assert len(zones) == 7
    zone_ids = {z.id for z in zones}
    assert zone_ids == {"N", "NE", "SE", "S", "IMP", "ITA", "BM"}

    # 8 corredores de interligação (Tabela 47, p. 146 do Mass Report)
    assert len(interties) == 8
    intertie_map = {it.id: it for it in interties}
    assert set(intertie_map.keys()) == {
        "FNIMP", "FNEN", "FNESE", "FNS", "RSUL", "FSUL", "FITSE", "FBMSE"
    }
    assert intertie_map["FNIMP"].capacity_mw == pytest.approx(100000.0)
    assert intertie_map["FNEN"].capacity_mw == pytest.approx(6089.0)
    assert intertie_map["FNESE"].capacity_mw == pytest.approx(9911.0)
    assert intertie_map["FNS"].capacity_mw == pytest.approx(9107.0)
    assert intertie_map["RSUL"].capacity_mw == pytest.approx(11450.0)
    assert intertie_map["FSUL"].capacity_mw == pytest.approx(8000.0)
    assert intertie_map["FITSE"].capacity_mw == pytest.approx(10000.0)
    assert intertie_map["FBMSE"].capacity_mw == pytest.approx(8000.0)
    assert intertie_map["FBMSE"].voltage_kv == 800

    # 15 bacias hidrográficas implementadas (Sec. 2.5 p. 22 / Tabela 67 p. 275)
    assert len(basins) == 15
    total_gw = sum(b.installed_capacity_gw for b in basins)
    assert total_gw == pytest.approx(100.38, abs=0.05)
    basin_ids = {b.id for b in basins}
    assert "bacia_paraguacu" not in basin_ids
    assert "bacia_doce" in basin_ids
    assert HYDRO_BASINS_AUDIT_META["implemented_in_macro_count"] == 15
    assert HYDRO_BASINS_AUDIT_META["documented_in_manual_count"] == 16
    assert HYDRO_BASINS_AUDIT_META["sixteenth_basin_record"]["id"] == "bacia_paraguacu"


def test_curated_catalog_excludes_draft_names():
    """Garante que nenhum rótulo curado exponha 'Cenário Teste' ou 'Scenario N'."""
    assert len(CURATED_NZB_SCENARIOS) == 13
    for s in CURATED_NZB_SCENARIOS:
        assert "Cenário Teste" not in s["canonical_name"]
        assert not s["canonical_name"].startswith("Scenario ")

    official_nzb10 = [s for s in CURATED_NZB_SCENARIOS if s["family"] == "NZB10"]
    assert len(official_nzb10) == 10
    codes = {s["code"] for s in official_nzb10}
    assert codes == {
        "NZB10_EP", "NZB10_UP", "NZB10_FP", "NZB10_BE", "NZB10_CP",
        "NZB10_SU", "NZB10_OR", "NZB10_SD", "NZB10_NZ40", "NZB10_PV",
    }

    # TARGET_SCENARIOS em nzb_stress.py deve usar os IDs curados flagship
    assert TARGET_SCENARIOS == list(CURATED_TARGET_SCENARIO_IDS)
    assert len(TARGET_SCENARIOS) == 11


def test_resolve_scenario_identifier_and_parameters_audit():
    """Verifica resolução de códigos, aliases, redirecionamento de rascunhos e auditoria do ID 3."""
    # Por código canônico e alias curto
    assert resolve_scenario_identifier("NZB10_EP") == "641a38c2-6b6f-4cab-b37e-c2fb4eb282df"
    assert resolve_scenario_identifier("ep") == "641a38c2-6b6f-4cab-b37e-c2fb4eb282df"
    assert resolve_scenario_identifier("NZ40") == "52d2c6b9-0ac2-4883-a593-038a330a6469"
    assert resolve_scenario_identifier("H2") == "4208999a-028b-4873-8c74-9fb6abb97c37"

    # Redirecionamento de UUIDs de rascunho para o UUID oficial correspondente
    assert resolve_scenario_identifier("dca35760-1522-4277-bbfe-7b0ea6d1838e") == "42f52afc-79ca-460a-8651-13657e040b7a"
    assert resolve_scenario_identifier("87174455-8345-48e2-b461-a2cd38afe349") == "1e54cba3-4e44-4ec8-91af-24cb8f921993"

    # 38 variáveis efetivas (1, 2, 4..39) + registro explícito de auditoria do ID 3 omitido
    assert len(NZB_PARAMETERS_CATALOG) == 39
    effective_params = [k for k, v in NZB_PARAMETERS_CATALOG.items() if not v.get("is_omitted")]
    assert len(effective_params) == 38
    assert NZB_PARAMETERS_CATALOG["3"]["is_omitted"] is True
    assert AUDIT_NOTE_ID3_OMITTED["parameter_id"] == "3"
    assert AUDIT_NOTE_ID3_OMITTED["evidence_id"] == "E002"


@pytest.mark.asyncio
async def test_catalog_db_queries_against_jobs_db():
    """Valida as consultas assíncronas do catálogo contra os dados reais de jobs.db."""
    async with get_session() as session:
        catalog = await get_curated_scenarios_catalog(session)
        assert len(catalog) == 13

        by_code = {item["code"]: item for item in catalog}
        ep = by_code["NZB10_EP"]
        assert ep["capacities_gw"]["2050"]["solar"] == pytest.approx(303.2, abs=0.5)
        assert ep["capacities_gw"]["2050"]["wind"] == pytest.approx(104.8, abs=0.5)
        assert ep["capacities_gw"]["2050"]["battery"] == pytest.approx(78.9, abs=0.5)

        h2 = by_code["NZB_H2_INSITU"]
        assert h2["capacities_gw"]["2050"]["solar"] == pytest.approx(297.9, abs=0.5)
        assert h2["capacities_gw"]["2050"]["wind"] == pytest.approx(132.6, abs=0.5)
        assert h2["capacities_gw"]["2050"]["battery"] == pytest.approx(65.8, abs=0.5)

        # Parâmetros detalhados do cenário NZB10_EP
        params_payload = await get_scenario_parameters_with_catalog(session, "NZB10_EP")
        assert params_payload is not None
        assert params_payload["effective_parameters_count"] == 38
        assert params_payload["announced_parameters_count"] == 39
        assert params_payload["omitted_parameter_audit"]["parameter_id"] == "3"
        param_2 = next(p for p in params_payload["parameters"] if p["parameter_id"] == "2")
        assert param_2["slider_breakdown"]["energy_ippu_waste_cap_mtco2e"] == pytest.approx(-500.0)
        assert param_2["slider_breakdown"]["afolu_cap_mtco2e"] == pytest.approx(500.0)
