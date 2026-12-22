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

    def refresh_with_state(self, **state):
        f = FakeFetcher({f"{API}/state/nfl": {"season": "2026", **state},
                         f"{API}/league/A": league("A", 2026)}, default=[])
        self.assertEqual(sleeper.run_refresh(f, [{"league_id": "A", "nickname": "a"}]), 0)
        return f

    def test_no_playoff_projections_before_the_last_regular_week(self):
        f = self.refresh_with_state(week=17, season_type="regular")
        self.assertFalse([u for u in f.requested if "season_type=post" in u])

    def test_last_regular_week_fetches_regular_and_playoff_projections(self):
        f = self.refresh_with_state(week=18, season_type="regular")
        self.assertEqual([u for u in f.requested if u.startswith(PROJ)],
                         [f"{PROJ}/2026/18?season_type=regular"]
                         + [f"{PROJ}/2026/{w}?season_type=post" for w in (1, 2, 3, 4)])

    def test_playoffs_fetch_playoff_projections_and_keep_the_last_league_weeks(self):
        for week in (1, 19):  # however Sleeper numbers the state's week
            f = self.refresh_with_state(week=week, season_type="post")
            self.assertEqual([u for u in f.requested if u.startswith(PROJ)],
                             [f"{PROJ}/2026/{w}?season_type=post" for w in (1, 2, 3, 4)])
            self.assertEqual([u for u in f.requested if "/matchups/" in u],
                             [f"{API}/league/A/matchups/17", f"{API}/league/A/matchups/18"])

    def test_playoff_and_regular_week_1_are_separate_files(self):
        dests = []
        f = FakeFetcher({}, default=[])
        f.store = lambda content, data, url, dest, **kw: dests.append(dest)
        sleeper.projections(f, 2026, 1)
        sleeper.playoff_projections(f, 2026)
        self.assertEqual([(d.week, d.filename) for d in dests[:2]],
                         [(1, "projections.json"), (1, "projections_post.json")])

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


class NbaTests(unittest.TestCase):
    """--sport nba: the same league files under domain=nba, no projections (decision 0014)."""

    def test_nba_refresh_reads_nba_endpoints_into_the_nba_domain(self):
        responses = {
            f"{API}/state/nba": {"season": "2026", "week": 9},
            f"{API}/league/N": dict(league("N", 2026), sport="nba"),
        }
        f = FakeFetcher(responses, default=[])
        dests = []
        f.store = lambda content, data, url, dest, **kw: dests.append(dest)
        self.assertEqual(sleeper.run_refresh(f, [{"league_id": "N", "nickname": "n"}], "nba"), 0)
        self.assertIn(f"{API}/players/nba", f.requested)
        self.assertIn(f"{API}/players/nba/trending/add?lookback_hours=24", f.requested)
        self.assertEqual([u for u in f.requested if "/matchups/" in u],
                         [f"{API}/league/N/matchups/8", f"{API}/league/N/matchups/9"])
        self.assertEqual([u for u in f.requested if u.startswith(sleeper.NBA_PROJECTIONS)],
                         [f"{sleeper.NBA_PROJECTIONS}/2026/9?season_type=regular",
                          f"{sleeper.NBA_PROJECTIONS}/2026/10?season_type=regular"])
        self.assertEqual([u for u in f.requested if u.startswith(sleeper.NBA_STATS)],
                         [f"{sleeper.NBA_STATS}/2026/8?season_type=regular",
                          f"{sleeper.NBA_STATS}/2026/9?season_type=regular"])
        self.assertFalse([u for u in f.requested if u.startswith(PROJ)])
        self.assertTrue(dests)
        self.assertTrue(all(d.domain == "nba" for d in dests))
        self.assertTrue(all(d.snapshot for d in dests if d.dataset in ("projections", "stats")))

    def test_nba_week_zero_fetches_no_weeks(self):
        f = FakeFetcher({f"{API}/state/nba": {"season": "2026", "week": 0},
                         f"{API}/league/N": league("N", 2026)}, default=[])
        sleeper.run_refresh(f, [{"league_id": "N", "nickname": "n"}], "nba")
        self.assertFalse([u for u in f.requested if "/matchups/" in u])
        self.assertFalse([u for u in f.requested if "api.sleeper.com" in u])

    def test_nba_backfill_uses_last_scored_leg_for_past_seasons(self):
        past = dict(league("P", 2025), settings={"last_scored_leg": 3})
        f = FakeFetcher({f"{API}/state/nba": {"season": "2026", "week": 2},
                         f"{API}/league/N": league("N", 2026, "P"),
                         f"{API}/league/P": past}, default=[])
        sleeper.run_backfill(f, [{"league_id": "N", "nickname": "n"}], "nba")
        self.assertEqual([u for u in f.requested if "/matchups/" in u],
                         [f"{API}/league/N/matchups/1", f"{API}/league/N/matchups/2",
                          f"{API}/league/P/matchups/1", f"{API}/league/P/matchups/2",
                          f"{API}/league/P/matchups/3"])
        weekly = [u for u in f.requested if u.startswith(sleeper.NBA_STATS)]
        self.assertEqual(weekly[0], f"{sleeper.NBA_STATS}/2025/1?season_type=regular")
        self.assertEqual(len(weekly), sleeper.NBA_MAX_WEEK + 2)

    def test_nfl_files_stay_in_the_nfl_domain(self):
        self.assertEqual(sleeper.target("players", "players.json").domain, "nfl")
        with self.assertRaises(ValueError):
            sleeper.target("players", "players.json", sport="mlb")

    def test_leagues_without_a_sport_are_nfl(self):
        leagues = [{"league_id": "1"}, {"league_id": "2", "sport": "nba"}, {"league_id": "3", "sport": "NFL"}]
        self.assertEqual([lg["league_id"] for lg in sleeper.leagues_for(leagues, "nfl")], ["1", "3"])
        self.assertEqual([lg["league_id"] for lg in sleeper.leagues_for(leagues, "nba")], ["2"])

    def test_nba_datasets_are_the_nfl_ones_plus_stats(self):
        self.assertEqual(sleeper.datasets_for("nba"), sleeper.DATASETS + ["stats"])

    def test_probe_saves_nothing(self):
        f = FakeFetcher({f"{API}/state/nba": {"season": "2026", "week": 9}}, default=[{"stats": {"pts": 1}}])
        self.assertEqual(sleeper.run_probe(f, "nba"), 0)
        self.assertEqual(f.stored, [])
        self.assertIn("https://api.sleeper.com/projections/nba/2026/9?season_type=regular", f.requested)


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
