"""Regression checks for the optional local ECMWF live-data bridge."""
import ast
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import ecmwf_local_server as live  # noqa: E402


class EcmwfLocalBridgeTests(unittest.TestCase):
    def test_server_binds_only_loopback(self):
        source = (ROOT / "app" / "ecmwf_local_server.py").read_text(encoding="utf-8")
        self.assertIn('host = "127.0.0.1"', source)
        self.assertNotIn('host = "0.0.0.0"', source)
        self.assertIn("Forbidden origin", source)

    def test_coordinate_validation(self):
        live._valid_coordinate(50.67, 17.92)
        with self.assertRaises(ValueError):
            live._valid_coordinate(91, 17.92)
        with self.assertRaises(ValueError):
            live._valid_coordinate(50.67, 181)

    def test_relative_humidity_is_bounded(self):
        rh = live._relative_humidity(20.0, 10.0)
        self.assertGreater(rh, 0)
        self.assertLess(rh, 100)

    def test_ecmwf_request_does_not_include_coordinates(self):
        source = (ROOT / "app" / "ecmwf_local_server.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        calls = [
            node for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "retrieve"
        ]
        self.assertEqual(len(calls), 2)
        for call in calls:
            keywords = {kw.arg for kw in call.keywords}
            self.assertFalse({"lat", "lon", "latitude", "longitude"} & keywords)
        self.assertIn('param=PARAMS', source)
        self.assertIn('param=AIFS_PARAMS', source)
        self.assertEqual(source.count("maximum_retries=2, retry_after=10"), 2)

    def test_retrieval_uses_only_published_ifs_surface_parameters(self):
        self.assertEqual(
            set(live.PARAMS),
            {"2t", "2d", "10u", "10v", "100u", "100v", "10fg",
             "tcc", "tp", "mucape", "tcw", "ssrd", "msl"},
        )
        self.assertEqual(live.STEPS, list(range(0, 73, 3)))
        self.assertEqual(
            set(live.AIFS_PARAMS),
            {"2t", "2d", "10u", "10v", "100u", "100v", "tcc", "tp", "tcw", "ssrd", "msl"},
        )
        self.assertEqual(live.AIFS_STEPS, list(range(0, 73, 6)))
        source = (ROOT / "app" / "ecmwf_local_server.py").read_text(encoding="utf-8")
        self.assertIn("wind_vector_shear_10_100_kmh", source)
        self.assertIn('increment("tp", step, 1000.0)', source)
        self.assertIn('increment("tp", step, 1.0)', source)
        self.assertIn("row[\"cloud_cover_pct\"] = round(cloud, 2)", source)
        self.assertIn('"/api/model-audit"', source)

    def test_cache_contains_only_global_forecast_file(self):
        self.assertEqual(live.CACHE_FILE.name, "ecmwf_ifs_025_surface_72h.grib2")
        self.assertNotIn("lat", live.CACHE_FILE.name.lower())
        self.assertNotIn("lon", live.CACHE_FILE.name.lower())

    def test_coordinates_are_not_written_to_request_logs(self):
        source = (ROOT / "app" / "ecmwf_local_server.py").read_text(encoding="utf-8")
        self.assertIn("def log_message(self, _format, *args):", source)
        self.assertIn("return", source[source.index("def log_message"):source.index("def _send")])

    def test_regional_grid_endpoint_uses_local_crop_of_global_grib(self):
        source = (ROOT / "app" / "ecmwf_local_server.py").read_text(encoding="utf-8")
        self.assertIn('"/api/regional-grid"', source)
        self.assertIn("decode_regional_grid(grib_path, lat, lon)", source)
        self.assertIn('eccodes.codes_get_array(gid, "latitudes")', source)
        self.assertIn('eccodes.codes_get_array(gid, "longitudes")', source)
        self.assertIn('eccodes.codes_get_array(gid, "values")', source)
        self.assertIn("distance_km > radius_km", source)
        self.assertIn("no interpolation or synthetic spatial values", source)
        self.assertIn("Native ECMWF grid cells cropped locally", source)
        self.assertIn("abs(value) < 1e10", source)

    def test_regional_grid_map_is_requested_only_from_local_same_origin_api(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn("async function loadRegionalGrid(lat,lon)", html)
        self.assertIn("fetch('/api/regional-grid?lat='", html)
        self.assertIn("regionalGrid=payload", html)
        self.assertIn("ECMWF IFS · NATIVE GRID CELLS · +3 H", html)
        self.assertIn("nie wysłano ich do ECMWF", html)
        self.assertIn("Nie zastąpiono jej danymi syntetycznymi", html)

    def test_ifs_aifs_comparison_aligns_precipitation_to_six_hour_periods(self):
        run = datetime(2026, 1, 1, tzinfo=timezone.utc)
        stamp = lambda hours: (run + timedelta(hours=hours)).isoformat()
        ifs_records = [
            {"timestamp": stamp(step), "temperature_c": 10.0, "wind_10m_kmh": 20.0,
             "precipitation_mm": rain, "solar_radiation_w_m2": 100.0,
             "cloud_cover_pct": 50.0}
            for step, rain in [(0, 0.0), (3, 1.0), (6, 2.0), (9, 3.0), (12, 4.0)]
        ]
        aifs_records = [
            {"timestamp": stamp(step), "temperature_c": 10.5, "wind_10m_kmh": 21.0,
             "precipitation_mm": rain, "solar_radiation_w_m2": 100.0,
             "cloud_cover_pct": 52.0}
            for step, rain in [(0, 0.0), (6, 3.0), (12, 7.0)]
        ]
        ifs_data = {
            "forecast_run_utc": run.isoformat(),
            "nearest_grid_point": {"latitude": 50.67, "longitude": 17.92, "distance_km": 0.1},
            "records": ifs_records,
        }
        aifs_data = {"forecast_run_utc": run.isoformat(), "records": aifs_records}
        result = live.compare_ifs_aifs(ifs_data, aifs_data)
        self.assertEqual(result["summary"]["coincident_valid_times"], 3)
        self.assertEqual(result["summary"]["max_abs_precipitation_difference_6h_mm"], 0.0)
        self.assertEqual(result["comparison"][1]["ifs_precipitation_6h_mm"], 3.0)
        self.assertEqual(result["comparison"][2]["ifs_precipitation_6h_mm"], 7.0)
        self.assertEqual(result["summary"]["max_abs_solar_difference_w_m2"], 0.0)
        self.assertEqual(result["summary"]["max_abs_cloud_cover_difference_pct"], 2.0)
        self.assertNotIn("confidence_score", result)
        self.assertNotIn("accuracy", result)

    def test_ifs_aifs_comparison_rejects_mismatched_cycles(self):
        with self.assertRaises(RuntimeError):
            live.compare_ifs_aifs(
                {"forecast_run_utc": "2026-01-01T00:00:00+00:00", "records": []},
                {"forecast_run_utc": "2026-01-01T06:00:00+00:00", "records": []},
            )


if __name__ == "__main__":
    unittest.main()
