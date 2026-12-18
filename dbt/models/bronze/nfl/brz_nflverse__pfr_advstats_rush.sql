-- Thin bronze model over nflverse pfr_advstats_rush: every column, cast only where needed.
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
    carries,
    rushing_yards_before_contact,
    rushing_yards_before_contact_avg,
    rushing_yards_after_contact,
    rushing_yards_after_contact_avg,
    rushing_broken_tackles,
    receiving_broken_tackles,
    filename as _source_file
from {{ source('nflverse', 'pfr_advstats_rush') }}
