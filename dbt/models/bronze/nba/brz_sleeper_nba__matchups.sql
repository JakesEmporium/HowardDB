-- Same shape as the NFL model of the same name (bronze/nfl), over the NBA files.
-- Thin bronze model: one row per team per league, season, week and fetch.
-- Lineups and per-player points stay JSON for silver.
select
    league                                    as league_id,
    cast(season as integer)                   as season,
    cast(week as integer)                     as week,
    {{ jcast('roster_id', 'integer') }}       as roster_id,
    {{ jcast('matchup_id', 'integer') }}      as matchup_id,
    {{ jcast('points', 'double') }}           as points,
    {{ jcast('custom_points', 'double') }}    as custom_points,
    starters,
    starters_points,
    players,
    players_points,
    {{ fetched_at_ts() }}                     as fetched_at,
    filename                                  as _source_file
from {{ source('sleeper_nba', 'matchups') }}
