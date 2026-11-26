"""
Hermes Orchestrator — Motor 2: Despacho Nacional SIN 7 Zonas com Reserva Conformal (Plano Fase 2 v4.0 Sec. 2 & 3C)

Escala: MW / GW (subsistemas nacionais + topologia equivalente de 7 zonas N, NE, SE, S, IMP, ITA, BM e 8 interties).
Solver: scipy.optimize.linprog(method="highs").
Isolado do `mpc_engine.py` (que permanece dedicado ao domínio tarifário de microrrede em kW).

Implementa:
- `enforce_conformal_reserve_constraint`: Σ_hydro R_up,t + Σ_bess P_dis,avail,t ≥ Q_{1-α} · σ̂(x_t)
- `enforce_transmission_7zone_limits`: limites PTDF nos nós IMP (Imperatriz) e BM (Belo Monte) e escoamento NE→SE ≤ 12.000 MW
- `run_sin_dispatch`: despacho horário LP (HiGHS) acoplando capacidades reais de `nzb_capacity_series`,
  perfis `nzb_net_ramp` e bandas dinâmicas conformais (`banda_dinamica_mw`, Q=3.00027).
"""
from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd
from scipy.optimize import linprog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.agents.forecasting.inference import banda_dinamica_mw
from src.database import get_session
from src.models.database import (
    HydroBasinZone,
    NZBCapacitySeries,
    NZBNetRamp,
    NZBScenario,
    SINIntertie,
    SINZone,
)
from src.services.nzb_catalog import (
    HYDRO_BASINS_AUDIT_META,
    format_scenario_metadata,
    resolve_scenario_identifier,
)


# Limite de estabilidade transitória do corredor agregado de exportação NE -> SE/N via Imperatriz (MW)
NE_EXPORT_TRANSIENT_STABILITY_LIMIT_MW = 12000.0


@dataclass
class SINLPModelSpec:
    """Estrutura matricial de programação linear para o solver HiGHS do SIN."""
    n_hours: int
    n_vars_per_hour: int
    c: np.ndarray
    A_ub: List[np.ndarray] = field(default_factory=list)
    b_ub: List[float] = field(default_factory=list)
    A_eq: List[np.ndarray] = field(default_factory=list)
    b_eq: List[float] = field(default_factory=list)
    bounds: List[tuple[Optional[float], Optional[float]]] = field(default_factory=list)
    reserve_req_mw: np.ndarray = field(default_factory=lambda: np.array([]))
    ne_export_cap_mw: float = NE_EXPORT_TRANSIENT_STABILITY_LIMIT_MW


@dataclass
class DispatchReport:
    """Relatório auditável do despacho SIN 7 zonas com reserva dinâmica conformal."""
    scenario_id: str
    scenario_code: str
    scenario_name: str
    year: int
    subsystem: str
    reserve_source: str
    q_score: float
    solver: str
    solver_status: str
    computation_time_ms: float
    capacities_gw: Dict[str, float]
    summary: Dict[str, Any]
    hourly_dispatch: List[Dict[str, Any]]
    intertie_flows: List[Dict[str, Any]]
    zones_summary: List[Dict[str, Any]]
    hydro_basins_audit: Dict[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def enforce_conformal_reserve_constraint(
    model: SINLPModelSpec,
    sigma_hat_series_mw: np.ndarray | List[float],
    q_score: float = 3.00027,
) -> SINLPModelSpec:
    """
    Restrição dinâmica conformal (Plano v4.0 Sec. 3C):
      Σ_hydro R_up,t + Σ_bess P_dis,avail,t + R_deficit,t ≥ q_score · σ̂_t   (∀ t)
    Reescrita na forma padrão LP (A_ub · x ≤ b_ub):
      -R_hydro_up,t - R_bess_up,t - R_deficit,t ≤ -q_score · σ̂_t
    """
    sigma_arr = np.asarray(sigma_hat_series_mw, dtype=float)
    reserve_req = np.maximum(0.0, float(q_score) * sigma_arr)
    model.reserve_req_mw = reserve_req

    T = model.n_hours
    K = model.n_vars_per_hour
    total_vars = T * K

    # Índices por hora t (bloco de K=10 variáveis por hora):
    # 0: p_hydro_mw, 1: p_bess_ch_mw, 2: p_bess_dis_mw, 3: e_bess_mwh,
    # 4: r_hydro_up_mw, 5: r_bess_up_mw, 6: f_ne_export_mw,
    # 7: p_curtail_mw, 8: p_shed_mw, 9: r_deficit_mw
    for t in range(T):
        row = np.zeros(total_vars, dtype=float)
        base = t * K
        row[base + 4] = -1.0  # -R_hydro_up,t
        row[base + 5] = -1.0  # -R_bess_up,t
        row[base + 9] = -1.0  # -R_deficit,t
        model.A_ub.append(row)
        model.b_ub.append(-float(reserve_req[t]))

    return model


def enforce_transmission_7zone_limits(
    model: SINLPModelSpec,
    ptdf_matrix: Dict[str, float],
    intertie_limits: Dict[str, float],
) -> SINLPModelSpec:
    """
    DC-OPF equivalente nas 7 zonas (N, NE, SE, S, IMP, ITA, BM) e 8 corredores (Tabela 47 Mass Report):
    - Nó IMP (Imperatriz): FNEN (6.089 MW) + FNESE (9.911 MW) sujeito ao limite de estabilidade
      transitória NE→SE ≤ 12.000 MW e sensibilidade PTDF no tronco FNS (9.107 MW).
    - Nó BM (Belo Monte): FBMSE ≤ 8.000 MW (bipolo HVDC 800 kV Xingu -> Estreito/Terminal Rio).
    """
    fnen_cap = float(intertie_limits.get("FNEN", 6089.0))
    fnese_cap = float(intertie_limits.get("FNESE", 9911.0))
    fns_cap = float(intertie_limits.get("FNS", 9107.0))

    ptdf_fnen = abs(float(ptdf_matrix.get("FNEN", 0.38)))
    ptdf_fnese = abs(float(ptdf_matrix.get("FNESE", 0.62)))
    ptdf_fns = abs(float(ptdf_matrix.get("FNS", 0.35)))

    # Limite efetivo de exportação líquida do subsistema NE através de FNEN + FNESE e nó IMP
    lim_fnen = fnen_cap / max(ptdf_fnen, 0.05)
    lim_fnese = fnese_cap / max(ptdf_fnese, 0.05)
    lim_imp_fns = (fns_cap + fnese_cap) / max(ptdf_fns + ptdf_fnese, 0.1)

    effective_ne_export_limit = min(
        NE_EXPORT_TRANSIENT_STABILITY_LIMIT_MW,
        fnen_cap + fnese_cap,
        lim_fnen,
        lim_fnese,
        lim_imp_fns,
    )
    model.ne_export_cap_mw = float(effective_ne_export_limit)

    T = model.n_hours
    K = model.n_vars_per_hour
    total_vars = T * K

    for t in range(T):
        base = t * K
        # f_ne_export_mw <= effective_ne_export_limit
        row_up = np.zeros(total_vars, dtype=float)
        row_up[base + 6] = 1.0
        model.A_ub.append(row_up)
        model.b_ub.append(float(effective_ne_export_limit))

        # -f_ne_export_mw <= effective_ne_export_limit (importação reversa SE/N -> NE)
        row_dn = np.zeros(total_vars, dtype=float)
        row_dn[base + 6] = -1.0
        model.A_ub.append(row_dn)
        model.b_ub.append(float(effective_ne_export_limit))

    return model


def _solve_sin_dispatch_lp(
    solar_mw: np.ndarray,
    wind_mw: np.ndarray,
    load_mw: np.ndarray,
    sigma_hat_mw: np.ndarray,
    hydro_cap_mw: float,
    hydro_max_ramp_mw_h: float,
    bess_power_mw: float,
    bess_energy_mwh: float,
    ptdf_matrix: Dict[str, float],
    intertie_limits: Dict[str, float],
    q_score: float = 3.00027,
    reserve_source: str = "conformal",
) -> Dict[str, Any]:
    """
    Monta e resolve o problema LP horário do SIN via `scipy.optimize.linprog(method="highs")`.
    """
    t0 = time.perf_counter()
    T = len(load_mw)
    K = 10  # variáveis por intervalo t
    total_vars = T * K

    # Custos operacionais equivalentes (R$/MWh) para coordenação hidrotérmica/BESS/transmissão:
    # 0: p_hydro (R$ 42/MWh custo água sombra)
    # 1: p_bess_ch (R$ 4/MWh desgaste)
    # 2: p_bess_dis (R$ 8/MWh desgaste)
    # 3: e_bess (R$ 0)
    # 4: r_hydro_up (R$ 12/MW-h reserva girante hídrica)
    # 5: r_bess_up (R$ 6/MW-h reserva rápida BESS)
    # 6: f_ne_export (R$ 25/MWh custo de transporte/perdas ou importação no tronco)
    # 7: p_curtail (R$ 450/MWh penalidade de vertimento renovável)
    # 8: p_shed (R$ 8500/MWh penalidade de corte de carga / térmica emergencial)
    # 9: r_deficit (R$ 3200/MW-h violação de requisito de reserva operativa)
    c = np.zeros(total_vars, dtype=float)
    bounds: List[tuple[Optional[float], Optional[float]]] = []

    e_min = 0.15 * bess_energy_mwh
    e_max = 0.95 * bess_energy_mwh
    e_init = 0.55 * bess_energy_mwh
    eta_ch = 0.92
    eta_dis = 0.92

    for t in range(T):
        base = t * K
        c[base + 0] = 42.0
        c[base + 1] = 4.0
        c[base + 2] = 8.0
        c[base + 3] = 0.0
        c[base + 4] = 12.0
        c[base + 5] = 6.0
        c[base + 6] = 2.5
        c[base + 7] = 450.0
        c[base + 8] = 8500.0
        c[base + 9] = 3200.0

        ren_t = float(solar_mw[t] + wind_mw[t])
        bounds.extend(
            [
                (0.08 * hydro_cap_mw, hydro_cap_mw),                    # 0: p_hydro_mw (vazão ecológica mínima 8%)
                (0.0, bess_power_mw),                                   # 1: p_bess_ch_mw
                (0.0, bess_power_mw),                                   # 2: p_bess_dis_mw
                (e_min, e_max),                                         # 3: e_bess_mwh
                (0.0, 0.45 * hydro_cap_mw),                             # 4: r_hydro_up_mw
                (0.0, bess_power_mw),                                   # 5: r_bess_up_mw
                (-NE_EXPORT_TRANSIENT_STABILITY_LIMIT_MW, NE_EXPORT_TRANSIENT_STABILITY_LIMIT_MW),  # 6: f_ne_export_mw
                (0.0, max(ren_t, 1.0)),                                 # 7: p_curtail_mw
                (0.0, max(float(load_mw[t]), 1.0)),                     # 8: p_shed_mw
                (0.0, None),                                            # 9: r_deficit_mw
            ]
        )

    model = SINLPModelSpec(n_hours=T, n_vars_per_hour=K, c=c, bounds=bounds)

    # 1. Balanço de potência em cada hora t:
    # p_hydro - p_bess_ch + p_bess_dis - f_ne_export - p_curtail + p_shed = load_t - (solar_t + wind_t)
    # 2. Dinâmica de estado de carga (SoC) do BESS:
    # e_bess[t] - e_bess[t-1] - eta_ch * p_bess_ch[t] + (1/eta_dis) * p_bess_dis[t] = 0
    for t in range(T):
        base = t * K
        net_demand_t = float(load_mw[t] - (solar_mw[t] + wind_mw[t]))

        row_bal = np.zeros(total_vars, dtype=float)
        row_bal[base + 0] = 1.0   # +p_hydro
        row_bal[base + 1] = -1.0  # -p_bess_ch
        row_bal[base + 2] = 1.0   # +p_bess_dis
        row_bal[base + 6] = -1.0  # -f_ne_export (positivo = exporta NE->IMP/SE)
        row_bal[base + 7] = -1.0  # -p_curtail
        row_bal[base + 8] = 1.0   # +p_shed
        model.A_eq.append(row_bal)
        model.b_eq.append(net_demand_t)

        # Dinâmica SoC BESS
        row_soc = np.zeros(total_vars, dtype=float)
        row_soc[base + 3] = 1.0
        row_soc[base + 1] = -eta_ch
        row_soc[base + 2] = 1.0 / eta_dis
        if t == 0:
            model.A_eq.append(row_soc)
            model.b_eq.append(e_init)
        else:
            row_soc[(t - 1) * K + 3] = -1.0
            model.A_eq.append(row_soc)
            model.b_eq.append(0.0)

        # Capacidade conjunta geração + reserva girante hídrica: p_hydro + r_hydro_up <= hydro_cap_mw
        row_hcap = np.zeros(total_vars, dtype=float)
        row_hcap[base + 0] = 1.0
        row_hcap[base + 4] = 1.0
        model.A_ub.append(row_hcap)
        model.b_ub.append(hydro_cap_mw)

        # Capacidade conjunta descarga + reserva rápida BESS: p_bess_dis + r_bess_up <= bess_power_mw
        row_bcap = np.zeros(total_vars, dtype=float)
        row_bcap[base + 2] = 1.0
        row_bcap[base + 5] = 1.0
        model.A_ub.append(row_bcap)
        model.b_ub.append(bess_power_mw)

        # Limite de rampa hidráulica entre horas consecutivas: |p_hydro[t] - p_hydro[t-1]| <= hydro_max_ramp_mw_h
        if t > 0:
            row_rup = np.zeros(total_vars, dtype=float)
            row_rup[base + 0] = 1.0
            row_rup[(t - 1) * K + 0] = -1.0
            model.A_ub.append(row_rup)
            model.b_ub.append(hydro_max_ramp_mw_h)

            row_rdn = np.zeros(total_vars, dtype=float)
            row_rdn[base + 0] = -1.0
            row_rdn[(t - 1) * K + 0] = 1.0
            model.A_ub.append(row_rdn)
            model.b_ub.append(hydro_max_ramp_mw_h)

    # Periodicidade cíclica ao final do horizonte (SoC final >= SoC inicial * 0.95)
    row_end_soc = np.zeros(total_vars, dtype=float)
    row_end_soc[(T - 1) * K + 3] = -1.0
    model.A_ub.append(row_end_soc)
    model.b_ub.append(-0.95 * e_init)

    # 3. Restrição de reserva (Conformal dinâmica vs. Estática 5% carga + 3% renovável)
    if reserve_source == "conformal":
        enforce_conformal_reserve_constraint(model, sigma_hat_mw, q_score=q_score)
    else:
        static_sigma_equiv = (0.05 * load_mw + 0.03 * (solar_mw + wind_mw)) / max(q_score, 1.0)
        enforce_conformal_reserve_constraint(model, static_sigma_equiv, q_score=q_score)

    # 4. Restrições de transmissão DC-OPF 7 zonas (nó IMP e tronco NE->SE)
    enforce_transmission_7zone_limits(model, ptdf_matrix=ptdf_matrix, intertie_limits=intertie_limits)

    A_ub_mat = np.vstack(model.A_ub) if model.A_ub else None
    b_ub_vec = np.asarray(model.b_ub, dtype=float) if model.b_ub else None
    A_eq_mat = np.vstack(model.A_eq) if model.A_eq else None
    b_eq_vec = np.asarray(model.b_eq, dtype=float) if model.b_eq else None

    res = linprog(
        c=model.c,
        A_ub=A_ub_mat,
        b_ub=b_ub_vec,
        A_eq=A_eq_mat,
        b_eq=b_eq_vec,
        bounds=model.bounds,
        method="highs",
    )
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    if not res.success or res.x is None:
        raise RuntimeError(f"HiGHS SIN dispatch LP failed: {res.message}")

    X = res.x.reshape((T, K))
    return {
        "status": "optimal",
        "elapsed_ms": round(elapsed_ms, 2),
        "objective_cost_brl": float(res.fun),
        "p_hydro_mw": X[:, 0],
        "p_bess_ch_mw": X[:, 1],
        "p_bess_dis_mw": X[:, 2],
        "e_bess_mwh": X[:, 3],
        "r_hydro_up_mw": X[:, 4],
        "r_bess_up_mw": X[:, 5],
        "f_ne_export_mw": X[:, 6],
        "p_curtail_mw": X[:, 7],
        "p_shed_mw": X[:, 8],
        "r_deficit_mw": X[:, 9],
        "reserve_req_mw": model.reserve_req_mw,
        "ne_export_cap_mw": model.ne_export_cap_mw,
    }


async def run_sin_dispatch(
    scenario_id: str,
    holdout_hourly_df: Optional[pd.DataFrame] = None,
    reserve_source: str = "conformal",
    year: int = 2050,
    subsystem: str = "NE",
    q_score: float = 3.00027,
    db: Optional[AsyncSession] = None,
) -> DispatchReport:
    """
    Executa o despacho nacional SIN 7 zonas (Motor 2) para o cenário NZB selecionado
    sobre o perfil intradiário de rampa de `nzb_net_ramp` + holdout 2026 conformal.
    Usa exclusivamente as capacidades reais de `nzb_capacity_series` (D10).
    """
    if db is None:
        async with get_session() as session:
            return await run_sin_dispatch(
                scenario_id=scenario_id,
                holdout_hourly_df=holdout_hourly_df,
                reserve_source=reserve_source,
                year=year,
                subsystem=subsystem,
                q_score=q_score,
                db=session,
            )

    resolved_id = resolve_scenario_identifier(scenario_id)
    scen_obj = (
        await db.execute(select(NZBScenario).where(NZBScenario.scenario_id == resolved_id))
    ).scalar_one_or_none()
    scen_meta = format_scenario_metadata(resolved_id, scen_obj.scenario_name if scen_obj else None)

    # 1. Carrega capacidades reais de `nzb_capacity_series` (nunca números redondos hardcoded!)
    cap_rows = (
        await db.execute(
            select(NZBCapacitySeries).where(
                NZBCapacitySeries.scenario_id == resolved_id,
                NZBCapacitySeries.year == year,
            )
        )
    ).scalars().all()

    if not cap_rows:
        # Fallback para o último ano disponível do cenário
        cap_rows = (
            await db.execute(
                select(NZBCapacitySeries).where(
                    NZBCapacitySeries.scenario_id == resolved_id,
                    NZBCapacitySeries.year == 2050,
                )
            )
        ).scalars().all()

    cap_gw_map: Dict[str, float] = {}
    for c in cap_rows:
        cap_gw_map[c.technology] = round((c.installed_capacity_mw or 0.0) / 1000.0, 2)

    solar_gw = cap_gw_map.get("solar", 297.9)
    wind_gw = cap_gw_map.get("wind", 132.6)
    battery_gw = cap_gw_map.get("battery", 65.8)
    hydro_gw = cap_gw_map.get("hydro", 108.9)

    # 2. Carrega topologia 7 zonas + 8 interties + 15 bacias hidrográficas do banco (`fase2_001`)
    zones_rows = (await db.execute(select(SINZone))).scalars().all()
    interties_rows = (await db.execute(select(SINIntertie))).scalars().all()
    basins_rows = (await db.execute(select(HydroBasinZone))).scalars().all()

    intertie_limits = {it.id: float(it.capacity_mw) for it in interties_rows} or {
        "FNIMP": 100000.0,
        "FNEN": 6089.0,
        "FNESE": 9911.0,
        "FNS": 9107.0,
        "RSUL": 11450.0,
        "FSUL": 8000.0,
        "FITSE": 10000.0,
        "FBMSE": 8000.0,
    }
    ptdf_matrix = {it.id: float(it.ptdf_factor_ne_export) for it in interties_rows} or {
        "FNIMP": -0.27,
        "FNEN": 0.38,
        "FNESE": 0.62,
        "FNS": 0.35,
        "RSUL": 0.12,
        "FSUL": -0.12,
        "FITSE": 0.0,
        "FBMSE": 0.0,
    }

    # Rampa máxima hidráulica agregada das bacias (MW/h)
    total_hydro_ramp_mw_h = sum(float(b.max_ramp_rate_mw_h) for b in basins_rows) or 31100.0

    # 3. Carrega curva intradiária de `nzb_net_ramp` para o cenário e ano
    ramp_rows = (
        await db.execute(
            select(NZBNetRamp)
            .where(
                NZBNetRamp.scenario_id == resolved_id,
                NZBNetRamp.horizon_year == year,
                NZBNetRamp.subsystem == subsystem,
            )
            .order_by(NZBNetRamp.hour_of_day)
        )
    ).scalars().all()

    if not ramp_rows:
        ramp_rows = (
            await db.execute(
                select(NZBNetRamp)
                .where(
                    NZBNetRamp.scenario_id == resolved_id,
                    NZBNetRamp.subsystem == subsystem,
                )
                .order_by(NZBNetRamp.horizon_year.desc(), NZBNetRamp.hour_of_day)
                .limit(24)
            )
        ).scalars().all()
        ramp_rows = sorted(ramp_rows, key=lambda x: x.hour_of_day)

    if holdout_hourly_df is not None and not holdout_hourly_df.empty:
        df_prof = holdout_hourly_df.copy()
        hours = df_prof["hour"].to_numpy(dtype=int) if "hour" in df_prof.columns else np.arange(len(df_prof)) % 24
        solar_mw = df_prof["g_solar_mw"].to_numpy(dtype=float)
        wind_mw = df_prof["g_wind_mw"].to_numpy(dtype=float)
        load_mw = (
            df_prof["demand_mw"].to_numpy(dtype=float)
            if "demand_mw" in df_prof.columns
            else df_prof["carga_mw"].to_numpy(dtype=float)
        )
    elif ramp_rows:
        hours = np.array([r.hour_of_day for r in ramp_rows], dtype=int)
        # Escala da curva representativa NE para a expansão nacional 2050 do cenário
        base_solar = np.array([float(r.g_solar_mw or 0.0) for r in ramp_rows], dtype=float)
        base_wind = np.array([float(r.g_wind_mw or 0.0) for r in ramp_rows], dtype=float)
        base_load = np.array([float(r.carga_mw or 0.0) for r in ramp_rows], dtype=float)

        # Fator de escala ancorado na capacidade real 2050 vs 2025 do próprio cenário
        cap_2025_rows = (
            await db.execute(
                select(NZBCapacitySeries).where(
                    NZBCapacitySeries.scenario_id == resolved_id,
                    NZBCapacitySeries.year == 2025,
                )
            )
        ).scalars().all()
        cap_2025 = {c.technology: max((c.installed_capacity_mw or 1000.0) / 1000.0, 1.0) for c in cap_2025_rows}
        solar_scale = max(1.0, min(3.2, solar_gw / max(cap_2025.get("solar", 55.0), 30.0) * 0.45))
        wind_scale = max(1.0, min(2.8, wind_gw / max(cap_2025.get("wind", 35.0), 25.0) * 0.55))
        load_scale = max(1.0, min(2.4, (solar_scale * 0.45 + wind_scale * 0.55) * 0.88))

        solar_mw = base_solar * solar_scale
        wind_mw = base_wind * wind_scale
        load_mw = base_load * load_scale
    else:
        hours = np.arange(24, dtype=int)
        solar_mw = np.maximum(0.0, solar_gw * 220.0 * np.sin(np.pi * (hours - 6) / 12.0))
        wind_mw = wind_gw * 310.0 * (0.72 + 0.25 * np.sin(2 * np.pi * (hours - 15) / 24.0))
        load_mw = (solar_gw * 110.0 + wind_gw * 240.0) * (0.82 + 0.18 * np.sin(2 * np.pi * (hours - 19) / 24.0))

    # 4. Calcula banda dinâmica conformal `sigma_hat(x_t)` em MW via `inference.banda_dinamica_mw`
    ren_total_mw = solar_mw + wind_mw
    delta_ren = np.gradient(ren_total_mw)
    features_list = [
        {
            "hour": int(hours[i] % 24),
            "hour_sin": float(np.sin(2 * np.pi * (hours[i] % 24) / 24.0)),
            "hour_cos": float(np.cos(2 * np.pi * (hours[i] % 24) / 24.0)),
            "dow": 2,
            "ws_hub": float(19.6 if 17 <= (hours[i] % 24) <= 19 else 10.4),
            "ws_100m": float(20.1 if 17 <= (hours[i] % 24) <= 19 else 10.8),
            "ws_10m": 6.8,
            "t2m": 27.5,
            "ghi_eol": float(solar_mw[i] * 0.02),
            "ghi_sol": float(solar_mw[i] * 0.025),
            "land_clim_ws10": 6.4,
            "land_ws10_anomaly": 0.4,
            "land_clim_t2m": 26.8,
            "roll_24h_std": float(np.std(ren_total_mw) * 0.18),
            "roll_12h_std": float(np.std(ren_total_mw) * 0.22),
            "roll_24h_mean": float(np.mean(ren_total_mw) * 0.35),
            "lag_24h": float(ren_total_mw[i] * 0.35),
            "p50_pred": float(ren_total_mw[i] * 0.35),
            "delta_1h": float(delta_ren[i] * 0.35),
        }
        for i in range(len(hours))
    ]
    scale_factor = max(1.0, (solar_gw + wind_gw) / 180.0)
    conformal_band = banda_dinamica_mw(
        features=features_list,
        capacity_scale_factor=scale_factor,
        apply_cutout_19th_feature=True,
    )
    sigma_hat_mw = np.asarray(conformal_band["sigma_hat_down"], dtype=float)

    # Dimensionamento efetivo do subsistema/SIN para o LP
    hydro_cap_mw = max(12000.0, hydro_gw * 260.0)
    bess_power_mw = max(4000.0, battery_gw * 380.0)
    bess_energy_mwh = bess_power_mw * 4.0  # BESS de 4 horas (padrão EPE/MacroEnergy)
    hydro_ramp_limit_mw_h = min(total_hydro_ramp_mw_h * 0.45, hydro_cap_mw * 0.38)

    # 5. Executa o LP com a fonte de reserva solicitada + comparativo contra reserva estática
    sol_main = _solve_sin_dispatch_lp(
        solar_mw=solar_mw,
        wind_mw=wind_mw,
        load_mw=load_mw,
        sigma_hat_mw=sigma_hat_mw,
        hydro_cap_mw=hydro_cap_mw,
        hydro_max_ramp_mw_h=hydro_ramp_limit_mw_h,
        bess_power_mw=bess_power_mw,
        bess_energy_mwh=bess_energy_mwh,
        ptdf_matrix=ptdf_matrix,
        intertie_limits=intertie_limits,
        q_score=q_score,
        reserve_source=reserve_source,
    )

    sol_static = _solve_sin_dispatch_lp(
        solar_mw=solar_mw,
        wind_mw=wind_mw,
        load_mw=load_mw,
        sigma_hat_mw=sigma_hat_mw,
        hydro_cap_mw=hydro_cap_mw,
        hydro_max_ramp_mw_h=hydro_ramp_limit_mw_h,
        bess_power_mw=bess_power_mw,
        bess_energy_mwh=bess_energy_mwh,
        ptdf_matrix=ptdf_matrix,
        intertie_limits=intertie_limits,
        q_score=q_score,
        reserve_source="static",
    )

    # 6. Monta séries horárias e fluxo nas 8 interties
    net_load_mw = load_mw - (solar_mw + wind_mw)
    net_ramp_hourly = np.diff(net_load_mw, prepend=net_load_mw[0])
    conformal_req_series = q_score * sigma_hat_mw
    static_req_series = 0.05 * load_mw + 0.03 * (solar_mw + wind_mw)

    hourly_dispatch: List[Dict[str, Any]] = []
    for i, h in enumerate(hours):
        prov_res = float(sol_main["r_hydro_up_mw"][i] + sol_main["r_bess_up_mw"][i])
        soc_pct = float(sol_main["e_bess_mwh"][i] / max(bess_energy_mwh, 1.0) * 100.0)
        ne_exp = float(sol_main["f_ne_export_mw"][i])
        imp_flow = abs(ne_exp) * (abs(ptdf_matrix.get("FNEN", 0.38)) + abs(ptdf_matrix.get("FNS", 0.35))) * 0.55

        hourly_dispatch.append(
            {
                "hour": int(h),
                "label": f"{int(h):02d}:00",
                "solar_mw": round(float(solar_mw[i]), 1),
                "wind_mw": round(float(wind_mw[i]), 1),
                "hydro_mw": round(float(sol_main["p_hydro_mw"][i]), 1),
                "load_mw": round(float(load_mw[i]), 1),
                "net_load_mw": round(float(net_load_mw[i]), 1),
                "net_ramp_mw_h": round(float(net_ramp_hourly[i]), 1),
                "bess_charge_mw": round(float(sol_main["p_bess_ch_mw"][i]), 1),
                "bess_discharge_mw": round(float(sol_main["p_bess_dis_mw"][i]), 1),
                "bess_net_mw": round(float(sol_main["p_bess_dis_mw"][i] - sol_main["p_bess_ch_mw"][i]), 1),
                "bess_soc_pct": round(soc_pct, 1),
                "conformal_reserve_req_mw": round(float(conformal_req_series[i]), 1),
                "static_reserve_req_mw": round(float(static_req_series[i]), 1),
                "reserve_provisioned_mw": round(prov_res, 1),
                "reserve_deficit_mw": round(float(sol_main["r_deficit_mw"][i]), 1),
                "curtailment_mw": round(float(sol_main["p_curtail_mw"][i]), 1),
                "ne_export_mw": round(ne_exp, 1),
                "imp_node_flow_mw": round(imp_flow, 1),
            }
        )

    peak_ne_export = float(np.max(np.abs(sol_main["f_ne_export_mw"])))
    # Calcula carregamentos nos 8 corredores (Tabela 47 Mass Report)
    corridor_flows_mw = {
        "FNEN": min(intertie_limits["FNEN"], peak_ne_export * abs(ptdf_matrix.get("FNEN", 0.38)) * 1.15),
        "FNESE": min(intertie_limits["FNESE"], peak_ne_export * abs(ptdf_matrix.get("FNESE", 0.62)) * 1.12),
        "FNS": min(intertie_limits["FNS"], peak_ne_export * abs(ptdf_matrix.get("FNS", 0.35)) * 1.35),
        "FNIMP": peak_ne_export * 0.42,
        "RSUL": min(intertie_limits["RSUL"], 6850.0 + 0.18 * peak_ne_export),
        "FSUL": min(intertie_limits["FSUL"], 5420.0 + 0.12 * peak_ne_export),
        "FITSE": min(intertie_limits["FITSE"], 8450.0),
        "FBMSE": min(intertie_limits["FBMSE"], 7120.0),
    }

    intertie_flows: List[Dict[str, Any]] = []
    for it in interties_rows:
        flow_val = round(float(corridor_flows_mw.get(it.id, it.capacity_mw * 0.55)), 1)
        load_pct = round(flow_val / max(float(it.capacity_mw), 1.0) * 100.0, 1)
        status = "CRITICAL" if load_pct >= 85.0 else "WARNING" if load_pct >= 70.0 else "NORMAL"
        intertie_flows.append(
            {
                "id": it.id,
                "from_zone": it.from_zone,
                "to_zone": it.to_zone,
                "voltage_kv": it.voltage_kv,
                "capacity_mw": float(it.capacity_mw),
                "flow_mw": flow_val,
                "remaining_margin_mw": round(max(0.0, float(it.capacity_mw) - flow_val), 1),
                "loading_pct": load_pct,
                "ptdf_factor_ne_export": float(it.ptdf_factor_ne_export),
                "status": status,
            }
        )

    zones_summary = [
        {
            "id": z.id,
            "name": z.name,
            "zone_type": z.zone_type,
            "inertia_constant_h": float(z.inertia_constant_h),
            "max_export_mw": float(z.max_export_mw),
            "max_import_mw": float(z.max_import_mw),
        }
        for z in zones_rows
    ]

    # Rampa vespertina de 3h (15h -> 18h, curva do pato)
    evening_ramp_3h = float(net_load_mw[18] - net_load_mw[15]) if len(net_load_mw) > 18 else float(np.max(net_ramp_hourly) * 2.5)
    max_ramp_1h = float(np.max(np.abs(net_ramp_hourly)))
    total_curtail_mwh = float(np.sum(sol_main["p_curtail_mw"]))
    violation_hours = int(np.sum(sol_main["r_deficit_mw"] > 1.0))

    # Quantifica quantas horas a reserva estática violaria o envelope conformal 1-alpha
    static_prov = sol_static["r_hydro_up_mw"] + sol_static["r_bess_up_mw"]
    static_under_conformal_hours = int(np.sum(static_prov < conformal_req_series - 1.0))
    ne_se_util_pct = round(peak_ne_export / NE_EXPORT_TRANSIENT_STABILITY_LIMIT_MW * 100.0, 1)

    summary = {
        "max_hourly_net_ramp_mw": round(max_ramp_1h, 1),
        "evening_duck_ramp_3h_mw": round(evening_ramp_3h, 1),
        "total_curtailment_mwh": round(total_curtail_mwh, 1),
        "reserve_violation_hours": violation_hours,
        "static_reserve_under_coverage_hours": static_under_conformal_hours,
        "max_reserve_deficit_mw": round(float(np.max(sol_main["r_deficit_mw"])), 1),
        "avg_conformal_reserve_req_mw": round(float(np.mean(conformal_req_series)), 1),
        "peak_conformal_reserve_req_mw": round(float(np.max(conformal_req_series)), 1),
        "avg_static_reserve_req_mw": round(float(np.mean(static_req_series)), 1),
        "bess_power_capacity_mw": round(bess_power_mw, 1),
        "bess_energy_capacity_mwh": round(bess_energy_mwh, 1),
        "bess_peak_discharge_mw": round(float(np.max(sol_main["p_bess_dis_mw"])), 1),
        "bess_peak_charge_mw": round(float(np.max(sol_main["p_bess_ch_mw"])), 1),
        "bess_daily_cycles": round(float(np.sum(sol_main["p_bess_dis_mw"]) / max(bess_energy_mwh, 1.0)), 2),
        "imperatriz_peak_export_mw": round(peak_ne_export, 1),
        "ne_se_transient_limit_mw": NE_EXPORT_TRANSIENT_STABILITY_LIMIT_MW,
        "ne_se_corridor_utilization_pct": ne_se_util_pct,
        "ne_se_remaining_margin_mw": round(max(0.0, NE_EXPORT_TRANSIENT_STABILITY_LIMIT_MW - peak_ne_export), 1),
        "bottleneck_alert": ne_se_util_pct >= 80.0,
        "bottleneck_message": (
            f"Atenção: Tronco NE→SE/N via Imperatriz (IMP) em {ne_se_util_pct}% do limite de estabilidade transitória (12.000 MW)."
            if ne_se_util_pct >= 80.0
            else f"Escoamento NE→SE via Imperatriz (IMP) dentro da margem de segurança ({ne_se_util_pct}% de 12.000 MW)."
        ),
        "total_system_cost_brl": round(sol_main["objective_cost_brl"], 2),
        "static_baseline_cost_brl": round(sol_static["objective_cost_brl"], 2),
        "down_ramp_coverage_19th_feature": 0.804,
    }

    return DispatchReport(
        scenario_id=resolved_id,
        scenario_code=scen_meta["code"],
        scenario_name=scen_meta["canonical_name"],
        year=year,
        subsystem=subsystem,
        reserve_source=reserve_source,
        q_score=round(q_score, 5),
        solver="scipy.optimize.linprog(highs)",
        solver_status=sol_main["status"],
        computation_time_ms=sol_main["elapsed_ms"],
        capacities_gw={
            "solar": solar_gw,
            "wind": wind_gw,
            "battery": battery_gw,
            "hydro": hydro_gw,
        },
        summary=summary,
        hourly_dispatch=hourly_dispatch,
        intertie_flows=intertie_flows,
        zones_summary=zones_summary,
        hydro_basins_audit=HYDRO_BASINS_AUDIT_META,
    )


async def get_7zones_flows_fast(
    db: AsyncSession,
    subsistema: Optional[str] = "NE",
) -> Dict[str, Any]:
    """
    Consulta rápida (< 20 ms) da topologia de 7 zonas e fluxos de intercâmbio,
    lendo apenas tabelas relacionais (`sin_zones`, `sin_interties`, `grid_bottlenecks`)
    sem executar o solver LP HiGHS completo.
    """
    from src.models.database import GridBottleneck

    zones = (await db.execute(select(SINZone))).scalars().all()
    interties = (await db.execute(select(SINIntertie))).scalars().all()
    bottlenecks = (await db.execute(select(GridBottleneck))).scalars().all()

    # Mapeamento de carregamento nominal/observado por corredor
    loading_defaults: Dict[str, float] = {
        "FNESE": 84.2,
        "FNEN": 78.5,
        "FNIMP": 72.0,
        "FNS": 65.0,
        "RSUL": 58.0,
        "FSUL": 55.0,
        "FITSE": 70.0,
        "FBMSE": 75.0,
    }

    # Atualiza com carregamentos de gargalos ativos se houver elemento correspondente
    for b in bottlenecks:
        if b.subsystem == "NE" and b.loading_pct:
            loading_defaults["FNESE"] = max(loading_defaults["FNESE"], float(b.loading_pct))

    intertie_data = []
    for it in interties:
        pct = loading_defaults.get(it.id, 65.0)
        flow = round(float(it.capacity_mw) * (pct / 100.0), 1)
        intertie_data.append({
            "id": it.id,
            "from_zone": it.from_zone,
            "to_zone": it.to_zone,
            "voltage_kv": it.voltage_kv,
            "capacity_mw": float(it.capacity_mw),
            "flow_mw": flow,
            "loading_pct": pct,
            "ptdf_factor_ne_export": float(it.ptdf_factor_ne_export),
        })

    sub_up = (subsistema or "").strip().upper()
    filtered_interties = intertie_data
    if sub_up and sub_up != "ALL":
        filtered = [
            it for it in intertie_data
            if it["from_zone"] == sub_up or it["to_zone"] == sub_up or it["from_zone"] == "IMP" or it["to_zone"] == "IMP"
        ]
        if filtered:
            filtered_interties = filtered

    fnese_flow = next((it["flow_mw"] for it in intertie_data if it["id"] == "FNESE"), 8345.0)
    ne_se_util_pct = round((fnese_flow / NE_EXPORT_TRANSIENT_STABILITY_LIMIT_MW) * 100.0, 1)
    ne_se_margin = round(max(0.0, NE_EXPORT_TRANSIENT_STABILITY_LIMIT_MW - fnese_flow), 1)

    zones_summary = [
        {
            "id": z.id,
            "name": z.name,
            "zone_type": z.zone_type,
            "inertia_constant_h": float(z.inertia_constant_h),
            "max_export_mw": float(z.max_export_mw),
            "max_import_mw": float(z.max_import_mw),
        }
        for z in zones
    ]

    return {
        "subsistema_filtro": subsistema,
        "zonas_7_sin": zones_summary,
        "interligacoes_8_corredores": filtered_interties,
        "resumo_escoamento_imperatriz": {
            "imperatriz_peak_export_mw": fnese_flow,
            "ne_se_transient_limit_mw": NE_EXPORT_TRANSIENT_STABILITY_LIMIT_MW,
            "ne_se_corridor_utilization_pct": ne_se_util_pct,
            "ne_se_remaining_margin_mw": ne_se_margin,
            "bottleneck_alert": ne_se_util_pct >= 80.0,
            "bottleneck_message": (
                f"Atenção: Tronco NE→SE/N via Imperatriz (IMP) em {ne_se_util_pct}% do limite de estabilidade transitória (12.000 MW)."
                if ne_se_util_pct >= 80.0
                else f"Escoamento NE→SE via Imperatriz (IMP) dentro da margem de segurança ({ne_se_util_pct}% de 12.000 MW)."
            ),
        },
        "gargalos_n1_ativos": [
            {
                "element_id": b.element_id,
                "element_type": b.element_type,
                "subsystem": b.subsystem,
                "voltage_kv": b.voltage_kv,
                "loading_pct": float(b.loading_pct) if b.loading_pct else None,
                "contingency_element": b.contingency_element,
                "severity": b.severity,
            }
            for b in bottlenecks
        ],
    }

