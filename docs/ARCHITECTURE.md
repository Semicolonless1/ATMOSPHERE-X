# ATMOSPHERE X — Architecture

## 1. Current implementation boundary

The current application is deliberately local-only. The browser app (`index.html`) and desktop app (`app/atmosphere_x.py`) do not call remote APIs, load remote scripts/fonts, use analytics, or transmit selected files or results.

The desktop app uses Python's standard library and Tkinter. It reads a CSV/JSON dataset only after the user explicitly selects a local file and confirms that its license permits local processing. The confirmation is not stored. Embedded JSON metadata is ignored; the app does not retain the selected file path or collect personal details, identifiers, location or usage activity. It calculates descriptive statistics and can save a local text report. The browser app performs equivalent basic descriptive analysis inside the browser.

The timestamp is weather-observation metadata, not a user location or activity signal. The license confirmation is not a legal verification service and is not recorded. Users remain responsible for checking the actual license and permitted use. No meteorological datasets or model weights are bundled.

## 2. Intended architecture

### Local data intake

The current intake contract accepts:
- `temperature_c`: degrees Celsius;
- `wind_kmh`: kilometres per hour;
- `precipitation_mm`: millimetres;
- optional `humidity_pct`: percent;
- optional `timestamp`: ISO-8601 observation time (UTC assumed if timezone is absent);
- optional `pressure_hpa`: pressure in hPa;
- optional `wind_10m_kmh`, `wind_80m_kmh`, `wind_120m_kmh`, `wind_500m_kmh`: scalar wind speeds at named heights;
- optional `solar_radiation_w_m2`, `cloud_cover_pct`, `soil_moisture_pct`, `cape_j_kg`, `cin_j_kg`, `total_column_water_mm`: meteorological/environmental diagnostics with units encoded in field names.

Future adapters must be opt-in and local-first. No network adapter may be added unless the project requirements explicitly change and the data source's terms, transmission behaviour, retention, attribution and redistribution rights have been reviewed.

### Local data and engineering indicators

`app/data_engine.py` normalizes supported meteorological fields, applies broad sanity bounds, canonicalizes ISO-8601 timestamps and reports discarded unknown columns or incomplete time coverage. It never imputes, clips or silently converts undocumented units.

`app/risk_calculator.py` contains generic deterministic primitives: comparison against an explicitly supplied threshold, conversion of a documented precipitation accumulation to an hourly rate, and scalar wind-speed difference per vertical kilometre. These are not calibrated risk models. A threshold must come from an applicable standard, equipment limit or validated local procedure. No generic GO/NO-GO decision is produced.

### Deterministic analysis engine

The first pure-Python physics module is `app/atmosphere_engine.py`. It implements the Magnus saturation-vapour-pressure approximation, dew point, vapour-pressure deficit, and timestamp-window precipitation sums. The Magnus approximation is guarded to -40..60 °C and is intended for ordinary near-surface conditions. Rolling precipitation treats each row's precipitation as an increment at its timestamp; it does not interpolate missing periods or infer rainfall rates. These are diagnostics and aggregations, not flood thresholds or calibrated forecasts.

Analysis functions should be deterministic and independently testable. Every future calculation must define:
- inputs and expected units;
- equation or threshold source;
- assumptions and valid operating range;
- missing-data behaviour;
- tests with known examples and edge cases.

Proposed package boundaries:

```text
src/atmosphere_x/
  data/          # local file adapters and normalized schemas
  physics/       # unit-aware physical calculations
  indicators/    # transparent, versioned indicators
  modules/       # energy, UAV, infrastructure
  verification/  # hindcasts, baselines and skill metrics
  reporting/     # local reports and visualizations
```

The implemented equations and their validity assumptions are specified in [PHYSICS.md](PHYSICS.md).

## 3. Forecasting and hazard research

No forecasting engine or calibrated hazard probability is currently implemented. A future prediction system requires a defined target event, forecast lead time, archived operational forecasts or valid hindcasts, strict prevention of temporal/spatial leakage, simple baselines, held-out years/regions, and independent verification.

A descriptive statistic or threshold flag is not a forecast, probability, warning, or safety clearance.

## 4. Data provenance and licensing

Every dataset used in research should carry:
- provider and exact product/dataset;
- license identifier and link or archived license text;
- acquisition date and source version;
- attribution requirements;
- permitted local processing, modification, redistribution and commercial use;
- checksum where practical.

If terms are missing, ambiguous or incompatible with intended use, do not download or use the data. No data/model/dependency should be bundled until redistribution rights are confirmed.

## 5. Packaging and supply chain

The current desktop program is run from source using Python 3.10+ and Tkinter. It uses no third-party Python packages. Standalone installers are not yet produced. Packaging tools, build runners, signing tools and any downloaded build artifacts must undergo license and supply-chain review before adoption.

## 6. Verification protocol

1. Define target event and forecast lead time before examining results.
2. Build a simple baseline.
3. Prevent temporal and spatial leakage.
4. Evaluate on held-out years and regions.
5. Report false alarms, misses, precision/recall, calibration and lead time as appropriate.
6. Compare against official forecasts or operational baselines where possible.
7. Publish limitations and negative results.

## 7. Safety boundary

ATMOSPHERE X is not an official meteorological warning provider. No UAV flight clearance, crane permission, aviation decision or emergency action should be inferred from the current application. Operational modules require domain-specific validation, applicable standards and human authorization.

### Flash-flood precursor research module

`app/flash_flood_engine.py` computes configurable timestamp-window rainfall sums, sampling-coverage flags, CAPE/CIN/column-water tendencies and soil-moisture context. Rainfall is treated as a per-record increment; cumulative counters and instantaneous rates are not interchangeable. An expected sampling interval is needed before a window can be marked coverage-checked. Gaps, duplicate timestamps and missing window starts prevent a completeness claim. The module emits diagnostics only: it does not calculate a combined risk score, flood probability, forecast or warning.

### Flash-flood rule comparison

The offline validation module evaluates predeclared rainfall-only and compound threshold rules on the same labelled cases. It reports confusion-matrix counts and categorical verification metrics. It does not train or calibrate a model. Thresholds, target-event definition, lead time and evaluation split must be fixed independently; clustered time samples require event-level verification and uncertainty analysis.


### Geographic holdout verification

`evaluate_flash_flood_leave_one_region_out` evaluates the same predeclared rainfall-only and compound rules while holding out each geographic region in turn. Thresholds remain fixed; no fitting or training occurs. It reports per-region holdout and complementary development metrics and rejects episodes assigned to multiple regions. Region definitions, event labels and episode boundaries must be fixed independently of predictions. Geographic holdout does not guarantee statistical independence where catchments or storm systems overlap, and each fold should be reviewed separately.
