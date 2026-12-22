-- Same shape as the NFL model of the same name (bronze/nfl), over the NBA files.
-- Thin bronze model: league members, one row per user per league, season and fetch.
-- metadata holds team_name and the like; it stays JSON for silver.
select
    league                                    as league_id,
    cast(season as integer)                   as season,
    {{ jtext('user_id') }}                    as user_id,
    {{ jtext('display_name') }}               as display_name,
    {{ jcast('is_owner', 'boolean') }}        as is_owner,
    {{ jcast('is_bot', 'boolean') }}          as is_bot,
    {{ jtext('avatar') }}                     as avatar,
    metadata,
    settings,
    {{ fetched_at_ts() }}                     as fetched_at,
    filename                                  as _source_file
from {{ source('sleeper_nba', 'users') }}
