"""Bronze fetcher for nflverse and its sister projects (ffverse, DynastyProcess).

Downloads the published files exactly as they are (parquet or csv) into
raw/domain=nfl/source=nflverse/... using ingest.common, so every file is saved
safely, skipped when unchanged and logged.

Usage, on the server as the pipeline user (see notes/browsing-bronze.md):

    python3 -m ingest.nflverse list                     # what it knows about
    python3 -m ingest.nflverse backfill --dry-run       # show what it would fetch
    python3 -m ingest.nflverse backfill --missing-only  # first load, resumable
    python3 -m ingest.nflverse refresh                  # weekly (Tue): current season + single files
    python3 -m ingest.nflverse snapshot                 # daily Wed-Sat: injuries, depth charts

Why direct downloads and not nflreadpy: nflreadpy loads a file into a polars
DataFrame, which we would then have to write back out. Bronze wants the original
bytes (so the sha256 means "nflverse changed it"), and downloading straight to disk
keeps memory flat on the Pi. The URLs below are the ones nflreadpy 0.1.5 uses.
"""

from __future__ import annotations

import argparse
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from ingest import common

DOMAIN = "nfl"
SOURCE = "nflverse"

#: Decided 2026-12-13: backfill from 2012 (when snap counts start). Single-file
#: datasets like schedules come whole, so schedules go back to 1999 by themselves.
BACKFILL_FROM = 2012

NFLVERSE = "https://github.com/nflverse/nflverse-data/releases/download"
FFOPPORTUNITY = "https://github.com/ffverse/ffopportunity/releases/download/latest-data"
DYNASTYPROCESS = "https://raw.githubusercontent.com/dynastyprocess/data/master/files"


@dataclass(frozen=True)
class Dataset:
    name: str                 # our dataset= folder name
    url: str                  # may contain {season}
    first_season: int | None  # None: one file covering every season
    snapshot: bool = False    # keep every changed version under fetched_at=
    lag: int = 0              # 1: the current season isn't published until after the playoffs

    @property
    def per_season(self) -> bool:
        return self.first_season is not None

    @property
    def filename(self) -> str:
        return f"{self.name}.{self.url.rsplit('.', 1)[-1]}"


# The order is the build order from notes/football-data-sources.md, roughly.
DATASETS: list[Dataset] = [
    # One file each, covering all seasons
    Dataset("schedules", f"{NFLVERSE}/schedules/games.parquet", None),
    Dataset("players", f"{NFLVERSE}/players/players.parquet", None),
    Dataset("teams", f"{NFLVERSE}/teams/teams_colors_logos.parquet", None),
    Dataset("ngs_passing", f"{NFLVERSE}/nextgen_stats/ngs_passing.parquet", None),
    Dataset("ngs_receiving", f"{NFLVERSE}/nextgen_stats/ngs_receiving.parquet", None),
    Dataset("ngs_rushing", f"{NFLVERSE}/nextgen_stats/ngs_rushing.parquet", None),
    Dataset("contracts", f"{NFLVERSE}/contracts/historical_contracts.parquet", None),
    Dataset("draft_picks", f"{NFLVERSE}/draft_picks/draft_picks.parquet", None),
    Dataset("combine", f"{NFLVERSE}/combine/combine.parquet", None),
    Dataset("trades", f"{NFLVERSE}/trades/trades.parquet", None),
    # Referee crew per game (no other file has this)
    Dataset("officials", f"{NFLVERSE}/officials/officials.parquet", None),
    # ESPN QBR: ESPN's own model, not derivable from pbp. Season QBR isn't an
    # average of weekly QBR, so both files are kept.
    Dataset("qbr_weekly", f"{NFLVERSE}/espn_data/qbr_week_level.parquet", None),
    Dataset("qbr_season", f"{NFLVERSE}/espn_data/qbr_season_level.parquet", None),
    # Crosswalk: snapshot, so a mapping that changes keeps its history
    Dataset("ff_playerids", f"{DYNASTYPROCESS}/db_playerids.csv", None, snapshot=True),
    # FantasyPros consensus rankings archive (every week, all seasons)
    Dataset("ff_rankings", f"{DYNASTYPROCESS}/db_fpecr.parquet", None),
    # One file per season
    Dataset("pbp", f"{NFLVERSE}/pbp/play_by_play_{{season}}.parquet", 1999),
    Dataset("player_stats", f"{NFLVERSE}/stats_player/stats_player_week_{{season}}.parquet", 1999),
    Dataset("team_stats", f"{NFLVERSE}/stats_team/stats_team_week_{{season}}.parquet", 1999),
    # The _new files carry gsis_id on every row. Fallback if they cause trouble: bronze-inventory.md.
    Dataset("snap_counts", f"{NFLVERSE}/snap_counts/snap_counts_new_{{season}}.parquet", 2012),
    Dataset("rosters_weekly", f"{NFLVERSE}/weekly_rosters/roster_weekly_{{season}}.parquet", 2002),
    Dataset("participation", f"{NFLVERSE}/pbp_participation/pbp_participation_{{season}}.parquet", 2016, lag=1),
    Dataset("ftn_charting", f"{NFLVERSE}/ftn_charting/ftn_charting_{{season}}.parquet", 2022),
    Dataset("pfr_advstats_pass", f"{NFLVERSE}/pfr_advstats/advstats_week_pass_{{season}}.parquet", 2018),
    Dataset("pfr_advstats_rush", f"{NFLVERSE}/pfr_advstats/advstats_week_rush_{{season}}.parquet", 2018),
    Dataset("pfr_advstats_rec", f"{NFLVERSE}/pfr_advstats/advstats_week_rec_{{season}}.parquet", 2018),
    Dataset("pfr_advstats_def", f"{NFLVERSE}/pfr_advstats/advstats_week_def_{{season}}.parquet", 2018),
    Dataset("ff_opportunity", f"{FFOPPORTUNITY}/ep_weekly_{{season}}.parquet", 2006),
    # Changes during the week: every changed version kept (the only intra-week history)
    Dataset("injuries", f"{NFLVERSE}/injuries/injuries_{{season}}.parquet", 2009, snapshot=True),
    Dataset("depth_charts", f"{NFLVERSE}/depth_charts/depth_charts_{{season}}.parquet", 2001, snapshot=True),
]

BY_NAME = {d.name: d for d in DATASETS}
SNAPSHOT_DAILY = ["injuries", "depth_charts"]


def current_season(schedules_path: Path) -> int:
    """The latest season with at least one game played, read from the saved schedules
    file (decided 2026-12-13: stays inside nflverse, no date guessing).

    Not simply the newest season in the file: next season's schedule appears around
    May, months before any of its other files exist. Needs DuckDB (on the server).
    """
    import duckdb
    with duckdb.connect() as con:  # in memory: never touches the database file
        season = con.execute(
            "select max(season) from read_parquet(?) where result is not null",
            [str(schedules_path)],
        ).fetchone()[0]
    if season is None:
        raise RuntimeError(f"no played games in {schedules_path}")
    return int(season)


@dataclass(frozen=True)
class Job:
    dataset: Dataset
    season: int | None

    @property
    def url(self) -> str:
        return self.dataset.url.format(season=self.season)

    def target(self) -> common.Target:
        return common.Target(
            DOMAIN, SOURCE, self.dataset.name, self.dataset.filename,
            season=self.season, snapshot=self.dataset.snapshot,
        )


def plan(mode: str, names: list[str] | None = None, *, season_now: int,
         start: int = BACKFILL_FROM) -> list[Job]:
    """Which files a run fetches. Pure (no network), so it is easy to test and to
    show with --dry-run. Schedules is left out: main() always fetches it first."""
    if mode == "snapshot":
        chosen = [BY_NAME[n] for n in (names or SNAPSHOT_DAILY)]
    else:
        chosen = [BY_NAME[n] for n in names] if names else DATASETS
    jobs: list[Job] = []
    for ds in chosen:
        if ds.name == "schedules":
            continue
        last = season_now - ds.lag
        if not ds.per_season:
            if mode != "snapshot":
                jobs.append(Job(ds, None))
        elif mode == "backfill":
            jobs.extend(Job(ds, s) for s in range(max(ds.first_season, start), last + 1))
        elif ds.first_season <= last:  # refresh / snapshot: the latest season only
            jobs.append(Job(ds, last))
    return jobs


def count_rows(path: Path, *, csv: bool = False) -> int | None:
    """Row count, if DuckDB is installed (it is on the server). Parquet stores the
    count in its footer, so this doesn't read the data. Never fails the save: the
    count is a nice-to-have (spec decision 5), so any error gives null.

    csv is passed in because the file being counted is still the hidden temp file,
    whose name ends in .tmp, so the extension can't be read from it."""
    try:
        import duckdb
    except ImportError:
        return None
    reader = "read_csv_auto" if csv else "read_parquet"
    try:
        return duckdb.execute(f"select count(*) from {reader}(?)", [str(path)]).fetchone()[0]
    except Exception as exc:
        print(f"  (row count skipped: {exc.__class__.__name__})", file=sys.stderr)
        return None


def run(jobs: list[Job], *, missing_only: bool = False, pause: float = 1.0) -> int:
    """Fetch each job; one failure doesn't stop the rest. Returns how many failed."""
    failures = 0
    for i, job in enumerate(jobs):
        target = job.target()
        if missing_only and not job.dataset.snapshot and target.path.exists():
            print(f"have  {target.path}")
            continue
        try:
            is_csv = job.dataset.filename.endswith(".csv")
            row = common.fetch_and_save(job.url, target, row_counter=lambda p: count_rows(p, csv=is_csv))
            print(f"{row['status']:<18} {job.dataset.name} {job.season or ''} {row['bytes']:,} bytes")
        except Exception as exc:  # already in the fetch log; keep going
            failures += 1
            print(f"FAILED {job.dataset.name} {job.season or ''}: {exc}", file=sys.stderr)
        if pause and i < len(jobs) - 1:
            time.sleep(pause)  # be gentle with GitHub; it is someone else's free hosting
    return failures


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python3 -m ingest.nflverse", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("mode", choices=["list", "backfill", "refresh", "snapshot"])
    parser.add_argument("--datasets", help="comma-separated names (default: all for the mode)")
    parser.add_argument("--from", dest="start", type=int, default=BACKFILL_FROM,
                        help=f"first season for backfill (default {BACKFILL_FROM})")
    parser.add_argument("--missing-only", action="store_true",
                        help="skip files already on disk (resume a backfill)")
    parser.add_argument("--dry-run", action="store_true", help="print the plan, fetch nothing")
    args = parser.parse_args(argv)

    if args.mode == "list":
        for ds in DATASETS:
            seasons = f"{max(ds.first_season, BACKFILL_FROM)}+" if ds.per_season else "one file"
            flags = " snapshot" if ds.snapshot else ""
            print(f"{ds.name:<20} {seasons:<9}{flags}")
        return 0

    names = args.datasets.split(",") if args.datasets else None
    unknown = [n for n in names or [] if n not in BY_NAME]
    if unknown:
        parser.error(f"unknown datasets: {', '.join(unknown)} (see: list)")
    # Schedules always comes first: it decides the current season. If it fails, stop.
    schedules = Job(BY_NAME["schedules"], None)
    if args.dry_run:  # fetch nothing: use the copy already in bronze
        if not schedules.target().path.exists():
            parser.error("no schedules in bronze yet; run once without --dry-run")
    else:
        common.start()
        if run([schedules], pause=0):
            print("stopping: schedules failed, so the current season is unknown", file=sys.stderr)
            return 1
    season_now = current_season(schedules.target().path)
    print(f"current season: {season_now}")
    jobs = plan(args.mode, names, season_now=season_now, start=args.start)

    if args.dry_run:
        for job in jobs:
            print(f"{job.url}\n  -> {job.target().path}")
        print(f"{len(jobs)} files")
        return 0

    failures = run(jobs, missing_only=args.missing_only)
    print(f"done: {len(jobs) - failures} ok, {failures} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
