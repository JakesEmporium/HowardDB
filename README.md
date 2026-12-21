# HowardDB

A personal database: one place that collects, keeps and transforms data for
every interest. **Fantasy football (NFL) is the first portion being built**; NBA,
Premier League, weather, Bluesky and more follow, each as its own domain.
A hobby project for learning data engineering end to end. See
`decisions/0006-howarddb-personal-data-platform.md` for the scope.

Runs on a MINISFORUM UM790 Pro (Debian 13) since 2026-12-19, replacing the Raspberry Pi 4 it
started on (`notes/pi-setup.md`).

## How the data is laid out

- **Raw files (bronze source):** `/srv/data/raw/domain=<domain>/source=<source>/dataset=<dataset>/...`,
  exactly as fetched, with every fetch recorded in `/srv/data/raw/_fetch_log.jsonl`.
- **Database:** one DuckDB file, `/srv/data/db/howarddb.duckdb`, built by dbt (`dbt/`).
  Schemas are `<layer>_<domain>`: `bronze_nfl`, `silver_nfl`, `gold_nfl`, later
  `bronze_weather` and so on, set by the folder a model sits in. `silver_identity` holds
  HowardDB's own keys for people (and later orgs and accounts), shared by every domain
  (decision 0013).
- **Domains:** `nfl` and `weather` now; `nba` in bronze (ESPN, Sleeper and sportsdataverse,
  decision 0014); `epl` and `bluesky` planned (`bluesky` replaced `social`, decision 0009). Weather is
  keyed by place and time, not by game, so any domain can use it. Each domain is
  cleaned in its own silver, and domains meet in gold (decision 0008).
- Projects that only *use* the data (analyses, R charts, Power BI) may live in their
  own repos and read the shared silver and gold.
- **Public website:** Quarto pages in `site/`, rebuilt nightly from public extracts and
  served by Tailscale Funnel (decision 0011). Only public sources, never league data.

## Start here: the build plan and map

**[`guides/howarddb-map.html`](guides/howarddb-map.html)** is the up-to-date picture.
It shows the vision and what's working, being built and coming later, then three
ways to explore the same system: a clickable system map, a story, and the build
phases by domain. A History tab keeps the milestones; the reasons live in `decisions/`.

To open it: on GitHub, open the file, click **Download raw file**, then open the
downloaded file in any browser. GitHub shows HTML as code, not as a page. It's one
self-contained file, so no login is needed.

It is also kept as a Claude artifact: https://claude.ai/artifact/N9SyZwq5NNzFE47ZJPShU5

## Placeholders in the docs

The notes and guides use placeholders instead of real machine details:

| Placeholder | Means |
|---|---|
| `PI_HOST` | the server's hostname (`PI_HOST.local` on the home network) |
| `PI_IP` | the server's home-network IP address |
| `ADMIN_USER` | your login user on the server (has sudo) |
| `PIPELINE_USER` | the system user the pipeline runs as (no login, no sudo); its home is `/var/lib/PIPELINE_USER/` |

Swap in your own values when you run a command. Sleeper league IDs live only in
`config/leagues.yml`, which git ignores; `config/leagues.example.yml` shows the format.

## No personal data, enforced

Nothing personal is ever committed: real values (league IDs, hostnames, names) live
only in gitignored local files, each with a committed `*.example.*` file showing the
format. A gitleaks pre-commit hook and a `pii-scan` GitHub Actions check enforce it.
**[CONTRIBUTING.md](CONTRIBUTING.md)** has the rule and the one-time setup
(`pre-commit install`, plus your local `.gitleaks.local.toml`).

## How this folder works

```
ingest/        fetchers: download raw files, save safely, log every fetch
dbt/           dbt Core project: bronze/silver/gold models by domain
tools/         small helpers, e.g. bronze_overview.py, pii_scan.sh
setup.sh       turns a fresh Debian box into the server (notes/pi-setup.md explains it)
ops/dagster/   Dagster on the server: its services and install.sh (decision 0010)
orchestrate/   Dagster code: fetchers and their schedules, dbt models (requirements-dagster.txt, own venv)
site/          the public website: Quarto pages + export.py, the list of what is public (decision 0011)
ops/site/      the site's nightly build and install.sh (requirements-site.txt, own venv)
tests/         python3 -m unittest -v
config/        settings the fetchers read (*.example.yml; the real leagues.yml and alerts.yml are local only)
guides/        explainers and diagrams for people: the build plan + map, SSH setup
notes/         ideas, in progress
  inbox.md       quick capture — dump anything here, sort later
  analytics/     worked-out thinking on signals and modeling (NFL so far)
  modeling/      star schema and backtest designs (NFL so far)
decisions/     the log of choices made, and why
```

**notes/inbox.md** is the important one. When an idea shows up, write it down there
immediately with a date and move on. Don't organize it in the moment — that friction
is what stops people capturing ideas at all. Sorting happens later, when you have
several and can see the shape.

**GitHub Issues** hold the to-do list: what's waiting on Jake's review and what's next,
one label each (story, improvement, documentation, bug, chore), shown on a project board.
`notes/open-items.md` points there.

**decisions/** is different: one file per real decision, numbered, never edited after
the fact. When you change your mind you write a new one and mark the old as superseded.
Six months from now the question you'll have is "why did I do it *that* way," and code
can't answer it.
