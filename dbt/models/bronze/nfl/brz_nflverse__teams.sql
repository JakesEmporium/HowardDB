-- Thin bronze model over nflverse teams: every column, cast only where needed.
-- Columns and casts from tools/bronze_schema.py, run on the Pi 2026-12-17.
select
    team_abbr,
    team_name,
    team_id,
    team_nick,
    team_conf,
    team_division,
    team_color,
    team_color2,
    team_color3,
    team_color4,
    team_logo_wikipedia,
    team_logo_espn,
    team_wordmark,
    team_conference_logo,
    team_league_logo,
    team_logo_squared,
    filename as _source_file
from {{ source('nflverse', 'teams') }}
