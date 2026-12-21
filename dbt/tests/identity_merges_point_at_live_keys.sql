-- A merged key points at a survivor that exists and isn't merged itself, so following
-- the pointer once always lands on a live person (decision 0013, merges).
select r.person_key, r.merged_into_person_key
from {{ ref('slv_identity__person_registry') }} r
left join {{ ref('slv_identity__person_registry') }} s on s.person_key = r.merged_into_person_key
where r.merged_into_person_key is not null
  and (s.person_key is null or s.merged_into_person_key is not null)
