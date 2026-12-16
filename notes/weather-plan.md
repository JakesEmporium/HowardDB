# Weather and stadium locations: plan for the next session (2026-12-15)

Goal for the session: a location reference for every stadium, then the Open-Meteo fetcher
that collects forecasts (daily snapshots plus the 2024+ backfill) and observed weather for
those places. Start by walking through the open decisions below, one at a time.

## Already decided (don't reopen without a reason)

- **Source:** Open-Meteo (`notes/bronze-inventory.md`).
- **Pre-game projection features use the forecast**, as it stood at decision time
  (`notes/modeling/games-and-players-star-schema.md`, "Venue and weather"). Actual weather
  is fine for learning from outcomes, such as how a player does on real rainy days
  (2026-12-16, `notes/modeling/known-as-of.md`).
- **Forecast features exist from 2024 on;** earlier seasons get nulls (2026-12-13).
- **Backfill** from Open-Meteo's Previous Runs API (lead days 1–7), 2024 on. The
  Historical Forecast API is close to actuals, so it may feed observed weather only.
- **Daily forecast snapshots** from the Pi, stamped with the fetch time, starting when the
  fetcher runs. Every copy kept (they're irreplaceable, and in the backup set).
- **Every game gets weather, domes included,** at the stadium's location. Exposure is a
  separate column (`is_exposed`), never a replacement for the values.
- **Weather is keyed by place and time, not by game** (decision 0006), in its own domain:
  `raw/domain=weather/source=open_meteo/...`, schemas `bronze_weather`, `silver_weather`.
- **Stadium reference** is a hand-built dbt seed, `seeds/stadiums.csv`, keyed by nflverse
  `stadium_id` (about 35 rows incl. international venues): name, lat, lon, elevation,
  IANA time zone, `roof_type` (outdoor / dome / retractable), surface. Teams that moved get
  a home stadium per season in `seeds/team_home_stadium.csv`. A dbt test fails if any
  game's `stadium_id` is missing from the seed.
- **Keep all data** unless it's expensive (decision 0007's rule applies here too).

## Decisions to walk through

1. **Which stadiums.** Every `stadium_id` in nflverse schedules since 1999, or only those
   used from 2012 (our backfill start) or 2024 (forecast start)? The keep-all rule points
   to all of them; travel features (`fct_team_travel`) need coordinates for every season
   we model, not only weather seasons. First step either way: list the distinct
   `stadium_id`, `stadium` and seasons from bronze schedules on the Pi.
2. **Where coordinates come from, and how precise.** Options: hand-entered from Wikipedia /
   OpenStreetMap with a source URL column per row, or a public stadium dataset checked by
   hand. Four decimal places (~10 m) is plenty for weather. Proposed extra columns:
   `coord_source`, `checked_on`.
3. **One shared place list, or an NFL-only stadium seed?** Weather is its own domain, so a
   `weather` places seed (`location_id`, lat, lon, elevation, time zone) that the NFL
   stadium seed points to would let NBA and EPL venues reuse the same fetcher later.
   Simpler alternative: the fetcher reads NFL `stadiums.csv` directly for now.
   **Update 2026-12-15:** decision 0008 leans this to the shared list: one venue master
   (`venue_id`) in silver that every sport's stadium IDs map to, and weather keys off the same
   places. Still open here: the seed's exact shape and where it lives.
4. **Elevation and time zone: typed by hand or taken from Open-Meteo?** Open-Meteo returns
   both for any coordinate (`timezone=auto`), so the seed could hold only lat/lon and a
   check could compare. Hand-typed values are reviewable in git; derived ones can't drift.
5. **Forecast cadence.** Once a day, or 4× a day aligned to the main model runs (00/06/12/18
   UTC)? More copies show how forecasts move toward kickoff. Cost is small: one request can
   carry many coordinates.
6. **Which forecast models.** Open-Meteo's `best_match` only, or several named models
   (e.g. GFS, ECMWF, ICON) side by side? The keep-all rule leans to several; check the
   free tier's limits (non-commercial use, daily call cap, multi-model calls count more).
7. **Which hourly variables.** Starting set from the star-schema note: temperature,
   apparent temperature, wind speed, wind gusts, precipitation, snowfall. Candidates:
   wind direction, humidity, dew point, cloud cover, weather code, visibility.
8. **File layout.** Proposed: one multi-location request per fetch, saved as one file, so
   there's no `location=` folder (partitions match what one request returns), e.g.
   `domain=weather/source=open_meteo/dataset=forecast/fetched_at=…/forecast.json`. The
   alternative, a `location=` folder per place, needs `ingest/common.raw_path` to learn
   a new partition key.
9. **Observed weather.** Open-Meteo Historical Weather (reanalysis) for every game, or
   nflverse's post-game temp/wind only? Both cheap; observed is for studying forecast
   error, never for features.

## To check at the start (facts, not decisions)

- Previous Runs API: how far back each model goes, and the exact lead-day variables.
- Free-tier terms and limits today (non-commercial, attribution CC BY 4.0).
- Whether one request can mix many coordinates with Previous Runs as it can with Forecast.

## Order of work

1. Decide 1–4, then build `seeds/stadiums.csv` (+ `team_home_stadium.csv`) and the dbt test
   that every game's `stadium_id` is in the seed.
2. Decide 5–9, then write `ingest/open_meteo.py` on `ingest/common.py`, with tests.
3. Run a snapshot and the backfill on the Pi, then add dbt sources and bronze models
   (`models/bronze/weather/`).
4. Update the map (`guides/howarddb-map.html`), `notes/bronze-inventory.md`, and record the
   decisions (0009 onward; 0008 is master data and the venue master).
