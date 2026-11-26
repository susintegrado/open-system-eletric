"""
Hermes Orchestrator - Simulation Scenarios Definitions (Fase 5)
Pre-configured stress scenarios for ONS-SIN grid events.
"""
from typing import Dict, Any, List

SCENARIOS: Dict[str, Dict[str, Any]] = {
    "SCENARIO_A": {
        "id": "SCENARIO_A",
        "name": 'A Queda do Pato no Nordeste',
        "subtitle": "Pico de Rampa Vespertina (Solar Drop + Duck Curve)",
        "subsystem": "NE",
        "duration_ticks": 60,  # 60 ticks representing 60 minutes
        "start_sim_time": "17:00",
        "end_sim_time": "18:00",
        "description": "Queda simultânea de 5.200 MW solares no fim da tarde combinada ao aumento rápido da demanda residencial no Nordeste. O sistema prevê a rampa com 45 min de antecedência e despacha BESS Registro + UHE Xingó.",
        "icon": "SunDim",
        "severity": "CRITICAL",
        "key_metrics": {
            "curtailment_mitigated_mwh": 340,
            "cost_saved_brl": 145000.00,
            "lead_time_min": 45,
            "frequency_nadir_hz": 59.82,
            "erac_triggered": False,
            "models": {
                "patchtst": {"ramp_score": 96.4, "loss_p50": 0.021, "dominant": True},
                "informer": {"ramp_score": 91.2, "loss_p50": 0.043, "dominant": False},
                "sarimax": {"ramp_score": 78.5, "loss_p50": 0.098, "dominant": False},
            }
        },
        "ticks": [
            {
                "tick": i,
                "time": f"17:{i:02d}",
                "solar_mw": max(200.0, 5400.0 - (i / 50.0) ** 1.8 * 5200.0) if i <= 50 else 200.0,
                "demand_mw": 11200.0 + (i / 60.0) * 1800.0,
                "hydro_mw": 4800.0 + (min(i, 45) / 45.0) * 1500.0 if i >= 15 else 4800.0,
                "bess_mw": 200.0 if 20 <= i <= 55 else 0.0,
                "frequency_hz": round(60.00 - (0.18 * (i / 40.0) if 10 <= i <= 40 else 0.18 * max(0, 1 - (i - 40) / 20.0)), 2),
                "erac_margin_hz": round(round(60.00 - (0.18 * (i / 40.0) if 10 <= i <= 40 else 0.18 * max(0, 1 - (i - 40) / 20.0)), 2) - 59.00, 2),
                "active_alert": "RAMP_DOWN_SOLAR_NE" if i >= 15 else None,
                "agent_logs": [
                    {"time": f"17:{i:02d}", "agent": "NowcastingAgent", "message": "Previsão detecta início de rampa solar vespertina (-104 MW/min)"} if i == 15 else None,
                    {"time": f"17:{i:02d}", "agent": "DispatchRecommender", "message": "RECOMENDAÇÃO: Despachar BESS Registro (200 MW) + UHE Xingó (+1.500 MW)"} if i == 20 else None,
                    {"time": f"17:{i:02d}", "agent": "GridSafetyAgent", "message": "Verificação N-1 OK: Carga suplementar absorvida com margem de segurança de 8.4%"} if i == 35 else None,
                    {"time": f"17:{i:02d}", "agent": "CMOOptimizer", "message": "Despacho térmico fora da ordem de mérito evitado (Economia: R$ 145.000,00)"} if i == 50 else None,
                ]
            }
            for i in range(61)
        ]
    },
    "SCENARIO_B": {
        "id": "SCENARIO_B",
        "name": "Oclusão Abrupta por Frente Convectiva",
        "subtitle": "Nowcasting 0–30 min (Nuvem em Bom Jesus da Lapa)",
        "subsystem": "NE",
        "duration_ticks": 45,
        "start_sim_time": "13:15",
        "end_sim_time": "14:00",
        "description": "Uma linha de instabilidade nebulosa repentina detectada por câmeras de céu/satélite encobrindo o pólo solar de Bom Jesus da Lapa. Queda de 1.800 MW em apenas 15 minutos.",
        "icon": "CloudRain",
        "severity": "CRITICAL",
        "key_metrics": {
            "curtailment_mitigated_mwh": 180,
            "cost_saved_brl": 98000.00,
            "lead_time_min": 12,
            "frequency_nadir_hz": 59.68,
            "erac_triggered": False,
            "models": {
                "nowcast_cnn_lgbm": {"ramp_score": 98.1, "loss_p50": 0.015, "dominant": True},
                "patchtst": {"ramp_score": 88.5, "loss_p50": 0.056, "dominant": False},
                "sarimax": {"ramp_score": 62.0, "loss_p50": 0.142, "dominant": False},
            }
        },
        "ticks": [
            {
                "tick": i,
                "time": f"13:{15+i:02d}" if 15+i < 60 else f"14:{15+i-60:02d}",
                "solar_mw": max(400.0, 2600.0 - (i / 15.0) * 1800.0) if 5 <= i <= 20 else (400.0 + (i-20)*30.0 if i > 20 else 2600.0),
                "demand_mw": 12800.0,
                "hydro_mw": 5100.0 + (min(i, 25) / 25.0) * 1650.0 if i >= 8 else 5100.0,
                "bess_mw": 150.0 if 6 <= i <= 30 else 0.0,
                "frequency_hz": round(60.00 - (0.32 * (i / 15.0) if 5 <= i <= 20 else 0.32 * max(0, 1 - (i - 20) / 15.0)), 2),
                "erac_margin_hz": round(round(60.00 - (0.32 * (i / 15.0) if 5 <= i <= 20 else 0.32 * max(0, 1 - (i - 20) / 15.0)), 2) - 59.00, 2),
                "active_alert": "CONVECTIVE_CLOUD_SUDDEN_DROP" if i >= 6 else None,
                "agent_logs": [
                    {"time": f"13:{15+i:02d}", "agent": "ClimateVectorAgent", "message": "Sky Imagers / Satélite detectam aproximação de nuvem Cumulonimbus a 15 km de Bom Jesus da Lapa"} if i == 4 else None,
                    {"time": f"13:{15+i:02d}", "agent": "NowcastingAgent", "message": "NOWCAST ALERTA: Queda severa de 1.800 MW prevista para os próximos 12 min"} if i == 6 else None,
                    {"time": f"13:{15+i:02d}", "agent": "DispatchRecommender", "message": "Disparo imediato BESS Registro (150 MW em <2s) + Subida de rampa hidráulica"} if i == 8 else None,
                    {"time": f"13:{15+i:02d}", "agent": "GridSafetyAgent", "message": "Frequência contida em 59.68 Hz. Desvio estabilizado sem contingência de carga"} if i == 20 else None,
                ]
            }
            for i in range(46)
        ]
    },
    "SCENARIO_C": {
        "id": "SCENARIO_C",
        "name": "Desligamento de Tronco 500 kV / Bipolo HVDC",
        "subtitle": "Teste de Contingência N-1 e Atuação ECE / ERAC",
        "subsystem": "SE_CO",
        "duration_ticks": 40,
        "start_sim_time": "10:45",
        "end_sim_time": "11:25",
        "description": "Perda repentina do Bipolo HVDC Xingu-Rio (3.000 MW de escoamento N->SE). Demonstra o barômetro de frequência despencando, margem do ERAC e atuação do ECE em 48ms.",
        "icon": "ZapOff",
        "severity": "CRITICAL",
        "key_metrics": {
            "curtailment_mitigated_mwh": 850,
            "cost_saved_brl": 320000.00,
            "lead_time_min": 0,  # Evento instantâneo de contingência
            "frequency_nadir_hz": 59.15,
            "erac_triggered": False,  # ECE evitou disparo do Estágio 1 (59.00 Hz)
            "models": {
                "pypsa_n1_optimizer": {"ramp_score": 99.2, "loss_p50": 0.008, "dominant": True},
                "patchtst": {"ramp_score": 94.0, "loss_p50": 0.031, "dominant": False},
                "sarimax": {"ramp_score": 55.0, "loss_p50": 0.180, "dominant": False},
            }
        },
        "ticks": [
            {
                "tick": i,
                "time": f"10:{45+i:02d}" if 45+i < 60 else f"11:{45+i-60:02d}",
                "solar_mw": 4500.0,
                "demand_mw": 38500.0,
                "hydro_mw": 18200.0 + (min(i, 20) / 20.0) * 3000.0 if i >= 3 else 18200.0,
                "bess_mw": 200.0 if 2 <= i <= 35 else 0.0,
                "frequency_hz": round(60.00 - (0.85 * (1 / (1 + 2**(-(i-3)))) if i >= 2 else 0.0) + (0.65 * (i-10)/25.0 if i > 10 else 0.0), 2),
                "erac_margin_hz": round(round(60.00 - (0.85 * (1 / (1 + 2**(-(i-3)))) if i >= 2 else 0.0) + (0.65 * (i-10)/25.0 if i > 10 else 0.0), 2) - 59.00, 2),
                "active_alert": "HVDC_BIPOLE_TRIP_CRITICAL" if i >= 2 else None,
                "agent_logs": [
                    {"time": f"10:{45+i:02d}", "agent": "GridSafetyAgent", "message": "CRÍTICO: Trip do Bipolo 800kV HVDC Xingu-Rio! Perda instantânea de 3.000 MW em t+0"} if i == 2 else None,
                    {"time": f"10:{45+i:02d}", "agent": "SentinelGuard", "message": "Atuação do ECE (Esquema de Controle de Emergência) e SEP em 48ms!"} if i == 3 else None,
                    {"time": f"10:{45+i:02d}", "agent": "DispatchRecommender", "message": "Injeção máxima de BESS + Giro rápido UHE Itaipu / Furnas"} if i == 5 else None,
                    {"time": f"10:{45+i:02d}", "agent": "GridSafetyAgent", "message": "Nadir de Frequência em 59.15 Hz (Acima do limite ERAC 59.00 Hz). Nenhuma carga cortada!"} if i == 12 else None,
                ]
            }
            for i in range(41)
        ]
    }
}
