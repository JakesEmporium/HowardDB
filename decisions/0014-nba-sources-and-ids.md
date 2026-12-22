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

### Part B: NBA people and teams on HowardDB's keys (Jake, 2026-12-22)

The ID check on the server (2026-12-22) found:

- ESPN's rosters and the sportsdataverse box scores share athlete IDs: 520 of 530 roster
  players match by ID and name; the other 10 hadn't played yet.
- **Sleeper sends no ESPN ID for NBA players** (0 of 1,749 active), unlike the NFL.
- 531 active Sleeper players have exactly one ESPN roster player with the same name, none
  have two; the team agrees for 421, and the rest are six teams ESPN and Sleeper spell
  differently (GS and GSW, NY and NYK, NO and NOP, SA and SAS, UTAH and UTA, WSH and WAS).

So, agreed with Jake:

- **NBA people anchor on ESPN.** Everyone in ESPN's rosters or the box scores (2002 on)
  gets a `person_key` by ESPN athlete ID (`espn_id`); head coaches by ESPN coach ID
  (`espn_coach_id`, a separate ESPN list). Reserved keys 1 and 2 are tied to their ESPN
  and Sleeper IDs by seed `nba_player_id_overrides`, so they get no second key.
- **Sleeper NBA IDs are `sleeper_nba_id`,** not `sleeper_id`: Sleeper's NBA and NFL player
  lists are separate and reuse the same numbers.
- **Match rules for a Sleeper NBA player**, first that answers: the override seed; the same
  name on the same team's newest ESPN roster, exactly one candidate on each side (team
  through seed `nba_team_abbreviations`); for players with no team, a name that exactly one
  ESPN athlete in rosters or box scores has. More than one candidate: nothing is picked
  until an override settles it. All name matches are recorded as `name_match`.
- **Must map:** every Sleeper player on a current-season roster in my NBA leagues who is on
  an NBA team. Players there with no team only warn.
- **Orgs get a registry** (`slv_identity__org_registry`, persisted like the person
  registry) and a cross-reference in the same columns. 1 is the NFL and 2 the NBA
  (reserved); NBA teams follow, by ESPN team ID, with ESPN's and Sleeper's abbreviations
  in the cross-reference. NFL teams join with the NFL silver teams step.
- **NBA roles are stints per team:** players from the box scores (consecutive seasons with
  one team are one stint), or from the first roster copy that lists them if they haven't
  played for that team yet; head coaches from the roster files. Roles are now unique per
  person, role, org and start date.

## Consequences

- `slv_nba__players` lists today's NBA players by `person_key`, with ESPN's and Sleeper's
  injury statuses side by side.
- Later wave, as issues: silver games and box scores, arenas through Wikidata, odds,
  play-by-play, NBA.com stats and pbpstats (Jake, 2026-12-22: free first, pay only for
  what can't be rebuilt), and tying the Bluesky `nba_feed` teams to `org_key`. NBA.com
  data brings a third player ID (NBA person ID) into the cross-reference.
- ESPN and the sportsdataverse releases are unofficial, free and unauthenticated: they can
  change shape without notice. Bronze keeps the original bytes, so a change shows up as a
  failed model, not as lost data.
