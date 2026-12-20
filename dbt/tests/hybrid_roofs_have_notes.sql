-- Fails if a hybrid roof has no note saying what is different about it.
select place_id, name
from {{ ref('places') }}
where roof_type = 'hybrid' and coalesce(trim(notes), '') = ''
