# ATMOSPHERE X — Documentation

ATMOSPHERE X is an experimental, local-only tool for descriptive analysis of meteorological datasets. The current version is not a forecasting model or warning system.

## Application scope

- Browser interface: `index.html`.
- Desktop application: `app/atmosphere_x.py` (Python 3.10+ and Tkinter).
- Local CSV and JSON files only.
- Descriptive statistics for temperature, wind, precipitation and optional humidity.
- Local text-report export in the desktop app.

## Strict no-user-data policy

ATMOSPHERE X does not collect user data. It has no accounts, profiles, identifiers, telemetry, analytics, tracking, cookies or API connections. It does not transmit files, results or device information.

Importers use a strict allowlist of meteorological fields. All other columns, JSON metadata, names, email addresses and identifiers are discarded. Processing is local. The license confirmation is a one-time prompt and is not stored.

See the [privacy policy](PRIVACY.md) and [security policy](../SECURITY.md).

## Dataset format

Required numeric fields:
- `temperature_c` — degrees Celsius;
- `wind_kmh` — km/h;
- `precipitation_mm` — mm.

Optional meteorological fields: `humidity_pct` — percent, `timestamp` — ISO-8601 observation time, and `pressure_hpa` — hPa. All other columns, including personal metadata, are discarded.

## Physics core

  `app/atmosphere_engine.py` provides deterministic saturation vapour pressure, dew point, vapour-pressure deficit and rolling precipitation sums over time windows. Each precipitation value is treated as an increment at its observation timestamp. Missing periods are not interpolated. These are diagnostics, not flood thresholds or forecasts.

## Local tests

```bash
python -m unittest discover -s tests -v
```

Tests require no external services or additional packages. Hosted CI and remote builds are not used.

## Limitations

The application calculates descriptive statistics only. It does not produce forecasts, probabilities, warnings or safety clearances. Users must verify dataset licensing and permitted use before importing data.

See the [architecture](ARCHITECTURE.md), [build instructions](../packaging/BUILDING.md) and [README](../README.md).


Equations, validity ranges and calculation assumptions are documented in [the physics notes](PHYSICS.md).
