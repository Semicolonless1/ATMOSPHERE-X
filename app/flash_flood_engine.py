"""Flash-flood precursor diagnostics for local, timestamped weather observations.

These are transparent diagnostics, not a forecast, probability, or warning.
Rainfall is interpreted only as a per-record increment at its timestamp.
"""
from __future__ import annotations

from datetime import timedelta
from math import isfinite

try:
    from .atmosphere_engine import parse_timestamp
except ImportError:  # Direct execution from the app directory
    from atmosphere_engine import parse_timestamp


TREND_FIELDS = ("cape_j_kg", "cin_j_kg", "total_column_water_mm")


def _positive_number(value, name):
    try:
        result = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a finite positive number") from None
    if not isfinite(result) or result <= 0:
        raise ValueError(f"{name} must be a finite positive number")
    return result


def analyze_flash_flood_precursors(
    observations,
    *,
    windows_hours=(1, 3, 6),
    expected_interval_minutes=None,
    max_gap_factor=1.5,
):
    """Calculate rainfall and environmental precursor diagnostics.

    If expected_interval_minutes is supplied, a rainfall window is marked
    COVERAGE_CHECKED only when its beginning is represented within the
    allowed sampling tolerance, there are no excessive gaps or duplicate
    timestamps in the window, and the window contains at least two records.
    Otherwise coverage is UNKNOWN. Incomplete windows are never silently
    presented as complete accumulations.

    CAPE, CIN and column-water tendencies compare the current value with the
    immediately preceding timestamped record containing that field. They are
    omitted when the interval is non-positive or exceeds the configured gap
    tolerance. Soil moisture is reported as context only, not as a forecast.

    The caller must ensure precipitation_mm is an increment for each row,
    not a cumulative gauge counter or an instantaneous rate.
    """
    if not isinstance(observations, (list, tuple)) or not observations:
        raise ValueError("observations must be a non-empty list")
    windows = tuple(_positive_number(x, "window_hours") for x in windows_hours)
    if not windows or len(set(windows)) != len(windows):
        raise ValueError("windows_hours must contain unique positive windows")
    factor = _positive_number(max_gap_factor, "max_gap_factor")
    expected_seconds = None
    if expected_interval_minutes is not None:
        expected_seconds = _positive_number(
            expected_interval_minutes, "expected_interval_minutes"
        ) * 60.0

    rows = []
    for index, row in enumerate(observations):
        if not isinstance(row, dict):
            raise ValueError(f"observation {index} must be an object")
        stamp = parse_timestamp(row.get("timestamp"))
        clean = {"timestamp": stamp}
        for field in ("precipitation_mm", *TREND_FIELDS, "soil_moisture_pct"):
            if field not in row or row[field] in (None, ""):
                continue
            try:
                value = float(row[field])
            except (TypeError, ValueError):
                raise ValueError(f"{field} in row {index} must be numeric") from None
            if not isfinite(value):
                raise ValueError(f"{field} in row {index} must be finite")
            if field == "precipitation_mm" and value < 0:
                raise ValueError("precipitation_mm cannot be negative")
            if field == "soil_moisture_pct" and not 0 <= value <= 100:
                raise ValueError("soil_moisture_pct must be in [0, 100]")
            clean[field] = value
        rows.append(clean)

    rows.sort(key=lambda item: item["timestamp"])
    stamps = [row["timestamp"] for row in rows]
    duplicate_stamps = {stamp for stamp in stamps if stamps.count(stamp) > 1}
    results = []

    for index, row in enumerate(rows):
        stamp = row["timestamp"]
        item = {
            "timestamp": stamp.isoformat().replace("+00:00", "Z"),
            "rainfall_windows": {},
            "tendencies": {},
            "soil_moisture_pct": row.get("soil_moisture_pct"),
        }

        for hours in windows:
            cutoff = stamp - timedelta(hours=hours)
            selected = [
                candidate for candidate in rows[:index + 1]
                if cutoff <= candidate["timestamp"] <= stamp
            ]
            rain_values = [
                candidate["precipitation_mm"] for candidate in selected
                if "precipitation_mm" in candidate
            ]
            window_stamps = [candidate["timestamp"] for candidate in selected]
            duplicate_in_window = any(x in duplicate_stamps for x in window_stamps)
            gaps = [
                (window_stamps[i] - window_stamps[i - 1]).total_seconds()
                for i in range(1, len(window_stamps))
            ]
            excessive_gap = (
                expected_seconds is not None
                and any(gap > expected_seconds * factor for gap in gaps)
            )
            start_represented = (
                expected_seconds is not None
                and bool(window_stamps)
                and (window_stamps[0] - cutoff).total_seconds()
                    <= expected_seconds * factor
            )
            coverage_checked = (
                expected_seconds is not None
                and start_represented
                and len(selected) >= 2
                and not duplicate_in_window
                and not excessive_gap
            )
            if expected_seconds is None:
                coverage = "UNKNOWN"
            elif duplicate_in_window or excessive_gap or not start_represented or len(selected) < 2:
                coverage = "INCOMPLETE"
            else:
                coverage = "COVERAGE_CHECKED"
            item["rainfall_windows"][f"{hours:g}h"] = {
                "accumulation_mm": sum(rain_values) if rain_values else None,
                "coverage": coverage,
                "record_count": len(selected),
                "duplicate_timestamp": duplicate_in_window,
                "excessive_gap": excessive_gap,
            }

        previous_by_field = {}
        for previous in rows[:index]:
            for field in TREND_FIELDS:
                if field in previous:
                    previous_by_field[field] = previous
        for field, previous in previous_by_field.items():
            if field not in row:
                continue
            elapsed = (stamp - previous["timestamp"]).total_seconds()
            if elapsed <= 0:
                continue
            if expected_seconds is not None and elapsed > expected_seconds * factor:
                continue
            delta = row[field] - previous[field]
            item["tendencies"][field] = {
                "change": delta,
                "per_hour": delta * 3600.0 / elapsed,
                "interval_minutes": elapsed / 60.0,
            }
        results.append(item)

    return {
        "diagnostics": results,
        "interpretation": {
            "status": "DIAGNOSTICS_ONLY",
            "rainfall_semantics": "per_record_increment_at_timestamp",
            "no_probability": True,
            "no_warning": True,
            "no_forecast": True,
        },
        "quality": {
            "record_count": len(rows),
            "duplicate_timestamp_count": len(stamps) - len(set(stamps)),
            "expected_interval_minutes": expected_interval_minutes,
            "max_gap_factor": factor,
        },
    }
