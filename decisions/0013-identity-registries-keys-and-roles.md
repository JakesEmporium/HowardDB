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
  them, in the same shape.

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

For NFL players, in order:

1. `gsis_id`: nflverse players is the base list; each `gsis_id` is one person.
2. Sleeper's own `gsis_id` field (trimmed: Sleeper sends some with stray spaces).
3. DynastyProcess `ff_playerids` (`sleeper_id` to `gsis_id`), newest saved copy.
4. nflverse `rosters_weekly` (`sleeper_id` to `gsis_id`).

The override seed `seeds/silver/nfl/nfl_player_id_overrides.csv` wins over all four.
Where a source keeps one row per saved copy, the newest copy is used.

### Attributes

- **Attribute survivorship is chosen per attribute and written down** (name, birth date,
  position...), next to the model that applies it.
- **Attributes that change carry effective start and end dates:** when the value was
  true, not when we fetched it.

### Scope for NFL players

- **Must map:** every person with a Sleeper projection or on a roster in my leagues. A
  test fails on any that are unmapped.
- Retired and college-only Sleeper entries may stay unmapped.
- Sleeper team-defense entries wait for silver teams (orgs).

## Consequences

- `gsis_id` stays the main NFL source ID but is no longer the key; gold dimensions and
  facts carry `person_key`. The star-schema note's open question ("use `gsis_id` directly,
  or a surrogate key?") is answered: a surrogate key.
- Silver places (`place_id`) keeps its current shape for now; Jake will retrofit it to
  this pattern later.
- A persisted registry is the first silver table that `dbt build` can't simply remake
  from `raw/` without losing something, which decision 0012 assumed. How the registries
  survive a rebuild or a lost database is decided in the PR that builds them.
