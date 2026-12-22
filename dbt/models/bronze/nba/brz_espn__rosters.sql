-- Thin bronze model: one row per player per team roster per saved copy. Coaches from the
-- same files are in brz_espn__coaches. The whole athlete object stays in athlete_json.
-- ESPN's NBA roster lists athletes flat; if a file ever groups them ({position, items}),
-- the group's items are read instead. The arrow binds looser than IS NULL in DuckDB,
-- so the extract is in brackets before the null check.
with files as (
    select json, fetched_at, filename
    from {{ source('espn', 'rosters') }}
),

entries as (
    select
        unnest(cast(json -> '$.athletes' as json[]))    as entry,
        json ->> '$.team.id'                            as team_id,
        json ->> '$.season.year'                        as season,
        fetched_at,
        filename
    from files
),

grouped as (
    select unnest(cast(entry -> '$.items' as json[])) as athlete_json, team_id, season, fetched_at, filename
    from entries
    where (entry -> '$.items') is not null
),

athletes as (
    select entry as athlete_json, team_id, season, fetched_at, filename
    from entries
    where (entry -> '$.items') is null
    union all
    select * from grouped
)

select
    -- The team ID comes from the file name when the reply doesn't carry it.
    coalesce(team_id, regexp_extract(filename, 'roster_(\d+)\.json', 1)) as team_id,
    cast(season as integer)                             as season,
    athlete_json ->> '$.id'                             as athlete_id,
    athlete_json ->> '$.uid'                            as athlete_uid,
    athlete_json ->> '$.guid'                           as athlete_guid,
    athlete_json ->> '$.fullName'                       as full_name,
    athlete_json ->> '$.displayName'                    as display_name,
    athlete_json ->> '$.firstName'                      as first_name,
    athlete_json ->> '$.lastName'                       as last_name,
    athlete_json ->> '$.jersey'                         as jersey,
    athlete_json ->> '$.position.abbreviation'          as position,
    try_cast(left(athlete_json ->> '$.dateOfBirth', 10) as date) as birth_date,
    try_cast(athlete_json ->> '$.age' as integer)       as age,
    try_cast(athlete_json ->> '$.height' as double)     as height_in,
    try_cast(athlete_json ->> '$.weight' as double)     as weight_lb,
    try_cast(athlete_json ->> '$.experience.years' as integer) as experience_years,
    athlete_json ->> '$.status.name'                    as status,
    athlete_json -> '$.injuries'                        as injuries,
    athlete_json,
    {{ fetched_at_ts() }}                               as fetched_at,
    filename                                            as _source_file
from athletes
