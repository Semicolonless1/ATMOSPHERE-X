# ATMOSPHERE X — Physics diagnostics v0.1

This document defines the first deterministic diagnostics implemented in `app/atmosphere_engine.py`. They are physical transformations of supplied observations, not forecasts or hazard thresholds.

## 1. Saturation vapour pressure

For near-surface air over liquid water, the implementation uses the Magnus approximation:

```text
e_s(T) = 6.1094 * exp(17.625 * T / (243.04 + T)) hPa
```

- `T`: air temperature in degrees Celsius.
- `e_s`: saturation vapour pressure in hPa.
- Guarded implementation range: -40 °C to +60 °C.

The guard prevents uncritical extrapolation beyond the intended operational range. This approximation is not a full moist-air equation of state and does not model ice-surface saturation.

## 2. Dew-point temperature

For relative humidity `RH` expressed as percent:

```text
gamma = ln(RH / 100) + 17.625 * T / (243.04 + T)
T_d   = 243.04 * gamma / (17.625 - gamma)
```

Dew point is defined here for `0 < RH <= 100%`. At exactly 0% RH, the mathematical limit is not a finite dew-point temperature, so the engine omits the dew-point result.

## 3. Vapour-pressure deficit

```text
VPD = e_s(T) * (1 - RH / 100)
```

VPD is returned in hPa for `0 <= RH <= 100%`. It is a measure of the difference between saturation and actual vapour pressure under the supplied temperature/RH approximation. It is not, by itself, a convective-initiation or severe-weather predictor.

## 4. Rolling precipitation accumulation

For a window of duration `W` ending at observation time `t`:

```text
P_W(t) = sum(P_i for observations with t - W <= t_i <= t)
```

The implementation sorts observations by timestamp and computes windows of 1, 3, 6 and 24 hours in the desktop report.

**Critical input assumption:** each `precipitation_mm` value is treated as an incremental amount assigned to its row's timestamp. The engine does not infer whether a provider's field is an interval total, cumulative counter, rate, or instantaneous estimate. The user must verify product semantics before interpreting results. Missing periods are not interpolated, and rainfall intensity is not inferred.

## 5. Timestamp coverage diagnostics

The engine reports observation count, unique timestamps, duplicate timestamp count, median positive sampling interval and largest positive gap. This is a coverage summary only. Without a provider-defined expected sampling interval, the engine cannot decide whether a gap represents missing data. Duplicate timestamps are reported, not silently merged.

## 6. Data and numerical safeguards

- Only finite numeric values are accepted by the physics functions.
- Negative precipitation and non-positive window lengths are rejected.
- ISO-8601 timestamps are normalized to UTC; naive timestamps are interpreted as UTC.
- No values are downloaded, enriched or sent to external services.
- Derived values are calculated locally from the selected weather observations.
- Personal metadata is excluded by the import allowlist.

## 7. What this module does not claim

These diagnostics do not provide:
- thunderstorm initiation or severity predictions;
- rainfall-rate estimates without interval semantics;
- soil saturation, runoff, catchment response or river discharge;
- flash-flood probabilities, return periods or warning thresholds;
- operational warnings or safety decisions.

Any future hazard indicator must be defined against a measurable target, tested against transparent baselines, evaluated on independent periods/regions, and calibrated before it can be described as predictive.
