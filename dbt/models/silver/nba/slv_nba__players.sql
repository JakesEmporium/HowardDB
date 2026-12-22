-- NBA players today: one row per person on an NBA team's newest ESPN roster. Keyed by
-- person_key; join on it, never on a source ID (decision 0013).
--
-- Attribute survivorship (decision 0013: chosen per attribute, written down here):
--   name, position, birth date, jersey  ESPN roster (the newest copy)
--   team                                ESPN roster (the team whose newest roster lists them)
--   ESPN injury status, return date     ESPN injury list, newest copy
--   Sleeper injury status               Sleeper's player file, newest copy, through the
--                                       matched Sleeper ID
-- History of teams is in slv_identity__roles.

with roster as (
    select r.*
    from {{ ref('brz_espn__rosters') }} r
    where r.fetched_at = (select max(fetched_at) from {{ ref('brz_espn__rosters') }} x
                          where x.team_id = r.team_id)
    -- someone on two newest rosters at once (a trade between fetches): the newer copy
    qualify row_number() over (partition by r.athlete_id order by r.fetched_at desc) = 1
),

persons as (
    select id_value as espn_id, person_key
    from {{ ref('slv_identity__person_xref') }}
    where source = 'espn' and id_type = 'espn_id'
),

sleeper as (
    select x.person_key, m.sleeper_nba_id, m.injury_status, m.is_on_my_roster
    from {{ ref('slv_identity__person_xref') }} x
    join {{ ref('slv_nba__player_id_matches') }} m on m.sleeper_nba_id = x.id_value
    where x.id_type = 'sleeper_nba_id'
    qualify row_number() over (partition by x.person_key order by m.is_on_my_roster desc, m.sleeper_nba_id) = 1
),

injuries as (
    select *
    from {{ ref('brz_espn__injuries') }}
    where fetched_at = (select max(fetched_at) from {{ ref('brz_espn__injuries') }})
    qualify row_number() over (partition by athlete_id order by reported_at desc) = 1
),

teams as (
    select anchor_id_value as team_id, org_key
    from {{ ref('slv_identity__org_registry') }}
    where anchor_id_type = 'espn_team_id'
)

select
    p.person_key,
    r.full_name,
    r.first_name,
    r.last_name,
    r.position,
    r.jersey,
    r.birth_date,
    t.org_key                                   as team_org_key,
    tm.espn_abbreviation                        as team,
    r.status                                    as espn_status,
    i.status                                    as espn_injury_status,
    i.return_date                               as espn_return_date,
    i.fantasy_status                            as espn_fantasy_status,
    i.short_comment                             as espn_injury_note,
    s.sleeper_nba_id,
    s.injury_status                             as sleeper_injury_status,
    coalesce(s.is_on_my_roster, false)          as is_on_my_roster,
    r.athlete_id                                as espn_id,
    r.fetched_at                                as roster_fetched_at
from roster r
join persons p on p.espn_id = r.athlete_id
left join teams t on t.team_id = r.team_id
left join {{ ref('slv_nba__teams') }} tm on tm.espn_team_id = r.team_id
left join sleeper s on s.person_key = p.person_key
left join injuries i on i.athlete_id = r.athlete_id
