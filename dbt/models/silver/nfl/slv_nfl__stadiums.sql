-- One row per nflverse stadium_id: how nflverse names and uses it, joined to its place
-- (coordinates, roof, surface, capacity...). Several stadium_ids can share one place
-- (Allianz Arena is GER00 and MUN01). Per-game corrections (a London game filed under
-- JAX00, the Bills' 2026 move) are not applied here: see notes in the places seed.

with games as (
    select
        stadium_id,
        arg_max(stadium, gameday)                         as stadium_name,
        string_agg(distinct stadium, ' / ' order by stadium) as names_used,
        min(season)                                       as first_season,
        max(season)                                       as last_season,
        count(*)                                          as games
    from {{ ref('brz_nflverse__schedules') }}
    group by stadium_id
)

select
    m.stadium_id,
    g.stadium_name,
    g.names_used,
    g.first_season,
    g.last_season,
    g.games,
    m.place_id,
    p.wikidata_id,
    p.name          as place_name,
    p.latitude,
    p.longitude,
    p.roof_type,
    p.surface,
    p.capacity,
    p.opened_on,
    p.closed_on,
    p.demolished_on,
    p.located_in,
    p.country
from {{ ref('nfl_stadium_places') }} m
left join games g using (stadium_id)
left join {{ ref('slv_reference__places') }} p using (place_id)
