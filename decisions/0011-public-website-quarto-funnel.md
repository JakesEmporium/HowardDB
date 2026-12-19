# 0011. A public website: Quarto pages built nightly, served by Tailscale Funnel

Date: 2026-12-19
Status: Proposed (to be accepted in the PR that adds it)

## Context

Jake wants to share dashboards from HowardDB on a public website, free, hosted on the
server. The earlier plan for showing data was Power BI Desktop on the laptop (decision
0005), but publishing Power BI reports to the web needs a paid licence, so it can't do
this. Jake's background is statistics and R, and the plan already had R (ggplot2) for
published charts. Two other ideas the site should serve later: a blog or course about
building the platform, and a public portfolio.

Options looked at, all free and all able to run on the server:

- **Quarto** (Posit, the RStudio company): pages in Markdown with R or Python code, rendered
  to a static website; has a dashboard layout and blog listings. Actively released (1.9 in
  March 2026).
- **Evidence**: SQL plus Markdown, polished charts and filters out of the box, static site.
  Node.js, no R. The open-source framework's last release was February 2026, while the
  company works on a paid hosted product, so its future is unclear.
- **Streamlit**: interactive Python apps. A live server process faces the internet and
  reads the database while running: more to secure, more to keep up.

## Decision

- **Quarto, static pages.** The site is plain files. Nothing that runs code or holds data
  is reachable from the internet: no database, no app server, no Dagster.
- **`site/` in this repo** holds the pages. `site/export.py` is the one place that decides
  what is public: each extract is a named SQL query saved as a small parquet file. Pages
  read only those files, never the database. Public sources only (nflverse, Open-Meteo,
  Wikidata...); never Sleeper league data, league names, members or machine details.
- **Python first, R later.** The first page uses Python (plotly) because the server already
  runs Python and DuckDB. Quarto pages can use R as well; adding R to the server is its own
  step when the first R page arrives.
- **Its own venv**, `/var/lib/PIPELINE_USER/site-venv`, from `requirements-site.txt`
  (Jupyter is kept away from dbt's pins, as Dagster is in 0010). Quarto itself comes from
  PyPI (`quarto-cli`), so it is pinned like any other package and needs no `.deb`.
- **Built nightly** by `howarddb-site.timer` (11:00 UTC, after the nflverse refresh) running
  `ops/site/build.sh`: export, render, then two renames swap the new files into
  `/srv/data/site/www`. A failed build leaves yesterday's site up. The export opens DuckDB
  read-only and waits while dbt holds the lock. It moves into Dagster with the other
  schedules (issue #35).
- **Served by Tailscale Funnel** on port 443: `tailscale funnel` serves the `www` folder
  itself, with HTTPS, at the server's `ts.net` name. No router changes, no ports open on
  the home network, no web server to run. Funnel is free on the Personal plan.
- **Dagster moves to port 8443**, still tailnet only (`tailscale serve`), because Funnel
  takes 443 for the site. Funnel is set per port, so 8443 stays private.
- **Own domain: not now.** Possible later for the cost of a domain (about $10 a year) with
  a Cloudflare Tunnel or by pointing it at the same files; Jake's call.

## Consequences

- The public address is the server's `ts.net` name, which shows the machine name and the
  tailnet name. Fine to share, but it never goes in this repo (CLAUDE.md).
- A third venv on the server (Quarto with Jupyter, about 400 MB).
- Pages are only as fresh as the last build: once a day, shown on each page as "Data as of".
- Interactive filters on a static page need plotly or Observable JS in the page; anything
  that needs a live query (what-if simulations) would be a separate, later choice.
- Funnel's bandwidth is fine for a hobby site but not unlimited; a traffic spike would be
  slow, not costly.
