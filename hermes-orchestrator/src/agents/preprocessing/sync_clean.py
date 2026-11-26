"""
Hermes Orchestrator - Sync & Clean Agent
Handles data synchronization, deduplication, gap detection, and timezone normalization.
"""
import asyncio
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional, Tuple
from pathlib import Path
import structlog
from scipy import stats
import json

from src.config import settings

logger = structlog.get_logger(__name__)


class SyncCleanAgent:
    """Agent for data synchronization and cleaning."""
    
    def __init__(self):
        self.raw_data_path = Path("data/raw")
        self.clean_data_path = Path("data/clean")
        self.clean_data_path.mkdir(parents=True, exist_ok=True)
    
    async def process_source(
            self,
            source: str,
            date: datetime = None,
            freq: str = None,
            timezone: str = None,
        ) -> Dict[str, Any]:
            """Process all files for a source on a given date."""
            date = date or datetime.utcnow()
            freq = freq or self.source_frequencies.get(source, "15min")
            timezone = timezone or self.source_timezones.get(source, "UTC")
            date_str = date.strftime("%Y%m%d")

            source_path = self.raw_data_path / source
            if not source_path.exists():
                return {"status": "no_data", "source": source, "date": date_str}

            # Find all parquet files for this date
            files = list(source_path.rglob(f"*{date_str}*.parquet"))
            if not files:
                return {"status": "no_files", "source": source, "date": date_str}

            all_data = []
            for file in files:
                try:
                    df = pd.read_parquet(file)
                    df["_source_file"] = str(file)
                    all_data.append(df)
                except Exception as e:
                    logger.warning("clean_read_error", file=str(file), error=str(e))

            if not all_data:
                return {"status": "read_failed", "source": source, "date": date_str}

            # Combine all data
            combined = pd.concat(all_data, ignore_index=True)
            logger.info("clean_combined", source=source, records=len(combined), files=len(files))

            # Clean pipeline
            cleaned, quality_metrics = await self._clean_pipeline(combined, source, freq, timezone)

            # Save clean data
            output_path = self.clean_data_path / source / f"{source}_{date_str}.parquet"
            output_path.parent.mkdir(parents=True, exist_ok=True)
            cleaned.to_parquet(output_path, index=False)

            # Save quality metrics
            quality_output = self.quality_path / source / f"{source}_{date_str}_quality.json"
            quality_output.parent.mkdir(parents=True, exist_ok=True)
            with open(quality_output, "w") as f:
                json.dump(quality_metrics, f, default=str)

            logger.info(
                "clean_saved",
                source=source,
                input=len(combined),
                output=len(cleaned),
                path=str(output_path),
                quality=quality_metrics,
            )

            return {
                "status": "success",
                "source": source,
                "input_records": len(combined),
                "output_records": len(cleaned),
                "path": str(output_path),
                "quality_metrics": quality_metrics,
            }
    
    async def _clean_pipeline(
            self,
            df: pd.DataFrame,
            source: str,
            freq: str,
            timezone: str,
        ) -> Tuple[pd.DataFrame, Dict[str, Any]]:
            """Run the full cleaning pipeline with quality metrics."""
            original_len = len(df)
            quality_metrics = {
                "source": source,
                "original_records": original_len,
                "steps": {},
            }

            # 1. Deduplication
            df, dedup_removed = self._deduplicate(df, source)
            quality_metrics["steps"]["deduplication"] = {
                "removed": int(dedup_removed),
                "rate": float(dedup_removed / original_len) if original_len > 0 else 0,
            }

            # 2. Timezone normalization
            df, tz_converted = self._normalize_timezone(df, source, timezone)
            quality_metrics["steps"]["timezone_normalization"] = {
                "converted_columns": int(tz_converted),
            }

            # 3. Gap detection and flagging
            df, gap_metrics = self._flag_gaps(df, freq)
            quality_metrics["steps"]["gap_detection"] = gap_metrics

            # 4. Outlier detection (statistical)
            df, outlier_metrics = self._flag_outliers(df, source)
            quality_metrics["steps"]["outlier_detection"] = outlier_metrics

            # 5. Type enforcement
            df = self._enforce_types(df, source)

            # 6. Data completeness
            completeness = self._compute_completeness(df)
            quality_metrics["completeness"] = completeness

            cleaned_len = len(df)
            quality_metrics["final_records"] = cleaned_len
            quality_metrics["retention_rate"] = float(cleaned_len / original_len) if original_len > 0 else 0

            logger.info("clean_pipeline_complete", source=source, **quality_metrics)
            return df, quality_metrics
    
    def _deduplicate(self, df: pd.DataFrame, source: str) -> Tuple[pd.DataFrame, int]:
            """Remove duplicates based on source-specific keys."""
            dedup_keys = {
                "ons_carga": ["timestamp", "subsystem"],
                "ons_geracao": ["timestamp", "asset_id"],
                "ons_ear_ena": ["timestamp", "subsystem"],
                "ons_restricoes": ["timestamp", "asset_id", "restriction_type"],
                "era5": ["timestamp", "latitude", "longitude"],
                "era5_land": ["timestamp", "latitude", "longitude"],
                "inmet": ["timestamp", "station_code"],
                "nsrdb": ["timestamp", "latitude", "longitude"],
                "sigel_usinas_ufv": ["ceg"],
                "sigel_usinas_eol": ["ceg"],
                "sigel_usinas_uhe": ["ceg"],
                "sigel_usinas_bess": ["ceg"],
                "sigel_linhas_transmissao": ["id"],
                "sigel_subestacoes": ["id"],
            }

            keys = dedup_keys.get(source, ["timestamp", "id"])
            available_keys = [k for k in keys if k in df.columns]

            removed = 0
            if available_keys:
                before = len(df)
                df = df.drop_duplicates(subset=available_keys, keep="last")
                removed = before - len(df)
                if removed:
                    logger.info("clean_deduplicated", source=source, removed=removed, keys=available_keys)

            return df, removed
    
    def _normalize_timezone(self, df: pd.DataFrame, source: str, target_tz: str) -> Tuple[pd.DataFrame, int]:
            """Convert all timestamps to target timezone (UTC by default)."""
            timestamp_cols = [c for c in df.columns if "time" in c.lower() or "date" in c.lower()]
            converted = 0

            for col in timestamp_cols:
                if not pd.api.types.is_datetime64_any_dtype(df[col]):
                    try:
                        df[col] = pd.to_datetime(df[col], utc=True)
                        converted += 1
                    except Exception:
                        continue

                # If timezone naive, assume source timezone
                source_tz = self.source_timezones.get(source, "UTC")
                if df[col].dt.tz is None:
                    try:
                        df[col] = df[col].dt.tz_localize(source_tz)
                        converted += 1
                    except Exception:
                        # If ambiguous, assume UTC
                        df[col] = df[col].dt.tz_localize("UTC")
                        converted += 1

                # Convert to target timezone
                if target_tz != "UTC":
                    df[col] = df[col].dt.tz_convert(target_tz)
                else:
                    df[col] = df[col].dt.tz_convert("UTC")

            return df, converted
    
    def _flag_gaps(self, df: pd.DataFrame, freq: str) -> Tuple[pd.DataFrame, Dict[str, Any]]:
            """Detect and flag gaps in time series with interpolation option."""
            if "timestamp" not in df.columns:
                return df, {"gaps_detected": 0}

            df = df.sort_values("timestamp").reset_index(drop=True)

            # Parse frequency
            freq_map = {"15min": "15min", "1h": "1h", "5min": "5min", "30min": "30min"}
            pd_freq = freq_map.get(freq, freq)
            expected_delta = pd.Timedelta(pd_freq)

            # Calculate gaps
            df["_time_diff"] = df["timestamp"].diff()
            df["_gap_flag"] = df["_time_diff"] > expected_delta * 1.5  # 1.5x tolerance
            df["_gap_duration_min"] = df["_time_diff"].dt.total_seconds() / 60

            gap_count = int(df["_gap_flag"].sum())
            max_gap_min = float(df["_gap_duration_min"].max()) if gap_count > 0 else 0
            total_gap_min = float(df.loc[df["_gap_flag"], "_gap_duration_min"].sum()) if gap_count > 0 else 0

            # Flag gaps for interpolation
            df["_needs_interpolation"] = df["_gap_flag"]

            # Clean up helper columns
            df = df.drop(columns=["_time_diff"])

            gap_metrics = {
                "gaps_detected": gap_count,
                "max_gap_minutes": max_gap_min,
                "total_gap_minutes": total_gap_min,
                "gap_rate": float(gap_count / len(df)) if len(df) > 0 else 0,
            }

            if gap_count > 0:
                logger.warning("clean_gaps_detected", **gap_metrics)

            return df, gap_metrics
    
    def _flag_outliers(self, df: pd.DataFrame, source: str) -> Tuple[pd.DataFrame, Dict[str, Any]]:
            """Flag outliers using IQR and Z-score methods per numeric column."""
            numeric_cols = df.select_dtypes(include=["number"]).columns

            # Skip identifier columns
            skip_cols = [c for c in df.columns if c.endswith("_id") or c.startswith("_") or "id" in c.lower()]
            numeric_cols = [c for c in numeric_cols if c not in skip_cols]

            outlier_summary = {}
            total_outliers = 0

            for col in numeric_cols:
                if df[col].nunique() < 4:  # Need at least 4 values for IQR
                    continue

                # IQR method
                Q1 = df[col].quantile(0.25)
                Q3 = df[col].quantile(0.75)
                IQR = Q3 - Q1

                if IQR > 0:
                    lower = Q1 - 1.5 * IQR
                    upper = Q3 + 1.5 * IQR
                    iqr_outliers = (df[col] < lower) | (df[col] > upper)
                else:
                    iqr_outliers = pd.Series(False, index=df.index)

                # Z-score method (for normal-ish distributions)
                z_scores = np.abs(stats.zscore(df[col].dropna()))
                z_outliers = pd.Series(False, index=df.index)
                z_outliers.loc[df[col].dropna().index] = z_scores > 3.5

                # Combine both methods
                combined_outliers = iqr_outliers | z_outliers

                outlier_flag = f"{col}_outlier"
                df[outlier_flag] = combined_outliers

                outlier_count = int(combined_outliers.sum())
                total_outliers += outlier_count

                if outlier_count > 0:
                    outlier_summary[col] = {
                        "count": outlier_count,
                        "rate": float(outlier_count / len(df)),
                        "lower_bound": float(lower) if IQR > 0 else None,
                        "upper_bound": float(upper) if IQR > 0 else None,
                    }
                    logger.debug("clean_outliers", source=source, column=col, count=outlier_count)

            outlier_metrics = {
                "total_outliers": total_outliers,
                "columns_flagged": len(outlier_summary),
                "details": outlier_summary,
            }

            return df, outlier_metrics
    
    def _enforce_types(self, df: pd.DataFrame, source: str) -> pd.DataFrame:
            """Enforce consistent data types."""
            # Ensure timestamp is datetime64[ns, UTC]
            if "timestamp" in df.columns:
                df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)

            # Ensure numeric columns are proper types
            for col in df.columns:
                if df[col].dtype == "object":
                    try:
                        df[col] = pd.to_numeric(df[col], errors="ignore")
                    except Exception:
                        pass

            return df

    def _compute_completeness(self, df: pd.DataFrame) -> Dict[str, Any]:
        """Compute data completeness metrics."""
        total_cells = df.size
        missing_cells = df.isna().sum().sum()

        completeness = {
            "overall": float(1 - missing_cells / total_cells) if total_cells > 0 else 1.0,
            "per_column": {
                col: float(1 - df[col].isna().sum() / len(df))
                for col in df.columns
            },
            "missing_rows": int(df.isna().any(axis=1).sum()),
        }

        return completeness

    async def process_all_sources(self, date: datetime = None) -> Dict[str, Any]:
            """Process all available sources for a date."""
            date = date or datetime.utcnow()
            sources = list(self.source_frequencies.keys())
        
            results = {}
            for source in sources:
                try:
                    result = await self.process_source(source, date)
                    results[source] = result
                except Exception as e:
                    logger.error("clean_source_error", source=source, error=str(e))
                    results[source] = {"status": "error", "error": str(e)}
        
            return {"processed": results, "date": date.isoformat()}


async def run_sync_clean(payload: Dict) -> Dict:
    """Entry point for sync/clean job."""
    agent = SyncCleanAgent()
    date = datetime.fromisoformat(payload.get("date", datetime.utcnow().isoformat()))
    source = payload.get("source")
    
    if source:
        return await agent.process_source(source, date)
    else:
        return await agent.process_all_sources()


# ========== Scheduler Integration ==========

async def schedule_sync_clean():
    """Schedule daily sync/clean for all sources."""
    # This would be called by APScheduler
    agent = SyncCleanAgent()
    return await agent.process_all_sources()