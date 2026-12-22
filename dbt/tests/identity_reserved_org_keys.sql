-- The hand-picked org keys are in the org registry with the org they were reserved for,
-- and nobody else has them (decisions 0013, 0014).
select s.org_key, s.name, r.label, r.anchor_id_type
from {{ ref('identity_orgs_reserved') }} s
left join {{ ref('slv_identity__org_registry') }} r on r.org_key = cast(s.org_key as bigint)
where r.org_key is null or r.anchor_id_type <> 'reserved' or r.label <> s.name
