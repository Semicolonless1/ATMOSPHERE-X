# ATMOSPHERE X — Local engineering indicators v0.1

This note specifies the deterministic primitives in `app/data_engine.py` and `app/risk_calculator.py`. They are engineering calculations, not validated sector risk models.

## Data normalization

The local normalizer accepts only an explicit meteorological allowlist. It discards all unknown columns, including personal metadata. Numeric values must be finite and within broad sanity bounds. These bounds detect implausible input; they are not climatological limits or proof of measurement correctness.

No automatic unit conversion, clipping, imputation, interpolation, deduplication or source inference is performed. ISO-8601 timestamps are normalized to UTC. If a timestamp is absent, it remains absent unless the caller requires it.

## Explicit threshold comparison

`threshold_check(value, threshold, direction)` compares a supplied value with a supplied limit and returns `EXCEEDS` or `WITHIN_LIMIT`.

The caller must supply a threshold whose origin is known and appropriate for the location, equipment, jurisdiction and task. The result deliberately contains neither a probability nor a safety clearance. A comparison is not a forecast and cannot independently authorize an operation.

## Precipitation rate

For an accumulation (P) measured over a known interval (Delta t) in minutes:

```text
R [mm/h] = P [mm] * 60 / Δt [min]
```

The conversion is valid only when the source value is an accumulation over that exact interval. It must not be applied to cumulative counters, instantaneous rates or values with unknown temporal semantics.

## Vertical wind speed difference

For two scalar wind speeds measured at heights (z_1) and (z_2):

```text
G = |V(z2) - V(z1)| / (|z2 - z1| / 1000)
```

The output is a scalar speed difference in km/h per vertical kilometre. It is **not vector wind shear**, because wind direction is not included. It is not a turbulence metric and must not be used as an aviation/UAV clearance.

## Not implemented

These primitives do not calculate:
- PV or wind-farm generation forecasts;
- turbine icing probability;
- aviation turbulence, icing or wind shear in the operational sense;
- crane or drone GO/NO-GO decisions;
- freezing-rain or road-ice probability;
- calibrated flood probability or warning thresholds;
- model forecast skill or the accuracy of ECMWF/Open-Meteo products.

Each sector module requires its own documented physical model, source-specific units, applicable standards, independently validated thresholds and held-out verification. Until then, results remain diagnostics only.

## Flash-flood precursor diagnostics (research stage)

`app/flash_flood_engine.py` adds local diagnostics for explicitly timestamped records:
- rolling rainfall sums for configurable windows, assuming each `precipitation_mm` is a per-record increment at that timestamp;
- optional sampling-coverage checks when the expected interval is supplied;
- CAPE, CIN and total-column-water tendencies between consecutive available samples;
- soil moisture retained as contextual state, not converted into a risk score.

Windows without adequate start coverage, with excessive gaps, or with duplicate timestamps are marked incomplete. If no expected sampling interval is supplied, coverage is `UNKNOWN`. Large temporal gaps suppress tendency calculations when an expected interval is configured.

No combined score, universal threshold, event probability, forecast or warning is produced. These diagnostics are research inputs only; rainfall semantics and source units must be verified before interpretation.

## Comparative flash-flood rule evaluation

The offline evaluator compares a fixed rainfall-only rule with a fixed compound rule on identical labelled samples. The compound rule requires rainfall exceedance plus a configurable number of secondary threshold hits, such as CAPE tendency, column-water tendency or soil moisture. It reports confusion counts, precision, recall, specificity, false-alarm ratio, critical success index and F1.

Thresholds and their provenance must be supplied by the researcher before evaluation. The function does not fit thresholds or probabilities. It cannot prove thresholds were frozen before labels were inspected. Samples must use a consistent event definition, lead time, spatial unit and sampling policy. Row-level metrics do not account for dependence between time steps or repeated samples from the same storm. When `episode_ids` are supplied, the evaluator additionally reports episode-level metrics: all rows in an episode must share one binary label, and any prediction within the episode counts as one episode hit. This prevents a long storm with many time rows from being counted as many independent events. Episode boundaries must be defined independently of predictions; the aggregation rule can still hide timing errors within an episode. Independent-event and held-out-region/year evaluation remains necessary.


### Chronological holdout protocol

`evaluate_flash_flood_chronological_holdout` partitions timestamped samples into an earlier development period and a later holdout period using a declared cutoff. It requires timezone-aware ISO-8601 timestamps, episode IDs, and a declared threshold-freeze time no later than the cutoff. An episode crossing the cutoff is rejected rather than split, preventing samples from the same labelled storm from leaking across partitions. Both partitions are evaluated with the same fixed rules and episode-level aggregation.

This is a guardrail, not proof of an unbiased experiment: software cannot establish whether a researcher actually inspected holdout labels before freezing thresholds. The holdout should remain sealed until all choices are fixed. A temporal holdout also does not replace testing on independent regions, climates or years. The development partition is reported for context; it must not be used to claim generalization.


### Geographic holdout protocol

`evaluate_flash_flood_leave_one_region_out` holds out each predeclared region in turn and reports categorical metrics for that region alongside the remaining regions. It requires aligned episode and region identifiers and rejects an episode assigned to multiple regions. The rainfall and compound thresholds are supplied unchanged: this function does not fit thresholds or train a model, so it is a geographic verification protocol for fixed rules rather than a conventional train/test machine-learning loop. Regions must be scientifically meaningful and defined before outcome review. Spatially overlapping catchments, shared storm systems and small region counts can undermine independence; every fold must be inspected separately. No averaged score alone establishes transferability.


## Browser demo: flash-flood diagnostic panel

The offline browser demo exposes a deliberately transparent research panel. It can display trailing 1-, 3- and 6-hour precipitation sums only after the user confirms that `precipitation_mm` is a per-record increment assigned to that timestamp. This confirmation is reset to unconfirmed for every imported file; the built-in synthetic sample is known by construction to use per-record increments.

The browser panel requires a timestamp on every record and a positive expected sampling interval before it reports rainfall-window coverage or tendencies. Coverage is marked incomplete when the window start is not represented within 1.5 expected intervals, a duplicate timestamp exists, fewer than two records are available, or a gap exceeds 1.5 expected intervals. It does not fill gaps. With the default one-hour synthetic sample interval, the default expected interval is 60 minutes.

CAPE, CIN and total-column-water changes are calculated from the latest record and the immediately preceding available value, only when their timestamp separation is positive and no greater than 1.5 expected intervals. Changes are shown as raw difference per record and normalized change per hour. Missing or widely separated values are not interpolated.

These are descriptive diagnostics only. The browser demo does not calculate calibrated event probabilities, forecast skill, false-alarm rates or lead time. Threshold hits in the demonstration are not independent events and must not be interpreted as validated flood risk.
