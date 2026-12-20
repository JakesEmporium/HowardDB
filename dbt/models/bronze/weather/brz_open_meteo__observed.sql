-- Thin bronze model: one row per place per game day, the same columns as the forecast
-- model. hourly holds one array per variable plus time (UTC); silver unpacks it to one row per hour. Open-Meteo
-- omits location_id on the first element, so a missing one means index 0.
select
    coalesce(cast(location_id as integer), 0)      as location_index,
    cast(latitude as double)                       as grid_latitude,
    cast(longitude as double)                      as grid_longitude,
    cast(elevation as double)                      as elevation_m,
    cast(utc_offset_seconds as integer)            as utc_offset_seconds,
    hourly_units,
    hourly,
    {{ fetched_at_ts() }}                          as fetched_at,
    filename                                       as _source_file
from {{ source('open_meteo', 'observed') }}
