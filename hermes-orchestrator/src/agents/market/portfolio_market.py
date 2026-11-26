"""
Portfolio & CCEE Exposure Simulator (`portfolio_market.py`) — M2, Dashboard 6 & Dashboard 9

Gerencia contratos bilaterais (PPAs eólica/solar/hídrica, compras/vendas ACL, CCEAR),
calcula Mark-to-Market (MtM) em tempo real contra o PLD oficial CCEE, liquidação estimada
no Mercado de Curto Prazo (MCP da CCEE) e executa simulações de stress test de risco (VaR/EaR).
"""
from __future__ import annotations

from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List, Optional
import structlog
from sqlalchemy import select, func, desc
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.database import MarketPortfolioContract, MarketPrice, MarketSourceHealth

logger = structlog.get_logger(__name__)

DEFAULT_PORTFOLIO_CONTRACTS: List[Dict[str, Any]] = [
    {
        "contract_name": "PPA Solar Jaíba (Venda Bilateral)",
        "contract_type": "PPA_SOLAR",
        "subsystem": "SE",
        "volume_mwmed": 45.0,
        "strike_price_brl_mwh": 138.50,
        "counterparty": "Comercializadora Alfa S.A.",
        "flexibility_pct": 10.0,
        "notes": "PPA solar fotovoltaico 15 anos com modulação sazonal ±10%.",
    },
    {
        "contract_name": "PPA Eólico Ventos do Nordeste",
        "contract_type": "PPA_WIND",
        "subsystem": "NE",
        "volume_mwmed": 75.0,
        "strike_price_brl_mwh": 145.00,
        "counterparty": "Grupo Industrial Minerador",
        "flexibility_pct": 15.0,
        "notes": "Geração eólica semi-árido com curva de captura noturna vantajosa.",
    },
    {
        "contract_name": "ACL Compra Base Sul (Hedge Inverno)",
        "contract_type": "ACL_COMPRA",
        "subsystem": "S",
        "volume_mwmed": 30.0,
        "strike_price_brl_mwh": 165.00,
        "counterparty": "Trading Desk Sul Energia",
        "flexibility_pct": 5.0,
        "notes": "Contrato plano de compra para cobertura de demanda fabril regional.",
    },
    {
        "contract_name": "CCEAR Hidro UHE Belo Monte Cota",
        "contract_type": "CCEAR",
        "subsystem": "N",
        "volume_mwmed": 50.0,
        "strike_price_brl_mwh": 182.30,
        "counterparty": "Pool de Distribuidoras ACR (Leilão A-5)",
        "flexibility_pct": 0.0,
        "notes": "Contrato por disponibilidade leilão regulado com receita fixa garantida.",
    },
]


async def ensure_default_portfolios_seeded(db: AsyncSession) -> int:
    """Return the customer's real contracts; never seed fictional counterparties or PPAs."""
    return int((await db.execute(select(func.count()).select_from(MarketPortfolioContract))).scalar_one() or 0)


async def get_latest_plds_by_subsystem(db: AsyncSession) -> Dict[str, float]:
    """Obtém o PLD oficial mais recente registrado na base para cada subsistema."""
    plds: Dict[str, float] = {}
    # Na CCEE, SE é registrado como SE_CO
    sub_map = {"SE_CO": "SE", "SE": "SE", "NE": "NE", "S": "S", "N": "N"}

    rows = (
        await db.execute(
            select(MarketPrice.submarket, MarketPrice.value_brl_mwh)
            .order_by(desc(MarketPrice.event_time))
            .limit(100)
        )
    ).all()

    found = set()
    for sub_raw, price in rows:
        norm = sub_map.get(sub_raw.upper(), sub_raw.upper())
        if norm in plds and norm not in found:
            plds[norm] = round(float(price), 2)
            found.add(norm)
    return plds


def calculate_portfolio_metrics(
    contracts: List[MarketPortfolioContract],
    latest_plds: Dict[str, float],
) -> Dict[str, Any]:
    """
    Calcula Mark-to-Market (MtM), exposição horária e mensal estimada de liquidação CCEE.
    No MCP (Mercado de Curto Prazo CCEE):
    - Se contrato é de VENDA (PPA_SOLAR, PPA_WIND, ACL_VENDA, CCEAR):
      Vendedor recebe Strike do comprador. No spot, se gerou acima do contrato, vende o excedente a PLD.
      O valor de mercado (MtM) do contrato vs spot = (Strike - PLD) * Volume.
      Se Strike > PLD, o contrato está 'In The Money' (lucro em relação ao spot).
    - Se contrato é de COMPRA (ACL_COMPRA):
      Comprador paga Strike. Se PLD de mercado está acima do Strike, o comprador está protegido (MtM positivo).
    """
    total_volume_mw = 0.0
    weighted_strike_sum = 0.0
    total_mtm_hourly_brl = 0.0
    items: List[Dict[str, Any]] = []

    for c in contracts:
        sub = c.subsystem.upper()
        current_pld = latest_plds.get(sub)
        vol = c.volume_mwmed
        strike = c.strike_price_brl_mwh
        c_type = c.contract_type.upper()

        is_seller = c_type in ("PPA_SOLAR", "PPA_WIND", "PPA_HYDRO", "ACL_VENDA", "CCEAR")
        if current_pld is None:
            unit_margin = None
            mtm_hourly = None
            position = "VENDA" if is_seller else "COMPRA"
        elif is_seller:
            unit_margin = strike - current_pld
            mtm_hourly = unit_margin * vol
            position = "VENDA"
        else:
            unit_margin = current_pld - strike
            mtm_hourly = unit_margin * vol
            position = "COMPRA"

        monthly_exposure_brl = mtm_hourly * 720.0 if mtm_hourly is not None else None
        total_volume_mw += vol
        weighted_strike_sum += strike * vol
        if mtm_hourly is not None:
            total_mtm_hourly_brl += mtm_hourly

        items.append({
            "id": c.id,
            "contract_name": c.contract_name,
            "contract_type": c.contract_type,
            "position": position,
            "subsystem": c.subsystem,
            "volume_mwmed": vol,
            "strike_price_brl_mwh": strike,
            "current_pld_brl_mwh": current_pld,
            "unit_margin_brl_mwh": round(unit_margin, 2) if unit_margin is not None else None,
            "mtm_hourly_brl": round(mtm_hourly, 2) if mtm_hourly is not None else None,
            "estimated_monthly_result_brl": round(monthly_exposure_brl, 2) if monthly_exposure_brl is not None else None,
            "counterparty": c.counterparty,
            "flexibility_pct": c.flexibility_pct,
            "status": ("sem_dado_de_PLD" if unit_margin is None else "ITM (Lucro vs Spot)" if unit_margin >= 0 else "OTM (Abaixo do Spot)"),
        })

    avg_strike = round(weighted_strike_sum / total_volume_mw, 2) if total_volume_mw > 0 else 0.0
    total_monthly_result_brl = round(total_mtm_hourly_brl * 720.0, 2)

    return {
        "status": "conectado" if latest_plds and items else "em_preparacao",
        "missing_reason": None if latest_plds and items else "A carteira real e/ou o PLD horário oficial ainda não estão disponíveis.",
        "contracts_count": len(items),
        "total_volume_mwmed": round(total_volume_mw, 2),
        "weighted_avg_strike_brl_mwh": avg_strike,
        "total_mtm_hourly_brl": round(total_mtm_hourly_brl, 2),
        "total_estimated_monthly_result_brl": total_monthly_result_brl,
        "contracts": items,
    }


def run_portfolio_stress_test(
    contracts: List[MarketPortfolioContract],
    latest_plds: Dict[str, float],
    pld_shock_pct: float = 0.0,
    curtailment_shock_pct: float = 0.0,
    ena_shock_pct: float = 0.0,
) -> Dict[str, Any]:
    """
    Executa matriz de testes de estresse sobre a carteira:
    1. Cenário Base Atual
    2. Cenário Seca Severa (PLD sobe +60%, ENA -40%, despacho térmico no teto)
    3. Cenário Canibalização Renovável (PLD cai -50% ao piso, Curtailment sobe +35%)
    4. Cenário Choque Personalizado (com os sliders de input do usuário)
    Calcula o Value at Risk (VaR 95% mensal) e Earnings at Risk (EaR).
    """
    def _evaluate(p_multiplier: float, curt_pct: float) -> Dict[str, Any]:
        tot_mtm_h = 0.0
        tot_vol = 0.0
        for c in contracts:
            sub = c.subsystem.upper()
            base_pld = latest_plds[sub]
            sim_pld = base_pld * p_multiplier
            vol = c.volume_mwmed
            strike = c.strike_price_brl_mwh
            c_type = c.contract_type.upper()

            # Se eólica ou solar e houver curtailment adicional, volume gerado cai
            effective_vol = vol
            if curt_pct > 0 and c_type in ("PPA_SOLAR", "PPA_WIND"):
                effective_vol = vol * (1.0 - (curt_pct / 100.0))

            is_seller = c_type in ("PPA_SOLAR", "PPA_WIND", "PPA_HYDRO", "ACL_VENDA", "CCEAR")
            if is_seller:
                margin = (strike * vol) - (sim_pld * (vol - effective_vol)) - (sim_pld * effective_vol)
                # simplificado: receita do strike - compra do déficit no spot
                h_res = (effective_vol * strike) - (max(0.0, vol - effective_vol) * sim_pld) - (sim_pld * vol * 0.0)
                tot_mtm_h += (strike - sim_pld) * effective_vol
            else:
                tot_mtm_h += (sim_pld - strike) * vol
            tot_vol += vol

        monthly = tot_mtm_h * 720.0
        return {"mtm_hourly_brl": round(tot_mtm_h, 2), "monthly_result_brl": round(monthly, 2)}

    required_subsystems = {c.subsystem.upper() for c in contracts}
    if not contracts or any(sub not in latest_plds for sub in required_subsystems):
        return {
            "status": "em_preparacao",
            "missing_reason": "Stress test requer contratos reais e PLD horário oficial para todos os submercados da carteira.",
            "scenarios": {},
            "risk_metrics": None,
        }

    base = _evaluate(1.0, 0.0)
    seca = _evaluate(1.60, 5.0)
    canibalizacao = _evaluate(0.50, 35.0)
    custom_mult = 1.0 + (pld_shock_pct / 100.0)
    custom = _evaluate(custom_mult, curtailment_shock_pct)

    # Estimativa de VaR 95% (perda máxima provável mensal entre os cenários adversos)
    results = [base["monthly_result_brl"], seca["monthly_result_brl"], canibalizacao["monthly_result_brl"], custom["monthly_result_brl"]]
    worst = min(results)
    var_95_monthly = max(0.0, base["monthly_result_brl"] - worst)
    ear_monthly = var_95_monthly * 0.85

    return {
        "status": "calculado",
        "parameters_applied": {
            "pld_shock_pct": pld_shock_pct,
            "curtailment_shock_pct": curtailment_shock_pct,
            "ena_shock_pct": ena_shock_pct,
        },
        "scenarios": {
            "base": {
                "name": "Cenário Base (PLD Atual e Despacho Normal)",
                "pld_variation_pct": 0.0,
                "curtailment_pct": 0.0,
                **base,
            },
            "seca_hidrologica": {
                "name": "Estresse Hídrico Severo (PLD +60%, ENA -40%)",
                "pld_variation_pct": 60.0,
                "curtailment_pct": 5.0,
                **seca,
            },
            "canibalizacao_solar": {
                "name": "Canibalização Renovável (PLD -50%, Curtailment +35%)",
                "pld_variation_pct": -50.0,
                "curtailment_pct": 35.0,
                **canibalizacao,
            },
            "cenario_customizado": {
                "name": "Choque Paramétrico Definido pelo Usuário",
                "pld_variation_pct": pld_shock_pct,
                "curtailment_pct": curtailment_shock_pct,
                **custom,
            },
        },
        "risk_metrics": {
            "value_at_risk_95_monthly_brl": round(var_95_monthly, 2),
            "earnings_at_risk_monthly_brl": round(ear_monthly, 2),
            "method": "pior resultado entre quatro cenários definidos; não é VaR estatístico de 95%",
            "interpretation": f"Perda mensal máxima entre os cenários simulados: R$ {var_95_monthly:,.2f}.",
        },
    }
