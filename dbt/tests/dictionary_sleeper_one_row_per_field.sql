-- Fails if a field is listed twice for the same Sleeper dataset in the dictionary seed.
select dataset, field, count(*) as n
from {{ ref('dictionary_sleeper') }}
group by all
having count(*) > 1
