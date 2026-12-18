-- Thin bronze model over nflverse combine: every column, cast only where needed.
-- Columns and casts from tools/bronze_schema.py, run on the Pi 2026-12-17.
select
    season,
    cast(draft_year as integer)    as draft_year,
    draft_team,
    cast(draft_round as integer)   as draft_round,
    cast(draft_ovr as integer)     as draft_ovr,
    pfr_id,
    cfb_id,
    player_name,
    pos,
    school,
    ht,
    wt,
    forty,
    bench,
    vertical,
    broad_jump,
    cone,
    shuttle,
    filename as _source_file
from {{ source('nflverse', 'combine') }}
