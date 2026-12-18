-- Thin bronze model: one row per place per saved copy. The whole record stays JSON in
-- entity; only IDs, English label and description, and revision info are pulled out.
-- wikidata_id can differ from requested_id when Wikidata has merged the item (redirect).
select
    regexp_extract(filename, '(Q[0-9]+)\.json$', 1)                   as requested_id,
    json_extract_string(entity, '$.id')                               as wikidata_id,
    json_extract_string(entity, '$.labels.en.value')                  as label_en,
    json_extract_string(entity, '$.descriptions.en.value')            as description_en,
    cast(json_extract_string(entity, '$.lastrevid') as bigint)        as last_revision_id,
    cast(json_extract_string(entity, '$.modified') as timestamptz)    as modified_at,
    entity,
    {{ fetched_at_ts() }}                                             as fetched_at,
    filename                                                          as _source_file
from (
    select json_extract(json, '$.entities.*')[1] as entity, fetched_at, filename
    from {{ source('wikidata', 'entities') }}
)
