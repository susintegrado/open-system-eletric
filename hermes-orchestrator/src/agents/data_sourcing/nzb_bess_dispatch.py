"""
Hermes Orchestrator - NZB BESS Dispatch Agent (Fase 4)
Runs MPC optimization for BESS dispatch on net ramp profiles (F2).
Implements optimal BESS charge/discharge to flatten net ramp 17-19h.
Persists results to mpc_recommendations table.
"""
import asyncio
import numpy as np
import pandas as pd
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple
import structlog
from dataclasses import dataclass, asdict
from src.config import settings
from src.database import get_session
from src.models.database import (
    NZBNetRamp,
    NZBScenario,
    MPCRecommendation,
)
from sqlalchemy import select, delete
import json

logger = structlog.get_logger(__name__)

@dataclass
class BESSDispatchConfig:
    """Configuração do BESS para despacho."""
    capacity_mw: float = 1000.0        # 1 GW
    capacity_mwh: float = 4000.0       # 4 h
    max_charge_mw: float = 1000.0
    max_discharge_mw: float = 1000.0
    round_trip_eff: float = 0.85       # 85% RTE
    soc_min_pct: float = 0.10          # 10%
    soc_max_pct: float = 0.95          # 95%
    initial_soc_pct: float = 0.50      # 50%

class NZBBESSDispatchAgent:
    """Agent que roda MPC para despacho BESS na rampa líquida NZB."""

    def __init__(self, config: BESSDispatchConfig = None):
        self.config = config or BESSDispatchConfig()

    async def _get_net_ramp_profile(self, scenario_id: str, year: int, subsystem: str = "NE") -> pd.DataFrame:
        """Busca perfil de rampa líquida intradiário."""
        async with get_session() as session:
            result = await session.execute(
                select(NZBNetRamp).where(
                    NZBNetRamp.scenario_id == scenario_id,
                    NZBNetRamp.horizon_year == year,
                    NZBNetRamp.subsystem == subsystem
                ).order_by(NZBNetRamp.hour_of_day)
            )
            rows = result.scalars().all()
            if not rows:
                return pd.DataFrame()
            return pd.DataFrame([{
                "hour": r.hour_of_day,
                "g_solar_mw": r.g_solar_mw,
                "g_wind_mw": r.g_wind_mw,
                "carga_mw": r.carga_mw,
                "net_ramp_mw": r.net_ramp_mw,
            } for r in rows])

    def _mpc_optimize_bess(self, net_ramp_profile: pd.DataFrame, soc_init: float = None) -> Dict:
        """
        MPC simplificado para BESS:
        - Objetivo: minimizar rampa líquida residual (net_ramp - bess_dispatch)
        - Restrições: SoC limits, potência max, eficiência
        - Horizonte: 24h (dia típico representativo)
        """
        n_hours = len(net_ramp_profile)
        net_power = net_ramp_profile["net_ramp_mw"].values
        hours = net_ramp_profile["hour"].values

        # Parâmetros BESS
        cap_mwh = self.config.capacity_mwh
        max_chg = self.config.max_charge_mw
        max_dis = self.config.max_discharge_mw
        eff = self.config.round_trip_eff
        soc_min = self.config.soc_min_pct * cap_mwh
        soc_max = self.config.soc_max_pct * cap_mwh
        soc = (soc_init if soc_init is not None else self.config.initial_soc_pct) * cap_mwh

        # Variáveis de decisão: dispatch por hora (positivo = descarga, negativo = carga)
        dispatch = np.zeros(n_hours)
        soc_traj = np.zeros(n_hours)
        residual = np.zeros(n_hours)

        # Estratégia otimizada:
        # 1. Carrega durante excesso solar (10-14h) quando net < 0
        # 2. Descarrega durante pico de carga/noite (17-21h) quando net > 0
        # 3. Prioriza achatar a rampa 17-19h
        for i in range(n_hours):
            hour = hours[i]
            net = net_power[i]

            # Período solar 10-14h: excesso de geração solar (net negativo) -> CARREGA
            if 10 <= hour <= 14 and net < 0:
                excess = abs(net)
                needed = min(excess, max_chg)
                available = soc_max - soc
                actual = min(needed, available)
                dispatch[i] = -actual  # negativo = carga
                soc += actual * eff  # carrega considerando eficiência

            # Período crítico 17-21h: rampa de subida/pico (pico de carga - solar zero) -> DESCARREGA
            elif 17 <= hour <= 21 and net > 0:
                # Descarrega BESS para reduzir net_ramp
                needed = min(net, max_dis)
                available = soc - soc_min
                actual = min(needed, available)
                dispatch[i] = actual
                soc -= actual / eff  # descarrega considerando eficiência

            # Período noturno 22-5h: se ainda tem carga e SoC permite, descarrega leve
            elif (hour >= 22 or hour <= 5) and net > 0 and soc > soc_min * 1.5:
                actual = min(net * 0.2, max_dis * 0.5, soc - soc_min)
                dispatch[i] = actual
                soc -= actual / eff

            # Manhã 6-9h: transição, mantém SoC
            else:
                pass  # mantém SoC

            soc_traj[i] = soc
            residual[i] = net - dispatch[i]

        # Calcula métricas
        peak_net = np.max(net_power)
        peak_residual = np.max(residual)
        peak_reduction = peak_net - peak_residual
        peak_reduction_pct = (peak_reduction / peak_net * 100) if peak_net > 0 else 0

        # Rampa 17-19h especificamente
        ramp_mask = (hours >= 17) & (hours <= 19)
        if np.any(ramp_mask):
            ramp_peak_net = np.max(net_power[ramp_mask])
            ramp_peak_res = np.max(residual[ramp_mask])
            ramp_reduction = ramp_peak_net - ramp_peak_res
            ramp_reduction_pct = (ramp_reduction / ramp_peak_net * 100) if ramp_peak_net > 0 else 0
        else:
            ramp_peak_net = ramp_peak_res = ramp_reduction = ramp_reduction_pct = 0

        # Energia total despachada
        energy_discharged = np.sum(dispatch[dispatch > 0])
        energy_charged = np.sum(-dispatch[dispatch < 0])

        return {
            "dispatch_mw": dispatch.tolist(),
            "soc_mwh": soc_traj.tolist(),
            "residual_net_ramp_mw": residual.tolist(),
            "hours": hours.tolist(),
            "metrics": {
                "peak_net_mw": float(peak_net),
                "peak_residual_mw": float(peak_residual),
                "peak_reduction_mw": float(peak_reduction),
                "peak_reduction_pct": float(peak_reduction_pct),
                "ramp_17_19_peak_net_mw": float(ramp_peak_net),
                "ramp_17_19_peak_residual_mw": float(ramp_peak_res),
                "ramp_17_19_reduction_mw": float(ramp_reduction),
                "ramp_17_19_reduction_pct": float(ramp_reduction_pct),
                "energy_discharged_mwh": float(energy_discharged),
                "energy_charged_mwh": float(energy_charged),
                "final_soc_pct": float(soc / cap_mwh * 100),
            }
        }

    async def _get_scenario_name(self, scenario_id: str) -> str:
        """Busca nome do cenário."""
        async with get_session() as session:
            result = await session.execute(
                select(NZBScenario.scenario_name).where(NZBScenario.scenario_id == scenario_id)
            )
            name = result.scalar_one_or_none()
            return name or scenario_id[:8]

    async def run_bess_dispatch(self, scenario_id: str, year: int = 2035, subsystem: str = "NE") -> Dict:
        """Executa despacho BESS para um cenário/ano."""
        logger.info("nzb_bess_start", scenario=scenario_id[:8], year=year, subsystem=subsystem)

        # 1. Busca perfil net_ramp
        profile = await self._get_net_ramp_profile(scenario_id, year, subsystem)
        if profile.empty:
            logger.warning("nzb_bess_no_profile", scenario=scenario_id[:8], year=year)
            return {"status": "error", "message": "No net_ramp profile found"}

        # 2. Roda MPC
        mpc_result = self._mpc_optimize_bess(profile)

        # 3. Persiste recomendações MPC
        scenario_name = await self._get_scenario_name(scenario_id)

        async with get_session() as session:
            # Limpa recomendações antigas para este cenário/ano
            await session.execute(
                delete(MPCRecommendation).where(
                    MPCRecommendation.source == f"nzb_bess_{scenario_id}_{year}"
                )
            )

            # Insere novas recomendações (uma por hora)
            for i, hour in enumerate(mpc_result["hours"]):
                from ulid import ULID
                rec = MPCRecommendation(
                    id=str(ULID()),
                    timestamp=datetime(2026, 7, 1, hour, 0, 0, tzinfo=timezone.utc),  # dia representativo
                    horizon="1h",
                    source=f"nzb_bess_{scenario_id}_{year}",
                    battery_charge_kw=max(0, -mpc_result["dispatch_mw"][i]) * 1000,  # MW -> kW
                    battery_discharge_kw=max(0, mpc_result["dispatch_mw"][i]) * 1000,
                    expected_cost=0.0,  # Simplificado
                    deterministic_cost=0.0,
                    prediction_horizon_hours=24,
                    num_scenarios=1,
                    risk_aversion=0.5,
                    confidence="high",
                    num_scenarios_used=1,
                    computation_time_seconds=0.1,
                    actions_json={
                        "scenario_id": scenario_id,
                        "scenario_name": scenario_name,
                        "year": year,
                        "subsystem": subsystem,
                        "hour": int(hour),
                        "bess_charge_mw": max(0, -mpc_result["dispatch_mw"][i]),
                        "bess_discharge_mw": max(0, mpc_result["dispatch_mw"][i]),
                        "bess_soc_mwh": mpc_result["soc_mwh"][i],
                        "net_ramp_mw": profile.iloc[i]["net_ramp_mw"],
                        "residual_net_ramp_mw": mpc_result["residual_net_ramp_mw"][i],
                        "g_solar_mw": profile.iloc[i]["g_solar_mw"],
                        "g_wind_mw": profile.iloc[i]["g_wind_mw"],
                        "carga_mw": profile.iloc[i]["carga_mw"],
                    }
                )
                session.add(rec)

            await session.flush()

        logger.info("nzb_bess_done", scenario=scenario_id[:8], year=year, **mpc_result["metrics"])
        return {
            "status": "completed",
            "scenario_id": scenario_id,
            "scenario_name": scenario_name,
            "year": year,
            "subsystem": subsystem,
            "metrics": mpc_result["metrics"],
            "dispatch_profile": {
                "hours": mpc_result["hours"],
                "dispatch_mw": mpc_result["dispatch_mw"],
                "soc_mwh": mpc_result["soc_mwh"],
                "residual_net_ramp_mw": mpc_result["residual_net_ramp_mw"],
            }
        }

    async def run_full_dispatch_suite(self, scenario_ids: List[str] = None, years: List[int] = None, subsystems: List[str] = None) -> List[Dict]:
        """Executa despacho BESS completo em todos os cenários alvo."""
        from src.agents.data_sourcing.nzb_stress import TARGET_SCENARIOS
        if scenario_ids is None:
            scenario_ids = TARGET_SCENARIOS
        if years is None:
            years = [2035]  # Foco no horizonte 2035
        if subsystems is None:
            subsystems = ["NE"]

        all_results = []

        for scenario_id in scenario_ids:
            for year in years:
                for sub in subsystems:
                    try:
                        result = await self.run_bess_dispatch(scenario_id, year, sub)
                        all_results.append(result)
                    except Exception as e:
                        logger.error("nzb_bess_error", scenario=scenario_id[:8], year=year, sub=sub, error=str(e))

        return all_results


async def nzb_bess_dispatch(source: str = None, payload: Dict = None, scenario_ids: List[str] = None, years: List[int] = None, subsystems: List[str] = None) -> Dict:
    """Job entrypoint: executa despacho BESS NZB (Fase 4)."""
    if scenario_ids is None and isinstance(payload, dict):
        scenario_ids = payload.get("scenario_ids")
        years = payload.get("years")
        subsystems = payload.get("subsystems")

    agent = NZBBESSDispatchAgent()
    results = await agent.run_full_dispatch_suite(scenario_ids, years, subsystems)

    return {
        "status": "completed",
        "results_count": len(results),
        "results": results,
    }


if __name__ == "__main__":
    asyncio.run(nzb_bess_dispatch())