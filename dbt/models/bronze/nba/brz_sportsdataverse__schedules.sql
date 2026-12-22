-- Thin bronze model over the sportsdataverse NBA schedules: every column as published.
-- Columns get named and cast here once the first files have been looked at on the
-- server (DESCRIBE the source); until then every column passes through.
select
    * exclude (filename),
    filename as _source_file
from {{ source('sportsdataverse', 'schedules') }}
