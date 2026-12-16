"""Shared pieces every bronze fetcher uses (spec: notes/ingest-common-spec.md).

Every fetch ends the same way, so that ending lives here:

1. How ``fetched_at`` is written and read back (one formatter, one parser).
2. Where a raw file goes (one path builder).
3. Writing it safely (temp file, then rename), skipping it if nothing changed.
4. One fetch-log row per attempt, success or failure, from one function.

A normal fetcher calls ``start()`` once, then ``fetch_and_save()`` per file. An odd
source (Sleeper paging, say) fetches on its own and calls ``save_bytes()``; if its
own request fails it calls ``log_failure()``. Either way the row comes from
``write_log_row()``, so no path can skip the log or invent its own row shape.

Standard library only: the desktop's Python has no pip and the Pi needs nothing new.
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import re
import tempfile
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

# --- Data root --------------------------------------------------------------

#: Environment variable that overrides the data root. Point it at a scratch folder to
#: test on the desktop; the server leaves it unset and gets /srv/data (decision 0003).
DATA_ROOT_ENV = "PIPELINE_DATA_ROOT"
DEFAULT_DATA_ROOT = "/srv/data"


def data_root() -> Path:
    """The folder that holds raw/ (and later the DuckDB file). Read fresh on each call,
    so a test can set the environment variable without reloading the module."""
    return Path(os.environ.get(DATA_ROOT_ENV, DEFAULT_DATA_ROOT))


def raw_root() -> Path:
    """Where bronze lives: <data root>/raw."""
    return data_root() / "raw"


# --- fetched_at -------------------------------------------------------------
# Paths use compact UTC (20261213T183000Z) because Windows, which reads the Samba
# share, rejects the colons in full ISO. This is the ONLY place that format is
# spelled out; everything else calls format_fetched_at / parse_fetched_at.

_FETCHED_AT_FORMAT = "%Y%m%dT%H%M%SZ"
_FETCHED_AT_PATTERN = re.compile(r"^\d{8}T\d{6}Z$")


def utc_now() -> datetime:
    """Current time in UTC, cut to whole seconds (the path format has no fractions,
    so keeping them would make the path and the log row disagree)."""
    return datetime.now(timezone.utc).replace(microsecond=0)


def format_fetched_at(moment: datetime) -> str:
    """datetime -> '20261213T183000Z'.

    Refuses naive datetimes: a time with no zone attached is a guess, and a guessed
    hour silently shifts every snapshot. Aware times in other zones are converted.
    """
    if moment.tzinfo is None or moment.utcoffset() is None:
        raise ValueError("fetched_at must be timezone-aware (use utc_now())")
    return moment.astimezone(timezone.utc).strftime(_FETCHED_AT_FORMAT)


def parse_fetched_at(text: str) -> datetime:
    """'20261213T183000Z' -> aware UTC datetime. Inverse of format_fetched_at."""
    if not _FETCHED_AT_PATTERN.match(text):
        raise ValueError(f"not a compact UTC fetched_at: {text!r}")
    return datetime.strptime(text, _FETCHED_AT_FORMAT).replace(tzinfo=timezone.utc)


# --- Path builder -----------------------------------------------------------
# raw/domain=<domain>/source=<source>/dataset=<dataset>/[league=<id>/][season=<yyyy>/]
#     [week=<ww>/][fetched_at=<yyyymmddThhmmssZ>/]<file>
#
# Partitions appear only where they are true for what one request returns
# (notes/bronze-inventory.md). The order is fixed here so every dataset nests the
# same way. Keeping each dataset's keys the same from file to file (so one glob
# reads it) is the caller's job: a source module always passes the same keywords.

_NAME_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_]*$")
_LEAGUE_PATTERN = re.compile(r"^[0-9]+$")


def _check_name(kind: str, value: str) -> str:
    # Lowercase letters, digits and underscores only: no '/', '=', spaces or dots
    # that would break the folder layout or the hive-style key=value parsing.
    if not isinstance(value, str) or not _NAME_PATTERN.match(value):
        raise ValueError(f"{kind} must be lowercase letters, digits or _: {value!r}")
    return value


def raw_path(
    domain: str,
    source: str,
    dataset: str,
    filename: str,
    *,
    league: str | None = None,
    season: int | None = None,
    week: int | None = None,
    fetched_at: datetime | None = None,
    root: Path | None = None,
) -> Path:
    """Build the bronze path for one raw file. Every fetcher gets its paths here.

    >>> raw_path("nfl", "nflverse", "schedules", "schedules.parquet", season=2026,
    ...          root=Path("/srv/data/raw")).as_posix()
    '/srv/data/raw/domain=nfl/source=nflverse/dataset=schedules/season=2026/schedules.parquet'

    league is a Sleeper league ID (digits); week is zero-padded to two digits so
    folders sort in order (week=02 before week=10). DuckDB still reads it as 2.
    """
    parts = [
        f"domain={_check_name('domain', domain)}",
        f"source={_check_name('source', source)}",
        f"dataset={_check_name('dataset', dataset)}",
    ]
    if league is not None:
        if not isinstance(league, str) or not _LEAGUE_PATTERN.match(league):
            raise ValueError(f"league must be a Sleeper league ID string: {league!r}")
        parts.append(f"league={league}")
    if season is not None:
        if isinstance(season, bool) or not isinstance(season, int) or not 1900 <= season <= 2999:
            raise ValueError(f"season must be a four-digit year: {season!r}")
        parts.append(f"season={season}")
    if week is not None:
        if isinstance(week, bool) or not isinstance(week, int) or not 0 <= week <= 99:
            raise ValueError(f"week must be 0-99: {week!r}")
        parts.append(f"week={week:02d}")
    if fetched_at is not None:
        parts.append(f"fetched_at={format_fetched_at(fetched_at)}")

    if not filename or "/" in filename or filename.startswith("."):
        raise ValueError(f"filename must be a plain file name: {filename!r}")

    base = root if root is not None else raw_root()
    return base.joinpath(*parts, filename)


def iso_utc(moment: datetime) -> str:
    """datetime -> '2026-12-13T18:30:00Z', the full ISO form used in the fetch log.

    Lives beside format_fetched_at so both spellings of a fetch time are defined in
    this one section. Same naive-datetime rule.
    """
    if moment.tzinfo is None or moment.utcoffset() is None:
        raise ValueError("fetched_at must be timezone-aware (use utc_now())")
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# --- Process setup ----------------------------------------------------------

def start() -> None:
    """Call once at the top of every fetcher's main().

    umask 027: files 640, folders 750, so ADMIN_USER (in the PIPELINE_USER group) can read but never write
    pipeline data, even on a manual `sudo -u PIPELINE_USER` run (bronze-inventory.md).
    systemd units set UMask=0027 too; this makes manual runs match.
    """
    os.umask(0o027)


# --- Fetch log ----------------------------------------------------------------
# One append-only JSONL file (decision 3 in ingest-common-spec.md). Status values:
#   saved              file written (new or changed)
#   skipped_unchanged  fetched fine, same sha256 as the last save, nothing written
#   failed             request or save failed; error says why

LOG_FILENAME = "_fetch_log.jsonl"
STATUS_SAVED = "saved"
STATUS_SKIPPED = "skipped_unchanged"
STATUS_FAILED = "failed"


def fetch_log_path() -> Path:
    return raw_root() / LOG_FILENAME


def write_log_row(
    *,
    domain: str,
    source: str,
    dataset: str,
    url: str | None,
    fetched_at: datetime,
    status: str,
    http_status: int | None = None,
    bytes: int | None = None,
    sha256: str | None = None,
    row_count: int | None = None,
    path: Path | None = None,
    error: str | None = None,
    extra: dict | None = None,
) -> dict:
    """Append one row to the fetch log. The ONLY function that writes it.

    Every field is always present (null when unknown), so dbt reads one stable
    shape. The row is written in a single os.write under an exclusive flock, so two
    timers firing at once can never interleave their lines (decision 4). If the
    process dies holding the lock, the OS releases it.
    """
    if status not in (STATUS_SAVED, STATUS_SKIPPED, STATUS_FAILED):
        raise ValueError(f"unknown status {status!r}")
    row = {
        "fetched_at": iso_utc(fetched_at),
        "domain": domain,
        "source": source,
        "dataset": dataset,
        "url": url,
        "status": status,
        "http_status": http_status,
        "bytes": bytes,
        "sha256": sha256,
        "row_count": row_count,
        # Relative to raw/, so the log stays valid if the data root moves (mini PC).
        "path": _relative_to_raw(path),
        "error": error,
        "extra": extra or {},
    }
    line = (json.dumps(row, separators=(",", ":"), sort_keys=False) + "\n").encode("utf-8")
    log_path = fetch_log_path()
    log_path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(log_path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o640)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        try:
            os.write(fd, line)
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        os.close(fd)
    return row


def _relative_to_raw(path: Path | None) -> str | None:
    if path is None:
        return None
    try:
        return Path(path).relative_to(raw_root()).as_posix()
    except ValueError:
        return Path(path).as_posix()


def _series_key(rel_path: str) -> str:
    """A file's identity ignoring when it was fetched: its path with the fetched_at=
    folder removed. Two snapshots of the same thing share a series key."""
    return "/".join(p for p in rel_path.split("/") if not p.startswith("fetched_at="))


def last_saved_sha256(path: Path) -> str | None:
    """sha256 of the most recent *saved* file in the same series as path, from the log.

    Reads the whole log: a few thousand rows a week is a few MB a year, well within
    what a full scan handles in well under a second.
    """
    log_path = fetch_log_path()
    if not log_path.exists():
        return None
    key = _series_key(_relative_to_raw(path))
    found = None
    with open(log_path, encoding="utf-8") as fh:
        for line in fh:
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue  # a torn line can't happen with flock, but never let one block a fetch
            if row.get("status") == STATUS_SAVED and row.get("path") and _series_key(row["path"]) == key:
                found = row.get("sha256")
    return found


# --- Saving ---------------------------------------------------------------------

@dataclass
class Target:
    """Where one fetch will land. Built once, so the path and the log row agree."""

    domain: str
    source: str
    dataset: str
    filename: str
    league: str | None = None
    season: int | None = None
    week: int | None = None
    snapshot: bool = False  # True: add a fetched_at= folder and keep every version
    fetched_at: datetime = field(default_factory=utc_now)

    @property
    def path(self) -> Path:
        return raw_path(
            self.domain, self.source, self.dataset, self.filename,
            league=self.league, season=self.season, week=self.week,
            fetched_at=self.fetched_at if self.snapshot else None,
        )


def _temp_in(folder: Path, name: str) -> tuple[int, Path]:
    # Same folder as the destination, so os.replace is a rename on one filesystem
    # (atomic) rather than a copy. Leading dot keeps it out of *.parquet / *.json globs.
    folder.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=folder, prefix=f".{name}.", suffix=".tmp")
    # mkstemp always creates 600 (owner only), ignoring umask, and the rename keeps
    # that mode. Reset it to what a normal file would get (640 under umask 027) so
    # the PIPELINE_USER group (ADMIN_USER is in it) can read bronze.
    current = os.umask(0)
    os.umask(current)
    os.fchmod(fd, 0o666 & ~current)
    return fd, Path(tmp)


def _finish(
    target: Target, tmp: Path, *, url: str | None, http_status: int | None,
    sha256: str, size: int, row_count: int | None,
    row_counter: Callable[[Path], int] | None, store_on_change: bool, extra: dict | None,
) -> dict:
    """Shared ending for both save paths: decide save vs skip, rename, count, log."""
    dest = target.path
    common_fields = dict(
        domain=target.domain, source=target.source, dataset=target.dataset, url=url,
        fetched_at=target.fetched_at, http_status=http_status, bytes=size, sha256=sha256,
        extra=extra,
    )
    unchanged = store_on_change and last_saved_sha256(dest) == sha256
    # An overwritten (non-snapshot) file that was deleted by hand gets rewritten.
    if unchanged and (target.snapshot or dest.exists()):
        tmp.unlink(missing_ok=True)
        return write_log_row(status=STATUS_SKIPPED, row_count=row_count, path=None, **common_fields)
    try:
        if row_count is None and row_counter is not None:
            row_count = row_counter(tmp)
        os.replace(tmp, dest)
    except Exception as exc:
        tmp.unlink(missing_ok=True)
        write_log_row(status=STATUS_FAILED, error=f"save: {exc!r}", path=dest, **common_fields)
        raise
    return write_log_row(status=STATUS_SAVED, row_count=row_count, path=dest, **common_fields)


def save_bytes(
    content: bytes, target: Target, *, url: str | None, http_status: int | None = 200,
    row_count: int | None = None, store_on_change: bool = True, extra: dict | None = None,
) -> dict:
    """Save content you already fetched yourself (the escape hatch for odd sources).
    Returns the log row."""
    fd, tmp = _temp_in(target.path.parent, target.filename)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(content)
            fh.flush()
            os.fsync(fh.fileno())
    except Exception:
        tmp.unlink(missing_ok=True)
        raise
    return _finish(
        target, tmp, url=url, http_status=http_status,
        sha256=hashlib.sha256(content).hexdigest(), size=len(content),
        row_count=row_count, row_counter=None, store_on_change=store_on_change, extra=extra,
    )


def log_failure(target: Target, *, url: str | None, error: str,
                http_status: int | None = None, extra: dict | None = None) -> dict:
    """For sources that fetch on their own: log a request that failed."""
    return write_log_row(
        domain=target.domain, source=target.source, dataset=target.dataset, url=url,
        fetched_at=target.fetched_at, status=STATUS_FAILED, http_status=http_status,
        error=error, extra=extra,
    )


# --- Fetching -------------------------------------------------------------------

USER_AGENT = "howarddb/0.1 (personal hobby project)"
_CHUNK = 1024 * 1024


def fetch_and_save(
    url: str, target: Target, *, headers: dict | None = None, timeout: int = 120,
    row_count: int | None = None, row_counter: Callable[[Path], int] | None = None,
    store_on_change: bool = True, extra_from_headers: tuple[str, ...] = (),
) -> dict:
    """Fetch url, save it at target, log the attempt. The default path for every source.

    Streams to a temp file in 1 MB chunks while hashing, so a large nflverse file
    never sits whole in the Pi's 4 GB of memory. Raises after logging on any failure,
    so a systemd timer shows the job as failed.

    extra_from_headers: response headers to copy into the log row's extra field
    (e.g. an API's remaining-quota header).
    """
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **(headers or {})})
    try:
        response = urllib.request.urlopen(request, timeout=timeout)
    except urllib.error.HTTPError as exc:
        log_failure(target, url=url, http_status=exc.code, error=f"HTTP {exc.code}: {exc.reason}")
        raise
    except Exception as exc:
        log_failure(target, url=url, error=f"request: {exc!r}")
        raise

    extra = {h: response.headers.get(h) for h in extra_from_headers if response.headers.get(h) is not None}
    digest = hashlib.sha256()
    size = 0
    fd, tmp = _temp_in(target.path.parent, target.filename)
    try:
        with response, os.fdopen(fd, "wb") as fh:
            while chunk := response.read(_CHUNK):
                digest.update(chunk)
                size += len(chunk)
                fh.write(chunk)
            fh.flush()
            os.fsync(fh.fileno())
    except Exception as exc:
        tmp.unlink(missing_ok=True)
        log_failure(target, url=url, http_status=response.status, error=f"download: {exc!r}", extra=extra)
        raise
    return _finish(
        target, tmp, url=url, http_status=response.status, sha256=digest.hexdigest(), size=size,
        row_count=row_count, row_counter=row_counter, store_on_change=store_on_change, extra=extra,
    )
