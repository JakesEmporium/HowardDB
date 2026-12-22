-- Thin bronze model over Sleeper's weekly NBA results (undocumented endpoint): one row
-- per player per game per saved copy. The same columns as the projections model.
-- stats (the real line, with q1_pts, h1_reb... splits and pts_std fantasy points) stays JSON.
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
from {{ source('sleeper_nba', 'stats') }}
