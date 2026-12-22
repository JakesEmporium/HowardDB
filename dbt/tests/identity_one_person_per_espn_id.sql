-- Each ESPN athlete or coach ID that HowardDB took from ESPN belongs to exactly one
-- person (decisions 0013, 0014).
select id_type, id_value, count(distinct person_key) as persons
from {{ ref('slv_identity__person_xref') }}
where source = 'espn' and id_type in ('espn_id', 'espn_coach_id')
group by id_type, id_value
having count(distinct person_key) > 1
