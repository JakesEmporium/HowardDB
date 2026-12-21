"""Bronze fetcher for the sportsdataverse NBA data releases: ESPN schedules and player box
scores, one parquet file per season, 2002 on (decision 0014).

Downloads the published files exactly as they are into
raw/domain=nba/source=sportsdataverse/dataset=.../season=<yyyy>/ using ingest.common, so
every file is saved safely, skipped when unchanged and logged. The files come from ESPN,
so player and team IDs are ESPN's (the same as ingest/espn.py).

Usage, on the server as the pipeline user:

    python3 -m ingest.sportsdataverse list                     # what it knows about
    python3 -m ingest.sportsdataverse check                    # is each dataset published as parquet?
    python3 -m ingest.sportsdataverse backfill --missing-only  # first load, resumable
    python3 -m ingest.sportsdataverse refresh                  # daily in season: the current season
    python3 -m ingest.sportsdataverse backfill --dry-run

Parquet only: DuckDB can't read the R .rds copies hoopR downloads. If `check` finds no
parquet file, the fetch fails loudly and we decide what to do then (decision 0014).
The releases are someone else's free hosting: one file at a time, paused.
"""

from __future__ import annotations

import argparse
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime
from zoneinfo import ZoneInfo

from ingest import common

DOMAIN = "nba"
SOURCE = "sportsdataverse"

RELEASES = "https://github.com/sportsdataverse/sportsdataverse-data/releases/download"
#: The first season the releases have (hoopR refuses anything earlier).
FIRST_SEASON = 2002


@dataclass(frozen=True)
class Dataset:
    name: str      # our dataset= folder name
    tag: str       # the release tag
    stem: str      # file name before _<season>.parquet

    def url(self, season: int) -> str:
        return f"{RELEASES}/{self.tag}/{self.stem}_{season}.parquet"

    def filename(self) -> str:
        return f"{self.name}.parquet"


DATASETS = [
    Dataset("schedules", "espn_nba_schedules", "nba_schedule"),
    Dataset("player_box", "espn_nba_player_boxscores", "player_box"),
]
BY_NAME = {d.name: d for d in DATASETS}


def season_of(day: date) -> int:
    """An NBA season is named by the year it ends (ESPN's and hoopR's convention)."""
    return day.year + 1 if day.month >= 8 else day.year


def current_season() -> int:
    return season_of(datetime.now(ZoneInfo("America/New_York")).date())


@dataclass(frozen=True)
class Job:
    dataset: Dataset
    season: int

    def target(self) -> common.Target:
        return common.Target(DOMAIN, SOURCE, self.dataset.name, self.dataset.filename(),
                             season=self.season)


def plan(mode: str, names: list[str] | None, *, season_now: int, start: int = FIRST_SEASON) -> list[Job]:
    chosen = [BY_NAME[n] for n in names] if names else DATASETS
    if mode == "backfill":
        return [Job(d, s) for d in chosen for s in range(max(start, FIRST_SEASON), season_now + 1)]
    return [Job(d, season_now) for d in chosen]


def count_rows(path) -> int | None:
    """Row count from the parquet footer, if DuckDB is installed. Never fails the save."""
    try:
        import duckdb
    except ImportError:
        return None
    try:
        return duckdb.execute("select count(*) from read_parquet(?)", [str(path)]).fetchone()[0]
    except Exception as exc:
        print(f"  (row count skipped: {exc.__class__.__name__})", file=sys.stderr)
        return None


def run(jobs: list[Job], *, missing_only: bool = False, pause: float = 1.0) -> int:
    """Fetch each job; one failure doesn't stop the rest. Returns how many failed."""
    failures = 0
    for i, job in enumerate(jobs):
        target = job.target()
        if missing_only and target.path.exists():
            print(f"have  {target.path}")
            continue
        try:
            row = common.fetch_and_save(job.dataset.url(job.season), target, row_counter=count_rows)
            print(f"{row['status']:<18} {job.dataset.name} {job.season} {row['bytes']:,} bytes")
        except Exception as exc:  # already in the fetch log; keep going
            failures += 1
            print(f"FAILED {job.dataset.name} {job.season}: {exc}", file=sys.stderr)
        if pause and i < len(jobs) - 1:
            time.sleep(pause)
    return failures


def check(season: int) -> int:
    """HEAD each dataset's parquet (and, for comparison, .rds) file for one season and
    print the answer. Saves nothing and writes no log rows."""
    missing = 0
    for d in DATASETS:
        for ext in ("parquet", "rds"):
            url = d.url(season).rsplit(".", 1)[0] + f".{ext}"
            request = urllib.request.Request(url, method="HEAD", headers={"User-Agent": common.USER_AGENT})
            try:
                with urllib.request.urlopen(request, timeout=60) as response:
                    answer = f"{response.status}, {response.headers.get('Content-Length', '?')} bytes"
            except urllib.error.HTTPError as exc:
                answer = f"HTTP {exc.code}"
                missing += ext == "parquet"
            except Exception as exc:
                answer = f"failed: {exc!r}"
                missing += ext == "parquet"
            print(f"{d.name:<12} {season} .{ext:<8} {answer}")
    return 1 if missing else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python3 -m ingest.sportsdataverse", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("mode", choices=["list", "check", "backfill", "refresh"])
    parser.add_argument("--datasets", help="comma-separated names (default: all)")
    parser.add_argument("--from", dest="start", type=int, default=FIRST_SEASON,
                        help=f"first season for backfill (default {FIRST_SEASON})")
    parser.add_argument("--season", type=int, help="check: which season (default: the current one)")
    parser.add_argument("--missing-only", action="store_true",
                        help="skip files already on disk (resume a backfill)")
    parser.add_argument("--dry-run", action="store_true", help="print the plan, fetch nothing")
    args = parser.parse_args(argv)

    if args.mode == "list":
        for d in DATASETS:
            print(f"{d.name:<12} {FIRST_SEASON}+  {d.url(FIRST_SEASON)}")
        return 0
    season_now = current_season()
    if args.mode == "check":
        return check(args.season or season_now)

    names = args.datasets.split(",") if args.datasets else None
    unknown = [n for n in names or [] if n not in BY_NAME]
    if unknown:
        parser.error(f"unknown datasets: {', '.join(unknown)} (see: list)")
    jobs = plan(args.mode, names, season_now=season_now, start=args.start)
    if args.dry_run:
        for job in jobs:
            print(f"{job.dataset.url(job.season)}\n  -> {job.target().path}")
        print(f"{len(jobs)} files")
        return 0

    common.start()
    failures = run(jobs, missing_only=args.missing_only)
    print(f"done: {len(jobs) - failures} ok, {failures} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
