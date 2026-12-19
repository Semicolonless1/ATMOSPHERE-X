#!/usr/bin/env python3
"""Build a same-cycle global IFS vs AIFS Single disagreement snapshot."""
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
OUTPUT = ROOT / "data" / "global-model-audit.json"
PARAMS = ["2t", "10u", "10v", "tcc", "tp", "ssrd"]
STEPS = [0, 6]
STRIDE = 4


def retrieve(model: str, run_time: datetime | None = None) -> tuple[Path, bool]:
    fd, name = tempfile.mkstemp(prefix=f"atmosphere-x-{model}-", suffix=".grib2")
    os.close(fd)
    path = Path(name)
    client = Client(
        source="ecmwf", model=model, resol="0p25",
        maximum_retries=2, retry_after=10,
    )
    kwargs = {
        "type": "fc", "stream": "oper", "levtype": "sfc",
        "step": STEPS, "param": PARAMS, "target": str(path),
    }
    if run_time is not None:
        kwargs["date"] = run_time.strftime("%Y%m%d")
        kwargs["time"] = run_time.hour
    client.retrieve(**kwargs)
    return path, True


def decode(path: Path) -> dict:
    required = {
        ("2t", 6), ("10u", 6), ("10v", 6), ("tcc", 6),
        ("tp", 0), ("tp", 6), ("ssrd", 0), ("ssrd", 6),
    }
    arrays = {}
    units = {}
    lats = lons = None
    ni = None
    run_time = None
    with path.open("rb") as stream:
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
                if lats is None:
                    lats = eccodes.codes_get_array(gid, "latitudes")
                    lons = eccodes.codes_get_array(gid, "longitudes")
                    ni = int(eccodes.codes_get(gid, "Ni"))
                    date = int(eccodes.codes_get(gid, "dataDate"))
                    time = int(eccodes.codes_get(gid, "dataTime"))
                    run_time = datetime.strptime(
                        f"{date:08d}{time:04d}", "%Y%m%d%H%M"
                    ).replace(tzinfo=timezone.utc)
                arrays[key] = eccodes.codes_get_array(gid, "values")
                units[key] = str(eccodes.codes_get(gid, "units"))
            finally:
                eccodes.codes_release(gid)
    if lats is None or lons is None or not ni or run_time is None:
        raise RuntimeError("Missing model grid metadata")
    if len(lats) != len(lons) or len(lats) % ni:
        raise RuntimeError("Invalid model grid dimensions")
    if any(key not in arrays for key in required):
        raise RuntimeError(f"Missing model fields: {sorted(required.difference(arrays))}")
    if any(len(values) != len(lats) for values in arrays.values()):
        raise RuntimeError("Inconsistent model field dimensions")
    return {"arrays": arrays, "units": units, "latitudes": lats, "longitudes": lons,
            "ni": ni, "run_time": run_time}


def main() -> None:
    # Remove any prior-cycle audit first. If AIFS is unavailable, the workflow
    # must not leave a stale comparison that could be mistaken for current data.
    OUTPUT.unlink(missing_ok=True)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    ifs_path = aifs_path = None
    try:
        ifs_path, _ = retrieve("ifs")
        ifs = decode(ifs_path)
        aifs_path, _ = retrieve("aifs-single", ifs["run_time"])
        aifs = decode(aifs_path)
        if aifs["run_time"] != ifs["run_time"]:
            raise RuntimeError("IFS and AIFS initialization cycles do not match")
        if ifs["ni"] != aifs["ni"] or len(ifs["latitudes"]) != len(aifs["latitudes"]):
            raise RuntimeError("IFS and AIFS global grids have different dimensions")

        for idx in range(0, len(ifs["latitudes"]), STRIDE * ifs["ni"]):
            if abs(float(ifs["latitudes"][idx]) - float(aifs["latitudes"][idx])) > 0.001:
                raise RuntimeError("IFS and AIFS latitude grids are not aligned")
        for idx in range(0, ifs["ni"], STRIDE):
            if abs(float(ifs["longitudes"][idx]) - float(aifs["longitudes"][idx])) > 0.001:
                raise RuntimeError("IFS and AIFS longitude grids are not aligned")

        keys = [
            ("2t", 6), ("10u", 6), ("10v", 6), ("tcc", 6),
            ("tp", 0), ("tp", 6), ("ssrd", 0), ("ssrd", 6),
        ]
        cells = []
        maxima = {
            "temperature_c": 0.0, "wind_10m_kmh": 0.0,
            "precipitation_6h_mm": 0.0, "solar_mean_w_m2_6h": 0.0,
            "cloud_cover_pct": 0.0, "wind_10m_kmh_max": 0.0,
            "precipitation_6h_mm_max": 0.0,
        }
        def values(v, model):
            temp, u, wind_v, cloud, rain0, rain6, solar0, solar6 = v
            rain_unit = model["units"][("tp", 6)].lower().replace(" ", "")
            if rain_unit == "m":
                rain_scale = 1000.0
            elif "kg" in rain_unit and "m" in rain_unit:
                # AIFS Single v1 encodes total precipitation in kg m-2,
                # numerically equivalent to millimetres water equivalent.
                rain_scale = 1.0
            else:
                raise RuntimeError(f"Unrecognized total-precipitation unit: {rain_unit}")
            cloud_unit = model["units"][("tcc", 6)].lower()
            cloud_pct = cloud if ("%" in cloud_unit or "percent" in cloud_unit) else cloud * 100.0
            return (
                temp - 273.15,
                math.hypot(u, wind_v) * 3.6,
                max(0.0, rain6 - rain0) * rain_scale,
                max(0.0, solar6 - solar0) / 21600.0,
                max(0.0, min(100.0, cloud_pct)),
            )

        ni = ifs["ni"]
        nj = len(ifs["latitudes"]) // ni
        for row in range(0, nj, STRIDE):
            row_indices = range(row, min(row + STRIDE, nj))
            for col in range(0, ni, STRIDE):
                col_indices = range(col, min(col + STRIDE, ni))
                block_indices = [r * ni + c for r in row_indices for c in col_indices]
                index = block_indices[0]
                vi = [float(ifs["arrays"][key][index]) for key in keys]
                va = [float(aifs["arrays"][key][index]) for key in keys]
                if not all(math.isfinite(v) and abs(v) < 1e10 for v in vi + va):
                    continue

                iv, av = values(vi, ifs), values(va, aifs)
                block_ifs, block_aifs = [], []
                for block_index in block_indices:
                    bvi = [float(ifs["arrays"][key][block_index]) for key in keys]
                    bva = [float(aifs["arrays"][key][block_index]) for key in keys]
                    if not all(math.isfinite(v) and abs(v) < 1e10 for v in bvi + bva):
                        continue
                    block_ifs.append(values(bvi, ifs))
                    block_aifs.append(values(bva, aifs))
                if not block_ifs or not block_aifs:
                    continue

                ifs_wind_max = max(v[1] for v in block_ifs)
                ifs_rain_max = max(v[2] for v in block_ifs)
                aifs_wind_max = max(v[1] for v in block_aifs)
                aifs_rain_max = max(v[2] for v in block_aifs)
                delta = [av[i] - iv[i] for i in range(5)]
                delta_wind_max = aifs_wind_max - ifs_wind_max
                delta_rain_max = aifs_rain_max - ifs_rain_max
                for name, value in zip(
                    ("temperature_c", "wind_10m_kmh", "precipitation_6h_mm",
                     "solar_mean_w_m2_6h", "cloud_cover_pct"), delta
                ):
                    maxima[name] = max(maxima[name], abs(value))
                maxima["wind_10m_kmh_max"] = max(maxima["wind_10m_kmh_max"], abs(delta_wind_max))
                maxima["precipitation_6h_mm_max"] = max(maxima["precipitation_6h_mm_max"], abs(delta_rain_max))

                lat_center = sum(float(ifs["latitudes"][r * ni + col]) for r in row_indices) / len(row_indices)
                lon_center = sum(float(ifs["longitudes"][row * ni + c]) for c in col_indices) / len(col_indices)
                cells.append([
                    round(lat_center, 2),
                    round((lon_center + 180.0) % 360.0 - 180.0, 2),
                    *[round(v, 2) for v in iv],
                    *[round(v, 2) for v in av],
                    *[round(v, 2) for v in delta],
                    round(ifs_wind_max, 2), round(ifs_rain_max, 2),
                    round(aifs_wind_max, 2), round(aifs_rain_max, 2),
                    round(delta_wind_max, 2), round(delta_rain_max, 2),
                ])

        if not cells:
            raise RuntimeError("No valid common IFS/AIFS grid cells")
        run_time = ifs["run_time"]
        result = {
            "schema": "atmosphere-x.global-model-audit.v1",
            "source": "ECMWF Open Data",
            "models": ["IFS deterministic (oper)", "AIFS Single"],
            "forecast_run_utc": run_time.isoformat(),
            "valid_time_utc": (run_time + timedelta(hours=6)).isoformat(),
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "native_resolution": "0.25 degree",
            "display_sampling": "approximately 1 degree",
            "sampling_stride": STRIDE,
            "columns": [
                "lat", "lon",
                "ifs_temperature_c", "ifs_wind_10m_kmh", "ifs_precipitation_6h_mm",
                "ifs_solar_mean_w_m2_6h", "ifs_cloud_cover_pct",
                "aifs_temperature_c", "aifs_wind_10m_kmh", "aifs_precipitation_6h_mm",
                "aifs_solar_mean_w_m2_6h", "aifs_cloud_cover_pct",
                "delta_temperature_c", "delta_wind_10m_kmh", "delta_precipitation_6h_mm",
                "delta_solar_mean_w_m2_6h", "delta_cloud_cover_pct",
                "ifs_wind_10m_kmh_max", "ifs_precipitation_6h_mm_max",
                "aifs_wind_10m_kmh_max", "aifs_precipitation_6h_mm_max",
                "delta_wind_10m_kmh_max", "delta_precipitation_6h_mm_max",
            ],
            "cells": cells,
            "cell_count": len(cells),
            "summary": {
                "coincident_valid_times": 1,
                "max_abs_temperature_difference_c": round(maxima["temperature_c"], 2),
                "max_abs_wind_difference_kmh": round(maxima["wind_10m_kmh"], 2),
                "max_abs_precipitation_difference_6h_mm": round(maxima["precipitation_6h_mm"], 2),
                "max_abs_solar_difference_w_m2": round(maxima["solar_mean_w_m2_6h"], 2),
                "max_abs_cloud_cover_difference_pct": round(maxima["cloud_cover_pct"], 2),
                "max_abs_wind_peak_difference_kmh": round(maxima["wind_10m_kmh_max"], 2),
                "max_abs_precipitation_peak_difference_6h_mm": round(maxima["precipitation_6h_mm_max"], 2),
            },
            "field_units": {
                "ifs_tp": ifs["units"][("tp", 6)],
                "aifs_tp": aifs["units"][("tp", 6)],
                "ifs_tcc": ifs["units"][("tcc", 6)],
                "aifs_tcc": aifs["units"][("tcc", 6)],
            },
            "interpretation": (
                "AIFS minus IFS forecast disagreement at common valid time. "
                "Disagreement is not model accuracy or probability."
            ),
            "spatial_method": "Same-cycle global grid; approximately 1 degree blocks; central representative sample plus maximum pooling of 10 m wind and 6-hour precipitation across each native 0.25 degree block; no interpolation.",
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
                "and 6-hour precipitation calculated for each model and block; units converted; "
                "accumulated precipitation and radiation differenced to six-hour increments/means; "
                "AIFS minus IFS differences calculated."
            ),
        }
        temp = OUTPUT.with_suffix(".json.tmp")
        temp.write_text(json.dumps(result, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
        temp.replace(OUTPUT)
        print(
            f"Wrote {OUTPUT} ({len(cells)} common cells; "
            f"cycle {run_time.isoformat()}; valid {result['valid_time_utc']})"
        )
    finally:
        if ifs_path:
            ifs_path.unlink(missing_ok=True)
        if aifs_path:
            aifs_path.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
