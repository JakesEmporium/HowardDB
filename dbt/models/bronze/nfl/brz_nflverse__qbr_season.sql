-- Thin bronze model over nflverse qbr_season: every column, cast only where needed.
-- Columns and casts from tools/bronze_schema.py, run on the Pi 2026-12-17.
select
    season,
    season_type,
    game_week,
    team_abb,
    player_id,
    gsis_id,
    name_short,
    rank,
    qbr_total,
    pts_added,
    qb_plays,
    epa_total,
    pass,
    run,
    exp_sack,
    penalty,
    qbr_raw,
    sack,
    name_first,
    name_last,
    name_display,
    headshot_href,
    team,
    qualified,
    filename as _source_file
from {{ source('nflverse', 'qbr_season') }}
