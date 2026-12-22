-- The person cross-reference: every source ID we know for each person, one row per ID
-- (decision 0013). Same columns for every entity's cross-reference. Persisted like the
-- registry (macros/registry.sql), so first_seen survives files that are overwritten.
--
-- NFL rows so far:
--   nflverse players: gsis_id and the other IDs on the same record (espn, pfr, pff, nfl,
--     esb, otc, smart), all match_method exact_id
--   Sleeper: sleeper_id, tied to a gsis_id by slv_nfl__player_id_matches
-- NBA rows (decision 0014):
--   espn: espn_id (athletes) and espn_coach_id, the registry's anchors (exact_id), plus
--     the ESPN IDs seed nba_player_id_overrides ties to a reserved key (override)
--   Sleeper: sleeper_nba_id (Sleeper's NBA player IDs are a separate list from its NFL
--     ones and can repeat the same numbers), tied to an ESPN ID by slv_nba__player_id_matches
-- An ID seen before but not this run keeps its row, with its old last_seen. A Sleeper ID
-- that is in Sleeper's newest file but no longer maps (a new conflict) loses its row.
-- Rows point at the surviving key when a person was merged.
{{ config(
    materialized='incremental',
    incremental_strategy='delete+insert',
    unique_key='_rewrite',
    full_refresh=false,
    post_hook="{{ save_registry('person_xref') }}"
) }}

with previous as (
    {{ previous_registry('person_xref', "
    select
        cast(null as bigint)      as person_key,
        cast(null as varchar)     as source,
        cast(null as varchar)     as id_type,
        cast(null as varchar)     as id_value,
        cast(null as timestamptz) as first_seen,
        cast(null as timestamptz) as last_seen,
        cast(null as varchar)     as match_method,
        cast(null as varchar)     as matched_by,
        cast(null as varchar)     as traced_dataset,
        cast(null as varchar)     as traced_file,
        cast(null as timestamptz) as traced_fetched_at,
        cast(null as timestamptz) as recorded_at
    where false") }}
),

persons as (
    select
        anchor_id_type,
        anchor_id_value,
        coalesce(merged_into_person_key, person_key) as person_key
    from {{ ref('slv_identity__person_registry') }}
),

players_fetch as (
    select max(fetched_at) as fetched_at
    from {{ ref('brz_fetch_log') }}
    where source = 'nflverse' and dataset = 'players' and status = 'saved'
),

nflverse_ids as (
    select
        p.person_key,
        'nflverse'                          as source,
        u.id_type,
        u.id_value,
        f.fetched_at                        as seen_at,
        'exact_id'                          as match_method,
        'nflverse'                          as matched_by,
        'nflverse.players'                  as traced_dataset,
        n._source_file                      as traced_file,
        f.fetched_at                        as traced_fetched_at
    from {{ ref('brz_nflverse__players') }} n
    join persons p
        on p.anchor_id_type = 'gsis_id' and p.anchor_id_value = n.gsis_id
    cross join players_fetch f
    cross join lateral (
        select * from (values
            ('gsis_id',  n.gsis_id),
            ('espn_id',  cast(n.espn_id as varchar)),
            ('pfr_id',   cast(n.pfr_id as varchar)),
            ('pff_id',   cast(n.pff_id as varchar)),
            ('nfl_id',   cast(n.nfl_id as varchar)),
            ('esb_id',   cast(n.esb_id as varchar)),
            ('otc_id',   cast(n.otc_id as varchar)),
            ('smart_id', cast(n.smart_id as varchar))
        ) as v(id_type, id_value)
    ) u
    where nullif(trim(u.id_value), '') is not null
),

sleeper_seen as (
    select player_id as sleeper_id, min(fetched_at) as first_seen, max(fetched_at) as last_seen
    from {{ ref('brz_sleeper__players') }}
    group by player_id
),

sleeper_ids as (
    select
        p.person_key,
        'sleeper'                           as source,
        'sleeper_id'                        as id_type,
        m.sleeper_id                        as id_value,
        s.first_seen,
        s.last_seen,
        m.match_method,
        m.matched_by,
        m.matched_dataset                   as traced_dataset,
        m.matched_file                      as traced_file,
        m.matched_fetched_at                as traced_fetched_at
    from {{ ref('slv_nfl__player_id_matches') }} m
    join persons p
        on p.anchor_id_type = 'gsis_id' and p.anchor_id_value = m.gsis_id
    join sleeper_seen s using (sleeper_id)
),

-- NBA: which person each ESPN ID is. The registry's own anchors, and the ESPN IDs the
-- override seed ties to reserved keys.
nba_espn as (
    select
        coalesce(merged_into_person_key, person_key)    as person_key,
        anchor_id_type                                  as id_type,
        anchor_id_value                                 as id_value,
        'exact_id'                                      as match_method,
        'espn'                                          as matched_by,
        traced_dataset, traced_file, traced_fetched_at
    from {{ ref('slv_identity__person_registry') }}
    where anchor_source = 'espn'
    union all
    select
        cast(o.person_key as bigint), 'espn_id', o.espn_id, 'override', 'override',
        'seed.nba_player_id_overrides', 'nba_player_id_overrides.csv', null
    from {{ ref('nba_player_id_overrides') }} o
    where o.person_key is not null
),

espn_seen as (
    select athlete_id as id_value, 'espn_id' as id_type, min(fetched_at) as first_seen, max(fetched_at) as last_seen
    from {{ ref('brz_espn__rosters') }}
    group by athlete_id
    union all
    select coach_id, 'espn_coach_id', min(fetched_at), max(fetched_at)
    from {{ ref('brz_espn__coaches') }}
    group by coach_id
),

nba_box_fetch as (
    select max(fetched_at) as fetched_at
    from {{ ref('brz_fetch_log') }}
    where source = 'sportsdataverse' and dataset = 'player_box' and status = 'saved'
),

nba_espn_ids as (
    select
        e.person_key, 'espn' as source, e.id_type, e.id_value,
        coalesce(s.first_seen, (select fetched_at from nba_box_fetch)) as first_seen,
        coalesce(s.last_seen, (select fetched_at from nba_box_fetch))  as last_seen,
        e.match_method, e.matched_by, e.traced_dataset, e.traced_file, e.traced_fetched_at
    from nba_espn e
    left join espn_seen s using (id_type, id_value)
),

sleeper_nba_seen as (
    select player_id as sleeper_nba_id, min(fetched_at) as first_seen, max(fetched_at) as last_seen
    from {{ ref('brz_sleeper_nba__players') }}
    group by player_id
),

sleeper_nba_ids as (
    select
        e.person_key,
        'sleeper'                           as source,
        'sleeper_nba_id'                    as id_type,
        m.sleeper_nba_id                    as id_value,
        s.first_seen,
        s.last_seen,
        m.match_method,
        m.matched_by,
        m.matched_dataset                   as traced_dataset,
        m.matched_file                      as traced_file,
        m.matched_fetched_at                as traced_fetched_at
    from {{ ref('slv_nba__player_id_matches') }} m
    join nba_espn e on e.id_type = 'espn_id' and e.id_value = m.espn_id
    join sleeper_nba_seen s using (sleeper_nba_id)
),

current_rows as (
    select person_key, source, id_type, id_value,
           seen_at as first_seen, seen_at as last_seen,
           match_method, matched_by, traced_dataset, traced_file, traced_fetched_at
    from nflverse_ids
    union all
    select * from sleeper_ids
    union all
    select * from nba_espn_ids
    union all
    select * from sleeper_nba_ids
),

-- One row per ID from before, so an ID listed twice can't multiply from run to run.
previous_by_id as (
    select source, id_type, id_value,
           min(first_seen) as first_seen, max(last_seen) as last_seen,
           min(recorded_at) as recorded_at
    from previous
    group by all
),

-- Sleeper IDs in the newest file that don't map now: an old row for them would be wrong.
unmapped_now as (
    select sleeper_id from {{ ref('slv_nfl__player_id_matches') }} where gsis_id is null
),

unmapped_nba_now as (
    select sleeper_nba_id from {{ ref('slv_nba__player_id_matches') }} where espn_id is null
)

select
    c.person_key,
    c.source,
    c.id_type,
    c.id_value,
    least(c.first_seen, p.first_seen)                       as first_seen,
    greatest(c.last_seen, p.last_seen)                      as last_seen,
    c.match_method,
    c.matched_by,
    c.traced_dataset,
    c.traced_file,
    c.traced_fetched_at,
    coalesce(p.recorded_at, timestamptz '{{ run_started_at.isoformat() }}') as recorded_at,
    1                                                       as _rewrite
from current_rows c
left join previous_by_id p using (source, id_type, id_value)

union all

-- Kept from before: IDs no source shows any more (a renamed or dropped record).
select
    coalesce(r.merged_into_person_key, p.person_key),
    p.source, p.id_type, p.id_value, p.first_seen, p.last_seen,
    p.match_method, p.matched_by, p.traced_dataset, p.traced_file, p.traced_fetched_at,
    p.recorded_at,
    1
from previous p
left join {{ ref('slv_identity__person_registry') }} r on r.person_key = p.person_key
where not exists (
        select 1 from current_rows c
        where c.source = p.source and c.id_type = p.id_type and c.id_value = p.id_value
    )
  and not (p.id_type = 'sleeper_id' and p.id_value in (select sleeper_id from unmapped_now))
  and not (p.id_type = 'sleeper_nba_id' and p.id_value in (select sleeper_nba_id from unmapped_nba_now))
