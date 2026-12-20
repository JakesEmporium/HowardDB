# Bronze layer inventory and gap check (planning, 2026-12-13)

Bronze is the raw files exactly as fetched (decision 0004), stored under `/srv/data/raw/`
(decision 0003). Path pattern:

```
raw/domain=<domain>/source=<source>/dataset=<dataset>/[league=<league_id>/][season=<yyyy>/][week=<ww>/][fetched_at=<yyyymmddThhmmssZ>/]<file>
```

Decided 2026-12-13: **partitions match what one request returns**, so `season=` and
`week=` appear only where they're true. An nflverse per-season file (e.g. pbp) is
`season=2026/[fetched_at=…/]`, but schedules, published as one all-seasons file, has no `season=`; Sleeper `players/nfl` is just `fetched_at=…/`. Bronze keeps
each source's own grain; conforming grains is silver's job. The one rule: every file in a
dataset has the same partition keys at the same depth, so one glob reads it. Non-snapshot
season files are overwritten on refresh (idempotent).

Decided 2026-12-13: **`sport=` is the top level** (`sport=nfl` now; NBA and Premier
League later), so other sports sit beside NFL without renaming anything.
**Changed 2026-12-14: the top level is `domain=`**, not `sport=`, so non-sport
subjects get their own folder too: `domain=nfl`, `nba`, `epl`, `weather`, `social`.
**Changed 2026-12-19 (decision 0009): `social` became `bluesky`**, organized by topic at
the `source=` level (`source=nba_feed` first).
Weather is keyed by place and time, not by game, so other projects can use it; silver
joins it to games. `fetched_at` in
paths is compact UTC (`20261213T183000Z`), not full ISO; see `ingest-common-spec.md`.

`league=` (a Sleeper league ID) sits between `dataset=` and `season=` for per-league
Sleeper data, so all of one league's files sit together. `week=` is zero-padded
(`week=03`) so folders sort in order. The order is fixed in `ingest/common.py:raw_path`.

`fetched_at` is required for anything that changes during the week (injuries, depth
charts, projections, odds, forecasts), so every version survives.

## Sources

| Source | Datasets | Load pattern | Status |
|---|---|---|---|
| nflverse (parquet) | schedules, pbp, player_stats, players, snap_counts, depth_charts, rosters_weekly, nextgen_stats, participation, ftn_charting, ff_opportunity, pfr_advstats, contracts/draft_picks/combine/trades, officials, qbr_weekly/qbr_season (ESPN) | Backfill once, then refresh the current season weekly (Tue) | Decided 2026-12-13: backfill **2012 onward** (when snap counts start); schedules from 1999 since they're tiny. Decided 2026-12-13: **schedules is one file for all seasons** (`games.parquet`), saved with no `season=` folder; season is a column. **player_stats: weekly file only** (`stats_player_week_<season>`); season totals are built in dbt, split by `season_type` (REG/POST) **snap_counts: the `_new` files only** (`snap_counts_new_<season>`, 2012–2026), saved as `dataset=snap_counts`. *Why:* checked 2025: same rows (26,618 vs 26,613), weeks, positions and seasons as the old file, plus `gsis_id` on every row (0 missing), so no crosswalk join from `pfr_player_id`. *If it causes problems* (nflverse drops or renames `_new`, numbers disagree, `gsis_id` goes missing): the old `snap_counts_<season>` files are still published with the same columns minus `gsis_id`/`snap_id`; switch the URL in the fetcher's dataset table, re-fetch, and map players via `ff_playerids` on `pfr_player_id` in silver. **Added 2026-12-15: `officials` and ESPN QBR (weekly + season)**, the only nflverse releases with data found nowhere else. Skipped on purpose: `rosters` (rollup of weekly), `player_stats` (deprecated Aug 2025), `players_components`, `misc`, `test`, and season/reg/post rollups inside releases we use (silver rebuilds them) **Dataset table lives in the nflverse fetcher module** (decided 2026-12-13): bronze name, nflverse file-name pattern (`{season}` placeholder), per-season vs single file, first season. It describes how nflverse publishes, so it changes only when nflverse renames files or we add a dataset, not each season **Current season = the latest season in `schedules` with at least one game played** (decided 2026-12-13). Stays inside nflverse (no dependency on Sleeper). Schedules is fetched first; if it fails, the run stops. Counting only played games avoids asking for next season's files between the May schedule release and kickoff. **Pause the weekly refresh in the offseason** (decided 2026-12-13; implement when timers are built). Still open then: how offseason is defined (e.g. from the schedules dates) **Source modules may use DuckDB** (decided 2026-12-13; it is already in the Pi venv, pinned >=2,<3): reading parquet (current season from schedules, row counts for the fetch log) needs it. `ingest/common.py` stays standard library only. Cost: source modules are tested on the Pi, not the desktop. **Bronze models built 2026-12-17** (`dbt/models/bronze/nfl/brz_nflverse__*`, one per dataset, all views), written from `tools/bronze_schema.py` run on the Pi |
| nflverse in-week snapshots | injuries, depth_charts | Daily Wed–Sat in season; keep every copy | Decided. nflverse keeps one row per team-week (`date_modified`), so our snapshots are the only intra-week history |
| nflverse dictionaries (nflreadr `.rda`, plus one CSV) | `dictionaries`: 23 data dictionaries, what each column means | Weekly; store-on-change, `fetched_at=` | Added 2026-12-15 (chose a queryable dictionary). Fetched by `ingest/nflverse_dictionaries.py`. Each `.rda` is kept byte for byte with a CSV copy beside it for DuckDB. The `.rda` files and not nflreadr's `data-raw/` CSVs because four key ones (player_stats, team_stats, nextgen_stats, ff_opportunity) have no CSV there and some CSVs are stale. ftn_charting exists only as a CSV. No dictionary: teams, pfr_advstats_rush/rec/def |
| ffverse / DynastyProcess | `ff_playerids` (crosswalk), `ff_rankings` | Crosswalk daily; rankings weekly | Decided. `ff_rankings(type = "all")` is a weekly FantasyPros consensus archive, so expert-ranking history exists. Check when in the week it's scraped before treating it as "before lock" |
| Sleeper (official API) | state/nfl, players/nfl, league, users, rosters, matchups, transactions, drafts, trending adds/drops | state every run; players daily, stored only on change; league data daily in season | Decided. All 8 of my 2026 leagues are in the local, untracked `config/leagues.yml` (one marked primary), verified from the Pi 2026-12-13. **Built 2026-12-15** (`ingest/sleeper.py`, decision 0007): every league's past seasons via `previous_league_id` (back to 2022), and every league file is a `fetched_at=` snapshot so all seasons share one layout. Bronze models in `dbt/models/bronze/nfl/brz_sleeper__*` |
| Sleeper (undocumented) | projections by season/week | Backfill + daily snapshots Tue–Sun | Decided 2026-12-13: backfill once + daily snapshots. Keep the fetcher isolated; the endpoint is undocumented. **Built 2026-12-15:** from 2018 (earlier seasons return placeholder rows); bronze model is a table (1.5M rows, 109 s as a view on the Pi). **Timer added 2026-12-18:** `howarddb-sleeper`, daily 17:00 UTC (every day, so Monday night's week is caught too); nflverse snapshots, crosswalk, weekly refresh and dictionaries got timers in the same PR. **Dagster runs them all since 2026-12-20** (`orchestrate/fetch_jobs.py`) |
| The Odds API | spreads, totals (US books) | Snapshots (schedule drafted below) | **Stretch goal, not in bronze v1** (decided 2026-12-13: fantasy first). Betting lines in v1 come only from the near-kickoff `spread_line`/`total_line` in nflverse `schedules`, for all seasons. Known limitation: backtests see slightly sharper lines than a Sunday-morning decision would, and intra-week line movement isn't captured until this starts |
| Open-Meteo | previous runs (backfill), forecast (snapshot), observed | Forecast 4x a day for every current place (**built 2026-12-17**, `ingest/open_meteo.py`, ~4 MB a snapshot, ~6 GB a year), plus `dictionary` (the docs page and its tables: what each variable means, weekly); backfill 2024 on and observed weather to come | Decided 2026-12-13: forecast features exist from 2024 on only; earlier seasons get null weather-forecast features (never actuals as a stand-in) |
| Wikidata (`domain=reference`) | `entities` (full record of every place in the places seed), `properties` (what each field means), `linked_labels` (names of linked items) | Monthly; store-on-change, `fetched_at=` | **Built 2026-12-17** (`ingest/wikidata.py`). Keep-all: the whole record is bronze, silver picks fields. CC0. Places are mapped by hand in `dbt/seeds/silver/reference/places.csv`; the fetcher never searches |
| Reference seeds (git) | `places.csv` (venue master: kind, wikidata_id, roof_type) and `nfl_stadium_places.csv` (built 2026-12-17); team home stadium by season, crosswalk overrides | Hand-built CSVs, reviewed like code | Places built; rest decided. Elevation and time zone come from Open-Meteo (weather plan decision 4), coordinates from Wikidata |

## Decided while closing gaps

- **Stadium reference data:** a hand-built `seeds/stadiums.csv`, keyed by nflverse
  `stadium_id`, about 35 rows including international venues. Teams that moved (Rams,
  Chargers, Raiders, plus temporary venues) get a home stadium **per season** in
  `seeds/team_home_stadium.csv`. A dbt test fails if any game's `stadium_id` is missing
  from the seed.
- **Player ID crosswalk:** `gsis_id` is the master player key. `ff_playerids` maps Sleeper,
  ESPN, Yahoo and PFR IDs; `seeds/player_id_overrides.csv` fixes misses (rookies,
  call-ups, team defenses, name collisions). A dbt test fails the build if any player on a
  league roster doesn't map.
- **Fetch log:** every fetch appends a row (source, dataset, URL, `fetched_at`, HTTP
  status, bytes, sha256, row count). It's bronze's audit trail and the input to freshness
  checks. Decided 2026-12-13: an **append-only JSONL file** under `/srv/data/raw/`, read
  by dbt as a source. DuckDB allows one writing process at a time on any hardware, so a
  fetcher logging into it could collide with a dbt run. Revisit if an orchestrator ever
  runs everything in sequence, or if a server database (e.g. Postgres) is added later.
- **Store on change:** large daily pulls (Sleeper's players file) are saved only when the
  sha256 changes, which protects the 64GB card.
- **Secrets:** the Odds API key goes in `.env` on the Pi, readable only by the pipeline
  user and never committed (`.gitignore` already excludes `.env`).
- **Pipeline user (decided 2026-12-13):** fetchers, dbt and timers run as a dedicated
  system user, `PIPELINE_USER`, with no login shell and no sudo. It owns `/srv/data`, its
  venv, the repo checkout and `.env`. A bug or a compromised dependency can then reach
  only pipeline files, not `ADMIN_USER`'s SSH keys or sudo. Created by the repo's `setup.sh` so
  the mini PC migration repeats it.
- **Repo on the Pi (decided 2026-12-13):** `PIPELINE_USER` pulls with a read-only GitHub
  deploy key (no passphrase, so timers can pull; scoped to this one repo). Its home,
  `/var/lib/PIPELINE_USER/`, holds the repo, its venv and the key, apart from `/srv/data`
  so data backups stay pure data. `/srv/data` is owned by `PIPELINE_USER`, group-readable;
  `ADMIN_USER` is in the `PIPELINE_USER` group (reads, never writes). Manual runs use
  `sudo -u PIPELINE_USER …`. Written by hand first, then captured in `setup.sh`.
- **umask 027 for everything the pipeline writes (decided 2026-12-13):** the Pi's default
  umask is `0002`, and `sudo -u` carries the caller's umask over, so files came out
  group-writable (it broke SSH: `.ssh/config` was 664). Group-writable pipeline files would
  let `ADMIN_USER` edit data and code without sudo, breaking the one-writer rule. So: systemd
  units set `UMask=0027`; fetchers call `os.umask(0o027)` at startup so manual runs match
  timer runs; manual setup commands run as `sudo -u PIPELINE_USER sh -c 'umask 027 && …'`.
  Result: files `640`, directories `750` (group reads, others nothing).
- **Desktop copy (decided 2026-12-13):** pulled by hand when needed, not nightly
  (amends 0005). The Pi collects on its own schedule regardless.
- **Backup (decided 2026-12-13):** accept the risk for now; I refresh the desktop copy
  before every work session. Worst case = data collected since the last refresh. Only the
  snapshots are irreplaceable (Sleeper projections, odds, intra-week injuries and depth
  charts, weather forecasts) plus the fetch log; nflverse and league history re-download,
  and DuckDB/silver/gold rebuild from raw via dbt, so backups never need the database.
  - When ntfy arrives: nudge if the desktop hasn't pulled in ~7 days.
  - **Since 2026-12-20:** all of `raw/` is copied nightly to the USB drive (decision 0012).
  - **Planned upgrade, put off (issue #29):** a timer pushes the snapshot folders + fetch log to Google Drive
    with `rclone` (`drive.file` scope, so it sees only files it created). Backup only;
    the desktop still pulls from the Pi.
  - **Later option:** Drive as the hub (Pi → Drive → desktop, like OneLake). Watch for
    Drive's slow per-file handling of many small snapshot files (bundle per day if so).
- **Out of bronze v1:** charter flight tracking (stretch idea in the inbox); Odds API
  snapshots (stretch).
- **Odds API notes for when it starts** (checked 2026-12-13): free tier 500 credits/month,
  no historical odds; $30/month buys 20,000. Cost per call = markets x regions, independent
  of game count; calls returning no games and the sports/events endpoints are free. Spreads
  + totals, one region = 2 credits, so ~250 calls/month. Draft schedule: every 6h Tue-Sat,
  hourly Sun 8am-8pm ET, 1h before TNF/MNF = ~300 credits/month. Log the
  `x-requests-remaining` header in the fetch log. Open then: decision-time lines only vs.
  intra-week movement; `us` region vs. a hand-picked `bookmakers` list (up to 10 = 1 region).

## Still open

- Nothing for bronze planning. Note: Sleeper's API is reachable from the Pi but not from
  Claude's planning sandbox, so Sleeper checks run on the Pi.
