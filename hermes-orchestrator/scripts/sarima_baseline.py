"""Baseline SARIMA — previsão horária de geração eólica do Nordeste (holdout 2026-04-01..09-30).

Espelha EXATAMENTE o protocolo experimental do LightGBM (Seção 3 do artigo):

- Alvo P(t+1) (mesma definição do dataset: target == gen_ne.shift(-1)).
- Holdout cronológico idêntico: 2026-04-01 -> 2026-09-30 (4.391 passos).
- Em t usa SOMENTE observações até t (mesmo conjunto de informação da persistência e do LightGBM).
- Ajuste em janela móvel dos últimos 15 meses antes do holdout (2025-01-01 -> 2026-03-31).

Forecast 1-passo à frente SEM loop Python: as previsões ótimos 1-passo (E[y_t | histórico até t-1],
parâmetros fixos) são exatamente os erros de previsão do filtro de Kalman rodado UMA vez na série
concatenada treino+holdout — verificada a equivalência com o loop de append (off-by-one de índice),
tornando o cálculo O(n) em vez de O(n·h). Sem vazamento: parâmetros estimados só no treino.

Artefatos:
- scripts/sarima_baseline.py
- data/processed/sarima_holdout_forecasts.parquet
- data/processed/sarima_baseline_results.json
"""
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from statsmodels.tsa.statespace.sarimax import SARIMAX

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA = PROJECT_ROOT / "data" / "processed" / "dataset_treino_era5.parquet"
OUT_FCAST = PROJECT_ROOT / "data" / "processed" / "sarima_holdout_forecasts.parquet"
OUT_RESULTS = PROJECT_ROOT / "data" / "processed" / "sarima_baseline_results.json"

# Especificação SARIMA compacta com ciclo diário (período 24)
ORDER = (1, 0, 1)
SEASONAL_ORDER = (0, 1, 1, 24)
TREND = "c"
FIT_START = pd.Timestamp("2025-01-01")  # janela de ajuste: 15 meses completos


def main() -> int:
    t0 = time.time()
    df = pd.read_parquet(DATA).sort_values("ts").reset_index(drop=True)

    # splits dinâmicos idênticos aos do LightGBM
    HOLD, CAL = 5, 3
    end = df["ts"].max()
    last_full = pd.Timestamp(f"{end.year:04d}-{end.month:02d}-01")
    SPLIT_TE = last_full - pd.DateOffset(months=HOLD)
    SPLIT_CAL = SPLIT_TE - pd.DateOffset(months=CAL)

    s = df[["ts", "gen_ne"]].astype({"gen_ne": float})
    tr = s[(s["ts"] >= FIT_START) & (s["ts"] < SPLIT_TE)].reset_index(drop=True)
    te = s[s["ts"] >= SPLIT_TE].reset_index(drop=True)

    print(f"[sarima] Janela de ajuste: {tr['ts'].min()} -> {tr['ts'].max()} ({len(tr)} passos)")
    print(f"[sarima] Holdout: {te['ts'].min()} -> {te['ts'].max()} ({len(te)} passos)", flush=True)

    # ---- 1. Ajuste (parâmetros usados também no filtro do holdout) ----
    y_tr = tr["gen_ne"].values
    print(f"[sarima] Ajustando SARIMA{ORDER}x{SEASONAL_ORDER} em {len(y_tr)} obs...", flush=True)
    model = SARIMAX(
        y_tr,
        order=ORDER,
        seasonal_order=SEASONAL_ORDER,
        trend=TREND,
        enforce_stationarity=True,
        enforce_invertibility=True,
    )
    res = model.fit(disp=False, maxiter=100)
    print(f"[sarima] AIC={res.aic:.1f}", flush=True)

    # ---- 2. Filtro único na série concatenada (mesmos parâmetros) ----
    y_all = np.concatenate([y_tr, te["gen_ne"].values.astype(float)])
    full_mod = SARIMAX(
        y_all,
        order=ORDER,
        seasonal_order=SEASONAL_ORDER,
        trend=TREND,
        enforce_stationarity=True,
        enforce_invertibility=True,
    )
    params = pd.Series(res.params, index=res.param_names)
    full_res = full_mod.filter(params)

    # pred_1step[t] = E[y_t | histórico até t-1] = y_t - resid_t
    pred_1step = y_all - full_res.resid

    # fcast[i] = E[P(ts_i + 1h) | info até ts_i] = pred no índice n_tr + i + 1
    n_tr = len(y_tr)
    n_te = len(te)
    fcast = np.full(n_te, np.nan)
    fcast[:-1] = pred_1step[n_tr + 1 : n_tr + n_te]  # última posição não tem alvo no dataset

    # ---- 3. Avaliação no MESMO alvo do LightGBM: P(t+1) ----
    target_te = te["gen_ne"].shift(-1).values
    valid = ~np.isnan(target_te) & ~np.isnan(fcast)
    fcast_v, tgt_v = fcast[valid], target_te[valid]
    pers_v = te["gen_ne"].values[valid]

    def mae(a, b):
        return float(np.mean(np.abs(a - b)))

    def rmse(a, b):
        return float(np.sqrt(np.mean((a - b) ** 2)))

    mae_sar, rmse_sar = mae(fcast_v, tgt_v), rmse(fcast_v, tgt_v)
    mae_pers, rmse_pers = mae(pers_v, tgt_v), rmse(pers_v, tgt_v)

    red_mae = (1 - mae_sar / mae_pers) * 100
    red_rmse = (1 - rmse_sar / rmse_pers) * 100

    print()
    print("=" * 64)
    print("Baseline SARIMA — holdout 2026-04-01..09-30 (mesmo recorte do LightGBM)")
    print(f"n = {int(valid.sum())} passos aval.")
    print(f"  SARIMA        MAE = {mae_sar:9.2f} MWmed | RMSE = {rmse_sar:9.2f} MWmed")
    print(f"  Persistência  MAE = {mae_pers:9.2f} MWmed | RMSE = {rmse_pers:9.2f} MWmed")
    print(f"  Redução vs persistência: MAE {red_mae:+.1f}% | RMSE {red_rmse:+.1f}%")
    print(f"  LightGBM reportado MAE = 490,8 MWmed (referência; comparativo {mae_sar/490.8:.2f}x)")
    print("=" * 64)

    results = {
        "model": f"SARIMA{ORDER} seasonal{SEASONAL_ORDER} (janela 15m)",
        "fit_window": f"{tr['ts'].min()} a {tr['ts'].max()} ({len(tr)} obs)",
        "n_holdout": int(valid.sum()),
        "split_te": str(SPLIT_TE.date()),
        "mae_mwmed": mae_sar,
        "rmse_mwmed": rmse_sar,
        "persistence_mae_mwmed": mae_pers,
        "persistence_rmse_mwmed": rmse_pers,
        "reduction_vs_persistence_mae_pct": round(red_mae, 1),
        "reduction_vs_persistence_rmse_pct": round(red_rmse, 1),
        "lightgbm_q50_mae_mwmed_reported": 490.8,
        "sarima_vs_lightgbm_mae_ratio": round(mae_sar / 490.8, 2),
        "fit_seconds": round(time.time() - t0, 1),
        "aic": float(res.aic),
    }

    OUT_FCAST.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(
        {
            "ts": te["ts"].values[valid],
            "observed_next_mw": tgt_v,
            "persistence_mw": pers_v,
            "sarima_forecast_mw": fcast_v,
        }
    ).to_parquet(OUT_FCAST, index=False)
    OUT_RESULTS.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[sarima] salvo: {OUT_RESULTS.name} e {OUT_FCAST.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
