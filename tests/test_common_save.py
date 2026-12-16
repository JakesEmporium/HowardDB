"""Tests for ingest.common: saving, store-on-change and the fetch log.

Every test points PIPELINE_DATA_ROOT at a throwaway folder and serves files from a
tiny local web server, so nothing touches /srv/data or the internet.
Run from the repo root: python3 -m unittest -v
"""

import http.server
import json
import os
import tempfile
import threading
import unittest
import urllib.error
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from ingest import common

# What the fake server returns, by path. Tests change it between fetches.
PAGES: dict[str, bytes] = {}


class _Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = PAGES.get(self.path)
        if body is None:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Requests-Remaining", "499")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):  # keep test output quiet
        pass


class SaveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        patcher = mock.patch.dict(os.environ, {common.DATA_ROOT_ENV: self.tmp.name})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.tmp.cleanup)
        PAGES.clear()

    def log_rows(self):
        with open(common.fetch_log_path(), encoding="utf-8") as fh:
            return [json.loads(line) for line in fh]

    def at(self, minute):
        return datetime(2026, 12, 13, 18, minute, tzinfo=timezone.utc)

    # --- fetch_and_save -----------------------------------------------------

    def test_saves_file_and_logs_row(self):
        PAGES["/a.json"] = b'{"x": 1}'
        target = common.Target("nfl", "test", "thing", "a.json", season=2026, fetched_at=self.at(0))
        row = common.fetch_and_save(self.base + "/a.json", target, row_count=1)
        self.assertEqual(target.path.read_bytes(), b'{"x": 1}')
        self.assertEqual(row["status"], "saved")
        self.assertEqual(row["path"], "domain=nfl/source=test/dataset=thing/season=2026/a.json")
        self.assertEqual(row["fetched_at"], "2026-12-13T18:00:00Z")
        self.assertEqual(row["bytes"], 8)
        self.assertEqual(row["row_count"], 1)
        self.assertEqual(row["http_status"], 200)
        self.assertEqual(self.log_rows(), [row])

    def test_every_row_has_every_field(self):
        PAGES["/a.json"] = b"1"
        target = common.Target("nfl", "test", "thing", "a.json", fetched_at=self.at(0))
        common.fetch_and_save(self.base + "/a.json", target)
        with self.assertRaises(urllib.error.HTTPError):
            common.fetch_and_save(self.base + "/missing.json", target)
        ok, failed = self.log_rows()
        self.assertEqual(list(ok), list(failed))

    def test_failed_request_is_logged_then_raised(self):
        target = common.Target("nfl", "test", "thing", "a.json", fetched_at=self.at(0))
        with self.assertRaises(urllib.error.HTTPError):
            common.fetch_and_save(self.base + "/missing.json", target)
        (row,) = self.log_rows()
        self.assertEqual(row["status"], "failed")
        self.assertEqual(row["http_status"], 404)
        self.assertIn("404", row["error"])
        self.assertFalse(target.path.exists())

    def test_snapshot_unchanged_is_skipped_but_logged(self):
        PAGES["/p.json"] = b"same"
        first = common.Target("nfl", "test", "players", "p.json", snapshot=True, fetched_at=self.at(0))
        second = common.Target("nfl", "test", "players", "p.json", snapshot=True, fetched_at=self.at(5))
        common.fetch_and_save(self.base + "/p.json", first)
        row = common.fetch_and_save(self.base + "/p.json", second)
        self.assertEqual(row["status"], "skipped_unchanged")
        self.assertIsNone(row["path"])
        self.assertTrue(first.path.exists())
        self.assertFalse(second.path.exists())
        self.assertEqual(len(self.log_rows()), 2)

    def test_snapshot_changed_keeps_both(self):
        first = common.Target("nfl", "test", "players", "p.json", snapshot=True, fetched_at=self.at(0))
        second = common.Target("nfl", "test", "players", "p.json", snapshot=True, fetched_at=self.at(5))
        PAGES["/p.json"] = b"v1"
        common.fetch_and_save(self.base + "/p.json", first)
        PAGES["/p.json"] = b"v2"
        row = common.fetch_and_save(self.base + "/p.json", second)
        self.assertEqual(row["status"], "saved")
        self.assertEqual(first.path.read_bytes(), b"v1")
        self.assertEqual(second.path.read_bytes(), b"v2")

    def test_store_on_change_is_per_series(self):
        # Same bytes in two different leagues are both saved: different series.
        PAGES["/r.json"] = b"[]"
        for league in ("111", "222"):
            t = common.Target("nfl", "test", "rosters", "r.json", league=league, snapshot=True, fetched_at=self.at(0))
            self.assertEqual(common.fetch_and_save(self.base + "/r.json", t)["status"], "saved")

    def test_overwritten_file_deleted_by_hand_is_rewritten(self):
        PAGES["/s.parquet"] = b"data"
        target = common.Target("nfl", "test", "schedules", "s.parquet", season=2026, fetched_at=self.at(0))
        common.fetch_and_save(self.base + "/s.parquet", target)
        target.path.unlink()
        row = common.fetch_and_save(self.base + "/s.parquet", target)
        self.assertEqual(row["status"], "saved")
        self.assertTrue(target.path.exists())

    def test_no_temp_files_left_behind(self):
        PAGES["/p.json"] = b"same"
        for minute in (0, 5):
            t = common.Target("nfl", "test", "players", "p.json", snapshot=True, fetched_at=self.at(minute))
            common.fetch_and_save(self.base + "/p.json", t)
        leftovers = [p for p in Path(self.tmp.name).rglob("*.tmp")]
        self.assertEqual(leftovers, [])

    def test_row_counter_runs_on_saved_file(self):
        PAGES["/lines.txt"] = b"a\nb\nc\n"
        target = common.Target("nfl", "test", "lines", "lines.txt", fetched_at=self.at(0))
        row = common.fetch_and_save(
            self.base + "/lines.txt", target, row_counter=lambda p: len(p.read_bytes().splitlines())
        )
        self.assertEqual(row["row_count"], 3)

    def test_headers_copied_to_extra(self):
        PAGES["/odds.json"] = b"[]"
        target = common.Target("nfl", "test", "odds", "odds.json", snapshot=True, fetched_at=self.at(0))
        row = common.fetch_and_save(self.base + "/odds.json", target, extra_from_headers=("X-Requests-Remaining",))
        self.assertEqual(row["extra"], {"X-Requests-Remaining": "499"})

    # --- save_bytes / log_failure (the escape hatch) --------------------------

    def test_save_bytes(self):
        target = common.Target("nfl", "test", "matchups", "m.json", league="111", season=2026, week=1,
                               snapshot=True, fetched_at=self.at(0))
        row = common.save_bytes(b"[1,2]", target, url="https://example.invalid/m", row_count=2)
        self.assertEqual(row["status"], "saved")
        self.assertEqual(target.path.read_bytes(), b"[1,2]")

    def test_log_failure(self):
        target = common.Target("nfl", "test", "matchups", "m.json", fetched_at=self.at(0))
        row = common.log_failure(target, url="https://example.invalid/m", error="timeout")
        self.assertEqual((row["status"], row["error"], row["path"]), ("failed", "timeout", None))

    # --- start() ---------------------------------------------------------------

    def test_start_sets_umask_so_files_are_640(self):
        old = os.umask(0o002)
        try:
            common.start()
            target = common.Target("nfl", "test", "thing", "a.json", fetched_at=self.at(0))
            common.save_bytes(b"x", target, url=None)
            self.assertEqual(target.path.stat().st_mode & 0o777, 0o640)
            self.assertEqual(target.path.parent.stat().st_mode & 0o777, 0o750)
        finally:
            os.umask(old)


class LogLockTests(unittest.TestCase):
    """Many processes appending at once must never interleave lines."""

    def test_parallel_appends_stay_whole(self):
        import multiprocessing

        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {common.DATA_ROOT_ENV: tmp}):
            ctx = multiprocessing.get_context("fork")
            procs = [ctx.Process(target=_append_many, args=(tmp, i)) for i in range(4)]
            for p in procs:
                p.start()
            for p in procs:
                p.join()
            with open(common.fetch_log_path(), encoding="utf-8") as fh:
                rows = [json.loads(line) for line in fh]  # fails if any line is torn
        self.assertEqual(len(rows), 4 * 200)


def _append_many(tmp, worker):
    os.environ[common.DATA_ROOT_ENV] = tmp
    for i in range(200):
        common.write_log_row(
            domain="nfl", source="test", dataset=f"w{worker}", url="x" * 5000,
            fetched_at=datetime(2026, 12, 13, tzinfo=timezone.utc), status="saved",
        )


if __name__ == "__main__":
    unittest.main()
