-- Same shape as the NFL model of the same name (bronze/nfl), over the NBA files.
-- Thin bronze model: Sleeper's most-dropped players over 24 hours, one row per player per fetch.
select
    {{ jtext('player_id') }}                  as player_id,
    {{ jcast('"count"', 'integer') }}           as drop_count,
    {{ fetched_at_ts() }}                     as fetched_at,
    filename                                  as _source_file
from {{ source('sleeper_nba', 'trending_drops') }}
