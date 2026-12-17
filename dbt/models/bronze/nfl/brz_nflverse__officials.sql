-- Thin bronze model over nflverse officials: every column, cast only where needed.
-- Columns and casts from tools/bronze_schema.py, run on the Pi 2026-12-17.
select
    game_id,
    official_name,
    "position",
    jersey_number,
    official_id,
    season,
    season_type,
    week,
    filename as _source_file
from {{ source('nflverse', 'officials') }}
