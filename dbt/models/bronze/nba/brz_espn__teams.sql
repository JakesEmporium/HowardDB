-- Thin bronze model: one row per NBA team per saved copy of ESPN's team list.
-- The whole team object stays in team_json for silver.
with files as (
    select json, fetched_at, filename
    from {{ source('espn', 'teams') }}
),

entries as (
    select
        unnest(cast(json -> '$.sports[0].leagues[0].teams' as json[])) as entry,
        fetched_at,
        filename
    from files
),

teams as (
    select entry -> '$.team' as team_json, fetched_at, filename
    from entries
)

select
    team_json ->> '$.id'                                as team_id,
    team_json ->> '$.uid'                               as team_uid,
    team_json ->> '$.abbreviation'                      as abbreviation,
    team_json ->> '$.displayName'                       as display_name,
    team_json ->> '$.shortDisplayName'                  as short_display_name,
    team_json ->> '$.name'                              as team_name,
    team_json ->> '$.location'                          as location,
    team_json ->> '$.slug'                              as slug,
    team_json ->> '$.color'                             as color,
    team_json ->> '$.alternateColor'                    as alternate_color,
    cast(team_json ->> '$.isActive' as boolean)         as is_active,
    team_json,
    {{ fetched_at_ts() }}                               as fetched_at,
    filename                                            as _source_file
from teams
