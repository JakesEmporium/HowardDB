# Shared ingestion helper: `ingest/common.py` (spec, 2026-12-13)

**Status:** spec written, all decisions settled 2026-12-13. Code is going in as small
PRs, one slice at a time. Slice 1 (2026-12-14): data root, `fetched_at`
formatter/parser and the path builder, in `ingest/common.py` with tests in `tests/`.
Slice 2 (2026-12-14): atomic save, the fetch log (`write_log_row` with `flock`),
store-on-change, `fetch_and_save` / `save_bytes` / `log_failure`, and `start()` (umask).

## Why it exists

Every fetcher ends the same way: build the bronze path, save the file, record what
happened. Done separately per source, paths drift, log rows lose fields and freshness
checks stop being trustworthy. So that ending lives in one module, and each source module
only does its own part: calling its API.

## What it does

1. **Data root** from an environment variable, default `/srv/data`, never hardcoded. Lets
   the desktop test against a scratch folder; the mini PC needs no code change.
2. **Raw path builder:** domain, source, dataset, the partitions true for that dataset (see
   `bronze-inventory.md`), optional `fetched_at`, filename. Every path comes from here.
3. **Atomic write:** write to a temp name in the same folder, then rename into place. A
   crash or full card mid-write never leaves a half file that dbt would read.
4. **Fetch-log row** appended to the JSONL log: source, dataset, URL, `fetched_at`, HTTP
   status, bytes, sha256, row count, plus error message and path written (or none).
5. **Store on change:** compare the new sha256 with the last *saved* one for that dataset
   (from the log). Same: skip the write but still log it, marked "skipped, unchanged", so
   "fetched, not saved" never looks like "never ran".
6. **`umask 027`** at startup (rule in `bronze-inventory.md`).

## Decisions (settled 2026-12-13)

1. **The helper fetches, saves and logs by default.** One call does all three, so a
   failed request is always logged without each source having to remember to. Odd sources
   (Sleeper paging, large nflverse files) may fetch on their own and then call the save
   and log pieces directly. The rule that holds for every path: there is one shared
   "write log row" function, and every ingestion ends by calling it with the same fields.
   *Why:* the fetch log is only trustworthy if no path can skip it or invent its own row
   shape. Allowing the escape hatch keeps the helper simple instead of bending it to fit
   every odd API.
2. **`fetched_at` is compact UTC in paths (`20261213T183000Z`), full ISO in the log row.**
   The format is defined in ONE place in code: one formatter function and one parser
   function. Everything else calls those two.
   *Why:* full ISO has colons, which Windows (the Samba share to the laptop, 0005) rejects
   in folder names. Keeping the format behind one formatter and one parser means it can
   be changed later in one spot, and old paths can still be read back by logic instead of
   by hand.
3. **One log file: `/srv/data/raw/_fetch_log.jsonl`.** It is backed up to Google Drive
   together with the non-redownloadable snapshots (Sleeper projections, odds, expert
   rankings).
   *Why:* a few thousand rows a week is tiny, and one file is the easiest thing to query,
   back up and reason about. It can be split by month later if it ever grows. It goes in
   the backup because it is the only record of when each snapshot was taken and whether
   it was saved or skipped.
4. **Lock log appends with `fcntl.flock`, one write per row.** Take an exclusive lock,
   write the whole JSON line in a single write, release the lock.
   *Why:* two timers can fire at once, and the lock guarantees their rows never get
   mixed together, instead of relying on an OS behaviour we would have to trust. If a job
   crashes while holding the lock, the OS releases it when the process ends, so a crash
   cannot leave the log stuck. `fcntl` is standard library (Linux only, which is fine:
   ingestion runs on the Pi / mini PC).
5. **Row count is passed in by the source when it already knows it, otherwise null.**
   *Why:* counting rows means parsing, and parsing is different for every format, so the
   helper stays format-agnostic. The count is not required, but it is useful where
   available (a quick sanity check in the log). dbt can always count rows in silver.
6. **`sport=` is the top level of bronze paths:** `raw/sport=nfl/source=.../dataset=...`.
   The path builder takes the sport as an argument like the other partitions.
   *Why:* NBA and Premier League come later, and the data is shared across projects.
   Putting the sport first means each sport's raw data sits in its own folder from day
   one, so adding a sport never means moving or renaming NFL files.
   **Changed 2026-12-14: renamed to `domain=`** (`raw/domain=nfl/...`), so weather
   and social data get top-level folders of their own instead of sitting under a sport.
   The log row's `sport` field is `domain` too.

## Constraints

- **Standard library only** (`pathlib`, `hashlib`, `json`, `datetime`, `os`, `tempfile`,
  `urllib.request`, `fcntl`): the desktop's Python 3.14 has no pip, and the Pi needs
  nothing new.
- **Test on the desktop first:** point the data-root variable at a scratch folder, fetch a
  tiny public URL, check the folder and the log. Then commit, pull on the Pi, run as
  `PIPELINE_USER`.

## Resume here

Helper is complete. Fetchers built on it: `ingest/nflverse.py` (2026-12-14) and
`ingest/sleeper.py` (2026-12-15, decision 0007), with dbt bronze models for every nflverse
and Sleeper dataset (nflverse completed 2026-12-17). Next: weather and the stadium reference (`notes/weather-plan.md`),
then the offseason pause (#24). Scheduling is Dagster's (decision 0010).
