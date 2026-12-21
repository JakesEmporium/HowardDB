-- The person registry: one row per person_key, ever (decision 0013). A key is handed out
-- once and never changes meaning. Persisted, not rebuilt: see macros/registry.sql.
--
-- Where people come from, in the order keys are handed out:
--   1. reserved keys (seed identity_person_keys_reserved): Paul Reed 1, Cade Cunningham 2
--   2. every gsis_id in nflverse players (NFL), in gsis_id order, after the highest key so far
-- Later domains add their own anchors here (an NBA ID for someone not yet known...).
--
-- Merges: a row of the seed identity_person_merges points the old key at the survivor.
-- Nothing is ever deleted.
{{ config(
    materialized='incremental',
    incremental_strategy='delete+insert',
    unique_key='_rewrite',
    full_refresh=false,
    post_hook="{{ save_registry('person') }}"
) }}

with previous as (
    {{ previous_registry('person', "
    select
        cast(null as bigint)      as person_key,
        cast(null as varchar)     as label,
        cast(null as varchar)     as anchor_source,
        cast(null as varchar)     as anchor_id_type,
        cast(null as varchar)     as anchor_id_value,
        cast(null as varchar)     as traced_dataset,
        cast(null as varchar)     as traced_file,
        cast(null as timestamptz) as traced_fetched_at,
        cast(null as timestamptz) as recorded_at,
        cast(null as bigint)      as merged_into_person_key,
        cast(null as date)        as merged_on,
        cast(null as varchar)     as merge_reason
    where false") }}
),

players_fetch as (
    select max(fetched_at) as fetched_at
    from {{ ref('brz_fetch_log') }}
    where source = 'nflverse' and dataset = 'players' and status = 'saved'
),

reserved as (
    select
        cast(person_key as bigint)                  as person_key,
        name                                        as label,
        'howarddb'                                  as anchor_source,
        'reserved'                                  as anchor_id_type,
        cast(person_key as varchar)                 as anchor_id_value,
        'seed.identity_person_keys_reserved'        as traced_dataset,
        'identity_person_keys_reserved.csv'         as traced_file,
        cast(null as timestamptz)                   as traced_fetched_at
    from {{ ref('identity_person_keys_reserved') }}
),

nfl as (
    select
        cast(null as bigint)                        as person_key,
        display_name                                as label,
        'nflverse'                                  as anchor_source,
        'gsis_id'                                   as anchor_id_type,
        gsis_id                                     as anchor_id_value,
        'nflverse.players'                          as traced_dataset,
        _source_file                                as traced_file,
        (select fetched_at from players_fetch)      as traced_fetched_at
    from {{ ref('brz_nflverse__players') }}
    where gsis_id is not null
),

-- Anchors not in the registry yet. Reserved rows keep their own key.
new_reserved as (
    select * from reserved r
    where not exists (
        select 1 from previous p
        where p.anchor_id_type = r.anchor_id_type and p.anchor_id_value = r.anchor_id_value
    )
),

new_nfl as (
    select * from nfl n
    where not exists (
        select 1 from previous p
        where p.anchor_id_type = n.anchor_id_type and p.anchor_id_value = n.anchor_id_value
    )
),

highest as (
    select greatest(
        coalesce((select max(person_key) from previous), 0),
        coalesce((select max(person_key) from reserved), 0)
    ) as key
),

added as (
    select * from new_reserved
    union all
    select * replace (
        (select key from highest) + row_number() over (order by anchor_id_value) as person_key
    )
    from new_nfl
),

all_rows as (
    select
        person_key, label, anchor_source, anchor_id_type, anchor_id_value,
        traced_dataset, traced_file, traced_fetched_at, recorded_at,
        merged_into_person_key, merged_on, merge_reason
    from previous
    union all
    select
        person_key, label, anchor_source, anchor_id_type, anchor_id_value,
        traced_dataset, traced_file, traced_fetched_at,
        timestamptz '{{ run_started_at.isoformat() }}'  as recorded_at,
        cast(null as bigint), cast(null as date), cast(null as varchar)
    from added
)

select
    a.person_key,
    a.label,
    a.anchor_source,
    a.anchor_id_type,
    a.anchor_id_value,
    a.traced_dataset,
    a.traced_file,
    a.traced_fetched_at,
    a.recorded_at,
    coalesce(a.merged_into_person_key, cast(m.survivor_person_key as bigint)) as merged_into_person_key,
    coalesce(a.merged_on, cast(m.merged_on as date))                          as merged_on,
    coalesce(a.merge_reason, m.reason)                                        as merge_reason,
    1                                                                          as _rewrite
from all_rows a
left join {{ ref('identity_person_merges') }} m
    on cast(m.merged_person_key as bigint) = a.person_key
