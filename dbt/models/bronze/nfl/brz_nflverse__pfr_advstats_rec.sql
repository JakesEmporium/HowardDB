-- Thin bronze model over nflverse pfr_advstats_rec: every column, cast only where needed.
-- Columns and casts from tools/bronze_schema.py, run on the Pi 2026-12-17.
select
    game_id,
    pfr_game_id,
    season,
    week,
    game_type,
    team,
    opponent,
    pfr_player_name,
    pfr_player_id,
    rushing_broken_tackles,
    receiving_broken_tackles,
    passing_drops,
    passing_drop_pct,
    receiving_drop,
    receiving_drop_pct,
    receiving_int,
    receiving_rat,
    filename as _source_file
from {{ source('nflverse', 'pfr_advstats_rec') }}
