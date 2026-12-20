"""The fetchers as Dagster assets, each with a schedule (issue #35, decision 0010).

Dagster runs exactly what the systemd timer ran: `<pipeline venv>/bin/python -m
ingest.<source> <mode>`, from the repo, as the pipeline user (the daemon's service sets
the user, umask and PIPELINE_DATA_ROOT). The fetchers stay plain Python modules
(decision 0004) and know nothing about Dagster.

One run of a fetcher materializes every dataset it writes. Those datasets are the dbt
sources' asset keys, so each bronze model shows its download upstream.
"""

import os
import subprocess
import sys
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

from orchestrate.fetch_jobs import FETCHES, Fetch

REPO = Path(__file__).resolve().parent.parent
PIPELINE_VENV = Path(os.environ.get("HOWARDDB_VENV", REPO / ".venv"))

# A failed fetch is retried twice, 5 minutes apart: most failures are a site having a
# bad minute. The fetchers skip files that haven't changed, so a retry costs little.
RETRY = RetryPolicy(max_retries=2, delay=300)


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
        )
        for ds in fetch.datasets
    ]

    @multi_asset(name=f"fetch_{fetch.name}", specs=specs, retry_policy=RETRY)
    def _fetch(context: AssetExecutionContext):
        cmd = [str(PIPELINE_VENV / "bin" / "python"), "-m", fetch.module, *fetch.args]
        context.log.info("running: " + " ".join(cmd[1:]))
        proc = subprocess.Popen(
            cmd, cwd=REPO, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        )
        tail: list[str] = []
        assert proc.stdout is not None
        for line in proc.stdout:
            line = line.rstrip()
            print(line, file=sys.stdout, flush=True)  # the run's stdout log in the UI
            tail = (tail + [line])[-20:]
        code = proc.wait()
        if code != 0:
            raise Failure(
                description=f"{fetch.module} {' '.join(fetch.args)} exited {code}",
                metadata={"last lines": "\n".join(tail)},
            )
        for spec in specs:
            yield MaterializeResult(asset_key=spec.key)

    return _fetch


fetch_assets = [build_fetch_asset(f) for f in FETCHES]

fetch_schedules = [
    ScheduleDefinition(
        name=f"{f.name}_schedule",
        job=define_asset_job(
            f"fetch_{f.name}_job",
            selection=[dataset_key(f, ds) for ds in f.datasets],
        ),
        cron_schedule=f.cron,
        execution_timezone="UTC",
        # On from the start, at the timer's own times: both may run once while the timer
        # is retired, which is safe (unchanged files are skipped).
        default_status=DefaultScheduleStatus.RUNNING,
        description=f"Replaces {f.replaces_timer}. {f.description}",
    )
    for f in FETCHES
]
