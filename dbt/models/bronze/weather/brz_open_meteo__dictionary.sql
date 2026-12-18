-- Thin bronze model over the Open-Meteo docs tables: renames the published headers to
-- snake_case, nothing else. Each CSV has its own headers; union_by_name lines them up.
select
    regexp_extract(filename, '([a-z_]+)\.csv$', 1)   as doc_table,
    "Variable"                    as variable,
    "Valid time"                  as valid_time,
    "Unit"                        as unit,
    "Description"                 as description,
    "Parameter"                   as parameter,
    "Format"                      as format,
    "Code"                        as code,
    "Weather Model"               as weather_model,
    "Region"                      as region,
    "National Weather Provider"   as national_weather_provider,
    "Origin Country"              as origin_country,
    "Resolution"                  as resolution,
    "Forecast Length"             as forecast_length,
    "Update frequency"            as update_frequency,
    {{ fetched_at_ts() }}         as fetched_at,
    filename                      as _source_file
from {{ source('open_meteo', 'dictionary') }}
