-- Thin bronze model over nflverse injuries: every column, cast only where needed.
-- Columns and casts from tools/bronze_schema.py, run on the Pi 2026-12-17.
select
    cast(season as integer)     as season,
    game_type,
    team,
    cast(week as integer)       as week,
    gsis_id,
    "position",
    full_name,
    first_name,
    last_name,
    report_primary_injury,
    report_secondary_injury,
    report_status,
    practice_primary_injury,
    practice_secondary_injury,
    practice_status,
    date_modified,
    season_type,
    {{ fetched_at_ts() }} as fetched_at,
    filename as _source_file
from {{ source('nflverse', 'injuries') }}
