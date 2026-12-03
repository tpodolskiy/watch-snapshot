import contextlib
import datetime as dt
import io
import json
import os
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch

from watchsnapshot.__main__ import load_key, main, write_snapshot, garmin_client
from watchsnapshot.snapshot import PullError, collect, date_chunks

START = dt.date(2025, 1, 15)
END = dt.date(2025, 1, 30)
NOW = dt.datetime(2025, 2, 1, tzinfo=dt.timezone.utc)


class ApiError(Exception):
    def __init__(self, code):
        super().__init__("untrusted upstream text: fake-private")
        self.status_code = code


class FakeGarmin:
    def __init__(self):
        self.fail = {}
        self.calls = []
        self.pages = {}

    def run(self, tag, first, last, data):
        self.calls.append((tag, first, last))
        if tag in self.fail:
            raise ApiError(self.fail[tag])
        return data

    def get_daily_sleep_summaries(self, first, last):
        return self.run("sleep", first, last, [{"calendarDate": str(first), "sleepTimeSeconds": 27000,
                        "sleepScores": {"overall": {"value": 84}}, "displayName": "fake-profile"}])

    def get_daily_hrv_summaries(self, first, last):
        return self.run("hrv", first, last, {"hrvSummaries": [{"calendarDate": str(first),
                        "lastNightAvg": 66, "weeklyAvg": 60, "profileId": "fake-profile"}]})

    def get_daily_body_battery(self, first, last):
        return self.run("body_battery", first, last, [{"date": str(first), "charged": 55,
                        "drained": 40, "bodyBatteryValuesArray": [[0, 99]]}])

    def get_daily_summaries(self, first, last):
        return self.run("daily", first, last, {"data": [{"calendarDate": str(first),
                        "restingHeartRate": 53, "totalSteps": 7999}]})

    def get_daily_steps(self, first, last):
        return self.run("steps", first, last, [{"calendarDate": str(first), "totalSteps": 8000}])

    def search_activities(self, *, start, limit, start_date, end_date):
        return self.run("activities", start_date, end_date, self.pages.get((start_date, start), []))


def activity(id_, day=START):
    return {"activityId": id_, "activityName": "fake-secret-location", "startLatitude": 11,
            "startLongitude": 22, "startTimeLocal": f"{day} 10:31:00", "duration": 2400,
            "distance": 7000, "averageHR": 135, "activityType": {"typeKey": "running"}}


class SnapshotTests(unittest.TestCase):
    def test_chunks_are_inclusive_and_non_overlapping(self):
        self.assertEqual(list(date_chunks(START, END)),
                         [(START, dt.date(2025, 1, 28)), (dt.date(2025, 1, 29), END)])
        for a, b in [(END, START), (START, START + dt.timedelta(days=366))]:
            with self.assertRaises(ValueError):
                list(date_chunks(a, b))

    def test_normalizes_and_minimizes(self):
        c = FakeGarmin()
        c.pages[START, 0] = [activity(1)]
        d = collect(c, START, END, generated_at=NOW)
        self.assertEqual((d["schema_version"], d["source"]), (1, "garmin"))
        self.assertEqual(d["window"], {"start": str(START), "end": str(END)})
        self.assertEqual(d["daily"][0], {
            "date": str(START), "sleep_minutes": 450, "sleep_score": 84, "hrv_ms": 66,
            "body_battery_charged": 55, "body_battery_drained": 40, "resting_hr_bpm": 53, "steps": 8000})
        self.assertEqual(d["activities"], [{"date": str(START), "type": "running", "duration_minutes": 40,
                                           "distance_km": 7, "avg_hr_bpm": 135}])
        for forbidden in ("fake-profile", "fake-secret-location", "Latitude", "Longitude", "activityId",
                          "10:31", "bodyBatteryValuesArray"):
            self.assertNotIn(forbidden, json.dumps(d))

    def test_pages_and_deduplicates(self):
        c = FakeGarmin()
        c.pages[START, 0] = [activity(i) for i in range(50)]
        c.pages[START, 50] = [activity(49), activity(50)]
        d = collect(c, START, START)
        self.assertEqual(len(d["activities"]), 51)

    def test_repeated_full_page_is_not_complete(self):
        c = FakeGarmin()
        c.pages[START, 0] = c.pages[START, 50] = [activity(i) for i in range(50)]
        with self.assertRaisesRegex(PullError, "activities"):
            collect(c, START, START)

    def test_missing_fields_never_invent_zero_and_unsafe_type_becomes_other(self):
        c = FakeGarmin()
        c.get_daily_sleep_summaries = lambda *args: [{
            "calendarDate": str(START), "sleepTimeSeconds": 0,
            "sleepScores": {"overall": {"value": float("nan")}}}]
        c.pages[START, 0] = [{"startTimeLocal": f"{START} 10:00", "activityType": {
            "typeKey": '<script>alert("info")</script>'}, "elapsedDuration": True}]
        d = collect(c, START, START)
        self.assertNotIn("sleep_minutes", d["daily"][0])
        self.assertNotIn("sleep_score", d["daily"][0])
        self.assertEqual(d["activities"], [{"date": str(START), "type": "other"}])

    def test_partial_only_on_explicit_opt_in(self):
        c = FakeGarmin()
        c.fail["sleep"] = 503
        with self.assertRaisesRegex(PullError, "HTTP 503"):
            collect(c, START, START)
        d = collect(c, START, START, accept_partial=True)
        self.assertNotIn("sleep_minutes", d["daily"][0])
        self.assertIn("HTTP 503", d["warnings"][0])
        self.assertNotIn("fake-private", str(d))

    def test_not_found_response_is_not_treated_as_verified_empty(self):
        c = FakeGarmin()
        c.get_daily_hrv_summaries = lambda *args: {"message": "not a real summary"}
        with self.assertRaisesRegex(PullError, "unrecognized"):
            collect(c, START, START)

    def test_rate_limit_stops_remaining_calls_even_for_partial(self):
        c = FakeGarmin()
        c.fail["hrv"] = 429
        with self.assertRaisesRegex(PullError, "rate limited"):
            collect(c, START, END, accept_partial=True)
        self.assertEqual([row[0] for row in c.calls], ["sleep", "hrv"])


class CliTests(unittest.TestCase):
    def test_valid_empty_window_can_save_new_file_but_never_replaces_existing(self):
        c = FakeGarmin()
        for name in ("get_daily_sleep_summaries", "get_daily_hrv_summaries",
                     "get_daily_body_battery", "get_daily_summaries", "get_daily_steps"):
            setattr(c, name, lambda *_: [])

        @contextlib.contextmanager
        def factory(key):
            yield c

        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()), \
             contextlib.redirect_stderr(io.StringIO()):
            path = Path(d) / "snapshot.json"
            kwargs = {"client_factory": factory, "environ": {"GARMIN_PERSONAL_API_KEY": "fake"}, "now": NOW}
            args = ["pull", "--out", str(path), "--days", "1"]
            self.assertEqual(main(args, **kwargs), 0)
            self.assertIn("no usable", json.loads(path.read_text())["warnings"][0])
            write_snapshot(path, {"example": "existing_good_snapshot"})
            self.assertEqual(main(args, **kwargs), 1)
            self.assertEqual(json.loads(path.read_text()), {"example": "existing_good_snapshot"})

    def test_cli_runs_with_fake_and_preserves_prior_file_on_failure(self):
        c = FakeGarmin()

        @contextlib.contextmanager
        def factory(key):
            self.assertEqual(key, "test-not-a-real-key")
            yield c

        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()), \
             contextlib.redirect_stderr(io.StringIO()) as stderr:
            path = Path(d) / "private" / "snapshot.json"
            env = {"GARMIN_PERSONAL_API_KEY": "test-not-a-real-key"}
            argv = ["pull", "--out", str(path), "--days", "2", "--timezone", "America/Los_Angeles"]
            self.assertEqual(main(argv, client_factory=factory, environ=env, now=NOW), 0)
            first = path.read_bytes()
            self.assertEqual(json.loads(first)["window"], {"start": "2025-01-30", "end": "2025-01-31"})
            c.fail["daily"] = 503
            self.assertEqual(main(argv, client_factory=factory, environ=env, now=NOW), 1)
            self.assertEqual(path.read_bytes(), first)
            self.assertNotIn("fake-private", stderr.getvalue())
            self.assertNotIn("test-not-a-real-key", stderr.getvalue())
            if os.name == "posix":
                self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)

    @unittest.skipUnless(hasattr(os, "O_NOFOLLOW") and hasattr(os, "getuid"), "POSIX permissions")
    def test_key_file_rejects_other_readers_and_symlinks(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "secret"
            path.write_text("test-not-a-real-key\n")
            path.chmod(0o644)
            args = {"GARMIN_API_KEY_FILE": str(path)}
            with self.assertRaises(PullError):
                load_key(args)
            path.chmod(0o600)
            self.assertEqual(load_key(args), "test-not-a-real-key")
            link = Path(d) / "link"
            link.symlink_to(path)
            with self.assertRaises(PullError):
                load_key({"GARMIN_API_KEY_FILE": str(link)})
            with self.assertRaises(PullError):
                load_key({**args, "GARMIN_PERSONAL_API_KEY": "fake"})

    def test_invalid_json_never_replaces_existing_snapshot(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "snapshot.json"
            write_snapshot(path, {"safe": 1})
            with self.assertRaises(ValueError):
                write_snapshot(path, {"invalid": float("nan")})
            self.assertEqual(json.loads(path.read_text()), {"safe": 1})
            self.assertEqual(list(Path(d).iterdir()), [path])

    def test_blocks_non_garmin_api_override_before_token_exchange(self):
        try:
            __import__("garmin_personal_api")
        except ImportError:
            self.skipTest("Official Garmin SDK not installed")
        with patch.dict(os.environ, {"GARMIN_PERSONAL_API_BASE_URL": "https://example.invalid"}):
            with self.assertRaisesRegex(PullError, "alternate"):
                with garmin_client("test-not-a-real-key"):
                    self.fail("token exchange should not be attempted")


if __name__ == "__main__":
    unittest.main()
