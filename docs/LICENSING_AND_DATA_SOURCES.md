# Commercial-use data and dependency policy

Last reviewed: 2026-12-15

This document defines the eligibility gate for any weather data source or software dependency added to the ATMOSPHERE X public demo. "The data is CC BY" does **not** by itself mean that a particular API endpoint may be used for free in a commercial service. Dataset rights, API/service terms, access charges, redistribution rights and attribution must all be checked separately.

## Current implementation status

- The browser UI remains a static page; the optional live path uses a Python server bound to 127.0.0.1.
- After an explicit user action, the local bridge downloads selected global ECMWF IFS fields and, for model audit, AIFS Single fields from the same initialization cycle. GRIB2 decoding and nearest-grid-point extraction happen locally.
- No geocoder, remote map tiles, CDN scripts, analytics or telemetry has been added.
- The demo provides a 72-hour IFS point forecast and a descriptive IFS-versus-AIFS disagreement audit at common 6-hour valid times. It does not provide GFS/ICON comparison, radar, street-level forecasts or calibrated safety decisions.
- Imported CSV/JSON files are processed in the browser. The person supplying a file is responsible for ensuring that its source licence permits the intended commercial use and redistribution/processing.
- Synthetic sample data is illustrative and must never be represented as observed or forecast weather.

## Data-source decisions

### Eligible in principle: ECMWF Open Data public subset

ECMWF states that a subset of real-time IFS and AIFS forecast data is made available free of charge under CC BY 4.0, subject to the ECMWF Terms of Use. Commercial use and redistribution are permitted for that open subset when attribution is supplied.

Official references:
- https://www.ecmwf.int/en/forecasts/datasets/open-data
- https://apps.ecmwf.int/datasets/licences/general/
- https://creativecommons.org/licenses/by/4.0/

Required service attribution, to be displayed prominently wherever ECMWF-derived output is presented:

" This service is based on data and products of the European Centre for Medium-Range Weather Forecasts (ECMWF). "

Also include:
- Copyright: © [year] European Centre for Medium-Range Weather Forecasts (ECMWF)
- Source: https://www.ecmwf.int
- Licence: CC BY 4.0 — https://creativecommons.org/licenses/by/4.0/
- ECMWF disclaimer: ECMWF accepts no liability for errors or omissions, data availability, or loss or damage arising from use.
- State when data has been modified.

**Scope restriction:** only files explicitly present in the public, no-charge ECMWF Open Data catalogue are eligible. Do not access restricted products, paid services, MARS, Advanced Web Services, or any service requiring a service agreement, service charge or special approval. Re-check the catalogue, parameter availability, terms and delivery route immediately before implementation. The CC BY licence does not waive separate service/access conditions.

**Engineering status:** an optional local connector is implemented in app/ecmwf_local_server.py using the public ECMWF endpoint and official ecmwf-opendata client. It requests a documented allowlist of public IFS surface fields and, for the model audit, AIFS Single fields from the same initialization cycle; it decodes GRIB2 locally with ecCodes and applies explicit unit/accumulation conversions. Setup, dependency licence review, attribution and known limitations are documented in docs/ECMWF_LIVE_SETUP.md. The bridge has not yet been run against live data in this development session; do not claim runtime validation until it has been exercised.

### Excluded from the free commercial demo: Open-Meteo Free API

The Open-Meteo data licence is CC BY 4.0, but its Free API terms limit the free service to non-commercial use. Open-Meteo explicitly classifies commercial products and promotional activities as commercial use and directs those uses to paid plans.

Official references:
- https://open-meteo.com/en/terms
- https://open-meteo.com/en/pricing
- https://github.com/open-meteo/open-meteo

Decision: do not call the Free API from this commercial demo. Reconsider only if a commercial API licence/plan is obtained or written permission explicitly covers the intended use.

### Other providers

Do not add NOAA, DWD/ICON, national meteorological services, geocoding providers, radar feeds, map tiles or model endpoints merely because a dataset appears publicly downloadable. Each specific product and access method requires its own current licence/terms review, including attribution, commercial use, redistribution, rate limits and service charges.

## Software dependency policy

No remote CDN or runtime dependency may be introduced without a version-pinned licence review and inclusion of the relevant notices.

Potentially acceptable libraries after exact-version review:
- Plotly.js: MIT; preserve copyright and licence notice.
- Leaflet: BSD-2-Clause; preserve copyright, conditions and disclaimer.

Official licence references:
- https://github.com/plotly/plotly.js/blob/main/LICENSE
- https://github.com/Leaflet/Leaflet/blob/main/LICENSE

A permissive library licence does not grant rights to map tiles, imagery, fonts, datasets or hosted services used alongside that library. Prefer locally vendored, audited assets; do not use external CDNs.

## Mandatory release checklist

Before enabling any live data path:

1. Record the exact provider, product/model, variables, endpoint and retrieval method.
2. Save the current official dataset licence and service/API terms in the release audit.
3. Confirm that both the data licence and the access method permit free commercial use, including the planned redistribution and derived outputs.
4. Confirm whether attribution, disclaimers, share-alike or source-code obligations apply; implement them visibly.
5. Check every parser, decoder, charting, mapping and geocoding dependency and its transitive dependencies.
6. Confirm that no paid catalogue, account-only service, API key, metered endpoint or service agreement is used.
7. Test network behavior and ensure only the minimum user-entered query necessary for the requested weather retrieval is transmitted. No analytics, identifiers, profiles, location history or telemetry.
8. Keep deterministic diagnostics separate from forecasts and do not label heuristic thresholds as calibrated risk probabilities or safety decisions.

If any item is uncertain, the integration stays disabled.

## Important product/legal boundary

ATMOSPHERE X's repository licence remains MIT. Data licences do not automatically change the repository licence. Do not replace MIT with AGPL, and do not describe the product as AGPL, unless the maintainers separately make and document that licensing decision. This policy is an engineering compliance checklist, not legal advice.
