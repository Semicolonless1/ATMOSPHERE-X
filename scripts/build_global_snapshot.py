#!/usr/bin/env python3
"""Build a coordinate-independent global ECMWF IFS snapshot for GitHub Pages."""
from __future__ import annotations

import json
import math
import os
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import eccodes
from ecmwf.opendata import Client

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "data" / "global-forecast.json"
PARAMS = ["2t", "10u", "10v", "tcc", "tp", "ssrd"]
STEPS = [0, 3]
STRIDE = 4  # Publish a ~1 degree global display grid from the native 0.25 degree fields.


def build() -> dict:
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)  # GitHub Pages serves this directory as a static asset.
    fd, temporary_name = tempfile.mkstemp(prefix="atmosphere-x-", suffix=".grib2")
    os.close(fd)
    temporary = Path(temporary_name)
    try:
        client = Client(
            source="ecmwf", model="ifs", resol="0p25",
            maximum_retries=2, retry_after=10,
        )
        client.retrieve(
            type="fc", stream="oper", levtype="sfc",
            step=STEPS, param=PARAMS, target=str(temporary),
        )

        required = {
            ("2t", 3), ("10u", 3), ("10v", 3), ("tcc", 3),
            ("tp", 0), ("tp", 3), ("ssrd", 0), ("ssrd", 3),
        }
        arrays = {}
        latitudes = longitudes = None
        ni = None
        run_time = None
        with temporary.open("rb") as stream:
            while True:
                gid = eccodes.codes_grib_new_from_file(stream)
                if gid is None:
                    break
                try:
                    key = (
                        str(eccodes.codes_get(gid, "shortName")),
                        int(eccodes.codes_get(gid, "endStep")),
                    )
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

        if latitudes is None or longitudes is None or run_time is None or not ni:
            raise RuntimeError("Missing ECMWF global grid metadata")
        if len(latitudes) != len(longitudes) or len(latitudes) % ni:
            raise RuntimeError("Invalid ECMWF global grid dimensions")
        if any(key not in arrays for key in required):
            missing = sorted(required.difference(arrays))
            raise RuntimeError(f"Incomplete ECMWF fields: {missing}")
        if any(len(values) != len(latitudes) for values in arrays.values()):
            raise RuntimeError("Inconsistent ECMWF field dimensions")

        fields = [
            ("2t", 3), ("10u", 3), ("10v", 3), ("tcc", 3),
            ("tp", 0), ("tp", 3), ("ssrd", 0), ("ssrd", 3),
        ]
        cells = []
        nj = len(latitudes) // ni
        for row in range(0, nj, STRIDE):
            row_indices = range(row, min(row + STRIDE, nj))
            for col in range(0, ni, STRIDE):
                col_indices = range(col, min(col + STRIDE, ni))
                block_indices = [r * ni + c for r in row_indices for c in col_indices]
                index = block_indices[0]
                values = [float(arrays[key][index]) for key in fields]
                if not all(math.isfinite(v) and abs(v) < 1e10 for v in values):
                    continue
                temp_k, u10, v10, cloud, rain0, rain3, solar0, solar3 = values
                speed = math.hypot(u10, v10) * 3.6
                direction = (math.degrees(math.atan2(-u10, -v10)) + 360.0) % 360.0

                block_winds = []
                block_rains = []
                for block_index in block_indices:
                    bu = float(arrays[("10u", 3)][block_index])
                    bv = float(arrays[("10v", 3)][block_index])
                    br0 = float(arrays[("tp", 0)][block_index])
                    br3 = float(arrays[("tp", 3)][block_index])
                    if not all(math.isfinite(v) and abs(v) < 1e10 for v in (bu, bv, br0, br3)):
                        continue
                    block_winds.append(math.hypot(bu, bv) * 3.6)
                    block_rains.append(max(0.0, br3 - br0) * 1000.0)
                if not block_winds or not block_rains:
                    continue

                lat_center = sum(float(latitudes[r * ni + col]) for r in row_indices) / len(row_indices)
                lon_center = sum(float(longitudes[row * ni + c]) for c in col_indices) / len(col_indices)
                cells.append([
                    round(lat_center, 2),
                    round((lon_center + 180.0) % 360.0 - 180.0, 2),
                    round(temp_k - 273.15, 1),
                    round(speed, 1),
                    round(direction, 0),
                    round(max(0.0, rain3 - rain0) * 1000.0, 2),
                    round(max(0.0, solar3 - solar0) / 10800.0, 1),
                    round(max(0.0, min(100.0, cloud * 100.0)), 1),
                    round(max(block_winds), 1),
                    round(max(block_rains), 2),
                ])

        if not cells:
            raise RuntimeError("No valid ECMWF global cells")
        return {
            "schema": "atmosphere-x.global-grid.v1",
            "source": "ECMWF IFS Open Data",
            "model": "IFS deterministic (oper)",
            "forecast_run_utc": run_time.isoformat(),
            "valid_time_utc": (run_time + timedelta(hours=3)).isoformat(),
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "native_resolution": "0.25 degree",
            "display_sampling": "approximately 1 degree",
            "sampling_stride": STRIDE,
            "columns": [
                "lat", "lon", "temperature_c", "wind_10m_kmh",
                "wind_direction_deg", "precipitation_mm_3h",
                "solar_mean_w_m2_3h", "cloud_cover_pct",
                "wind_10m_kmh_max", "precipitation_mm_3h_max",
            ],
            "cells": cells,
            "cell_count": len(cells),
            "spatial_method": "Approximately 1 degree blocks: central representative sample plus maximum pooling of 10 m wind and 3-hour precipitation over each native 0.25 degree block; no interpolation.",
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
            "modifications": (
                "Global native 0.25 degree fields grouped into approximately 1 degree "
                "blocks; central representative values retained, local maximum 10 m wind "
                "and 3-hour precipitation calculated for each block; units converted; "
                "accumulated precipitation and radiation differenced to three-hour increments/means."
            ),
        }
    finally:
        temporary.unlink(missing_ok=True)


def main() -> None:
    snapshot = build()
    temporary_output = OUTPUT.with_suffix(".json.tmp")
    temporary_output.write_text(
        json.dumps(snapshot, separators=(",", ":"), ensure_ascii=False),
        encoding="utf-8",
    )
    temporary_output.replace(OUTPUT)
    print(
        f"Wrote {OUTPUT} ({snapshot['cell_count']} cells; "
        f"valid {snapshot['valid_time_utc']})"
    )


if __name__ == "__main__":
    main()
