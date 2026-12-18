-- Thin bronze model: one row per Wikidata property per saved copy: what each field in a
-- place's record means. The whole property record stays JSON in entity.
select
    regexp_extract(filename, '(P[0-9]+)\.json$', 1)                   as requested_id,
    json_extract_string(entity, '$.id')                               as property_id,
    json_extract_string(entity, '$.labels.en.value')                  as label_en,
    json_extract_string(entity, '$.descriptions.en.value')            as description_en,
    json_extract_string(entity, '$.datatype')                         as datatype,
    cast(json_extract_string(entity, '$.modified') as timestamptz)    as modified_at,
    entity,
    {{ fetched_at_ts() }}                                             as fetched_at,
    filename                                                          as _source_file
from (
    select json_extract(json, '$.entities.*')[1] as entity, fetched_at, filename
    from {{ source('wikidata', 'properties') }}
)
