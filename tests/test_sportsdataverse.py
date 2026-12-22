"""Tests for ingest.sportsdataverse (no network, nothing saved). Run: python3 -m unittest -v"""

import unittest
from datetime import date
from unittest import mock

from ingest import sportsdataverse as sdv


class PlanTests(unittest.TestCase):
    def test_refresh_is_the_current_season_of_each_dataset(self):
        jobs = sdv.plan("refresh", None, season_now=2027)
        self.assertEqual([(j.dataset.name, j.season) for j in jobs],
                         [("schedules", 2027), ("player_box", 2027)])

    def test_backfill_runs_from_2002_and_never_earlier(self):
        jobs = sdv.plan("backfill", ["player_box"], season_now=2004, start=1990)
        self.assertEqual([j.season for j in jobs], [2002, 2003, 2004])

    def test_urls_and_paths(self):
        job = sdv.Job(sdv.BY_NAME["player_box"], 2026)
        self.assertEqual(job.dataset.url(2026),
                         f"{sdv.RELEASES}/espn_nba_player_boxscores/player_box_2026.parquet")
        self.assertTrue(job.target().path.as_posix().endswith(
            "domain=nba/source=sportsdataverse/dataset=player_box/season=2026/player_box.parquet"))

    def test_season_is_named_by_the_year_it_ends(self):
        self.assertEqual(sdv.season_of(date(2026, 12, 21)), 2027)
        self.assertEqual(sdv.season_of(date(2027, 5, 1)), 2027)


class RunTests(unittest.TestCase):
    def test_one_failure_is_counted_and_the_rest_continue(self):
        jobs = sdv.plan("refresh", None, season_now=2027)
        calls = []

        def fake(url, target, **kw):
            calls.append(url)
            if "schedule" in url:
                raise RuntimeError("HTTP 404")
            return {"status": "saved", "bytes": 1}

        with mock.patch.object(sdv.common, "fetch_and_save", side_effect=fake):
            self.assertEqual(sdv.run(jobs, pause=0), 1)
        self.assertEqual(len(calls), 2)


if __name__ == "__main__":
    unittest.main()
