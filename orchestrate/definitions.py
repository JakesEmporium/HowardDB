"""Everything Dagster knows about HowardDB, loaded by the webserver and the daemon.

Every dbt model and seed as an asset, with dbt tests as asset checks, via dagster-dbt,
all rebuilt daily by the dbt_nightly schedule (issue #28).
Every fetcher is listed in orchestrate/fetch_jobs.py, each with its schedule; they replaced
the systemd timers (issue #35).
Alerts for failed runs and stale data are in orchestrate/health.py (issue #27).

Two venvs (decision 0010): this file runs in Dagster's venv, which has no dbt. dbt runs
from the pipeline venv, the same `dbt` you run by hand, found through HOWARDDB_VENV.

The dbt manifest is made by ops/dagster/install.sh (`dbt parse`), not here, so the
webserver and the daemon never both write it at once. Rerun install.sh after a pull that
changes dbt/ or orchestrate/.
"""

import os
import shutil
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from dagster import (
    AssetExecutionContext,
    AssetSelection,
    DefaultScheduleStatus,
    Definitions,
    OpExecutionContext,
    ScheduleDefinition,
    define_asset_job,
    job,
    op,
)
from dagster_dbt import DagsterDbtTranslator, DbtCliResource, DbtProject, dbt_assets

from orchestrate import backup
from orchestrate.fetch_jobs import FETCHES
from orchestrate.fetchers import dataset_key, fetch_assets, fetch_schedules
from orchestrate.health import alert_on_failure, check_freshness, freshness_daily

REPO = Path(__file__).resolve().parent.parent
DBT_DIR = REPO / "dbt"
# The pipeline venv, which has dbt-core and dbt-duckdb (requirements.txt).
PIPELINE_VENV = Path(os.environ.get("HOWARDDB_VENV", REPO / ".venv"))

# Dagster's own target folder, apart from target/ that hand-run dbt uses, so a manual
# `dbt build` never swaps the manifest under a running webserver.
project = DbtProject(project_dir=DBT_DIR, profiles_dir=DBT_DIR, target_path="target/dagster")
# Each run's dbt files and dbt.log (about 6 MB) go here, kept 30 days for debugging.
RUNS_DIR = DBT_DIR / "target" / "dagster" / "runs"
KEEP_RUNS_DAYS = 30


def prune_old_runs() -> None:
    cutoff = time.time() - KEEP_RUNS_DAYS * 86400
    if RUNS_DIR.is_dir():
        for run in RUNS_DIR.iterdir():
            if run.is_dir() and run.stat().st_mtime < cutoff:
                shutil.rmtree(run, ignore_errors=True)


class HowardDbTranslator(DagsterDbtTranslator):
    """Groups match the DuckDB schemas: models/<layer>/<domain>/ -> bronze_nfl, silver_nfl..."""

    def get_group_name(self, dbt_resource_props: Mapping[str, Any]) -> str | None:
        fqn = dbt_resource_props.get("fqn", [])
        # fqn is [project, layer, domain, ..., name]: seeds and models alike.
        if len(fqn) >= 4:
            return f"{fqn[1]}_{fqn[2]}"
        return super().get_group_name(dbt_resource_props)


# pool="duckdb": DuckDB allows one writer, and the instance limits that pool to 1
# (ops/dagster/dagster.yaml), so two dbt runs queue instead of colliding.
@dbt_assets(
    manifest=project.manifest_path,
    project=project,
    dagster_dbt_translator=HowardDbTranslator(),
    pool="duckdb",
)
def howarddb_dbt(context: AssetExecutionContext, dbt: DbtCliResource):
    prune_old_runs()
    target = RUNS_DIR / context.run.run_id
    yield from dbt.cli(["build"], context=context, target_path=target).stream()


# Most of bronze is views, always current; this refreshes the stored tables (Sleeper
# projections, silver) and runs every test. A clock, not "after the fetches succeed": if
# one source failed, the rest should still be rebuilt, and its last good files are used.
dbt_nightly = ScheduleDefinition(
    name="dbt_nightly",
    job=define_asset_job("dbt_nightly_job", selection=AssetSelection.assets(howarddb_dbt)),
    cron_schedule="30 10 * * *",
    execution_timezone="UTC",
    default_status=DefaultScheduleStatus.RUNNING,
    description="The full dbt build, daily 10:30 UTC: after the night's fetches and the 10:00 player IDs, before the 11:00 website build.",
)


# By hand, from the UI: fresh data for an analysis, without waiting for the schedules.
# One job per topic or dashboard, update_now_<topic>: the fetchers it needs, then dbt.
# Everything so far serves NFL, the weather forecast included. The monthly and weekly
# reference fetches (Wikidata, dictionaries) are left out: slow, and they rarely change.
# dbt waits for the fetches; if one fails, it is skipped, and dbt_nightly_job rebuilds
# from what did arrive. Each job runs the full dbt build while that takes seconds.
UPDATE_NOW: dict[str, tuple[str, ...]] = {
    "nfl": ("sleeper", "nflverse", "open_meteo_forecast"),
}


def build_update_now_job(topic: str, fetch_names: tuple[str, ...]):
    by_name = {f.name: f for f in FETCHES}
    keys = [dataset_key(by_name[n], ds) for n in fetch_names for ds in by_name[n].datasets]
    return define_asset_job(
        f"update_now_{topic}",
        selection=AssetSelection.assets(*keys) | AssetSelection.assets(howarddb_dbt),
        description=f"Run by hand for up-to-date data: fetches {', '.join(fetch_names)}, then the full dbt build.",
    )


update_now_jobs = [build_update_now_job(topic, names) for topic, names in UPDATE_NOW.items()]


@op
def copy_to_usb_drive(context: OpExecutionContext):
    context.log.info(backup.run())


@job(description="Copies raw/ and the local config files to the USB drive (decision 0012).")
def backup_nightly_job():
    copy_to_usb_drive()


# 03:00 UTC: after the evening's fetches, in a quiet hour.
backup_nightly = ScheduleDefinition(
    name="backup_nightly",
    job=backup_nightly_job,
    cron_schedule="0 3 * * *",
    execution_timezone="UTC",
    default_status=DefaultScheduleStatus.RUNNING,
    description="The backup to the USB drive, daily 03:00 UTC.",
)


defs = Definitions(
    assets=[howarddb_dbt, *fetch_assets],
    jobs=[*update_now_jobs, check_freshness, backup_nightly_job],
    schedules=[*fetch_schedules, dbt_nightly, backup_nightly, freshness_daily],
    sensors=[alert_on_failure],
    resources={
        "dbt": DbtCliResource(
            project_dir=project,
            dbt_executable=str(PIPELINE_VENV / "bin" / "dbt"),
        ),
    },
)
