"""Local meteorological data normalization and quality checks.

No network access, persistence, telemetry, or third-party dependencies.
Only explicitly supported weather fields are returned.
"""
from __future__ import annotations

from math import isfinite

try:
    from .atmosphere_engine import parse_timestamp
except ImportError:  # Direct execution from the app directory
    from atmosphere_engine import parse_timestamp

NUMERIC_RANGES = {
    "temperature_c": (-100.0, 70.0),
    "wind_kmh": (0.0, 500.0),
    "wind_10m_kmh": (0.0, 500.0),
    "wind_80m_kmh": (0.0, 500.0),
    "wind_120m_kmh": (0.0, 500.0),
    "wind_500m_kmh": (0.0, 700.0),
    "precipitation_mm": (0.0, 2000.0),
    "humidity_pct": (0.0, 100.0),
    "pressure_hpa": (300.0, 1200.0),
    "solar_radiation_w_m2": (0.0, 2000.0),
    "cloud_cover_pct": (0.0, 100.0),
    "soil_moisture_pct": (0.0, 100.0),
    "cape_j_kg": (0.0, 20000.0),
    "cin_j_kg": (-10000.0, 1000.0),
    "total_column_water_mm": (0.0, 150.0),
}
ALLOWED_FIELDS = frozenset({"timestamp", *NUMERIC_RANGES})


def _number(value, field):
    try:
        result = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{field} must be numeric") from None
    if not isfinite(result):
        raise ValueError(f"{field} must be finite")
    lower, upper = NUMERIC_RANGES[field]
    if not lower <= result <= upper:
        raise ValueError(f"{field} outside accepted sanity range [{lower}, {upper}]")
    return result


def normalize_observations(rows, *, require_timestamp=False):
    """Return sanitized records and QC summary; reject malformed weather values.

    Unknown columns and metadata are discarded. Values are not silently
    clipped, imputed, interpolated, or converted between undocumented units.
    """
    if not isinstance(rows, (list, tuple)) or not rows:
        raise ValueError("rows must be a non-empty list")
    normalized = []
    issues = []
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError(f"row {index} must be an object")
        clean = {}
        if "timestamp" in row and row["timestamp"] not in (None, ""):
            clean["timestamp"] = parse_timestamp(row["timestamp"]).isoformat().replace("+00:00", "Z")
        elif require_timestamp:
            raise ValueError(f"row {index} is missing timestamp")
        for field in NUMERIC_RANGES:
            if field in row and row[field] not in (None, ""):
                clean[field] = _number(row[field], field)
        discarded = set(row) - ALLOWED_FIELDS
        if discarded:
            issues.append({"row": index, "code": "UNKNOWN_FIELDS_DISCARDED", "count": len(discarded)})
        if not clean:
            issues.append({"row": index, "code": "EMPTY_WEATHER_RECORD"})
        normalized.append(clean)

    timestamped = [r["timestamp"] for r in normalized if "timestamp" in r]
    if timestamped and len(timestamped) != len(normalized):
        issues.append({
            "row": None,
            "code": "PARTIAL_TIME_COVERAGE",
            "count": len(normalized) - len(timestamped),
        })
    return {
        "observations": normalized,
        "quality": {
            "record_count": len(normalized),
            "timestamped_record_count": len(timestamped),
            "issue_count": len(issues),
            "issues": issues,
        },
    }
