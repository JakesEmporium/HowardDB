"""The fetchers as Dagster assets, each with a schedule (issue #35, decision 0010).

Dagster runs exactly what the systemd timer ran: `<pipeline venv>/bin/python -m
ingest.<source> <mode>`, from the repo, as the pipeline user (the daemon's service sets
the user, umask and PIPELINE_DATA_ROOT). The fetchers stay plain Python modules
(decision 0004) and know nothing about Dagster.

One run of a fetcher materializes every dataset it writes. Those datasets are the dbt
sources' asset keys, so each bronze model shows its download upstream.
"""

import os
import re
import subprocess
import sys
import threading
from pathlib import Path

from dagster import (
    AssetExecutionContext,
    AssetKey,
    AssetSpec,
    DefaultScheduleStatus,
    Failure,
    MaterializeResult,
    RetryPolicy,
    ScheduleDefinition,
    define_asset_job,
    multi_asset,
)

from orchestrate.fetch_jobs import FETCHES, Fetch, Schedule

REPO = Path(__file__).resolve().parent.parent
PIPELINE_VENV = Path(os.environ.get("HOWARDDB_VENV", REPO / ".venv"))

# A failed fetch is retried twice, 5 minutes apart: most failures are a site having a
# bad minute. The fetchers skip files that haven't changed, so a retry costs little.
RETRY = RetryPolicy(max_retries=2, delay=300)

# How ingest/nflverse.py reports one failed file: "FAILED <dataset> <season>: <error>".
FAILED_LINE = re.compile(r"^FAILED (\w+)")


def dataset_key(fetch: Fetch, dataset: str) -> AssetKey:
    """The key dagster-dbt gives the dbt source table: [source, table]."""
    return AssetKey([fetch.dbt_source, dataset])


def build_fetch_asset(fetch: Fetch):
    specs = [
        AssetSpec(
            dataset_key(fetch, ds),
            # One group per source (raw_nflverse, raw_sleeper...): collapsed in the
            # graph, it expands to that source's datasets.
            group_name=f"raw_{fetch.dbt_source}",
            description=f"Raw files in raw/domain={fetch.domain}/, dataset={ds}. {fetch.description}",
            kinds={"python", "file"},
            deps=[AssetKey(list(k)) for k in fetch.reads],
        )
        for ds in fetch.datasets
    ]

    @multi_asset(
        name=f"fetch_{fetch.name}", specs=specs, retry_policy=RETRY,
        can_subset=fetch.subset_flag is not None,
    )
    def _fetch(context: AssetExecutionContext):
        selected = [ds for ds in fetch.datasets if dataset_key(fetch, ds) in context.selected_asset_keys]
        cmd = [str(PIPELINE_VENV / "bin" / "python"), "-m", fetch.module, *fetch.args]
        if fetch.subset_flag and len(selected) < len(fetch.datasets):
            cmd += [fetch.subset_flag, ",".join(selected)]
        context.log.info("running: " + " ".join(cmd[1:]))
        proc = subprocess.Popen(
            cmd, cwd=REPO, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        )
        # Stop a hung fetcher, as the timers' TimeoutStartSec did.
        watchdog = threading.Timer(fetch.timeout_minutes * 60, proc.kill)
        watchdog.start()
        tail: list[str] = []
        failed: set[str] = set()
        assert proc.stdout is not None
        for line in proc.stdout:
            line = line.rstrip()
            print(line, file=sys.stdout, flush=True)  # the run's stdout log in the UI
            tail = (tail + [line])[-20:]
            if m := FAILED_LINE.match(line):
                failed.add(m.group(1))
        code = proc.wait()
        timed_out = not watchdog.is_alive() and code != 0
        watchdog.cancel()
        if timed_out:
            tail.append(f"(stopped after {fetch.timeout_minutes} minutes)")
        if code == 0:
            for ds in selected:
                yield MaterializeResult(asset_key=dataset_key(fetch, ds))
            return
        # A fetcher that reports each failed file: the datasets that worked still count
        # as fetched, so only the failed ones look stale. Unless nothing could run at
        # all (no FAILED lines, e.g. schedules failed first): then none count.
        if fetch.reports_failed_datasets and failed:
            for ds in selected:
                if ds not in failed:
                    yield MaterializeResult(asset_key=dataset_key(fetch, ds))
        raise Failure(
            description=f"{fetch.module} {' '.join(fetch.args)} exited {code}"
            + (f"; failed: {', '.join(sorted(failed))}" if failed else ""),
            metadata={"last lines": "\n".join(tail)},
        )

    return _fetch


def _schedule_selection(fetch: Fetch, schedule: Schedule) -> list[AssetKey]:
    return [dataset_key(fetch, ds) for ds in (schedule.datasets or fetch.datasets)]


fetch_assets = [build_fetch_asset(f) for f in FETCHES]

fetch_schedules = [
    ScheduleDefinition(
        name=s.name,
        job=define_asset_job(f"{s.name}_job", selection=_schedule_selection(f, s)),
        cron_schedule=s.cron,
        execution_timezone="UTC",
        # On from the start, at the timer's own times: both may run once while the timer
        # is retired, which is safe (unchanged files are skipped).
        default_status=DefaultScheduleStatus.RUNNING,
        description=(f"Replaces {s.replaces_timer}. " if s.replaces_timer else "") + s.description,
    )
    for f in FETCHES
    for s in f.schedules
]
