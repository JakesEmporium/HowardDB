# 0013. Identity: our own keys, registries, cross-references and roles

Date: 2026-12-21
Status: Proposed (to be accepted in the PR that adds it)

## Context

Silver needs one record per real-world thing that several sources name in their own way.
NFL players come first: nflverse calls a player by `gsis_id`, Sleeper by its own player ID,
and ESPN, PFR, Yahoo and others each have one more. Decision 0008 put master data (MDM)
in silver, with an override table and a test that fails on anything unmapped. Until now
the notes assumed `gsis_id` would be the player key (`notes/bronze-inventory.md`,
`notes/modeling/games-and-players-star-schema.md`).

But `gsis_id` is nflverse's ID, not ours: some Sleeper players don't have one yet
(rookies before their first game, practice squad), and people outside the NFL (NBA
players, Premier League players, later anyone on Bluesky) never will. One person can
also show up in more than one domain. So the pattern is set once, for every domain, and
NFL players are its first use. Jake made these calls on 2026-12-21.

## Decision

### Naming

- **A column ending in `_key` is always HowardDB's own surrogate key** (`person_key`,
  `org_key`, `account_key`).
- **A column ending in `_id` always comes from a source and says which one** (`gsis_id`,
  `sleeper_id`, `espn_id`, `pfr_id`). Never a bare `id`.
- **Facts and later models join on `_key` columns,** never on a source `_id`.

### General entities, not sport-specific ones

- `person_key`: people. `org_key`: teams, leagues, later parties or networks.
  `account_key`: social accounts, later.
- **"Player" is a role a person holds,** kept in a roles table: `person_key`, `role`,
  `org_key`, start date, end date. A person can be a player, then a coach; a role row
  says when.
- Build only what a step needs. NFL player identity needs the person registry, its
  cross-reference and the player role; orgs and accounts come with the step that needs
  them, in the same shape. Until the org registry exists, the few org keys a role needs
  are reserved by hand in a seed: `org_key` 1 is the National Football League.

### Registries: keys are assigned once and never regenerated

- Each entity has a **registry**: one row per key, persisted (an incremental model or a
  stored table), never `row_number()` recomputed per run. A key, once handed out, always
  means the same person.
- **Merges never delete.** If two keys turn out to be one person, the old key's row
  points to the survivor (`merged_into_<entity>_key`, when, why). Anything holding the
  old key can follow the pointer.

### One cross-reference per entity, the same columns everywhere

Long format, one row per source ID:

| Column | Meaning |
|---|---|
| `<entity>_key` | our key |
| `source` | who issued the ID (nflverse, sleeper, dynastyprocess, espn...) |
| `id_type` | which ID (`gsis_id`, `sleeper_id`, `pfr_id`...) |
| `id_value` | the ID itself, as text |
| `first_seen`, `last_seen` | first and latest fetch that showed this ID for this key |
| `match_method` | how it was tied to the key: `exact_id`, `override` or `name_match` |

### Traceability

Every registry, cross-reference and role row records how it got in: the source, the
bronze dataset and the fetch or file it came from (`fetched_at`, `_source_file`), and
when. Any row traces back to bronze.

### Match rules (survivorship of IDs)

For NFL players: nflverse players is the base list, and each `gsis_id` in it is one person.
A Sleeper player is tied to a `gsis_id` by the first of these that has one:

1. DynastyProcess `ff_playerids` (`sleeper_id` to `gsis_id`), newest saved copy.
2. nflverse `rosters_weekly` (`sleeper_id` to `gsis_id`).
3. Sleeper's own `gsis_id` field (trimmed: Sleeper sends some with stray spaces).
4. Sleeper's `espn_id` or `sportradar_id`, matched to the same ID in nflverse players or
   `rosters_weekly`.
5. A strict name match (`match_method = name_match`), only when no exact ID exists: the
   same normalised full name, team and position group, with exactly one candidate on
   each side.

A `gsis_id` that isn't in nflverse players doesn't count. Where a source keeps one row per
saved copy, the newest copy is used.

- **The override seed** `seeds/silver/nfl/nfl_player_id_overrides.csv` wins over all of
  them.
- **Sources that disagree need an override.** When two exact-ID steps give different
  `gsis_id`s for one Sleeper player, nothing is picked: a must-map player fails a test
  until an override row settles it; anyone else stays unmapped, with a warning.
- *Why this order:* the first run on the server (2026-12-21, `tools/player_id_coverage.sql`)
  showed that of four disagreements on must-map players, DynastyProcess was right on three
  and Sleeper's field on one. Sleeper had two players' IDs swapped, so even a majority
  vote across sources would have picked wrong; hence overrides, not votes.

### Attributes

- **Attribute survivorship is chosen per attribute and written down** (name, birth date,
  position...), next to the model that applies it. Position comes from Sleeper first, so
  it matches fantasy football (Jake, 2026-12-21).
- **Attributes that change carry effective start and end dates:** when the value was
  true, not when we fetched it.

### Scope for NFL players

- **Must map:** every person with a Sleeper projection above 0 PPR points (in any week),
  or on a roster in my leagues. A test fails on any that are unmapped. (Any projection
  at all was too wide: Sleeper sends all-zero rows for nearly everyone, 9,366 players.)
- Retired and college-only Sleeper entries may stay unmapped.
- Sleeper team-defense entries wait for silver teams (orgs).

### Reserved keys

Some keys are handed out by hand, before any data names the person: a seed of reserved
keys is loaded before anything else. `person_key` 1 is Paul Reed and 2 is Cade
Cunningham (both NBA, chosen by Jake on 2026-12-21); NFL people start after them. When
NBA data arrives, its overrides tie their NBA IDs to these keys. Reserved rows trace to
the seed rather than to bronze.

## Consequences

- `gsis_id` stays the main NFL source ID but is no longer the key; gold dimensions and
  facts carry `person_key`. The star-schema note's open question ("use `gsis_id` directly,
  or a surrogate key?") is answered: a surrogate key.
- Silver places (`place_id`) keeps its current shape for now; Jake will retrofit it to
  this pattern later.
- A persisted registry is the first silver table that `dbt build` can't remake from
  `raw/`, which decision 0012 assumed. So **each registry also writes itself to a Parquet
  file** beside the database (`db/registry_<name>.parquet`) after every build, the
  nightly backup copies those files, and a registry whose table is missing reloads from
  its file. dbt is also told never to full-refresh them.

