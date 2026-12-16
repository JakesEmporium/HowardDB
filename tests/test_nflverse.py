"""Tests for ingest.nflverse planning (no network). Run: python3 -m unittest -v"""

import tempfile
import unittest
from pathlib import Path

from ingest import nflverse

try:
    import duckdb
except ImportError:
    duckdb = None


@unittest.skipIf(duckdb is None, "DuckDB not installed (run on the Pi)")
class CurrentSeasonTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "games.parquet"

    def tearDown(self):
        self.tmp.cleanup()

    def write_games(self, rows):
        with duckdb.connect() as con:
            con.execute("create table g (season integer, result integer)")
            con.executemany("insert into g values (?, ?)", rows)
            con.execute(f"copy g to '{self.path}' (format parquet)")

    def test_in_season(self):
        self.write_games([(2025, 3), (2026, 7), (2026, None)])
        self.assertEqual(nflverse.current_season(self.path), 2026)

    def test_next_schedule_released_but_unplayed(self):
        # June 2027: the 2027 schedule is out, no games played yet -> still 2026.
        self.write_games([(2026, 3), (2027, None)])
        self.assertEqual(nflverse.current_season(self.path), 2026)

    def test_no_played_games_is_an_error(self):
        self.write_games([(2027, None)])
        with self.assertRaises(RuntimeError):
            nflverse.current_season(self.path)


class PlanTests(unittest.TestCase):
    season_now = 2026

    def seasons(self, jobs, name):
        return [j.season for j in jobs if j.dataset.name == name]

    def test_backfill_starts_2012_or_later(self):
        jobs = nflverse.plan("backfill", season_now=self.season_now)
        self.assertEqual(self.seasons(jobs, "pbp"), list(range(2012, 2027)))
        self.assertEqual(self.seasons(jobs, "ftn_charting"), [2022, 2023, 2024, 2025, 2026])
        self.assertEqual(self.seasons(jobs, "schedules"), [])  # main() fetches it first

    def test_participation_lags_a_season(self):
        jobs = nflverse.plan("backfill", season_now=self.season_now)
        self.assertEqual(self.seasons(jobs, "participation")[-1], 2025)
        self.assertEqual(self.seasons(nflverse.plan("refresh", season_now=self.season_now), "participation"), [2025])

    def test_refresh_is_current_season_plus_single_files(self):
        jobs = nflverse.plan("refresh", season_now=self.season_now)
        self.assertEqual(self.seasons(jobs, "pbp"), [2026])
        self.assertIn("players", {j.dataset.name for j in jobs})

    def test_snapshot_is_injuries_and_depth_charts_only(self):
        jobs = nflverse.plan("snapshot", season_now=self.season_now)
        self.assertEqual([(j.dataset.name, j.season) for j in jobs],
                         [("injuries", 2026), ("depth_charts", 2026)])

    def test_dataset_filter_and_from(self):
        jobs = nflverse.plan("backfill", ["pbp"], start=2024, season_now=self.season_now)
        self.assertEqual([j.season for j in jobs], [2024, 2025, 2026])

    def test_paths_and_urls(self):
        (job,) = nflverse.plan("refresh", ["pbp"], season_now=self.season_now)
        self.assertTrue(job.url.endswith("/pbp/play_by_play_2026.parquet"))
        self.assertEqual(
            job.target().path.relative_to(job.target().path.parents[4]).as_posix(),
            "domain=nfl/source=nflverse/dataset=pbp/season=2026/pbp.parquet",
        )

    def test_snap_counts_uses_new_files(self):
        (job,) = nflverse.plan("refresh", ["snap_counts"], season_now=self.season_now)
        self.assertTrue(job.url.endswith("/snap_counts/snap_counts_new_2026.parquet"))

    def test_snapshot_datasets_get_fetched_at(self):
        (job,) = nflverse.plan("snapshot", ["injuries"], season_now=self.season_now)
        self.assertIn("fetched_at=", job.target().path.as_posix())

    def test_names_are_valid_and_unique(self):
        names = [d.name for d in nflverse.DATASETS]
        self.assertEqual(len(names), len(set(names)))
        for job in nflverse.plan("backfill", season_now=self.season_now):
            job.target().path  # raises if any name breaks the path rules


if __name__ == "__main__":
    unittest.main()
