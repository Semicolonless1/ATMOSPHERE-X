import os
import json
import math
import datetime
import requests
import numpy as np
import xarray as xr
from ecmwf.opendata import Client as ECMWFClient

OUT_FILE = os.path.join("data", "storm_snapshot.json")
TMP_DIR = "tmp_grib"
os.makedirs("data", exist_ok=True)
os.makedirs(TMP_DIR, exist_ok=True)

LAT_MIN, LAT_MAX = 35.0, 65.0
LON_MIN, LON_MAX = -12.0, 35.0
STEP_DEG = 1.0
STEP_HOURS = 24

def latest_cycle():
    dt = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=6)
    hr = 12 if dt.hour >= 12 else 0
    return dt.strftime("%Y%m%d"), hr

def bulk_shear(u1, v1, u2, v2):
    if any(x is None or math.isnan(x) for x in (u1, v1, u2, v2)):
        return None
    return round(math.hypot(u2 - u1, v2 - v1), 2)

def get_ifs(c_date, c_hr, step):
    client = ECMWFClient(source="ecmwf", model="ifs", resol="0p25")
    f_sfc = os.path.join(TMP_DIR, "ifs_sfc.grib2")
    f_pl = os.path.join(TMP_DIR, "ifs_pl.grib2")

    client.retrieve(
        date=c_date,
        time=c_hr,
        step=step,
        type="fc",
        param=["mucape", "capes", "cp", "10fg", "10u", "10v"],
        target=f_sfc,
    )
    client.retrieve(
        date=c_date,
        time=c_hr,
        step=step,
        type="fc",
        levtype="pl",
        levelist=[500],
        param=["u", "v"],
        target=f_pl,
    )
    return f_sfc, f_pl

def get_aifs(c_date, c_hr, step):
    client = ECMWFClient(source="ecmwf", model="aifs-single", resol="0p25")
    f_aifs = os.path.join(TMP_DIR, "aifs_sfc.grib2")
    client.retrieve(
        date=c_date,
        time=c_hr,
        step=step,
        type="fc",
        param=["cp", "10u", "10v"],
        target=f_aifs,
    )
    return f_aifs

def get_gfs(c_date, c_hr, step):
    f_gfs = os.path.join(TMP_DIR, "noaa_gfs.grib2")
    hh = f"{c_hr:02d}"
    f_step = f"{step:03d}"

    url = (
        f"https://noaa.gov?"
        f"dir=%2Fgfs.{c_date}%2F{hh}%2Fatmos&file=gfs.t{hh}z.pgrb2.0p25.f{f_step}"
        f"&var_CIN=on&var_CAPE=on&var_HLCY=on&var_GUST=on"
        f"&lev_surface=on&lev_1000-0_m_above_ground=on&lev_3000-0_m_above_ground=on"
        f"&subregion=&toplat={LAT_MAX}&leftlon={LON_MIN}&rightlon={LON_MAX}&bottomlat={LAT_MIN}"
    )

    r = requests.get(url, timeout=60)
    r.raise_for_status()
    with open(f_gfs, "wb") as f:
        f.write(r.content)
    return f_gfs
def read_pt(ds, var, lat, lon, mult=1.0):
    if ds is None or var not in ds:
        return None
    try:
        q_lon = lon if ds.longitude.min() < 0 else (lon % 360)
        val = float(ds[var].sel(latitude=lat, longitude=q_lon, method="nearest").values)
        return None if math.isnan(val) else round(val * mult, 2)
    except Exception:
        return None

def storm_class(mucape, cin, shear, srh1):
    if mucape is None or mucape < 150:
        return "STABLE"
    if cin is not None and cin < -100:
        return "CAPPED"
    if mucape >= 1500 and shear is not None and shear >= 20.0:
        if srh1 is not None and srh1 >= 100:
            return "SEVERE_ROTATION"
        return "SEVERE_CONVECTIVE"
    if mucape >= 500:
        return "CONVECTIVE_ACTIVE"
    return "MARGINAL"

def run():
    c_date, c_hr = latest_cycle()
    print(f"Fetching {c_date} {c_hr:02d}Z +{STEP_HOURS}h")

    ifs_sfc, ifs_pl = get_ifs(c_date, c_hr, STEP_HOURS)
    aifs_sfc = get_aifs(c_date, c_hr, STEP_HOURS)
    gfs_sfc = get_gfs(c_date, c_hr, STEP_HOURS)

    ds_ifs = xr.open_dataset(ifs_sfc, engine="cfgrib", backend_kwargs={"indexpath": ""})
    ds_pl = xr.open_dataset(ifs_pl, engine="cfgrib", backend_kwargs={"indexpath": ""})
    ds_aifs = xr.open_dataset(aifs_sfc, engine="cfgrib", backend_kwargs={"indexpath": ""})

    ds_gfs = xr.open_dataset(
        gfs_sfc, engine="cfgrib",
        backend_kwargs={"filter_by_keys": {"typeOfLevel": "surface"}, "indexpath": ""}
    )
    ds_srh1 = xr.open_dataset(
        gfs_sfc, engine="cfgrib",
        backend_kwargs={"filter_by_keys": {"typeOfLevel": "heightAboveGroundLayer", "topLevel": 1000}, "indexpath": ""}
    )
    ds_srh3 = xr.open_dataset(
        gfs_sfc, engine="cfgrib",
        backend_kwargs={"filter_by_keys": {"typeOfLevel": "heightAboveGroundLayer", "topLevel": 3000}, "indexpath": ""}
    )

    points = []
    for lat in np.arange(LAT_MIN, LAT_MAX + STEP_DEG, STEP_DEG):
        for lon in np.arange(LON_MIN, LON_MAX + STEP_DEG, STEP_DEG):
            la, lo = round(float(lat), 2), round(float(lon), 2)

            mucape = read_pt(ds_ifs, "mucape", la, lo)
            capes = read_pt(ds_ifs, "capes", la, lo)
            ifs_cp = read_pt(ds_ifs, "cp", la, lo, 1000.0)
            ifs_fg = read_pt(ds_ifs, "fg10", la, lo)

            u10 = read_pt(ds_ifs, "u10", la, lo)
            v10 = read_pt(ds_ifs, "v10", la, lo)
            u500 = read_pt(ds_pl, "u", la, lo)
            v500 = read_pt(ds_pl, "v", la, lo)
            sh06 = bulk_shear(u10, v10, u500, v500)

            aifs_cp = read_pt(ds_aifs, "cp", la, lo, 1000.0)
            au10 = read_pt(ds_aifs, "u10", la, lo)
            av10 = read_pt(ds_aifs, "v10", la, lo)
            aifs_w10 = round(math.hypot(au10, av10), 2) if (au10 is not None and av10 is not None) else None

            cin = read_pt(ds_gfs, "cin", la, lo)
            gfs_fg = read_pt(ds_gfs, "gust", la, lo)
            srh1 = read_pt(ds_srh1, "hlcy", la, lo)
            srh3 = read_pt(ds_srh3, "hlcy", la, lo)

            points.append({
                "lat": la,
                "lon": lo,
                "status": storm_class(mucape, cin, sh06, srh1),
                "ifs": {
                    "mucape": mucape,
                    "cape_shear": capes,
                    "shear_0_6km": sh06,
                    "conv_precip_mm": ifs_cp,
                    "gust_10m": ifs_fg
                },
                "aifs": {
                    "conv_precip_mm": aifs_cp,
                    "wind_10m": aifs_w10,
                    "mucape": None,
                    "srh_0_1km": None
                },
                "gfs": {
                    "cin": cin,
                    "srh_0_1km": srh1,
                    "srh_0_3km": srh3,
                    "gust_10m": gfs_fg
                }
            })

    v_time = (
        datetime.datetime.strptime(f"{c_date}{c_hr:02d}", "%Y%m%d%H")
        + datetime.timedelta(hours=STEP_HOURS)
    ).strftime("%Y-%m-%dT%H:%M:%SZ")

    payload = {
        "meta": {
            "cycle_utc": f"{c_date[:4]}-{c_date[4:6]}-{c_date[6:8]}T{c_hr:02d}:00:00Z",
            "valid_utc": v_time,
            "step_h": STEP_HOURS,
            "source_notice": "Contains modified ECMWF Open Data (CC BY 4.0) and NOAA GFS (Public Domain)."
        },
        "points": points
    }

    with open(OUT_FILE, "w", encoding="utf-8") as f:
        json.dump(payload, f, separators=(",", ":"))

    print(f"Done: {len(points)} points written to {OUT_FILE}")

if __name__ == "__main__":
    run()scripts
