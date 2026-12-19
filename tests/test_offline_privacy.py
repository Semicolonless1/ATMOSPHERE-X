"""Regression checks for the offline-only, no-user-data policy.

Run locally with: python -m unittest discover -s tests -v
No network access or third-party test package is required.
"""
import ast
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.atmosphere_x import read_dataset  # noqa: E402
from app.data_engine import normalize_observations  # noqa: E402
from app.risk_calculator import (  # noqa: E402
    bulk_wind_shear_kmh,
    precipitation_rate_mm_h,
    threshold_check,
)
from app.atmosphere_engine import (
    dew_point_c,
    derive_observation,
    rolling_precipitation_mm,
    time_coverage_summary,
    saturation_vapor_pressure_hpa,
    vapor_pressure_deficit_hpa,
)  # noqa: E402


class OfflinePrivacyTests(unittest.TestCase):
    def test_desktop_source_has_no_network_or_tracking_imports(self):
        source = (ROOT / "app" / "atmosphere_x.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split(".")[0])
        forbidden = {
            "requests", "urllib", "http", "httpx", "socket", "ftplib",
            "webbrowser", "smtplib",
        }
        self.assertFalse(imported & forbidden, imported & forbidden)
        self.assertNotIn("simpledialog", source)
        self.assertNotIn("self.provenance", source)
        self.assertNotIn("self.source_path", source)

    def test_browser_import_uses_weather_field_allowlist(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn("'wind_500m_kmh'", html)
        self.assertIn("'total_column_water_mm'", html)
        self.assertIn("if(!ALLOWED.has(k)", html)
        self.assertIn("'wind_100m_kmh'", html)

    def test_browser_flash_flood_demo_requires_rainfall_semantics_and_checks_coverage(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        for marker in (
            "function flashFloodDiagnostics()",
            "windows=[1,3,6]",
            "expectedInterval",
            "if(profile==='flood'&&$('expectedInterval'))$('expectedInterval').value='180';",
            "startCovered",
            "selected.some(r=>n(r.precipitation_mm)===null)",
            "expected<=hours*60",
            "duplicate",
            "cape_j_kg",
            "cin_j_kg",
            "total_column_water_mm",
            "rainSemantics",
            "unconfirmed",
            "nie obliczamy skuteczności, prawdopodobieństwa ani wyprzedzenia detekcji",
        ):
            self.assertIn(marker, html, marker)
        self.assertIn("$('rainSemantics').value='unconfirmed'", html)
        self.assertIn("$('rainSemantics').value='increment'", html)

    def test_browser_uses_only_same_origin_local_weather_bridge(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        script = html.split("<script>", 1)[-1]
        self.assertIn("fetch('/api/forecast?lat=", script)
        self.assertIn("fetch('/api/model-audit?lat=", script)
        for marker in (
            "fetch('http", 'fetch("http', "XMLHttpRequest", "WebSocket",
            "sendBeacon(", "localStorage", "sessionStorage", "indexedDB",
            "document.cookie", "navigator.geolocation", "<script src=",
            '<link rel="preconnect"', "api.open-meteo.com",
            "geocoding-api.open-meteo.com",
        ):
            self.assertNotIn(marker, html, marker)

    def test_json_embedded_metadata_is_not_returned_or_retained(self):
        rows = [{
            "temperature_c": 12,
            "wind_kmh": 20,
            "precipitation_mm": 1.5,
            "timestamp": "2026-01-01T00:00:00Z",
            "user_name": "must not be retained",
            "email": "not-an-address@example.invalid",
            "device_id": "must-not-be-retained",
        }]
        payload = {
            "metadata": {
                "user_name": "must not be retained",
                "email": "not-an-address@example.invalid",
                "source": "dataset provider",
            },
            "data": rows,
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sample.json"
            path.write_text(json.dumps(payload), encoding="utf-8")
            result = read_dataset(path)
        self.assertEqual(result, [{
            "temperature_c": 12,
            "wind_kmh": 20,
            "precipitation_mm": 1.5,
            "timestamp": "2026-01-01T00:00:00Z",
        }])
        self.assertNotIn("metadata", result[0])
        self.assertNotIn("email", result[0])
        self.assertNotIn("device_id", result[0])

    def test_csv_import_returns_only_weather_rows(self):
        csv_text = (
            "temperature_c,wind_kmh,precipitation_mm,email,device_id\n"
            "12,20,1.5,private@example.invalid,device-secret\n"
            "10,15,0,other@example.invalid,device-secret\n"
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sample.csv"
            path.write_text(csv_text, encoding="utf-8")
            result = read_dataset(path)
        self.assertEqual(len(result), 2)
        self.assertEqual(result[0]["temperature_c"], "12")
        self.assertNotIn("email", result[0])
        self.assertNotIn("device_id", result[0])

    def test_no_hosted_ci_or_remote_build_workflow_exists(self):
        workflow_dir = ROOT / ".github" / "workflows"
        self.assertFalse(workflow_dir.exists(),
                         "Hosted CI would process repository code outside the local machine")

    def test_desktop_has_no_user_tracking_or_persistence_mechanisms(self):
        source = (ROOT / "app" / "atmosphere_x.py").read_text(encoding="utf-8").lower()
        forbidden = (
            "requests.", "urllib.", "httpx.", "socket.", "websocket",
            "sendbeacon", "localstorage", "sessionstorage", "indexeddb",
        )
        for marker in forbidden:
            self.assertNotIn(marker, source, marker)

    def test_privacy_policy_explicitly_prohibits_collection_and_telemetry(self):
        policy = (ROOT / "docs" / "PRIVACY.md").read_text(encoding="utf-8").lower()
        for marker in ("nie zbiera żadnych danych użytkowników",
                       "telemetrii", "nie wysyła danych",
                       "nie tworzy kont", "lokalny plik"):
            self.assertIn(marker, policy)


    def test_magnus_saturation_vapor_pressure_reference(self):
        # At 20 C, Magnus saturation vapour pressure is approximately 23.3 hPa.
        self.assertAlmostEqual(saturation_vapor_pressure_hpa(20), 23.3, delta=0.2)

    def test_dew_point_at_saturation_equals_air_temperature(self):
        self.assertAlmostEqual(dew_point_c(18, 100), 18.0, places=8)

    def test_vapor_pressure_deficit_is_zero_at_full_humidity(self):
        self.assertAlmostEqual(vapor_pressure_deficit_hpa(25, 100), 0.0, places=10)

    def test_physics_rejects_invalid_humidity_and_temperature(self):
        with self.assertRaises(ValueError):
            dew_point_c(20, 0)
        with self.assertRaises(ValueError):
            vapor_pressure_deficit_hpa(20, 110)
        with self.assertRaises(ValueError):
            saturation_vapor_pressure_hpa(80)

    def test_zero_humidity_keeps_vpd_but_omits_undefined_dew_point(self):
        result = derive_observation({"temperature_c": 20, "humidity_pct": 0})
        self.assertIn("vapor_pressure_deficit_hpa", result)
        self.assertNotIn("dew_point_c", result)

    def test_derived_observation_discards_non_weather_metadata(self):
        result = derive_observation({
            "temperature_c": 20,
            "humidity_pct": 50,
            "email": "private@example.invalid",
            "device_id": "not-retained",
        })
        self.assertNotIn("email", result)
        self.assertNotIn("device_id", result)
        self.assertIn("dew_point_c", result)
        self.assertIn("vapor_pressure_deficit_hpa", result)

    def test_rolling_precipitation_window_respects_timestamp_cutoff(self):
        observations = [
            {"timestamp": "2026-01-01T00:00:00Z", "precipitation_mm": 1},
            {"timestamp": "2026-01-01T01:00:00Z", "precipitation_mm": 2},
            {"timestamp": "2026-01-01T04:00:00Z", "precipitation_mm": 4},
        ]
        result = rolling_precipitation_mm(observations, 3)
        self.assertEqual([round(value, 6) for _, value in result], [1, 3, 6])

    def test_time_coverage_reports_duplicates_and_sampling_gaps(self):
        observations = [
            {"timestamp": "2026-01-01T04:00:00Z"},
            {"timestamp": "2026-01-01T01:00:00Z"},
            {"timestamp": "2026-01-01T01:00:00Z"},
            {"timestamp": "2026-01-01T00:00:00Z"},
        ]
        result = time_coverage_summary(observations)
        self.assertEqual(result["observation_count"], 4)
        self.assertEqual(result["unique_timestamp_count"], 3)
        self.assertEqual(result["duplicate_timestamp_count"], 1)
        self.assertEqual(result["median_interval_minutes"], 120)
        self.assertEqual(result["maximum_gap_hours"], 3)

    def test_rolling_precipitation_rejects_negative_amount(self):
        with self.assertRaises(ValueError):
            rolling_precipitation_mm([
                {"timestamp": "2026-01-01T00:00:00Z", "precipitation_mm": -1}
            ], 1)

    def test_rolling_precipitation_sorts_input_without_mutating_it(self):
        observations = [
            {"timestamp": "2026-01-01T01:00:00Z", "precipitation_mm": 2},
            {"timestamp": "2026-01-01T00:00:00Z", "precipitation_mm": 1},
        ]
        original = list(observations)
        result = rolling_precipitation_mm(observations, 2)
        self.assertEqual(result[-1][1], 3)
        self.assertEqual(observations, original)


    def test_normalizer_discards_personal_metadata_and_keeps_weather_fields(self):
        result = normalize_observations([{
            "timestamp": "2026-01-01T00:00:00Z",
            "temperature_c": 10,
            "wind_120m_kmh": 35,
            "cape_j_kg": 450,
            "email": "private@example.invalid",
            "device_id": "private-id",
        }])
        row = result["observations"][0]
        self.assertIn("wind_120m_kmh", row)
        self.assertIn("cape_j_kg", row)
        self.assertNotIn("email", row)
        self.assertNotIn("device_id", row)
        self.assertEqual(result["quality"]["issue_count"], 1)

    def test_normalizer_rejects_nonfinite_and_out_of_range_weather_values(self):
        with self.assertRaises(ValueError):
            normalize_observations([{"temperature_c": float("nan")}])
        with self.assertRaises(ValueError):
            normalize_observations([{"humidity_pct": 150}])

    def test_normalizer_flags_partial_time_coverage(self):
        result = normalize_observations([
            {"timestamp": "2026-01-01T00:00:00Z", "temperature_c": 1},
            {"temperature_c": 2},
        ])
        self.assertEqual(result["quality"]["timestamped_record_count"], 1)
        self.assertTrue(any(x["code"] == "PARTIAL_TIME_COVERAGE"
                            for x in result["quality"]["issues"]))

    def test_threshold_check_requires_explicit_threshold_and_never_returns_probability(self):
        result = threshold_check(42, 40, unit="km/h")
        self.assertEqual(result["status"], "EXCEEDS")
        self.assertIsNone(result["probability"])
        self.assertIsNone(result["safety_clearance"])
        self.assertEqual(threshold_check(20, 40)["status"], "WITHIN_LIMIT")

    def test_threshold_check_supports_lower_bound_and_rejects_invalid_direction(self):
        self.assertEqual(
            threshold_check(2, 5, direction="below")["status"], "EXCEEDS"
        )
        with self.assertRaises(ValueError):
            threshold_check(2, 5, direction="sideways")

    def test_precipitation_rate_requires_known_interval(self):
        self.assertAlmostEqual(precipitation_rate_mm_h(5, 15), 20)
        with self.assertRaises(ValueError):
            precipitation_rate_mm_h(5, 0)

    def test_bulk_wind_shear_is_speed_difference_not_vector_shear(self):
        self.assertAlmostEqual(bulk_wind_shear_kmh(10, 30, 1000), 20)
        with self.assertRaises(ValueError):
            bulk_wind_shear_kmh(10, 30, 0)

    def test_invalid_or_empty_dataset_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "empty.json"
            path.write_text('{"metadata":{"private":"x"},"data":[]}', encoding="utf-8")
            with self.assertRaises(ValueError):
                read_dataset(path)

    def test_flash_flood_precursor_rain_windows_and_tendencies(self):
        from app.flash_flood_engine import analyze_flash_flood_precursors
        rows = [
            {"timestamp": "2026-01-01T00:00:00Z", "precipitation_mm": 1,
             "cape_j_kg": 100, "total_column_water_mm": 20,
             "soil_moisture_pct": 40},
            {"timestamp": "2026-01-01T01:00:00Z", "precipitation_mm": 3,
             "cape_j_kg": 500, "total_column_water_mm": 24,
             "soil_moisture_pct": 41},
        ]
        result = analyze_flash_flood_precursors(
            rows, windows_hours=(1,), expected_interval_minutes=60
        )
        latest = result["diagnostics"][-1]
        self.assertEqual(latest["rainfall_windows"]["1h"]["accumulation_mm"], 4)
        self.assertEqual(latest["rainfall_windows"]["1h"]["coverage"], "COVERAGE_CHECKED")
        self.assertEqual(latest["tendencies"]["cape_j_kg"]["per_hour"], 400)
        self.assertEqual(latest["tendencies"]["total_column_water_mm"]["per_hour"], 4)
        self.assertEqual(latest["soil_moisture_pct"], 41)
        self.assertTrue(result["interpretation"]["no_probability"])

    def test_flash_flood_engine_marks_missing_window_start_incomplete(self):
        from app.flash_flood_engine import analyze_flash_flood_precursors
        rows = [
            {"timestamp": "2026-01-01T00:45:00Z", "precipitation_mm": 2},
            {"timestamp": "2026-01-01T01:00:00Z", "precipitation_mm": 1},
        ]
        result = analyze_flash_flood_precursors(
            rows, windows_hours=(1,), expected_interval_minutes=15
        )
        self.assertEqual(
            result["diagnostics"][-1]["rainfall_windows"]["1h"]["coverage"],
            "INCOMPLETE",
        )

    def test_flash_flood_engine_rejects_duplicate_or_bad_rainfall_semantics(self):
        from app.flash_flood_engine import analyze_flash_flood_precursors
        rows = [
            {"timestamp": "2026-01-01T00:00:00Z", "precipitation_mm": 1},
            {"timestamp": "2026-01-01T00:00:00Z", "precipitation_mm": 2},
        ]
        result = analyze_flash_flood_precursors(
            rows, windows_hours=(1,), expected_interval_minutes=60
        )
        self.assertEqual(
            result["diagnostics"][-1]["rainfall_windows"]["1h"]["coverage"],
            "INCOMPLETE",
        )
        with self.assertRaises(ValueError):
            analyze_flash_flood_precursors([
                {"timestamp": "2026-01-01T00:00:00Z", "precipitation_mm": -1}
            ])

    def test_flash_flood_engine_does_not_infer_trends_across_large_gaps(self):
        from app.flash_flood_engine import analyze_flash_flood_precursors
        result = analyze_flash_flood_precursors([
            {"timestamp": "2026-01-01T00:00:00Z", "cape_j_kg": 100},
            {"timestamp": "2026-01-01T03:00:00Z", "cape_j_kg": 900},
        ], windows_hours=(1,), expected_interval_minutes=60)
        self.assertNotIn("cape_j_kg", result["diagnostics"][-1]["tendencies"])

    def test_flash_flood_rule_comparison_uses_same_cases_and_reports_metrics(self):
        from app.flash_flood_validation import evaluate_flash_flood_rules
        samples = [
            {"rainfall_window_mm": 20, "cape_change_per_hour": 100,
             "tcw_change_per_hour": 2, "soil_moisture_pct": 80},
            {"rainfall_window_mm": 20, "cape_change_per_hour": 0,
             "tcw_change_per_hour": 0, "soil_moisture_pct": 20},
            {"rainfall_window_mm": 5, "cape_change_per_hour": 200,
             "tcw_change_per_hour": 4, "soil_moisture_pct": 90},
            {"rainfall_window_mm": 5, "cape_change_per_hour": 0,
             "tcw_change_per_hour": 0, "soil_moisture_pct": 10},
        ]
        result = evaluate_flash_flood_rules(
            samples, [True, False, True, False],
            rainfall_threshold_mm=15,
            supporting_thresholds={
                "cape_change_per_hour": {"direction": "above", "value": 50},
                "tcw_change_per_hour": {"direction": "above", "value": 1},
                "soil_moisture_pct": {"direction": "above", "value": 70},
            },
            minimum_supporting_signals=1,
            threshold_provenance="Predeclared synthetic unit test thresholds",
        )
        self.assertEqual(result["rainfall_only"]["true_positive"], 1)
        self.assertEqual(result["compound"]["true_positive"], 1)
        self.assertEqual(result["compound"]["false_positive"], 0)
        self.assertEqual(result["compound"]["recall"], 0.5)
        self.assertEqual(result["difference_compound_minus_rainfall"]["precision"], 0.5)
        self.assertEqual(result["status"], "HISTORICAL_RULE_COMPARISON_ONLY")

    def test_flash_flood_rule_comparison_missing_secondary_data_is_not_a_hit(self):
        from app.flash_flood_validation import evaluate_flash_flood_rules
        result = evaluate_flash_flood_rules(
            [{"rainfall_window_mm": 30}], [True], rainfall_threshold_mm=20,
            supporting_thresholds={"cape_change_per_hour": {"direction": "above", "value": 50}},
            threshold_provenance="Fixed before evaluation",
        )
        self.assertEqual(result["rainfall_only"]["recall"], 1)
        self.assertEqual(result["compound"]["recall"], 0)

    def test_flash_flood_rule_comparison_requires_labels_and_threshold_provenance(self):
        from app.flash_flood_validation import evaluate_flash_flood_rules
        args = dict(
            samples=[{"rainfall_window_mm": 10}], event_labels=[True],
            rainfall_threshold_mm=5,
            supporting_thresholds={"cape": {"direction": "above", "value": 1}},
            threshold_provenance="Frozen",
        )
        with self.assertRaises(ValueError):
            evaluate_flash_flood_rules(**{**args, "threshold_provenance": ""})
        with self.assertRaises(ValueError):
            evaluate_flash_flood_rules(**{**args, "event_labels": [1]})
        with self.assertRaises(ValueError):
            evaluate_flash_flood_rules(**{**args, "event_labels": []})


    def test_flash_flood_validation_aggregates_correlated_rows_by_episode(self):
        from app.flash_flood_validation import evaluate_flash_flood_rules
        samples = [
            {"rainfall_window_mm": 25, "cape_change": 100},
            {"rainfall_window_mm": 25, "cape_change": 100},
            {"rainfall_window_mm": 25, "cape_change": 0},
            {"rainfall_window_mm": 2, "cape_change": 0},
        ]
        result = evaluate_flash_flood_rules(
            samples, [True, True, False, False],
            rainfall_threshold_mm=20,
            supporting_thresholds={"cape_change": {"direction": "above", "value": 50}},
            threshold_provenance="Predeclared synthetic thresholds",
            episode_ids=["storm-A", "storm-A", "dry-period-A", "dry-period-B"],
        )
        self.assertEqual(result["rainfall_only"]["sample_count"], 4)
        self.assertEqual(result["event_level"]["rainfall_only"]["episode_count"], 3)
        self.assertEqual(result["event_level"]["rainfall_only"]["true_positive"], 1)
        self.assertEqual(result["event_level"]["rainfall_only"]["false_positive"], 1)
        self.assertEqual(result["event_level"]["rainfall_only"]["multirow_episode_count"], 1)
        self.assertEqual(
            result["event_level"]["rainfall_only"]["aggregation"],
            "ANY_PREDICTION_WITHIN_LABELLED_EPISODE",
        )

    def test_flash_flood_validation_rejects_mixed_labels_within_episode(self):
        from app.flash_flood_validation import evaluate_flash_flood_rules
        with self.assertRaises(ValueError):
            evaluate_flash_flood_rules(
                [{"rainfall_window_mm": 10}, {"rainfall_window_mm": 0}],
                [True, False], rainfall_threshold_mm=5,
                supporting_thresholds={"cape": {"direction": "above", "value": 1}},
                threshold_provenance="Frozen",
                episode_ids=["same-episode", "same-episode"],
            )

    def test_flash_flood_validation_requires_episode_ids_to_align(self):
        from app.flash_flood_validation import evaluate_flash_flood_rules
        with self.assertRaises(ValueError):
            evaluate_flash_flood_rules(
                [{"rainfall_window_mm": 10}], [True], rainfall_threshold_mm=5,
                supporting_thresholds={"cape": {"direction": "above", "value": 1}},
                threshold_provenance="Frozen", episode_ids=[],
            )


    def test_flash_flood_chronological_holdout_keeps_later_episodes_separate(self):
        from app.flash_flood_validation import evaluate_flash_flood_chronological_holdout
        samples = [
            {"timestamp": "2025-01-01T00:00:00Z", "rainfall_window_mm": 25, "cape": 100},
            {"timestamp": "2025-01-02T00:00:00Z", "rainfall_window_mm": 2, "cape": 0},
            {"timestamp": "2025-02-01T00:00:00Z", "rainfall_window_mm": 25, "cape": 100},
            {"timestamp": "2025-02-02T00:00:00Z", "rainfall_window_mm": 2, "cape": 0},
        ]
        result = evaluate_flash_flood_chronological_holdout(
            samples, [True, False, True, False], rainfall_threshold_mm=20,
            supporting_thresholds={"cape": {"direction": "above", "value": 50}},
            threshold_provenance="Thresholds fixed before holdout review",
            episode_ids=["dev-storm", "dev-dry", "test-storm", "test-dry"],
            cutoff_timestamp="2025-02-01T00:00:00Z",
            thresholds_frozen_at="2025-01-15T12:00:00Z",
        )
        self.assertEqual(result["status"], "CHRONOLOGICAL_HOLDOUT_EVALUATION")
        self.assertEqual(result["partition"]["development_sample_count"], 2)
        self.assertEqual(result["partition"]["holdout_sample_count"], 2)
        self.assertTrue(result["partition"]["episodes_disjoint_across_partitions"])
        self.assertEqual(result["holdout"]["event_level"]["rainfall_only"]["true_positive"], 1)

    def test_flash_flood_chronological_holdout_rejects_episode_crossing_cutoff(self):
        from app.flash_flood_validation import evaluate_flash_flood_chronological_holdout
        with self.assertRaises(ValueError):
            evaluate_flash_flood_chronological_holdout(
                [
                    {"timestamp": "2025-01-31T23:00:00Z", "rainfall_window_mm": 10},
                    {"timestamp": "2025-02-01T01:00:00Z", "rainfall_window_mm": 10},
                ], [True, True], rainfall_threshold_mm=5,
                supporting_thresholds={"cape": {"direction": "above", "value": 1}},
                threshold_provenance="Frozen", episode_ids=["same-storm", "same-storm"],
                cutoff_timestamp="2025-02-01T00:00:00Z",
                thresholds_frozen_at="2025-01-01T00:00:00Z",
            )

    def test_flash_flood_chronological_holdout_rejects_thresholds_frozen_after_cutoff(self):
        from app.flash_flood_validation import evaluate_flash_flood_chronological_holdout
        with self.assertRaises(ValueError):
            evaluate_flash_flood_chronological_holdout(
                [
                    {"timestamp": "2025-01-01T00:00:00Z", "rainfall_window_mm": 10},
                    {"timestamp": "2025-02-01T00:00:00Z", "rainfall_window_mm": 10},
                ], [True, False], rainfall_threshold_mm=5,
                supporting_thresholds={"cape": {"direction": "above", "value": 1}},
                threshold_provenance="Frozen", episode_ids=["dev", "test"],
                cutoff_timestamp="2025-02-01T00:00:00Z",
                thresholds_frozen_at="2025-02-02T00:00:00Z",
            )

    def test_flash_flood_chronological_holdout_requires_timezone_aware_timestamps(self):
        from app.flash_flood_validation import evaluate_flash_flood_chronological_holdout
        with self.assertRaises(ValueError):
            evaluate_flash_flood_chronological_holdout(
                [
                    {"timestamp": "2025-01-01T00:00:00", "rainfall_window_mm": 10},
                    {"timestamp": "2025-02-01T00:00:00Z", "rainfall_window_mm": 10},
                ], [True, False], rainfall_threshold_mm=5,
                supporting_thresholds={"cape": {"direction": "above", "value": 1}},
                threshold_provenance="Frozen", episode_ids=["dev", "test"],
                cutoff_timestamp="2025-02-01T00:00:00Z",
                thresholds_frozen_at="2025-01-01T00:00:00Z",
            )


    def test_flash_flood_leave_one_region_out_holds_each_region_out(self):
        from app.flash_flood_validation import evaluate_flash_flood_leave_one_region_out
        samples = [
            {"rainfall_window_mm": 30, "cape": 100},
            {"rainfall_window_mm": 2, "cape": 0},
            {"rainfall_window_mm": 25, "cape": 80},
            {"rainfall_window_mm": 1, "cape": 0},
        ]
        result = evaluate_flash_flood_leave_one_region_out(
            samples, [True, False, True, False], rainfall_threshold_mm=20,
            supporting_thresholds={"cape": {"direction": "above", "value": 50}},
            threshold_provenance="Predeclared synthetic thresholds",
            episode_ids=["r1-storm", "r1-dry", "r2-storm", "r2-dry"],
            region_ids=["north", "north", "south", "south"],
        )
        self.assertEqual(result["status"], "LEAVE_ONE_REGION_OUT_FIXED_RULE_EVALUATION")
        self.assertEqual(result["region_count"], 2)
        self.assertEqual([fold["held_out_region"] for fold in result["folds"]], ["north", "south"])
        self.assertEqual(result["folds"][0]["holdout"]["event_level"]["rainfall_only"]["episode_count"], 2)
        self.assertTrue(all(fold["episode_sets_disjoint"] for fold in result["folds"]))
        self.assertTrue(result["configuration"]["thresholds_are_fixed_not_fitted"])

    def test_flash_flood_leave_one_region_out_rejects_episode_spanning_regions(self):
        from app.flash_flood_validation import evaluate_flash_flood_leave_one_region_out
        with self.assertRaises(ValueError):
            evaluate_flash_flood_leave_one_region_out(
                [{"rainfall_window_mm": 10}, {"rainfall_window_mm": 0}],
                [True, True], rainfall_threshold_mm=5,
                supporting_thresholds={"cape": {"direction": "above", "value": 1}},
                threshold_provenance="Frozen", episode_ids=["same-storm", "same-storm"],
                region_ids=["north", "south"],
            )

    def test_flash_flood_leave_one_region_out_requires_two_regions(self):
        from app.flash_flood_validation import evaluate_flash_flood_leave_one_region_out
        with self.assertRaises(ValueError):
            evaluate_flash_flood_leave_one_region_out(
                [{"rainfall_window_mm": 10}], [True], rainfall_threshold_mm=5,
                supporting_thresholds={"cape": {"direction": "above", "value": 1}},
                threshold_provenance="Frozen", episode_ids=["storm"],
                region_ids=["north"],
            )

    def test_browser_map_is_interactive_world_map_without_external_map_services(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        for marker in (
            'id="weather-map"',
            'id="map-layer"',
            'function mapDraw()',
            'value="wind"',
            'value="rain"',
            'value="solar"',
            'value="cloud"',
            "assets/ne_110m_land.geojson",
            "pointerdown",
            "pointermove",
            "addEventListener('wheel'",
            "map-zoom-in",
            "map-reset",
            "Natural Earth",
            "nie jest to obserwacyjny radar",
        ):
            self.assertIn(marker, html, marker)
        self.assertTrue((ROOT / "assets" / "ne_110m_land.geojson").is_file())
        geo = json.loads((ROOT / "assets" / "ne_110m_land.geojson").read_text(encoding="utf-8"))
        self.assertEqual(geo.get("type"), "FeatureCollection")
        self.assertGreater(len(geo.get("features", [])), 0)
        for marker in (
            "tile.openstreetmap.org",
            "basemaps.cartocdn.com",
            "rainviewer.com",
            "openfreemap.org",
            "maplibre-gl",
            "leaflet",
        ):
            self.assertNotIn(marker, html.lower(), marker)

if __name__ == "__main__":
    unittest.main()
