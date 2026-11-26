"""
Pipeline de Treinamento - MVP Científico (Fase 2)
Treina modelos reais sobre os 15.312 registros horários de geração eólica NE (jan/2025–set/2026)
"""
import json
from pathlib import Path
from datetime import datetime, timedelta
from typing import Dict, Any, List, Tuple, Optional

import numpy as np
import pandas as pd
import lightgbm as lgb
from sklearn.metrics import mean_absolute_error, mean_squared_error
import joblib

from src.agents.preprocessing.ons_ramp_data import aggregate_ne_wind_generation
from src.database import get_session
from src.models.database import Base, Forecast, RampEvent, GenerationObservation
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker

# Config
MODEL_DIR = Path("models")
MODEL_DIR.mkdir(exist_ok=True)

DATASET_KEY = "ons:geracao-usina-2"
TARGET_SUBSYSTEM = "NE"
TARGET_TECHNOLOGY = "Eólica"
EXCLUDED_MODALITY = "pequenas usinas (tipo iii)"  # Tipo III = previsões, não observadas

# Split temporal: 80% treino (jan/2025–mai/2026), 20% holdout (mai–set/2026)
SPLIT_DATE = pd.Timestamp("2026-05-01 00:00:00")  # Início do holdout

# Hiperparâmetros LightGBM Quantílico
LGBM_PARAMS = {
    "objective": "quantile",
    "metric": "quantile",
    "n_estimators": 500,
    "learning_rate": 0.05,
    "num_leaves": 31,
    "max_depth": -1,
    "min_child_samples": 20,
    "subsample": 0.8,
    "colsample_bytree": 0.8,
    "random_state": 42,
    "verbosity": -1,
    "n_jobs": -1,
}

QUANTILES = [0.1, 0.5, 0.9]  # P10, P50, P90


def load_observations() -> pd.DataFrame:
    """Carrega a série agregada de geração eólica NE do banco (síncrono)."""
    import sqlite3
    
    conn = sqlite3.connect("./jobs.db")
    conn.row_factory = sqlite3.Row
    
    query = """
        SELECT 
            go.source_timestamp,
            go.value_mwmed,
            go.quality_status,
            go.missing_component_count,
            go.negative_component_count,
            dsf.source_filename
        FROM generation_observations go
        LEFT JOIN data_source_files dsf ON go.source_file_id = dsf.id
        WHERE go.subsystem = 'NE'
          AND go.technology = 'Eólica'
          AND go.aggregation_level = 'subsystem_hourly'
          AND go.transform_version = 'ons-ne-wind-hourly-v1'
        ORDER BY go.source_timestamp ASC
    """
    
    rows = conn.execute(query).fetchall()
    conn.close()
    
    if not rows:
        return pd.DataFrame()
    
    df = pd.DataFrame([{
        "timestamp": row["source_timestamp"],
        "generation_mwmed": row["value_mwmed"],
        "quality_status": row["quality_status"],
        "missing_component_count": row["missing_component_count"],
        "negative_component_count": row["negative_component_count"],
        "source_filename": row["source_filename"],
    } for row in rows])
    
    # Convert timestamp to datetime
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    return df


def build_features(df: pd.DataFrame) -> pd.DataFrame:
    """Cria features de engenharia temporal sem vazamento."""
    df = df.copy()
    df = df.sort_values("timestamp").reset_index(drop=True)
    
    # Remove linhas com target nulo (incompletas)
    df = df.dropna(subset=["generation_mwmed"]).reset_index(drop=True)
    
    if len(df) == 0:
        return df
    
    # Target: geração no próximo passo horário (t+1h)
    df["target"] = df["generation_mwmed"].shift(-1)
    
    # Lags de potência
    for lag in [1, 2, 3, 4, 6, 12, 24]:
        df[f"lag_{lag}h"] = df["generation_mwmed"].shift(lag)
    
    # Derivadas temporais (rampas recentes)
    for diff in [1, 2, 3, 4, 6, 12]:
        df[f"delta_{diff}h"] = df["generation_mwmed"].diff(diff)
    
    # Rolling stats (janelas de 3h, 6h, 12h, 24h)
    for window in [3, 6, 12, 24]:
        df[f"roll_{window}h_mean"] = df["generation_mwmed"].rolling(window, min_periods=1).mean()
        df[f"roll_{window}h_std"] = df["generation_mwmed"].rolling(window, min_periods=1).std()
        df[f"roll_{window}h_min"] = df["generation_mwmed"].rolling(window, min_periods=1).min()
        df[f"roll_{window}h_max"] = df["generation_mwmed"].rolling(window, min_periods=1).max()
    
    # Atributos temporais cíclicos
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
    
    # Flags de qualidade
    df["is_incomplete"] = (df["quality_status"] == "incomplete").astype(int)
    df["has_negative_components"] = (df["negative_component_count"] > 0).astype(int)
    df["missing_component_count"] = df["missing_component_count"].fillna(0).astype(int)
    df["negative_component_count"] = df["negative_component_count"].fillna(0).astype(int)
    
    # Remove última linha (target NaN) e linhas com features NaN
    feature_cols = [c for c in df.columns if c not in ["timestamp", "target", "generation_mwmed", "quality_status", "source_filename"]]
    df = df.dropna(subset=["target"] + feature_cols).reset_index(drop=True)
    
    return df


def temporal_split(df: pd.DataFrame, split_date: pd.Timestamp) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Split temporal estrito sem vazamento."""
    train = df[df["timestamp"] < split_date].copy()
    test = df[df["timestamp"] >= split_date].copy()
    return train, test


def pinball_loss(y_true: np.ndarray, y_pred: np.ndarray, alpha: float) -> float:
    """Pinball loss para quantil alpha."""
    diff = y_true - y_pred
    return np.mean(np.maximum(alpha * diff, (alpha - 1) * diff))


def train_quantile_models(X_train: np.ndarray, y_train: np.ndarray, quantiles: List[float]) -> Dict[float, lgb.Booster]:
    """Treina um modelo LightGBM por quantil."""
    models = {}
    for alpha in quantiles:
        print(f"  Treinando quantil P{int(alpha*100)}...")
        params = {**LGBM_PARAMS, "alpha": alpha}
        model = lgb.LGBMRegressor(**params)
        model.fit(X_train, y_train)
        models[alpha] = model
    return models


def predict_quantiles(models: Dict[float, lgb.Booster], X: np.ndarray, quantiles: List[float]) -> np.ndarray:
    """Prediz todos os quantis."""
    preds = np.zeros((len(X), len(quantiles)))
    for i, alpha in enumerate(quantiles):
        preds[:, i] = models[alpha].predict(X)
    return preds


def persistence_baseline(X_test: np.ndarray, y_test: np.ndarray) -> Dict[str, float]:
    """Baseline de persistência: P(t+1) = P(t)."""
    # O último lag disponível (lag_1h) é P(t)
    # Precisamos do último valor conhecido antes de cada previsão
    # Como feature, lag_1h é a coluna 0 (se mantivermos ordem)
    pass  # Implementado abaixo


async def run_training_pipeline():
    """Pipeline completo de treinamento e avaliação."""
    print("=" * 60)
    print("PIPELINE DE TREINAMENTO - MVP CIENTÍFICO (FASE 2)")
    print("=" * 60)
    
    # 1. Carrega dados reais do banco
    print("\n1. Carregando observações do banco...")
    df_raw = load_observations()
    print(f"   Registros brutos: {len(df_raw)}")
    print(f"   Período: {df_raw['timestamp'].min()} a {df_raw['timestamp'].max()}")
    print(f"   Valores nulos no target: {df_raw['generation_mwmed'].isna().sum()}")
    print(f"   Incompletos: {(df_raw['quality_status'] == 'incomplete').sum()}")
    
    # 2. Feature engineering
    print("\n2. Engenharia de features...")
    df_feat = build_features(df_raw)
    print(f"   Registros após feature engineering: {len(df_feat)}")
    print(f"   Features: {[c for c in df_feat.columns if c not in ['timestamp', 'target', 'generation_mwmed']]}")
    
    # 3. Split temporal
    print("\n3. Split temporal (80/20 cronológico)...")
    train_df, test_df = temporal_split(df_feat, SPLIT_DATE)
    print(f"   Treino: {len(train_df)} ({train_df['timestamp'].min()} a {train_df['timestamp'].max()})")
    print(f"   Teste:  {len(test_df)} ({test_df['timestamp'].min()} a {test_df['timestamp'].max()})")
    
    # 4. Prepara matrizes
    feature_cols = [c for c in df_feat.columns if c not in ["timestamp", "target", "generation_mwmed", "quality_status", "source_filename"]]
    X_train = train_df[feature_cols].values
    y_train = train_df["target"].values
    X_test = test_df[feature_cols].values
    y_test = test_df["target"].values
    timestamps_test = test_df["timestamp"].values
    
    print(f"\n4. Matrizes: X_train={X_train.shape}, X_test={X_test.shape}")
    
    # 5. Baseline: Persistência (P(t+1) = P(t))
    print("\n5. Baseline: Persistência...")
    # P(t+1) = P(t) → usa lag_1h como previsão
    y_pred_persist = test_df["lag_1h"].values
    mask_valid = ~np.isnan(y_pred_persist) & ~np.isnan(y_test)
    y_test_valid = y_test[mask_valid]
    y_pred_persist_valid = y_pred_persist[mask_valid]
    
    mae_persist = mean_absolute_error(y_test_valid, y_pred_persist_valid)
    rmse_persist = np.sqrt(mean_squared_error(y_test_valid, y_pred_persist_valid))
    print(f"   MAE:  {mae_persist:.3f} MWmed")
    print(f"   RMSE: {rmse_persist:.3f} MWmed")
    
    # 6. Treino LightGBM Quantílico
    print("\n6. Treinando LightGBM Quantílico (P10, P50, P90)...")
    models = train_quantile_models(X_train, y_train, QUANTILES)
    
    # 7. Predição no teste
    print("\n7. Avaliação no conjunto de teste...")
    y_pred_quantiles = predict_quantiles(models, X_test, QUANTILES)
    
    # Métricas para P50 (previsão pontual)
    y_pred_p50 = y_pred_quantiles[:, 1]  # P50 é o índice 1 (quantil 0.5)
    mask_valid = ~np.isnan(y_pred_p50) & ~np.isnan(y_test)
    y_test_valid = y_test[mask_valid]
    y_pred_p50_valid = y_pred_p50[mask_valid]
    
    mae_lgbm = mean_absolute_error(y_test_valid, y_pred_p50_valid)
    rmse_lgbm = np.sqrt(mean_squared_error(y_test_valid, y_pred_p50_valid))
    pinball_p10 = pinball_loss(y_test_valid, y_pred_quantiles[mask_valid, 0], 0.1)
    pinball_p50 = pinball_loss(y_test_valid, y_pred_p50_valid, 0.5)
    pinball_p90 = pinball_loss(y_test_valid, y_pred_quantiles[mask_valid, 2], 0.9)
    
    print(f"   LightGBM P50  - MAE: {mae_lgbm:.3f}, RMSE: {rmse_lgbm:.3f}")
    print(f"   Persistence   - MAE: {mae_persist:.3f}, RMSE: {rmse_persist:.3f}")
    print(f"   Melhoria MAE:  {((mae_persist - mae_lgbm) / mae_persist * 100):.1f}%")
    print(f"   Pinball Loss - P10: {pinball_p10:.3f}, P50: {pinball_p50:.3f}, P90: {pinball_p90:.3f}")
    
    # Cobertura dos intervalos P10-P90
    coverage = np.mean((y_test_valid >= y_pred_quantiles[mask_valid, 0]) & (y_test_valid <= y_pred_quantiles[mask_valid, 2]))
    interval_width = np.mean(y_pred_quantiles[mask_valid, 2] - y_pred_quantiles[mask_valid, 0])
    print(f"   Cobertura P10-P90: {coverage:.1%} (target: 80%)")
    print(f"   Largura média intervalo: {interval_width:.1f} MWmed")
    
    # 8. Salva modelos
    print("\n8. Salvando modelos...")
    for alpha, model in models.items():
        model_path = MODEL_DIR / f"lightgbm_q{int(alpha*100)}.pkl"
        joblib.dump(model, model_path)
        print(f"   Salvo: {model_path}")
    
    # Salva feature names para inferência
    feature_info = {
        "feature_names": [c for c in df_feat.columns if c not in ["timestamp", "target", "generation_mwmed", "quality_status", "source_filename"]],
        "quantiles": QUANTILES,
        "split_date": str(SPLIT_DATE),
        "train_size": len(train_df),
        "test_size": len(test_df),
        "metrics": {
            "persistence": {"mae": float(mae_persist), "rmse": float(rmse_persist)},
            "lightgbm_p50": {"mae": float(mae_lgbm), "rmse": float(rmse_lgbm)},
            "pinball": {"p10": float(pinball_p10), "p50": float(pinball_p50), "p90": float(pinball_p90)},
            "coverage": float(coverage),
            "interval_width": float(interval_width),
        }
    }
    with open(MODEL_DIR / "model_info.json", "w") as f:
        json.dump(feature_info, f, indent=2, default=str)
    print(f"   Metadados salvos em: {MODEL_DIR}/model_info.json")
    
    # 9. Gera previsões para todo o período (para popular tabela forecasts)
    print("\n9. Gerando previsões para todo o período...")
    X_all = df_feat[feature_cols].values
    timestamps_all = df_feat["timestamp"].values
    y_pred_all = predict_quantiles(models, X_all, QUANTILES)
    
    # Salva previsões no banco (assíncrono)
    await save_forecasts_to_db(timestamps_all, y_pred_all, feature_cols)
    
    # 10. Detecção de rampas e salvamento
    print("\n10. Detectando rampas e salvando eventos...")
    await detect_and_save_ramps()
    
    print("\n" + "=" * 60)
    print("PIPELINE CONCLUÍDO COM SUCESSO!")
    print("=" * 60)
    
    return {
        "models": models,
        "metrics": {
            "persistence": {"mae": mae_persist, "rmse": rmse_persist},
            "lightgbm": {"mae": mae_lgbm, "rmse": rmse_lgbm},
            "pinball": {"p10": pinball_p10, "p50": pinball_p50, "p90": pinball_p90},
            "coverage": coverage,
        }
    }


async def save_forecasts_to_db(timestamps: np.ndarray, predictions: np.ndarray, feature_cols: list):
    """Salva previsões na tabela forecasts."""
    engine = create_async_engine("sqlite+aiosqlite:///./jobs.db")
    session_factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    
    async with session_factory() as session:
        for i, ts in enumerate(timestamps):
            if np.isnan(predictions[i]).any():
                continue
            forecast = Forecast(
                asset_id="NE_WIND_AGG",
                asset_type="WIND",
                subsystem="NE",
                horizon="1h",
                model="lightgbm_quantile",
                timestamp_utc=pd.Timestamp(timestamps[i]).tz_localize("UTC").to_pydatetime(),
                p10_mw=float(predictions[i, 0]),
                p50_mw=float(predictions[i, 1]),
                p90_mw=float(predictions[i, 2]),
                quantile_loss=None,
                metadata_json={"features_used": len(predictions[0])},
            )
            session.add(forecast)
        await session.commit()
    print(f"   {len(timestamps)} previsões salvas na tabela forecasts.")


async def detect_and_save_ramps():
    """Detecta rampas usando o algoritmo OpSDA e salva na tabela ramp_events."""
    from src.agents.forecasting.ramp_detection import OpSDADetector
    
    engine = create_async_engine("sqlite+aiosqlite:///./jobs.db")
    session_factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    
    async with session_factory() as session:
        # Carrega série observada completa
        stmt = select(GenerationObservation).where(
            GenerationObservation.subsystem == "NE",
            GenerationObservation.technology == "Eólica",
            GenerationObservation.aggregation_level == "subsystem_hourly",
        ).order_by(GenerationObservation.source_timestamp.asc())
        result = await session.execute(stmt)
        rows = result.scalars().all()
        
        if not rows:
            print("   Nenhuma observação para detectar rampas.")
            return
        
        df = pd.DataFrame([{
            "timestamp": r.source_timestamp,
            "generation_mwmed": r.value_mwmed,
        } for r in rows]).dropna(subset=["generation_mwmed"])
        
        if len(df) == 0:
            return
        
        # Agrega por hora (já está horário)
        series = df.set_index("timestamp")["generation_mwmed"]
        
        # Detecta rampas com OpSDA
        detector = OpSDADetector(
            door_width_pct=0.10,
            min_duration_min=60,
            clear_sky_detrending=False,  # eólica não precisa
            merge_adjacent_same_dir=True,
        )
        
        # Capacidade instalada aproximada NE eólica ~20 GW (para threshold %)
        capacity_mw = 20000.0
        
        events = detector.detect_ramps(
            power_series=series,
            capacity_mw=capacity_mw,
            asset_id="NE_WIND_AGG",
            subsystem="NE",
        )
        
        # Salva no banco
        from ulid import ULID
        for ev in events:
            ramp_event = RampEvent(
                id=str(ULID()),
                subsystem=ev.subsystem,
                            asset_id=ev.asset_id,
                            start_time_utc=ev.start_time_utc,
                            end_time_utc=ev.end_time_utc,
                            delta_power_mw=ev.ramp_mw,
                            ramp_rate_mw_min=ev.ramp_rate_mw_min,
                            event_type=ev.direction,
                            severity=ev.severity,
            )
            session.add(ramp_event)
        
        await session.commit()
        print(f"   {len(events)} eventos de rampa salvos na tabela ramp_events.")


if __name__ == "__main__":
    import asyncio
    asyncio.run(run_training_pipeline())