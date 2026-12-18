-- Thin bronze model: one row per linked item per saved copy (each file holds up to 50).
-- missing is true when Wikidata reports the item deleted.
select
    item_id                                                            as wikidata_id,
    json_extract_string(json, '$.entities.' || item_id || '.labels.en.value')       as label_en,
    json_extract_string(json, '$.entities.' || item_id || '.descriptions.en.value') as description_en,
    json_exists(json, '$.entities.' || item_id || '.missing')          as missing,
    {{ fetched_at_ts() }}                                              as fetched_at,
    filename                                                           as _source_file
from {{ source('wikidata', 'linked_labels') }},
    unnest(json_keys(json, '$.entities')) as t(item_id)
