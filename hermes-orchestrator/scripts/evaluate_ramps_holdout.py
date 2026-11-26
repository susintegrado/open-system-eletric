"""
Hermes Orchestrator - Avaliação de RAMPAS no holdout (multi-fonte e multi-subsistema).
Reusa a convenção do projeto (OpSDADetector / zero-crossing com limiar congelado P95 do Protocolo §4
ou 2000 MW/h para o holdout ERA5 eólico original).

Uso:
  python scripts/evaluate_ramps_holdout.py                     # avalia era5_holdout_forecasts.parquet (padrão)
  python scripts/evaluate_ramps_holdout.py --subsystem NE --asset SOLAR
  python scripts/evaluate_ramps_holdout.py --all               # avalia todos os (subsystem, asset) persistidos
"""
import argparse
import json
import sqlite3
import sys
from pathlib import Path
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

OUT = PROJECT_ROOT / "data" / "processed" / "era5_holdout_forecasts.parquet"

CAPACITY_MW = 20000.0
METHOD = "zero-crossing"   # simplificação: rampa = variação horária acima do limiar

ASSET_TECHNOLOGY = {
    "WIND": "Eólica",
    "SOLAR": "Solar fotovoltaica",
    "HYDRO": "Hidrelétrica",
}

FROZEN_P95_THRESHOLDS_MW_H = {
    ("NE", "WIND"): 1750.5,
    ("NE", "SOLAR"): 3052.4,
    ("NE", "HYDRO"): 1215.3,
    ("S", "WIND"): 195.6,
    ("S", "SOLAR"): 1102.4,
    ("S", "HYDRO"): 2113.5,
    ("N", "WIND"): 90.2,
    ("N", "SOLAR"): 473.9,
    ("N", "HYDRO"): 2014.1,
    ("SE", "WIND"): 56.9,
    ("SE", "SOLAR"): 4286.1,
    ("SE", "HYDRO"): 3538.8,
}


def detect_ramps_zerocross(series: pd.Series, threshold_mw: float) -> list:
    """Detecta rampas por variação horária acima do limiar (convenção simples).
    Retorna eventos com start, end, ramp_mw, direction.
    threshold_mw = cap * door_pct (2.000 MW por hora -> 33 MW/min ≈ severidade warning+)."""
    s = series.sort_index()
    diff = s.diff()
    events = []
    i = 0
    idx = s.index
    while i < len(diff):
        v = diff.iloc[i]
        if abs(v) >= threshold_mw:
            direction = "UP" if v > 0 else "DOWN"
            # estende enquanto mesma direção
            j = i
            total = 0.0
            while j < len(diff) and diff.iloc[j] * (1 if direction == "UP" else -1) > 0:
                total += diff.iloc[j]
                j += 1
            events.append({
                "start": idx[i], "end": idx[min(j - 1, len(idx) - 1)],
                "ramp_mw": total, "direction": direction,
            })
            i = j
        else:
            i += 1
    return events


def match_metrics(prev: list, real: list, tolerance_h: int = 2):
    """POD/FAR/CSI/FBIAS — métricas de contingência publicadas (FBIAS = Nf/No = POD/SR).
    Rampa prevista bate se há rampa real na janela de ±tolerance_h do início e mesma
    direção. (Verificado contra literatura: sirvam de POD/SR/CSI; não é o 'ramp score'
    wavelet de Gallego, que é função de intensidade, não métrica de acerto.)"""
    TP = FP = FN = 0
    matched_real = set()
    matched_prev = set()
    for p in prev:
        for k, r in enumerate(real):
            if k in matched_real or p["direction"] != r["direction"]:
                continue
            if abs((p["start"] - r["start"]).total_seconds() / 3600) <= tolerance_h:
                TP += 1
                matched_real.add(k)
                matched_prev.add(id(p))
                break
    FP = len(prev) - len(matched_prev)
    FN = len(real) - TP
    POD = TP / (TP + FN) if (TP + FN) > 0 else 0.0
    FAR = FP / (TP + FP) if (TP + FP) > 0 else 0.0
    CSI = TP / (TP + FP + FN) if (TP + FP + FN) > 0 else 0.0
    FBIAS = (TP + FP) / (TP + FN) if (TP + FN) > 0 else 0.0
    SR = TP / (TP + FP) if (TP + FP) > 0 else 0.0
    return {"POD": POD, "FAR": FAR, "CSI": CSI, "FBIAS": FBIAS, "SR": SR,
            "TP": TP, "FP": FP, "FN": FN}


def evaluate_target_from_db(subsystem: str, asset_type: str, threshold_override: float = None) -> dict:
    """Avalia rampas no holdout de (subsystem, asset_type) usando previsões de `forecasts`
    e observações de `generation_observations` / `load_observations`."""
    sub = subsystem.upper()
    asset = asset_type.upper()
    asset_id = f"{sub}_{asset}_AGG"

    conn = sqlite3.connect(str((Path.home() / ".energetico" / "jobs.db") if (Path.home() / ".energetico" / "jobs.db").exists() else (PROJECT_ROOT / "jobs.db")))
    fcst_rows = conn.execute(
        """
        SELECT timestamp_utc, p10_mw, p50_mw, p90_mw
          FROM forecasts
         WHERE subsystem = ? AND asset_type = ? AND model = 'lightgbm_quantile_mt'
         ORDER BY timestamp_utc ASC
        """,
        (sub, asset),
    ).fetchall()

    if not fcst_rows:
        conn.close()
        return {"subsystem": sub, "asset_type": asset, "error": "nenhuma previsão em forecasts"}

    df_fcst = pd.DataFrame(fcst_rows, columns=["ts", "p10_mw", "p50_mw", "p90_mw"])
    df_fcst["ts"] = pd.to_datetime(df_fcst["ts"], utc=True).dt.tz_localize(None)
    df_fcst = df_fcst.drop_duplicates(subset=["ts"], keep="last").sort_values("ts")

    if asset == "LOAD":
        obs_rows = conn.execute(
            """
            SELECT source_timestamp, voltage_level, consumer_class, value_mwmed
              FROM load_observations
             WHERE subsystem = ? AND value_mwmed IS NOT NULL
             ORDER BY source_timestamp ASC, id ASC
            """,
            (sub,),
        ).fetchall()
        df_obs = pd.DataFrame(obs_rows, columns=["ts", "v", "c", "obs_mw"])
        df_obs["ts"] = pd.to_datetime(df_obs["ts"])
        df_obs = df_obs.drop_duplicates(subset=["ts", "v", "c"], keep="last")
        df_obs = df_obs.groupby("ts", as_index=False)["obs_mw"].sum()
    else:
        tech = ASSET_TECHNOLOGY[asset]
        obs_rows = conn.execute(
            """
            SELECT source_timestamp, value_mwmed
              FROM generation_observations
             WHERE subsystem = ? AND technology = ?
               AND aggregation_level = 'subsystem_hourly'
               AND value_mwmed IS NOT NULL
             ORDER BY source_timestamp ASC, id ASC
            """,
            (sub, tech),
        ).fetchall()
        df_obs = pd.DataFrame(obs_rows, columns=["ts", "obs_mw"])
        df_obs["ts"] = pd.to_datetime(df_obs["ts"])
        df_obs = df_obs.drop_duplicates(subset=["ts"], keep="last")
    conn.close()

    # Em train_multitarget.py, a linha no timestamp `t` prevê `target = serie.shift(-1)` (t+1h).
    # Logo, pareamos a previsão emitida em `t` com o target observado em `t+1h`.
    df_obs_sorted = df_obs.sort_values("ts").reset_index(drop=True)
    df_obs_sorted["target_obs"] = df_obs_sorted["obs_mw"].shift(-1)

    merged = pd.merge(df_fcst, df_obs_sorted[["ts", "target_obs"]], on="ts", how="inner").dropna()
    if merged.empty:
        return {"subsystem": sub, "asset_type": asset, "error": "sem interseção forecast x observação"}

    obs_series = merged.set_index("ts")["target_obs"]
    p50_series = merged.set_index("ts")["p50_mw"]

    if threshold_override is not None:
        threshold = float(threshold_override)
    elif (sub, asset) in FROZEN_P95_THRESHOLDS_MW_H:
        threshold = FROZEN_P95_THRESHOLDS_MW_H[(sub, asset)]
    else:
        # Calcula P95 no período anterior ao holdout
        split_ts = merged["ts"].min()
        tr_obs = df_obs_sorted[df_obs_sorted["ts"] < split_ts]["obs_mw"]
        threshold = float(np.nanquantile(np.abs(tr_obs.diff().dropna()), 0.95))

    real_ev = detect_ramps_zerocross(obs_series, threshold)
    prev_ev = detect_ramps_zerocross(p50_series, threshold)
    m = match_metrics(prev_ev, real_ev, tolerance_h=2)

    cov = float(np.mean((merged["target_obs"] >= merged["p10_mw"]) & (merged["target_obs"] <= merged["p90_mw"])))
    mae = float(np.mean(np.abs(merged["target_obs"] - merged["p50_mw"])))

    return {
        "subsystem": sub,
        "asset_type": asset,
        "asset_id": asset_id,
        "holdout_rows": int(len(merged)),
        "period_start": str(merged["ts"].min()),
        "period_end": str(merged["ts"].max()),
        "threshold_mw_h": round(threshold, 1),
        "real_events": len(real_ev),
        "prev_events": len(prev_ev),
        "mae_mw": round(mae, 2),
        "coverage_80": round(cov, 4),
        "metrics": m,
    }


def run_default_era5_holdout():
    """Comportamento original para era5_holdout_forecasts.parquet (NE WIND artigo)."""
    o = pd.read_parquet(OUT)
    o["ts"] = pd.to_datetime(o["ts"])
    o = o.sort_values("ts").reset_index(drop=True)
    print(f"Holdout: {len(o)} | {o['ts'].min()} -> {o['ts'].max()}")

    obs = o.set_index("ts")["observed_mw"]
    p50 = o.set_index("ts")["p50_mw"]

    threshold = CAPACITY_MW * 0.10  # 2.000 MW/h
    print(f"Limiar rampa: {threshold:.0f} MW/h (10% da capacidade de 20 GW)")

    real_ev = detect_ramps_zerocross(obs, threshold)
    prev_ev = detect_ramps_zerocross(p50, threshold)

    print(f"\nRampas REAIS detectadas no holdout: {len(real_ev)}")
    print(f"Rampas PREVISTAS (P50):           {len(prev_ev)}")
    if real_ev:
        mags = [abs(r["ramp_mw"]) for r in real_ev]
        print(f"  reais: min {min(mags):.0f} | mediana {np.median(mags):.0f} | max {max(mags):.0f} MW "
              f"| up {sum(1 for r in real_ev if r['direction']=='UP')} | down {sum(1 for r in real_ev if r['direction']=='DOWN')}")
    if prev_ev:
        mags = [abs(p["ramp_mw"]) for p in prev_ev]
        print(f"  prev: min {min(mags):.0f} | mediana {np.median(mags):.0f} | max {max(mags):.0f} MW")

    m = match_metrics(prev_ev, real_ev, tolerance_h=2)
    print(f"\n=== Detecção de rampas (tolerância ±2h) ===")
    for k in ["POD", "FAR", "CSI", "FBIAS"]:
        print(f"  {k}: {m[k]:.3f}")
    print(f"  TP={m['TP']} FP={m['FP']} FN={m['FN']}")

    TP, FP, FN = m["TP"], m["FP"], m["FN"]
    SR = m["SR"]
    FBIAS = m["FBIAS"]
    print(f"\n=== Métricas de rampa (contingência, literatura) ===")
    print(f"  POD   = TP/(TP+FN)      : {m['POD']:.3f}")
    print(f"  SR    = TP/(TP+FP)      : {SR:.3f}")
    print(f"  FAR   = FP/(TP+FP)      : {m['FAR']:.3f}")
    print(f"  CSI   = TP/(TP+FP+FN)   : {m['CSI']:.3f}")
    print(f"  FBIAS = Nf/No = POD/SR  : {FBIAS:.3f}")
    print(f"  TP={TP} FP={FP} FN={FN}")

    df_ev = pd.DataFrame([{**r, "real": True} for r in real_ev] +
                         [{**p, "real": False, "prev": True} for p in prev_ev])
    out_ev = PROJECT_ROOT / "data" / "processed" / "era5_holdout_ramp_events.csv"
    if not df_ev.empty:
        df_ev.to_csv(out_ev, index=False)
        print(f"\nEventos salvos: {out_ev}")

    summary = {"threshold_mw": threshold, "real_events": len(real_ev), "prev_events": len(prev_ev),
               "metrics": m,
               "note": "POD/SR/CSI/FBIAS são métricas de contingência padrão da literatura "
                       "(FBIAS = Nf/No = POD/SR). O 'ramp score' wavelet de Gallego é função "
                       "de intensidade, não métrica de acerto — não reportado como score."}
    (PROJECT_ROOT / "data" / "processed" / "era5_holdout_ramp_metrics.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Métricas salvas: era5_holdout_ramp_metrics.json")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Avaliação de rampas no holdout")
    ap.add_argument("--subsystem", choices=["N", "NE", "S", "SE"], help="Subsistema a avaliar")
    ap.add_argument("--asset", choices=["WIND", "SOLAR", "HYDRO", "LOAD"], help="Fonte/Ativo a avaliar")
    ap.add_argument("--threshold", type=float, default=None, help="Limiar customizado em MW/h")
    ap.add_argument("--all", action="store_true", help="Avalia todos os 4 subsistemas x 4 ativos")
    args = ap.parse_args(argv)

    if not args.all and not (args.subsystem and args.asset):
        run_default_era5_holdout()
        return

    targets = []
    if args.all:
        for s in ["NE", "SE", "S", "N"]:
            for a in ["WIND", "SOLAR", "HYDRO", "LOAD"]:
                targets.append((s, a))
    else:
        targets.append((args.subsystem, args.asset))

    results = []
    for sub, asset in targets:
        res = evaluate_target_from_db(sub, asset, args.threshold)
        results.append(res)
        if "error" in res:
            print(f"[{sub}_{asset}] {res['error']}")
        else:
            m = res["metrics"]
            print(
                f"[{sub}_{asset:5s}] n={res['holdout_rows']:4d} | limiar={res['threshold_mw_h']:7.1f} MW/h | "
                f"reais={res['real_events']:3d} prev={res['prev_events']:3d} | "
                f"POD={m['POD']:.3f} FAR={m['FAR']:.3f} CSI={m['CSI']:.3f} FBIAS={m['FBIAS']:.2f} "
                f"(TP={m['TP']} FP={m['FP']} FN={m['FN']})"
            )

    out_path = PROJECT_ROOT / "data" / "processed" / "multitarget_holdout_ramp_metrics.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nResumo multi-target salvo em: {out_path}")


if __name__ == "__main__":
    main()
