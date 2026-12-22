# 0014. NBA: three sources, ESPN's player ID as the anchor

Date: 2026-12-21
Status: Proposed (to be accepted in the PR that adds it)

## Context

Jake wants NBA players in silver, on the person registry of decision 0013, so that
social media (the Bluesky `nba_feed`, decision 0009) and stats can attach to them. He
also plays NBA fantasy on Sleeper, where injuries decide most weeks. HowardDB has no NBA
data yet: `ingest/sleeper.py` is NFL only, and the Bluesky feed project reads ESPN's team
and roster API for its own rules but keeps no history.

Sources looked at on 2026-12-21 (what each offers, checked on the web where it could be;
the build server is where the real responses get checked):

| Source | Gives | Player ID | Verdict |
|---|---|---|---|
| ESPN public site API | teams, rosters with coaches, injuries (status, return date, fantasy status), daily scoreboard, later game summaries | ESPN athlete ID | **Now** |
| Sleeper (`/players/nba`, `/state/nba`, trending, leagues) | player directory with injury status, trending adds and drops, Jake's NBA league rosters and matchups | Sleeper player ID (maybe ESPN's too) | **Now** |
| sportsdataverse (hoopR data releases) | ESPN schedules, player and team box scores, play-by-play, 2002 on | ESPN athlete ID | **Now**: schedules and player box. Team box and play-by-play later |
| ESPN game summary | box score and plays for one game | ESPN athlete ID | Later |
| Wikidata | arenas, through the places seed (decision 0008) | `wikidata_id` | Later |
| Betting odds | ESPN's game odds (one book, free) or The Odds API (free tier, about 500 credits a month; past odds need a paid plan) | ESPN game ID / its own event ID | Later |
| NBA.com stats (the endpoints `nba_api` wraps) | the league's own tracking: hustle, speed and distance, defender distance, rim defense, shot charts, lineups, advanced box scores | NBA person ID | **Wave 2**, after `tools/nba_stats_probe.py` shows the server gets answers (it often refuses cloud servers) |
| pbpstats (Python package) | possessions, players on the floor and shot zones, worked out from NBA.com's play-by-play: on/off and garbage-time filters we build ourselves | NBA person ID | **Wave 2**, with NBA.com stats |
| balldontlie GOAT ($39.99 a month for NBA) | advanced, tracking, play-by-play, lineups, odds and player props in one API | its own ID | Fallback only if NBA.com refuses the server: most of it repackages NBA.com |
| Cleaning the Glass, BBall Index, CraftedNBA ($3-5 a month) | website tools and ratings; no data export mentioned | none | No: what they show is either rebuildable from play-by-play or can't flow into HowardDB |
| Basketball Reference | season and career tables | its own slug | **No**: its terms forbid tools built on scraped data and any AI use |

## Decision

Agreed on 2026-12-21:

- **`domain=nba`.** Three sources go in first: `espn`, `sleeper` and `sportsdataverse`.
  Raw files: `raw/domain=nba/source=<source>/dataset=<name>/`. Bronze models
  `brz_espn__*`, `brz_sleeper_nba__*`, `brz_sportsdataverse__*`, in schema `bronze_nba`.
- **ESPN's athlete ID anchors NBA people** in the person registry (when silver comes):
  ESPN rosters list every current player and coach, and the sportsdataverse box scores
  carry the same IDs back to 2002. Sleeper IDs join through the cross-reference.
- **One Sleeper fetcher, sport as a setting** (`--sport nfl|nba`, default `nfl`). Each
  league in `config/leagues.yml` says its sport (default `nfl`). NFL paths and behaviour
  don't change. Sleeper NBA bronze is its own dbt source (`sleeper_nba`), so NFL and NBA
  bronze never mix and NFL models stay as they are.
- **Sleeper NBA projections and stats, after a probe.** The endpoints aren't documented
  for the NBA, so a `probe` mode tried them first. On the server on 2026-12-22 both
  answered (week 10: 1,871 projected player-games; 456 player-games of results with
  quarter and half splits), so both are fetched daily as snapshots.
- **sportsdataverse files are kept as published, parquet only.** DuckDB can't read the
  R `.rds` copies, so if a season has no parquet file the fetch fails loudly and an issue
  says so, rather than converting files in the fetcher.
- **Silver waits for the ID check.** `tools/nba_id_coverage.sql` counts how well the
  three sources' IDs line up. The match rules for NBA people (part B) are written after
  Jake has seen those counts, as decision 0013 did for the NFL.

## Consequences

- Part B (next): an org registry (NBA and its 30 teams, ESPN team ID as the anchor),
  NBA people on `person_key` with ESPN and Sleeper IDs in the cross-reference, and player
  and coach roles from the daily rosters. `person_key` 1 and 2 (reserved, decision 0013)
  get their NBA IDs through an override seed.
- Later wave, as issues: silver games and box scores, arenas through Wikidata, odds,
  play-by-play, NBA.com stats and pbpstats (Jake, 2026-12-22: free first, pay only for
  what can't be rebuilt), and tying the Bluesky `nba_feed` teams to `org_key`. NBA.com
  data brings a third player ID (NBA person ID) into the cross-reference.
- ESPN and the sportsdataverse releases are unofficial, free and unauthenticated: they can
  change shape without notice. Bronze keeps the original bytes, so a change shows up as a
  failed model, not as lost data.
