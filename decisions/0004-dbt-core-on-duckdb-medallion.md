# 0004. dbt Core on DuckDB for transformation, in medallion layers

Date: 2026-12-12
Status: Accepted

## Context

Raw data lands as files under `/srv/data` and is loaded into DuckDB. Something has to turn
it into tested, documented tables: staging, the player crosswalk, history-tracked
injuries and depth charts, and the star schema.

A goal of this project is to learn the same shape of platform used at work: Microsoft
Fabric, with Python notebooks for ingestion, (likely) dbt for transforms, and Fabric for
orchestration. Fabric itself is not used here; the pattern and vocabulary are.

Options considered:

| Option | For | Against |
|---|---|---|
| dbt Core + dbt-duckdb | Tests, docs, lineage and SCD2 snapshots built in; same tool as at work; already the base of 0002 | Jinja and project structure take time to learn |
| SQLMesh | Smarter incremental runs, catches breaking changes | Smaller community; not what work uses |
| Plain SQL run by a Python script | Nothing new to learn | Tests, ordering, docs and history tracking rebuilt by hand |

## Decision

dbt Core (Apache 2.0) with the dbt-duckdb adapter, organised as medallion layers:

- **Bronze:** raw files exactly as fetched, exposed to dbt as `sources`, plus thin
  staging models that only rename and cast. No business logic.
- **Silver:** cleaned and conformed: deduplicated, the player crosswalk applied, dbt
  snapshots (SCD Type 2) for rosters, depth charts and injury reports.
- **Gold:** the star schema (dims and facts), the leak-free feature table, and
  MetricFlow metrics. What the dashboard and the models read.

dbt model folders are named `bronze/`, `silver/`, `gold/` to match the work vocabulary.

## How the pieces map to Fabric

| Fabric | Here |
|---|---|
| Lakehouse Files area (OneLake) | `/srv/data/raw/` |
| Lakehouse / Warehouse tables (Delta) | DuckDB file under `/srv/data` |
| Python / PySpark notebooks for ingestion | Python fetcher modules (notebooks on the desktop for exploration only) |
| dbt job on Fabric | dbt Core + dbt-duckdb |
| Data Factory pipelines and schedules | Dagster (0010; systemd timers until 2026-12-19) |
| Power BI semantic model | MetricFlow metrics |
| Power BI reports | Evidence.dev (or Streamlit) |
| Purview | dbt docs now, OpenMetadata later (0002) |
| Data Activator alerts | ntfy |
| Git integration / deployment pipelines | GitHub repo, pull on the Pi |

## Consequences

- Committing to dbt **Core**, not dbt Cloud or the newer dbt engine, which are licensed
  differently (same point as 0002).
- Ingestion stays plain Python scripts, not notebooks, so it can run unattended under a
  timer. Notebooks are for exploration, which mirrors the habit of moving notebook code
  into scheduled jobs once it works.
- DuckDB runs SQL on one machine where Fabric runs Spark across many; the layering, tests
  and orchestration skills transfer, Spark tuning does not.
