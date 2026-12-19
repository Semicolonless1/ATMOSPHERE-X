# ATMOSPHERE X

### Atmospheric Intelligence & Model Audit Engine

**Interactive weather telemetry workbench comparing physics-based numerical models (`ECMWF IFS`) against AI weather models (`ECMWF AIFS`) alongside real-time point diagnostics.**

* **Live Web Demo:** https://semicolonless1.github.io/ATMOSPHERE-X/
* **Licensing:** Free for personal & non-commercial research use only. Commercial use requires a separate paid license (see `LICENSE`).

---

## Disclaimer & Liability Notice (Use at Your Own Risk)

**ATMOSPHERE X is an experimental research and statistical telemetry tool provided strictly "AS-IS" without warranties of any kind.**

* This software does **not** constitute an official meteorological warning service, aviation/UAV flight clearance, construction safety approval, or financial/energy-trading advice.
* Model comparisons (`IFS` vs `AIFS`) and threshold checks are purely mathematical diagnostics—a divergence between models does not indicate which forecast is more accurate.
* **You assume all risks and sole responsibility** for any decisions, actions, or damages resulting from using this software or its outputs. Always consult official national meteorological agencies and certified professionals for operational decisions.

---

## What It Does

* **Interactive Global Map & Point Diagnostics:** Click any point on the street/topographic map or search by city/coordinates to inspect live surface temperature, 10m wind speed, 100m hub-height wind shear estimates, precipitation rate, and solar irradiance.
* **Four Sector Profiles:** Dynamically switches diagnostics and visual metrics across **Energy & Renewables**, **Aviation & UAV**, **AI Audit (`IFS` vs `AIFS`)**, and **Construction & Logistics**.
* **AI vs Physics Hotspot Audit:** Highlights global grid anomalies where `ECMWF AIFS` (AI) and `ECMWF IFS` (physics) diverge within the same forecast cycle.
* **JSON Telemetry Export:** Copy structured point metrics and provenance metadata directly to the clipboard.
* **Local Python Desktop & GRIB2 Workflow (`app/`):** Standalone Python/Tkinter inspector (`python app/atmosphere_x.py`) and local GRIB2 decoding pipelines (`scripts/`) for offline CSV/JSON and ECMWF research.

---

## Data Sources, Privacy & Licensing Compliance

* **ECMWF Open Data (`IFS` & `AIFS Single`):** Licensed under **Creative Commons Attribution 4.0 International (CC BY 4.0)**. Contains modified ECMWF Open Data.
* **Open-Meteo Weather API (Public Web Demo Only):** Used in the non-commercial browser preview to retrieve real-time point telemetry under **CC BY 4.0** (free tier strictly restricted to non-commercial use). Commercial deployments must disable Open-Meteo and rely exclusively on self-hosted `ECMWF Open Data` pipelines.
* **OpenStreetMap & Nominatim Geocoding:** Map tiles and on-demand city search are provided by **OpenStreetMap contributors** under **ODbL 1.0** (protected by client-side rate limiting; commercial deployments must use self-hosted or licensed tile/geocoding endpoints).
* **Leaflet (`v1.9.4`):** Licensed under **BSD-2-Clause**.
* **Privacy:** ATMOSPHERE X collects **zero personal data**, uses no tracking cookies or analytics, and stores no user data on any author-controlled server. In the public web preview, your browser connects directly to OpenStreetMap, Open-Meteo, and unpkg CDN solely to render map tiles and fetch weather for your selected coordinates. The local Python desktop app (`app/atmosphere_x.py`) runs 100% offline.

---

## Quick Start (Local Python Desktop Inspector)

Requires Python 3.10+ (standard library only, zero `pip` dependencies required for the core desktop inspector):

```bash
python app/atmosphere_x.py
```

---

## Licensing

* **Personal & Research Use:** Free of charge strictly for personal, educational, and non-commercial research purposes (see `LICENSE`).
* **Commercial Use:** Prohibited without a prior written Commercial License Agreement with the author (`@Semicolonless1`).
