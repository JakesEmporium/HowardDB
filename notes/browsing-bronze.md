# Browsing bronze (2026-12-14)

Bronze is plain files, so DuckDB can read it directly with no database, no dbt and no
loading step. Reading never changes anything; only the fetchers write.

## Quick overview

On the server, as `ADMIN_USER` (you're in the `PIPELINE_USER` group, so you can read but not write):

```
cd /var/lib/PIPELINE_USER/howarddb
/var/lib/PIPELINE_USER/venv/bin/python tools/bronze_overview.py
```

It prints every dataset with file count and size, then the fetch log per dataset: last
attempt, last save, and how many saves, unchanged skips and failures.

## Poking around interactively

Start Python with DuckDB: `/var/lib/PIPELINE_USER/venv/bin/python`, then:

```python
import duckdb
R = "/srv/data/raw/domain=nfl/source=nflverse"

# What columns does a dataset have, and what's in them?
duckdb.sql(f"describe from '{R}/dataset=schedules/*.parquet'").show(max_rows=100)
duckdb.sql(f"summarize from '{R}/dataset=schedules/*.parquet'").show(max_rows=100)

# Every season of a per-season dataset in one go: the folder names become columns
# (hive partitioning), so season= in the path is a column you can filter on.
duckdb.sql(f"""
    select season, count(*) as plays
    from read_parquet('{R}/dataset=pbp/*/*.parquet', hive_partitioning = true)
    group by all order by season
""").show()

# Snapshot datasets have one more folder level (fetched_at=), so one more /*
duckdb.sql(f"""
    select season, fetched_at, count(*) as rows
    from read_parquet('{R}/dataset=injuries/*/*/*.parquet', hive_partitioning = true)
    group by all order by fetched_at
""").show()

# The fetch log is JSON lines; DuckDB reads it as a table
duckdb.sql("from read_json('/srv/data/raw/_fetch_log.jsonl') order by fetched_at desc limit 20").show()
```

Tips:
- `describe` shows column names and types, and `summarize` adds min, max, null % and
  distinct counts per column. Together they're the fastest way to judge a dataset
  for silver.
- Add `limit 20` while exploring: play-by-play has around 370 columns and about 48k rows a
  season.
- The data dictionaries explain the columns. Since 2026-12-15 they're in bronze too (next
  section), or on the web at https://nflreadr.nflverse.com/articles/ (`dictionary_pbp.html`...).

## Looking up what a column means (2026-12-15)

`python3 -m ingest.nflverse_dictionaries fetch` saves nflverse's 23 dictionaries under
`dataset=dictionaries/` (run it weekly; it saves only what changed). Then:

```python
D = f"{R}/dataset=dictionaries/*/*.csv"
duckdb.sql(f"""
    select regexp_extract(filename, 'dictionary_(.*)\\.csv', 1) as dictionary, field, description
    from read_csv('{D}', all_varchar = true, union_by_name = true, filename = true)
    where field ilike '%epa%'
""").show(max_width=200)
```

Through dbt it is `bronze_nfl.brz_nflverse__dictionaries` (one row per field per saved
copy). A few dictionaries use other column names (ftn_charting has `field_name`,
roster_status has `status`); the model's comments list them. Not described by nflverse
anywhere: `teams` and `pfr_advstats_rush/rec/def` (listed for review in `notes/inbox.md`).

Sleeper has no published table, so its dictionary is hand-written:
`dbt/seeds/bronze/nfl/dictionary_sleeper.csv`, loaded by `dbt seed` into
`bronze_nfl.dictionary_sleeper`. Field names are Sleeper's JSON names; nested ones use a
dotted path (`stats.pts_ppr`). Projections rows say `described_by = inferred` because that
endpoint is undocumented. Fix or add a row by editing the CSV and running `dbt seed`.

**The one table to search** (2026-12-15) is `silver_nfl.slv_nfl__field_dictionary`: both
sources, latest definition only, one row per source, dataset and field.

```sql
select source, dataset, field, description
from silver_nfl.slv_nfl__field_dictionary
where field ilike '%target%' or description ilike '%target%';
```

**In dbt docs:** model columns point at doc blocks generated from the dictionaries, so
`dbt docs generate && dbt docs serve --host 0.0.0.0` on the Pi shows every column's meaning
(browse to the Pi on port 8080). After nflverse changes a dictionary, rerun
`python3 tools/dictionary_docs.py` and commit `dbt/models/bronze/nfl/_dictionary_docs.md`.

## On the desktop

The Linux desktop works on its own copy of the data (decision 0005), pulled by hand before
a work session, with the same dbt and DuckDB versions as the server (updated 2026-12-20).

**Once:** a `uv` environment in the repo, which git ignores:

```
cd howarddb    # your clone
uv venv
uv pip install -r requirements.txt jupyterlab
```

**Before a session:** pull the raw files. Only changes move after the first pull. The admin
user can read them through the pipeline group.

```
rsync -a --delete --exclude=/db/ --exclude=/dagster/ ADMIN_USER@PI_HOST:/srv/data/ ~/howarddb-data/
```

`db/` is left out because its views point at `/srv/data`, so a copied database wouldn't work
here. Build your own from the copied files instead (well under a minute on the server):

```
export PIPELINE_DATA_ROOT=~/howarddb-data
mkdir -p $PIPELINE_DATA_ROOT/db
(cd dbt && ../.venv/bin/dbt build)
.venv/bin/jupyter lab
```

Then, in a notebook:

```python
import os, duckdb
con = duckdb.connect(os.environ["PIPELINE_DATA_ROOT"] + "/db/howarddb.duckdb", read_only=True)
con.sql("from silver_nfl.slv_nfl__game_places limit 5").show()
```

`--delete` removes anything of yours in `~/howarddb-data/` outside `db/` and `dagster/`, so
keep notebooks and results somewhere else.

**Don't open the server's live `howarddb.duckdb` from the desktop:** not over a network file
system (decision 0005), and not over SSH either, since a reader blocks the scheduled
`dbt build`. Reading the server's raw files over SSH is fine.

## Through dbt (2026-12-14)

`dbt/` is the dbt Core v1 project. Every nflverse dataset is a dbt **source** read in
place (nothing is copied), plus the fetch log. Two thin bronze views exist so far,
`bronze_pipeline.brz_fetch_log` and `bronze_nfl.brz_nflverse__schedules`
(schema = layer + domain, from the folder the model sits in). The rest get written
once you've looked at each dataset.

On the server, once:

```
sudo -u PIPELINE_USER sh -c 'umask 027 && mkdir -p /srv/data/db'
```

Then, after each fetch:

```
sudo -u PIPELINE_USER sh -c 'cd /var/lib/PIPELINE_USER/howarddb/dbt && umask 027 && \
  /var/lib/PIPELINE_USER/venv/bin/dbt build'
```

Look at any source without writing a model (as `PIPELINE_USER`, from `dbt/`):

```
/var/lib/PIPELINE_USER/venv/bin/dbt show --inline "select * from {{ source('nflverse', 'snap_counts') }}" --limit 20
```

The built views live in `/srv/data/db/howarddb.duckdb`. To query them as `ADMIN_USER`,
open it read-only, and not while dbt is running (DuckDB allows only one writer, and a
reader blocks it):

```python
import duckdb
con = duckdb.connect("/srv/data/db/howarddb.duckdb", read_only=True)
con.sql("from bronze_pipeline.brz_fetch_log order by fetched_at desc limit 20").show()
```
