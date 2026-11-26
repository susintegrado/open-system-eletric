"""
Hermes Orchestrator - Complemento da avaliação de rampas (kit multi-critério do TCC)
Adiciona à avaliação já feita (POD/SR/FAR/CSI/FBIAS):
  1. Ramp Skill Score relativo à persistência: SS_ramp = 1 - E_modelo / E_persistência
     (E = NMAE ou RMSE restrito às horas em janelas de rampa - janela ±3h em torno
     de cada evento de rampa real)
  2. Correlação de Pearson entre amplitude de rampa prevista e observada
     (DeltaP_pred vs DeltaP_obs; rampas pareadas por início ±2h e mesma direção)
Define persistência como lag_1h do observado (fôrma do jogo do modelo base).
"""
from pathlib import Path
import json
import sys
import numpy as np
import pandas as pd

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUT = PROJECT_ROOT / "data" / "processed" / "era5_holdout_forecasts.parquet"

CAPACITY_MW = 20000.0
THRESHOLD = CAPACITY_MW * 0.10
JANELA_RAMPA_H = 3          # janela ao redor de cada evento p/ erro restrito
TOL_MATCH_H = 2             # match previsto-real


def detect_ramps(series: pd.Series, threshold_mw: float) -> list:
    s = series.sort_index()
    diff = s.diff()
    events, i, idx = [], 0, s.index
    while i < len(diff):
        v = diff.iloc[i]
        if abs(v) >= threshold_mw:
            d = "UP" if v > 0 else "DOWN"
            j, tot = i, 0.0
            while j < len(diff) and diff.iloc[j] * (1 if d == "UP" else -1) > 0:
                tot += diff.iloc[j]
                j += 1
            events.append({"start": idx[i], "end": idx[min(j - 1, len(idx) - 1)],
                           "ramp_mw": tot, "direction": d})
            i = j
        else:
            i += 1
    return events


def match_pairs(prev_ev, real_ev, tol_h=2):
    """Pareia eventos previstos x reais (início ±tol_h, mesma direção)."""
    pairs, used = [], set()
    for p in prev_ev:
        best = None
        for k, r in enumerate(real_ev):
            if k in used or p["direction"] != r["direction"]:
                continue
            d = abs((p["start"] - r["start"]).total_seconds() / 3600)
            if d <= tol_h and (best is None or d < best[0]):
                best = (d, k, r)
        if best:
            used.add(best[1])
            pairs.append((p, best[2]))
    return pairs


def main():
    o = pd.read_parquet(OUT)
    o["ts"] = pd.to_datetime(o["ts"])
    o = o.sort_values("ts").reset_index(drop=True)
    o["persist"] = o["observed_mw"].shift(1)   # persistência (lag 1h) REAL

    obs = o.set_index("ts")["observed_mw"]
    p50 = o.set_index("ts")["p50_mw"]
    pers = o.set_index("ts")["persist"]

    real_ev = detect_ramps(obs, THRESHOLD)
    prev_ev = detect_ramps(p50, THRESHOLD)
    print(f"Rampas: reais {len(real_ev)} | previstas {len(prev_ev)} | limiar {THRESHOLD:.0f} MW/h")

    # 1) Erro restrito às janelas de rampa (±3h em torno do início de cada evento real)
    mask_ramp = np.zeros(len(o), dtype=bool)
    for r in real_ev:
        m = (o["ts"] >= r["start"] - pd.Timedelta(hours=JANELA_RAMPA_H)) & \
            (o["ts"] <= r["start"] + pd.Timedelta(hours=JANELA_RAMPA_H))
        mask_ramp |= m.values
    n_ramp = int(mask_ramp.sum())

    y = o["observed_mw"].values
    yp = o["p50_mw"].values
    ypers = o["persist"].values
    e_model = np.abs(y[mask_ramp] - yp[mask_ramp])
    e_pers = np.abs(y[mask_ramp] - ypers[mask_ramp])
    nmae_model = np.nanmean(e_model) / CAPACITY_MW
    nmae_pers = np.nanmean(e_pers) / CAPACITY_MW
    ss_nmae = 1 - nmae_model / nmae_pers if nmae_pers > 0 else np.nan

    rmse_model = np.sqrt(np.nanmean((y[mask_ramp] - yp[mask_ramp]) ** 2))
    rmse_pers = np.sqrt(np.nanmean((y[mask_ramp] - ypers[mask_ramp]) ** 2))
    ss_rmse = 1 - rmse_model / rmse_pers if rmse_pers > 0 else np.nan

    print(f"\n=== Ramp Skill Score vs persistência (janela ±{JANELA_RAMPA_H}h das rampas, n={n_ramp} h) ===")
    print(f"  NMAE modelo     : {nmae_model:.4f} ({np.nanmean(e_model):.1f} MW)")
    print(f"  NMAE persistência: {nmae_pers:.4f} ({np.nanmean(e_pers):.1f} MW)")
    print(f"  SS_ramp (NMAE) = 1 - NMAE_m/NMAE_p : {ss_nmae:.3f}")
    print(f"  RMSE modelo / persistência         : {rmse_model:.1f} / {rmse_pers:.1f}")
    print(f"  SS_ramp (RMSE) = 1 - RMSE_m/RMSE_p : {ss_rmse:.3f}")

    # 2) Correlação de amplitude nas rampas pareadas
    pairs = match_pairs(prev_ev, real_ev, TOL_MATCH_H)
    if pairs:
        dp_prev = np.array([abs(p["ramp_mw"]) for p, r in pairs])
        dp_real = np.array([abs(r["ramp_mw"]) for p, r in pairs])
        corr = float(np.corrcoef(dp_prev, dp_real)[0, 1])
        bias = float(np.mean(dp_prev - dp_real))          # MW (+ = superestimou)
        relerr = float(np.mean((dp_prev - dp_real) / dp_real))  # erro relativo médio
        print(f"\n=== Amplitude das rampas pareadas (n={len(pairs)}) ===")
        print(f"  Corr(DeltaP_prev, DeltaP_obs): {corr:.3f}")
        print(f"  Viés de amplitude (prev-obs): {bias:+.1f} MW ({(bias/20000)*100:+.2f}% cap)")
        print(f"  Erro relativo médio |DeltaP|: {relerr:+.1%}")
        print(f"  Mediana |DeltaP| prevista/real: {np.median(dp_prev):.0f} / {np.median(dp_real):.0f} MW")
    else:
        corr = bias = relerr = np.nan
        print("\n(sem rampas pareadas)")

    res = {"threshold_mw": THRESHOLD, "janela_rampa_h": JANELA_RAMPA_H,
           "n_janelas_rampa_h": n_ramp, "n_rampas_reais": len(real_ev),
           "n_rampas_previstas": len(prev_ev), "n_pareadas": len(pairs),
           "ss_ramp_nmae": round(float(ss_nmae), 4), "ss_ramp_rmse": round(float(ss_rmse), 4),
           "nmae_modelo_norm": round(float(nmae_model), 4), "nmae_persistencia_norm": round(float(nmae_pers), 4),
           "mae_modelo_mw": round(float(np.nanmean(e_model)), 2),
           "mae_persistencia_mw": round(float(np.nanmean(e_pers)), 2),
           "rmse_modelo_mw": round(float(rmse_model), 2),
           "rmse_persistencia_mw": round(float(rmse_pers), 2),
           "corr_amplitude": round(float(corr), 4), "bias_amplitude_mw": round(float(bias), 1),
           "erro_rel_amplitude": round(float(relerr), 4)}
    (PROJECT_ROOT / "data" / "processed" / "era5_holdout_ramp_skill.json").write_text(
        json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nSalvo: era5_holdout_ramp_skill.json")


if __name__ == "__main__":
    main()
