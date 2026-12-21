-- Thin bronze model: one row per coach per team roster file per saved copy, from the
-- coach list in the same files as brz_espn__rosters (ESPN lists the head coach).
with files as (
    select json, fetched_at, filename
    from {{ source('espn', 'rosters') }}
),

coaches as (
    select
        unnest(cast(json -> '$.coach' as json[]))       as coach_json,
        json ->> '$.team.id'                            as team_id,
        json ->> '$.season.year'                        as season,
        fetched_at,
        filename
    from files
)

select
    coalesce(team_id, regexp_extract(filename, 'roster_(\d+)\.json', 1)) as team_id,
    cast(season as integer)                             as season,
    coach_json ->> '$.id'                               as coach_id,
    coach_json ->> '$.firstName'                        as first_name,
    coach_json ->> '$.lastName'                         as last_name,
    try_cast(coach_json ->> '$.experience' as integer)  as experience_years,
    coach_json,
    {{ fetched_at_ts() }}                               as fetched_at,
    filename                                            as _source_file
from coaches
