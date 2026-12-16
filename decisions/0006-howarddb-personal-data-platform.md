# 0006. HowardDB: a general personal database, with fantasy football as its first portion

Date: 2026-12-14
Status: Accepted

## Context

The repo started as a fantasy football pipeline (its GitHub name is still
`fantasy-pipeline`), and early notes and names reflect that: `fantasy_pipeline`,
`fantasy.duckdb`, a `sport=` top folder in bronze. But everything this setup collects
serves my wider interests: NBA and Premier League as fan projects, weather for its
own sake and other uses, social media sentiment, and non-sports analytics later. Weather
in particular is not tied to a sport or a game.

## Decision

The repo is **HowardDB**, my personal database. Fantasy football (NFL) is the first
portion built, not the scope.

- **One repo holds the whole platform:** ingestion and dbt for every domain. Projects
  that only use the data may live in their own repos and read shared silver and gold.
- **Raw files are organised by domain:** `raw/domain=<domain>/source=.../dataset=...`
  (`nfl`, `nba`, `epl`, `weather`, `social`), replacing `sport=` from the 2026-12-13
  bronze decisions in `notes/bronze-inventory.md` and `notes/ingest-common-spec.md`.
- **One DuckDB file, `/srv/data/db/howarddb.duckdb`,** with schemas named
  `<layer>_<domain>` (`bronze_nfl`, `silver_weather`...), set by model folder. Schemas
  can move to separate DuckDB files later with `ATTACH` and `+database:` if ever needed.
  (Briefly `main.duckdb`; dropped because DuckDB reserves the name `main`, which made
  every second `dbt build` fail.)
- **The dbt project is `howarddb`.**
- Weather is keyed by place and time, not by game; the NFL side joins it to games in
  silver.

## Consequences

- Domain-specific notes (`notes/football-data-sources.md`, `notes/modeling/`,
  `notes/analytics/`) describe the NFL portion; new domains get their own notes.
- Renaming the GitHub repo (for example to `howarddb`) is optional and safe: nothing in
  the code depends on the name, and GitHub redirects the old URL. Paths on the server
  (`/var/lib/PIPELINE_USER/fantasy-pipeline`) keep the old clone name until re-cloned.
- 0001 (read-only against fantasy platforms) still applies, to fantasy platforms
  specifically.
