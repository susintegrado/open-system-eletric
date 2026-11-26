import asyncio
import pytest
from httpx import AsyncClient, ASGITransport
from src.main import app
from src.database import init_db, get_session
from src.agents.market import ingest_ons_hydrology_open_data


@pytest.fixture(scope="module", autouse=True)
def setup_database():
    async def _seed():
        await init_db()
        async with get_session() as db:
            await ingest_ons_hydrology_open_data(db)

    asyncio.run(_seed())


@pytest.mark.asyncio
async def test_market_hydrology_endpoint():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/api/v1/market/hydro?subsystem=SE")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "conectado"
        assert "latest_hydrology_by_subsystem" in data
        assert "daily_hydro_history" in data
        assert len(data["daily_hydro_history"]) > 0
        latest_se = data["latest_hydrology_by_subsystem"].get("SE")
        assert latest_se is not None
        assert latest_se["ear_pct"] > 0


@pytest.mark.asyncio
async def test_market_portfolios_and_stress_test():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # GET Portfolios
        resp = await client.get("/api/v1/market/portfolios")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] in ("conectado", "em_preparacao")
        assert data["contracts_count"] >= 0
        assert data["total_volume_mwmed"] >= 0
        assert data["weighted_avg_strike_brl_mwh"] >= 0

        # POST New Contract
        new_c = {
            "contract_name": "Teste PPA Solar E2E",
            "contract_type": "PPA_SOLAR",
            "subsystem": "NE",
            "volume_mwmed": 25.0,
            "strike_price_brl_mwh": 140.0,
        }
        post_resp = await client.post("/api/v1/market/portfolios", json=new_c)
        assert post_resp.status_code == 200
        created = post_resp.json()
        assert created["status"] == "created"
        c_id = created["id"]

        # POST Stress Test
        stress_payload = {
            "pld_shock_pct": 25.0,
            "curtailment_shock_pct": 10.0,
            "ena_shock_pct": -15.0,
        }
        stress_resp = await client.post("/api/v1/market/scenarios/stress-test", json=stress_payload)
        assert stress_resp.status_code == 200
        s_data = stress_resp.json()
        assert s_data["status"] in ("calculado", "em_preparacao")
        if s_data["status"] == "calculado":
            assert "scenarios" in s_data
            assert "risk_metrics" in s_data
            assert s_data["risk_metrics"]["value_at_risk_95_monthly_brl"] >= 0

        # DELETE Contract
        del_resp = await client.delete(f"/api/v1/market/portfolios/{c_id}")
        assert del_resp.status_code == 200
        assert del_resp.json()["status"] == "deleted"


@pytest.mark.asyncio
async def test_market_retail_tariffs_and_migration_calculator():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # GET Tariffs
        t_resp = await client.get("/api/v1/market/retail/tariffs")
        assert t_resp.status_code == 200
        t_data = t_resp.json()
        assert t_data["status"] == "conectado"
        assert t_data["distributors_count"] >= 10
        assert "bandeiras_catalogo" in t_data

        # POST Migration Calculator
        calc_payload = {
            "distributor_code": "ENEL_SP",
            "consumption_mwh_month": 200.0,
            "peak_ratio": 0.15,
            "free_market_energy_price_brl_mwh": 170.0,
            "bandeira": "AMARELA",
        }
        calc_resp = await client.post("/api/v1/market/retail/migration-calculator", json=calc_payload)
        assert calc_resp.status_code == 200
        c_data = calc_resp.json()
        assert "cativo_acr" in c_data
        assert "mercado_livre_acl" in c_data
        assert "economia" in c_data
        assert c_data["economia"]["economia_percentual"] > 10.0


@pytest.mark.asyncio
async def test_market_delta_ons_and_pld_sombra():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Delta-ONS
        delta_resp = await client.get("/api/v1/market/delta-ons?subsystem=NE")
        assert delta_resp.status_code == 200
        d_data = delta_resp.json()
        assert "series" in d_data

        # PLD Sombra
        pld_resp = await client.get("/api/v1/market/pld-sombra?subsystem=NE")
        assert pld_resp.status_code == 200
        p_data = pld_resp.json()
        assert p_data["status"] in ("conectado", "gate_reprovado", "em_preparacao")
        if p_data["status"] == "conectado":
            assert len(p_data["d_plus_1_hourly_shadow"]) == 24
        else:
            assert len(p_data["d_plus_1_hourly_shadow"]) == 0
