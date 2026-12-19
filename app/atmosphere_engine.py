"""ATMOSPHERE X deterministic atmospheric physics primitives.

Pure Python, no network and no third-party dependencies.
These functions calculate physical diagnostics; they do not issue warnings
or estimate flash-flood probability.
"""
from __future__ import annotations

from datetime import datetime, timezone
from math import exp, isfinite, log
from statistics import median

# Magnus approximation over liquid water. Validity is deliberately bounded
# to ordinary near-surface meteorological temperatures.
MAGNUS_A = 17.625
MAGNUS_B_C = 243.04
MIN_TEMP_C = -40.0
MAX_TEMP_C = 60.0


def _finite(value, name):
    try:
        result = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a finite number") from None
    if not isfinite(result):
        raise ValueError(f"{name} must be a finite number")
    return result


def saturation_vapor_pressure_hpa(temperature_c):
    """Saturation vapour pressure (hPa), Magnus formula over liquid water."""
    t = _finite(temperature_c, "temperature_c")
    if not MIN_TEMP_C <= t <= MAX_TEMP_C:
        raise ValueError("temperature outside Magnus validity guard (-40..60 C)")
    return 6.1094 * exp((MAGNUS_A * t) / (MAGNUS_B_C + t))


def dew_point_c(temperature_c, relative_humidity_pct):
    """Dew point (C) from air temperature and relative humidity."""
    t = _finite(temperature_c, "temperature_c")
    rh = _finite(relative_humidity_pct, "relative_humidity_pct")
    if not MIN_TEMP_C <= t <= MAX_TEMP_C:
        raise ValueError("temperature outside Magnus validity guard (-40..60 C)")
    if not 0 < rh <= 100:
        raise ValueError("relative_humidity_pct must be in (0, 100]")
    gamma = log(rh / 100.0) + (MAGNUS_A * t) / (MAGNUS_B_C + t)
    return (MAGNUS_B_C * gamma) / (MAGNUS_A - gamma)


def vapor_pressure_deficit_hpa(temperature_c, relative_humidity_pct):
    """VPD (hPa): saturation vapour pressure minus actual vapour pressure."""
    es = saturation_vapor_pressure_hpa(temperature_c)
    rh = _finite(relative_humidity_pct, "relative_humidity_pct")
    if not 0 <= rh <= 100:
        raise ValueError("relative_humidity_pct must be in [0, 100]")
    return es * (1.0 - rh / 100.0)


def parse_timestamp(value):
    """Parse an ISO-8601 timestamp; naive values are treated as UTC.

    Dataset timestamps describe observations, not the person importing them.
    """
    if not isinstance(value, str) or not value.strip():
        raise ValueError("timestamp must be a non-empty ISO-8601 string")
    raw = value.strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError:
        raise ValueError("timestamp must use ISO-8601 format") from None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def rolling_precipitation_mm(observations, window_hours):
    """Sum reported precipitation increments in a trailing time window.

    Each row's precipitation_mm is treated as an increment assigned to that
    row's timestamp. The function does not interpolate gaps or infer rates.
    Returns (timestamp_iso_utc, accumulation_mm) pairs in time order.
    """
    hours = _finite(window_hours, "window_hours")
    if hours <= 0:
        raise ValueError("window_hours must be positive")
    window_seconds = hours * 3600.0
    parsed = []
    for row in observations:
        if not isinstance(row, dict):
            raise ValueError("each observation must be an object")
        stamp = parse_timestamp(row.get("timestamp"))
        rain = _finite(row.get("precipitation_mm"), "precipitation_mm")
        if rain < 0:
            raise ValueError("precipitation_mm cannot be negative")
        parsed.append((stamp, rain))
    parsed.sort(key=lambda item: item[0])
    result = []
    left = 0
    running = 0.0
    for right, (stamp, rain) in enumerate(parsed):
        running += rain
        cutoff = stamp.timestamp() - window_seconds
        while left <= right and parsed[left][0].timestamp() < cutoff:
            running -= parsed[left][1]
            left += 1
        result.append((stamp.isoformat().replace("+00:00", "Z"), running))
    return result



def time_coverage_summary(observations):
    """Describe timestamp coverage without imputing missing observations.

    Returns counts, median spacing, largest gap and duplicate timestamp count.
    The summary cannot identify missing data without an expected sampling
    interval supplied by the dataset/provider.
    """
    stamps = []
    for row in observations:
        if not isinstance(row, dict):
            raise ValueError("each observation must be an object")
        stamps.append(parse_timestamp(row.get("timestamp")))
    if not stamps:
        raise ValueError("at least one timestamp is required")
    stamps.sort()
    intervals = [
        (stamps[index] - stamps[index - 1]).total_seconds()
        for index in range(1, len(stamps))
    ]
    positive = [seconds for seconds in intervals if seconds > 0]
    return {
        "observation_count": len(stamps),
        "unique_timestamp_count": len(set(stamps)),
        "duplicate_timestamp_count": len(stamps) - len(set(stamps)),
        "median_interval_minutes": median(positive) / 60.0 if positive else None,
        "maximum_gap_hours": max(positive) / 3600.0 if positive else None,
    }


def derive_observation(row):
    """Return only explicit meteorological inputs plus valid derived physics."""
    if not isinstance(row, dict):
        raise ValueError("observation must be an object")
    allowed = {
        "timestamp", "temperature_c", "wind_kmh", "precipitation_mm",
        "humidity_pct", "pressure_hpa",
    }
    clean = {key: row[key] for key in allowed if key in row}
    result = dict(clean)
    if "temperature_c" in clean and "humidity_pct" in clean:
        # VPD remains defined at 0% RH; dew point tends to negative infinity
        # and is therefore intentionally omitted at exactly zero humidity.
        result["vapor_pressure_deficit_hpa"] = vapor_pressure_deficit_hpa(
            clean["temperature_c"], clean["humidity_pct"]
        )
        if _finite(clean["humidity_pct"], "humidity_pct") > 0:
            result["dew_point_c"] = dew_point_c(
                clean["temperature_c"], clean["humidity_pct"]
            )
    return result
