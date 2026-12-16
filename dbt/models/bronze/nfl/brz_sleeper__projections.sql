-- Exception to views-by-default (dbt_project.yml): about 1.5 million rows across ~160
-- JSON files of ~5.6 MB. As a view, one scan took 109 s on the Pi (2026-12-15), so this
-- one model is a table, rebuilt by dbt build. Still thin: names and types only.
-- stats (projected stat line, incl. pts_ppr/pts_half_ppr/pts_std) and player stay JSON.
{{ config(materialized='table') }}

select
    cast(season as integer)                   as season,
    cast(week as integer)                     as week,
    {{ jtext('player_id') }}                  as player_id,
    {{ jtext('team') }}                       as team,
    {{ jtext('opponent') }}                   as opponent,
    {{ jtext('game_id') }}                    as game_id,
    {{ jcast('"date"', 'date') }}               as game_date,
    {{ jtext('season_type') }}                as season_type,
    {{ jtext('category') }}                   as category,
    {{ jtext('company') }}                    as company,
    {{ jcast('last_modified', 'bigint') }}    as last_modified_ms,
    {{ jcast('updated_at', 'bigint') }}       as updated_at_ms,
    stats,
    player,
    {{ fetched_at_ts() }}                     as fetched_at,
    filename                                  as _source_file
from {{ source('sleeper', 'projections') }}
