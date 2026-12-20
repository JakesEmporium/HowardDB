# 0010. Dagster OSS on the server, beside the timers until it replaces them

Date: 2026-12-19
Status: Proposed (to be accepted in the PR that adds it)

## Context

Decision 0004 chose "systemd timers now, Dagster later", and phase 9 of the build plan
("Orchestrate and survive") is where Dagster comes in. The timers do their job, but the
next pieces of work need an orchestrator (issue #35): a nightly `dbt build` that waits for
the fetchers (#28), failure alerts and freshness checks (#27), weather backfills with
retries (#19, #20), and one DuckDB writer at a time. The UM790 (32 GB) has room for
Dagster's webserver and daemon, where the Pi (4 GB) did not.

## Decision

Agreed on 2026-12-19 (Jake asked to set up Dagster and dagster-dbt on the server):

- **Dagster OSS**, self-hosted, no Dagster+ (no cost, no account, data stays home).
- **Its own venv**, `/var/lib/PIPELINE_USER/dagster-venv`, from `requirements-dagster.txt`.
  Installing Dagster into the pipeline venv upgrades protobuf past what dbt allows
  (dbt-common pins protobuf below 7), so the two are kept apart. Dagster runs dbt through
  the pipeline venv's own `dbt` (`HOWARDDB_VENV`), the same one used by hand; later it
  runs the fetchers the same way, as the timers do (`venv/bin/python -m ingest.<source>`).
  The fetchers stay plain Python modules (0004): leaving Dagster would cost the wiring,
  not the pipeline.
- **Code** in `orchestrate/` (not `dagster/`, which would hide the `dagster` package).
  `dagster-dbt` turns every dbt model and seed into an asset and every dbt test into an
  asset check, grouped by schema (`bronze_nfl`, `silver_reference`...).
- **Two services**, as `PIPELINE_USER`, in `ops/dagster/`: the webserver (the UI) and the
  daemon (queued runs, schedules, sensors).
- **Instance storage** in `/srv/data/dagster` (`DAGSTER_HOME`): SQLite files, no database
  server. It sits under the data root so a server move's copy of `/srv/data` carries the
  run history with it.
- **UI on 127.0.0.1:3000 only**, passed to the tailnet with `tailscale serve`. Nothing on
  the home network can reach it, and there is no login to manage: being on the tailnet is
  the login. An SSH tunnel works too.
- **One DuckDB writer at a time:** dbt assets use the `duckdb` concurrency pool, limited to
  1 in `ops/dagster/dagster.yaml`. Runs queue instead of failing on the lock.
- **Deploying a change:** `git pull` as the pipeline user, then
  `sudo sh ops/dagster/install.sh`, which updates the venv, re-parses dbt into
  `dbt/target/dagster/` (apart from hand-run dbt's `target/`) and restarts both services.
- **Telemetry off**, as for dbt.
- **Timers stay** until Dagster has run each source a few times; then that source's timer
  is turned off. Sleeper moves last, since a missed projections snapshot can't be fetched
  later. Until then nothing in Dagster is on a schedule, so the two never both fetch.
  **Update, 2026-12-19:** schedules are on as soon as a source moves, so the timer and
  Dagster overlap for a while. That is safe: unchanged files are skipped. Sleeper's code
  moved last, and `ops/systemd/` is gone. The last installed timer was removed from the
  server on 2026-12-20: Dagster is the only scheduler.
- **Nightly build (2026-12-19, issue #28):** `dbt_nightly` runs the full `dbt build` at
  10:30 UTC. It runs on a clock, not only when every fetch succeeded, so one broken source
  doesn't hold back the others.
- **Alerts (2026-12-20, issue #27):** a failed run sends an ntfy message, and a daily
  `check_freshness` job fails, and so alerts, when a schedule's data is too old. Messages name
  only the job and step, since they pass through ntfy's public server. Not covered: the
  daemon or the server itself being down.

## Consequences

- A second venv to keep updated (about 300 MB), by `install.sh`.
- dbt run folders (about 6 MB each, with `dbt.log`) collect in `dbt/target/dagster/runs/`;
  the dbt asset deletes ones older than 30 days.
- Holding the DuckDB lock: while Dagster runs dbt, the read-only `hdb` CLI can't open the
  file, as with hand-run dbt.
- Next: the weather backfills (#19, #20).
