"""Failure and stale-data alerts (issue #27, decision 0010).

- alert_on_failure: any failed run, of any job, sends one alert (after its retries).
- check_freshness: daily at 18:30 UTC, one step per schedule, which fails when that
  schedule's data is older than its stale_after_hours. This catches what never failed: a
  schedule switched off, a run that never started. The failed steps name what is stale,
  and the failed run sends the alert. It repeats daily until fixed.

Neither can speak up if Dagster's daemon or the whole server is down.
"""

import time

from dagster import (
    DagsterEventType,
    DagsterRunStatus,
    DefaultScheduleStatus,
    DefaultSensorStatus,
    Failure,
    OpExecutionContext,
    RunFailureSensorContext,
    RunsFilter,
    ScheduleDefinition,
    in_process_executor,
    job,
    op,
    run_failure_sensor,
)

from orchestrate import alerts
from orchestrate.fetch_jobs import FETCHES, Fetch, Schedule, is_stale
from orchestrate.fetchers import dataset_key

# Daily jobs that aren't fetches: stale without a successful run in this many hours.
DAILY_JOBS = {"dbt_nightly": "dbt_nightly_job", "backup_nightly": "backup_nightly_job"}
DAILY_STALE_AFTER_HOURS = 25


@run_failure_sensor(
    default_status=DefaultSensorStatus.RUNNING,
    minimum_interval_seconds=60,
    description="Sends an ntfy alert to your phone for every failed run.",
)
def alert_on_failure(context: RunFailureSensorContext):
    events = context.instance.all_logs(context.dagster_run.run_id, of_type=DagsterEventType.STEP_FAILURE)
    steps = [e.dagster_event.step_key for e in events if e.dagster_event and e.dagster_event.step_key]
    alerts.send(alerts.failure_message(context.dagster_run.job_name, steps))


def build_fetch_check(fetch: Fetch, schedule: Schedule):
    @op(name=f"{schedule.name}_is_fresh")
    def _check(context: OpExecutionContext):
        now, stale = time.time(), []
        for ds in schedule.datasets or fetch.datasets:
            event = context.instance.get_latest_materialization_event(dataset_key(fetch, ds))
            if is_stale(event.timestamp if event else None, now, schedule.stale_after_hours):
                stale.append(ds)
        if stale:
            raise Failure(f"not fetched in the last {schedule.stale_after_hours} hours: {', '.join(stale)}")

    return _check


def build_job_check(name: str, job_name: str):
    @op(name=f"{name}_is_fresh")
    def _check(context: OpExecutionContext):
        records = context.instance.get_run_records(
            RunsFilter(job_name=job_name, statuses=[DagsterRunStatus.SUCCESS]), limit=1)
        if is_stale(records[0].end_time if records else None, time.time(), DAILY_STALE_AFTER_HOURS):
            raise Failure(f"no successful {job_name} in the last {DAILY_STALE_AFTER_HOURS} hours")

    return _check


fetch_checks = [build_fetch_check(f, s) for f in FETCHES for s in f.schedules]
job_checks = [build_job_check(name, job_name) for name, job_name in DAILY_JOBS.items()]


@job(executor_def=in_process_executor,
     description="One step per schedule; a step fails when that schedule's data is stale.")
def check_freshness():
    for check in [*fetch_checks, *job_checks]:
        check()


# 18:30 UTC: after the day's last daily fetch (Sleeper, 17:00) and its retries.
freshness_daily = ScheduleDefinition(
    name="freshness_daily",
    job=check_freshness,
    cron_schedule="30 18 * * *",
    execution_timezone="UTC",
    default_status=DefaultScheduleStatus.RUNNING,
    description="Daily 18:30 UTC: fails, and so alerts, if any schedule's data is stale.",
)
