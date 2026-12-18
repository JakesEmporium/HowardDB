-- One row per place: the hand-checked seed (kind, roof_type) plus the few Wikidata facts
-- most uses need. Everything else Wikidata says is in slv_reference__wikidata_statements.
-- Where a property has several statements, the best one wins: preferred rank first, then
-- the most recent (point in time, else start time). Deprecated statements never win.

with best as (
    select *
    from {{ ref('slv_reference__wikidata_statements') }}
    where statement_rank <> 'deprecated' and snak_type = 'value'
    qualify row_number() over (
        partition by wikidata_id, property_id
        order by statement_rank = 'preferred' desc,
                 coalesce(point_in_time, start_time) desc nulls last,
                 statement_id
    ) = 1
),

latest as (
    select * from {{ ref('brz_wikidata__entities') }}
    qualify row_number() over (partition by requested_id order by fetched_at desc) = 1
),

picked as (
    select
        wikidata_id,
        round(max(value_latitude)  filter (property_id = 'P625'), 3) as latitude,
        round(max(value_longitude) filter (property_id = 'P625'), 3) as longitude,
        max(value_date)       filter (property_id = 'P1619')  as opened_on,
        max(value_date)       filter (property_id = 'P571')   as inception_on,
        max(value_date)       filter (property_id = 'P3999')  as closed_on,
        max(value_date)       filter (property_id = 'P576')   as demolished_on,
        max(value_number)     filter (property_id = 'P1083')  as capacity,
        max(point_in_time)    filter (property_id = 'P1083')  as capacity_as_of,
        max(value_item_label) filter (property_id = 'P765')   as surface,
        max(value_item_label) filter (property_id = 'P131')   as located_in,
        max(value_item_label) filter (property_id = 'P17')    as country
    from best
    group by wikidata_id
)

select
    s.place_id,
    s.kind,
    s.wikidata_id,
    coalesce(l.label_en, s.name)            as name,
    l.description_en                        as description,
    p.latitude,
    p.longitude,
    s.roof_type,
    p.surface,
    p.capacity,
    p.capacity_as_of,
    coalesce(p.opened_on, p.inception_on)   as opened_on,
    p.closed_on,
    p.demolished_on,
    p.located_in,
    p.country,
    s.notes,
    l.fetched_at                            as wikidata_fetched_at
from {{ ref('places') }} s
left join latest l on l.requested_id = s.wikidata_id
left join picked p on p.wikidata_id = l.wikidata_id
