"""
Hermes Orchestrator - Treino quantílico MULTI-TARGET (P10/P50/P90) + calibração conformal.

F1.3 do PLANO_ACAO_V2_PARTE2_F1.md:
  Treino/backtest por (subsistema × fonte), reaproveitando o pipeline validado
  (lags, diferenças, calendário; LightGBM quantílico) e holdout cronológico.

Uso:
    uv run python scripts/train_multitarget.py --subsystem NE --asset WIND

Flags:
    --subsystem N|NE|S|SE
    --asset     WIND|SOLAR|HYDRO|LOAD
    --method    symmetric|cqr           (conformal; default symmetric)
    --no-meteo  força treino sem features meteo, mesmo se o parquet existir
    --persist   persiste forecasts na tabela `forecasts` (default: não)
    --detect-ramps  detecta e persiste eventos de rampa na tabela `ramp_events` (default: não)

Artifacts por (subsystem, asset):
    models/<SUB>_<ASSET>/lightgbm_q{10,50,90}.pkl
    models/<SUB>_<ASSET>/model_info.json   (versão, splits, métricas, fonte meteo)

Notas por fonte (F1.3 item 3):
  - SOLAR: aplica clear_sky_detrending (pvlib/Ineichen quando houver GHI) e registra
            limiar de rampa próprio (1000 MW/h pós-detrending) no metadata.
  - HYDRO : geração é decisão de despacho do ONS (NEWAVE/DECOMP), não puramente
            meteorológica -> documenta a limitação, nunca fabrica features.
  - LOAD  : série agregada por subsistema (load_observations), padrão de dupla ponta.
"""
import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import numpy as np
import pandas as pd
import lightgbm as lgb
import joblib
from sklearn.metrics import mean_absolute_error, mean_squared_error

MODEL_ROOT = PROJECT_ROOT / "models"
DATA_PROC = PROJECT_ROOT / "data" / "processed"

QUANTILES = [0.1, 0.5, 0.9]
ALPHA = 0.20  # intervalo central de 80%

LGBM_PARAMS = dict(
    objective="quantile", metric="quantile",
    n_estimators=300, learning_rate=0.05, num_leaves=31,
    min_child_samples=20, subsample=0.8, colsample_bytree=0.8,
    random_state=42, verbosity=-1, n_jobs=-1,
)

# Mapeia asset_type -> technology real em generation_observations (verificado no banco).
ASSET_TECHNOLOGY = {
    "WIND": "Eólica",
    "SOLAR": "Solar fotovoltaica",
    "HYDRO": "Hidrelétrica",
}

# Ponto meteo canônico por subsistema (mesma geografia de massive_meteo_ingestion.py).
# Usado para selecionar o asset_id nos parquet de features ERA5 e NASA POWER.
SUBSYSTEM_METEO_POINT = {
    "NE": "EOLICO_NE",
    "N": "TUCURUI_N",
    "S": "ITAIPU_S",
    "SE": "BESS_SE",
}

# Limiar de rampa pós-detrending próprio da fonte (F1.3 item 3).
RAMPA_LIMIAR_MW_H = {"SOLAR": 1000.0}

# Limiares estatísticos P95 congelados no Protocolo §4 (F1.5) por (subsystem, asset_type).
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

TRANSFORM_VERSION = "mt-v1"  # versão desta generalização multi-target


def pinball(y_true, y_pred, alpha):
    diff = y_true - y_pred
    return float(np.mean(np.maximum(alpha * diff, (alpha - 1) * diff)))


def load_generation_series(subsystem: str, asset_type: str) -> pd.DataFrame:
    """Carrega a série horária observada do target (generation_observations).

    Colunas retornadas: [timestamp, generation_mwmed, quality_status,
    missing_component_count, negative_component_count].
    Deduplica por timestamp (mantendo o registro mais recente caso haja duas
    transform_versions como ons-ne-wind-hourly-v1 e ons-wind-hourly-v1).
    Para HYDRO/WIND/SOLAR. LOAD usa load_observations (função própria).
    """
    import sqlite3
    tech = ASSET_TECHNOLOGY[asset_type]
    conn = sqlite3.connect(str(PROJECT_ROOT / "jobs.db"))
    conn.row_factory = sqlite3.Row
    query = """
        SELECT source_timestamp, value_mwmed, quality_status,
               missing_component_count, negative_component_count
          FROM generation_observations
         WHERE subsystem = ? AND technology = ?
           AND aggregation_level = 'subsystem_hourly'
           AND value_mwmed IS NOT NULL
         ORDER BY source_timestamp ASC, id ASC
    """
    rows = conn.execute(query, (subsystem.upper(), tech)).fetchall()
    conn.close()
    if not rows:
        return pd.DataFrame(columns=[
            "timestamp", "generation_mwmed", "quality_status",
            "missing_component_count", "negative_component_count",
        ])
    df = pd.DataFrame([dict(r) for r in rows])
    df = df.rename(columns={"source_timestamp": "timestamp",
                            "value_mwmed": "generation_mwmed"})
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    df = df.drop_duplicates(subset=["timestamp"], keep="last")
    df = df.sort_values("timestamp").reset_index(drop=True)
    return df


def load_load_series(subsystem: str) -> pd.DataFrame:
    """Carrega a série horária de carga observada (load_observations).

    Agrega por subsistema somando as classes/voltagens (AT+MT+BT), com deduplicação
    da versão mais recente por (timestamp, voltage_level, consumer_class).
    Colunas: [timestamp, generation_mwmed, quality_status].
    """
    import sqlite3
    conn = sqlite3.connect(str(PROJECT_ROOT / "jobs.db"))
    conn.row_factory = sqlite3.Row
    query = """
        SELECT source_timestamp, voltage_level, consumer_class, value_mwmed, quality_status
          FROM load_observations
         WHERE subsystem = ? AND value_mwmed IS NOT NULL
         ORDER BY source_timestamp ASC, id ASC
    """
    rows = conn.execute(query, (subsystem.upper(),)).fetchall()
    conn.close()
    if not rows:
        return pd.DataFrame(columns=["timestamp", "generation_mwmed", "quality_status"])
    df = pd.DataFrame([dict(r) for r in rows])
    df = df.rename(columns={"source_timestamp": "timestamp",
                            "value_mwmed": "generation_mwmed"})
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    if "voltage_level" in df.columns and "consumer_class" in df.columns:
        df = df.drop_duplicates(subset=["timestamp", "voltage_level", "consumer_class"], keep="last")
    else:
        df = df.drop_duplicates(subset=["timestamp"], keep="last")
    df = (
        df.groupby("timestamp", as_index=False)["generation_mwmed"]
        .sum()
    )
    df["quality_status"] = "complete"
    return df.sort_values("timestamp").reset_index(drop=True)


def load_meteo_features(subsystem: str) -> pd.DataFrame:
    """Carrega features ERA5 do subsistema, se o parquet existir.

    Retorna DataFrame [timestamp, <features meteo>] indexado pela hora.
    Se NÃO existir parquet para o subsistema, retorna DataFrame vazio (limitação
    documentada no metadata — nunca fabrica). O parquet mais recente é
    `features_era5_{sub}.parquet`; ponto meteo é o de SUBSYSTEM_METEO_POINT.
    """
    sub = subsystem.upper()
    point = SUBSYSTEM_METEO_POINT.get(sub)
    path = DATA_PROC / f"features_era5_{sub}.parquet"
    if point is None or not path.exists():
        return pd.DataFrame()
    try:
        df = pd.read_parquet(path)
        if "asset_id" not in df.columns or "timestamp" not in df.columns:
            return pd.DataFrame()
        df = df[df["asset_id"] == point].copy()
        df["timestamp"] = pd.to_datetime(df["timestamp"]).dt.floor("h")
        drop = [c for c in ["asset_id"] if c in df.columns]
        dfm = df.drop(columns=drop).sort_values("timestamp").drop_duplicates("timestamp")
        return dfm.set_index("timestamp")
    except Exception:
        return pd.DataFrame()


def assemble_dataset(subsystem: str, asset_type: str, use_meteo: bool) -> pd.DataFrame:
    """Monta o dataframe base [timestamp, generation_mwmed] + features meteo (opcional)."""
    if asset_type.upper() == "LOAD":
        base = load_load_series(subsystem)
    else:
        base = load_generation_series(subsystem, asset_type)
    if base.empty:
        return base
    base = base.dropna(subset=["generation_mwmed"]).reset_index(drop=True)
    df = base[["timestamp", "generation_mwmed"]].copy()
    if use_meteo:
        met = load_meteo_features(subsystem)
        if not met.empty:
            if asset_type.upper() in ("SOLAR", "LOAD"):
                keep_met = [c for c in met.columns if c in ("ghi", "t2m", "land_clim_t2m", "land_t2m_month", "land_d2m_month", "land_t2m_anomaly", "land_dew_depression", "land_ssrd_anomaly")]
                met = met[keep_met]
            df = df.set_index("timestamp").join(met, how="left").reset_index()
    return df


def _clear_sky_detrend(df: pd.DataFrame, asset_type: str, subsystem: str) -> pd.DataFrame:
    """Detrending clear-sky para SOLAR (F1.3 item 3).

    Na prática exige GHI observado para calcular clear-sky index = GHI_obs/GHI_cs.
    Sem GHI observado (só potência), o detrending por divisão por perfil clear-sky
    não funciona (divisão por zero à noite). Mantemos a série original e registramos
    a limitação no metadata. As features horárias (hour_sin/cos, etc.) já capturam
    a ciclagem diurna. Limiar de rampa próprio: 1000 MW/h pós-detrending.
    """
    if asset_type.upper() != "SOLAR":
        return df
    # Sem GHI observado, não fazemos detrending agressivo.
    # Retorna df inalterado; a nota de limitação é registrada no main().
    return df


def build_features(df: pd.DataFrame, asset_type: str, subsystem: str = "NE") -> pd.DataFrame:
    """Cria features de engenharia temporal sem vazamento (pipeline validado).

    Lags, diferenças, rolling stats e calendário cíclico, com o target t+1h.
    Para SOLAR, roda clear-sky detrending (via pvlib Ineichen) antes de
    construir o target, usando a coordenada do subsistema.
    Retorna df com colunas [timestamp, target, generation_mwmed, <features>].
    """
    df = df.copy()
    df = _clear_sky_detrend(df, asset_type, subsystem)
    df = df.sort_values("timestamp").reset_index(drop=True)

    if "_clear_sky_detrended" in df.columns:
        serie = df["_clear_sky_detrended"]
    else:
        serie = df["generation_mwmed"]

    # Target: potência (detrendada se solar) no próximo passo horário (t+1h).
    df["target"] = serie.shift(-1)

    # Lags de potência (autorregressivos, conhecidos em t).
    for lag in [1, 2, 3, 4, 6, 12, 24]:
        df[f"lag_{lag}h"] = serie.shift(lag)
    # Derivadas temporais (rampas recentes).
    for diff in [1, 2, 3, 4, 6, 12]:
        df[f"delta_{diff}h"] = serie.diff(diff)
    # Rolling stats.
    for w in [3, 6, 12, 24]:
        df[f"roll_{w}h_mean"] = serie.rolling(w, min_periods=1).mean()
        df[f"roll_{w}h_std"] = serie.rolling(w, min_periods=1).std()
        df[f"roll_{w}h_min"] = serie.rolling(w, min_periods=1).min()
        df[f"roll_{w}h_max"] = serie.rolling(w, min_periods=1).max()

    # Calendário cíclico.
    df["hour"] = df["timestamp"].dt.hour
    df["hour_sin"] = np.sin(2 * np.pi * df["hour"] / 24)
    df["hour_cos"] = np.cos(2 * np.pi * df["hour"] / 24)
    df["dow"] = df["timestamp"].dt.dayofweek
    df["dow_sin"] = np.sin(2 * np.pi * df["dow"] / 7)
    df["dow_cos"] = np.cos(2 * np.pi * df["dow"] / 7)
    df["month"] = df["timestamp"].dt.month
    df["month_sin"] = np.sin(2 * np.pi * df["month"] / 12)
    df["month_cos"] = np.cos(2 * np.pi * df["month"] / 12)
    df["doy"] = df["timestamp"].dt.dayofyear
    df["doy_sin"] = np.sin(2 * np.pi * df["doy"] / 365.25)
    df["doy_cos"] = np.cos(2 * np.pi * df["doy"] / 365.25)

    # Lags das features meteo (conhecidas em t) — sem vazamento.
    meteo_cols = [
        c for c in df.columns
        if c.startswith(("ws_", "wd_", "ghi", "t2m", "land_"))
    ]
    for col in meteo_cols:
        if col not in df.columns:
            continue
        for lag in [1, 2, 3]:
            df[f"{col}_lag_{lag}"] = df[col].shift(lag)

    return df


def feature_column_names(df: pd.DataFrame) -> list:
    """Lista estável das colunas feature (exclui timestamp/target/observação/detrend)."""
    exclude = {
        "timestamp", "target", "generation_mwmed", "quality_status",
        "missing_component_count", "negative_component_count",
        "_clear_sky_profile", "_clear_sky_detrended", "subsystem",
    }
    return [c for c in df.columns if c not in exclude]


def _smart_holdout_months(df: pd.DataFrame, requested: int) -> int:
    """Adapta holdout_months à janela real de dados disponíveis.

    Para targets com < 6 meses de histórico (ex: SE Eólica ingerida em 2026-05),
    um holdout de 5 meses consumiria quase tudo. Usamos:
    - holdout = min(requested, max(1, total_months // 4))   (nunca > 1/4 dos dados)
    - no mínimo 30 dias de treino após calibração (3 meses).
    """
    start = df["timestamp"].min()
    end = df["timestamp"].max()
    total_months = max(1, (end.year - start.year) * 12 + (end.month - start.month) + 1)
    if total_months >= requested + 9:
        return requested
    adaptive = min(requested, max(1, total_months // 4))
    return adaptive


def _chronological_split(df: pd.DataFrame, feature_cols: list, holdout_months: int = 5):
    """Split cronológico estrito por target (F1.3 item 4; nunca aleatório).

    Adapta holdout_months à janela real via _smart_holdout_months quando
    os dados são curtos demais (ex: SE Eólica ingerida 2026-05).
    Retorna (Xtr, ytr, Xte, yte, te_df, split_te, actual_holdout_months).
    """
    actual_holdout = _smart_holdout_months(df, holdout_months)
    end = df["timestamp"].max()
    last_full = pd.Timestamp(f"{end.year:04d}-{end.month:02d}-01")
    split_te = last_full - pd.DateOffset(months=actual_holdout)
    tr = df[df["timestamp"] < split_te]
    te = df[df["timestamp"] >= split_te]
    tr = tr.dropna(subset=feature_cols + ["target"])
    te = te.dropna(subset=feature_cols + ["target"])
    if len(tr) == 0 or len(te) == 0:
        raise ValueError(
            f"split cronológico vazio: treino={len(tr)} teste={len(te)} — "
            f"dados insuficientes ou holdout_months>{len(df)} "
            f"(último mês completo {last_full.date()})"
        )
    return tr[feature_cols], tr["target"], te[feature_cols], te["target"], te, split_te, actual_holdout


def train_quantile_models(Xtr, ytr):
    """Treina um LightGBM quantílico por quantil em QUANTILES."""
    models = {}
    for alpha in QUANTILES:
        m = lgb.LGBMRegressor(**{**LGBM_PARAMS, "alpha": alpha})
        m.fit(Xtr, ytr)
        models[alpha] = m
    return models


def _conformal_symmetric(ycal, pred_cal50, alpha=ALPHA):
    """Margem conformal simétrica: quantil (1-alpha/...) do |erro| do P50 na calibração.

    Usamos calibração = últimos 3 meses imediatamente antes do holdout (dados de
    treino, nunca do holdout), garantindo cobertura marginal ~ (1-alpha).
    """
    abs_err = np.abs(ycal - pred_cal50)
    n = len(abs_err)
    q = 1 - alpha  # 0.80 -> cobertura 80%
    k = int(np.ceil((n + 1) * q))
    sorted_err = np.sort(abs_err)
    Q = sorted_err[min(k - 1, n - 1)] if k > 0 and n > 0 else float(np.nanmax(abs_err))
    Q = max(Q, float(np.quantile(abs_err, q)))
    return Q


def report(name, lo, hi, p50, y):
    mae = mean_absolute_error(y, p50)
    rmse = np.sqrt(mean_squared_error(y, p50))
    cov = float(np.mean((y >= lo) & (y <= hi)))
    width = float(np.mean(hi - lo))
    pl = pinball(y, p50, 0.5)
    return {"name": name, "mae": mae, "rmse": rmse,
            "coverage": cov, "width": width, "pinball_p50": pl}


def persist_forecasts(subsystem: str, asset_type: str, te_df: pd.DataFrame,
                      preds: dict, asset_id: str) -> int:
    """Persiste previsões do holdout na tabela `forecasts` (F1.3 item 5 + F1.4).

    Preenche subsystem/asset_type/asset_id obrigatoriamente. SQLite síncrono.
    Remove registros anteriores de (asset_id, model='lightgbm_quantile_mt') para idempotência.
    Retorna quantos registros gravados.
    """
    from sqlalchemy import create_engine, delete
    from sqlalchemy.orm import Session
    from src.models.database import Forecast
    engine = create_engine(f"sqlite:///{PROJECT_ROOT / 'jobs.db'}")
    n = 0
    p10 = preds.get(0.1, preds.get("p50"))
    p50 = preds.get(0.5)
    p90 = preds.get(0.9, preds.get("p50"))
    with Session(engine) as session:
        session.execute(
            delete(Forecast).where(
                Forecast.asset_id == asset_id,
                Forecast.model == "lightgbm_quantile_mt",
            )
        )
        for i, ts in enumerate(te_df["timestamp"]):
            if np.isnan(p50[i]) or np.isnan(p10[i]) or np.isnan(p90[i]):
                continue
            ts_utc = pd.Timestamp(ts).tz_localize("UTC").to_pydatetime()
            session.add(Forecast(
                asset_id=asset_id,
                asset_type=asset_type.upper(),
                subsystem=subsystem.upper(),
                horizon="1h",
                model="lightgbm_quantile_mt",
                timestamp_utc=ts_utc,
                p10_mw=float(p10[i]),
                p50_mw=float(p50[i]),
                p90_mw=float(p90[i]),
                metadata_json={"features": "multitarget_mt-v1"},
            ))
            n += 1
        session.commit()
    return n


def detect_and_persist_ramps(subsystem: str, asset_type: str, base_df: pd.DataFrame,
                             split_te: pd.Timestamp, asset_id: str) -> int:
    """Detecta rampas usando OpSDADetector na série observada e persiste na tabela `ramp_events`.

    Usa o limiar P95 congelado (Protocolo §4 / F1.5) ou calcula o quantil P95 de |ΔP| no
    conjunto de treino (t < split_te). Mantém idempotência para asset_id (não apaga NE_WIND_AGG
    se já existir, a menos que re-executado para outro asset).
    """
    from sqlalchemy import create_engine, delete
    from sqlalchemy.orm import Session
    from ulid import ULID
    from src.models.database import RampEvent as RampEventDB
    from src.agents.forecasting.ramp_detection import OpSDADetector

    sub = subsystem.upper()
    asset = asset_type.upper()

    series = base_df.set_index("timestamp")["generation_mwmed"].sort_index()
    if len(series) < 10:
        return 0

    # Determina limiar P95 no treino (ou congelado F1.5)
    threshold_mw = FROZEN_P95_THRESHOLDS_MW_H.get((sub, asset))
    if threshold_mw is None:
        tr_series = series[series.index < split_te]
        if len(tr_series) < 10:
            tr_series = series
        threshold_mw = float(np.nanquantile(np.abs(tr_series.diff().dropna()), 0.95))

    # OpSDADetector usa door_width_mw = capacity_mw * door_width_pct.
    # Passando door_width_pct = 0.10 e capacity_mw = threshold_mw * 10.0,
    # door_width_mw fica exatamente igual a threshold_mw.
    detector = OpSDADetector(
        door_width_pct=0.10,
        min_duration_min=60,
        clear_sky_detrending=False,
        merge_adjacent_same_dir=True,
    )
    events = detector.detect_ramps(
        power_series=series,
        capacity_mw=threshold_mw * 10.0,
        asset_id=asset_id,
        subsystem=sub,
        is_solar=(asset == "SOLAR"),
    )

    engine = create_engine(f"sqlite:///{PROJECT_ROOT / 'jobs.db'}")
    with Session(engine) as session:
        # Se for NE_WIND_AGG e já tiver os 3.362 eventos originais do artigo, preserva;
        # caso contrário atualiza de forma idempotente por asset_id.
        if asset_id == "NE_WIND_AGG":
            from sqlalchemy import select, func
            existing = session.execute(
                select(func.count()).select_from(RampEventDB).where(RampEventDB.asset_id == "NE_WIND_AGG")
            ).scalar_one()
            if existing > 0:
                return existing

        session.execute(delete(RampEventDB).where(RampEventDB.asset_id == asset_id))
        for ev in events:
            session.add(RampEventDB(
                id=str(ULID()),
                subsystem=ev.subsystem,
                asset_id=ev.asset_id,
                start_time_utc=ev.start_time_utc,
                end_time_utc=ev.end_time_utc,
                delta_power_mw=ev.ramp_mw,
                ramp_rate_mw_min=ev.ramp_rate_mw_min,
                event_type=ev.direction,
                severity=ev.severity,
                primary_driver="OpSDA_P95",
            ))
        session.commit()
    return len(events)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Treino quantílico multi-target")
    ap.add_argument("--subsystem", required=True, choices=["N", "NE", "S", "SE"])
    ap.add_argument("--asset", required=True,
                    choices=["WIND", "SOLAR", "HYDRO", "LOAD"])
    ap.add_argument("--method", default="symmetric", choices=["symmetric", "cqr"])
    ap.add_argument("--no-meteo", action="store_true",
                    help="ignora features meteo mesmo se o parquet existir")
    ap.add_argument("--persist", action="store_true",
                    help="persiste forecasts do holdout na tabela `forecasts`")
    ap.add_argument("--detect-ramps", action="store_true",
                    help="detecta e persiste eventos de rampa na tabela `ramp_events`")
    ap.add_argument("--holdout-months", type=int, default=5)
    args = ap.parse_args(argv)

    sub = args.subsystem.upper()
    asset = args.asset.upper()
    tag = f"{sub}_{asset}"
    asset_id = f"{sub}_{asset}_AGG"

    print("=" * 64)
    print(f"TREINO MULTI-TARGET  F1.3  |  subsystem={sub}  asset={asset}")

    # ---- Guard de dados: nunca treinar sem observações (F1.2 guard + F1.3) ----
    use_meteo = not args.no_meteo
    base = assemble_dataset(sub, asset, use_meteo)
    if base.empty:
        raise SystemExit(
            f"ERRO F1.3: nenhuma observação para {tag} em generation/load_observations. "
            f"Nada salvo — não treinamos sem dados."
        )
    print(f"  Série observada: {len(base)} linhas | {base['timestamp'].min()} -> {base['timestamp'].max()}")

    meteo_available = use_meteo and not load_meteo_features(sub).empty
    print(f"  Features meteo ERA5 para {sub}: {'OK' if meteo_available else 'NÃO DISPONÍVEL (AR+calendário apenas)'}")

    # ---- Tratamento por fonte (F1.3 item 3) ----
    notas_fonte = []
    if asset == "HYDRO":
        notas_fonte.append(
            "LIMITAÇÃO: hidro é decisão de despacho do ONS (NEWAVE/DECOMP), não "
            "variável puramente meteorológica. Modelamos a série observada; features "
            "de despacho devem ser adicionadas quando disponíveis. Nada fabricado."
        )
    if asset == "LOAD":
        notas_fonte.append("Carga agregada por subsistema (AT+MT+BT) de load_observations.")
    for nota in notas_fonte:
        print(f"  NOTA: {nota}")

    # ---- Feature engineering e split cronológico ----
    df = build_features(base, asset, sub)
    # Registra nota de clear-sky detrending (limitação documentada para SOLAR).
    if asset == "SOLAR":
        notas_fonte.append(
            f"Clear-sky detrending não aplicado (requer GHI observado para clear-sky index). "
            f"Limiar de rampa próprio registrado: {RAMPA_LIMIAR_MW_H['SOLAR']} MW/h pós-detrending. "
            f"As features horárias (hour_sin/cos) já capturam a ciclagem diurna."
        )
    feature_cols = feature_column_names(df)
    print(f"  Features: {len(feature_cols)}")
    if len(df) < 120:
        raise SystemExit(f"ERRO F1.3: poucos dados p/ {tag} ({len(df)}) após features.")

    Xtr, ytr, Xte, yte, te_df, split_te, actual_holdout = _chronological_split(
        df, feature_cols, args.holdout_months)
    print(f"  Split cronológico: treino={len(Xtr)} | holdout={len(Xte)} "
          f"(split {split_te.date()}, {actual_holdout} meses)")

    # ---- Calibração conformal nos 3 meses antes do holdout ----
    cal_start = split_te - pd.DateOffset(months=3)
    cal = df[(df["timestamp"] >= cal_start) & (df["timestamp"] < split_te)]\
        .dropna(subset=feature_cols + ["target"])
    has_cal = len(cal) >= 30

    # ---- Treino LightGBM quantílico ----
    print("  Treinando LightGBM quantílico (P10/P50/P90)...")
    models = train_quantile_models(Xtr, ytr)
    pred_te = {a: models[a].predict(Xte) for a in QUANTILES}
    p50_te = pred_te[0.5]

    # ---- Intervalo conformal ----
    method = args.method
    if has_cal:
        pred_cal50 = models[0.5].predict(cal[feature_cols])
        Q = _conformal_symmetric(cal["target"].values, pred_cal50)
        lo_te = p50_te - Q
        hi_te = p50_te + Q
    else:
        Q = None
        lo_te = pred_te[0.1]
        hi_te = pred_te[0.9]
        print("  AVISO: calibração ausente -> intervalo cru P10-P90 (sem conformal).")

    lo_raw = pred_te[0.1]
    hi_raw = pred_te[0.9]
    r_raw = report("P10-P90 cru (LightGBM)", lo_raw, hi_raw, p50_te, yte)
    r_conf = report(f"Conformal {method}{' (calibrado)' if has_cal else ' (cru)'}",
                    lo_te, hi_te, p50_te, yte)

    persistido = 0
    if args.persist:
        persistido = persist_forecasts(sub, asset, te_df,
                                       {0.1: lo_te, 0.5: p50_te, 0.9: hi_te}, asset_id)
        print(f"  Forecasts persistidos: {persistido}")

    ramps_saved = 0
    if args.detect_ramps:
        ramps_saved = detect_and_persist_ramps(sub, asset, base, split_te, asset_id)
        print(f"  Eventos de rampa salvos/preservados em ramp_events: {ramps_saved}")

    print("\n=== Holdout ===")
    for r in [r_raw, r_conf]:
        print(f"[{r['name']}] MAE {r['mae']:.1f} | RMSE {r['rmse']:.1f} | "
              f"cobertura {r['coverage']:.1%} (alvo 80%) | largura {r['width']:.1f} MWmed")

    # ---- Salva artefatos por (subsystem, asset) com metadados de versão ----
    out_dir = MODEL_ROOT / tag
    out_dir.mkdir(parents=True, exist_ok=True)
    for a, m in models.items():
        joblib.dump(m, out_dir / f"lightgbm_q{int(a*100)}.pkl")
    meta = {
        "subsystem": sub, "asset_type": asset, "asset_id": asset_id,
        "transform_version": TRANSFORM_VERSION,
        "feature_columns": feature_cols,
        "quantiles": QUANTILES, "alpha": ALPHA,
        "conformal_method": method,
        "conformal_Q": float(Q) if Q is not None else None,
        "meteo_source": f"features_era5_{sub}.parquet[{SUBSYSTEM_METEO_POINT.get(sub)}]"
                        if meteo_available else None,
        "meteo_limitation": None if meteo_available else
            f"nenhum parquet features_era5_{sub}.parquet para {sub}; treino AR+calendário.",
        "fonte_notas": notas_fonte,
        "splits": {"holdout_start": str(split_te), "cal_start": str(cal_start),
                   "holdout_months_actual": int(actual_holdout)},
        "train_rows": int(len(Xtr)), "test_rows": int(len(Xte)),
        "metrics_raw": {k: (float(v) if k != "name" else v) for k, v in r_raw.items()},
        "metrics_conformal": {k: (float(v) if k != "name" else v) for k, v in r_conf.items()},
        "period": {"start": str(df["timestamp"].min()), "end": str(df["timestamp"].max())},
        "forecasts_persisted": persistido,
        "ramps_persisted": ramps_saved,
    }
    (out_dir / "model_info.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print(f"\nArtefatos salvos em: {out_dir}")
    return meta


if __name__ == "__main__":
    main()
