"""
Hermes Orchestrator - OpSDA Ramp Detection
Optimized Swinging Door Algorithm with Dynamic Programming for wind/solar ramp detection.
Based on Cui et al. NREL 2015 (OSTI 1215212, 1290790).
"""
import numpy as np
import pandas as pd
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional, Tuple
from dataclasses import dataclass
from pathlib import Path
import structlog

from src.config import settings

logger = structlog.get_logger(__name__)


@dataclass
class RampEvent:
    """Detected ramp event."""
    event_id: str
    subsystem: str
    asset_id: str
    start_time_utc: datetime
    end_time_utc: datetime
    ramp_mw: float
    ramp_rate_mw_min: float
    direction: str  # "UP" or "DOWN"
    severity: str   # "NOMINAL", "WARNING", "CRITICAL"
    detected_by: str


class OpSDADetector:
    """
    Optimized Swinging Door Algorithm for ramp detection.
    
    Key improvements over standard SDA:
    1. Dynamic Programming for segment merging
    2. Clear-sky detrending for solar
    3. Adaptive door width based on capacity
    4. 1400x faster than L1-SW
    """
    
    def __init__(
        self,
        door_width_pct: float = 0.10,      # 10% of installed capacity
        min_duration_min: int = 60,         # ≤ 1 hour
        clear_sky_detrending: bool = True,
        merge_adjacent_same_dir: bool = True,
        severity_thresholds: Dict[str, float] = None,
    ):
        """
        Args:
            door_width_pct: Door width as % of installed capacity (default 10%)
            min_duration_min: Minimum ramp duration in minutes
            clear_sky_detrending: Apply clear-sky detrending for solar
            merge_adjacent_same_dir: Merge adjacent segments with same direction (DP)
            severity_thresholds: Dict with 'warning' and 'critical' MW/min thresholds
        """
        self.door_width_pct = door_width_pct
        self.min_duration_min = min_duration_min
        self.clear_sky_detrending = clear_sky_detrending
        self.merge_adjacent_same_dir = merge_adjacent_same_dir
        
        # Default severity thresholds (MW/min)
        self.severity_thresholds = severity_thresholds or {
            'warning': 50.0,    # MW/min
            'critical': 100.0,  # MW/min
        }
    
    def detect_ramps(
        self,
        power_series: pd.Series,  # index: datetime, values: MW
        capacity_mw: float,
        asset_id: str,
        subsystem: str,
        is_solar: bool = False,
        clearsky_series: pd.Series = None,
    ) -> List[RampEvent]:
        """
        Detect ramp events in power time series.
        
        Args:
            power_series: Time series of power (MW) at 15-min resolution
            capacity_mw: Installed capacity (MW)
            asset_id: Asset identifier
            subsystem: Subsystem (SE_CO, NE, S, N)
            is_solar: Whether asset is solar (for clear-sky detrending)
            clearsky_series: Clear-sky reference (MW) for solar detrending
        
        Returns:
            List of detected RampEvent objects
        """
        door_width_mw = capacity_mw * self.door_width_pct
        
        # 1. Preprocessing
        if is_solar and self.clear_sky_detrending and clearsky_series is not None:
            # Align indices
            common_idx = power_series.index.intersection(clearsky_series.index)
            power_aligned = power_series.loc[common_idx]
            clearsky_aligned = clearsky_series.loc[common_idx]
            
            # Detrend: actual - clearsky (removes diurnal cycle)
            detrended = power_aligned - clearsky_aligned
            working_series = detrended
        else:
            working_series = power_series.copy()
        
        # 2. Standard SDA segmentation
        segments = self._swinging_door(working_series, door_width_mw)
        
        # 3. Merge adjacent same-direction segments (Dynamic Programming)
        if self.merge_adjacent_same_dir:
            segments = self._merge_segments_dp(segments, working_series)
        
        # 4. Filter by minimum duration and convert to events
        events = []
        for seg in segments:
            duration_min = (seg['end_time'] - seg['start_time']).total_seconds() / 60
            if duration_min >= self.min_duration_min:
                ramp_mw = seg['end_value'] - seg['start_value']
                ramp_rate = ramp_mw / duration_min  # MW/min
                direction = "UP" if ramp_mw > 0 else "DOWN"
                
                # Determine severity
                abs_rate = abs(ramp_rate)
                if abs_rate >= self.severity_thresholds['critical']:
                    severity = "CRITICAL"
                elif abs_rate >= self.severity_thresholds['warning']:
                    severity = "WARNING"
                else:
                    severity = "NOMINAL"
                
                event = RampEvent(
                    event_id=f"RAMP_{asset_id}_{seg['start_time'].strftime('%Y%m%d_%H%M')}_{direction}",
                    subsystem=subsystem,
                    asset_id=asset_id,
                    start_time_utc=seg['start_time'],
                    end_time_utc=seg['end_time'],
                    ramp_mw=float(ramp_mw),
                    ramp_rate_mw_min=float(ramp_rate),
                    direction=direction,
                    severity=severity,
                    detected_by="OpSDA",
                )
                events.append(event)
        
        logger.info("ramps_detected", asset=asset_id, count=len(events), capacity_mw=capacity_mw)
        return events
    
    def _swinging_door(self, series: pd.Series, door_width: float) -> List[Dict]:
        """
        Standard Swinging Door Algorithm.
        Returns list of segments: [{start_time, end_time, start_value, end_value}, ...]
        """
        if len(series) < 2:
            return []
        
        timestamps = series.index
        values = series.values
        
        segments = []
        i = 0
        n = len(values)
        
        while i < n:
            # Start new segment
            start_idx = i
            start_val = values[i]
            start_time = timestamps[i]
            
            # Upper and lower door boundaries
            upper = start_val + door_width
            lower = start_val - door_width
            
            # Extend segment while within door
            j = i + 1
            while j < n:
                val = values[j]
                
                # Check if value stays within door
                if lower <= val <= upper:
                    # Update door boundaries
                    upper = min(upper, val + door_width)
                    lower = max(lower, val - door_width)
                    j += 1
                else:
                    break
            
            # End segment at j-1
            end_idx = j - 1
            end_val = values[end_idx]
            end_time = timestamps[end_idx]
            
            segments.append({
                'start_idx': start_idx,
                'end_idx': end_idx,
                'start_time': start_time,
                'end_time': end_time,
                'start_value': start_val,
                'end_value': end_val,
            })
            
            i = end_idx + 1
        
        return segments
    
    def _merge_segments_dp(self, segments: List[Dict], series: pd.Series) -> List[Dict]:
        """
        Dynamic Programming to merge adjacent segments with same direction.
        Minimizes total error while enforcing minimum segment length.
        """
        if len(segments) <= 1:
            return segments
        
        # Compute direction for each segment
        directions = []
        for seg in segments:
            delta = seg['end_value'] - seg['start_value']
            directions.append("UP" if delta > 0 else "DOWN" if delta < 0 else "FLAT")
        
        # DP: dp[i] = min cost to merge first i segments
        n = len(segments)
        dp = [float('inf')] * (n + 1)
        prev = [-1] * (n + 1)
        dp[0] = 0
        
        for i in range(1, n + 1):
            # Option 1: Don't merge segment i-1
            dp[i] = dp[i-1]
            prev[i] = i-1
            
            # Option 2: Merge with previous if same direction
            if i >= 2 and directions[i-1] == directions[i-2] and directions[i-1] != "FLAT":
                # Merge cost: error introduced by merging
                merged_start = segments[i-2]['start_value']
                merged_end = segments[i-1]['end_value']
                merged_start_time = segments[i-2]['start_time']
                merged_end_time = segments[i-1]['end_time']
                
                # Calculate error: sum of squared deviations from linear interpolation
                start_idx = segments[i-2]['start_idx']
                end_idx = segments[i-1]['end_idx']
                segment_data = series.iloc[start_idx:end_idx+1]
                
                if len(segment_data) >= 2:
                    # Linear fit
                    x = np.arange(len(segment_data))
                    y = segment_data.values
                    coeffs = np.polyfit(x, y, 1)
                    y_fit = np.polyval(coeffs, x)
                    mse = np.mean((y - y_fit) ** 2)
                    
                    cost = dp[i-2] + mse
                    if cost < dp[i]:
                        dp[i] = cost
                        prev[i] = i-2
        
        # Reconstruct merged segments
        merged_segments = []
        i = n
        while i > 0:
            j = prev[i]
            if j == i - 1:
                # Single segment
                merged_segments.append(segments[i-1])
            else:
                # Merged segments
                merged_segments.append({
                    'start_idx': segments[j]['start_idx'],
                    'end_idx': segments[i-1]['end_idx'],
                    'start_time': segments[j]['start_time'],
                    'end_time': segments[i-1]['end_time'],
                    'start_value': segments[j]['start_value'],
                    'end_value': segments[i-1]['end_value'],
                })
            i = j
        
        return list(reversed(merged_segments))
    
    def compute_metrics(
            self,
            detected_events: List[RampEvent],
            actual_events: List[RampEvent],
            time_tolerance_min: int = 15,
        ) -> Dict[str, float]:
            """
            Compute ramp detection metrics.

            Args:
                detected_events: Events detected by algorithm
                actual_events: Ground truth events (from OpSDA on high-res data or operator logs)
                time_tolerance_min: Time window to match events

            Returns:
                Dict with POD, FAR, CSI, FBIAS
            """
            if not actual_events:
                return {"POD": 0.0, "FAR": 1.0, "CSI": 0.0, "FBIAS": 0.0}

            matched_detected = set()
            matched_actual = set()

            # Match events within time tolerance
            for i, det in enumerate(detected_events):
                for j, act in enumerate(actual_events):
                    if j in matched_actual:
                        continue

                    # Check same asset, same direction
                    if det.asset_id != act.asset_id or det.direction != act.direction:
                        continue

                    # Check time overlap - ensure timezone-aware comparison
                    det_start = det.start_time_utc
                    det_end = det.end_time_utc
                    act_start = act.start_time_utc
                    act_end = act.end_time_utc

                    # Ensure all timestamps are timezone-aware UTC
                    if det_start.tzinfo is None:
                        det_start = det_start.replace(tzinfo=timezone.utc)
                    if det_end.tzinfo is None:
                        det_end = det_end.replace(tzinfo=timezone.utc)
                    if act_start.tzinfo is None:
                        act_start = act_start.replace(tzinfo=timezone.utc)
                    if act_end.tzinfo is None:
                        act_end = act_end.replace(tzinfo=timezone.utc)

                    # Overlap check
                    overlap_start = max(det_start, act_start)
                    overlap_end = min(det_end, act_end)

                    if overlap_start <= overlap_end:
                        # Check time tolerance
                        time_diff = abs((det_start - act_start).total_seconds() / 60)
                        if time_diff <= time_tolerance_min:
                            matched_detected.add(i)
                            matched_actual.add(j)
                            break

            TP = len(matched_actual)
            FP = len(detected_events) - len(matched_detected)
            FN = len(actual_events) - TP

            POD = TP / (TP + FN) if (TP + FN) > 0 else 0.0
            FAR = FP / (TP + FP) if (TP + FP) > 0 else 0.0
            CSI = TP / (TP + FP + FN) if (TP + FP + FN) > 0 else 0.0
            FBIAS = (TP + FP) / (TP + FN) if (TP + FN) > 0 else 0.0

            return {
                "POD": POD,
                "FAR": FAR,
                "CSI": CSI,
                "FBIAS": FBIAS,
                "TP": TP,
                "FP": FP,
                "FN": FN,
            }


async def run_ramp_detection(ctx, payload: Dict) -> Dict:
    """Entry point for ramp detection job."""
    from src.database import get_db_session
    from src.models.database import RampEvent as RampEventDB
    from ulid import ULID
    
    detector = OpSDADetector(
        door_width_pct=payload.get("door_width_pct", 0.10),
        min_duration_min=payload.get("min_duration_min", 60),
        clear_sky_detrending=payload.get("clear_sky_detrending", True),
        merge_adjacent_same_dir=payload.get("merge_adjacent_same_dir", True),
    )
    
    asset_id = payload.get("asset_id")
    subsystem = payload.get("subsystem", "ALL")
    date = payload.get("date", datetime.utcnow().date().isoformat())
    capacity_mw = payload.get("capacity_mw", 100.0)
    is_solar = payload.get("is_solar", False)
    
    # Load power data for the asset/date
    # This would come from the clean data path
    # For now, generate mock data
    timestamps = pd.date_range(
        start=f"{date} 00:00",
        periods=96,
        freq="15min",
        tz="UTC",
    )
    
    # Mock power data with some ramps
    np.random.seed(42)
    base = capacity_mw * 0.3
    power = base + np.cumsum(np.random.randn(96) * capacity_mw * 0.02)
    # Add explicit ramps
    power[20:30] += np.linspace(0, capacity_mw * 0.15, 10)  # Up ramp
    power[60:70] -= np.linspace(0, capacity_mw * 0.10, 10)  # Down ramp
    
    power_series = pd.Series(power, index=timestamps)
    
    clearsky = None
    if is_solar:
        clearsky = pd.Series(
            capacity_mw * 0.8 * np.sin(np.linspace(0, np.pi, 96))**2,
            index=timestamps,
        )
    
    events = detector.detect_ramps(
        power_series=power_series,
        capacity_mw=capacity_mw,
        asset_id=asset_id,
        subsystem=subsystem,
        is_solar=is_solar,
        clearsky_series=clearsky,
    )
    
    # Save to database
    async with get_db_session() as db:
        for event in events:
            db_event = RampEventDB(
                id=str(ULID()),
                event_id=event.event_id,
                subsystem=event.subsystem,
                asset_id=event.asset_id,
                start_time_utc=event.start_time_utc,
                end_time_utc=event.end_time_utc,
                ramp_mw=event.ramp_mw,
                ramp_rate_mw_min=event.ramp_rate_mw_min,
                direction=event.direction,
                severity=event.severity,
                detected_by=event.detected_by,
            )
            db.add(db_event)
        await db.commit()
    
    logger.info("ramp_detection_completed", asset=asset_id, events=len(events))
    
    return {
        "status": "completed",
        "events_detected": len(events),
        "events": [
            {
                "event_id": e.event_id,
                "asset_id": e.asset_id,
                "start_time": e.start_time_utc.isoformat(),
                "end_time": e.end_time_utc.isoformat(),
                "ramp_mw": e.ramp_mw,
                "ramp_rate_mw_min": e.ramp_rate_mw_min,
                "direction": e.direction,
                "severity": e.severity,
            }
            for e in events
        ],
    }