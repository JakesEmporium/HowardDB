-- The org registry: one row per org_key, ever (decisions 0013, 0014). The same rules as
-- the person registry: a key is handed out once and never changes meaning; persisted, not
-- rebuilt (macros/registry.sql).
--
-- Where orgs come from, in the order keys are handed out:
--   1. reserved keys (seed identity_orgs_reserved): the leagues, NFL 1 and NBA 2
--   2. every team in ESPN's NBA team list, by ESPN team ID, after the highest key so far
-- NFL teams come with the NFL silver teams step, in the same shape.
-- parent_org_key: the org this one belongs to (an NBA team's is the NBA). Set when the
-- key is handed out.
-- No merges yet: the merged_* columns are there so the shape matches the person registry.
{{ config(
    materialized='incremental',
    incremental_strategy='delete+insert',
    unique_key='_rewrite',
    full_refresh=false,
    post_hook="{{ save_registry('org') }}"
) }}

with previous as (
    {{ previous_registry('org', "
    select
        cast(null as bigint)      as org_key,
        cast(null as varchar)     as org_type,
        cast(null as varchar)     as label,
        cast(null as bigint)      as parent_org_key,
        cast(null as varchar)     as anchor_source,
        cast(null as varchar)     as anchor_id_type,
        cast(null as varchar)     as anchor_id_value,
        cast(null as varchar)     as traced_dataset,
        cast(null as varchar)     as traced_file,
        cast(null as timestamptz) as traced_fetched_at,
        cast(null as timestamptz) as recorded_at,
        cast(null as bigint)      as merged_into_org_key,
        cast(null as date)        as merged_on,
        cast(null as varchar)     as merge_reason
    where false") }}
),

reserved as (
    select
        cast(org_key as bigint)                     as org_key,
        org_type,
        name                                        as label,
        cast(null as bigint)                        as parent_org_key,
        'howarddb'                                  as anchor_source,
        'reserved'                                  as anchor_id_type,
        cast(org_key as varchar)                    as anchor_id_value,
        'seed.identity_orgs_reserved'               as traced_dataset,
        'identity_orgs_reserved.csv'                as traced_file,
        cast(null as timestamptz)                   as traced_fetched_at
    from {{ ref('identity_orgs_reserved') }}
),

nba as (
    select cast(org_key as bigint) as org_key
    from {{ ref('identity_orgs_reserved') }}
    where name = 'National Basketball Association'
),

nba_teams as (
    select
        cast(null as bigint)                        as org_key,
        'team'                                      as org_type,
        display_name                                as label,
        (select org_key from nba)                   as parent_org_key,
        'espn'                                      as anchor_source,
        'espn_team_id'                              as anchor_id_type,
        espn_team_id                                as anchor_id_value,
        'espn.teams'                                as traced_dataset,
        _source_file                                as traced_file,
        last_seen                                   as traced_fetched_at
    from {{ ref('slv_nba__teams') }}
    where espn_team_id is not null
),

new_reserved as (
    select * from reserved r
    where not exists (
        select 1 from previous p
        where p.anchor_id_type = r.anchor_id_type and p.anchor_id_value = r.anchor_id_value
    )
),

new_teams as (
    select * from nba_teams n
    where not exists (
        select 1 from previous p
        where p.anchor_id_type = n.anchor_id_type and p.anchor_id_value = n.anchor_id_value
    )
),

highest as (
    select greatest(
        coalesce((select max(org_key) from previous), 0),
        coalesce((select max(org_key) from reserved), 0)
    ) as key
),

added as (
    select * from new_reserved
    union all
    select * replace (
        (select key from highest)
            + row_number() over (order by try_cast(anchor_id_value as integer), anchor_id_value) as org_key
    )
    from new_teams
)

select
    org_key, org_type, label, parent_org_key, anchor_source, anchor_id_type, anchor_id_value,
    traced_dataset, traced_file, traced_fetched_at, recorded_at,
    merged_into_org_key, merged_on, merge_reason,
    1 as _rewrite
from previous

union all

select
    org_key, org_type, label, parent_org_key, anchor_source, anchor_id_type, anchor_id_value,
    traced_dataset, traced_file, traced_fetched_at,
    timestamptz '{{ run_started_at.isoformat() }}'  as recorded_at,
    cast(null as bigint), cast(null as date), cast(null as varchar),
    1
from added
