# Star schema around games and players (planning, nothing decided yet)

Started 2026-12-12. **Status: open.** Nothing here is decided. When a choice is made,
it gets its own numbered record in `decisions/`.

## Goal

Fact and dimension tables built around two central objects: **games** and **players**.

## First sketch (for discussion)

| Table | Kind | One row per | Holds |
|---|---|---|---|
| `dim_player` | dimension | player | name, position, birth date, IDs from every source (nflverse `gsis_id`, Sleeper, ESPN, …) |
| `dim_game` | dimension | game | season, week, home and away teams, kickoff (UTC), stadium, roof |
| `fact_player_game` | fact | player × game | stats, fantasy points; the table that connects players and games |

Likely later, as sources arrive: `dim_team`, and time-stamped facts for injury
reports, odds snapshots and projections.

## Open decision 1: is a game a dimension, a fact, or both?

A game has descriptive details known in advance (who plays, when, where), which is
dimension material, and outcomes (final score, total points), which are facts.

Why it matters here: pre-game projections and their backtests must not see what
happened after kickoff (`known-as-of.md`). If `dim_game` holds the final score, a
pre-game feature that joins to it can quietly see Sunday's result while making
Saturday's prediction. Outcome analysis wants those results, so they need a clear home.

- **Option A: split by time.** `dim_game` holds pre-game facts only; outcomes go in a
  separate fact table such as `fact_team_game` (one row per team per game). The time
  boundary shows in the schema itself.
- **Option B: one wide game row** with outcomes included, and leakage prevented by
  other means (tests, careful feature queries).

## Open decision 2 (next): grain of `fact_player_game`

Do players who were inactive, didn't play, or had a bye get a row? This affects the
absence signal mentioned in the Sleeper notes, and how "missing" differs from "zero".

## Questions to settle after that

- `dim_player` history: track team/position/depth-chart changes in the dimension
  (SCD Type 2), or keep changing attributes in their own snapshot facts?
- Player key: use nflverse's `gsis_id` directly, or a surrogate key mapped through the
  crosswalk?

## Already settled elsewhere that affects this

- All times in UTC (the Pi was set to UTC on 2026-12-12).
- dbt Core does the transforms; descriptions and tests are written with each model
  (decision 0002).
- Data lives under `/srv/data` (decision 0003).

## Venue and weather, forecast first (added 2026-12-13, planning only)

For pre-game projections, the weather feature is **the forecast as it stood at decision
time**: a projection made Saturday can't know Sunday's actual weather. Actual weather is
still useful for learning from outcomes, such as how a player performs on real rainy
days (updated 2026-12-16, see `known-as-of.md`).
Full reasoning and the Open-Meteo API comparison are in the planning doc, Stage 1,
Decision E.

| Table | Kind | One row per | Holds |
|---|---|---|---|
| `dim_stadium` | dimension (dbt seed) | stadium | nflverse `stadium_id`, name, lat, lon, elevation, timezone, `roof_type` (outdoor / dome / hybrid), surface |
| `fct_weather_forecast` | fact | game × source × model × `issued_at` × `valid_at` hour | temp, apparent temp, wind speed, precip, snowfall (gusts where the API has them); `lead_hours` = kickoff − `issued_at` |
| `fct_weather_observed` | fact | game | what actually happened: nflverse post-game temp / wind / weather, optionally Open-Meteo Historical Weather |

- `dim_game` gets `stadium_id`, which links to `dim_stadium`. It stays pre-game only
  (Option A above).
- Sources for `fct_weather_forecast`:
  - `previous_runs`: backfill, 2024 onward, lead days 1–7.
  - `snapshot`: daily Forecast API pulls from the Pi, starting now, stamped with the
    fetch time.
- The feature pick rule is the latest forecast with `issued_at` before the decision cutoff
  for that game. Backtests can use the fixed 1-day lead from Previous Runs.
- Keeping forecast and observed in separate tables makes forecast error (observed minus
  forecast) a thing you can study, and keeps the pre-game boundary visible in the schema.
- **Roofs:** weather is fetched and stored for **every** game, domes included, at the
  stadium's location. Exposure is a separate column (`is_exposed`: outdoor = yes,
  dome = no, hybrid = depends on the stadium, and unknown at decision time if the roof opens), never a replacement for the
  values. That keeps an open question testable: does the weather outside affect indoor
  games, through mood, pleasantness or travel? Treat it as a hypothesis. Per-player effects
  will rest on few games, so shrink them toward zero, and test on a held-out season,
  because many players × many weather measures will produce some patterns by chance.
- Retractable roofs: open/closed is decided on game day, so the recorded value is
  post-game information and stays out of features. Use `roof_type` plus the forecast.
- Open-Meteo's Historical Forecast API is stitched from the first hours of each run, so
  it is close to actuals. It may feed `fct_weather_observed`, never forecast features.
- **Decided 2026-12-13:** weather-forecast features exist from 2024 on only. Earlier
  seasons get nulls (never actual weather as a stand-in), and the rest of the model still
  trains on them.

## Travel and body clock (added 2026-12-13, planning only)

All of these come from the schedule plus `dim_stadium` coordinates and time zones, so
there's no new source. They're known in advance, so they're safe for pre-game projections.

| Table | Kind | One row per | Holds |
|---|---|---|---|
| `fct_team_travel` | fact | team × game | previous venue, distance travelled (great-circle km from last game's stadium, or from home), time zones crossed, **direction** (east / west / none), rest days, short week flag (e.g. Thursday after Sunday), coming off a night game, estimated arrival hour after a night game, consecutive road games, international trip flag |

Body-clock features, per team × game:

- **Kickoff in body-clock time:** kickoff converted to the team's home time zone. A 1pm
  ET kickoff is 10am for a Pacific team; a Sunday-night game is 5:20pm.
- **Direction matters:** keep east and west as separate features, never a single
  absolute "zones crossed" number. The hypothesis (from my own jet lag) is that
  west-to-east travel costs more than east-to-west, and a combined number would hide it.
- **Night-game hangover:** a Monday or Sunday night road game followed by a short week,
  with the estimated arrival home in the early hours.
- Many of these vary at **team** level, so effects should be estimated per team-game
  and only carefully pushed down to players.

nflverse schedules already include home and away rest days; check those against this
table rather than trusting either one blindly.

## Multiple leagues (agreed 2026-12-13)

- `config/leagues.yml` is the one place leagues are listed, and ingestion reads it:
  ```yaml
  leagues:
    - league_id: "<sleeper id>"   # the current season's ID
      nickname: work              # short name used in paths and logs
      league_name: Work League    # stable across seasons
      season: 2026
  ```
  League IDs are still to come from me. Sleeper's `previous_league_id` chains each league
  back through earlier seasons, so one current ID is enough to fetch its history.
- `dim_league` is a dbt seed: one row per league × season, with `league_id`,
  `previous_league_id`, `league_name`, `season`, scoring settings and roster slots.
- Every scoring, roster, matchup, lineup and projection table carries `league_id`.
  Fantasy points are computed **per league** from that league's `scoring_settings`, so the
  same player-week can score differently in two leagues.

| Table | Kind | One row per | Holds |
|---|---|---|---|
| `dim_league` | dimension (seed + API) | league × season | IDs, name, scoring settings, roster slots |
| `fct_lineup` | fact | league × week × roster × player | starter or bench, slot, actual points under that league's scoring |
| `fct_matchup` | fact | league × week × roster | opponent, points for and against, win or loss |
| `fct_transaction` | fact | league × transaction × player | add, drop, trade, waiver, timestamp |
