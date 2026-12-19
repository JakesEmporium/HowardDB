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

## Now: move HowardDB to the UM790

The UM790 is online (19 Dec): Debian 13 amd64, admin user, on Tailscale, the 5 TB USB drive
mounted at `/srv/bulk` (ext4, by label, `nofail`). HowardDB still runs on the Pi. In order:

- [ ] Key-only SSH, updates, UTC (`notes/pi-setup.md`, "The UM790").
- [ ] Steps 1-6 of `notes/pi-setup.md` on the UM790, with its own deploy key, plus the
      `ADMIN_USER` → `PIPELINE_USER` sudo rule.
- [ ] Copy `/srv/data` from the Pi (two rsync passes), plus `config/leagues.yml` and any `.env`.
- [ ] Stop the Pi's timers, final rsync, raise the Pi-sized limits in `dbt/profiles.yml`,
      install the timers on the UM790, `dbt build`.
- [ ] A week later: delete the Pi's HowardDB copy, remove its deploy key. The Pi's next role
      is open.
- [ ] Bluesky live-feed data: copy to `/srv/bulk` separately (where inside it, decided then).

## For Jake to do on the server

- [ ] **Install the new timers** (Sleeper, nflverse, ID crosswalk, dictionaries; PR adding
      `howarddb-sleeper` etc.). After merging, on the server:
      `cd` to the pipeline's checkout, `git pull` as the pipeline user, then
      `sudo sh ops/systemd/install.sh`. To get today's Sleeper projections without waiting
      for the next 17:00 UTC run: `sudo systemctl start howarddb-sleeper` and check with
      `journalctl -u howarddb-sleeper --since today --no-pager` (ends "done: 0 failed").

## Check

- [ ] **First scheduled run of each new timer**: `systemctl list-timers 'howarddb-*'` (LAST
      column), and `journalctl -u <unit> --since today --no-pager` for any that failed.

- [ ] **First scheduled forecast run** (timer installed 2026-12-17; first run Fri
      2026-12-18 06:30 UTC). On the server: `systemctl list-timers 'howarddb-*'` (LAST
      column) and `journalctl -u howarddb-open-meteo-forecast --since today --no-pager`
      (should end "saved forecast 53 places").

## Planned: Bluesky (`nba_feed`, decision 0009)

- [ ] Ingest the nba-live-feeds tables into `bronze_bluesky` once that project's schema is
      final (its step 4b). Open: how deleted posts carry through.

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

## Later: timers (left out of the first Sleeper/nflverse timers, 2026-12-18)

- [ ] **Offseason pause** for the nflverse weekly refresh and the Sleeper refresh (decided
      2026-12-13; how offseason is defined is still open). Until then they run all year;
      unchanged files are skipped, so it costs only requests.
- [ ] **Sleeper playoff projections**: `ingest/sleeper.py` asks for `season_type=regular`
      only, so NFL playoff weeks aren't snapshotted. Check what Sleeper serves for them
      before January.
- [ ] **Extra game-day projection runs** (e.g. before Thursday, Saturday and Monday night
      kickoffs), if one daily snapshot proves too coarse.
- [ ] **Failure alerts** (ntfy, `OnFailure=`) so a broken timer isn't found by chance.
- [ ] **Nightly `dbt build`**: `brz_sleeper__projections` is a table, so new snapshots
      only show up in DuckDB after a rebuild.
- [ ] **Backups** of the snapshot folders to Google Drive (`notes/inbox.md`, 2026-12-13).
