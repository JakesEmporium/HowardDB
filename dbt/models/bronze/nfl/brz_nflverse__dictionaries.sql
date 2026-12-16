-- Thin bronze model over the nflverse data dictionaries: one row per field, per
-- dictionary, per saved copy. Names only, no logic.
--
-- nflverse's files don't all use the same column names, and bronze doesn't merge
-- them (that's silver). DuckDB matches names ignoring case, so Field/field and
-- Description/description already line up; the rest stay as their own columns:
--   field_name, field_type, ftn_field_name, field_order  only ftn_charting
--   type                                                 pbp, participation, ff_opportunity
--   data_frame                                           only ff_opportunity (which of its files)
--   status                                               only roster_status (codes, not fields)
--
-- Every saved copy is here, so filter to the latest fetched_at per dictionary for
-- "what does this mean now". The tidy one-table lookup comes in silver.
select
    regexp_extract(filename, 'dictionary_([a-z0-9_]+)\.csv$', 1) as dictionary,
    field,
    description,
    data_type,
    "Type"            as type,
    field_name,
    field_type,
    ftn_field_name,
    "order"           as field_order,
    "Dataframe"       as data_frame,
    status,
    {{ fetched_at_ts() }} as fetched_at,
    filename          as _source_file
from {{ source('nflverse', 'dictionaries') }}
