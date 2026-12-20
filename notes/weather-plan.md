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
  IANA time zone, `roof_type` (outdoor / dome / hybrid since 2026-12-20), surface. Teams that moved get
  a home stadium per season in `seeds/team_home_stadium.csv`. A dbt test fails if any
  game's `stadium_id` is missing from the seed.
- **Keep all data** unless it's expensive (decision 0007's rule applies here too).
- **Places now, a coarse global grid later** (Jake, 2026-12-17). Weather is fetched for a
  list of places (every venue, plus any place added by hand), not the whole globe. Full
  global history (ERA5, ~0.25°, hourly) is roughly 5–25 TB and global forecast snapshots
  ~1 TB a year: far past the Pi's ~50 GB free. A coarse global grid (~1° over land, daily
  summaries, 1940 on, ~3–5 GB as parquet, from bulk files such as ERA5 or Open-Meteo on AWS,
  not the point API) is a later decision on the UM790. So the place list carries a `kind`
  column (`venue`, `home`, later `grid`) and a grid is just more places, no redesign.

## Decisions to walk through

1. **Which stadiums. Decided 2026-12-17: all 67** `stadium_id`s in schedules since 1999 (52
   since 2012, 40 since 2024; the earlier guess of ~35 was low). Keep-all, and travel
   features need every modelled season. Found while checking: nflverse's per-game `roof` is
   wrong for some 2026 international games (Stade de France, MCG, Munich as "dome"), so
   `roof_type` comes from our seed; and `JAX00` carries a "Tottenham Hotspur Stadium" name,
   so at least one London game has the wrong `stadium_id` (silver needs a per-game
   override). Original question: Every `stadium_id` in nflverse schedules since 1999, or
   only those used from 2012 (our backfill start) or 2024 (forecast start)? The keep-all
   rule points to all of them; travel features (`fct_team_travel`) need coordinates for
   every season we model, not only weather seasons. First step either way: list the distinct
   `stadium_id`, `stadium` and seasons from bronze schedules on the Pi.
2. **Where coordinates come from, and how precise. Decided 2026-12-17: Wikidata.** Each
   `stadium_id` is mapped by hand to its Wikidata item (`wikidata_id`, the per-row source);
   coordinates come from Wikidata (CC0) by script, kept to 3 decimals (~100 m: forecast
   grids are 2–25 km, so more is false precision). Stadium coordinates, not the team's city:
   "city" is a coordinate too, so it saves nothing, and it is wrong where weather matters
   most (Orchard Park lake-effect bands, Santa Clara vs San Francisco, Foxborough, New
   Jersey). Original question: Options: hand-entered from Wikipedia / OpenStreetMap with a
   source URL column per row, or a public stadium dataset checked by hand. Four decimal
   places (~10 m) is plenty for weather. Proposed extra columns: `coord_source`,
   `checked_on`.
3. **One shared place list, or an NFL-only stadium seed? Decided 2026-12-17: one shared
   places seed with a `kind` column** (`venue`, `home`, later `grid`; see "Places now"
   above). Every sport's stadium IDs map to a place, and the weather fetcher reads only this
   list. Original question: Weather is its own domain, so a `weather` places seed
   (`location_id`, lat, lon, elevation, time zone) that the NFL stadium seed points to would
   let NBA and EPL venues reuse the same fetcher later. Simpler alternative: the fetcher
   reads NFL `stadiums.csv` directly for now. **Update 2026-12-15:** decision 0008 leans
   this to the shared list: one venue master (`venue_id`) in silver that every sport's
   stadium IDs map to, and weather keys off the same places. Still open here: the seed's
   exact shape and where it lives.
4. **Elevation and time zone: typed by hand or taken from Open-Meteo? Decided 2026-12-17:
   from Open-Meteo.** The seed holds only lat/lon; elevation and IANA time zone come back
   with every response, so they can't drift from what the weather was fetched for. Original
   question: Open-Meteo returns both for any coordinate (`timezone=auto`), so the seed could
   hold only lat/lon and a check could compare. Hand-typed values are reviewable in git;
   derived ones can't drift.
5. **Forecast cadence. Decided 2026-12-17: 4× a day** (aligned to the 00/06/12/18 UTC model
   runs) for every place, **plus game-day polling** for that day's venues only (interval set
   when the timers are built). Original question: Once a day, or 4× a day aligned to the
   main model runs (00/06/12/18 UTC)? More copies show how forecasts move toward kickoff.
   Cost is small: one request can carry many coordinates.
6. **Which forecast models. Decided 2026-12-17: `best_match` plus two or three named
   models** (e.g. GFS, ECMWF, ICON), the exact set chosen once the free-tier limits are
   checked (multi-model calls count more). Original question: Open-Meteo's `best_match`
   only, or several named models (e.g. GFS, ECMWF, ICON) side by side? The keep-all rule
   leans to several; check the free tier's limits (non-commercial use, daily call cap,
   multi-model calls count more).
7. **Which hourly variables. Decided 2026-12-17: the starting set plus wind direction,
   weather code, and humidity / dew point.** So: temperature, apparent temperature, wind
   speed, wind gusts, wind direction, precipitation, snowfall, weather code, relative
   humidity, dew point. Original question: Starting set from the star-schema note:
   temperature, apparent temperature, wind speed, wind gusts, precipitation, snowfall.
   Candidates: wind direction, humidity, dew point, cloud cover, weather code, visibility.
8. **File layout. Decided 2026-12-17: one multi-location file per fetch**, no `location=`
   folder, e.g.
   `domain=weather/source=open_meteo/dataset=forecast/fetched_at=…/forecast.json`. Original
   question: Proposed: one multi-location request per fetch, saved as one file, so there's
   no `location=` folder (partitions match what one request returns), e.g.
   `domain=weather/source=open_meteo/dataset=forecast/fetched_at=…/forecast.json`. The
   alternative, a `location=` folder per place, needs `ingest/common.raw_path` to learn a
   new partition key.
9. **Observed weather. Decided 2026-12-17: Open-Meteo Historical Weather for every game**,
   hourly, and 15-minute where Open-Meteo has it (check which regions and years at the
   start). nflverse's post-game temp/wind stays in bronze as it is. Original question:
   Open-Meteo Historical Weather (reanalysis) for every game, or nflverse's post-game
   temp/wind only? Both cheap; observed is for studying forecast error, never for features.

## To check at the start (facts, not decisions)

- Previous Runs API: how far back each model goes, and the exact lead-day variables.
- Free-tier terms and limits today (non-commercial, attribution CC BY 4.0).
- Whether one request can mix many coordinates with Previous Runs as it can with Forecast.
- Which named models fit the free tier at 4× a day plus game-day polling (decision 6).
- Where and since when Open-Meteo has 15-minute data, for historical weather (decision 9).

## Order of work

1. ~~Decide 1–4, then build `seeds/stadiums.csv` (+ `team_home_stadium.csv`) and the dbt test
   that every game's `stadium_id` is in the seed.~~ **Done 2026-12-17** as the places seed +
   `nfl_stadium_places.csv`, `ingest/wikidata.py` (full records as bronze) and
   `slv_reference__places` / `slv_nfl__stadiums`, with the mapping test. **Done 2026-12-20 (issue #23):**
   per-game overrides (`nfl_game_stadium_overrides.csv`) after checking every game against
   ESPN's venues: all seven 2025 international games, one in 2026, and the Bills' 2026 home
   games. Home stadiums per season are a model, not a seed: `slv_nfl__team_home_places`.
2. ~~Decide 5–9, then write `ingest/open_meteo.py` on `ingest/common.py`, with tests.~~
   **Forecast snapshots done 2026-12-17** (53 current places, 4 models, ~240 calls a run by
   the worst-case count; free tier is 10,000 a day). **Observed weather written
   2026-12-20 (issue #19):** `ingest.open_meteo observed`, hourly, the day before to the day
   after each game since 1999. 15-minute data is left out: the Historical Weather API has
   none, only the Historical Forecast API, which is a different source. Still to write: the
   Previous Runs backfill from 2024, and game-day polling.
3. Run a snapshot and the backfill on the Pi, then add dbt sources and bronze models
   (`models/bronze/weather/`).
4. Update the map (`guides/howarddb-map.html`), `notes/bronze-inventory.md`, and record the
   decisions (0009 onward; 0008 is master data and the venue master).
