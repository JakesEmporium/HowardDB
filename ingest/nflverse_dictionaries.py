"""Bronze fetcher for the nflverse data dictionaries (what each column means).

nflverse publishes its dictionaries inside the R package nflreadr, as R data files
(.rda), one per dataset: the same tables you see on
https://nflreadr.nflverse.com/articles/ (dictionary_pbp.html and so on). The Python
package nflreadpy doesn't include them.

Each run saves, under raw/domain=nfl/source=nflverse/dataset=dictionaries/fetched_at=.../:

    dictionary_<name>.rda   the original file, byte for byte (the bronze rule)
    dictionary_<name>.csv   the same table as CSV, so DuckDB and dbt can read it

Both are saved only when they change (store-on-change), so the folder over time is a
history of when nflverse changed a definition. A run where nothing changed writes
nothing but log rows.

Why .rda and not the CSVs in nflreadr's data-raw/ folder: checked 2026-12-15, four
of the dictionaries that matter most for fantasy (player_stats, team_stats,
nextgen_stats, ff_opportunity) have no CSV there, and some CSVs are older than the
.rda built from them. The .rda files are what nflreadr actually ships.

Reading .rda needs the `rdata` package (pure Python, MIT; brings pandas and xarray).
Only this fetcher needs it, on the server; nothing else imports it.

Usage, on the server as the pipeline user (see notes/browsing-bronze.md):

    python3 -m ingest.nflverse_dictionaries list       # names and which datasets they cover
    python3 -m ingest.nflverse_dictionaries fetch      # weekly is plenty; they rarely change
    python3 -m ingest.nflverse_dictionaries fetch --dry-run
"""

from __future__ import annotations

import argparse
import io
import sys
import tempfile
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime

from ingest import common

DOMAIN = "nfl"
SOURCE = "nflverse"
DATASET = "dictionaries"

#: nflreadr's main branch. Not pinned to a release on purpose: the point is to notice
#: when a definition changes, and store-on-change keeps every version we've seen.
NFLREADR = "https://raw.githubusercontent.com/nflverse/nflreadr/main"


@dataclass(frozen=True)
class Dictionary:
    name: str                   # nflreadr's name without the dictionary_ prefix
    covers: tuple[str, ...]     # our nflverse dataset= names it describes (may be empty)
    rda: bool = True            # False: published only as a CSV in data-raw/

    @property
    def url(self) -> str:
        if self.rda:
            return f"{NFLREADR}/data/dictionary_{self.name}.rda"
        return f"{NFLREADR}/data-raw/dictionary_{self.name}.csv"

    @property
    def filename(self) -> str:
        return f"dictionary_{self.name}.{'rda' if self.rda else 'csv'}"


# Every dictionary_* object in nflreadr's R/data.R (checked 2026-12-15), plus
# ftn_charting, which nflreadr keeps only as a CSV. Not described anywhere by nflverse:
# teams, pfr_advstats_rush/rec/def (pfr_passing covers the pass file only).
DICTIONARIES: list[Dictionary] = [
    Dictionary("pbp", ("pbp",)),
    Dictionary("player_stats", ("player_stats",)),
    Dictionary("team_stats", ("team_stats",)),
    Dictionary("ff_playerids", ("ff_playerids",)),
    Dictionary("ff_rankings", ("ff_rankings",)),
    Dictionary("ff_opportunity", ("ff_opportunity",)),
    Dictionary("rosters", ("rosters_weekly",)),
    Dictionary("schedules", ("schedules",)),
    Dictionary("nextgen_stats", ("ngs_passing", "ngs_receiving", "ngs_rushing")),
    Dictionary("pfr_passing", ("pfr_advstats_pass",)),
    Dictionary("draft_picks", ("draft_picks",)),
    Dictionary("snap_counts", ("snap_counts",)),
    Dictionary("espn_qbr", ("qbr_weekly", "qbr_season")),
    Dictionary("combine", ("combine",)),
    Dictionary("injuries", ("injuries",)),
    Dictionary("depth_charts", ("depth_charts",)),
    Dictionary("trades", ("trades",)),
    Dictionary("officials", ("officials",)),
    Dictionary("contracts", ("contracts",)),
    Dictionary("participation", ("participation",)),
    # Not columns: what each roster status code (ACT, RES, ...) means.
    Dictionary("roster_status", ("rosters_weekly",)),
    Dictionary("players", ("players",)),
    Dictionary("ftn_charting", ("ftn_charting",), rda=False),
]

BY_NAME = {d.name: d for d in DICTIONARIES}


def target(filename: str, fetched_at: datetime) -> common.Target:
    """Every file of one run shares one fetched_at folder."""
    return common.Target(DOMAIN, SOURCE, DATASET, filename, snapshot=True, fetched_at=fetched_at)


def rda_to_csv(content: bytes) -> tuple[bytes, int]:
    """One .rda holding one data frame -> (CSV bytes, row count).

    Column names and values are kept exactly as nflverse wrote them (some files say
    Field/Type, others field/data_type): renaming is silver's job, not bronze's.
    The output is the same bytes for the same input, so store-on-change works on it.
    """
    import rdata  # server only; see the module docstring

    # rdata reads from a path, so the bytes go through a temp file.
    with tempfile.NamedTemporaryFile(suffix=".rda") as fh:
        fh.write(content)
        fh.flush()
        frames = rdata.read_rda(fh.name)
    if len(frames) != 1:
        raise ValueError(f"expected one object in the .rda, found {sorted(frames)}")
    (frame,) = frames.values()
    buffer = io.StringIO()
    frame.to_csv(buffer, index=False, lineterminator="\n")
    return buffer.getvalue().encode("utf-8"), len(frame)


def download(url: str, *, timeout: int = 60) -> tuple[bytes, int]:
    """The files are a few KB, so they are read whole into memory (unlike the big
    parquet files, which common.fetch_and_save streams to disk)."""
    request = urllib.request.Request(url, headers={"User-Agent": common.USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read(), response.status


def fetch_one(d: Dictionary, fetched_at: datetime) -> list[dict]:
    """Fetch one dictionary and save it (and its CSV copy). Returns the log rows.

    Uses the save_bytes escape hatch rather than fetch_and_save because the CSV copy
    is made from the downloaded bytes. The CSV is converted and offered for saving on
    every run, not only when the .rda changed, so a conversion that failed once is
    retried next time instead of leaving a gap.
    """
    raw_target = target(d.filename, fetched_at)
    try:
        content, http_status = download(d.url)
    except urllib.error.HTTPError as exc:
        common.log_failure(raw_target, url=d.url, http_status=exc.code, error=f"HTTP {exc.code}: {exc.reason}")
        raise
    except Exception as exc:
        common.log_failure(raw_target, url=d.url, error=f"request: {exc!r}")
        raise

    if not d.rda:  # already a CSV: save as is, count rows without a library
        rows = max(content.count(b"\n") - 1, 0)
        return [common.save_bytes(content, raw_target, url=d.url, http_status=http_status, row_count=rows)]

    saved = [common.save_bytes(content, raw_target, url=d.url, http_status=http_status)]
    csv_target = target(f"dictionary_{d.name}.csv", fetched_at)
    try:
        csv_bytes, rows = rda_to_csv(content)
    except Exception as exc:
        common.log_failure(csv_target, url=d.url, error=f"convert: {exc!r}")
        raise
    saved.append(common.save_bytes(
        csv_bytes, csv_target, url=d.url, http_status=None, row_count=rows,
        extra={"converted_from": d.filename},
    ))
    return saved


def run(dictionaries: list[Dictionary], *, pause: float = 0.5) -> int:
    """Fetch each dictionary; one failure doesn't stop the rest. Returns failures."""
    fetched_at = common.utc_now()
    failures = 0
    for i, d in enumerate(dictionaries):
        try:
            for row, name in zip(fetch_one(d, fetched_at), (d.filename, f"dictionary_{d.name}.csv")):
                print(f"{row['status']:<18} {name}")
        except Exception as exc:
            failures += 1
            print(f"FAILED {d.name}: {exc}", file=sys.stderr)
        if pause and i < len(dictionaries) - 1:
            time.sleep(pause)
    return failures


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python3 -m ingest.nflverse_dictionaries", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("mode", choices=["list", "fetch"])
    parser.add_argument("--names", help="comma-separated dictionary names (default: all)")
    parser.add_argument("--dry-run", action="store_true", help="print the URLs, fetch nothing")
    args = parser.parse_args(argv)

    if args.mode == "list":
        for d in DICTIONARIES:
            print(f"{d.name:<16} {'csv' if not d.rda else 'rda':<4} {', '.join(d.covers)}")
        return 0

    names = args.names.split(",") if args.names else list(BY_NAME)
    unknown = [n for n in names if n not in BY_NAME]
    if unknown:
        parser.error(f"unknown dictionaries: {', '.join(unknown)} (see: list)")
    chosen = [BY_NAME[n] for n in names]
    if args.dry_run:
        for d in chosen:
            print(d.url)
        print(f"{len(chosen)} files")
        return 0

    common.start()
    failures = run(chosen)
    print(f"done: {len(chosen) - failures} ok, {failures} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
