import contextlib
import datetime as dt
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from watchsnapshot.__main__ import main
from watchsnapshot.contract import (ACTIVITY_MAX, DAILY_MAX, MAX_BYTES, ContractError,
                                    inspect_file, inspect_snapshot)
from watchsnapshot.snapshot import collect

DAY = "2025-01-15"
REPO = Path(__file__).resolve().parents[1]
PRIVATE = "secret-canary-not-for-output"


def fixture():
    return {
        "schema_version": 1, "source": "synthetic", "generated_at": DAY + "T12:30:00Z",
        "window": {"start": DAY, "end": "2025-01-17"},
        "daily": [{"date": DAY, "sleep_minutes": 420.5, "steps": 0}],
        "activities": [{"date": DAY, "type": "strength_training", "duration_minutes": 43.5}],
        "warnings": [PRIVATE],
    }


class ContractTests(unittest.TestCase):
    def test_summary_outputs_counts_not_values_or_warning_text(self):
        report = inspect_snapshot(fixture())
        self.assertEqual(report["window"]["days"], 3)
        self.assertEqual((report["daily_rows"], report["activities"], report["warning_count"]), (1, 1, 1))
        self.assertEqual(report["coverage"]["daily"]["sleep_minutes"], 1)
        self.assertEqual(report["coverage"]["daily"]["steps"], 1)
        self.assertEqual(report["coverage"]["daily"]["hrv_ms"], 0)
        self.assertEqual(report["coverage"]["activities"]["duration_minutes"], 1)
        serialized = json.dumps(report)
        for hidden in ("420.5", "43.5", PRIVATE, "strength_training"):
            self.assertNotIn(hidden, serialized)

    def test_rejects_extra_fields_at_every_level_without_echoing_them(self):
        for field in (None, "window", "daily", "activities"):
            data = fixture()
            target = data if field is None else data[field]
            if isinstance(target, list):
                target = target[0]
            target[PRIVATE] = "external-source"
            with self.subTest(field=field), self.assertRaises(ContractError) as raised:
                inspect_snapshot(data)
            self.assertNotIn(PRIVATE, str(raised.exception))
            self.assertNotIn("external-source", str(raised.exception))

    def test_requires_strict_field_types_and_finite_numbers(self):
        for value in (True, float("nan"), float("inf"), -float("inf"), 10**1000, "410", None, -1, 1441):
            data = fixture()
            data["daily"][0]["sleep_minutes"] = value
            with self.subTest(value=str(value)[:24]), self.assertRaises(ContractError):
                inspect_snapshot(data)

    def test_rejects_invalid_timestamps_dates_ranges_and_duplicate_days(self):
        for value in (DAY, DAY + "T00:00:00", "0000-02-29T12:00:00Z", "2025-02-30T12:00:00Z",
                      DAY + "T23:00:60Z", DAY + "T12:00:00Z\n"):
            data = fixture()
            data["generated_at"] = value
            with self.assertRaises(ContractError):
                inspect_snapshot(data)
        cases = [
            {"window": {"start": "2025-01-16", "end": "2025-01-14"}},
            {"window": {"start": DAY, "end": "2099-01-16"}},
            {"daily": [{"date": "2025-01-16"}, {"date": "2025-01-16"}]},
            {"daily": [{"date": DAY + "\n"}]},
            {"activities": [{"date": "2025-01-18", "type": "running"}]},
            {"activities": [{"date": DAY, "type": "Many words"}]},
            {"activities": [{"date": DAY, "type": "running\n"}]},
            {"schema_version": True},
            {"warnings": [""]},
            {"warnings": ["x" * 301]},
        ]
        for change in cases:
            with self.subTest(change=change), self.assertRaises(ContractError):
                inspect_snapshot(fixture() | change)

    def test_rejects_malformed_oversized_and_duplicate_key_input_without_leak(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / f"{PRIVATE}.json"
            samples = [
                b'{"source":"hidden", "source":"duplicate"}',
                b'{"not-json":NaN}',
                b'<not-a-snapshot>',
                b'\xffinvalid-utf8',
                b'[' * 2000 + b'0' + b']' * 2000,
            ]
            for sample in samples:
                p.write_bytes(sample)
                with self.assertRaises(ContractError) as raised:
                    inspect_file(p)
                self.assertNotIn(PRIVATE, str(raised.exception))
            with p.open("wb") as h:
                h.truncate(MAX_BYTES + 1)
            with self.assertRaisesRegex(ContractError, "5 MiB"):
                inspect_file(p)

    def test_canonical_schema_and_runtime_metric_bounds_match(self):
        schema = json.loads((REPO / "schema" / "snapshot-v1.schema.json").read_text())
        self.assertEqual(schema["properties"]["schema_version"]["const"], 1)
        for key, bound in (("daily", DAILY_MAX), ("activity", ACTIVITY_MAX)):
            self.assertIs(schema["$defs"][key]["additionalProperties"], False)
            fields = schema["$defs"][key]["properties"]
            self.assertEqual({name: field["maximum"] for name, field in fields.items()
                              if field.get("type") == "number"}, bound)

    def test_actual_collector_output_satisfies_contract(self):
        class Fake:
            get_daily_summaries = lambda self, a, b: {"data": [{"calendarDate": str(a), "totalSteps": 5}]}
            get_daily_sleep_summaries = lambda self, a, b: [{"calendarDate": str(a), "sleepTimeSeconds": 25200}]
            get_daily_hrv_summaries = lambda self, a, b: {"hrvSummaries": []}
            get_daily_body_battery = lambda self, a, b: []
            get_daily_steps = lambda self, a, b: []
            search_activities = lambda self, **kw: [{"startTimeLocal": DAY + "T08:00:00", "duration": 720,
                "activityType": {"typeKey": "running"}, "activityName": PRIVATE}]

        date = dt.date.fromisoformat(DAY)
        result = collect(Fake(), date, date)
        self.assertEqual(result["source"], "garmin")
        self.assertEqual(inspect_snapshot(result)["coverage"]["daily"]["sleep_minutes"], 1)
        self.assertEqual(inspect_snapshot(result)["coverage"]["activities"]["duration_minutes"], 1)
        self.assertNotIn(PRIVATE, json.dumps(result))

    def test_cli_entrypoint_json_and_invalid_path_exit(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / f"{PRIVATE}.json"
            p.write_text(json.dumps(fixture()))
            args = [sys.executable, "-m", "watchsnapshot", "inspect", str(p), "--json"]
            result = subprocess.run(args, cwd=REPO, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, msg=result.stderr)
            self.assertEqual(json.loads(result.stdout)["warning_count"], 1)
            self.assertNotIn(PRIVATE, result.stdout)
            self.assertNotIn(PRIVATE, result.stderr)
            p.unlink()
            fail = subprocess.run(args, cwd=REPO, capture_output=True, text=True)
            self.assertEqual(fail.returncode, 1)
            self.assertEqual(fail.stdout, "")
            self.assertNotIn(PRIVATE, fail.stderr)

    def test_inspection_does_not_request_a_client_even_with_no_key(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "snapshot.json"
            p.write_text(json.dumps(fixture()))
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(main(["inspect", str(p)], environ={},
                                      client_factory=lambda _: self.fail("unexpected network")), 0)
            message = output.getvalue()
            self.assertIn("Warnings: 1", message)
            self.assertIn("sleep_minutes: 1/3", message)
            self.assertNotIn(PRIVATE, message)
