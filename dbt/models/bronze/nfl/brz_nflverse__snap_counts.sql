-- Thin bronze model over nflverse snap_counts: every column, cast only where needed.
-- Columns and casts from tools/bronze_schema.py, run on the Pi 2026-12-17.
select
    game_id,
    snap_id,
    pfr_game_id,
    season,
    game_type,
    week,
    player,
    pfr_player_id,
    gsis_id,
    "position",
    team,
    opponent,
    offense_snaps,
    offense_pct,
    defense_snaps,
    defense_pct,
    st_snaps,
    st_pct,
    filename as _source_file
from {{ source('nflverse', 'snap_counts') }}
