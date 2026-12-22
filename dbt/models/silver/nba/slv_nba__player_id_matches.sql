-- Which ESPN athlete (and so which person) each Sleeper NBA player is, and why: one row
-- per Sleeper player in the newest saved copy of Sleeper's NBA player file. Match rules
-- from decision 0014, first that gives an answer:
--   override  the hand-checked seed nba_player_id_overrides wins over everything
--   1 team    the same name on the same team's newest ESPN roster: exactly one candidate
--             on each side (Sleeper's team abbreviation through slv_nba__teams)
--   2 name    for Sleeper players with no team only: the same name as exactly one ESPN
--             athlete in any roster or box score since 2002, not already taken
-- Sleeper sends no ESPN ID for NBA players (checked on the server 2026-12-22), so there
-- is no exact-ID step. A Sleeper player with more than one candidate is a conflict:
-- nothing is picked until an override settles it.

with sleeper as (
    select
        player_id                                   as sleeper_nba_id,
        full_name,
        position,
        team,
        status,
        active,
        injury_status,
        {{ person_name_key('full_name') }}          as name_key,
        fetched_at,
        _source_file
    from {{ ref('brz_sleeper_nba__players') }}
    where fetched_at = (select max(fetched_at) from {{ ref('brz_sleeper_nba__players') }})
),

-- Each team's newest roster copy: who is on it today.
espn_current as (
    select r.athlete_id, r.full_name, r.team_id, r.fetched_at, r._source_file,
           {{ person_name_key('r.full_name') }} as name_key
    from {{ ref('brz_espn__rosters') }} r
    where r.fetched_at = (select max(fetched_at) from {{ ref('brz_espn__rosters') }} x
                          where x.team_id = r.team_id)
),

-- Every ESPN athlete we have a name for, with one file that names them.
espn_people as (
    select athlete_id, {{ person_name_key('any_value(name)') }} as name_key,
           arg_max(dataset, pref) as matched_dataset, arg_max(file, pref) as matched_file
    from (
        select athlete_id, full_name as name, 'espn.rosters' as dataset, _source_file as file, 2 as pref
        from {{ ref('brz_espn__rosters') }}
        union all
        select cast(athlete_id as varchar), athlete_display_name, 'sportsdataverse.player_box',
               _source_file, 1
        from {{ ref('brz_sportsdataverse__player_box') }}
        where athlete_id is not null
    )
    group by athlete_id
),

overrides as (
    select sleeper_nba_id, espn_id
    from {{ ref('nba_player_id_overrides') }}
    where sleeper_nba_id is not null
),

team_candidates as (
    select s.sleeper_nba_id, e.athlete_id, e._source_file, e.fetched_at
    from sleeper s
    join {{ ref('slv_nba__teams') }} t on t.sleeper_abbreviation = s.team
    join espn_current e on e.team_id = t.espn_team_id and e.name_key = s.name_key
    where s.name_key <> ''
      and s.sleeper_nba_id not in (select sleeper_nba_id from overrides)
),

team_matches as (
    select * from team_candidates
    where athlete_id not in (select espn_id from overrides)
    qualify count(*) over (partition by sleeper_nba_id) = 1
        and count(*) over (partition by athlete_id) = 1
),

name_candidates as (
    select s.sleeper_nba_id, p.athlete_id, p.matched_dataset, p.matched_file
    from sleeper s
    join espn_people p on p.name_key = s.name_key
    where s.team is null
      and s.name_key <> ''
      and s.sleeper_nba_id not in (select sleeper_nba_id from overrides)
      and p.athlete_id not in (select espn_id from overrides)
      and p.athlete_id not in (select athlete_id from team_matches)
),

name_matches as (
    select * from name_candidates
    qualify count(*) over (partition by sleeper_nba_id) = 1
        and count(*) over (partition by athlete_id) = 1
),

candidates as (
    select sleeper_nba_id, count(distinct athlete_id) as n
    from (select sleeper_nba_id, athlete_id from team_candidates
          union all
          select sleeper_nba_id, athlete_id from name_candidates)
    group by sleeper_nba_id
),

-- The current season's rosters in my NBA leagues (players, reserve and taxi).
league_rosters as (
    select *
    from {{ ref('brz_sleeper_nba__rosters') }} r
    where r.season = (select max(season) from {{ ref('brz_sleeper_nba__rosters') }})
      and r.fetched_at = (select max(fetched_at) from {{ ref('brz_sleeper_nba__rosters') }} x
                          where x.league_id = r.league_id)
),

rostered as (
    select distinct unnest(
        coalesce(from_json(players, '["varchar"]'), [])
        || coalesce(from_json(reserve, '["varchar"]'), [])
        || coalesce(from_json(taxi, '["varchar"]'), [])
    ) as sleeper_nba_id
    from league_rosters
)

select
    s.sleeper_nba_id,
    s.full_name,
    s.position,
    s.team,
    s.status,
    s.active,
    s.injury_status,
    coalesce(o.espn_id, tm.athlete_id, nm.athlete_id)              as espn_id,
    case
        when o.espn_id is not null      then 'override'
        when tm.athlete_id is not null  then 'name_match'
        when nm.athlete_id is not null  then 'name_match'
    end                                                             as match_method,
    case
        when o.espn_id is not null      then 'override'
        when tm.athlete_id is not null  then 'name_team'
        when nm.athlete_id is not null  then 'name'
    end                                                             as matched_by,
    case
        when o.espn_id is not null      then 'seed.nba_player_id_overrides'
        when tm.athlete_id is not null  then 'espn.rosters'
        when nm.athlete_id is not null  then nm.matched_dataset
    end                                                             as matched_dataset,
    case
        when o.espn_id is not null      then 'nba_player_id_overrides.csv'
        when tm.athlete_id is not null  then tm._source_file
        when nm.athlete_id is not null  then nm.matched_file
    end                                                             as matched_file,
    case when o.espn_id is null and tm.athlete_id is not null then tm.fetched_at end
                                                                    as matched_fetched_at,
    coalesce(c.n, 0)                                                as candidates,
    o.espn_id is null and tm.athlete_id is null and nm.athlete_id is null
        and coalesce(c.n, 0) > 1                                    as is_conflict,
    r.sleeper_nba_id is not null and s.team is not null             as is_must_map,
    r.sleeper_nba_id is not null                                    as is_on_my_roster,
    s.fetched_at                                                    as sleeper_fetched_at,
    s._source_file                                                  as sleeper_file
from sleeper s
left join overrides o       using (sleeper_nba_id)
left join team_matches tm   using (sleeper_nba_id)
left join name_matches nm   using (sleeper_nba_id)
left join candidates c      using (sleeper_nba_id)
left join rostered r        using (sleeper_nba_id)
