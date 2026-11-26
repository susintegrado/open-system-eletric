import asyncio
from datetime import datetime, timedelta
from ulid import ULID
from sqlalchemy import select
from src.database import get_session
from src.models.database import Forecast, RampEvent, Recommendation, GridBottleneck, AgentState


async def populate():
    async with get_session() as db:
        # Sample forecasts for different assets
        assets = [
            ('UHE_FURNAS', 'HYDRO', 'SE_CO'),
            ('UHE_MASCARENHAS', 'HYDRO', 'SE_CO'),
            ('UHE_ITAIPU', 'HYDRO', 'SE_CO'),
            ('UHE_XINGO', 'HYDRO', 'NE'),
            ('UHE_SOBRADINHO', 'HYDRO', 'NE'),
            ('COMPLEXO_EOLICO_RIACHO_SECO', 'WIND', 'NE'),
            ('PARQUE_SOLAR_JANAUBA', 'SOLAR', 'NE'),
            ('UHE_SALTO_SANTIAGO', 'HYDRO', 'S'),
            ('UHE_MACHADINHO', 'HYDRO', 'S'),
            ('PARQUE_EOLICO_OSORIO', 'WIND', 'S'),
            ('UHE_TELES_PIRES', 'HYDRO', 'N'),
            ('UHE_SAO_MANOEL', 'HYDRO', 'N'),
        ]

        models = ['patchtst', 'informer', 'lightgbm_quantile', 'xgboost', 'sarimax']
        horizons = ['15m', '1h', '4h', '24h']

        base_time = datetime.utcnow().replace(minute=0, second=0, microsecond=0)

        print('Creating forecasts...')
        import random
        for asset_id, asset_type, subsystem in assets:
            for horizon in horizons:
                for model in models:
                    # Create 3 forecasts per combination (last 3 hours)
                    for h in range(3):
                        ts = base_time - timedelta(hours=h)
                        base_mw = random.uniform(100, 3000)
                        p10 = base_mw * random.uniform(0.85, 0.95)
                        p50 = base_mw * random.uniform(0.95, 1.05)
                        p90 = base_mw * random.uniform(1.05, 1.15)

                        fcst = Forecast(
                            id=str(ulid()),
                            asset_id=asset_id,
                            asset_type=asset_type,
                            subsystem=subsystem,
                            horizon=horizon,
                            model=model,
                            timestamp_utc=ts,
                            p10_mw=round(p10, 1),
                            p50_mw=round(p50, 1),
                            p90_mw=round(p90, 1),
                            quantile_loss=round(random.uniform(0.02, 0.08), 3),
                        )
                        db.add(fcst)

        print('Creating ramp events...')
        # Active ramp events
        ramps = [
            ('NE', 'RAMP_DOWN', 'CRITICAL', -850, -28.3, 'Queda brusca de vento no Complexo Eolico Riacho Seco'),
            ('SE_CO', 'RAMP_UP', 'WARNING', 420, 14.0, 'Aumento rapido de carga no Sudeste'),
            ('S', 'RAMP_DOWN', 'WARNING', -310, -10.3, 'Reducao de geracao solar no Parque Osorio'),
        ]

        for subsystem, event_type, severity, delta, rate, driver in ramps:
            ramp = RampEvent(
                id=str(ulid()),
                subsystem=subsystem,
                event_type=event_type,
                severity=severity,
                start_time_utc=base_time - timedelta(minutes=15),
                end_time_utc=base_time + timedelta(minutes=15),
                delta_power_mw=delta,
                ramp_rate_mw_min=rate,
                primary_driver=driver,
                status='detected',
            )
            db.add(ramp)

        await db.flush()

        print('Creating recommendations...')
        # Pending recommendations
        recs = [
            ('UHE_XINGO', 'Xingo', 'HYDRO', 'RAMP_UP', 200, 5, 0.92),
            ('BESS_REGISTRO', 'BESS Registro', 'BATTERY_FTM', 'DISCHARGE', 30, 1, 0.98),
            ('UHE_SOBRADINHO', 'Sobradinho', 'HYDRO', 'RAMP_UP', 150, 10, 0.85),
        ]

        ramp_result = await db.execute(select(RampEvent).limit(3))
        ramp_events = ramp_result.scalars().all()

        for i, (asset_id, asset_name, asset_type, action, mw, response_time, confidence) in enumerate(recs):
            if i < len(ramp_events):
                rec = Recommendation(
                    id=str(ulid()),
                    ramp_event_id=ramp_events[i].id,
                    asset_id=asset_id,
                    asset_name=asset_name,
                    asset_type=asset_type,
                    action=action,
                    mw=mw,
                    response_time_min=response_time,
                    cost_estimate=mw * 50,  # rough estimate
                    confidence=confidence,
                    status='pending',
                )
                db.add(rec)

        print('Creating bottlenecks...')
        bottlenecks = [
            ('LT_RIBEIRAO_PETROLINA', 'line', 500, 92, 'LT_XINGO_PETROLINA', 'SE_CO', 'CRITICAL'),
            ('LT_XINGO_PETROLINA', 'line', 500, 87, 'LT_RIBEIRAO_PETROLINA', 'NE', 'WARNING'),
            ('LT_ITAIPU_RIBEIRAO', 'line', 500, 81, None, 'SE_CO', 'WARNING'),
        ]

        for elem_id, elem_type, voltage, loading, contingency, subsystem, severity in bottlenecks:
            bn = GridBottleneck(
                element_id=elem_id,
                element_type=elem_type,
                voltage_kv=voltage,
                loading_pct=loading,
                contingency_element=contingency,
                severity=severity,
                subsystem=subsystem,
                forecast_timestamp=base_time,
                scenario='P90',
            )
            db.add(bn)

        print('Creating agent states...')
        agents = [
            ('ons_agent', 'data_sourcing', 'healthy'),
            ('meteo_agent', 'data_sourcing', 'healthy'),
            ('sigel_agent', 'data_sourcing', 'healthy'),
            ('sync_clean', 'preprocessing', 'healthy'),
            ('feature_engine', 'preprocessing', 'healthy'),
            ('patchtst_1h', 'forecasting', 'healthy'),
            ('informer_1h', 'forecasting', 'healthy'),
            ('lightgbm_quantile', 'forecasting', 'healthy'),
            ('ramp_detection', 'forecasting', 'healthy'),
            ('grid_safety', 'decision_support', 'healthy'),
            ('dispatch_recommender', 'decision_support', 'healthy'),
            ('cmo_optimizer', 'decision_support', 'healthy'),
            ('map_state', 'gis_mapping', 'healthy'),
            ('pipeline', 'orchestrator', 'healthy'),
            ('sentinel_guard', 'security', 'healthy'),
        ]

        for agent_id, domain, status in agents:
            agent = AgentState(
                agent_id=agent_id,
                domain=domain,
                status=status,
                last_heartbeat=base_time,
                last_run=base_time - timedelta(minutes=2),
                consecutive_failures=0,
            )
            db.add(agent)

        await db.commit()
        print('Done!')


if __name__ == '__main__':
    asyncio.run(populate())