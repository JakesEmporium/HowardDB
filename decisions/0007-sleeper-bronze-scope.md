# 0007. Sleeper bronze: keep all the data Sleeper serves

Date: 2026-12-15
Status: Accepted

## Context

Sleeper gives league, roster, matchup, transaction, draft, player and projection data. Some
of it changes all season, and some of it can't be re-collected later. I asked for a
general rule: get all of the data available, even with no use for it yet, unless it is
expensive to keep.

## Decision

- **Everything Sleeper serves is kept**, from the first season each endpoint has real data,
  unless storage or request cost is real. Cuts are made explicitly and recorded here.
- **League history:** every past season of each of the 8 leagues in `config/leagues.yml`,
  found by following `previous_league_id` from the API.
- **Every league file is a snapshot** (`fetched_at=` folder), so each dataset has one
  layout across all seasons. Store-on-change means a past season that never changes is
  saved once.
- **Projections** (undocumented `api.sleeper.com` endpoint): from **2018**. Earlier seasons
  return placeholder rows (`date: null`, every ADP 1000), checked 2026-12-15. Decided
  2026-12-15 after my earlier answer of "2024 onward"; this follows the keep-all rule.
- **Trending adds and drops:** daily snapshot, 24-hour window.
- **Players:** snapshot, saved only when its content changes (14.7 MB per copy, so this is
  the largest file to watch; a daily change would be about 5 GB a year).
- **State:** saved every run, so the time of each fetch is always on record.
- **Refresh:** the current week and the week before (last week's points still move),
  plus the current season's league data and players and trending.

## Consequences

- The fetcher is `ingest/sleeper.py`; the dbt sources are `dbt/models/bronze/nfl/_sources_sleeper.yml`.
- Bronze models for each table wait for a first real fetch, so their columns can be
  checked. Bronze views stay the default, per the rule in `dbt/dbt_project.yml`.
- The preseason is not fetched. League matchups stop at week 18, Sleeper's last.
- **Amended 2026-12-19 (issue #25):** NFL playoff projections are fetched too, from week 18
  on. Sleeper numbers playoff weeks 1 to 4 (`season_type=post`), so they are saved as
  `projections_post.json` beside the regular season's `projections.json`, and `season_type`
  tells the rows apart. The 2024 and 2025 playoffs return only placeholder rows, so they
  aren't backfilled, and Sleeper may never publish real ones.
- Offseason pausing is still open, as in 0005 and `notes/ingest-common-spec.md`.
