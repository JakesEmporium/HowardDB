-- Thin bronze model over nflverse pfr_advstats_pass: every column, cast only where needed.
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
    passing_drops,
    passing_drop_pct,
    receiving_drop,
    receiving_drop_pct,
    passing_bad_throws,
    passing_bad_throw_pct,
    times_sacked,
    times_blitzed,
    times_hurried,
    times_hit,
    times_pressured,
    times_pressured_pct,
    def_times_blitzed,
    def_times_hurried,
    def_times_hitqb,
    filename as _source_file
from {{ source('nflverse', 'pfr_advstats_pass') }}
