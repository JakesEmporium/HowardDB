-- The hand-picked keys are in the registry with the person they were reserved for, and
-- nobody else has them (decision 0013, reserved keys).
select s.person_key, s.name, r.label, r.anchor_id_type
from {{ ref('identity_person_keys_reserved') }} s
left join {{ ref('slv_identity__person_registry') }} r on r.person_key = cast(s.person_key as bigint)
where r.person_key is null or r.anchor_id_type <> 'reserved' or r.label <> s.name
