"""Bootstrap em blocos de 24h (seed 42, 1000 reamostras) para os ICs citados no manuscrito.

Complementa manuscript_audit_metrics.json com a chave "bootstrap":
  - ss_ramp_nmae_ci / ss_ramp_rmse_ci: SS_ramp reamostrando dias inteiros (24 h) com rampa
  - pearson_r_ci / deming_intercept_ci / deming_slope_ci: pares pareados, bloco = dia do evento real
  - contingency_ci: POD/FAR/CSI/FBIAS por reamostragem de dias (nível evento)
Executar com o Python do projeto (pandas/pyarrow): .venv/Scripts/python.exe
"""
from pathlib import Path
import json
import sys

import numpy as np
import pandas as pd

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parents[1]
CAP = 20000.0      # capacidade nominal (MW)
TH = 2000.0        # limiar de rampa (MW/h)
JW = 3             # janela ±3h em torno do início do evento real
TOL_MATCH_H = 2    # tolerância de pareamento (horas)
B = 1000           # reamostras bootstrap
SEED = 42

rng = np.random.default_rng(SEED)

fc = pd.read_parquet(ROOT / "data/processed/era5_holdout_forecasts.parquet")
fc["ts"] = pd.to_datetime(fc["ts"])
fc = fc.sort_values("ts").reset_index(drop=True)
fc["persist"] = fc["observed_mw"].shift(1)


def detect(series: pd.Series, thr: float) -> list:
    """Detector idêntico ao ramp_skill_score.py (segmentos de mesmo sinal)."""
    s = series.sort_index()
    diff = s.diff()
    events, i, idx = [], 0, s.index
    while i < len(diff):
        v = diff.iloc[i]
        if abs(v) >= thr:
            d = "UP" if v > 0 else "DOWN"
            j, tot = i, 0.0
            while j < len(diff) and diff.iloc[j] * (1 if d == "UP" else -1) > 0:
                tot += diff.iloc[j]
                j += 1
            events.append({"start": idx[i], "direction": d, "ramp_mw": tot})
            i = j
        else:
            i += 1
    return events


def match_pairs(prev_ev, real_ev, tol_h=TOL_MATCH_H):
    """Pareamento greedy nearest (±tol_h, mesma direção) — idêntico ao ramp_skill_score.py."""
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
            pairs.append((p, real_ev[best[1]]))
    return pairs


obs = fc.set_index("ts")["observed_mw"]
p50s = fc.set_index("ts")["p50_mw"]
real_ev = detect(obs, TH)
prev_ev = detect(p50s, TH)

mask = np.zeros(len(fc), dtype=bool)
for r in real_ev:
    m = (fc["ts"] >= r["start"] - pd.Timedelta(hours=JW)) & (
        fc["ts"] <= r["start"] + pd.Timedelta(hours=JW)
    )
    mask |= m.values

y = fc["observed_mw"].to_numpy()
yp = fc["p50_mw"].to_numpy()
ypers = fc["persist"].to_numpy()

# ---------- Blocos de 24h: mapa dia -> índices ----------
days = pd.to_datetime(fc["ts"]).dt.date.to_numpy()
uniq_days = np.array(sorted(set(days)))
day_idx = {d: np.where(days == d)[0] for d in uniq_days}
ramp_days = [d for d in uniq_days if mask[day_idx[d]].any()]
print(f"dias={len(uniq_days)} dias-com-rampa={len(ramp_days)} horas_em_rampa={int(mask.sum())}")

# ---------- 1. SS_ramp (NMAE e RMSE), reamostrando dias inteiros com rampa ----------
ss_n, ss_r = [], []
for _ in range(B):
    sel = rng.choice(ramp_days, size=len(ramp_days), replace=True)
    idx = np.concatenate([day_idx[d] for d in sel])
    em = np.abs(y[idx] - yp[idx])
    ep = np.abs(y[idx] - ypers[idx])
    nm_m, nm_p = np.nanmean(em) / CAP, np.nanmean(ep) / CAP
    rm_m = np.sqrt(np.nanmean((y[idx] - yp[idx]) ** 2))
    rr_p = np.sqrt(np.nanmean((y[idx] - ypers[idx]) ** 2))
    ss_n.append(1 - nm_m / nm_p)
    ss_r.append(1 - rm_m / rr_p)

ss_nmae_ci = [round(float(v), 4) for v in np.percentile(ss_n, [2.5, 97.5])]
ss_rmse_ci = [round(float(v), 4) for v in np.percentile(ss_r, [2.5, 97.5])]
print(f"SS_ramp NMAE CI: {ss_nmae_ci} (ponto 0.5971)")
print(f"SS_ramp RMSE CI: [{ss_rmse_ci[0]:.4f}, {ss_rmse_ci[1]:.4f}] (ponto 0.5596)")

# ---------- Pares (ΔP_prev, ΔP_obs), bloco = dia do evento real ----------
pair_rows = []
used = set()
for p in prev_ev:
    best = None
    for k, r in enumerate(real_ev):
        if k in used or p["direction"] != r["direction"]:
            continue
        d = abs((p["start"] - r["start"]).total_seconds() / 3600)
        if d <= TOL_MATCH_H and (best is None or d < best[0]):
            best = (d, k, r)
    if best:
        used.add(best[1])
        pair_rows.append({
            "day": pd.Timestamp(best[2]["start"]).date(),
            "dp_obs": float(best[2]["ramp_mw"]),
            "dp_prev": float(p["ramp_mw"]),
        })

pr = pd.DataFrame(pair_rows)
print(f"pares pareados: {len(pr)}")
# Mesma convenção do audit_manuscript_tables.py: amplitudes absolutas e sinal unificado
# (o audit usa abs() de ambos os lados; assinatura direcional é tratada à parte)
dp_prev = np.abs(pr["dp_prev"].to_numpy())
dp_obs = pr["dp_obs"].to_numpy()
r_point = float(np.corrcoef(dp_prev, dp_obs)[0, 1])


def deming_fit(x, yv):
    """Regressão Deming com delta=1 (erros de variância igual em x e y) — fórmula fechada
    idêntica a deming_regression() de audit_manuscript_tables.py."""
    mx, my = np.mean(x), np.mean(yv)
    sxx = np.var(x, ddof=1)
    syy = np.var(yv, ddof=1)
    sxy = np.cov(x, yv, ddof=1)[0, 1]
    delta = 1.0
    b = (syy - delta * sxx + np.sqrt((syy - delta * sxx) ** 2 + 4 * delta * sxy**2)) / (2 * sxy)
    a = np.mean(yv) - b * mx
    return a, b


pair_day_unique = np.array(sorted(pr["day"].unique()))
pair_day_idx = {d: np.where(pr["day"].to_numpy() == d)[0] for d in pair_day_unique}

# ---------- 2. Bootstrap de r de Pearson e Deming (blocos = dia do evento real) ----------
r_boot, a_boot, b_boot = [], [], []
for _ in range(B):
    days_sel = rng.choice(pair_day_unique, size=len(pair_day_unique), replace=True)
    idxs = np.concatenate([pair_day_idx[d] for d in days_sel])
    xp, yo = dp_prev[idxs], dp_obs[idxs]
    if np.std(xp) < 1e-9 or np.std(yo) < 1e-9:
        continue
    r_boot.append(float(np.corrcoef(xp, yo)[0, 1]))
    a_, b_ = deming_fit(xp, yo)
    a_boot.append(a_)
    b_boot.append(b_)

r_ci = [round(float(v), 4) for v in np.percentile(r_boot, [2.5, 97.5])]
dem_a_ci = [round(float(v), 2) for v in np.percentile(a_boot, [2.5, 97.5])]
dem_b_ci = [round(float(v), 4) for v in np.percentile(b_boot, [2.5, 97.5])]
dem_a_point, dem_b_point = deming_fit(dp_prev, dp_obs)
print(f"r IC: [{r_ci[0]:.4f}, {r_ci[1]:.4f}] (ponto {r_point:.4f})")
print(f"Deming intercepto IC: {dem_a_ci} (ponto {dem_a_point:.2f})")
print(f"Deming inclinação IC: {dem_b_ci} (ponto {dem_b_point:.4f})")

# ---------- 3. Contingência (POD/FAR/CSI/FBIAS) por reamostragem de dias ----------
# Nível evento: para cada dia sorteado, entram todos os eventos (reais e previstos) daquele dia.
ev = []
for e in real_ev:
    ev.append({"day": pd.Timestamp(e["start"]).date(), "kind": "real", "dir": e["direction"]})
for e in prev_ev:
    ev.append({"day": pd.Timestamp(e["start"]).date(), "kind": "prev", "dir": e["direction"]})
ev = pd.DataFrame(ev)
ev_days = sorted(ev["day"].unique())
real_by_day = ev[ev["kind"] == "real"].groupby("day").size().to_dict()
prev_by_day = ev[ev["kind"] == "prev"].groupby("day").size().to_dict()

# Índices de evento por dia (para recomputar TP/FP/FN exatos por bloco):
# uma reamostragem de dias traz consigo os eventos reais e previstos daquele dia;
# o pareamento é refeito por reamostra (idêntico a match_events do audit).
ev_real_idx = {}
for i, e in enumerate(real_ev):
    ev_real_idx.setdefault(pd.Timestamp(e["start"]).date(), []).append(e)
ev_prev_idx = {}
for e in prev_ev:
    ev_prev_idx.setdefault(pd.Timestamp(e["start"]).date(), []).append(e)
ev_prev_idx = ev_prev_idx

def match_events_bs(prev_ev, real_ev, tol_h=TOL_MATCH_H):
    """Pareamento greedy nearest — mesma regra de match_events de audit_manuscript_tables.py."""
    matched, tp = set(), 0
    for p in prev_ev:
        best = None
        for k, r in enumerate(real_ev):
            if k in matched or p["direction"] != r["direction"]:
                continue
            d = abs((p["start"] - r["start"]).total_seconds() / 3600)
            if d <= tol_h and (best is None or d < best[0]):
                best = (d, k, r)
        if best is not None:
            matched.add(best[1])
            tp += 1
    FP = len(prev_ev) - tp
    FN = len(real_ev) - tp
    pod = tp / (tp + FN) if (tp + FN) > 0 else 0.0
    far = FP / (tp + FP) if (tp + FP) > 0 else 0.0
    csi = tp / (tp + FP + FN) if (tp + FP + FN) > 0 else 0.0
    fb = (tp + FP) / (tp + FN) if (tp + FN) > 0 else 0.0
    return pod, far, csi, fb


ev_real_idx = {}
for e in real_ev:
    ev_real_idx.setdefault(pd.Timestamp(e["start"]).date(), []).append(e)
ev_prev_idx = {}
for e in prev_ev:
    ev_prev_idx.setdefault(pd.Timestamp(e["start"]).date(), []).append(e)

pod_b, far_b, csi_b, fbias_b = [], [], [], []
all_days = sorted(ev["day"].unique())
for _ in range(B):
    sel = rng.choice(all_days, size=len(all_days), replace=True)
    r_ev = [e for d in sel for e in ev_real_idx.get(d, [])]
    p_ev = [e for d in sel for e in ev_prev_idx.get(d, [])]
    if not r_ev or not p_ev:
        continue
    pod, far, csi, fb = match_events_bs(p_ev, r_ev)
    pod_b.append(pod); far_b.append(far); csi_b.append(csi); fbias_b.append(fb)

contingency_ci = {
    "POD": [round(float(v), 3) for v in np.percentile(pod_b, [2.5, 97.5])],
    "FAR": [round(float(v), 3) for v in np.percentile(far_b, [2.5, 97.5])],
    "CSI": [round(float(v), 3) for v in np.percentile(csi_b, [2.5, 97.5])],
    "FBIAS": [round(float(v), 3) for v in np.percentile(fbias_b, [2.5, 97.5])],
}
print(f"Contingência IC: {contingency_ci}")

# ---------- Salvar no JSON ----------
out_path = ROOT / "data/processed/manuscript_audit_metrics.json"
audit = json.load(open(out_path, encoding="utf-8"))
audit["bootstrap"] = {
    "method": "bootstrap em blocos de 24 h (reamostragem de dias inteiros)",
    "n_resamples": B,
    "seed": SEED,
    "ss_ramp_nmae_ci": ss_nmae_ci,
    "ss_ramp_rmse_ci": ss_rmse_ci,
    "pearson_r_ci": r_ci,
    "deming_intercept_ci": dem_a_ci,
    "deming_slope_ci": dem_b_ci,
    "contingency_ci": contingency_ci,
}
json.dump(audit, open(out_path, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
print(f"\nOK: bootstrap salvo em {out_path}")
