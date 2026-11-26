import asyncio
from datetime import datetime, timezone
import pytest
from starlette.testclient import TestClient

from src.main import app
from src.agents.market.ons_pdo_dessem import _parse_programacao_diaria, _parse_dessem_cmo
from src.agents.market.bess_optimizer import optimize_bess_dispatch
from src.agents.market.shadow_engine import (
    walk_forward_price_gate,
    component_delta_attribution,
    find_historical_price_analogs,
    estimate_curtailment_risk,
)


def test_ons_pdo_csv_parser_offline():
    """Valida parser do CSV de Programação Diária de Geração do ONS."""
    fixture_csv = (
        "id_subsistema;nom_usina;val_geracaoprogramada;din_instante\n"
        "NE;COMPLEXO EOLICO VENTOS DO NORTE;150.5;2026-10-20 12:00:00\n"
        "SE/CO;UHE FURNAS;800.0;2026-10-20 12:00:00\n"
        "S;UFV BOA ESPERANCA;45.2;2026-10-20 12:00:00\n"
    ).encode("utf-8")

    rows = _parse_programacao_diaria(
        fixture_csv,
        source_version="fixture:ons_pdo",
        source_url="https://ons.org.br/fixture",
        collected_time=datetime.now(timezone.utc),
    )
    assert len(rows) == 3
    assert rows[0]["subsystem"] == "NE"
    assert rows[0]["value"] == 150.5
    assert rows[0]["schedule_type"] == "PDO"
    assert rows[1]["subsystem"] == "SE"  # SE/CO -> SE normalizado
    assert rows[1]["value"] == 800.0


def test_dessem_cmo_csv_parser_offline():
    """Valida parser do CSV de CMO semi-horário do DESSEM ONS."""
    fixture_csv = (
        "id_subsistema;din_instante;val_cmo\n"
        "NE;2026-10-20 14:00:00;125,50\n"
        "SE/CO;2026-10-20 14:00:00;210,00\n"
        "S;2026-10-20 14:30:00;195,75\n"
    ).encode("utf-8")

    rows = _parse_dessem_cmo(
        fixture_csv,
        source_version="fixture:dessem_cmo",
        source_url="https://ons.org.br/fixture",
        collected_time=datetime.now(timezone.utc),
    )
    assert len(rows) == 3
    assert rows[0]["subsystem"] == "NE"
    assert rows[0]["value"] == 125.50
    assert rows[0]["schedule_type"] == "DESSEM"
    assert rows[1]["subsystem"] == "SE"
    assert rows[1]["value"] == 210.00


def test_bess_optimizer_lfp_degradation_and_poi_constraints():
    """Valida co-otimizador BESS: despacho econômico com custo LFP e respeito ao POI."""
    hourly_data = []
    base_time = datetime(2026, 10, 20, 0, 0, tzinfo=timezone.utc)
    for h in range(24):
        if 10 <= h <= 14:
            price = 60.0
            gen = 180.0
            curt = 20.0
        elif 18 <= h <= 20:
            price = 300.0
            gen = 10.0
            curt = 0.0
        else:
            price = 120.0
            gen = 50.0
            curt = 0.0

        hourly_data.append({
            "event_time": base_time.replace(hour=h).isoformat(),
            "price_brl_mwh": price,
            "net_load_mw": 5000.0 + h * 50.0,
            "generation_mw": gen,
            "curtailed_mw": curt,
        })

    res = optimize_bess_dispatch(
        hourly_data,
        power_mw=50.0,
        energy_mwh=200.0,
        roundtrip_efficiency=0.88,
        poi_limit_mw=200.0,
        degradation_cost_brl_mwh=35.0,
    )

    assert res["status"] == "calculado"
    steps = res["steps"]
    assert len(steps) == 24

    assert res["gross_arbitrage_revenue_brl"] > 0
    assert res["degradation_cost_brl"] >= 0
    assert res["net_operating_value_brl"] > 0
    assert res["curtailment_absorbed_mwh"] >= 0

    for step in steps:
        total_inj = step["generation_mw"] + max(0.0, step["bess_dispatch_mw"])
        assert total_inj <= 200.001


def test_shadow_engine_components():
    """Valida funções matemáticas do motor de preços e decomposição run-to-run."""
    # 1. Component delta attribution
    current = [
        {"event_time": "2026-10-20T14:00:00Z", "load_p50_mw": 6000.0, "wind_p50_mw": 2500.0, "solar_p50_mw": 1500.0},
    ]
    previous = [
        {"event_time": "2026-10-20T14:00:00Z", "load_p50_mw": 5800.0, "wind_p50_mw": 2400.0, "solar_p50_mw": 1400.0},
    ]
    deltas = component_delta_attribution(current, previous)
    assert len(deltas) == 1
    assert deltas[0]["delta_net_load_mw"] == 0.0
    assert deltas[0]["drivers_mw"]["load"] == 200.0
    assert deltas[0]["drivers_mw"]["wind"] == -100.0

    # 2. Historical price analogs
    prices = [
        {"event_time": f"2026-10-{d:02d}T12:00:00Z", "price_brl_mwh": 100.0 + d * 5}
        for d in range(1, 20)
    ]
    analogs = find_historical_price_analogs(prices, count=3)
    assert len(analogs) <= 3

    # 3. Curtailment risk estimation (fornece 10 eventos para atender ao threshold mínimo de 8)
    future = [{"event_time": "2026-10-21T13:00:00Z", "net_load_p50_mw": 4000.0}]
    curt_events = [
        {"event_time": f"2026-10-{d:02d}T13:00:00Z", "curtailed_mwmed": 100.0 + d * 5}
        for d in range(1, 11)
    ]
    risk = estimate_curtailment_risk(curt_events, future)
    assert len(risk) == 1
    assert "risk_probability" in risk[0]
    assert "expected_curtailed_mwmed" in risk[0]


def test_market_elite_endpoints():
    """Testa endpoints da Sprint 3 integrados ao FastAPI router."""
    client = TestClient(app)

    # 1. Hosting Capacity
    hc_resp = client.get("/api/v1/market/hosting-capacity?subsystem=NE&additional_load_mw=100")
    assert hc_resp.status_code == 200
    hc_data = hc_resp.json()
    assert hc_data["subsystem"] == "NE"
    assert "status" in hc_data
    assert "additional_load_mw" in hc_data
    assert "sensitivity" in hc_data

    # 2. OM Windows
    om_resp = client.get("/api/v1/market/om-windows?subsystem=NE")
    assert om_resp.status_code == 200
    om_data = om_resp.json()
    assert om_data["subsystem"] == "NE"
    assert "windows" in om_data
    if om_data["status"] == "conectado":
        assert "safety_gate" in om_data
    else:
        assert "missing_reason" in om_data

    # 3. Scenarios Historical Counterfactuals
    sc_resp = client.get("/api/v1/market/scenarios/historical?subsystem=NE")
    assert sc_resp.status_code == 200
    sc_data = sc_resp.json()
    assert "scenarios" in sc_data
    assert len(sc_data["scenarios"]) == 4

    # 4. Export PSR Factory (CSV & JSON)
    exp_csv = client.get("/api/v1/market/export/psr-factory?subsystem=NE&format=csv")
    assert exp_csv.status_code == 200
    assert "text/csv" in exp_csv.headers["content-type"]
    assert "subsystem" in exp_csv.text

    exp_json = client.get("/api/v1/market/export/psr-factory?subsystem=NE&format=json")
    assert exp_json.status_code == 200
    assert exp_json.json()["layout"] == "psr_factory_interchange_v1"

    # 5. Skill Scoreboard
    sk_resp = client.get("/api/v1/market/skill-scoreboard?subsystem=NE&window_days=30")
    assert sk_resp.status_code == 200
    sk_data = sk_resp.json()
    assert "status" in sk_data
    assert "scores" in sk_data
