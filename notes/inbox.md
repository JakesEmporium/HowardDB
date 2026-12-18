# Inbox

Raw capture. Date it, write it, move on. No structure required — half-formed is fine,
that's the point. Sort into `notes/` proper or promote to a decision later.

---

## 2026-09-09

- Want to find sleeper picks — players with big-week potential from injuries around them,
  matchup, and momentum. First pass of thinking is in `notes/analytics/sleeper-signals.md`.

- Test to run before the Pi is even up: split trailing 3-week trend into a volume
  component and an efficiency component, regress next week's points on both. Expect
  efficiency trend to come back negative. Runs on a laptop against nflverse history.

-

## 2026-09-10

- **Pi confirmed as a Pi 4 Model B.** Two blue USB ports = USB 3.0, and no Pi before the 4
  had them. CanaKit box has the power supply (3.5A USB-C, properly rated) and the
  micro-HDMI cables. The full-size SD adapter is there but **the microSD card is gone.**

- Ordered an Amazon Basics 128GB microSDXC (A2/U3/V30), arriving 2026-09-11.

- **Card reasoning, worth keeping.** Went with an A2 performance card over a "High
  Endurance" one. Endurance cards target the dashcam case — ~10 GB/hour, continuously.
  This pipeline writes maybe a few GB/week, about three orders of magnitude less, so
  endurance isn't the binding constraint. And the endurance cards carry no A1/A2 rating
  at all, which is the wrong trade when the card is also the OS disk doing constant small
  random reads. Took 128GB over 64GB because wear-leveling spreads writes across every
  cell, so double the NAND is roughly double the write life — **capacity is a cheaper
  route to endurance than an endurance-branded card.**

- **The card barely matters, and here's why.** Pi 4's SD interface tops out around
  50 MB/s. Every card bret.dk benchmarked lands between 36 and 43 MB/s regardless of
  price. You can't buy past the board. The real fix is the warehouse on an SSD over
  USB 3 (~300 MB/s), which matters unusually much for DuckDB — columnar OLAP is
  scan-bandwidth-bound, so storage throughput is the ceiling on nearly every query.

- Also learned: the usual killer of Pi cards is **unclean shutdown**, not wear. Power cut
  mid-write corrupts the filesystem and it's gone with no warning, since SD has no SMART.
  Argues for clean shutdowns and an early backup phase more than for expensive cards.

- **Still needed: a USB microSD reader.** This machine has no SD slot whatsoever — no
  mmc_host controller, nothing storage-class on USB. Desktop MSI board.

- On arrival: verify with `f3` (in the cachyos repo, v10.0). `f3probe` catches
  fake-capacity cards in minutes.

- The storage strategy (SD now, SSD over USB 3 later) probably deserves a proper decision
  record once the SSD question is actually settled rather than assumed.

## 2026-09-11

- **microSD arrived.** Amazon Basics 128GB A2/U3/V30, as ordered.

- **This desktop has no SD slot — confirmed properly, not assumed.** No `mmc_host`
  controller (the directory doesn't exist at all), nothing matching an SD/MMC/rtsx
  controller in `lspci`, no sdhci modules loaded. Board is an MSI Z370-A PRO (MS-7B48),
  which ships without a reader. So this is settled, not a driver problem.

- The full-size SD adapter in the package doesn't help. It's **passive** — plastic and
  re-routed pins, no electronics. Makes the card fit a slot; can't create one.

- **Workaround: flash from the Windows 11 laptop**, which has an SD slot. Still never
  bought a USB reader, and don't need one now.

- Considered and rejected: booting the Pi off a plain USB flash drive to skip the card
  entirely. Pi 4 supports USB mass-storage boot, but only with bootloader EEPROM from
  late 2020 onward, and this Pi was wiped ~2019. Updating the EEPROM requires booting
  from an SD card first. Chicken and egg.

- **Headless setup, why it has to be front-loaded:** a fresh Pi OS image has no user, no
  wifi credentials, no SSH keys. Boot that as-is on a machine with no screen and you're
  locked out of a device three feet away. So rpi-imager writes all of it to the card
  before first boot. Same shape as the EEPROM problem — the way in has to exist before
  the machine starts.

- Key pair is `ed25519`. Private half never leaves this desktop; only `id_ed25519.pub`
  travels (via Drive) to the laptop to be pasted into rpi-imager. Public-key-only auth,
  so password login is disabled outright.

- Don't skip **Wireless LAN country = US** in the imager. Wrong country means the Pi may
  not see the network at all, and it looks exactly like a bad password.

- Expect `.local` resolution to be the first hiccup when SSHing in — mDNS needs
  `avahi-daemon` running on this CachyOS box and it may not be. Not a failed flash.

- Card verification: `f3` is packaged here but the card never touches this machine.
  Either install F3 on the laptop or run non-destructive `f3write`/`f3read` on the Pi
  after boot. Amazon-direct card, so counterfeit risk is low — post-boot is fine.

## 2026-12-12

- **The Pi is up.** Reachable at `PI_HOST.local` as user `ADMIN_USER`, public-key-only SSH from
  this desktop. Phase 00's core goal is met. (The plan page assumed the hostname
  `pi-data`; the real one is `PI_HOST`.)

- **The SSH key has a passphrase**, so non-interactive tools (Claude Code, and later any
  script on this desktop) can't use it. Fix, not yet done: run ssh-agent as a systemd
  user socket, so every shell can find it at the same path:
  `systemctl --user enable --now ssh-agent.socket`, then
  `set -Ux SSH_AUTH_SOCK $XDG_RUNTIME_DIR/ssh-agent.socket` in fish, then `ssh-add` once
  per login. Decided against a second key with no passphrase.
  Scaling note: the agent covers *human* access. Automated jobs run on the Pi itself and
  get their own narrowly scoped credentials (GitHub deploy key, API keys in files only
  the service can read). They never borrow my personal key.

- **Metadata catalog decided.** See `decisions/0002-metadata-and-governance-as-code.md`
  and the G1–G4 track on the plan page.

- Certifications that line up with this project, in a sensible order: LPI Linux
  Essentials (soon), CDMP Associate from DAMA (counts at work), and dbt Analytics
  Engineering (once real models exist). A public repo with a working pipeline likely
  outweighs any of them.

- **Storage decided in the chat planning doc**, now `decisions/0003-sd-card-now-ssd-later.md`.
  The Pi runs on a **64GB** card, not the 128GB one noted in September (it reports 59.5G).

- **Pi state check (2026-12-12):** Pi 4 Model B Rev 1.1, 4GB RAM (3.7 GiB usable),
  Debian 13 trixie, aarch64. Still to do from the planning doc's "set up now" list:
  - ~~Timezone is still the image default.~~ **Done 2026-12-12: set to UTC**, NTP synced.
    The Pi 4 has no hardware clock (RTC n/a), so it relies on NTP at every boot.
  - Run `rpi-eeprom-update` (keeps SSD boot possible, per 0003).
  - Create `/srv/data`.
  - Turn on unattended security upgrades.
  - Hostname is `PI_HOST`, not the planned `pi-data`. Keep it; just update the docs.

- **ssh-agent is set up**: a systemd user socket at `/run/user/1000/ssh-agent.socket`,
  set for fish and in `~/.config/environment.d/`. Run `ssh-add` once after each login.

- **Pi setup progress (2026-12-12, evening):**
  - SSH key login works; password auth disabled and verified with `sshd -T`.
  - `apt full-upgrade` done, bootloader EEPROM updated (`rpi-eeprom-update`), rebooted.
  - `unattended-upgrades` installed and enabled.
  - 55.6GB free on the card.
  - `/srv/data` being created (in progress).

- **Machine roles decided**, see `decisions/0005-machine-roles.md`. Pi collects and
  transforms, Linux desktop analyses and models, Windows laptop visualizes in Power BI.
  Analysis = asking questions of the data; visualization = presenting the answers.

- **Visualization: leaning free Power BI Desktop on the Windows laptop. Not final.**
  The desktop VM is too small for it. Route: the Pi exports gold tables as parquet
  (write to a temp name, then rename) into a read-only Samba share (e.g. `\\PI_HOST\gold`);
  Power BI's Parquet connector loads them in Import mode. DuckDB ODBC is the fallback.
  Free license: Desktop needs no license; the service only publishes to My workspace and
  can't share. DAX measures should reproduce the MetricFlow metrics (0002), not replace
  them. Alternatives weighed: Superset, Metabase, Evidence.dev.

- **Transformation decided:** dbt Core on DuckDB, bronze/silver/gold, with a
  Fabric-to-open-source mapping. See `decisions/0004-dbt-core-on-duckdb-medallion.md`.

- **nflverse access decided:** DuckDB `read_parquet()` on the release URLs, nflreadpy as
  the fallback. (`nfl_data_py` is deprecated and archived since Sept 2025.)

- **New requirement: track Sleeper's projected points all season** and look for teams that
  over- or underperform projections depending on matchup and weather. Notes:
  - Sleeper projections aren't in the official API. The undocumented read-only endpoint
    `api.sleeper.app/projections/nfl/<season>/<week>` takes any season and week, but it's
    unconfirmed which projection a past week returns (probably the final pre-game one).
  - Plan (recommended, not yet confirmed): backfill past weeks once, then snapshot daily
    Tue–Sun morning with the fetch time, like the odds. Read-only GETs fit 0001. Keep the
    fetcher isolated, since an undocumented endpoint is the likeliest thing to break.
  - Analysis: actual minus projected points by team, opponent, roof and weather buckets
    first; then a model that shrinks team effects toward zero. Test: does weeks 1–8
    over-performance predict weeks 9–17?
  - Needed soon: only a few regular-season weeks left to snapshot this year.

- **Still open:**
  - Odds history: nflverse schedule lines for past seasons + Odds API snapshots from now
    (recommended), pay once for historical odds, or skip until modelling. The Odds API free
    tier (500 credits/month) has no historical odds.
  - Star schema decision 1 (game outcomes split from `dim_game`, recommended) and 2
    (keep inactive-player rows with a status), in `notes/modeling/`.
  - Tailscale; Samba share for Power BI.

## 2026-12-13

- **Pi setup finished** (phase 00/01 "set up now" list):
  - Password SSH off and verified; key-only login.
  - `/srv/data` created. `df -h`: 52G free of 59G on the card.
  - Python venv at `~/venvs/pipeline` with duckdb, dbt-core 1.12.8, dbt-duckdb 1.11.1 and
    nflreadpy. Pinned in `requirements.txt`.

- **First real pull works.** DuckDB read the 2025 play-by-play parquet straight from the
  nflverse GitHub release into `/srv/data/test.duckdb`: 48,771 rows in about 5 seconds,
  even on the SD card. `test.duckdb` is a throwaway; delete it once real ingestion exists.

- **Staying on dbt Core v1, not dbt v2.** dbt printed that v2 is now the default for new
  installs. Checked: v2 (Rust rewrite) supports DuckDB, but CLI-only and without some
  dbt-duckdb features; its bundled DuckDB doesn't load the parquet/httpfs extensions
  without a separate driver; the default v2 download has proprietary parts (the Apache 2.0
  `dbt-oss` is a subset). v1 stays Apache 2.0, 1.13 is its last minor, with patches expected
  for 3-5 years. So: pin `dbt-core<1.14`, write v1 cleanly (no deprecation warnings,
  `--select` not `-m`, `config.meta_get()` for meta) so a later move to v2 is a migration,
  not a rewrite. Fits 0004 as written ("dbt Core").

- **Saving up for a mini PC** (e.g. Intel N100, 16GB RAM, internal NVMe, ~6-10W idle) to
  replace the 4GB Pi as the always-on server, mainly so the project can expand to all
  sports. Keep building on the Pi until then. To keep the move cheap: everything that
  makes the Pi a server lives in the repo (setup script, systemd units, config holding
  `/srv/data`), so migration = run setup on the new box, rsync `/srv/data`, repoint the
  hostname.

- **Stretch idea (2026-12-13): rough team flights.** Team charter planes are publicly
  tracked. Could flight data show whether a trip was rough? Notes before anyone builds it:
  - OpenSky's free REST API keeps flight *tracks* for only 30 days, and the flights-by-
    aircraft query covers at most 2 days per call. Long-term history (their Trino
    database) is for university, government and aviation researchers only. So this only
    works by **capturing going forward**: a weekly job that pulls each team's charter
    tracks within 30 days.
  - Needs each team's charter tail numbers. Those aren't official and change, so the
    mapping would be a hand-kept, versioned table.
  - "Rough" isn't in the data. Turbulence would have to be inferred from altitude and
    speed changes, which is noisy and mostly reflects pilots' choices, not bumps. Pilot
    turbulence reports (PIREPs) along the route might be a better proxy.
  - Value check first: travel distance, time zones, direction and rest (in the star
    schema notes) are cheap and probably carry most of the travel signal. Only chase
    flights if those show a travel effect worth refining.

- **Server update (2026-12-13): the mini PC is now a MINISFORUM UM790 Pro** (Ryzen 9 7940HS,
  32GB DDR5, 512GB NVMe) as a hand-me-down, replacing the N100 plan above. Nothing to buy.
  Same migration path: run setup, rsync `/srv/data`, repoint the hostname.

- **TODO: backups, once bronze exists.** No spending now; not buying any storage.
  - Nightly one-way `rclone copy` (not `sync`, so a deletion or corruption on the server
    never propagates) from the server to my Google Drive.
  - Copy **only the non-redownloadable bronze snapshots**: Sleeper projection snapshots,
    odds snapshots, expert ranking captures. Everything else rebuilds from free sources
    (nflverse etc.), and GitHub already covers the repo.
  - Drive auth is a one-time browser sign-in (`rclone config` / `rclone authorize`), then
    rclone keeps a stored token on the server.
  - Alert via ntfy if the backup job fails.
  - Optional later: the Pi as a second backup target (needs a USB SSD), only once the
    data grows enough to justify it.

- **Idea (2026-12-13): preseason stats for draft projections. Not in bronze v1.**
  nflverse has no preseason data anywhere (checked: schedules `game_type` is only
  REG/WC/DIV/CON/SB; `stats_player` `season_type` is only REG/POST). It would need a new
  source:
  - **Sleeper's undocumented stats endpoint** might accept a preseason season type, like
    the projections endpoint. Easiest to test, since we already call Sleeper. Test from
    the Pi (Sleeper isn't reachable from the chat sandbox).
  - **ESPN's unofficial API** has box scores by season type, preseason included. New
    source, no docs.
  - Modeling caveat: preseason snaps are mostly backups and rookies, so the value is
    likely concentrated in draft-uncertain players (rookies, camp battles). Whether it
    helps is a question for the analysis.

- **Idea (2026-12-13): fan sentiment and its effect on players.** Which teams or players
  have the most upset fans (specific emotions, vitriol), and does it show up in how the
  players perform? Scored locally on my PC.
  - **Sources:** YouTube comments look best, plus independent forums. Forum results may
    say more about the forum than the team. Bluesky's free API is also an option.
  - **Normalize to each audience:** look for *changes* in sentiment within a channel or
    forum, not raw levels across them.
  - **Keep the source on every comment:** channel, down to the specific video.
  - Suggested, not yet decided:
    - Models: `unitary/toxic-bert` for hostility, `SamLowe/roberta-base-go_emotions` for
      emotions. Hand-label 100-200 comments to check which agrees best.
    - Also keep video type, game, team, player, comment time and comment count.
    - Bad games anger fans, so compare players who played similarly badly but got
      different amounts of abuse. Even then it is correlation, not cause.
  - Check before building: YouTube API limits on storing data and deriving metrics, and
    each forum's terms. X costs about $0.005 per post read; Reddit has stopped taking new
    public API requests.

- **Add life events to the timeline (2026-12-13).** Line up player
  performance (and the fan sentiment above) with having a child, marriage or divorce,
  new contracts and team switches.
  - Contracts, trades and weekly rosters are already in the nflverse bronze list.
  - Births, marriages and divorces are the new part. Suggested, not yet decided: a
    hand-kept table with player, event, date, date announced and source link, using
    public announcements only.

- **Idea (2026-12-14): download NFL team logos and player headshots as bronze files.
  Idea only, no code.** nflverse already provides logo and headshot URLs, and the R package
  `nflplotR` uses them to put logos and faces on ggplot charts. Save the image files
  themselves in bronze rather than only keeping the links, since URLs break and old
  logos and photos are history worth keeping.
  - To do: confirm the exact nflverse fields. Likely the team logo/wordmark columns in
    the teams table and `headshot_url` in rosters, but check before building.
  - Caution: logos belong to the NFL and teams, and headshots to the photographers or
    agencies. Fine for personal charts; check the rules before publishing anything widely.

- **Idea (2026-12-14): a Power BI dashboard to share. Gold layer; after the bronze
  review and silver design. Nothing built yet.** Built in free Power BI Desktop and shared
  as a `.pbix` file (import mode, so the data travels inside the file). Built around what
  he's into: players' children, marriages, new contracts, and team/city changes.
  - **Team/city changes:** covered by nflverse rosters plus `trades` (both already in the
    bronze inventory).
  - **New contracts:** nflverse `contracts` (OverTheCap) is already listed in the bronze
    inventory, in the low-priority background group. Confirm it actually gets fetched in v1.
  - **Children and marriages:** not in nflverse at all. Would need a hand-kept, versioned
    table or another source such as Wikidata. Wikidata's coverage and accuracy for NFL
    players is unchecked.

- **Idea (2026-12-14): R (ggplot2) for published static sports charts. Idea only, not a
  build.** Power BI stays the tool to learn and for dashboards; R is for any static charts
  I publish. I have a statistics background and liked R in college.
  - Both read the same shared gold parquet (e.g. via the `arrow` package in R), so no
    pipeline change is needed.

- **Idea (2026-12-14): revenge games. Idea only, no code.** Does a player score more
  fantasy points when facing a former team? A testable hypothesis to check against
  fantasy points, not a claim.
  - Needs player-team history: nflverse weekly rosters (which team each player was on,
    by season and week) plus `trades`, both already in the bronze inventory. From that,
    flag any game where a player faces a team they played for before.
  - Worth separating how they left (traded, released, left in free agency) and how long
    ago, since "revenge" probably fades. Compare against the player's own baseline, not
    league averages.

- **Idea (2026-12-14): "squeaky wheel" games. Idea only, no code.** A player complains
  publicly about their role (targets, carries, snaps) in the week before a game, then
  plays. Do they see more volume or score more? A testable hypothesis to check against
  fantasy points, not a claim.
  - Hard to source. Nothing in nflverse covers player complaints or quotes. Would need
    news articles or social posts, which could tie into the Bluesky/YouTube sentiment
    scoping (https://claude.ai/artifact/HdhKWquHor9zUaw14z4nWU).
  - Likely a hand-curated table to start (player, date, quote or summary, source link),
    or later text-scored from news/social posts. Either way, keep the source on every row.
  - Volume (targets, carries, snap share from nflverse) is the cleaner first check, since
    it reflects whether the team responded, before looking at fantasy points.

## 2026-12-15

- **Done tonight:** Sleeper bronze (PR #25). `ingest/sleeper.py`, backfill on the Pi
  (963 files, ~875 MB, 0 failures; league history back to 2022, projections from 2018),
  and a dbt bronze model per dataset. Map updated (PRs #24, #26). Decision 0007: keep all
  the data a source serves unless it's expensive.

- **TODO, next session: weather and the stadium location reference.** Full plan in
  `notes/weather-plan.md`: what's already decided, nine decisions to walk through one at a
  time, facts to check first, and the order of work.
  - [ ] Decisions 1–4, then `seeds/stadiums.csv` + `seeds/team_home_stadium.csv` and a
        test that fails if any game's stadium is missing.
  - [ ] Decisions 5–9, then `ingest/open_meteo.py` with tests; run a snapshot and the
        2024+ backfill on the Pi.
  - [ ] Bronze weather models (`dbt/models/bronze/weather/`), update the map and
        `notes/bronze-inventory.md`, record decision 0009.
  - Then: systemd timers, including the offseason pause.

- **Data dictionary gaps, to review later (Jake, 2026-12-15).** Datasets with no published
  data dictionary, so their columns have no descriptions yet:
  - nflverse `teams` (team names, colours, logos): nflreadr has no dictionary for it.
  - nflverse `pfr_advstats_rush`, `pfr_advstats_rec`, `pfr_advstats_def`: nflreadr's
    `pfr_passing` dictionary covers only the passing file.
  - Sleeper `projections`: the endpoint is undocumented, so its rows in
    `dbt/seeds/bronze/nfl/dictionary_sleeper.csv` are marked `inferred` (named from
    Sleeper's stat codes). Check them against real files on the Pi.
  - Columns that exist in a dataset but are missing from its nflverse dictionary (nflverse
    adds columns faster than it documents them). Only checkable on the Pi: compare
    `describe` of each dataset with `brz_nflverse__dictionaries`.
  - Weather (Open-Meteo) when it is declared: copy its variable list with units then.
  Options when we review: hand-write entries in a seed, or leave them and note "no
  dictionary" in the lookup table.
  - **Work item (Jake, 2026-12-17): describe every column before it moves to silver or
    gold.** Separate from building silver; do it first. "Leave them undescribed" is off the
    table. A column with no description doesn't get used in a silver or gold model until it
    has one. The 2026-12-17 check (`tools/bronze_schema.py` on the Pi) found 185 nflverse
    bronze columns with no description, listed below; plus the Sleeper `inferred` rows
    above. Likely shape: a hand-written seed like `dictionary_sleeper.csv`, feeding the same
    doc blocks through `tools/dictionary_docs.py`. Done when no column in
    `_models_nflverse.yml` lacks a description (and a check enforces it, governance track).
    - `teams` (16): every column except `_source_file`.
    - `player_stats` and `team_stats` (36 each, same names): `game_id`; `passing_10/16/20/40`,
      `rushing_10/12/20/40`, `receiving_10/16/20/40` (plays of N+ yards, presumably);
      `def_punt_blocks`, `def_pat_blocks`, `def_fg_blocks`, `def_2pt_atts`, `def_2pt_made`;
      `fumbles_forced_by_opp`, `fumbles_not_forced`, `fumbles_out_of_bounds`,
      `fumbles_total`, `fumbles_lost_total`; punting `pt_att`, `pt_blocked`, `pt_long`,
      `pt_yards`, `pt_inside_20`, `pt_out_of_bounds`, `pt_downed`, `pt_touchback`,
      `pt_fair_caught`, `pt_returned`, `pt_return_yards`, `pt_return_tds`, `pt_net_yards`.
    - `pfr_advstats_pass` (18 of 25): nflreadr's `pfr_passing` dictionary describes the
      season file, not this per-game file: `game_id`, `pfr_game_id`, `week`, `game_type`,
      `opponent`, `pfr_player_name`, `pfr_player_id`, `passing_drops`, `passing_drop_pct`,
      `receiving_drop`, `receiving_drop_pct`, `passing_bad_throws`, `passing_bad_throw_pct`,
      `times_sacked`, `times_pressured_pct`, `def_times_blitzed`, `def_times_hurried`,
      `def_times_hitqb`.
    - `pfr_advstats_rush` (16), `pfr_advstats_rec` (17), `pfr_advstats_def` (29): every
      column (no dictionary).
    - `depth_charts` (14): the 2012–2024 format's columns (`season`, `club_code`, `week`,
      `game_type`, `depth_team`, `last_name`, `first_name`, `football_name`, `formation`,
      `jersey_number`, `position`, `elias_id`, `depth_position`, `full_name`); nflverse's
      dictionary now describes only the 2025+ format.
    - `snap_counts` (2): `snap_id`, `gsis_id` (the `_new` files' extra columns).
    - `injuries` (1): `game_type`.

- **Someday idea (2026-12-15): teach the build. Idea only, nothing built.** I have a
  passion for teaching, and this project could become teaching material.
  - **Blog or video series** on the HowardDB build, one phase per post: start with the
    Pi setup and the bronze layer, then silver, gold and dashboards as they happen.
  - **A course or workshop**, "build a personal data platform", aimed at analysts moving
    into data engineering.
  - **Later: freelance data work** for small businesses, with the public repo and the
    course as the portfolio.
  - This is part of why the map (`guides/howarddb-map.html`) and the guides should stay
    clear and current: they double as teaching material. Any teaching content uses the
    public repo only, under its no-personal-details rule.

## 2026-12-17

- **Done:** a bronze model for every nflverse dataset (28 views, `brz_nflverse__*`), written
  from `tools/bronze_schema.py` (the real columns, run on the Pi) and test-built on the Pi
  into a throwaway database: 94 of 94 models and tests pass, every column of every view reads.
  Facts found on the way, kept in `_models_nflverse.yml`:
  - Keys that repeat in nflverse's own files (no unique test): officials, snap_counts
    `snap_id`, rosters_weekly, injuries (2 rows), ff_opportunity, trades, contracts;
    player_stats has ~300 rows with no `player_id`.
  - depth_charts changed format in 2025 (ESPN-based columns); only `gsis_id` and `season`
    span both. Silver merges them.
  - ff_playerids writes missing values as the text `NA`; bronze nulls them.
  - The nflverse dictionaries lag the data: player_stats/team_stats `passing_10`, `pt_*`,
    `fumbles_*` etc. and most of the per-game pfr_advstats_pass columns have no description.

- **TODO on the Pi (as `PIPELINE_USER`; all done 2026-12-17, dbt build 137/137):**
  - [x] `git pull` once the PR is merged, then `dbt build` so the views exist in the real database.
  - [x] Install `requirements.txt` into the pipeline venv: `rdata` was missing, so
        `ingest/nflverse_dictionaries.py` has never saved into `/srv/data` and
        `brz_nflverse__dictionaries` / `slv_nfl__field_dictionary` are empty there.
  - [x] Then `python -m ingest.nflverse_dictionaries fetch`.
