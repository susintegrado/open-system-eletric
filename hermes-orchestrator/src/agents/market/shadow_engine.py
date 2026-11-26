"""Data-driven market forecast helpers for Delta-ONS and shadow PLD.

The module deliberately accepts observations as arguments so calculations are
unit-testable and never fabricate an operator schedule, a thermal CVU, or a
historical price when its source is absent.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from math import sqrt
from statistics import median
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


def _get(row: Any, key: str, default: Any = None) -> Any:
    return row.get(key, default) if isinstance(row, dict) else getattr(row, key, default)


def _utc(value: Any) -> Optional[datetime]:
    if value is None:
        return None
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    if not isinstance(value, datetime):
        return None
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _asset_type(value: Any) -> str:
    text = str(value or "").upper()
    if "WIND" in text or "EOL" in text:
        return "WIND"
    if "SOLAR" in text or "FOTOV" in text:
        return "SOLAR"
    if "LOAD" in text or "CARGA" in text:
        return "LOAD"
    if "HYDRO" in text or "HIDR" in text:
        return "HYDRO"
    return text


def aggregate_net_load_forecasts(rows: Iterable[Any]) -> List[Dict[str, Any]]:
    """Aggregate asset quantiles into conservative net-load quantiles by hour."""
    grouped: Dict[datetime, Dict[str, Dict[str, Dict[str, List[float]]]]] = {}
    for row in rows:
        at = _utc(_get(row, "timestamp_utc") or _get(row, "event_time"))
        kind = _asset_type(_get(row, "asset_type"))
        if at is None or kind not in {"LOAD", "WIND", "SOLAR", "HYDRO"}:
            continue
        asset_id = str(_get(row, "asset_id") or _get(row, "asset_code") or "aggregate")
        values = {
            "p10": float(_get(row, "p10_mw", _get(row, "value", 0.0)) or 0.0),
            "p50": float(_get(row, "p50_mw", _get(row, "value", 0.0)) or 0.0),
            "p90": float(_get(row, "p90_mw", _get(row, "value", 0.0)) or 0.0),
        }
        bucket = grouped.setdefault(at, {}).setdefault(kind, {}).setdefault(asset_id, {q: [] for q in values})
        for quantile, value in values.items():
            bucket[quantile].append(value)

    def total(kind_rows: Dict[str, Dict[str, List[float]]]) -> Optional[Dict[str, float]]:
        if not kind_rows:
            return None
        aggregate = [key for key in kind_rows if key.upper().endswith("_AGG")]
        source = {key: kind_rows[key] for key in aggregate} if aggregate else kind_rows
        return {
            q: sum(sum(values[q]) / len(values[q]) for values in source.values() if values[q])
            for q in ("p10", "p50", "p90")
        }

    profiles: List[Dict[str, Any]] = []
    for at, by_type in sorted(grouped.items()):
        load = total(by_type.get("LOAD", {}))
        wind = total(by_type.get("WIND", {}))
        solar = total(by_type.get("SOLAR", {}))
        if load is None:
            continue
        wind = wind or {"p10": 0.0, "p50": 0.0, "p90": 0.0}
        solar = solar or {"p10": 0.0, "p50": 0.0, "p90": 0.0}
        profiles.append({
            "event_time": at,
            "load_p10_mw": load["p10"], "load_p50_mw": load["p50"], "load_p90_mw": load["p90"],
            "wind_p10_mw": wind["p10"], "wind_p50_mw": wind["p50"], "wind_p90_mw": wind["p90"],
            "solar_p10_mw": solar["p10"], "solar_p50_mw": solar["p50"], "solar_p90_mw": solar["p90"],
            "net_load_p10_mw": load["p10"] - wind["p90"] - solar["p90"],
            "net_load_p50_mw": load["p50"] - wind["p50"] - solar["p50"],
            "net_load_p90_mw": load["p90"] - wind["p10"] - solar["p10"],
        })
    return profiles


def build_delta_ons_series(
    forecast_rows: Iterable[Any],
    schedule_rows: Iterable[Any],
    subsystem: str,
    *,
    tolerance_minutes: int = 30,
) -> List[Dict[str, Any]]:
    """Join forecast net load to an ONS DESSEM subsystem load/generation schedule."""
    profiles = aggregate_net_load_forecasts(forecast_rows)
    scheduled: Dict[datetime, Dict[str, float]] = {}
    for row in schedule_rows:
        at = _utc(_get(row, "event_time"))
        if at is None:
            continue
        metric = str(_get(row, "metric_code", ""))
        if metric not in {"load_programmed", "wind_programmed", "solar_programmed"}:
            continue
        scheduled.setdefault(at, {}).setdefault(metric, float(_get(row, "value", 0.0) or 0.0))

    result: List[Dict[str, Any]] = []
    tolerance = timedelta(minutes=tolerance_minutes)
    schedule_times = sorted(scheduled)
    for profile in profiles:
        at = profile["event_time"]
        nearest = min(schedule_times, key=lambda stamp: abs(stamp - at), default=None)
        if nearest is None or abs(nearest - at) > tolerance:
            continue
        operating = scheduled[nearest]
        if "load_programmed" not in operating:
            continue
        ons_net = operating["load_programmed"] - operating.get("wind_programmed", 0.0) - operating.get("solar_programmed", 0.0)
        delta = profile["net_load_p50_mw"] - ons_net
        result.append({
            **profile,
            "event_time": at.isoformat(),
            "ons_programmed_load_mw": operating["load_programmed"],
            "ons_programmed_net_load_mw": round(ons_net, 2),
            "ons_schedule_time": nearest.isoformat(),
            "hermes_net_load_p10_mw": round(profile["net_load_p10_mw"], 2),
            "hermes_net_load_p50_mw": round(profile["net_load_p50_mw"], 2),
            "hermes_net_load_p90_mw": round(profile["net_load_p90_mw"], 2),
            "delta_p50_vs_ons_mw": round(delta, 2),
            "delta_pct": round(delta / ons_net * 100.0, 2) if ons_net else None,
            "subsystem": subsystem,
        })
    return result


def component_delta_attribution(current: Sequence[Dict[str, Any]], previous: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Decompose a run-to-run net-load delta into load, wind, and solar components."""
    old = {str(_utc(p.get("event_time"))): p for p in previous}
    result: List[Dict[str, Any]] = []
    for point in current:
        at = _utc(point.get("event_time"))
        prior = old.get(str(at)) if at else None
        if prior is None:
            continue
        load = float(point.get("load_p50_mw", 0.0)) - float(prior.get("load_p50_mw", 0.0))
        wind = -(float(point.get("wind_p50_mw", 0.0)) - float(prior.get("wind_p50_mw", 0.0)))
        solar = -(float(point.get("solar_p50_mw", 0.0)) - float(prior.get("solar_p50_mw", 0.0)))
        result.append({
            "event_time": at.isoformat(),
            "delta_net_load_mw": round(load + wind + solar, 2),
            "drivers_mw": {"load": round(load, 2), "wind": round(wind, 2), "solar": round(solar, 2)},
            "method": "decomposicao_dos_quantis_por_fonte",
        })
    return result


def _solve_linear_system(matrix: List[List[float]], vector: List[float]) -> Optional[List[float]]:
    n = len(vector)
    augmented = [list(matrix[i]) + [vector[i]] for i in range(n)]
    for column in range(n):
        pivot = max(range(column, n), key=lambda row: abs(augmented[row][column]))
        if abs(augmented[pivot][column]) < 1e-10:
            return None
        augmented[column], augmented[pivot] = augmented[pivot], augmented[column]
        scale = augmented[column][column]
        augmented[column] = [value / scale for value in augmented[column]]
        for row in range(n):
            if row == column:
                continue
            factor = augmented[row][column]
            augmented[row] = [a - factor * b for a, b in zip(augmented[row], augmented[column])]
    return [augmented[i][-1] for i in range(n)]


def _features(row: Dict[str, Any]) -> List[float]:
    net_load = float(row.get("net_load_mw") or 0.0)
    ear = row.get("ear_pct")
    scarcity = max(0.0, min(100.0, 100.0 - float(ear))) / 100.0 if ear is not None else 0.0
    return [1.0, net_load / 10000.0, scarcity, scarcity * scarcity]


def _fit(rows: Sequence[Dict[str, Any]]) -> Optional[Tuple[List[float], List[float]]]:
    usable = [r for r in rows if r.get("price_brl_mwh") is not None and r.get("net_load_mw") is not None]
    if len(usable) < 12:
        return None
    dimension = 4
    xtx = [[0.0] * dimension for _ in range(dimension)]
    xty = [0.0] * dimension
    for row in usable:
        x = _features(row)
        y = float(row["price_brl_mwh"])
        for i in range(dimension):
            xty[i] += x[i] * y
            for j in range(dimension):
                xtx[i][j] += x[i] * x[j]
    # Small ridge on non-intercept coefficients stabilizes correlated scarcity terms.
    for i in range(1, dimension):
        xtx[i][i] += 1e-4
    coefficients = _solve_linear_system(xtx, xty)
    if coefficients is None:
        return None
    residuals = [float(r["price_brl_mwh"]) - sum(a * b for a, b in zip(coefficients, _features(r))) for r in usable]
    return coefficients, residuals


def _percentile(values: Sequence[float], p: float) -> float:
    ordered = sorted(values)
    if not ordered:
        return 0.0
    position = max(0.0, min(1.0, p)) * (len(ordered) - 1)
    low, high = int(position), min(len(ordered) - 1, int(position) + 1)
    weight = position - low
    return ordered[low] * (1.0 - weight) + ordered[high] * weight


def walk_forward_price_gate(
    history: Sequence[Dict[str, Any]],
    *,
    evaluation_days: int = 30,
    minimum_samples: int = 48,
    price_floor: float = 61.07,
    price_cap: float = 723.45,
) -> Dict[str, Any]:
    """Evaluate the load/EAR model out-of-sample against recent hourly CCEE PLD."""
    rows = sorted(
        [dict(r) for r in history if _utc(r.get("event_time")) and r.get("price_brl_mwh") is not None and r.get("net_load_mw") is not None],
        key=lambda r: _utc(r["event_time"]),
    )
    if len(rows) < minimum_samples:
        return {"status": "pending", "gate_passed": False, "samples": len(rows), "required_samples": minimum_samples}
    cutoff = _utc(rows[-1]["event_time"]) - timedelta(days=evaluation_days)
    train = [r for r in rows if _utc(r["event_time"]) < cutoff]
    test = [r for r in rows if _utc(r["event_time"]) >= cutoff]
    fitted = _fit(train)
    if fitted is None or len(test) < minimum_samples:
        return {"status": "pending", "gate_passed": False, "samples": len(test), "required_samples": minimum_samples}
    coefficients, _ = fitted
    model_errors: List[float] = []
    baseline_errors: List[float] = []
    for row in test:
        actual = float(row["price_brl_mwh"])
        predicted = max(price_floor, min(price_cap, sum(a * b for a, b in zip(coefficients, _features(row)))))
        model_errors.append(abs(actual - predicted))
        at = _utc(row["event_time"])
        baseline = [
            float(old["price_brl_mwh"])
            for old in train
            if _utc(old["event_time"]) is not None
            and _utc(old["event_time"]).hour == at.hour
        ]
        baseline_value = median(baseline[-14:]) if baseline else median([float(x["price_brl_mwh"]) for x in train])
        baseline_errors.append(abs(actual - baseline_value))
    mae = sum(model_errors) / len(model_errors)
    baseline_mae = sum(baseline_errors) / len(baseline_errors)
    return {
        "status": "passed" if mae < baseline_mae else "failed",
        "gate_passed": mae < baseline_mae,
        "evaluation_window_days": evaluation_days,
        "samples": len(test),
        "model_mae_brl_mwh": round(mae, 3),
        "baseline_mae_brl_mwh": round(baseline_mae, 3),
        "improvement_pct": round((baseline_mae - mae) / baseline_mae * 100.0, 2) if baseline_mae else None,
        "training_cutoff_utc": cutoff.isoformat(),
        "method": "walk_forward_regressao_net_load_ear_vs_pld; sem dados posteriores ao instante previsto",
    }


def estimate_shadow_prices(
    training_history: Sequence[Dict[str, Any]],
    future_profiles: Sequence[Dict[str, Any]],
    *,
    price_floor: float = 61.07,
    price_cap: float = 723.45,
) -> List[Dict[str, Any]]:
    """Estimate empirical PLD quantiles using observed PLD, net load, and EAR only."""
    fitted = _fit(training_history)
    if fitted is None:
        return []
    coefficients, residuals = fitted
    levels = {"p10": _percentile(residuals, 0.10), "p25": _percentile(residuals, 0.25),
              "p50": _percentile(residuals, 0.50), "p75": _percentile(residuals, 0.75),
              "p90": _percentile(residuals, 0.90)}
    result = []
    for point in future_profiles:
        at = _utc(point.get("event_time"))
        if at is None or point.get("net_load_p50_mw") is None:
            continue
        feature_row = {"net_load_mw": point["net_load_p50_mw"], "ear_pct": point.get("ear_pct")}
        base = sum(a * b for a, b in zip(coefficients, _features(feature_row)))
        values = {key: max(price_floor, min(price_cap, base + residual)) for key, residual in levels.items()}
        values["p10"] = min(values["p10"], values["p25"], values["p50"], values["p75"], values["p90"])
        values["p25"] = max(values["p10"], min(values["p25"], values["p50"]))
        values["p75"] = min(values["p90"], max(values["p75"], values["p50"]))
        result.append({
            "event_time": at.isoformat(),
            "net_load_p50_mw": round(float(point["net_load_p50_mw"]), 2),
            "ear_pct": feature_row["ear_pct"],
            "pld_sombra_p10_brl_mwh": round(values["p10"], 2),
            "pld_sombra_p25_brl_mwh": round(values["p25"], 2),
            "pld_sombra_p50_brl_mwh": round(values["p50"], 2),
            "pld_sombra_p75_brl_mwh": round(values["p75"], 2),
            "pld_sombra_p90_brl_mwh": round(values["p90"], 2),
        })
    return result


def find_historical_price_analogs(
    price_rows: Sequence[Dict[str, Any]],
    *,
    count: int = 5,
    exclude_recent_days: int = 1,
) -> List[Dict[str, Any]]:
    """Rank complete historical PLD days by distance from the latest 24-hour shape."""
    by_day: Dict[str, Dict[int, float]] = {}
    times: Dict[str, datetime] = {}
    for row in price_rows:
        at = _utc(row.get("event_time"))
        if at is None or row.get("price_brl_mwh") is None:
            continue
        key = at.date().isoformat()
        by_day.setdefault(key, {})[at.hour] = float(row["price_brl_mwh"])
        times[key] = at
    days = sorted(by_day)
    if len(days) < exclude_recent_days + 2:
        return []
    target_day = days[-1]
    target = by_day[target_day]
    if len(target) < 18:
        return []
    candidates = []
    for day in days[:-exclude_recent_days]:
        profile = by_day[day]
        shared = sorted(set(target) & set(profile))
        if len(shared) < 18:
            continue
        scale = max(1.0, median([abs(target[h]) for h in shared]))
        distance = sqrt(sum(((profile[h] - target[h]) / scale) ** 2 for h in shared) / len(shared))
        candidates.append({
            "date": day,
            "similarity_score": round(1.0 / (1.0 + distance), 4),
            "distance_pct": round(distance * 100.0, 2),
            "shared_hours": len(shared),
            "capture_price_brl_mwh": round(sum(profile[h] for h in shared) / len(shared), 2),
            "peak_pld_brl_mwh": round(max(profile[h] for h in shared), 2),
            "event_time": times[day].isoformat(),
        })
    return sorted(candidates, key=lambda item: item["similarity_score"], reverse=True)[:count]


def estimate_curtailment_risk(
    events: Sequence[Dict[str, Any]],
    future_profiles: Sequence[Dict[str, Any]],
    *,
    minimum_events: int = 8,
) -> List[Dict[str, Any]]:
    """Hourly empirical risk baseline; never presents a sparse sample as a trained model."""
    from collections import defaultdict

    counts: Dict[int, int] = defaultdict(int)
    curtailed: Dict[int, List[float]] = defaultdict(list)
    for event in events:
        at = _utc(event.get("event_time"))
        amount = event.get("curtailed_mwmed")
        if at is None or amount is None:
            continue
        counts[at.hour] += 1
        curtailed[at.hour].append(max(0.0, float(amount)))
    if sum(counts.values()) < minimum_events:
        return []

    event_times = [_utc(event.get("event_time")) for event in events]
    valid_times = [at for at in event_times if at is not None]
    observed_days = max(1, (max(valid_times) - min(valid_times)).days + 1) if valid_times else 1
    result = []
    for profile in future_profiles:
        at = _utc(profile.get("event_time"))
        if at is None:
            continue
        same_hour = curtailed.get(at.hour, [])
        probability = counts.get(at.hour, 0) / observed_days
        average = sum(same_hour) / len(same_hour) if same_hour else 0.0
        result.append({
            "event_time": at.isoformat(),
            "risk_probability": round(min(1.0, probability), 4),
            "expected_curtailed_mwmed": round(probability * average, 2),
            "risk_method": "frequencia_empirica_por_hora; sem features meteorologicas",
            "sample_count": sum(counts.values()),
        })
    return result
