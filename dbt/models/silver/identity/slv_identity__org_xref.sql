-- The org cross-reference: every source ID we know for each org, one row per ID, in the
-- same columns as the person cross-reference (decision 0013). Persisted the same way
-- (db/registry_org_xref.parquet), so first_seen survives.
--
-- NBA teams so far (decision 0014):
--   espn_team_id        ESPN's team ID, the anchor (exact_id)
--   espn_abbreviation   ESPN's abbreviation (GS, NY...)
--   sleeper_team        Sleeper's abbreviation (GSW, NYK...): the same as ESPN's unless
--                       seed nba_team_abbreviations says otherwise (override)
{{ config(
    materialized='incremental',
    incremental_strategy='delete+insert',
    unique_key='_rewrite',
    full_refresh=false,
    post_hook="{{ save_registry('org_xref') }}"
) }}

with previous as (
    {{ previous_registry('org_xref', "
    select
        cast(null as bigint)      as org_key,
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

teams as (
    select r.org_key, t.*,
           a.espn_abbreviation is not null as abbreviation_differs
    from {{ ref('slv_nba__teams') }} t
    join {{ ref('slv_identity__org_registry') }} r
        on r.anchor_id_type = 'espn_team_id' and r.anchor_id_value = t.espn_team_id
    left join {{ ref('nba_team_abbreviations') }} a on a.espn_abbreviation = t.espn_abbreviation
),

current_rows as (
    select org_key, 'espn' as source, 'espn_team_id' as id_type, espn_team_id as id_value,
           first_seen, last_seen, 'exact_id' as match_method, 'espn' as matched_by,
           'espn.teams' as traced_dataset, _source_file as traced_file, last_seen as traced_fetched_at
    from teams
    union all
    select org_key, 'espn', 'espn_abbreviation', espn_abbreviation,
           first_seen, last_seen, 'exact_id', 'espn',
           'espn.teams', _source_file, last_seen
    from teams
    union all
    select org_key, 'sleeper', 'sleeper_team', sleeper_abbreviation,
           first_seen, last_seen,
           case when abbreviation_differs then 'override' else 'exact_id' end,
           case when abbreviation_differs then 'override' else 'same_abbreviation' end,
           case when abbreviation_differs then 'seed.nba_team_abbreviations' else 'espn.teams' end,
           case when abbreviation_differs then 'nba_team_abbreviations.csv' else _source_file end,
           case when abbreviation_differs then null else last_seen end
    from teams
),

previous_by_id as (
    select source, id_type, id_value,
           min(first_seen) as first_seen, max(last_seen) as last_seen,
           min(recorded_at) as recorded_at
    from previous
    group by all
)

select
    c.org_key, c.source, c.id_type, c.id_value,
    least(c.first_seen, p.first_seen)                       as first_seen,
    greatest(c.last_seen, p.last_seen)                      as last_seen,
    c.match_method, c.matched_by, c.traced_dataset, c.traced_file, c.traced_fetched_at,
    coalesce(p.recorded_at, timestamptz '{{ run_started_at.isoformat() }}') as recorded_at,
    1                                                       as _rewrite
from current_rows c
left join previous_by_id p using (source, id_type, id_value)

union all

-- Kept from before: IDs no source shows any more.
select p.org_key, p.source, p.id_type, p.id_value, p.first_seen, p.last_seen,
       p.match_method, p.matched_by, p.traced_dataset, p.traced_file, p.traced_fetched_at,
       p.recorded_at, 1
from previous p
where not exists (
    select 1 from current_rows c
    where c.source = p.source and c.id_type = p.id_type and c.id_value = p.id_value
)
