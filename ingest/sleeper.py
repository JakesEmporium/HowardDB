"""Bronze fetcher for Sleeper: leagues, players, matchups, transactions, drafts,
trending players, and the undocumented weekly projections.

Writes raw/domain=<sport>/source=sleeper/dataset=.../ using ingest.common, so every file
is saved safely, skipped when unchanged and logged. The sport is a setting (decision
0014): --sport nfl (the default, unchanged) or --sport nba. Each league in
config/leagues.yml says its sport (default nfl), and a run reads only that sport's leagues.

Usage, on the server as the pipeline user (see notes/browsing-bronze.md):

    python3 -m ingest.sleeper list       # what it fetches
    python3 -m ingest.sleeper backfill   # once: every past season of every league, projections from 2018
    python3 -m ingest.sleeper refresh    # daily in season: current week, players, trending, league state
    python3 -m ingest.sleeper refresh --sport nba
    python3 -m ingest.sleeper probe --sport nba   # try the NBA projection and stats endpoints, save nothing

NBA projections and stats come from the same undocumented host (api.sleeper.com). The
probe on the server found real rows on 2026-12-22 (week 10: 1,871 projected player-games,
456 player-games of stats), so both are fetched (decision 0014).

Decided 2026-12-15 (see decisions/0007): keep all the data Sleeper serves unless it is
expensive to store. So everything that changes during a season is a snapshot under
fetched_at= (saved only when its content changes), and past seasons are fetched once.

Sleeper's API is read-only GETs (decision 0001). The projections endpoint is undocumented
and lives on a different host (api.sleeper.com); it is isolated here so it can break alone.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from ingest import common

DOMAIN = "nfl"  # the default sport; every sport's files go under domain=<sport>
SOURCE = "sleeper"
#: The sports this fetcher knows. Each is also the domain= folder its files go in.
DOMAINS = ("nfl", "nba")

API = "https://api.sleeper.app/v1"
PROJECTIONS = "https://api.sleeper.com/projections/nfl"  # undocumented

#: Projections before 2018 return placeholder rows (date null, every ADP 1000), so
#: real projections start here. Checked 2026-12-15 from the Pi.
FIRST_PROJECTION_SEASON = 2018
#: Regular season plus fantasy playoffs. Sleeper numbers matchup weeks 1-18.
MAX_WEEK = 18
#: NFL playoff weeks (season_type=post) restart at 1: wild card, divisional, conference
#: championships, Super Bowl. Checked 2026-12-19 against Sleeper's 2024-2026 schedules.
PLAYOFF_WEEKS = [1, 2, 3, 4]
#: Walking previous_league_id stops here, a guard against a loop in the data.
MAX_SEASONS = 20
#: Pause between requests. Sleeper allows about 1,000 calls a minute per IP; we stay far below.
PAUSE = 0.3

#: Every dataset= folder this module writes. dbt/models/bronze/nfl/_sources_sleeper.yml must list the same names (tests/test_dbt_sources.py).
DATASETS = [
    "state", "players", "trending_adds", "trending_drops", "league", "users", "rosters",
    "drafts", "draft_picks", "matchups", "transactions", "projections",
]

#: The NBA writes the same datasets, plus stats: Sleeper's per-game results, with
#: quarter and half splits (decision 0014). Its dbt source, sleeper_nba, lists these names
#: (tests/test_dbt_sources.py).
NBA_DATASETS = DATASETS + ["stats"]
NBA_PROJECTIONS = "https://api.sleeper.com/projections/nba"  # undocumented
NBA_STATS = "https://api.sleeper.com/stats/nba"              # undocumented
#: NBA fantasy weeks in a past season when the league doesn't say how many were scored
#: (settings.last_scored_leg). Weeks past the end just return an empty list.
NBA_MAX_WEEK = 25
#: Undocumented NBA endpoints that probe tries. Nothing is saved from them.
NBA_PROBE = [NBA_PROJECTIONS, NBA_STATS]

ROOT = Path(__file__).resolve().parents[1]
LEAGUES_FILE = ROOT / "config" / "leagues.yml"


def target(dataset: str, filename: str, *, sport: str = DOMAIN, **kwargs: Any) -> common.Target:
    if sport not in DOMAINS:
        raise ValueError(f"unknown sport {sport!r}: one of {DOMAINS}")
    return common.Target(sport, SOURCE, dataset, filename, **kwargs)


def datasets_for(sport: str) -> list[str]:
    return NBA_DATASETS if sport == "nba" else DATASETS


def leagues_for(leagues: list[dict], sport: str) -> list[dict]:
    """The leagues of one sport. A league with no sport field is NFL."""
    return [lg for lg in leagues if str(lg.get("sport") or "nfl").lower() == sport]


def load_leagues() -> list[dict]:
    """The leagues in config/leagues.yml (PyYAML is in the server's venv).

    That file is local only (git ignores it, so real league IDs stay out of the repo);
    config/leagues.example.yml shows the format."""
    import yaml
    if not LEAGUES_FILE.exists():
        raise SystemExit(
            f"{LEAGUES_FILE} is missing. It holds your real league IDs and is not in git: "
            "copy config/leagues.example.yml to config/leagues.yml and fill it in."
        )
    return yaml.safe_load(LEAGUES_FILE.read_text(encoding="utf-8"))["leagues"]


def _download(url: str) -> tuple[int, bytes]:
    request = urllib.request.Request(url, headers={"User-Agent": common.USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.status, response.read()


class Fetcher:
    """Runs requests one at a time, pausing between them. One failure is logged and
    counted; the run carries on, so a single bad week never stops the rest."""

    def __init__(self, pause: float = PAUSE) -> None:
        self.pause = pause
        self.failures = 0
        self._sent = 0
        #: league_id -> settings.last_scored_leg, read while walking league history
        self.last_legs: dict[str, int] = {}

    def _pace(self) -> None:
        if self._sent and self.pause:
            time.sleep(self.pause)
        self._sent += 1

    def _fail(self, log_target: common.Target, url: str, error: str,
              http_status: int | None = None) -> None:
        self.failures += 1
        common.log_failure(log_target, url=url, error=error, http_status=http_status)
        print(f"FAILED {url}: {error}", file=sys.stderr)

    def peek(self, url: str, log_target: common.Target) -> tuple[bytes, Any] | None:
        """Download and parse without saving. None on failure (already logged)."""
        self._pace()
        try:
            status, content = _download(url)
        except Exception as exc:
            code = exc.code if isinstance(exc, urllib.error.HTTPError) else None
            self._fail(log_target, url, f"request: {exc!r}", code)
            return None
        try:
            return content, json.loads(content)
        except ValueError as exc:
            self._fail(log_target, url, f"not JSON: {exc}", status)
            return None

    def store(self, content: bytes, data: Any, url: str, dest: common.Target,
              *, store_on_change: bool = True) -> None:
        row_count = len(data) if isinstance(data, list) else None
        row = common.save_bytes(content, dest, url=url, http_status=200, row_count=row_count,
                                store_on_change=store_on_change)
        print(f"{row['status']:<18} {dest.dataset} {dest.league or ''} {dest.season or ''} "
              f"{dest.week or ''} {row['bytes']:,} bytes")

    def fetch(self, url: str, dest: common.Target, *, store_on_change: bool = True) -> Any:
        """Download, parse, save (or skip unchanged) and log. Returns the parsed JSON or None."""
        got = self.peek(url, dest)
        if got is None:
            return None
        content, data = got
        self.store(content, data, url, dest, store_on_change=store_on_change)
        return data


# --- One season of one league ---------------------------------------------------

def walk_history(f: Fetcher, league_id: str, *, history: bool, sport: str = DOMAIN) -> list[tuple[int, str]]:
    """The league's (season, league_id) pairs, newest first. Saves each season's league
    file. Sleeper gives a new league ID each season, linked by previous_league_id.
    With history=False only the given ID is read (the daily refresh)."""
    found: list[tuple[int, str]] = []
    cur = league_id
    while cur and len(found) < MAX_SEASONS:
        url = f"{API}/league/{cur}"
        got = f.peek(url, target("league", "league.json", league=cur, sport=sport))
        if got is None:
            break
        content, data = got
        season = int(data["season"])
        f.store(content, data, url, target("league", "league.json", league=cur, season=season,
                                           snapshot=True, sport=sport))
        last_leg = (data.get("settings") or {}).get("last_scored_leg")
        if isinstance(last_leg, int) and last_leg > 0:
            f.last_legs[cur] = last_leg
        found.append((season, cur))
        if not history:
            break
        cur = str(data.get("previous_league_id") or "")
        if cur in ("", "0", "None"):
            break
    return found


def league_season(f: Fetcher, league_id: str, season: int, weeks: list[int],
                  sport: str = DOMAIN) -> None:
    """Everything Sleeper has for one league in one season. Every league file is a
    snapshot, so all seasons share one layout (bronze rule: same keys at the same depth).
    Past seasons don't change, so store-on-change keeps just one copy of each."""
    base = f"{API}/league/{league_id}"
    kw = dict(league=league_id, season=season, snapshot=True, sport=sport)

    f.fetch(f"{base}/users", target("users", "users.json", **kw))
    f.fetch(f"{base}/rosters", target("rosters", "rosters.json", **kw))

    drafts = f.fetch(f"{base}/drafts", target("drafts", "drafts.json", **kw))
    for draft in drafts or []:
        draft_id = str(draft["draft_id"])
        f.fetch(f"{API}/draft/{draft_id}/picks",
                target("draft_picks", f"picks_{draft_id}.json", **kw))

    for week in weeks:
        wk = dict(kw, week=week)
        f.fetch(f"{base}/matchups/{week}", target("matchups", "matchups.json", **wk))
        f.fetch(f"{base}/transactions/{week}", target("transactions", "transactions.json", **wk))


# --- Whole-league and whole-season pulls ----------------------------------------

def daily(f: Fetcher, sport: str = DOMAIN) -> dict:
    """Things that aren't per league: the season state, the player list, and trending."""
    state = f.fetch(f"{API}/state/{sport}", target("state", "state.json", snapshot=True, sport=sport),
                    store_on_change=False)  # every run, so the fetch time is always on record
    f.fetch(f"{API}/players/{sport}", target("players", "players.json", snapshot=True, sport=sport))
    for side in ("add", "drop"):
        f.fetch(f"{API}/players/{sport}/trending/{side}?lookback_hours=24",
                target(f"trending_{side}s", f"trending_{side}s.json", snapshot=True, sport=sport))
    return state


def projections(f: Fetcher, season: int, week: int) -> None:
    f.fetch(f"{PROJECTIONS}/{season}/{week}?season_type=regular",
            target("projections", "projections.json", season=season, week=week, snapshot=True))


def playoff_projections(f: Fetcher, season: int) -> None:
    """Every playoff week, every time: weeks with no projections yet return the same
    placeholder rows each day, which store-on-change keeps once. Its own file name,
    because playoff week 1 shares the week=01 folder with regular-season week 1."""
    for week in PLAYOFF_WEEKS:
        f.fetch(f"{PROJECTIONS}/{season}/{week}?season_type=post",
                target("projections", "projections_post.json", season=season, week=week, snapshot=True))


def in_playoffs(state: dict) -> bool:
    return state.get("season_type") == "post"


def regular_week(state: dict) -> int:
    """The regular-season week we are in, or the last one once the playoffs start
    (the state's own week may restart at 1 then)."""
    return MAX_WEEK if in_playoffs(state) else int(state["week"])


def run_refresh(f: Fetcher, leagues: list[dict], sport: str = DOMAIN) -> int:
    if sport == "nba":
        return run_refresh_nba(f, leagues)
    state = daily(f)
    if not state:
        print("stopping: state unknown", file=sys.stderr)
        return 1
    current, week_now = int(state["season"]), regular_week(state)
    weeks = sorted({max(1, week_now - 1), week_now})  # last week's points still move
    for lg in leagues:
        for season, league_id in walk_history(f, lg["league_id"], history=False):
            league_season(f, league_id, season, weeks)
    if not in_playoffs(state):
        projections(f, current, week_now)
    # From the last regular week on, so the first playoff projections aren't missed
    # if Sleeper publishes them before its state says "post".
    if week_now >= MAX_WEEK:
        playoff_projections(f, current)
    return f.failures


def run_backfill(f: Fetcher, leagues: list[dict], sport: str = DOMAIN) -> int:
    if sport == "nba":
        return run_backfill_nba(f, leagues)
    state = daily(f)
    if not state:
        print("stopping: state unknown", file=sys.stderr)
        return 1
    current, week_now = int(state["season"]), regular_week(state)
    for lg in leagues:
        for season, league_id in walk_history(f, lg["league_id"], history=True):
            weeks = list(range(1, (week_now if season == current else MAX_WEEK) + 1))
            print(f"-- {lg['nickname']} {season} ({league_id}): {len(weeks)} weeks")
            league_season(f, league_id, season, weeks)
    for season in range(FIRST_PROJECTION_SEASON, current + 1):
        last = week_now if season == current else MAX_WEEK
        for week in range(1, last + 1):
            projections(f, season, week)
    return f.failures


# --- NBA ------------------------------------------------------------------------
# The same league files as the NFL, plus weekly projections and stats from the
# undocumented host. NBA fantasy weeks run all season, so there is no playoff special
# case: the state's week is the week. Each weekly file lists every game that week.

def nba_week_files(f: Fetcher, season: int, week: int, *, projections: bool = True,
                   stats: bool = True) -> None:
    """One week's projections and stats, each a snapshot saved only when it changes.
    Projections move until tip-off and can't be fetched as they stood later; stats
    settle after the games and get corrections."""
    kw = dict(season=season, week=week, snapshot=True, sport="nba")
    if projections:
        f.fetch(f"{NBA_PROJECTIONS}/{season}/{week}?season_type=regular",
                target("projections", "projections.json", **kw))
    if stats:
        f.fetch(f"{NBA_STATS}/{season}/{week}?season_type=regular",
                target("stats", "stats.json", **kw))

def nba_week(state: dict) -> int:
    try:
        return int(state.get("week") or 0)
    except (TypeError, ValueError):
        return 0


def run_refresh_nba(f: Fetcher, leagues: list[dict]) -> int:
    state = daily(f, "nba")
    if not state:
        print("stopping: state unknown", file=sys.stderr)
        return 1
    week_now = nba_week(state)
    weeks = [w for w in sorted({week_now - 1, week_now}) if w >= 1]
    for lg in leagues:
        for season, league_id in walk_history(f, lg["league_id"], history=False, sport="nba"):
            league_season(f, league_id, season, weeks, sport="nba")
    if week_now >= 1:
        current = int(state["season"])
        # Stats for last week (late corrections) and this week; projections for this
        # week and next (next week's lineups are set before it starts).
        for week in weeks:
            nba_week_files(f, current, week, projections=False)
        nba_week_files(f, current, week_now, stats=False)
        nba_week_files(f, current, week_now + 1, stats=False)
    return f.failures


def run_backfill_nba(f: Fetcher, leagues: list[dict]) -> int:
    state = daily(f, "nba")
    if not state:
        print("stopping: state unknown", file=sys.stderr)
        return 1
    current, week_now = int(state["season"]), nba_week(state)
    for lg in leagues:
        for season, league_id in walk_history(f, lg["league_id"], history=True, sport="nba"):
            last = week_now if season == current else f.last_legs.get(league_id, NBA_MAX_WEEK)
            weeks = list(range(1, last + 1))
            print(f"-- {lg['nickname']} {season} ({league_id}): {len(weeks)} weeks")
            league_season(f, league_id, season, weeks, sport="nba")
    # Projections and stats: this season to date and the one before, as Sleeper serves
    # them now (past weeks' projections are the last version, not as they stood).
    for season in (current - 1, current):
        last = week_now if season == current else NBA_MAX_WEEK
        for week in range(1, last + 1):
            nba_week_files(f, season, week)
    return f.failures


def run_probe(f: Fetcher, sport: str) -> int:
    """Try the undocumented projection and stats endpoints for a sport and print what
    comes back. Saves nothing: it tells us whether there is anything to fetch."""
    state = f.peek(f"{API}/state/{sport}", target("state", "state.json", sport=sport))
    if state is None:
        return 1
    state = state[1]
    print(f"state/{sport}: " + json.dumps(state, sort_keys=True))
    season, week = state.get("season"), nba_week(state) or 1
    for base in (NBA_PROBE if sport == "nba" else [PROJECTIONS]):
        url = f"{base}/{season}/{week}?season_type=regular"
        got = f.peek(url, target("projections", "probe.json", sport=sport))
        if got is None:
            print(f"{url}: failed (see the fetch log)")
            continue
        content, data = got
        rows = data if isinstance(data, list) else []
        print(f"{url}: {len(content):,} bytes, {type(data).__name__}, {len(rows)} rows")
        if rows and isinstance(rows[0], dict):
            sample = rows[0]
            print("  first row keys: " + ", ".join(sorted(sample)))
            stats = sample.get("stats")
            if isinstance(stats, dict):
                print("  stats keys: " + ", ".join(sorted(stats)[:40]))
    return f.failures


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python3 -m ingest.sleeper", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("mode", choices=["list", "backfill", "refresh", "probe"])
    parser.add_argument("--sport", choices=DOMAINS, default=DOMAIN,
                        help="which sport's player list and leagues (default nfl)")
    args = parser.parse_args(argv)

    if args.mode == "list":
        for name in datasets_for(args.sport):
            print(name)
        return 0

    common.start()
    f = Fetcher()
    if args.mode == "probe":
        return 1 if run_probe(f, args.sport) else 0
    leagues = leagues_for(load_leagues(), args.sport)
    run = run_backfill if args.mode == "backfill" else run_refresh
    failures = run(f, leagues, args.sport)
    print(f"done: {failures} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
