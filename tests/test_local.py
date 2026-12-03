from contextlib import contextmanager
import datetime as dt
import http.client
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest

from test_snapshot import FakeGarmin, activity
from watchsnapshot.__main__ import write_snapshot
from watchsnapshot.contract import ContractError
from watchsnapshot.local import make_server, refresh, private_snapshot
from watchsnapshot.snapshot import PullError

DAY = dt.date(2026, 5, 14)


def date(back=0):
    return DAY - dt.timedelta(days=back)


def snapshot():
    return {"schema_version": 1, "source": "garmin", "generated_at": "2026-05-14T11:00:00Z",
            "window": {"start": str(date(6)), "end": str(date(1))},
            "daily": [{"date": str(date(i)), "hrv_ms": 46 + i} for i in range(6, 0, -1)],
            "activities": [{"date": str(date(i)), "type": "running", "duration_minutes": 24}
                           for i in [6, 5, 2, 1]], "warnings": []}


class PrivateTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "snapshot.json"
        self.fake = FakeGarmin()

    def refresh(self, days=6, overlap=3):
        @contextmanager
        def factory(_):
            yield self.fake
        refresh(self.path, DAY, days, overlap, factory, "fixture-key", write=write_snapshot)

    def test_first_run_backfills_then_second_only_reads_recent_dates(self):
        self.refresh()
        self.assertEqual(self.fake.calls[0][1:], (date(5), DAY))
        self.fake.calls.clear()
        self.refresh()
        self.assertEqual(self.fake.calls[0][1:], (date(2), DAY))

    def test_roll_keeps_older_days_replaces_recent_days_and_preserves_identical_workouts(self):
        write_snapshot(self.path, snapshot())
        self.fake.pages[date(2), 0] = [activity(1, DAY), activity(2, DAY)]
        self.refresh()
        latest = private_snapshot(self.path)
        self.assertEqual(latest["window"], {"start": str(date(5)), "end": str(DAY)})
        self.assertEqual([a["date"] for a in latest["activities"]], [str(date(5)), str(DAY), str(DAY)])
        self.assertEqual(latest["daily"][0]["hrv_ms"], 51)
        self.assertEqual(latest["daily"][-1]["hrv_ms"], 66)

    def test_catches_up_after_long_gap_and_expand_window_backfills(self):
        older = snapshot()
        older["window"]["end"] = str(date(4))
        for key in ("daily", "activities"):
            older[key] = [row for row in older[key] if row["date"] <= str(date(4))]
        write_snapshot(self.path, older)
        self.refresh()
        self.assertEqual(self.fake.calls[0][1:], (date(3), DAY))
        self.fake.calls.clear()
        self.refresh(days=10)
        self.assertEqual(self.fake.calls[0][1:], (date(9), DAY))

    def test_upstream_error_leaves_last_good_bytes_untouched(self):
        write_snapshot(self.path, snapshot())
        before = self.path.read_bytes()
        self.fake.fail["hrv"] = 429
        with self.assertRaises(PullError):
            self.refresh()
        self.assertEqual(self.path.read_bytes(), before)

    @unittest.skipUnless(os.name == "posix", "POSIX file ownership and mode")
    def test_does_not_read_broadly_readable_snapshot(self):
        write_snapshot(self.path, snapshot())
        self.path.chmod(0o644)
        with self.assertRaises(ContractError):
            private_snapshot(self.path)
        with self.assertRaises(ContractError):
            self.refresh()

    def test_server_only_exposes_allowlisted_files_and_private_snapshot(self):
        write_snapshot(self.path, snapshot())
        with make_server(0, self.path) as srv:
            t = threading.Thread(target=srv.serve_forever)
            t.start()
            try:
                def get(path, headers=None, method="GET"):
                    with_conn = http.client.HTTPConnection("127.0.0.1", srv.server_port, timeout=5)
                    try:
                        with_conn.request(method, path, headers=headers or {})
                        response = with_conn.getresponse()
                        return response.status, dict(response.getheaders()), response.read()
                    finally:
                        with_conn.close()
                self.assertEqual(srv.server_address[0], "127.0.0.1")
                self.assertIn(b'name="watch-snapshot-mode"', get("/")[2])
                code, headers, body = get("/api/snapshot")
                self.assertEqual(code, 200)
                self.assertEqual(headers["Cache-Control"], "no-store")
                self.assertEqual(headers["Cross-Origin-Resource-Policy"], "same-origin")
                self.assertNotIn("Access-Control-Allow-Origin", headers)
                self.assertEqual(json.loads(body), snapshot())
                self.assertEqual(get("/requirements.txt")[0], 404)
                self.assertEqual(get("/api/snapshot", {"Host": "unrelated.test"})[0], 403)
                self.assertEqual(get("/api/snapshot", {"Origin": "https://unrelated.test"})[0], 403)
                self.assertEqual(get("/api/snapshot", {"Sec-Fetch-Site": "cross-site"})[0], 403)
                self.assertEqual(get("/api/snapshot", method="HEAD")[2], b"")
                self.path.unlink()
                self.assertEqual(get("/api/snapshot")[0], 503)
            finally:
                srv.shutdown()
                t.join()
