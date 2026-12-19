# ECMWF live demo — local setup

This optional bridge makes the browser dashboard capable of displaying a 72-hour ECMWF IFS forecast. It runs on the user's own computer; it is not a hosted API.

## What it does

- Retrieves only the public ECMWF IFS operational forecast subset, at 0.25° grid resolution.
- Requests these published surface fields: 2t, 2d, 10u, 10v, 100u, 100v, 10fg, tcc, tp, mucape, tcw, ssrd and msl.
- Selects IFS forecast steps 0–72 hours at 3-hour intervals.
- On explicit request, retrieves AIFS Single for the **same initialization cycle** at 0–72 hours in 6-hour steps and compares coincident valid times against IFS.
- Downloads only the requested meteorological fields using ECMWF's official `ecmwf-opendata` client, with retries bounded to two attempts and a 10-second fallback delay.
- Decodes GRIB2 locally with ECMWF ecCodes and extracts the nearest grid point on the user's device.
- On request after a live forecast, decodes the native 0.25° IFS fields for 2t, 10u, 10v, tcc, tp and ssrd, then crops a 120 km geodesic-radius region locally. The map shows native model cells for forecast step +3 h; it does not spatially interpolate values.
- Converts units, calculates 10 m and 100 m wind speed, derives 10-to-100 m vector wind shear and 10 m wind direction from the vector components, derives relative humidity from temperature/dewpoint, differences accumulated precipitation into 3-hour increments, and converts accumulated solar radiation to a 3-hour mean W/m².
- Caches the global GRIB file locally for up to 30 minutes. The cache file contains global forecast fields, not the user's coordinates.

The regional map offers native-grid layers for 10 m wind vectors, 3-hour precipitation increments, 3-hour mean short-wave radiation and cloud cover. The +3 h timestamp and 0.25° grid spacing are shown; the view is a coordinate-grid visualization, not a street basemap or observed radar.

The connector includes an on-demand descriptive IFS-versus-AIFS Single comparison for 2 m temperature, 10 m wind, 6-hour precipitation totals and short-wave radiation. It does **not** compare GFS or ICON and does not provide 120 m wind, 80 m wind, 500 m wind, radar, terrain elevation, local warnings or ensemble probabilities. Do not infer these from 10 m or 100 m data.

## Privacy and network behavior

- The server binds only to `127.0.0.1`; it is not exposed to the LAN or public internet.
- The browser sends latitude/longitude only to the loopback server on the same device.
- The ECMWF requests contain model, forecast steps, cycle date/time and parameter names. They do **not** contain latitude, longitude, city name, user files, or analysis results.
- The server extracts the nearest grid point and crops the regional grid locally from the downloaded global GRIB2 fields. The browser sends the coordinates only to the loopback /api/regional-grid endpoint; the provider request remains global and coordinate-independent.
- Request paths are not written to server logs. There are no analytics, accounts, identifiers, telemetry or location history.
- ECMWF will still receive ordinary network traffic and can see the connecting IP address. This is not an anonymity guarantee.
- The bridge has no geocoder. Enter coordinates directly; do not assume arbitrary city-name lookup is supported.

## Licence and commercial-use review

### Meteorological data

The exact IFS parameters above are listed in ECMWF's public Open Data catalogue. The no-charge public subset is available under CC BY 4.0 and ECMWF Terms of Use, permitting commercial use and redistribution with attribution. This implementation uses the ECMWF public endpoint through the official client and does not request paid catalogue products, MARS, ECPDS delivery, or a service agreement.

Official references:
- Catalogue and parameter list: https://www.ecmwf.int/en/forecasts/datasets/open-data
- AIFS machine-learning data and access: https://confluence.ecmwf.int/spaces/DAC/pages/738041086/ECMWF+open+data+AIFS+machine-learning+data
- Technical access documentation: https://confluence.ecmwf.int/display/DAC/ECMWF+open+data%3A+real-time+forecasts+from+IFS+and+AIFS
- ECMWF attribution terms: https://apps.ecmwf.int/datasets/licences/general/
- CC BY 4.0: https://creativecommons.org/licenses/by/4.0/

The application displays ECMWF's service attribution, source, CC BY 4.0 link and disclaimer. It also indicates the transformations applied to the original fields.

### Model-audit interpretation

IFS runs are compared with AIFS Single from the exact same initialization cycle. AIFS provides 6-hourly output, so the comparison uses common 6-hour valid times only. IFS 3-hour precipitation increments are summed into matching 6-hour totals; 3-hour radiation means are averaged to the same 6-hour period. The dashboard reports absolute forecast disagreement, not model accuracy, confidence or probability. Neither model is treated as ground truth.

### Software dependencies

The connector imports two optional third-party packages. They are not bundled in the repository and are not installed automatically.

| Component | Reviewed version | Licence | Use |
|---|---:|---|---|
| ecmwf-opendata | 0.3.35 | Apache-2.0 | Selective retrieval of public ECMWF fields |
| ecCodes Python | 2.50.1 | Apache-2.0 | GRIB2 decoding and nearest-grid-point extraction |
| multiurl | 0.3.9 | Apache-2.0 | Dependency of ecmwf-opendata |
| requests | transitive | Apache-2.0 | HTTP transport used by multiurl |
| tqdm | transitive | MIT / MPL-2.0 | Download progress support |
| pytz | transitive | MIT | Time-zone support |
| python-dateutil | transitive | BSD-3-Clause | Date parsing support |
| eccodeslib | 2.50.2.38 (platform wheel) | Apache-2.0 | Binary ecCodes library supplied for supported platforms |

Primary licence references:
- https://github.com/ecmwf/ecmwf-opendata
- https://github.com/ecmwf/multiurl
- https://github.com/ecmwf/eccodes-python
- https://pypi.org/project/eccodeslib/
- https://requests.readthedocs.io/en/latest/
- https://github.com/tqdm/tqdm
- https://github.com/stub42/pytz
- https://github.com/dateutil/dateutil
- https://github.com/certifi/python-certifi
- https://github.com/Ousret/charset_normalizer
- https://github.com/kjd/idna
- https://github.com/urllib3/urllib3

All listed package licences permit commercial use subject to their terms. Retain copyright and licence notices when redistributing; for MPL-2.0 components, preserve the licence notice and meet its source-availability terms for any modified covered files. The exact transitive package versions and platform wheel contents are selected by the user's package manager; re-run a dependency/licence audit and security review before shipping a bundled installer or production deployment. The repository does not bundle these packages or their binaries.

## Manual installation

Use a virtual environment. Nothing is installed by the application itself.

```bash
python -m venv .venv
```

Activate it, then install the reviewed direct dependencies:

```bash
python -m pip install ecmwf-opendata==0.3.35 eccodes==2.50.1
```

The installer resolves transitive dependencies. Review the resolved environment before commercial redistribution. Check ecCodes availability:

```bash
python -m eccodes selfcheck
```

## Run

From the repository root:

```bash
python app/ecmwf_local_server.py
```

Open the local address printed by the server (default `http://127.0.0.1:8765/`). Enter latitude and longitude and choose **ANALIZUJ PROGNOZĘ ECMWF**. For the model comparison, choose **PORÓWNAJ IFS VS AIFS**; the AIFS file is downloaded only when requested.

The first retrieval can take longer than three seconds. Later IFS requests reuse the local GRIB cache for up to 30 minutes. The first IFS/AIFS audit also downloads and caches the matching AIFS cycle. ECMWF data are released according to the operational dissemination schedule; a newly completed model run may not yet be available.

## Data interpretation limits

- IFS is a deterministic forecast, not an observation or warning.
- 0.25° grid spacing is not street-level precision. The returned nearest grid point and distance are displayed.
- Wind at 100 m is not wind at 120 m. Do not extrapolate without a validated vertical-profile method.
- IFS total precipitation is accumulated in metres; the connector differences successive steps and multiplies by 1,000 to produce 3-hour mm increments. AIFS total precipitation is in kg m⁻² (numerically equivalent to mm), so its 6-hour increments are not multiplied. Both are assigned to their interval-ending forecast timestamps. Rolling windows use an exclusive lower time boundary. The first step is zero at initialization.
- IFS total cloud cover is a 0–1 fraction and is converted to percent; AIFS total cloud cover is already in percent and is not rescaled.
- Surface short-wave radiation is accumulated; the connector differences it and divides by 10,800 seconds to produce a 3-hour mean.
- Relative humidity is derived from 2 m temperature and dewpoint with a Magnus approximation.
- Threshold diagnostics remain transparent heuristics. They are not calibrated risk probabilities, safety approvals, or certified operational decisions.
- No AI copilot, radar layer, map tile service or other paid/non-free service is included.
