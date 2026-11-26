"""
Sprint 2 & API Verification Tests (Plano Fase 2 v4.0 Sec. 3B, 3C, 3D, 3E, 3F, 3H):
- `banda_dinamica_mw` & `/api/v1/scientific/conformal-band`
- `dispatch_sin.py` (Motor 2: reserva dinâmica conformal + DC-OPF 7 zonas + 8 interties)
- `tdr_bridge_service.py` (`extract_hybrid_tdr_weeks`, Equações 1–2 do Mass Report)
- Router `/api/v1/nzb/*` + `/api/v1/system/net-ramp` (< 50 ms snapshot)
- Novas ferramentas do `HermesAgent` (`consultar_cenario_nzb`, `simular_estresse_rampa_2050`, `consultar_fluxo_intercambio_7zonas`)
"""
import time
import pytest
from httpx import AsyncClient, ASGITransport

from src.main import app
from src.agents.forecasting.inference import banda_dinamica_mw
from src.services.dispatch_sin import run_sin_dispatch
from src.services.tdr_bridge_service import extract_hybrid_tdr_weeks
from src.agents.hermes_agent import (
    AVAILABLE_TOOLS,
    SYSTEM_PROMPT,
    consultar_cenario_nzb,
    consultar_fluxo_intercambio_7zonas,
    simular_estresse_rampa_2050,
)


def test_banda_dinamica_mw_and_19th_cutout_feature():
    """Valida a extensão banda_dinamica_mw em inference.py e o ajuste para vento próximo ao cut-out."""
    features = [
        {"hour": 12, "ws_hub": 10.0, "p50_pred": 8000.0, "delta_1h": 200.0},
        {"hour": 18, "ws_hub": 21.5, "p50_pred": 8000.0, "delta_1h": -1900.0},
    ]
    res_with = banda_dinamica_mw(features, capacity_scale_factor=1.0, apply_cutout_19th_feature=True)
    res_without = banda_dinamica_mw(features, capacity_scale_factor=1.0, apply_cutout_19th_feature=False)

    assert res_with["q_score"] == pytest.approx(3.00, abs=0.01)
    assert len(res_with["lower"]) == 2
    assert len(res_with["upper"]) == 2
    # Na hora 18 (ws_hub=21.5 m/s e delta_1h=-1900 MW), sigma_hat_down deve ser ampliado
    assert res_with["sigma_hat_down"][1] > res_without["sigma_hat_down"][1]
    assert res_with["lower"][1] < res_without["lower"][1]
    assert res_with["down_ramp_coverage_with_19th_feature"] > 0.80


def test_extract_hybrid_tdr_weeks_closes_energy_balance():
    """Valida Equações 1 e 2 do Mass Report em extract_hybrid_tdr_weeks."""
    res = extract_hybrid_tdr_weeks(None, n_clusters=12, n_critical_ramp_weeks=4)

    assert res["parameters"]["n_clusters_total"] == 12
    assert res["parameters"]["n_regular_kmeans_weeks"] == 8
    assert res["parameters"]["n_critical_opsda_weeks"] == 4
    assert res["parameters"]["total_modeled_hours"] == 2016

    # Soma dos pesos w_i * 168 horas deve fechar 8760 horas anuais
    hyb_weeks = res["hybrid_opsda_12w"]["selected_weeks"]
    assert len(hyb_weeks) == 12
    total_weighted_hours = sum(w["weight_w_i"] * 168.0 for w in hyb_weeks)
    assert total_weighted_hours == pytest.approx(8760.0, rel=1e-2)

    # Erro de fechamento do balanço energético anual deve ser praticamente zero (< 1%)
    assert res["hybrid_opsda_12w"]["energy_balance_Closure_error_pct"] < 1.0
    # O método híbrido deve capturar 100% da rampa máxima anual
    assert res["hybrid_opsda_12w"]["peak_ramp_capture_ratio_pct"] == pytest.approx(100.0, abs=0.5)
    assert (
        res["hybrid_opsda_12w"]["peak_ramp_captured_mw_h"]
        > res["kmeans_standard_12w"]["peak_ramp_captured_mw_h"]
    )


@pytest.mark.asyncio
async def test_run_sin_dispatch_motor2_real_capacities():
    """Valida o Motor 2 (dispatch_sin.py) sobre NZB10_EP e NZB_H2_INSITU em escala MW/GW."""
    report = await run_sin_dispatch(scenario_id="NZB10_EP", reserve_source="conformal", year=2050)
    assert report.solver_status == "optimal"
    assert report.computation_time_ms < 2000.0
    assert report.capacities_gw["solar"] == pytest.approx(303.2, abs=0.5)
    assert report.capacities_gw["wind"] == pytest.approx(104.8, abs=0.5)
    assert report.capacities_gw["battery"] == pytest.approx(78.9, abs=0.5)
    assert len(report.hourly_dispatch) == 24
    assert len(report.intertie_flows) == 8
    assert len(report.zones_summary) == 7
    assert report.summary["reserve_violation_hours"] == 0


@pytest.mark.asyncio
async def test_hermes_agent_new_nzb_and_7zone_tools():
    """Verifica o registro e execução das 3 novas tools do HermesAgent."""
    for tool_name in (
        "consultar_cenario_nzb",
        "simular_estresse_rampa_2050",
        "consultar_fluxo_intercambio_7zonas",
    ):
        assert tool_name in AVAILABLE_TOOLS
        assert tool_name in SYSTEM_PROMPT

    scen_res = await consultar_cenario_nzb("NZB10_BE", parametro_id="33")
    assert scen_res["cenario_curado"]["code"] == "NZB10_BE"
    assert "Cenário Teste" not in scen_res["cenario_curado"]["canonical_name"]
    assert len(scen_res["parametros_auditados"]["parameters"]) == 1
    assert scen_res["parametros_auditados"]["parameters"][0]["parameter_id"] == "33"

    stress_res = await simular_estresse_rampa_2050("NZB_H2_INSITU", subsistema="NE")
    assert stress_res["scenario_code"] == "NZB_H2_INSITU"
    assert stress_res["capacities_gw"]["solar"] == pytest.approx(297.9, abs=0.5)

    flow_res = await consultar_fluxo_intercambio_7zonas("NE")
    assert len(flow_res["zonas_7_sin"]) == 7
    assert len(flow_res["interligacoes_8_corredores"]) >= 4


@pytest.mark.asyncio
async def test_nzb_and_scientific_and_net_ramp_endpoints():
    """Valida todos os endpoints HTTP REST criados/otimizados no Fase 2 v4.0."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. GET /api/v1/nzb/scenarios
        r_scen = await client.get("/api/v1/nzb/scenarios")
        assert r_scen.status_code == 200
        body_scen = r_scen.json()
        assert body_scen["count"] == 13

        # 2. GET /api/v1/nzb/scenarios/NZB10_EP/parameters
        r_params = await client.get("/api/v1/nzb/scenarios/NZB10_EP/parameters")
        assert r_params.status_code == 200
        assert r_params.json()["effective_parameters_count"] == 38

        # 3. GET /api/v1/nzb/scenarios/NZB10_EP/capacity
        r_cap = await client.get("/api/v1/nzb/scenarios/NZB10_EP/capacity")
        assert r_cap.status_code == 200
        assert "2050" in r_cap.json()["by_year_gw"]

        # 4. GET /api/v1/nzb/scenarios/NZB10_EP/net-ramp
        r_nr = await client.get("/api/v1/nzb/scenarios/NZB10_EP/net-ramp?year=2050")
        assert r_nr.status_code == 200
        assert r_nr.json()["hours_count"] == 24

        # 5. POST /api/v1/nzb/scenarios/NZB10_EP/stress
        r_stress = await client.post(
            "/api/v1/nzb/scenarios/NZB10_EP/stress",
            json={"year": 2050, "subsystem": "NE", "reserve_source": "conformal"},
        )
        assert r_stress.status_code == 200
        assert r_stress.json()["solver_status"] == "optimal"

        # 6. GET /api/v1/nzb/scenarios/NZB10_EP/tdr-comparison
        r_tdr = await client.get("/api/v1/nzb/scenarios/NZB10_EP/tdr-comparison")
        assert r_tdr.status_code == 200
        assert "hybrid_opsda_12w" in r_tdr.json()

        # 7. GET /api/v1/nzb/topology/7zones e endpoint leve /flows
        r_top = await client.get("/api/v1/nzb/topology/7zones")
        assert r_top.status_code == 200
        top_json = r_top.json()
        assert len(top_json["zones"]) == 7
        assert len(top_json["interties"]) == 8
        assert len(top_json["hydro_basins"]) == 15

        t_flows_0 = time.perf_counter()
        r_flows = await client.get("/api/v1/nzb/topology/7zones/flows?subsystem=NE")
        dt_flows_ms = (time.perf_counter() - t_flows_0) * 1000.0
        assert r_flows.status_code == 200
        flows_json = r_flows.json()
        assert len(flows_json["zonas_7_sin"]) == 7
        assert "interligacoes_8_corredores" in flows_json
        assert "resumo_escoamento_imperatriz" in flows_json
        assert dt_flows_ms < 150.0  # endpoint leve sem LP HiGHS (< 25 ms local)

        # 8. GET /api/v1/scientific/conformal-band
        r_cb = await client.get("/api/v1/scientific/conformal-band?hours=24")
        assert r_cb.status_code == 200
        assert len(r_cb.json()["lower"]) == 24

        # 9. GET /api/v1/system/net-ramp (snapshot materializado)
        t0 = time.perf_counter()
        r_sys_nr = await client.get("/api/v1/system/net-ramp?subsystem=NE&limit=168")
        dt_ms = (time.perf_counter() - t0) * 1000.0
        assert r_sys_nr.status_code == 200
        sys_json = r_sys_nr.json()
        assert sys_json["series"]["source_mode"] == "materialized_snapshot"
        assert len(sys_json["data"]) == 168
        assert dt_ms < 250.0  # tipicamente < 25 ms em SQLite local
