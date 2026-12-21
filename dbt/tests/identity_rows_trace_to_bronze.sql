-- Every registry, cross-reference and role row says how it got in, and that file really
-- is in bronze (or is the seed it names). Decision 0013, traceability.
with known_files as (
    select distinct 'nflverse.players' as traced_dataset, _source_file as traced_file
    from {{ ref('brz_nflverse__players') }}
    union all
    select distinct 'nflverse.ff_playerids', _source_file from {{ ref('brz_nflverse__ff_playerids') }}
    union all
    select distinct 'nflverse.rosters_weekly', _source_file from {{ ref('brz_nflverse__rosters_weekly') }}
    union all
    select distinct 'sleeper.players', _source_file from {{ ref('brz_sleeper__players') }}
    union all
    select 'seed.nfl_player_id_overrides', 'nfl_player_id_overrides.csv'
    union all
    select 'seed.identity_person_keys_reserved', 'identity_person_keys_reserved.csv'
),

traced as (
    select 'person_registry' as model, cast(person_key as varchar) as row_id, traced_dataset, traced_file
    from {{ ref('slv_identity__person_registry') }}
    union all
    select 'person_xref', id_type || ' ' || id_value, traced_dataset, traced_file
    from {{ ref('slv_identity__person_xref') }}
    union all
    select 'roles', cast(person_key as varchar) || ' ' || role, traced_dataset, traced_file
    from {{ ref('slv_identity__roles') }}
)

select t.*
from traced t
left join known_files k using (traced_dataset, traced_file)
where k.traced_file is null
