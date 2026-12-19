#!/usr/bin/env python3
"""Build a compressed 72-hour, six-hourly ECMWF IFS global time series."""
from __future__ import annotations

import gzip
import json
import math
import os
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import eccodes
from ecmwf.opendata import Client

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "data" / "global-forecast-series.json.gz"
STEPS = list(range(0, 73, 6))
VALID_STEPS = STEPS
PARAMS = ["2t", "10u", "10v", "100u", "100v", "tcc", "tp", "ssrd"]
STRIDE = 4


def build() -> dict:
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix="atmosphere-x-series-", suffix=".grib2")
    os.close(fd)
    path = Path(name)
    try:
        Client(
            source="ecmwf", model="ifs", resol="0p25",
            maximum_retries=2, retry_after=10,
        ).retrieve(
            type="fc", stream="oper", levtype="sfc",
            step=STEPS, param=PARAMS, target=str(path),
        )

        required = {(p, step) for p in ("2t", "10u", "10v", "100u", "100v", "tcc") for step in VALID_STEPS}
        required |= {("tp", step) for step in STEPS}
        required |= {("ssrd", step) for step in STEPS}
        arrays: dict[tuple[str, int], object] = {}
        latitudes = longitudes = None
        ni = None
        run_time = None
        with path.open("rb") as stream:
            while True:
                gid = eccodes.codes_grib_new_from_file(stream)
                if gid is None:
                    break
                try:
                    key = (str(eccodes.codes_get(gid, "shortName")),
                           int(eccodes.codes_get(gid, "endStep")))
                    if key not in required or key in arrays:
                        continue
                    if latitudes is None:
                        latitudes = eccodes.codes_get_array(gid, "latitudes")
                        longitudes = eccodes.codes_get_array(gid, "longitudes")
                        ni = int(eccodes.codes_get(gid, "Ni"))
                        date = int(eccodes.codes_get(gid, "dataDate"))
                        time = int(eccodes.codes_get(gid, "dataTime"))
                        run_time = datetime.strptime(
                            f"{date:08d}{time:04d}", "%Y%m%d%H%M"
                        ).replace(tzinfo=timezone.utc)
                    arrays[key] = eccodes.codes_get_array(gid, "values")
                finally:
                    eccodes.codes_release(gid)

        if latitudes is None or longitudes is None or not ni or run_time is None:
            raise RuntimeError("Missing ECMWF global grid metadata")
        if len(latitudes) != len(longitudes) or len(latitudes) % ni:
            raise RuntimeError("Invalid ECMWF global grid dimensions")
        missing = sorted(required.difference(arrays))
        if missing:
            raise RuntimeError(f"Incomplete 72-hour ECMWF fields: {missing[:12]}")
        if any(len(v) != len(latitudes) for v in arrays.values()):
            raise RuntimeError("Inconsistent ECMWF field dimensions")

        nj = len(latitudes) // ni
        frames = []
        for step in VALID_STEPS:
            cells = []
            for row in range(0, nj, STRIDE):
                row_indices = range(row, min(row + STRIDE, nj))
                for col in range(0, ni, STRIDE):
                    col_indices = range(col, min(col + STRIDE, ni))
                    indices = [r * ni + c for r in row_indices for c in col_indices]
                    idx = indices[0]
                    vals = [float(arrays[(p, step)][idx]) for p in ("2t", "10u", "10v", "100u", "100v", "tcc")]
                    rain_now = float(arrays[("tp", step)][idx])
                    rain_prev = float(arrays[("tp", step - 6)][idx]) if step > 0 else rain_now
                    solar_now = float(arrays[("ssrd", step)][idx])
                    solar_prev = float(arrays[("ssrd", step - 6)][idx]) if step > 0 else solar_now
                    all_values = vals + [rain_now, rain_prev, solar_now, solar_prev]
                    if not all(math.isfinite(v) and abs(v) < 1e10 for v in all_values):
                        continue
                    temp_k, u10, v10, u100, v100, cloud = vals
                    speed = math.hypot(u10, v10) * 3.6
                    direction = (math.degrees(math.atan2(-u10, -v10)) + 360.0) % 360.0
                    shear = math.hypot(u100 - u10, v100 - v10) * 3.6
                    rain_mm = max(0.0, rain_now - rain_prev) * 1000.0
                    solar_mean = max(0.0, solar_now - solar_prev) / 21600.0
                    lat = sum(float(latitudes[r * ni + col]) for r in row_indices) / len(row_indices)
                    lon = sum(float(longitudes[row * ni + c]) for c in col_indices) / len(col_indices)
                    cells.append([
                        round(lat, 2), round((lon + 180.0) % 360.0 - 180.0, 2),
                        round(temp_k - 273.15, 1), round(speed, 1), round(direction, 0),
                        round(shear, 1), round(rain_mm, 2), round(max(0.0, min(100.0, cloud * 100.0)), 1),
                        round(solar_mean, 1),
                    ])
            if not cells:
                raise RuntimeError(f"No valid global cells at forecast step +{step}h")
            frames.append({
                "step_hours": step,
                "valid_time_utc": (run_time + timedelta(hours=step)).isoformat(),
                "cells": cells,
                "cell_count": len(cells),
            })

        return {
            "schema": "atmosphere-x.global-series.v1",
            "source": "ECMWF IFS Open Data",
            "model": "IFS deterministic (oper)",
            "forecast_run_utc": run_time.isoformat(),
            "native_resolution": "0.25 degree",
            "display_sampling": "approximately 1 degree",
            "sampling_stride": STRIDE,
            "columns": [
                "lat", "lon", "temperature_c", "wind_10m_kmh",
                "wind_direction_deg", "wind_shear_10_100_kmh", "precipitation_mm_6h",
                "cloud_cover_pct", "solar_mean_w_m2_6h",
            ],
            "time_step_hours": 6,
            "forecast_horizon_hours": 72,
            "frames": frames,
            "attribution": (
                "This service is based on data and products of the European "
                "Centre for Medium-Range Weather Forecasts (ECMWF)."
            ),
            "copyright": f"© {run_time.year} European Centre for Medium-Range Weather Forecasts (ECMWF)",
            "licence": "CC BY 4.0",
            "licence_url": "https://creativecommons.org/licenses/by/4.0/",
            "source_url": "https://www.ecmwf.int/en/forecasts/datasets/open-data",
            "terms_url": "https://apps.ecmwf.int/datasets/licences/general/",
            "disclaimer": (
                "ECMWF does not accept any liability whatsoever for any error "
                "or omission in the data, their availability, or for any loss "
                "or damage arising from their use."
            ),
            "spatial_method": (
                "Native 0.25 degree fields sampled at the first grid point of "
                "each approximately 1 degree block; no interpolation. "
                "Precipitation and radiation are calculated as six-hour increments/means."
            ),
            "modifications": (
                "Forecast fields sampled to an approximately 1 degree global grid; "
                "temperature and cloud units converted; wind speed and direction derived "
                "from 10 m vector components; accumulated precipitation and radiation "
                "differenced into six-hour increments/means."
            ),
        }
    finally:
        path.unlink(missing_ok=True)


def main() -> None:
    payload = build()
    temporary = OUTPUT.with_suffix(".json.gz.tmp")
    with temporary.open("wb") as raw:
        with gzip.GzipFile(fileobj=raw, mode="wb", mtime=0, compresslevel=9) as compressed:
            compressed.write(json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))
    temporary.replace(OUTPUT)
    print(f"Wrote {OUTPUT} ({len(payload['frames'])} frames; +{payload['forecast_horizon_hours']}h)")


if __name__ == "__main__":
    main()
