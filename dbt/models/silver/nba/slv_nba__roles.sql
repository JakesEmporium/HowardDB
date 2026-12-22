-- NBA roles in the shape of slv_identity__roles, which stacks them with the NFL's
-- (decision 0014; the rules are written in slv_identity__roles). Kept in its own model so
-- the NBA logic stays in the NBA folder. Read slv_identity__roles, not this.

with persons as (
    select x.id_type, x.id_value, x.person_key
    from {{ ref('slv_identity__person_xref') }} x
    where x.source = 'espn' and x.id_type in ('espn_id', 'espn_coach_id')
),

teams as (
    select anchor_id_value as team_id, org_key
    from {{ ref('slv_identity__org_registry') }}
    where anchor_id_type = 'espn_team_id'
),

box as (
    select
        cast(athlete_id as varchar)                 as athlete_id,
        cast(team_id as varchar)                    as team_id,
        cast(season as integer)                     as season,
        cast(game_date as date)                     as game_date,
        _source_file
    from {{ ref('brz_sportsdataverse__player_box') }}
    where athlete_id is not null
      and cast(season_type as integer) in (2, 3, 5)
),

current_season as (
    select max(season) as season from box
),

-- Each team's newest roster: who is on it today.
on_roster_now as (
    select r.athlete_id, r.team_id, r._source_file
    from {{ ref('brz_espn__rosters') }} r
    where r.fetched_at = (select max(fetched_at) from {{ ref('brz_espn__rosters') }} x
                          where x.team_id = r.team_id)
),

seasons as (
    select athlete_id, team_id, season,
           min(game_date) as first_game, max(game_date) as last_game,
           arg_max(_source_file, game_date) as last_file
    from box
    group by all
),

stints as (
    select
        athlete_id, team_id,
        min(season) as start_season, max(season) as end_season,
        min(first_game) as start_date, max(last_game) as last_game,
        arg_max(last_file, season) as traced_file
    from (
        select *, season - row_number() over (partition by athlete_id, team_id order by season) as grp
        from seasons
    )
    group by athlete_id, team_id, grp
),

players_from_box as (
    select
        s.athlete_id, s.team_id, s.start_date,
        case when s.end_season = (select season from current_season) and n.athlete_id is not null
             then null else s.last_game end                         as end_date,
        s.start_season,
        case when s.end_season = (select season from current_season) and n.athlete_id is not null
             then null else s.end_season end                        as end_season,
        false                                                       as dates_estimated,
        'sportsdataverse.player_box'                                as traced_dataset,
        s.traced_file,
        cast(null as timestamptz)                                   as traced_fetched_at
    from stints s
    left join on_roster_now n using (athlete_id, team_id)
),

-- Listed on a roster (any copy) with no box-score stint for that team this season: from
-- the first copy that lists them to the last one, open while they are on the newest copy.
roster_copies as (
    select r.athlete_id, r.team_id, r.fetched_at, r._source_file,
           r.fetched_at = (select max(fetched_at) from {{ ref('brz_espn__rosters') }} x
                           where x.team_id = r.team_id)                as is_newest
    from {{ ref('brz_espn__rosters') }} r
),

players_from_rosters as (
    select
        r.athlete_id, r.team_id,
        cast(min(r.fetched_at) as date)                             as start_date,
        case when bool_or(r.is_newest) then null else cast(max(r.fetched_at) as date) end as end_date,
        (select season from current_season)                         as start_season,
        case when bool_or(r.is_newest) then null else (select season from current_season) end as end_season,
        true                                                        as dates_estimated,
        'espn.rosters'                                              as traced_dataset,
        arg_min(r._source_file, r.fetched_at)                       as traced_file,
        min(r.fetched_at)                                           as traced_fetched_at
    from roster_copies r
    where not exists (
        select 1 from stints s
        where s.athlete_id = r.athlete_id and s.team_id = r.team_id
          and s.end_season = (select season from current_season)
    )
    group by r.athlete_id, r.team_id
),

coach_copies as (
    select c.coach_id, c.team_id, c.fetched_at, c._source_file,
           c.fetched_at = (select max(fetched_at) from {{ ref('brz_espn__rosters') }} x
                           where x.team_id = c.team_id)                as is_newest
    from {{ ref('brz_espn__coaches') }} c
),

coaches as (
    select
        coach_id, team_id,
        cast(min(fetched_at) as date)                               as start_date,
        case when bool_or(is_newest) then null else cast(max(fetched_at) as date) end as end_date,
        (select season from current_season)                         as start_season,
        case when bool_or(is_newest) then null else (select season from current_season) end as end_season,
        true                                                        as dates_estimated,
        'espn.rosters'                                              as traced_dataset,
        arg_min(_source_file, fetched_at)                           as traced_file,
        min(fetched_at)                                             as traced_fetched_at
    from coach_copies
    group by coach_id, team_id
),

player_rows as (
    select * from players_from_box
    union all
    select * from players_from_rosters
)

select
    p.person_key, 'player' as role, t.org_key,
    r.start_date, r.end_date, r.start_season, r.end_season, r.dates_estimated,
    r.traced_dataset, r.traced_file, r.traced_fetched_at
from player_rows r
join persons p on p.id_type = 'espn_id' and p.id_value = r.athlete_id
join teams t on t.team_id = r.team_id

union all

select
    p.person_key, 'head_coach', t.org_key,
    c.start_date, c.end_date, c.start_season, c.end_season, c.dates_estimated,
    c.traced_dataset, c.traced_file, c.traced_fetched_at
from coaches c
join persons p on p.id_type = 'espn_coach_id' and p.id_value = c.coach_id
join teams t on t.team_id = c.team_id
