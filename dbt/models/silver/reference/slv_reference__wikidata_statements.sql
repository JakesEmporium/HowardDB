-- Every fact Wikidata holds about each place, one row per statement, latest saved copy
-- only, labelled with what its property means. The long, self-describing table: anything
-- not picked out into slv_reference__places is still here, e.g.
--   select property_label, value_item_label, value_number, value_date
--   from silver_reference.slv_reference__wikidata_statements where wikidata_id = 'Q860790'
-- Values come in one column per Wikidata value type; the others are null.

with latest as (
    select *
    from {{ ref('brz_wikidata__entities') }}
    qualify row_number() over (partition by requested_id order by fetched_at desc) = 1
),

claims as (
    select wikidata_id, fetched_at, entity, unnest(json_keys(entity, '$.claims')) as property_id
    from latest
),

statements as (
    select
        wikidata_id, fetched_at, property_id,
        unnest(cast(json_extract(entity, '$.claims.' || property_id) as json[])) as st
    from claims
),

properties as (
    select property_id, label_en, description_en, datatype
    from {{ ref('brz_wikidata__properties') }}
    qualify row_number() over (partition by property_id order by fetched_at desc) = 1
),

item_labels as (
    select wikidata_id, label_en from {{ ref('brz_wikidata__linked_labels') }}
    qualify row_number() over (partition by wikidata_id order by fetched_at desc) = 1
),

flat as (
    select
        s.wikidata_id,
        s.property_id,
        json_extract_string(st, '$.id')                         as statement_id,
        json_extract_string(st, '$.rank')                       as statement_rank,
        json_extract_string(st, '$.mainsnak.snaktype')          as snak_type,
        json_extract_string(st, '$.mainsnak.datavalue.type')    as value_type,
        json_extract(st, '$.mainsnak.datavalue.value')          as v,
        json_extract(st, '$.qualifiers')                        as qualifiers,
        json_extract_string(st, '$.qualifiers.P585[0].datavalue.value.time') as pit,
        json_extract_string(st, '$.qualifiers.P580[0].datavalue.value.time') as st_time,
        json_extract_string(st, '$.qualifiers.P582[0].datavalue.value.time') as en_time,
        s.fetched_at
    from statements s
)

select
    f.wikidata_id,
    f.property_id,
    p.label_en                                                        as property_label,
    p.description_en                                                  as property_description,
    p.datatype                                                        as property_datatype,
    f.statement_id,
    f.statement_rank,
    f.snak_type,
    f.value_type,
    case when f.value_type = 'wikibase-entityid' then json_extract_string(f.v, '$.id') end as value_item_id,
    il.label_en                                                       as value_item_label,
    case f.value_type
        when 'string' then json_extract_string(f.v, '$')
        when 'monolingualtext' then json_extract_string(f.v, '$.text')
    end                                                               as value_text,
    case when f.value_type = 'quantity' then cast(json_extract_string(f.v, '$.amount') as double) end as value_number,
    case when f.value_type = 'quantity' then nullif(regexp_extract(json_extract_string(f.v, '$.unit'), '(Q[0-9]+)$', 1), '') end as value_unit_id,
    case when f.value_type = 'time' then {{ wd_date("json_extract_string(f.v, '$.time')") }} end as value_date,
    case when f.value_type = 'time' then cast(json_extract_string(f.v, '$.precision') as integer) end as value_date_precision,
    case when f.value_type = 'globecoordinate' then cast(json_extract_string(f.v, '$.latitude') as double) end as value_latitude,
    case when f.value_type = 'globecoordinate' then cast(json_extract_string(f.v, '$.longitude') as double) end as value_longitude,
    {{ wd_date('f.pit') }}                                            as point_in_time,
    {{ wd_date('f.st_time') }}                                        as start_time,
    {{ wd_date('f.en_time') }}                                        as end_time,
    f.v                                                               as value_json,
    f.qualifiers,
    f.fetched_at
from flat f
left join properties p using (property_id)
left join item_labels il on il.wikidata_id = case when f.value_type = 'wikibase-entityid' then json_extract_string(f.v, '$.id') end
