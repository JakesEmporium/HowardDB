-- Thin bronze model over nflverse ff_rankings: every column, cast only where needed.
-- Columns and casts from tools/bronze_schema.py, run on the Pi 2026-12-17.
select
    fp_page,
    page_type,
    player,
    id,
    pos,
    team,
    ecr,
    sd,
    best,
    worst,
    mergename,
    tm,
    sportsdata_id,
    player_filename,
    yahoo_id,
    cbs_id,
    player_owned_avg,
    player_owned_espn,
    player_owned_yahoo,
    player_image_url,
    player_square_image_url,
    rank_delta,
    ecr_type,
    cast(scrape_date as date)   as scrape_date,
    filename as _source_file
from {{ source('nflverse', 'ff_rankings') }}
