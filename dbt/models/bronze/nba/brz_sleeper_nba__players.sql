-- Same shape as the NFL model of the same name (bronze/nfl), over the NBA files.
-- Exception to views-by-default (dbt_project.yml): each copy of Sleeper's player file is
-- one large object keyed by player ID, so it is unpacked here into one row per player
-- per saved copy, and kept as a table. A handful of ID and status fields are pulled out;
-- the whole record stays in player_json for silver.
{{ config(materialized='table') }}

with files as (
    select
        cast(json as map(varchar, json)) as by_id,
        fetched_at,
        filename
    from {{ source('sleeper_nba', 'players') }}
),

players as (
    select
        entry.key   as player_id,
        entry.value as player_json,
        fetched_at,
        filename
    from files, unnest(map_entries(by_id)) as u(entry)
)

select
    player_id,
    player_json ->> '$.full_name'             as full_name,
    player_json ->> '$.position'              as position,
    player_json ->> '$.team'                  as team,
    player_json ->> '$.status'                as status,
    cast(player_json ->> '$.active' as boolean) as active,
    player_json ->> '$.injury_status'         as injury_status,
    player_json ->> '$.espn_id'               as espn_id,
    player_json ->> '$.yahoo_id'              as yahoo_id,
    player_json ->> '$.sportradar_id'         as sportradar_id,
    player_json,
    {{ fetched_at_ts() }}                     as fetched_at,
    filename                                  as _source_file
from players
