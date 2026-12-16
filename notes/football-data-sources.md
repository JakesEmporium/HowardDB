# Football data inventory (planning, 2026-12-13)

These are the datasets beyond play-by-play, in the order to build them, after
schedule/venue/weather/travel. The nflverse names were checked against the
[nflreadr reference](https://nflreadr.nflverse.com/reference/index.html); nflreadpy uses
the same `load_*` names.

| # | Dataset (`load_*`) | What it adds | From | Caveats |
|---|---|---|---|---|
| 1 | `schedules` | Games, kickoff, stadium, roof, surface, rest days, closing lines | 1999 | The spine for venue, weather and travel |
| 2 | `player_stats` (weekly) | Fantasy-relevant box score per player-week | 1999 | Training target comes from here |
| 3 | `players` + `ff_playerids` | Positions; ID crosswalk incl. `sleeper_id`, `gsis_id`, ESPN, Yahoo, PFR | n/a | Crosswalk is DynastyProcess's; keep a manual override table in git |
| 4 | `snap_counts` | Snap share per game, the core opportunity signal | 2012 | From Pro Football Reference |
| 5 | `injuries` | Report status plus practice participation and practice injury | 2009 | One row per team-week with `date_modified`. Capture our own snapshots to see Wed/Thu/Fri changes (the Wednesday-DNP signal) |
| 6 | `depth_charts` | Weekly depth order | 2001 | A changing dimension; snapshot it |
| 7 | `rosters_weekly` | Who was on which team each week | 2002 | Feeds SCD history for trades and call-ups |
| 8 | `nextgen_stats` | Separation, cushion, time to throw, rush yards over expected | 2016 | Only players above minimum attempts; updates nightly in season |
| 9 | `participation` | Who was on the field each play: routes, personnel | 2016 | 2023+ comes from FTN and is released **only after the postseason**, so it's for backtests, not live features. CC-BY-SA |
| 10 | `ftn_charting` | Play action, motion, screens, QB location | 2022 | CC-BY-SA, credit "FTN Data via nflverse"; ready within about 48h |
| 11 | `ff_opportunity` | Expected fantasy points per player-week | not checked yet | A ready-made benchmark to beat |
| 12 | `pfr_advstats` | Pressures, broken tackles, etc. | 2018 | Season-level, so context more than weekly features |
| 13 | `contracts`, `draft_picks`, `combine`, `trades` | Player background | varies | Low priority; mostly for rookies and changed situations |

## Derived from play-by-play (no new source)

- Pace: seconds per play, plays per game
- Neutral-situation pass rate, and pass rate over expected
- Target share, air yards and aDOT, red-zone share, WOPR
- EPA per play allowed by defenses, adjusted for opponent (see `notes/analytics/sleeper-signals.md`)

## Elsewhere

- **Betting lines:** history and snapshots are an open decision (planning doc Stage 1, Decision B).
- **Sleeper projections:** snapshot plan in `notes/inbox.md` (2026-12-12).
- **League scoring settings:** pulled from the Sleeper league endpoint
  (`/league/<league_id>` returns `scoring_settings` and `roster_positions`), so the rules
  are never typed in by hand. Needs the league ID.
