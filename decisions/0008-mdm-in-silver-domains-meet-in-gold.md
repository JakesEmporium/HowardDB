# 0008. Master data in silver, domains meet in gold

Date: 2026-12-15
Status: Proposed (to be accepted in the PR that adds it)

## Context

Decision 0006 said weather is keyed by place and time, and that "the NFL side joins it to
games in silver". While reworking the build plan into domain-agnostic phases
(`guides/howarddb-map.html`, Build phases view), I raised two points:

- Silver is where systems get matched up (MDM), such as player IDs across Sleeper, ESPN,
  PFR and nflverse. That felt like star-schema work, but the star schema itself belongs to
  gold.
- Weather needs its own silver anyway, and location is core data for every sport, so it
  has to connect to each sport's stadium IDs.

Options considered for where domains get joined:

| Option | For | Against |
|---|---|---|
| (a) Gold joins domains | Each domain's silver is cleaned once and stands on its own; any domain reuses weather the same way | Gold models carry the cross-domain joins |
| (b) NFL silver joins weather (0006 as written) | NFL silver is already "game with weather" | Weather logic ends up inside a sport's silver; NBA and EPL would repeat it |

## Decision

(a), recommended and agreed on 2026-12-15.

- **Silver holds master data (MDM).** Master IDs and crosswalks per entity (players map to
  `gsis_id` for NFL), with a versioned override table and a test that fails on anything
  unmapped. Conformed dimensions are built in silver and reused by gold unchanged.
- **One venue master, shared across domains.** One `venue_id` per place, with lat, lon,
  time zone, elevation, roof and surface. Each sport's own stadium IDs (nflverse
  `stadium_id`, later NBA arenas and EPL grounds) map to it. Weather is fetched and keyed
  by the same places, so two sports in one city share one weather lookup.
- **Each domain's silver stands on its own.** `silver_nfl` keeps each game's join keys
  (venue, kickoff in UTC, `is_exposed`), and `silver_weather` is keyed by place and time.
  Neither joins the other.
- **Domains meet in gold.** Weather and social join NFL facts in gold, on venue and time.
  Gold stays the star schema: facts plus the conformed dimensions from silver.

This supersedes the line in 0006 that the NFL side joins weather to games in silver. The
rest of 0006 stands.

## Consequences

- `notes/weather-plan.md` decision 3 (one shared place list or an NFL-only stadium seed)
  leans to the shared list. The seed's exact shape (file name, columns, which schema the
  venue master lives in) is still decided in that weather session.
- The weather work records its own decisions as 0009 onward.
- The map's flow view and the Build phases view describe silver and gold this way.
