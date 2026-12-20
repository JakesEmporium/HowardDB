"""Which fetcher runs when, and which raw datasets it writes: the table Dagster builds
its fetch assets and schedules from (orchestrate/fetchers.py).

Plain Python, no Dagster import, so tests/test_orchestrate.py can check it against the
fetchers and the dbt sources with the pipeline venv's unittest.

Each entry replaces one systemd timer from ops/systemd/ (issue #35). Its datasets become
the asset keys dagster-dbt already gives the dbt sources, [dbt source, table], so the
graph runs from the download through bronze to silver.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Fetch:
    name: str                    # asset, job and schedule names are built from it
    module: str                  # run as: <pipeline venv>/bin/python -m <module> <args>
    args: tuple[str, ...]
    domain: str                  # raw/domain=<domain>/: the asset group is raw_<domain>
    dbt_source: str              # the dbt source the datasets are tables of
    datasets: tuple[str, ...]    # the tables (dataset= folders) one run writes
    cron: str                    # UTC, the same times as the timer it replaces
    replaces_timer: str          # the systemd timer to turn off once Dagster runs it
    description: str


FETCHES: tuple[Fetch, ...] = (
    Fetch(
        name="wikidata",
        module="ingest.wikidata", args=("fetch",),
        domain="reference", dbt_source="wikidata",
        datasets=("entities", "properties", "linked_labels"),
        cron="0 4 1 * *",
        replaces_timer="howarddb-wikidata.timer",
        description="Wikidata records for every place in the places seed, the properties they use, and linked labels. Monthly, the 1st at 04:00 UTC.",
    ),
    Fetch(
        name="open_meteo_dictionary",
        module="ingest.open_meteo", args=("dictionary",),
        domain="weather", dbt_source="open_meteo",
        datasets=("dictionary",),
        cron="0 5 * * 1",
        replaces_timer="howarddb-open-meteo-dictionary.timer",
        description="What each Open-Meteo variable means, from the tables on its docs page. Weekly, Mondays 05:00 UTC.",
    ),
    Fetch(
        name="nflverse_dictionaries",
        module="ingest.nflverse_dictionaries", args=("fetch",),
        domain="nfl", dbt_source="nflverse",
        datasets=("dictionaries",),
        cron="0 4 2 * *",
        replaces_timer="howarddb-nflverse-dictionaries.timer",
        description="The nflverse data dictionaries (what each column means), saved only when one changes. Monthly, the 2nd at 04:00 UTC.",
    ),
)
