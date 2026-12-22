-- Thin bronze model: one row per game per daily scoreboard file. The file for a day is
-- overwritten when it changes, so this is the latest version of each game. Home and away
-- come from each competitor's homeAway; the whole event stays in event_json.
with files as (
    select json, season, filename
    from {{ source('espn', 'scoreboard') }}
),

events as (
    select
        unnest(cast(json -> '$.events' as json[]))      as event_json,
        season,
        filename
    from files
),

games as (
    select
        event_json,
        event_json -> '$.competitions[0]'               as comp,
        season,
        filename
    from events
)

select
    event_json ->> '$.id'                               as game_id,
    cast(season as integer)                             as season,
    try_cast(event_json ->> '$.season.type' as integer) as season_type,
    try_cast(event_json ->> '$.date' as timestamptz)    as starts_at,
    strptime(regexp_extract(filename, 'scoreboard_(\d{8})\.json', 1), '%Y%m%d')::date as scoreboard_date,
    event_json ->> '$.name'                             as game_name,
    event_json ->> '$.shortName'                        as short_name,
    comp ->> '$.venue.id'                               as venue_id,
    comp ->> '$.venue.fullName'                         as venue_name,
    comp ->> '$.venue.address.city'                     as venue_city,
    comp ->> '$.venue.address.state'                    as venue_state,
    cast(comp ->> '$.neutralSite' as boolean)           as neutral_site,
    try_cast(comp ->> '$.attendance' as integer)        as attendance,
    case when comp ->> '$.competitors[0].homeAway' = 'home'
         then comp ->> '$.competitors[0].team.id' else comp ->> '$.competitors[1].team.id' end as home_team_id,
    case when comp ->> '$.competitors[0].homeAway' = 'home'
         then comp ->> '$.competitors[1].team.id' else comp ->> '$.competitors[0].team.id' end as away_team_id,
    try_cast(case when comp ->> '$.competitors[0].homeAway' = 'home'
         then comp ->> '$.competitors[0].score' else comp ->> '$.competitors[1].score' end as integer) as home_score,
    try_cast(case when comp ->> '$.competitors[0].homeAway' = 'home'
         then comp ->> '$.competitors[1].score' else comp ->> '$.competitors[0].score' end as integer) as away_score,
    event_json ->> '$.status.type.name'                 as status,
    cast(event_json ->> '$.status.type.completed' as boolean) as completed,
    event_json,
    filename                                            as _source_file
from games
