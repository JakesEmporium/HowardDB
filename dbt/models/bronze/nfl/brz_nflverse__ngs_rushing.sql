-- Thin bronze model over nflverse ngs_rushing: every column, cast only where needed.
-- Columns and casts from tools/bronze_schema.py, run on the Pi 2026-12-17.
select
    season,
    season_type,
    week,
    player_display_name,
    player_position,
    team_abbr,
    efficiency,
    percent_attempts_gte_eight_defenders,
    avg_time_to_los,
    rush_attempts,
    rush_yards,
    avg_rush_yards,
    rush_touchdowns,
    player_gsis_id,
    player_first_name,
    player_last_name,
    player_jersey_number,
    player_short_name,
    expected_rush_yards,
    rush_yards_over_expected,
    rush_yards_over_expected_per_att,
    rush_pct_over_expected,
    filename as _source_file
from {{ source('nflverse', 'ngs_rushing') }}
