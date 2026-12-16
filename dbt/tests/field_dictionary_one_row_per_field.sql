-- Fails if a field appears twice for one source and dataset in the lookup table.
select source, dataset, field, count(*) as n
from {{ ref('slv_nfl__field_dictionary') }}
group by all
having count(*) > 1
