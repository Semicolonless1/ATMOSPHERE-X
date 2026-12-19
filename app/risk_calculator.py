"""Transparent deterministic indicators; never a calibrated risk probability.

All thresholds must be explicitly supplied by the caller and justified for
its site, equipment, jurisdiction and operational procedure. No GO/NO-GO
decision is produced.
"""
from __future__ import annotations

from math import isfinite


def _finite(value, name):
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be numeric") from None
    if not isfinite(number):
        raise ValueError(f"{name} must be finite")
    return number


def threshold_check(value, threshold, *, direction="above", unit=""):
    """Compare one measured value with an explicit external limit.

    Returns EXCEEDS / WITHIN_LIMIT only. It does not infer safety or probability.
    """
    measured = _finite(value, "value")
    limit = _finite(threshold, "threshold")
    if direction not in ("above", "below"):
        raise ValueError("direction must be 'above' or 'below'")
    exceeded = measured > limit if direction == "above" else measured < limit
    return {
        "status": "EXCEEDS" if exceeded else "WITHIN_LIMIT",
        "measured": measured,
        "threshold": limit,
        "direction": direction,
        "unit": unit,
        "probability": None,
        "safety_clearance": None,
    }


def precipitation_rate_mm_h(amount_mm, interval_minutes):
    """Convert a documented interval accumulation to an average mm/hour rate."""
    amount = _finite(amount_mm, "amount_mm")
    interval = _finite(interval_minutes, "interval_minutes")
    if amount < 0:
        raise ValueError("amount_mm cannot be negative")
    if interval <= 0:
        raise ValueError("interval_minutes must be positive")
    return amount * 60.0 / interval


def bulk_wind_shear_kmh(lower_wind_kmh, upper_wind_kmh, layer_thickness_m):
    """Magnitude of vector shear requires directions; this is speed-difference only.

    The result is explicitly a scalar speed difference per vertical kilometre,
    not true vector wind shear or a turbulence diagnosis.
    """
    lower = _finite(lower_wind_kmh, "lower_wind_kmh")
    upper = _finite(upper_wind_kmh, "upper_wind_kmh")
    depth = _finite(layer_thickness_m, "layer_thickness_m")
    if min(lower, upper) < 0:
        raise ValueError("wind speeds cannot be negative")
    if depth <= 0:
        raise ValueError("layer_thickness_m must be positive")
    return abs(upper - lower) / (depth / 1000.0)
