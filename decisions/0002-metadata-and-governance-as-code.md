# 0002. Metadata and governance as code, catalog as a view

Date: 2026-12-12
Status: Accepted (tool details still open, listed below)

## Context

I want a metadata catalog for the pipeline. In priority order:

1. **Data dictionary** for every table and column
2. **Lineage**, from the raw sources through to projections
3. **Data quality**, the next governance area I care about
4. A **personal glossary** of terms I define myself
5. A **tracker of KPI and metric definitions *and their calculations***. This one is a must.

I don't need data owners or stewardship roles: I own the entire system. Whatever I pick
has to be open source and has to be able to grow into further governance areas.

The full open-source catalogs (OpenMetadata, DataHub) need a database plus a search engine
(DataHub also needs Kafka). That's several GB of RAM, which the Pi 4 can't spare while
DuckDB is running queries.

## Decision

Two layers:

- **Layer 1: definitions live in Git, in dbt Core (Apache 2.0).** This is the single
  place metadata gets written: descriptions in the dbt YAML files, shared definitions
  in `{% docs %}` blocks, tests for quality, and KPIs defined in MetricFlow, so each
  metric's definition *is* its calculation and can't drift from it. `dbt docs` serves
  the dictionary and model-level lineage from the Pi.
- **Layer 2: OpenMetadata (Apache 2.0) on the desktop, in Docker**, added once two or
  three sources are loaded. It reads dbt's output files (`manifest.json`, `catalog.json`,
  `run_results.json`) and adds column-level lineage, quality dashboards over time, a
  glossary interface and a metrics view. It displays the definitions; it never owns them.

The plan page now has this as a parallel track, G1–G4, running from phase 05 onward.

## Consequences

- Documentation is part of the code: missing descriptions can fail the build
  (e.g. with `dbt-project-evaluator`), instead of relying on good intentions.
- A `known-as-of` meta key on columns and metrics connects the catalog to the
  no-leakage rule.
- Quality tests are tagged with DAMA dimensions (completeness, timeliness, validity,
  uniqueness, consistency) and their results are kept as history, not just
  pass or fail for today.
- Nothing written for layer 1 is wasted if layer 2 changes or gets dropped.
- Commits to dbt **Core** specifically. dbt Labs' newer engine and cloud product are
  licensed differently.

## Open questions

- **Where the glossary lives:** Markdown in this repo (version-controlled) or
  OpenMetadata (better editor, terms link to columns).
- **MetricFlow:** confirm its current license and DuckDB support before relying on it.
- **How cleanly OpenMetadata ingests MetricFlow metrics.** Untested. If it doesn't,
  the MetricFlow YAML stays the official version anyway.
- Whether OpenMetadata's direct DuckDB connection adds anything beyond the dbt files.
