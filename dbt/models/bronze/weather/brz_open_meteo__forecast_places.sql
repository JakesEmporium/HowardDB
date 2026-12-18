-- Thin bronze model: which place each forecast element is, per snapshot.
select
    cast("index" as integer)        as location_index,
    {{ jtext('place_id') }}         as place_id,
    cast(latitude as double)        as requested_latitude,
    cast(longitude as double)       as requested_longitude,
    {{ fetched_at_ts() }}           as fetched_at,
    filename                        as _source_file
from {{ source('open_meteo', 'forecast_places') }}
