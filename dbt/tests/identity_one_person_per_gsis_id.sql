-- Each gsis_id belongs to exactly one person, and each person has at most one
-- (decision 0013: nflverse players is the base list, one gsis_id is one person).
select 'gsis_id with two persons' as problem, id_value as gsis_id
from {{ ref('slv_identity__person_xref') }}
where id_type = 'gsis_id'
group by id_value
having count(distinct person_key) > 1

union all

select 'person with two gsis_ids', string_agg(id_value, ', ')
from {{ ref('slv_identity__person_xref') }}
where id_type = 'gsis_id'
group by person_key
having count(distinct id_value) > 1
