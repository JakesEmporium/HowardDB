# Open items

What's waiting on Jake or next up, so it carries over to any machine or session. Read this
at the start of a session. Tick items off (or delete them) when they're done; dated notes
and history stay in `notes/inbox.md`.

## For Jake to review

- [ ] **`roof_type` in `dbt/seeds/silver/reference/places.csv`.** Set by hand (outdoor /
      dome / retractable) when the venue master was built (PR #4); nobody has checked it.
- [ ] **Silver column descriptions written by Claude in PR #4**: `slv_reference__places`,
      `slv_reference__wikidata_statements`, `slv_nfl__stadiums`. Under the description rule
      (CONTRIBUTING.md, "Every column gets a description") past-bronze definitions are
      Jake's call: keep, rewrite or replace.
- [ ] **Data dictionary gaps**: 185 nflverse columns with no published description, plus
      datasets with none at all. List in `notes/inbox.md` ("Data dictionary gaps",
      2026-12-15). Jake writes these before any of them is used in silver or gold.

## Check

- [ ] **First scheduled forecast run** (timer installed 2026-12-17; first run Fri
      2026-12-18 06:30 UTC). On the server: `systemctl list-timers 'howarddb-*'` (LAST
      column) and `journalctl -u howarddb-open-meteo-forecast --since today --no-pager`
      (should end "saved forecast 53 places").

## Next up: weather (`notes/weather-plan.md`)

- [ ] Observed weather for every game: Open-Meteo historical, hourly; 15-minute where
      available.
- [ ] Past forecasts from 2024 on, from Open-Meteo's Previous Runs API.
- [ ] Game-day polling for that day's venues.
- [ ] A silver weather model that turns the hourly JSON into rows. Column descriptions are
      Jake's, using `brz_open_meteo__dictionary` as the source.
- [ ] `team_home_stadium.csv`, and per-game stadium overrides (e.g. `2026_05_PHI_JAX` was
      played at Tottenham but nflverse tags it `JAX00`; the Bills' 2026 games are at the new
      Highmark Stadium, Q16251517, but tagged `BUF00`).
