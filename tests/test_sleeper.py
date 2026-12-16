"""Tests for ingest.sleeper with canned responses (no network, nothing saved). Run: python3 -m unittest -v"""

import json
import unittest

from ingest import sleeper

API = sleeper.API
PROJ = sleeper.PROJECTIONS


class FakeFetcher(sleeper.Fetcher):
    """Serves canned JSON by URL and records what would have been saved."""

    def __init__(self, responses, default=None):
        super().__init__(pause=0)
        self.responses = responses
        self.default = default  # served for any URL not listed, if set
        self.requested = []
        self.stored = []

    def peek(self, url, log_target):
        self.requested.append(url)
        if url not in self.responses and self.default is None:
            self.failures += 1
            return None
        data = self.responses.get(url, self.default)
        return json.dumps(data).encode(), data

    def store(self, content, data, url, dest, *, store_on_change=True):
        self.stored.append((dest.dataset, dest.league, dest.season, dest.week, dest.snapshot))


def league(lid, season, prev=""):
    return {"league_id": lid, "season": str(season), "previous_league_id": prev, "name": "x"}


class WalkHistoryTests(unittest.TestCase):
    def test_follows_previous_league_ids_and_marks_only_current_as_snapshot(self):
        f = FakeFetcher({f"{API}/league/A": league("A", 2026, "B"),
                         f"{API}/league/B": league("B", 2025, "")})
        found = sleeper.walk_history(f, "A", history=True)
        self.assertEqual(found, [(2026, "A"), (2025, "B")])
        self.assertIn(("league", "A", 2026, None, True), f.stored)
        self.assertIn(("league", "B", 2025, None, True), f.stored)

    def test_refresh_reads_only_the_given_league(self):
        f = FakeFetcher({f"{API}/league/A": league("A", 2026, "B")})
        self.assertEqual(sleeper.walk_history(f, "A", history=False), [(2026, "A")])
        self.assertEqual(f.requested, [f"{API}/league/A"])

    def test_stops_at_a_zero_or_missing_previous_id(self):
        f = FakeFetcher({f"{API}/league/A": league("A", 2026, "0")})
        self.assertEqual(sleeper.walk_history(f, "A", history=True), [(2026, "A")])


class LeagueSeasonTests(unittest.TestCase):
    def test_requests_each_week_of_matchups_and_transactions(self):
        f = FakeFetcher({}, default=[])
        sleeper.league_season(f, "A", 2026, [4, 5])
        for week in (4, 5):
            self.assertIn(f"{API}/league/A/matchups/{week}", f.requested)
            self.assertIn(f"{API}/league/A/transactions/{week}", f.requested)
        self.assertIn(("matchups", "A", 2026, 4, True), f.stored)

    def test_every_league_file_is_a_snapshot_so_all_seasons_share_one_layout(self):
        f = FakeFetcher({}, default=[])
        sleeper.league_season(f, "B", 2025, [1])
        self.assertTrue(f.stored)
        self.assertTrue(all(row[4] for row in f.stored))


class RefreshTests(unittest.TestCase):
    def test_refresh_fetches_last_and_current_week_and_projections(self):
        responses = {
            f"{API}/state/nfl": {"season": "2026", "week": 5},
            f"{API}/players/nfl": [],
            f"{API}/players/nfl/trending/add?lookback_hours=24": [],
            f"{API}/players/nfl/trending/drop?lookback_hours=24": [],
            f"{API}/league/A": league("A", 2026),
            f"{API}/league/A/users": [],
            f"{API}/league/A/rosters": [],
            f"{API}/league/A/drafts": [],
            f"{API}/league/A/matchups/4": [],
            f"{API}/league/A/matchups/5": [],
            f"{API}/league/A/transactions/4": [],
            f"{API}/league/A/transactions/5": [],
            f"{PROJ}/2026/5?season_type=regular": [],
        }
        f = FakeFetcher(responses)
        failures = sleeper.run_refresh(f, [{"league_id": "A", "nickname": "a"}])
        self.assertEqual(failures, 0)
        self.assertNotIn(f"{API}/league/A/matchups/3", f.requested)

    def test_missing_state_stops_the_run(self):
        f = FakeFetcher({})
        self.assertEqual(sleeper.run_refresh(f, []), 1)


class FailureTests(unittest.TestCase):
    def test_one_failed_request_is_counted_and_the_rest_continue(self):
        f = FakeFetcher({f"{API}/league/A/users": []})
        self.assertIsNone(f.fetch(f"{API}/league/A/rosters", sleeper.target("rosters", "rosters.json")))
        self.assertEqual(f.failures, 1)
        self.assertIsNotNone(f.fetch(f"{API}/league/A/users", sleeper.target("users", "users.json")))
        self.assertEqual(f.failures, 1)


if __name__ == "__main__":
    unittest.main()


class LeaguesFileTests(unittest.TestCase):
    """Real league IDs live only in config/leagues.yml, which git ignores."""

    def test_missing_file_says_how_to_fix(self):
        from pathlib import Path
        from unittest import mock
        with mock.patch.object(sleeper, "LEAGUES_FILE", Path("/nonexistent/leagues.yml")):
            with self.assertRaises(SystemExit) as caught:
                sleeper.load_leagues()
        self.assertIn("leagues.example.yml", str(caught.exception))

    def test_example_file_exists_and_real_file_is_ignored(self):
        root = sleeper.ROOT
        self.assertTrue((root / "config" / "leagues.example.yml").exists())
        self.assertIn("config/leagues.yml", (root / ".gitignore").read_text(encoding="utf-8").splitlines())
