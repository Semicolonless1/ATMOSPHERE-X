import json
import math
import os
from datetime import datetime, timezone
import numpy as np
import xarray as xr
from ecmwf.opendata import Client

def download_model_grib(client, model_name, out_path):
    client.retrieve(
        model=model_name,
        type="fc",
        step=24,
        param=["2t", "10u", "10v"],
        target=out_path,
    )

def extract_fields(grib_path):
    ds_t = xr.open_dataset(
        grib_path,
        engine="cfgrib",
        backend_kwargs={"filter_by_keys": {"shortName": "2t"}, "indexpath": ""},
    )
    ds_w = xr.open_dataset(
        grib_path,
        engine="cfgrib",
        backend_kwargs={"filter_by_keys": {"typeOfLevel": "heightAboveGround", "level": 10}, "indexpath": ""},
    )
    t2m_c = ds_t["t2m"].values - 273.15
    wind_kmh = np.hypot(ds_w["u10"].values, ds_w["v10"].values) * 3.6
    lats = ds_t["latitude"].values
    lons = ((ds_t["longitude"].values + 180.0) % 360.0) - 180.0
    return lats, lons, t2m_c, wind_kmh

def main():
    os.makedirs("tmp_grib", exist_ok=True)
    os.makedirs("data", exist_ok=True)

    client = Client(source="ecmwf")
    ifs_file = "tmp_grib/ifs.grib2"
    aifs_file = "tmp_grib/aifs.grib2"

    download_model_grib(client, "ifs", ifs_file)
    download_model_grib(client, "aifs-single", aifs_file)

    lats, lons, ifs_t, ifs_w = extract_fields(ifs_file)
    _, _, aifs_t, aifs_w = extract_fields(aifs_file)

    stride = 6
    records = []
    for i in range(0, len(lats), stride):
        for j in range(0, len(lons), stride):
            t_ifs = float(ifs_t[i, j])
            t_aifs = float(aifs_t[i, j])
            w_ifs = float(ifs_w[i, j])
            w_aifs = float(aifs_w[i, j])
            if any(math.isnan(v) for v in (t_ifs, t_aifs, w_ifs, w_aifs)):
                continue
            delta = abs(t_aifs - t_ifs)
            records.append({
                "lat": round(float(lats[i]), 2),
                "lon": round(float(lons[j]), 2),
                "ifs_temp_c": round(t_ifs, 1),
                "aifs_temp_c": round(t_aifs, 1),
                "ifs_wind_kmh": round(w_ifs, 1),
                "aifs_wind_kmh": round(w_aifs, 1),
                "temp_delta_c": round(delta, 1),
            })

    records.sort(key=lambda r: r["temp_delta_c"], reverse=True)

    payload = {
        "updated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "forecast_step_hours": 24,
        "attribution": "Contains modified ECMWF Open Data (IFS & AIFS Single) licensed under CC BY 4.0",
        "total_sampled_cells": len(records),
        "cells": records[:600],
    }

    with open("data/global-model-audit.json", "w", encoding="utf-8") as f:
        json.dump(payload, f, separators=(",", ":"))

if __name__ == "__main__":
    main()
