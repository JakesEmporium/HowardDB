"""Bronze fetcher for ESPN's public NBA site API: teams, rosters (with coaches), the
injury list and the daily scoreboard.

Writes raw/domain=nba/source=espn/dataset=.../ using ingest.common, so every file is
saved safely, skipped when unchanged and logged (decision 0014).

    teams/       teams.json, every NBA team. Snapshot under fetched_at=.
    rosters/     roster_<team_id>.json, one per team: players and coaches. Snapshot.
    injuries/    injuries.json, every team's injury list. Snapshot.
    scoreboard/  season=<yyyy>/scoreboard_<yyyymmdd>.json, the games of one US Eastern
                 day (scheduled, live or final). Overwritten when it changes, so it
                 holds the latest version of each day.

Usage, on the server as the pipeline user:

    python3 -m ingest.espn list                    # what it fetches
    python3 -m ingest.espn refresh                 # daily: teams, rosters, injuries, scores
    python3 -m ingest.espn refresh --datasets injuries   # some only (injuries, a few times a day)
    python3 -m ingest.espn backfill --season 2026  # every game day of one season
    python3 -m ingest.espn refresh --dry-run       # print the URLs, fetch nothing

ESPN's site API is free and unauthenticated, but unofficial: its shape can change without
notice. Read-only GETs (decision 0001), one at a time, paused between requests.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from ingest import common

DOMAIN = "nba"
SOURCE = "espn"
SITE = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba"

#: Every dataset= folder this module writes. dbt/models/bronze/nba/_sources_espn.yml must
#: list the same names (tests/test_dbt_sources.py).
DATASETS = ["teams", "rosters", "injuries", "scoreboard"]

#: ESPN dates its scoreboard by the US Eastern day.
EASTERN = ZoneInfo("America/New_York")
#: The daily refresh reads yesterday (late finals), today and this many days ahead
#: (schedule changes, postponements).
DAYS_AHEAD = 7
PAUSE = 1.0


def target(dataset: str, filename: str, **kwargs: Any) -> common.Target:
    return common.Target(DOMAIN, SOURCE, dataset, filename, **kwargs)


def season_of(day: date) -> int:
    """ESPN names an NBA season by the year it ends: October 2026 is in season 2027."""
    return day.year + 1 if day.month >= 8 else day.year


def season_days(season: int) -> list[date]:
    """Every day an NBA season can have a game: 1 October to 30 June."""
    first, last = date(season - 1, 10, 1), date(season, 6, 30)
    return [first + timedelta(days=n) for n in range((last - first).days + 1)]


def team_ids(teams: Any) -> list[str]:
    """The team IDs in a teams.json reply, in ESPN's order."""
    try:
        entries = teams["sports"][0]["leagues"][0]["teams"]
    except (KeyError, IndexError, TypeError):
        return []
    return [str(e["team"]["id"]) for e in entries if e.get("team", {}).get("id")]


def calendar_days(scoreboard: Any) -> list[date]:
    """The season's game days, if a scoreboard reply lists them (leagues[0].calendar,
    a list of ISO timestamps). Empty when it doesn't, so the caller walks every day."""
    try:
        cal = scoreboard["leagues"][0]["calendar"]
    except (KeyError, IndexError, TypeError):
        return []
    days = []
    for item in cal if isinstance(cal, list) else []:
        text = item if isinstance(item, str) else (item or {}).get("startDate", "")
        try:
            # 2026-10-21T07:00Z: ESPN's midnight-ish Eastern, so the UTC date is the day.
            days.append(datetime.fromisoformat(text.replace("Z", "+00:00")).date())
        except ValueError:
            continue
    return sorted(set(days))


def _download(url: str) -> tuple[int, bytes]:
    request = urllib.request.Request(url, headers={"User-Agent": common.USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.status, response.read()


class Fetcher:
    """One request at a time, paused. A failure is logged and counted; the run goes on.
    With dry_run, prints each URL and fetches nothing."""

    def __init__(self, pause: float = PAUSE, dry_run: bool = False) -> None:
        self.pause = pause
        self.dry_run = dry_run
        self.failures = 0
        self._sent = 0

    def _pace(self) -> None:
        if self._sent and self.pause:
            time.sleep(self.pause)
        self._sent += 1

    def _fail(self, dest: common.Target, url: str, error: str, http_status: int | None = None) -> None:
        self.failures += 1
        common.log_failure(dest, url=url, error=error, http_status=http_status)
        print(f"FAILED {dest.dataset} {url}: {error}", file=sys.stderr)

    def peek(self, url: str, dest: common.Target) -> tuple[bytes, Any] | None:
        """Download and parse without saving. None on failure (already logged)."""
        self._pace()
        try:
            status, content = _download(url)
        except Exception as exc:
            code = exc.code if isinstance(exc, urllib.error.HTTPError) else None
            self._fail(dest, url, f"request: {exc!r}", code)
            return None
        try:
            return content, json.loads(content)
        except ValueError as exc:
            self._fail(dest, url, f"not JSON: {exc}", status)
            return None

    def store(self, content: bytes, data: Any, url: str, dest: common.Target) -> None:
        row = common.save_bytes(content, dest, url=url, http_status=200)
        print(f"{row['status']:<18} {dest.dataset} {dest.filename} {row['bytes']:,} bytes")

    def fetch(self, url: str, dest: common.Target) -> Any:
        """Download, parse, save (or skip unchanged) and log. Returns the JSON or None."""
        if self.dry_run:
            print(f"would fetch {url} -> {dest.dataset}/{dest.filename}")
            return None
        got = self.peek(url, dest)
        if got is None:
            return None
        content, data = got
        self.store(content, data, url, dest)
        return data


# --- Datasets -------------------------------------------------------------------

def teams_and_rosters(f: Fetcher) -> list[str]:
    """The team list, then each team's roster. Returns the team IDs."""
    teams = f.fetch(f"{SITE}/teams", target("teams", "teams.json", snapshot=True))
    ids = team_ids(teams)
    if not ids and not f.dry_run:
        print("no team IDs in the teams reply: rosters skipped", file=sys.stderr)
        f.failures += 1
    for team_id in ids:
        f.fetch(f"{SITE}/teams/{team_id}/roster",
                target("rosters", f"roster_{team_id}.json", snapshot=True))
    return ids


def injuries(f: Fetcher) -> None:
    f.fetch(f"{SITE}/injuries", target("injuries", "injuries.json", snapshot=True))


def scoreboard(f: Fetcher, day: date) -> Any:
    stamp = day.strftime("%Y%m%d")
    return f.fetch(f"{SITE}/scoreboard?dates={stamp}",
                   target("scoreboard", f"scoreboard_{stamp}.json", season=season_of(day)))


def today_eastern() -> date:
    return datetime.now(EASTERN).date()


# --- Runs -----------------------------------------------------------------------

def run_refresh(f: Fetcher, today: date | None = None, datasets: set[str] | None = None) -> int:
    """The daily refresh, or only some datasets (rosters need the team list, so asking
    for rosters fetches teams too)."""
    today = today or today_eastern()
    wanted = set(datasets or DATASETS)
    if wanted & {"teams", "rosters"}:
        teams_and_rosters(f)
    if "injuries" in wanted:
        injuries(f)
    if "scoreboard" in wanted:
        for n in range(-1, DAYS_AHEAD + 1):
            scoreboard(f, today + timedelta(days=n))
    return f.failures


def run_backfill(f: Fetcher, season: int, today: date | None = None) -> int:
    """Every game day of one season, up to DAYS_AHEAD past today. Uses the season's
    calendar from the first scoreboard if ESPN sends one; otherwise every day from
    October to June (days without games are saved too, as empty scoreboards)."""
    today = today or today_eastern()
    last = today + timedelta(days=DAYS_AHEAD)
    days = [d for d in season_days(season) if d <= last]
    if not days:
        return f.failures
    first = scoreboard(f, days[0])
    calendar = [d for d in calendar_days(first) if season_of(d) == season]
    if calendar:
        days = [d for d in calendar if days[0] < d <= last]
    else:
        days = days[1:]
    print(f"-- season {season}: {len(days) + 1} days")
    for day in days:
        scoreboard(f, day)
    return f.failures


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python3 -m ingest.espn", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("mode", choices=["list", "refresh", "backfill"])
    parser.add_argument("--datasets", help="refresh: comma-separated names (default: all)")
    parser.add_argument("--season", type=int, help="backfill: the season, by the year it ends")
    parser.add_argument("--dry-run", action="store_true", help="print the URLs, fetch nothing")
    args = parser.parse_args(argv)

    if args.mode == "list":
        for name in DATASETS:
            print(name)
        return 0
    if args.mode == "backfill" and not args.season:
        parser.error("backfill needs --season (the year the season ends, e.g. 2026)")

    names = set(args.datasets.split(",")) if args.datasets else None
    unknown = sorted((names or set()) - set(DATASETS))
    if unknown:
        parser.error(f"unknown datasets: {', '.join(unknown)} (see: list)")

    common.start()
    f = Fetcher(dry_run=args.dry_run, pause=0 if args.dry_run else PAUSE)
    if args.mode == "refresh":
        failures = run_refresh(f, datasets=names)
    else:
        failures = run_backfill(f, args.season)
    print(f"done: {failures} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
