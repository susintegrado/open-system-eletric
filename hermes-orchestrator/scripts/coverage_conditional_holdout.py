import sys
if hasattr(sys.stdout, 'reconfigure'): sys.stdout.reconfigure(encoding='utf-8')
"""
Hermes Orchestrator - Fase 2b: cobertura condicional das bandas conformais no holdout
Consome era5_holdout_forecasts.parquet (bandas bs: p10/p90 heteroscedÃ¡sticos) e condiciona
a cobertura por: mÃªs, perÃ­odo do dia, faixa da potÃªncia observada e prevista, vento,
e RAMPA vs NAO-RAMPA (direÃ§Ã£o incluÃ­da). Gera JSON resumo para o PROTOCOLO e o documento F.
"""
import json
from pathlib import Path
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUT = PROJECT_ROOT / "data" / "processed" / "era5_holdout_forecasts.parquet"
DATA = PROJECT_ROOT / "data" / "processed" / "dataset_treino_era5.parquet"
RESULT = PROJECT_ROOT / "data" / "processed" / "era5_conditional_coverage.json"
RAMP_EVENTS = PROJECT_ROOT / "data" / "processed" / "era5_holdout_ramp_events.csv"
CAPACITY_MW = 20000.0
ALVO = 0.80


def detect_ramps(series: pd.Series, threshold_mw: float) -> list:
    s = series.sort_index()
    diff = s.diff()
    events = []
    i = 0
    idx = s.index
    while i < len(diff):
        v = diff.iloc[i]
        if abs(v) >= threshold_mw:
            direction = "UP" if v > 0 else "DOWN"
            j = i
            total = 0.0
            while j < len(diff) and diff.iloc[j] * (1 if direction == "UP" else -1) > 0:
                total += diff.iloc[j]
                j += 1
            events.append({"start": idx[i], "end": idx[min(j - 1, len(idx) - 1)],
                           "ramp_mw": total, "direction": direction})
            i = j
        else:
            i += 1
    return events


def main():
    o = pd.read_parquet(OUT)
    o["ts"] = pd.to_datetime(o["ts"]).sort_values().reset_index(drop=True)
    o = o.sort_values("ts").reset_index(drop=True)
    y = o["observed_mw"].values.astype(float)
    p50 = o["p50_mw"].values.astype(float)
    lo = o["p10_conf_mw"].values.astype(float)
    hi = o["p90_conf_mw"].values.astype(float)
    inside = (y >= lo) & (y <= hi)
    n = len(o)
    print(f"== Holdout: n={n} | {o['ts'].min()} -> {o['ts'].max()} ==")
    cov = float(inside.mean())
    width = float(np.mean(hi - lo))
    print(f"GLOBAL cobertura={cov:.1%} largura={width:.1f} MWmed | alvo {ALVO:.0%}")

    # vento: mescla do dataset treino (mesmas features)
    df_full = pd.read_parquet(DATA)[["ts", "ws_hub", "ws_100m", "ghi_eol"]]
    df_full["ts"] = pd.to_datetime(df_full["ts"])
    o = o.merge(df_full, on="ts", how="left")

    groups = {}
    for mo in sorted(o["ts"].dt.month.unique()):
        mask = (o["ts"].dt.month == mo).values
        yr = int(o["ts"][mask].dt.year.mode().iloc[0])
        groups[f"mÃªs {mo:02d}-{str(yr)[-2:]}"] = mask
    groups["madrugada 00-05h"] = (o["ts"].dt.hour < 6).values
    groups["manhÃ£ 06-11h"] = ((o["ts"].dt.hour >= 6) & (o["ts"].dt.hour < 12)).values
    groups["tarde 12-17h"] = ((o["ts"].dt.hour >= 12) & (o["ts"].dt.hour < 18)).values
    groups["noite 18-23h"] = (o["ts"].dt.hour >= 18).values

    # faixas de potÃªncia observada (tercis)
    for qlo, qhi, nm in [(0, 1/3, "obs baixa"), (1/3, 2/3, "obs mÃ©dia"), (2/3, 1, "obs alta")]:
        q1, q2 = np.quantile(y, [qlo, qhi])
        groups[f"potÃªncia {nm} ({q1:.0f}-{q2:.0f} MW)"] = (y >= q1) & (y <= q2)

    # faixas da PREVISÃƒO (P50) â€” os slices que o modelo realmente emite
    for qlo, qhi, nm in [(0, 1/3, "previsÃ£o baixa"), (1/3, 2/3, "previsÃ£o mÃ©dia"), (2/3, 1, "previsÃ£o alta")]:
        q1, q2 = np.quantile(p50, [qlo, qhi])
        groups[f"P50 {nm} ({q1:.0f}-{q2:.0f} MW)"] = (p50 >= q1) & (p50 <= q2)

    w = o["ws_hub"].values
    nona = ~np.isnan(w)
    if nona.sum() > 0:
        for qlo, qhi, nm in [(0, 1/3, "vento baixo"), (1/3, 2/3, "vento mÃ©dio"), (2/3, 1, "vento alto")]:
            q1, q2 = np.quantile(w[o["ws_hub"].notna()], [qlo, qhi])
            groups[nm] = o["ws_hub"].notna().values & (w >= q1) & (w <= q2)

    # largura da banda (quartis)
    wdt = hi - lo
    for qa, qb, nm in [(0, 0.25, "banda estreita"), (0.25, 0.5, "banda tÃ­pica Q1-Q2"),
                        (0.5, 0.75, "banda larga Q2-Q3"), (0.75, 1, "banda muito larga")]:
        q1, q2 = np.quantile(wdt, [qa, qb])
        groups[nm] = (wdt >= q1) & (wdt <= q2)

    # RAMPA vs NAO-RAMPA + direÃ§Ã£o (limiar congelado 2000 MW/h na sÃ©rie observada)
    threshold = CAPACITY_MW * 0.10
    obs_s = pd.Series(y, index=o["ts"].values)
    events = detect_ramps(obs_s, threshold)
    in_ramp_up = np.zeros(n, dtype=bool)
    in_ramp_dn = np.zeros(n, dtype=bool)
    for ev in events:
        lo_t = ev["start"] - pd.Timedelta(hours=1)
        hi_t = ev["end"] + pd.Timedelta(hours=1)
        m = (o["ts"].values >= np.datetime64(lo_t)) & (o["ts"].values <= np.datetime64(hi_t))
        if ev["direction"] == "UP":
            in_ramp_up |= m
        else:
            in_ramp_dn |= m
    groups["RAMPAS (Î”Pâ‰¥2000 MW/h, Â±1h)"] = (in_ramp_up | in_ramp_dn)
    groups["nÃ£o-rampa"] = ~(in_ramp_up | in_ramp_dn)
    groups["rampa UP"] = in_ramp_up
    groups["rampa DOWN"] = in_ramp_dn

    rows = []
    for gname, mask in groups.items():
        nn = int(mask.sum())
        if nn == 0:
            continue
        rows.append({
            "grupo": gname, "n": nn, "cobertura": float(inside[mask].mean()),
            "largura": float(np.mean(hi[mask] - lo[mask])),
            "P50_medio": float(np.mean(p50[mask])),
        })
    tab = pd.DataFrame(rows).sort_values("|cobertura-0.80|" if False else "cobertura", ascending=False)
    tab["desvio_alvo"] = (tab["cobertura"] - ALVO).abs()
    tab = tab.sort_values("desvio_alvo", ascending=False).reset_index(drop=True)
    pd.set_option("display.width", 220)
    print("\n=== COBERTURA CONDICIONAL (bandas heteroscedÃ¡sticas; alvo 80%) ===")
    print(tab[["grupo", "n", "cobertura", "largura", "P50_medio", "desvio_alvo"]].to_string(index=False))

    fora = tab[tab["desvio_alvo"] > 0.05]
    print(f"\nGrupos fora de 75-85%: {len(fora)} | " +
          ", ".join(f"{r.grupo}={r.cobertura:.0%}" for r in fora.itertuples()))

    # largura relativa para contexto (P90-P10 normalizado pela capacidade)
    norm = np.mean(width) / CAPACITY_MW * 100

    res = {
        "holdout": {"n": n, "de": str(o["ts"].min()), "ate": str(o["ts"].max())},
        "alvo": ALVO,
        "global": {"cobertura": cov, "largura": width, "largura_pct_capacidade": norm,
                   "P50_MAE": float(np.mean(np.abs(y - p50)))},
        "grupos": tab.to_dict(orient="records"),
        "eventos_rampa": {"limiar_mw": threshold, "n_eventos": len(events),
                          "n_em_rampa": int((in_ramp_up | in_ramp_dn).sum())},
    }
    RESULT.write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nSalvo: {RESULT}")


if __name__ == "__main__":
    main()
