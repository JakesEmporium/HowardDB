-- Thin bronze model over nflverse trades: every column, cast only where needed.
-- Columns and casts from tools/bronze_schema.py, run on the Pi 2026-12-17.
select
    trade_id,
    season,
    trade_date,
    gave,
    received,
    pick_season,
    pick_round,
    pick_number,
    conditional,
    pfr_id,
    pfr_name,
    filename as _source_file
from {{ source('nflverse', 'trades') }}
