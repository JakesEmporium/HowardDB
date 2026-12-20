# 0012. Nightly backup to the USB drive; Google Drive later

Date: 2026-12-20
Status: Accepted

## Context

Snapshots (Sleeper projections, forecasts, injuries, depth charts) can't be downloaded
again, and they had one copy, on the server's NVMe. The plan was a nightly rclone to Google
Drive (issue #29). It needs a Google sign-in, and the server already has a 5 TB USB drive
at `/srv/bulk`, almost empty.

## Decision

- **Every night at 03:00 UTC, Dagster copies `raw/` to `/srv/bulk/howarddb-backup`**
  (`backup_nightly`, `orchestrate/backup.py`), with `config/leagues.yml` and
  `config/alerts.yml`. All of `raw/`, not only the snapshots: it is about 2 GB.
- **Copy, never delete.** A file deleted from `raw/` stays in the backup.
- **The database isn't copied:** `dbt build` remakes it from `raw/`.
- **A failed or missed backup alerts** like any other run (0010).
- **Google Drive is put off**, not dropped (issue #29).

## Consequences

- Covers a dead NVMe, a deleted file or a bad reinstall. It doesn't cover fire, theft or
  anything else that takes the server and the drive together: accepted for now.
- Files that are overwritten on refresh (nflverse seasons) keep only their latest copy; they
  can be downloaded again.
- The drive also holds the backup of the private config files, so its folder is closed to
  everyone but the admin and pipeline users.
