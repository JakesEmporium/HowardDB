# 0009. Bluesky is its own domain; the NBA feed is its first topic

Date: 2026-12-19
Status: Proposed (to be accepted in the PR that adds it)

## Context

Decision 0006 planned one `social` domain for "Bluesky and YouTube sentiment". The first
social data will come from Jake's Bluesky feed project, `JakesEmporium/nba-live-feeds`:
a listener that saves NBA posts (all 30 teams) to its own SQLite file, which a howardDB
ingest will read read-only (that project's README, "howardDB integration"). Its first plan
named the data `domain=social/source=bluesky/dataset=pistons_listener` and
`bronze_social.bluesky_pistons_listener`: long, Pistons-only, and not following the
`brz_<source>__<dataset>` model names used everywhere else here.

## Decision

Agreed on 2026-12-19:

- **`bluesky` is a domain** (schema `bronze_bluesky`), replacing the planned `social`
  domain. YouTube, if added, gets its own domain. Bluesky data meets other domains in gold
  (decision 0008).
- Inside it, data is **organized by topic**, using the `source=` level. The first topic is
  **`nba_feed`**. Other Bluesky topics later sit beside it.
- Raw files: `raw/domain=bluesky/source=nba_feed/dataset=<table>/`. Bronze models:
  `brz_nba_feed__<table>`.

| Feed table | Bronze model | Notes |
|---|---|---|
| posts | `brz_nba_feed__posts` | Matched posts: text, author DID, times, reply, language |
| post_matches | `brz_nba_feed__post_matches` | Which phrases matched each post, with points |
| post_teams | `brz_nba_feed__post_teams` | Each post's score per team, and whether an account tier let it in |
| accounts | `brz_nba_feed__accounts` | Tiers per account per team; saved as a weekly snapshot (`fetched_at=`), so tier history is kept |
| tier_changes | `brz_nba_feed__tier_changes` | Every tier move; already a history |

- **Not copied:** the listener's cursor (internal), and ESPN games and rosters, which
  howardDB fetches from ESPN itself into its `nba` domain.
- The accounts table holds Bluesky handles. That is allowed in the data on the server;
  handles never go in this repo (CONTRIBUTING.md).

## Consequences

- `social` is removed from the planned domain lists (README, `notes/bronze-inventory.md`,
  the map); `bluesky` takes its place.
- Open, carried in `notes/open-items.md`: how the ingest carries deleted posts through
  (the feed sets `text` to NULL and fills `deleted_at`; raw here keeps data as fetched).
- The ingest itself is built later, once the feed's tables are final (the feed project's
  step 4b reworks its schema).
