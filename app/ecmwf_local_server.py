#!/usr/bin/env python3
"""Local-only browser bridge for the public ECMWF IFS Open Data subset.

The browser sends coordinates only to this loopback server. The ECMWF request
selects global forecast fields and never contains the requested coordinates.
"""
from __future__ import annotations

import json
import math
import os
import threading
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parents[1]
CACHE_DIR = Path.home() / ".cache" / "atmosphere-x"
CACHE_FILE = CACHE_DIR / "ecmwf_ifs_025_surface_72h.grib2"
CACHE_TTL_SECONDS = 30 * 60
STEPS = list(range(0, 73, 3))
PARAMS = [
    "2t", "2d", "10u", "10v", "100u", "100v", "10fg",
    "tcc", "tp", "mucape", "tcw", "ssrd", "msl",
]
AIFS_STEPS = list(range(0, 73, 6))
AIFS_PARAMS = ["2t", "2d", "10u", "10v", "100u", "100v", "tcc", "tp", "tcw", "ssrd", "msl"]
FETCH_LOCK = threading.Lock()

ECMWF_ATTRIBUTION = (
    "This service is based on data and products of the European Centre "
    "for Medium-Range Weather Forecasts (ECMWF)."
)
ECMWF_DISCLAIMER = (
    "ECMWF does not accept any liability whatsoever for any error or omission "
    "in the data, their availability, or for any loss or damage arising from their use."
)


def _valid_coordinate(lat: float, lon: float) -> None:
    if not (math.isfinite(lat) and math.isfinite(lon)):
        raise ValueError("Współrzędne muszą być skończonymi liczbami.")
    if not -90 <= lat <= 90 or not -180 <= lon <= 180:
        raise ValueError("Szerokość musi mieścić się w -90..90, długość w -180..180.")


def _download_grib() -> Path:
    """Download only the selected public IFS fields; coordinates are not sent."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    if CACHE_FILE.is_file():
        age = datetime.now(timezone.utc).timestamp() - CACHE_FILE.stat().st_mtime
        if 0 <= age < CACHE_TTL_SECONDS and CACHE_FILE.stat().st_size > 0:
            return CACHE_FILE

    try:
        from ecmwf.opendata import Client
    except ImportError as exc:
        raise RuntimeError(
            "Brak pakietu ecmwf-opendata. Zainstaluj ręcznie zależności opisane "
            "w docs/ECMWF_LIVE_SETUP.md."
        ) from exc

    temporary = CACHE_FILE.with_suffix(".grib2.part")
    try:
        client = Client(source="ecmwf", model="ifs", resol="0p25", maximum_retries=2, retry_after=10)
        client.retrieve(
            type="fc",
            stream="oper",
            levtype="sfc",
            step=STEPS,
            param=PARAMS,
            target=str(temporary),
        )
        if not temporary.is_file() or temporary.stat().st_size == 0:
            raise RuntimeError("ECMWF nie zwrócił pliku GRIB2.")
        temporary.replace(CACHE_FILE)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
    return CACHE_FILE


def _relative_humidity(temp_c: float, dew_c: float) -> float:
    a, b = 17.625, 243.04
    value = 100.0 * math.exp(
        (a * dew_c / (b + dew_c)) - (a * temp_c / (b + temp_c))
    )
    return max(0.0, min(100.0, value))


def decode_point(grib_path: Path, lat: float, lon: float) -> dict:
    """Decode nearest grid point locally from GRIB2; no coordinate geocoding."""
    try:
        import eccodes
    except ImportError as exc:
        raise RuntimeError(
            "Brak biblioteki ecCodes. Zainstaluj ręcznie zależności opisane "
            "w docs/ECMWF_LIVE_SETUP.md."
        ) from exc

    fields: dict[tuple[str, int], float] = {}
    grid_point = None
    nearest_index = None
    grid_signature = None
    run_time = None

    with grib_path.open("rb") as stream:
        while True:
            gid = eccodes.codes_grib_new_from_file(stream)
            if gid is None:
                break
            try:
                short_name = str(eccodes.codes_get(gid, "shortName"))
                if short_name not in PARAMS:
                    continue
                step = int(eccodes.codes_get(gid, "endStep"))
                signature_keys = (
                    "gridType", "Ni", "Nj", "firstLat", "firstLon",
                    "iDirectionIncrementInDegrees", "jDirectionIncrementInDegrees",
                )
                try:
                    current_signature = tuple(
                        eccodes.codes_get(gid, key) for key in signature_keys
                    )
                except Exception:
                    current_signature = None
                if nearest_index is None or current_signature != grid_signature:
                    nearest = eccodes.codes_grib_find_nearest(
                        gid, lat, lon, is_lsm=False, npoints=1
                    )
                    point = nearest[0] if isinstance(nearest[0], tuple) else nearest
                    nearest_index = int(point[4])
                    grid_signature = current_signature
                    if grid_point is None:
                        grid_point = {
                            "latitude": round(float(point[0]), 4),
                            "longitude": round(float(point[1]), 4),
                            "distance_km": round(float(point[3]), 2),
                        }
                    value = float(point[2])
                else:
                    value = float(eccodes.codes_get_double_element(
                        gid, "values", nearest_index
                    ))
                if not math.isfinite(value):
                    continue
                fields[(short_name, step)] = value
                if run_time is None:
                    date = int(eccodes.codes_get(gid, "dataDate"))
                    time = int(eccodes.codes_get(gid, "dataTime"))
                    run_time = datetime.strptime(
                        f"{date:08d}{time:04d}", "%Y%m%d%H%M"
                    ).replace(tzinfo=timezone.utc)
            finally:
                eccodes.codes_release(gid)

    if not fields or run_time is None:
        raise RuntimeError("Nie udało się odczytać pól z pliku ECMWF GRIB2.")

    def get(name: str, step: int):
        return fields.get((name, step))

    def increment(name: str, step: int, scale: float):
        current = get(name, step)
        previous = get(name, step - 3)
        if current is None or previous is None:
            return None
        # ECMWF tp and ssrd are forecast accumulations from the run start.
        return max(0.0, current - previous) * scale

    records = []
    for step in STEPS:
        t = get("2t", step)
        u10, v10 = get("10u", step), get("10v", step)
        if t is None or u10 is None or v10 is None:
            continue

        temp_c = t - 273.15
        dew_k = get("2d", step)
        dew_c = dew_k - 273.15 if dew_k is not None else None
        speed10_ms = math.hypot(u10, v10)
        u100, v100 = get("100u", step), get("100v", step)
        speed100_ms = math.hypot(u100, v100) if u100 is not None and v100 is not None else None
        shear_10_100_ms = math.hypot(u100 - u10, v100 - v10) if u100 is not None and v100 is not None else None
        wind_direction = (math.degrees(math.atan2(-u10, -v10)) + 360.0) % 360.0
        gust = get("10fg", step)
        cloud = get("tcc", step)
        cape = get("mucape", step)
        tcw = get("tcw", step)
        pressure = get("msl", step)
        rain_mm = 0.0 if step == 0 else increment("tp", step, 1000.0)
        solar_wm2 = 0.0 if step == 0 else increment("ssrd", step, 1.0 / (3 * 3600.0))

        valid_time = run_time.timestamp() + step * 3600
        record = {
            "timestamp": datetime.fromtimestamp(valid_time, timezone.utc).isoformat(),
            "temperature_c": round(temp_c, 3),
            "wind_kmh": round(speed10_ms * 3.6, 3),
            "wind_10m_kmh": round(speed10_ms * 3.6, 3),
            "wind_direction_deg": round(wind_direction, 2),
        }
        if dew_c is not None:
            record["dew_point_c"] = round(dew_c, 3)
            record["humidity_pct"] = round(_relative_humidity(temp_c, dew_c), 2)
        if speed100_ms is not None:
            record["wind_100m_kmh"] = round(speed100_ms * 3.6, 3)
            record["wind_vector_shear_10_100_kmh"] = round(shear_10_100_ms * 3.6, 3)
        if gust is not None:
            record["wind_gust_kmh"] = round(gust * 3.6, 3)
        if rain_mm is not None:
            record["precipitation_mm"] = round(rain_mm, 4)
        if cloud is not None:
            record["cloud_cover_pct"] = round(cloud * 100.0, 2)
        if cape is not None:
            record["cape_j_kg"] = round(cape, 2)
        if tcw is not None:
            record["total_column_water_mm"] = round(tcw, 3)
        if pressure is not None:
            record["pressure_hpa"] = round(pressure / 100.0, 2)
        if solar_wm2 is not None:
            record["solar_radiation_w_m2"] = round(solar_wm2, 2)
        records.append(record)

    if len(records) < 2:
        raise RuntimeError("ECMWF zwrócił zbyt mało kompletnych rekordów.")
    return {
        "source": "ECMWF IFS Open Data",
        "model": "IFS deterministic (oper)",
        "resolution": "0.25°",
        "forecast_run_utc": run_time.isoformat(),
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
        "requested_coordinates": {"latitude": lat, "longitude": lon},
        "nearest_grid_point": grid_point,
        "records": records,
        "precipitation_semantics": "increment_per_3h_record",
        "transformations": [
            "Nearest ECMWF grid point extracted locally from GRIB2.",
            "Temperature converted from K to °C.",
            "Wind components combined and converted from m/s to km/h.",
            "Accumulated total precipitation differenced into 3-hour increments and converted to mm.",
            "Accumulated downward short-wave radiation differenced and converted to mean W/m² over 3 hours.",
            "Relative humidity derived from 2 m temperature and dewpoint using Magnus approximation.",
        ],
        "attribution": ECMWF_ATTRIBUTION,
        "licence": "CC BY 4.0",
        "licence_url": "https://creativecommons.org/licenses/by/4.0/",
        "source_url": "https://www.ecmwf.int/en/forecasts/datasets/open-data",
        "disclaimer": ECMWF_DISCLAIMER,
    }



def decode_regional_grid(
    grib_path: Path, center_lat: float, center_lon: float, radius_km: float = 120.0
) -> dict:
    """Decode a bounded regional subset of ECMWF grid cells entirely locally.

    The provider request remains global and coordinate-independent. The
    geographic crop is applied only after GRIB arrays have reached this device.
    No spatial interpolation is performed.
    """
    try:
        import eccodes
    except ImportError as exc:
        raise RuntimeError(
            "Brak biblioteki ecCodes. Zainstaluj ręcznie zależności opisane "
            "w docs/ECMWF_LIVE_SETUP.md."
        ) from exc

    # A 120 km radius is converted to a conservative latitude/longitude box.
    lat_radius = radius_km / 111.0
    cos_lat = max(0.15, math.cos(math.radians(center_lat)))
    lon_radius = min(180.0, radius_km / (111.0 * cos_lat))
    required = {("2t", 3), ("10u", 3), ("10v", 3), ("tcc", 3),
                ("tp", 0), ("tp", 3), ("ssrd", 0), ("ssrd", 3)}
    arrays: dict[tuple[str, int], list] = {}
    latitudes = longitudes = None
    run_time = None
    grid_spacing = None

    with grib_path.open("rb") as stream:
        while True:
            gid = eccodes.codes_grib_new_from_file(stream)
            if gid is None:
                break
            try:
                short_name = str(eccodes.codes_get(gid, "shortName"))
                if short_name not in {"2t", "10u", "10v", "tcc", "tp", "ssrd"}:
                    continue
                step = int(eccodes.codes_get(gid, "endStep"))
                key = (short_name, step)
                if key not in required or key in arrays:
                    continue
                if latitudes is None:
                    latitudes = eccodes.codes_get_array(gid, "latitudes")
                    longitudes = eccodes.codes_get_array(gid, "longitudes")
                    try:
                        grid_spacing = float(eccodes.codes_get(
                            gid, "iDirectionIncrementInDegrees"
                        ))
                    except Exception:
                        grid_spacing = None
                    date = int(eccodes.codes_get(gid, "dataDate"))
                    time = int(eccodes.codes_get(gid, "dataTime"))
                    run_time = datetime.strptime(
                        f"{date:08d}{time:04d}", "%Y%m%d%H%M"
                    ).replace(tzinfo=timezone.utc)
                arrays[key] = eccodes.codes_get_array(gid, "values")
            finally:
                eccodes.codes_release(gid)

    if latitudes is None or longitudes is None or run_time is None:
        raise RuntimeError("Brak współrzędnych siatki w pliku ECMWF.")
    if len(latitudes) != len(longitudes):
        raise RuntimeError("Niezgodny rozmiar tablic współrzędnych siatki.")

    def get_array(name: str, step: int):
        return arrays.get((name, step))

    needed = [("2t", 3), ("10u", 3), ("10v", 3), ("tcc", 3),
              ("tp", 0), ("tp", 3), ("ssrd", 0), ("ssrd", 3)]
    if any(get_array(name, step) is None for name, step in needed):
        raise RuntimeError(
            "Brak kompletu pól ECMWF dla regionalnej mapy w kroku +3 h."
        )

    t2 = get_array("2t", 3)
    u10 = get_array("10u", 3)
    v10 = get_array("10v", 3)
    cloud = get_array("tcc", 3)
    rain0, rain3 = get_array("tp", 0), get_array("tp", 3)
    solar0, solar3 = get_array("ssrd", 0), get_array("ssrd", 3)
    expected = len(latitudes)
    if any(len(values) != expected for values in
           (t2, u10, v10, cloud, rain0, rain3, solar0, solar3)):
        raise RuntimeError("Niezgodny rozmiar pól meteorologicznych ECMWF.")

    cells = []
    for index in range(expected):
        cell_lat = float(latitudes[index])
        raw_lon = float(longitudes[index])
        cell_lon = (raw_lon + 180.0) % 360.0 - 180.0
        dlat = math.radians(cell_lat - center_lat)
        dlon_deg = (cell_lon - center_lon + 180.0) % 360.0 - 180.0
        dlon = math.radians(dlon_deg)
        center_radians = math.radians(center_lat)
        haversine = (
            math.sin(dlat / 2.0) ** 2
            + math.cos(center_radians) * math.cos(math.radians(cell_lat))
            * math.sin(dlon / 2.0) ** 2
        )
        distance_km = 6371.0088 * 2.0 * math.asin(
            min(1.0, math.sqrt(max(0.0, haversine)))
        )
        if distance_km > radius_km:
            continue
        values = (
            float(t2[index]), float(u10[index]), float(v10[index]),
            float(cloud[index]), float(rain0[index]), float(rain3[index]),
            float(solar0[index]), float(solar3[index]),
        )
        if not all(math.isfinite(value) and abs(value) < 1e10 for value in values):
            continue
        temp_k, uu, vv, cc, rp, rc, sp, sc = values
        wind_ms = math.hypot(uu, vv)
        direction = (math.degrees(math.atan2(-uu, -vv)) + 360.0) % 360.0
        cells.append({
            "lat": round(cell_lat, 4),
            "lon": round(cell_lon, 4),
            "temperature_c": round(temp_k - 273.15, 2),
            "wind_10m_kmh": round(wind_ms * 3.6, 2),
            "wind_direction_deg": round(direction, 1),
            "precipitation_mm_3h": round(max(0.0, rc - rp) * 1000.0, 3),
            "solar_mean_w_m2_3h": round(max(0.0, sc - sp) / 10800.0, 2),
            "cloud_cover_pct": round(max(0.0, min(100.0, cc * 100.0)), 1),
        })

    if not cells:
        raise RuntimeError("W wybranym obszarze nie znaleziono komórek siatki ECMWF.")
    return {
        "source": "ECMWF IFS Open Data",
        "model": "IFS deterministic (oper)",
        "forecast_run_utc": run_time.isoformat(),
        "valid_time_utc": (run_time + timedelta(hours=3)).isoformat(),
        "resolution": "0.25°",
        "radius_km": radius_km,
        "center": {"latitude": center_lat, "longitude": center_lon},
        "grid_spacing_degrees": grid_spacing or 0.25,
        "cell_count": len(cells),
        "cells": cells,
        "spatial_method": (
            "Native ECMWF grid cells cropped locally from global GRIB2; "
            "no interpolation or synthetic spatial values."
        ),
        "attribution": ECMWF_ATTRIBUTION,
        "licence": "CC BY 4.0",
        "licence_url": "https://creativecommons.org/licenses/by/4.0/",
        "source_url": "https://www.ecmwf.int/en/forecasts/datasets/open-data",
        "disclaimer": ECMWF_DISCLAIMER,
    }


def _download_aifs(run_time: datetime) -> Path:
    """Retrieve AIFS Single for the exact IFS cycle being compared."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_file = CACHE_DIR / f"aifs_single_{run_time:%Y%m%d%H}.grib2"
    if cache_file.is_file() and cache_file.stat().st_size > 0:
        return cache_file

    try:
        from ecmwf.opendata import Client
    except ImportError as exc:
        raise RuntimeError(
            "Brak pakietu ecmwf-opendata. Zainstaluj ręcznie zależności opisane "
            "w docs/ECMWF_LIVE_SETUP.md."
        ) from exc

    temporary = cache_file.with_suffix(".grib2.part")
    try:
        client = Client(source="ecmwf", model="aifs-single", resol="0p25", maximum_retries=2, retry_after=10)
        client.retrieve(
            date=run_time.strftime("%Y%m%d"),
            time=run_time.hour,
            type="fc",
            stream="oper",
            levtype="sfc",
            step=AIFS_STEPS,
            param=AIFS_PARAMS,
            target=str(temporary),
        )
        if not temporary.is_file() or temporary.stat().st_size == 0:
            raise RuntimeError("ECMWF AIFS nie zwrócił pliku GRIB2.")
        temporary.replace(cache_file)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
    return cache_file


def decode_aifs_point(grib_path: Path, lat: float, lon: float) -> dict:
    """Decode AIFS Single at the same cycle and nearest grid point."""
    try:
        import eccodes
    except ImportError as exc:
        raise RuntimeError(
            "Brak biblioteki ecCodes. Zainstaluj ręcznie zależności opisane "
            "w docs/ECMWF_LIVE_SETUP.md."
        ) from exc

    fields: dict[tuple[str, int], float] = {}
    grid_point = None
    nearest_index = None
    grid_signature = None
    run_time = None
    with grib_path.open("rb") as stream:
        while True:
            gid = eccodes.codes_grib_new_from_file(stream)
            if gid is None:
                break
            try:
                short_name = str(eccodes.codes_get(gid, "shortName"))
                if short_name not in AIFS_PARAMS:
                    continue
                step = int(eccodes.codes_get(gid, "endStep"))
                signature_keys = (
                    "gridType", "Ni", "Nj", "firstLat", "firstLon",
                    "iDirectionIncrementInDegrees", "jDirectionIncrementInDegrees",
                )
                try:
                    current_signature = tuple(
                        eccodes.codes_get(gid, key) for key in signature_keys
                    )
                except Exception:
                    current_signature = None
                if nearest_index is None or current_signature != grid_signature:
                    nearest = eccodes.codes_grib_find_nearest(
                        gid, lat, lon, is_lsm=False, npoints=1
                    )
                    point = nearest[0] if isinstance(nearest[0], tuple) else nearest
                    nearest_index = int(point[4])
                    grid_signature = current_signature
                    if grid_point is None:
                        grid_point = {
                            "latitude": round(float(point[0]), 4),
                            "longitude": round(float(point[1]), 4),
                            "distance_km": round(float(point[3]), 2),
                        }
                    value = float(point[2])
                else:
                    value = float(eccodes.codes_get_double_element(
                        gid, "values", nearest_index
                    ))
                if not math.isfinite(value):
                    continue
                fields[(short_name, step)] = value
                if run_time is None:
                    date = int(eccodes.codes_get(gid, "dataDate"))
                    time = int(eccodes.codes_get(gid, "dataTime"))
                    run_time = datetime.strptime(
                        f"{date:08d}{time:04d}", "%Y%m%d%H%M"
                    ).replace(tzinfo=timezone.utc)
            finally:
                eccodes.codes_release(gid)

    if not fields or run_time is None:
        raise RuntimeError("Nie udało się odczytać pól AIFS GRIB2.")

    def get(name: str, step: int):
        return fields.get((name, step))

    def increment(name: str, step: int, scale: float):
        current = get(name, step)
        previous = get(name, step - 6)
        if current is None or previous is None:
            return None
        return max(0.0, current - previous) * scale

    records = []
    for step in AIFS_STEPS:
        temp = get("2t", step)
        u10, v10 = get("10u", step), get("10v", step)
        if temp is None or u10 is None or v10 is None:
            continue
        temp_c = temp - 273.15
        dew_k = get("2d", step)
        dew_c = dew_k - 273.15 if dew_k is not None else None
        wind10 = math.hypot(u10, v10)
        u100, v100 = get("100u", step), get("100v", step)
        wind100 = math.hypot(u100, v100) if u100 is not None and v100 is not None else None
        shear = math.hypot(u100-u10, v100-v10) if u100 is not None and v100 is not None else None
        cloud, tcw, pressure = get("tcc", step), get("tcw", step), get("msl", step)
        rain = 0.0 if step == 0 else increment("tp", step, 1.0)
        solar = 0.0 if step == 0 else increment("ssrd", step, 1.0 / (6 * 3600.0))
        valid = run_time + timedelta(hours=step)
        row = {
            "timestamp": valid.isoformat(),
            "temperature_c": round(temp_c, 3),
            "wind_kmh": round(wind10 * 3.6, 3),
            "wind_10m_kmh": round(wind10 * 3.6, 3),
            "wind_direction_deg": round((math.degrees(math.atan2(-u10, -v10)) + 360.0) % 360.0, 2),
        }
        if dew_c is not None:
            row["dew_point_c"] = round(dew_c, 3)
            row["humidity_pct"] = round(_relative_humidity(temp_c, dew_c), 2)
        if wind100 is not None:
            row["wind_100m_kmh"] = round(wind100 * 3.6, 3)
            row["wind_vector_shear_10_100_kmh"] = round(shear * 3.6, 3)
        if rain is not None:
            row["precipitation_mm"] = round(rain, 4)
        if solar is not None:
            row["solar_radiation_w_m2"] = round(solar, 2)
        if cloud is not None:
            row["cloud_cover_pct"] = round(cloud, 2)
        if tcw is not None:
            row["total_column_water_mm"] = round(tcw, 3)
        if pressure is not None:
            row["pressure_hpa"] = round(pressure / 100.0, 2)
        records.append(row)

    if len(records) < 2:
        raise RuntimeError("AIFS zwrócił zbyt mało kompletnych rekordów.")
    return {
        "model": "AIFS Single deterministic",
        "forecast_run_utc": run_time.isoformat(),
        "resolution": "0.25°",
        "nearest_grid_point": grid_point,
        "records": records,
    }


def compare_ifs_aifs(ifs_data: dict, aifs_data: dict) -> dict:
    """Compare only coincident valid times; precipitation is aligned to 6h."""
    if ifs_data["forecast_run_utc"] != aifs_data["forecast_run_utc"]:
        raise RuntimeError("IFS i AIFS mają różne cykle inicjalizacji; porównanie anulowano.")
    ifs = {row["timestamp"]: row for row in ifs_data["records"]}
    comparisons = []
    for ai in aifs_data["records"]:
        valid = datetime.fromisoformat(ai["timestamp"])
        current = ifs.get(valid.isoformat())
        if current is None:
            continue
        if valid == datetime.fromisoformat(ifs_data["forecast_run_utc"]):
            ifs_rain6 = 0.0
            ifs_solar6 = 0.0
        else:
            previous_time = (valid - timedelta(hours=3)).isoformat()
            previous = ifs.get(previous_time)
            if previous is None:
                continue
            rain_values = (previous.get("precipitation_mm"), current.get("precipitation_mm"))
            solar_values = (previous.get("solar_radiation_w_m2"), current.get("solar_radiation_w_m2"))
            if any(value is None for value in rain_values):
                ifs_rain6 = None
            else:
                ifs_rain6 = sum(rain_values)
            if any(value is None for value in solar_values):
                ifs_solar6 = None
            else:
                ifs_solar6 = sum(solar_values) / 2.0

        def delta(a, b):
            return round(a - b, 3) if a is not None and b is not None else None

        comparisons.append({
            "timestamp": ai["timestamp"],
            "ifs_temperature_c": current.get("temperature_c"),
            "aifs_temperature_c": ai.get("temperature_c"),
            "aifs_minus_ifs_temperature_c": delta(ai.get("temperature_c"), current.get("temperature_c")),
            "ifs_wind_10m_kmh": current.get("wind_10m_kmh"),
            "aifs_wind_10m_kmh": ai.get("wind_10m_kmh"),
            "aifs_minus_ifs_wind_10m_kmh": delta(ai.get("wind_10m_kmh"), current.get("wind_10m_kmh")),
            "ifs_precipitation_6h_mm": ifs_rain6,
            "aifs_precipitation_6h_mm": ai.get("precipitation_mm"),
            "aifs_minus_ifs_precipitation_6h_mm": delta(ai.get("precipitation_mm"), ifs_rain6),
            "ifs_solar_6h_mean_w_m2": ifs_solar6,
            "aifs_solar_6h_mean_w_m2": ai.get("solar_radiation_w_m2"),
            "aifs_minus_ifs_solar_w_m2": delta(ai.get("solar_radiation_w_m2"), ifs_solar6),
            "ifs_cloud_cover_pct": current.get("cloud_cover_pct"),
            "aifs_cloud_cover_pct": ai.get("cloud_cover_pct"),
            "aifs_minus_ifs_cloud_cover_pct": delta(ai.get("cloud_cover_pct"), current.get("cloud_cover_pct")),
        })

    if len(comparisons) < 2:
        raise RuntimeError("Brak wystarczającej liczby wspólnych terminów IFS/AIFS do porównania.")
    temp_diffs = [abs(row["aifs_minus_ifs_temperature_c"]) for row in comparisons if row["aifs_minus_ifs_temperature_c"] is not None]
    wind_diffs = [abs(row["aifs_minus_ifs_wind_10m_kmh"]) for row in comparisons if row["aifs_minus_ifs_wind_10m_kmh"] is not None]
    rain_diffs = [abs(row["aifs_minus_ifs_precipitation_6h_mm"]) for row in comparisons if row["aifs_minus_ifs_precipitation_6h_mm"] is not None]
    solar_diffs = [abs(row["aifs_minus_ifs_solar_w_m2"]) for row in comparisons if row["aifs_minus_ifs_solar_w_m2"] is not None]
    cloud_diffs = [abs(row["aifs_minus_ifs_cloud_cover_pct"]) for row in comparisons if row["aifs_minus_ifs_cloud_cover_pct"] is not None]
    return {
        "source": "ECMWF Open Data",
        "models": ["IFS deterministic", "AIFS Single deterministic"],
        "forecast_run_utc": ifs_data["forecast_run_utc"],
        "resolution": "0.25°",
        "comparison_steps_hours": 6,
        "comparison": comparisons,
        "ifs_records": ifs_data["records"],
        "nearest_grid_point": ifs_data["nearest_grid_point"],
        "summary": {
            "max_abs_temperature_difference_c": round(max(temp_diffs), 2) if temp_diffs else None,
            "max_abs_wind_difference_kmh": round(max(wind_diffs), 2) if wind_diffs else None,
            "max_abs_precipitation_difference_6h_mm": round(max(rain_diffs), 2) if rain_diffs else None,
            "max_abs_solar_difference_w_m2": round(max(solar_diffs), 2) if solar_diffs else None,
            "max_abs_cloud_cover_difference_pct": round(max(cloud_diffs), 2) if cloud_diffs else None,
            "coincident_valid_times": len(comparisons),
        },
        "interpretation": "Model disagreement is descriptive only. Neither model is treated as ground truth; no accuracy, confidence or probability score is inferred.",
        "attribution": ECMWF_ATTRIBUTION,
        "licence": "CC BY 4.0",
        "licence_url": "https://creativecommons.org/licenses/by/4.0/",
        "source_url": "https://www.ecmwf.int/en/forecasts/datasets/open-data",
        "disclaimer": ECMWF_DISCLAIMER,
    }


class Handler(BaseHTTPRequestHandler):
    server_version = "ATMOSPHERE-X-local/1"

    def log_message(self, _format, *args):
        # Do not log request paths or coordinates.
        return

    def _send(self, status: int, payload: bytes, content_type: str):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        host = (self.headers.get("Host") or "").lower()
        port = self.server.server_port
        if host not in {f"127.0.0.1:{port}", f"localhost:{port}"}:
            return self._send(403, b"Forbidden host", "text/plain; charset=utf-8")
        origin = self.headers.get("Origin")
        if origin and origin not in {
            f"http://127.0.0.1:{port}", f"http://localhost:{port}"
        }:
            return self._send(403, b"Forbidden origin", "text/plain; charset=utf-8")
        fetch_site = self.headers.get("Sec-Fetch-Site")
        if fetch_site and fetch_site not in {"same-origin", "none"}:
            return self._send(403, b"Forbidden request context", "text/plain; charset=utf-8")
        parsed = urlparse(self.path)
        if parsed.path in ("/", "/index.html"):
            page = (ROOT / "index.html").read_bytes()
            return self._send(200, page, "text/html; charset=utf-8")
        if parsed.path == "/assets/ne_110m_land.geojson":
            # Bundled public-domain Natural Earth geometry; served locally only.
            asset = ROOT / "assets" / "ne_110m_land.geojson"
            if not asset.is_file():
                return self._send(404, b"Map asset not found", "text/plain; charset=utf-8")
            return self._send(200, asset.read_bytes(), "application/geo+json; charset=utf-8")
        if parsed.path not in {"/api/forecast", "/api/model-audit", "/api/regional-grid"}:
            return self._send(404, b"Not found", "text/plain; charset=utf-8")

        try:
            query = parse_qs(parsed.query, strict_parsing=True)
            lat = float(query["lat"][0])
            lon = float(query["lon"][0])
            _valid_coordinate(lat, lon)
            with FETCH_LOCK:
                grib_path = _download_grib()
                if parsed.path == "/api/regional-grid":
                    result = decode_regional_grid(grib_path, lat, lon)
                elif parsed.path == "/api/forecast":
                    result = decode_point(grib_path, lat, lon)
                else:
                    ifs_data = decode_point(grib_path, lat, lon)
                    run_time = datetime.fromisoformat(ifs_data["forecast_run_utc"])
                    aifs_path = _download_aifs(run_time)
                    aifs_data = decode_aifs_point(aifs_path, lat, lon)
                    result = compare_ifs_aifs(ifs_data, aifs_data)
            body = json.dumps(result, ensure_ascii=False, allow_nan=False).encode("utf-8")
            return self._send(200, body, "application/json; charset=utf-8")
        except (KeyError, ValueError) as exc:
            body = json.dumps({"error": str(exc)}, ensure_ascii=False).encode("utf-8")
            return self._send(400, body, "application/json; charset=utf-8")
        except Exception as exc:
            body = json.dumps({"error": str(exc)}, ensure_ascii=False).encode("utf-8")
            return self._send(502, body, "application/json; charset=utf-8")


def main():
    host = "127.0.0.1"
    port = int(os.environ.get("ATMOSPHERE_X_PORT", "8765"))
    print(f"ATMOSPHERE X local live dashboard: http://{host}:{port}/")
    print("Coordinates stay on this device; ECMWF requests contain no coordinates.")
    print("Press Ctrl+C to stop.")
    ThreadingHTTPServer((host, port), Handler).serve_forever()


if __name__ == "__main__":
    main()
