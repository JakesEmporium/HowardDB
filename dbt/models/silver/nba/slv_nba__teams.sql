-- NBA teams as ESPN lists them today, with the abbreviation Sleeper uses for each
-- (seed nba_team_abbreviations, for the six that differ). One row per ESPN team ID, from
-- the newest saved copy of the team list. The org registry gives each its org_key.

with teams as (
    select *
    from {{ ref('brz_espn__teams') }}
    where fetched_at = (select max(fetched_at) from {{ ref('brz_espn__teams') }})
),

first_seen as (
    select team_id, min(fetched_at) as first_seen
    from {{ ref('brz_espn__teams') }}
    group by team_id
)

select
    t.team_id                                               as espn_team_id,
    t.abbreviation                                          as espn_abbreviation,
    coalesce(a.sleeper_abbreviation, t.abbreviation)        as sleeper_abbreviation,
    t.display_name,
    t.short_display_name,
    t.location,
    t.team_name,
    t.is_active,
    f.first_seen,
    t.fetched_at                                            as last_seen,
    t._source_file
from teams t
left join {{ ref('nba_team_abbreviations') }} a on a.espn_abbreviation = t.abbreviation
left join first_seen f using (team_id)
