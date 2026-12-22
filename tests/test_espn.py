"""Tests for ingest.espn with canned responses (no network, nothing saved). Run: python3 -m unittest -v"""

import json
import unittest
from datetime import date

from ingest import espn

SITE = espn.SITE


class FakeFetcher(espn.Fetcher):
    """Serves canned JSON by URL and records what would have been saved."""

    def __init__(self, responses, default=None):
        super().__init__(pause=0)
        self.responses = responses
        self.default = default
        self.requested = []
        self.stored = []

    def peek(self, url, dest):
        self.requested.append(url)
        if url not in self.responses and self.default is None:
            self.failures += 1
            return None
        data = self.responses.get(url, self.default)
        return json.dumps(data).encode(), data

    def store(self, content, data, url, dest):
        self.stored.append(dest)


def teams_reply(*ids):
    return {"sports": [{"leagues": [{"teams": [{"team": {"id": i}} for i in ids]}]}]}


class SeasonTests(unittest.TestCase):
    def test_season_is_named_by_the_year_it_ends(self):
        self.assertEqual(espn.season_of(date(2026, 10, 21)), 2027)
        self.assertEqual(espn.season_of(date(2027, 4, 12)), 2027)
        self.assertEqual(espn.season_of(date(2027, 6, 20)), 2027)

    def test_season_days_run_october_to_june(self):
        days = espn.season_days(2027)
        self.assertEqual(days[0], date(2026, 10, 1))
        self.assertEqual(days[-1], date(2027, 6, 30))


class ParseTests(unittest.TestCase):
    def test_team_ids(self):
        self.assertEqual(espn.team_ids(teams_reply("1", 2)), ["1", "2"])
        self.assertEqual(espn.team_ids({}), [])
        self.assertEqual(espn.team_ids(None), [])

    def test_calendar_days_from_strings_or_objects(self):
        reply = {"leagues": [{"calendar": ["2026-10-21T07:00Z", {"startDate": "2026-10-22T07:00Z"}, "bad"]}]}
        self.assertEqual(espn.calendar_days(reply), [date(2026, 10, 21), date(2026, 10, 22)])
        self.assertEqual(espn.calendar_days({"leagues": []}), [])


class RefreshTests(unittest.TestCase):
    def test_refresh_fetches_teams_each_roster_injuries_and_nine_days(self):
        f = FakeFetcher({f"{SITE}/teams": teams_reply("1", "2")}, default={})
        self.assertEqual(espn.run_refresh(f, today=date(2026, 12, 21)), 0)
        self.assertIn(f"{SITE}/teams/1/roster", f.requested)
        self.assertIn(f"{SITE}/teams/2/roster", f.requested)
        self.assertIn(f"{SITE}/injuries", f.requested)
        boards = [u for u in f.requested if "/scoreboard" in u]
        self.assertEqual(boards[0], f"{SITE}/scoreboard?dates=20261220")
        self.assertEqual(boards[-1], f"{SITE}/scoreboard?dates=20261228")
        self.assertEqual(len(boards), 9)

    def test_rosters_snapshot_one_file_per_team_and_scoreboards_by_season(self):
        f = FakeFetcher({f"{SITE}/teams": teams_reply("5")}, default={})
        espn.run_refresh(f, today=date(2026, 12, 21))
        rosters = [d for d in f.stored if d.dataset == "rosters"]
        self.assertEqual([(d.filename, d.snapshot) for d in rosters], [("roster_5.json", True)])
        board = next(d for d in f.stored if d.dataset == "scoreboard")
        self.assertEqual((board.season, board.snapshot), (2027, False))

    def test_missing_team_ids_count_as_a_failure(self):
        f = FakeFetcher({f"{SITE}/teams": {}}, default={})
        self.assertEqual(espn.run_refresh(f, today=date(2026, 12, 21)), 1)

    def test_datasets_limit_the_refresh(self):
        f = FakeFetcher({}, default={})
        espn.run_refresh(f, today=date(2026, 12, 21), datasets={"injuries"})
        self.assertEqual(f.requested, [f"{SITE}/injuries"])

    def test_unknown_dataset_is_refused(self):
        with self.assertRaises(SystemExit):
            espn.main(["refresh", "--datasets", "odds", "--dry-run"])


class BackfillTests(unittest.TestCase):
    def test_uses_the_calendar_when_espn_sends_one(self):
        first = f"{SITE}/scoreboard?dates=20251001"
        cal = {"leagues": [{"calendar": ["2025-10-21T07:00Z", "2025-10-22T07:00Z", "2024-10-22T07:00Z"]}]}
        f = FakeFetcher({first: cal}, default={})
        espn.run_backfill(f, 2026, today=date(2026, 12, 21))
        self.assertEqual(f.requested, [first, f"{SITE}/scoreboard?dates=20251021",
                                       f"{SITE}/scoreboard?dates=20251022"])

    def test_walks_every_day_without_a_calendar_and_stops_a_week_ahead(self):
        f = FakeFetcher({}, default={})
        espn.run_backfill(f, 2027, today=date(2026, 10, 1))
        self.assertEqual(f.requested[-1], f"{SITE}/scoreboard?dates=20261008")
        self.assertEqual(len(f.requested), 8)

    def test_dry_run_fetches_nothing(self):
        f = espn.Fetcher(pause=0, dry_run=True)
        self.assertEqual(espn.run_backfill(f, 2027, today=date(2026, 10, 3)), 0)


if __name__ == "__main__":
    unittest.main()
