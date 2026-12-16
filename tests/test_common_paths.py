"""Tests for ingest.common: fetched_at and the path builder.

Run from the repo root (standard library only, no pytest needed):
    python3 -m unittest -v
"""

import os
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from ingest import common


class FetchedAtTests(unittest.TestCase):
    def test_format_utc(self):
        moment = datetime(2026, 12, 13, 18, 30, 0, tzinfo=timezone.utc)
        self.assertEqual(common.format_fetched_at(moment), "20261213T183000Z")

    def test_format_converts_other_zones_to_utc(self):
        eastern = timezone(timedelta(hours=-5))
        moment = datetime(2026, 12, 13, 13, 30, 0, tzinfo=eastern)
        self.assertEqual(common.format_fetched_at(moment), "20261213T183000Z")

    def test_format_rejects_naive(self):
        with self.assertRaises(ValueError):
            common.format_fetched_at(datetime(2026, 12, 13, 18, 30))

    def test_round_trip(self):
        moment = common.utc_now()
        self.assertEqual(common.parse_fetched_at(common.format_fetched_at(moment)), moment)

    def test_parse_rejects_iso_with_colons(self):
        with self.assertRaises(ValueError):
            common.parse_fetched_at("2026-12-13T18:30:00Z")

    def test_utc_now_has_no_microseconds(self):
        self.assertEqual(common.utc_now().microsecond, 0)


class RawPathTests(unittest.TestCase):
    root = Path("/x/raw")

    def test_season_file(self):
        p = common.raw_path("nfl", "nflverse", "pbp", "pbp.parquet", season=2025, root=self.root)
        self.assertEqual(
            p.as_posix(), "/x/raw/domain=nfl/source=nflverse/dataset=pbp/season=2025/pbp.parquet"
        )

    def test_full_order_and_week_padding(self):
        moment = datetime(2026, 12, 13, 18, 30, tzinfo=timezone.utc)
        p = common.raw_path(
            "nfl", "sleeper", "matchups", "matchups.json",
            league="1234567890123456789", season=2026, week=3, fetched_at=moment, root=self.root,
        )
        self.assertEqual(
            p.as_posix(),
            "/x/raw/domain=nfl/source=sleeper/dataset=matchups/league=1234567890123456789"
            "/season=2026/week=03/fetched_at=20261213T183000Z/matchups.json",
        )

    def test_snapshot_only(self):
        moment = datetime(2026, 12, 13, 18, 30, tzinfo=timezone.utc)
        p = common.raw_path("nfl", "sleeper", "players", "players.json", fetched_at=moment, root=self.root)
        self.assertEqual(
            p.as_posix(),
            "/x/raw/domain=nfl/source=sleeper/dataset=players/fetched_at=20261213T183000Z/players.json",
        )

    def test_default_root_from_env(self):
        with mock.patch.dict(os.environ, {common.DATA_ROOT_ENV: "/tmp/scratch"}):
            p = common.raw_path("nfl", "nflverse", "players", "players.parquet")
        self.assertEqual(p.parts[:4], ("/", "tmp", "scratch", "raw"))

    def test_default_root_is_srv_data(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(common.raw_root(), Path("/srv/data/raw"))

    def test_rejects_bad_names(self):
        for bad in ["NFL", "nfl/2", "a=b", "", "play by play", "../x"]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                common.raw_path(bad, "nflverse", "pbp", "f.parquet", root=self.root)

    def test_rejects_bad_partitions(self):
        cases = [
            dict(season=26), dict(season="2026"), dict(season=True),
            dict(week=100), dict(week=-1),
            dict(league=1234567890123456789), dict(league="abc"),
        ]
        for kwargs in cases:
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                common.raw_path("nfl", "sleeper", "rosters", "f.json", root=self.root, **kwargs)

    def test_rejects_bad_filenames(self):
        for bad in ["", "a/b.json", ".hidden"]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                common.raw_path("nfl", "sleeper", "rosters", bad, root=self.root)


if __name__ == "__main__":
    unittest.main()
