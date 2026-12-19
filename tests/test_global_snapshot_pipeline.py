"""Contract checks for the GitHub Pages global snapshot pipeline."""
import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "build_global_snapshot.py"
WORKFLOW = ROOT / ".github" / "workflows" / "refresh-global-snapshot.yml"


class GlobalSnapshotPipelineTests(unittest.TestCase):
    def test_generator_is_valid_python(self):
        ast.parse(SCRIPT.read_text(encoding="utf-8"))

    def test_generator_has_no_user_location_inputs(self):
        source = SCRIPT.read_text(encoding="utf-8")
        tree = ast.parse(source)
        build = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "build")
        self.assertEqual(len(build.args.args), 0)
        self.assertNotIn("request.args", source)
        self.assertNotIn("latitude:", source)
        self.assertNotIn("longitude:", source)

    def test_workflow_publishes_to_repository_and_is_scheduled(self):
        workflow = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("schedule:", workflow)
        self.assertIn("workflow_dispatch:", workflow)
        self.assertIn("contents: write", workflow)
        self.assertIn("git push", workflow)
        self.assertIn("scripts/build_global_snapshot.py", workflow)

    def test_publish_step_stages_only_generated_data(self):
        workflow = WORKFLOW.read_text(encoding="utf-8")
        publish = workflow.split("name: Publish static snapshot to GitHub Pages source", 1)[1]
        self.assertIn("git reset --soft origin/main", publish)
        self.assertIn("git reset --quiet", publish)
        self.assertIn("git add -f -A data/", publish)
        self.assertNotIn("git add -f .github/", publish)

    def test_snapshot_schema_is_global_and_attributed(self):
        source = SCRIPT.read_text(encoding="utf-8")
        for token in (
            "atmosphere-x.global-grid.v1", "ECMWF IFS Open Data",
            "CC BY 4.0", "ECMWF_ATTRIBUTION",
            "forecast_run_utc", "valid_time_utc",
        ):
            if token == "ECMWF_ATTRIBUTION":
                self.assertIn("attribution", source)
            else:
                self.assertIn(token, source)
        self.assertIn("STRIDE = 4", source)
        self.assertIn("block_indices", source)
        self.assertIn("wind_10m_kmh_max", source)
        self.assertIn("precipitation_mm_3h_max", source)
        self.assertIn("maximum pooling", source.lower())


    def test_audit_generator_aggregates_aligned_local_peaks(self):
        audit = ROOT / "scripts" / "build_global_model_audit.py"
        source = audit.read_text(encoding="utf-8")
        ast.parse(source)
        for token in (
            "block_indices", "ifs_wind_10m_kmh_max",
            "aifs_wind_10m_kmh_max", "delta_wind_10m_kmh_max",
            "ifs_precipitation_6h_mm_max",
            "aifs_precipitation_6h_mm_max",
            "delta_precipitation_6h_mm_max",
        ):
            self.assertIn(token, source)

    def test_frontend_exposes_local_peak_layers(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn('value="wind_peak"', html)
        self.assertIn('value="rain_peak"', html)
        self.assertIn("delta_precipitation_6h_mm_max", html)
        self.assertIn("delta_wind_10m_kmh_max", html)

    def test_72h_series_generator_is_valid_and_attributed(self):
        series = ROOT / "scripts" / "build_global_forecast_series.py"
        source = series.read_text(encoding="utf-8")
        ast.parse(source)
        for token in ("global-series.v1", "range(0, 73, 6)", "gzip.GzipFile",
                      "forecast_horizon_hours", "CC BY 4.0", "attribution", "wind_shear_10_100_kmh"):
            self.assertIn(token, source)

    def test_frontend_exposes_forecast_timeline_anomalies_and_export(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        for token in ('id="forecast-slider"', 'id="forecast-play"',
                      'id="top-disagreements"', 'id="copy-snapshot"',
                      'id="licensing-dialog"', "loadForecastSeries",
                      "renderTopDisagreements", "copySelectedSnapshot"):
            self.assertIn(token, html)

    def test_frontend_fetches_only_static_snapshot(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn("data/global-forecast.json", html)
        self.assertIn("data/global-model-audit.json", html)
        self.assertIn('id="map-model"', html)
        self.assertIn("AIFS − IFS", html)
        self.assertNotIn("fetch('/api/forecast?", html)
        self.assertNotIn("fetch('/api/regional-grid?", html)
        self.assertIn('id="weather-map"', html)
        self.assertIn("mapCanvas.addEventListener('pointerdown'", html)
        self.assertIn("mapCanvas.addEventListener('wheel'", html)
        self.assertIn("function mapDraw()", html)


    def test_frontend_uses_private_offline_vector_map(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn('id="weather-map"', html)
        self.assertIn("function mapDraw()", html)
        self.assertIn("Bundled Natural Earth land geometry", html)
        self.assertIn("map-zoom-in", html)
        self.assertIn("map-zoom-out", html)
        self.assertIn("map-reset", html)
        self.assertNotIn("tiles.openfreemap.org", html)
        self.assertNotIn("nominatim.openstreetmap.org", html)
        self.assertNotIn("unpkg.com/maplibre", html)
        self.assertIn("data/global-forecast.json", html)

    def test_frontend_has_no_common_analytics_or_tracking_apis(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8").lower()
        for forbidden in (
            "google-analytics.com",
            "googletagmanager.com",
            "connect.facebook.net",
            "hotjar.com",
            "posthog",
            "plausible.io",
            "clarity.ms",
            "navigator.sendbeacon",
            "new websocket(",
            "eventsource(",
        ):
            self.assertNotIn(forbidden, html)



    def test_frontend_restores_interactive_offline_world_map(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn('id="weather-map"', html)
        self.assertIn("OFFLINE VECTOR MAP", html)
        self.assertIn("function drawEnergyThresholdChart()", html)
        self.assertIn("function mapDraw()", html)
        self.assertNotIn('id="street-map"', html)

if __name__ == "__main__":
    unittest.main()    def test_frontend_restores_private_offline_vector_map(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn('id="weather-map"', html)
        self.assertIn("OFFLINE VECTOR MAP", html)
        self.assertIn("function mapDraw()", html)
        self.assertIn("worldLand", html)
        self.assertIn("mapCanvas.addEventListener('pointerdown'", html)
        self.assertIn("mapCanvas.addEventListener('wheel'", html)
        self.assertNotIn("nominatim.openstreetmap.org", html)
        self.assertNotIn("tiles.openfreemap.org", html)
        self.assertIn("function drawEnergyThresholdChart()", html)
        self.assertIn("data/global-forecast.json", html)

    def test_frontend_has_no_common_analytics_or_tracking_apis(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8").lower()
        for forbidden in (
            "google-analytics.com",
            "googletagmanager.com",
            "connect.facebook.net",
            "hotjar.com",
            "posthog",
            "plausible.io",
            "clarity.ms",
            "navigator.sendbeacon",
            "new websocket(",
            "eventsource(",
        ):
            self.assertNotIn(forbidden, html)



    def test_frontend_restores_interactive_offline_world_map(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn('id="weather-map"', html)
        self.assertIn("OFFLINE VECTOR MAP", html)
        self.assertIn("function drawEnergyThresholdChart()", html)
        self.assertIn("function mapDraw()", html)
        self.assertNotIn('id="street-map"', html)

if __name__ == "__main__":
    unittest.main()
