-- Thin bronze model: names and types only, no logic (decision 0004).
select
    cast(fetched_at as timestamptz) as fetched_at,
    domain,
    source,
    dataset,
    url,
    status,
    cast(http_status as integer)    as http_status,
    cast(bytes as bigint)           as bytes,
    sha256,
    cast(row_count as bigint)       as row_count,
    path,
    error,
    extra
from {{ source('pipeline', 'fetch_log') }}
