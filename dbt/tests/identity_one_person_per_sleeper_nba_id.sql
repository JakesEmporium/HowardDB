-- Each Sleeper NBA player ID belongs to exactly one person (decision 0014).
select id_value as sleeper_nba_id, count(distinct person_key) as persons
from {{ ref('slv_identity__person_xref') }}
where id_type = 'sleeper_nba_id'
group by id_value
having count(distinct person_key) > 1
