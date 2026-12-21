-- Thin bronze model: one row per injury entry per saved copy of ESPN's injury list.
-- ESPN gives the athlete ID only inside links and $ref URLs, so it is read from them.
with files as (
    select json, fetched_at, filename
    from {{ source('espn', 'injuries') }}
),

teams as (
    select
        unnest(cast(json -> '$.injuries' as json[]))    as team_json,
        fetched_at,
        filename
    from files
),

entries as (
    select
        team_json ->> '$.id'                            as team_id,
        team_json ->> '$.displayName'                   as team_name,
        unnest(cast(team_json -> '$.injuries' as json[])) as injury_json,
        fetched_at,
        filename
    from teams
)

select
    team_id,
    team_name,
    injury_json ->> '$.id'                              as injury_id,
    coalesce(
        nullif(regexp_extract(cast(injury_json -> '$.athlete' as varchar), '/id/(\d+)', 1), ''),
        nullif(regexp_extract(cast(injury_json -> '$.athlete' as varchar), 'athletes/(\d+)', 1), '')
    )                                                   as athlete_id,
    injury_json ->> '$.athlete.displayName'             as athlete_name,
    injury_json ->> '$.athlete.position.abbreviation'   as position,
    injury_json ->> '$.status'                          as status,
    try_cast(injury_json ->> '$.date' as timestamptz)   as reported_at,
    injury_json ->> '$.type.name'                       as type_name,
    injury_json ->> '$.details.type'                    as injury_type,
    injury_json ->> '$.details.location'                as body_location,
    injury_json ->> '$.details.detail'                  as detail,
    injury_json ->> '$.details.side'                    as side,
    try_cast(left(injury_json ->> '$.details.returnDate', 10) as date) as return_date,
    injury_json ->> '$.details.fantasyStatus.description' as fantasy_status,
    injury_json ->> '$.shortComment'                    as short_comment,
    injury_json ->> '$.longComment'                     as long_comment,
    injury_json,
    {{ fetched_at_ts() }}                               as fetched_at,
    filename                                            as _source_file
from entries
