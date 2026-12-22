-- Each source ID in the org cross-reference belongs to exactly one org (decision 0014).
select source, id_type, id_value, count(distinct org_key) as orgs
from {{ ref('slv_identity__org_xref') }}
group by source, id_type, id_value
having count(distinct org_key) > 1
