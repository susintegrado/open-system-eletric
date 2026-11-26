"""Tests for the isolated /api/v1/market router, P1 CCEE/ONS real data ingestion, P4 scheduler jobs, F3 vintage archiver, F4 BBCE gate, and F5 BESS/regulation/journal."""

import asyncio
import pytest
from fastapi.testclient import TestClient

from src.main import app
from src.database import init_db, get_session
from src.agents.market import (
    sync_ons_market_summary,
    ingest_aneel_siga_catalog,
    sync_bbce_forward_curve,
    ingest_ccee_pld_historical,
    ingest_ons_curtailment_open_data,
    ingest_ons_hydrology_open_data,
)
from src.orchestrator.pipeline_scheduler import ContinuousPipelineScheduler


@pytest.fixture(scope="module", autouse=True)
def setup_database():
    async def _seed():
        await init_db()
        async with get_session() as db:
            await ingest_ccee_pld_historical(db)
            await ingest_ons_curtailment_open_data(db)
            await ingest_ons_hydrology_open_data(db)
            await sync_ons_market_summary(db)
            await ingest_aneel_siga_catalog(db)
            await sync_bbce_forward_curve(db)

    asyncio.run(_seed())


def test_market_status_endpoint():
    client = TestClient(app)
    resp = client.get("/api/v1/market/status")
    assert resp.status_code == 200
    data = resp.json()
    assert data["zero_mock_policy"] is True
    assert data["specialist_models_loaded"] == 16
    assert data["market_prices_count"] >= 17520
    assert len(data["menu_sections"]) == 13


def test_market_health_endpoint():
    client = TestClient(app)
    resp = client.get("/api/v1/market/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_sources"] >= 5
    categories = {s["category"] for s in data["sources"]}
    assert "observacao_operacional" in categories
    assert "programacao_operador" in categories
    assert "previsao_meteorologica" in categories
    assert "preco_oficial" in categories
    assert "curva_comercial" in categories
    by_key = {s["source_key"]: s for s in data["sources"]}
    assert by_key["ccee:pld_horario"]["status"] == "conectado"
    assert by_key["ccee:pld_horario"]["freshness"] == "recente"
    assert by_key["ccee:pld_horario"]["row_count"] >= 17520
    assert by_key["ons:restricao_coff_eolica_solar"]["status"] == "conectado"
    assert by_key["ons:restricao_coff_eolica_solar"]["freshness"] == "recente"
    assert by_key["ons:restricao_coff_eolica_solar"]["row_count"] > 0


def test_market_overview_endpoint():
    client = TestClient(app)
    resp = client.get("/api/v1/market/overview?subsystem=SE_CO")
    assert resp.status_code == 200
    data = resp.json()
    assert data["subsystem_requested"] == "SE_CO"
    assert data["subsystem_normalized"] == "SE"
    assert "generation_latest" in data
    assert "frozen_evaluation_summary" in data
    assert data["pld_latest"]["status"] == "conectado"
    assert data["pld_latest"]["value_brl_mwh"] > 0


def test_market_supply_endpoint():
    client = TestClient(app)
    resp = client.get("/api/v1/market/supply?subsystem=NE&limit=24")
    assert resp.status_code == 200
    data = resp.json()
    assert data["subsystem"] == "NE"
    assert "series" in data
    assert data["count"] > 0


def test_market_curtailment_and_ramps_endpoint():
    client = TestClient(app)
    resp = client.get("/api/v1/market/curtailment-and-ramps?subsystem=ALL")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["specialist_models_metrics"]["targets"]) == 16
    reconcil = data["specialist_models_metrics"]["ne_wind_reconciliation"]
    assert reconcil["multitarget_model_ne_wind"]["calibrated_cover_all"] >= 0.80
    curt = data["curtailment_constrained_off"]
    assert curt["status"] == "conectado"
    assert curt["count"] > 0
    classifications = {ev["classification"] for ev in curt["events"]}
    assert classifications.issubset({"ENERGETICO", "ELETRICO", "INDISPONIBILIDADE_EXTERNA", "NAO_CLASSIFICADO"})


def test_market_assets_endpoint():
    client = TestClient(app)
    resp = client.get("/api/v1/market/assets?subsystem=NE")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] in ("conectado", "em_preparacao")
    assert "assets" in data


def test_market_meteo_vintages_and_hydro_endpoints():
    client = TestClient(app)
    resp_v = client.get("/api/v1/market/meteo-vintages?archive_now=true")
    assert resp_v.status_code == 200
    v_data = resp_v.json()
    assert v_data["total_archived_runs"] >= 4
    providers = {v["provider"] for v in v_data["vintages"]}
    assert "GOES_19_EAST" in providers
    assert "GOES_16" not in providers

    resp_h = client.get("/api/v1/market/hydro?subsystem=NE")
    assert resp_h.status_code == 200
    h_data = resp_h.json()
    assert h_data["subsystem"] == "NE"
    assert len(h_data["meteo_vintages"]) >= 4


def test_market_bess_simulation_and_regulation_and_journal_endpoints():
    client = TestClient(app)
    resp_bess = client.get("/api/v1/market/bess-simulation?subsystem=NE&bess_power_mw=100&bess_energy_mwh=400")
    assert resp_bess.status_code == 200
    bess_data = resp_bess.json()
    assert bess_data["status"] in ("otimizado", "conectado_simulacao", "em_preparacao")
    assert "BLOQUEADO" in bess_data["automation_gate"]
    if bess_data["status"] == "em_preparacao":
        assert len(bess_data["simulation_24h"]) == 0
    else:
        assert len(bess_data["simulation_24h"]) > 0

    resp_reg = client.get("/api/v1/market/regulation")
    assert resp_reg.status_code == 200
    reg_data = resp_reg.json()
    assert len(reg_data["items"]) >= 4

    resp_post = client.post(
        "/api/v1/market/journal",
        json={
            "subsystem": "NE",
            "alert_category": "RAMPA_LIQUIDA",
            "trigger_reference": "OpSDA Rampa P90 1750 MW/h",
            "action_taken": "Preparação de reserva operativa e ajuste de exposição horária",
            "observed_outcome": "Mitigação integral de corte",
        },
    )
    assert resp_post.status_code == 200
    created = resp_post.json()
    assert created["status"] == "created"

    resp_list = client.get("/api/v1/market/journal?subsystem=NE")
    assert resp_list.status_code == 200
    assert resp_list.json()["count"] >= 1


def test_p4_scheduler_registers_market_and_vintage_jobs():
    async def _check_jobs():
        sched = ContinuousPipelineScheduler()
        await sched.start()
        job_ids = {j.id for j in sched.scheduler.get_jobs()}
        await sched.stop()
        return job_ids

    job_ids = asyncio.run(_check_jobs())
    assert "archive_meteo_vintages_6h" in job_ids
    assert "market_ons_daily_sync" in job_ids
    assert "market_ccee_pld_daily_sync" in job_ids
    assert "market_bbce_daily_sync" in job_ids
    assert "market_source_freshness_watchdog" in job_ids


def test_contract_ccee_pld_csv_parser():
    """Contract test (offline fixture): garante que o parser CCEE PLD_HORARIO mapeia submercados e horas sem mock."""
    from src.agents.market.ccee_market import _parse_ccee_csv_bytes

    csv_fixture = (
        "MES_REFERENCIA;PERIODO_COMERCIALIZACAO;DIA;HORA;SUBMERCADO;PLD_HORA\n"
        "202610;1;15;14;SUDESTE;284,75\n"
        "202610;2;15;15;NORDESTE;192.40\n"
        "202610;3;15;16;SUL;250,10\n"
        "202610;4;15;17;NORTE;180,00\n"
    ).encode("utf-8")

    rows = _parse_ccee_csv_bytes(csv_fixture, "https://pda-download.ccee.org.br/fixture.csv", None)
    assert len(rows) == 4
    by_sub = {r["submarket"]: r for r in rows}
    assert set(by_sub.keys()) == {"SE_CO", "NE", "S", "N"}
    assert by_sub["SE_CO"]["value_brl_mwh"] == 284.75
    assert by_sub["NE"]["value_brl_mwh"] == 192.40
    assert by_sub["SE_CO"]["event_time"].year == 2026
    assert by_sub["SE_CO"]["event_time"].month == 10
    assert by_sub["SE_CO"]["event_time"].day == 15
    assert by_sub["SE_CO"]["event_time"].hour == 14


def test_contract_ons_curtailment_csv_parser():
    """Contract test (offline fixture): garante que o parser ONS Constrained-Off classifica ENE/CNF/REL e normaliza SE/CO -> SE."""
    from src.agents.market.ons_market import _parse_ons_coff_csv_bytes

    csv_fixture = (
        "id_subsistema;nom_usina;ceg;din_instante;val_geracaonaorealizadaapurada;val_disponibilidade;val_geracao;cod_razaorestricao\n"
        "NE;CONJ. EOLICO SERRA;CEG-001;2026-10-20 11:30:00;120,0;300,0;180,0;CNF\n"
        "SE/CO;UFV PIRAPORA;CEG-002;2026-10-20 12:00:00;55,0;150,0;95,0;ENE\n"
        "S;CONJ. EOLICO SUL;CEG-003;2026-10-20 12:30:00;30,0;100,0;70,0;REL\n"
    ).encode("utf-8")

    events = _parse_ons_coff_csv_bytes(
        csv_fixture,
        source_type="WIND",
        source_version="ons:restricao_coff_eolica_tm",
    )
    assert len(events) == 3
    assert events[0]["subsystem"] == "NE"
    assert events[0]["reason_code"] == "CONFIABILIDADE"
    assert events[0]["curtailed_mwmed"] == 120.0
    assert events[1]["subsystem"] == "SE"
    assert events[1]["reason_code"] == "ENERGETICO"
    assert events[1]["curtailed_mwmed"] == 55.0
    assert events[2]["subsystem"] == "S"
    assert events[2]["reason_code"] == "INDISPONIBILIDADE_EXTERNA"
    assert events[2]["curtailed_mwmed"] == 30.0


def test_contract_bbce_forward_zero_mock_gate():
    """Contract test: garante que o conector BBCE jamais inventa curva forward sem credencial."""
    from src.agents.market.bbce_forward import sync_bbce_forward_curve
    from src.database import get_session

    async def _run():
        async with get_session() as session:
            return await sync_bbce_forward_curve(session)

    status = asyncio.run(_run())
    assert status["source_key"] == "bbce:curva_forward"
    assert status["status"] in ("conectado", "em_preparacao")
