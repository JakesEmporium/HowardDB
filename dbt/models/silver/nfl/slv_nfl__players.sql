-- NFL players: one row per person who holds the NFL player role and played in 1999 or
-- later. Keyed by person_key; join facts on it, never on a source ID (decision 0013).
--
-- Attribute survivorship (decision 0013: chosen per attribute, written down here):
--   names       nflverse players (the league's own record), else Sleeper
--   position    Sleeper, else nflverse players (Jake 2026-12-21: match fantasy football)
--   birth_date  nflverse players, else DynastyProcess ff_playerids (newest copy), else Sleeper
--   draft       nflverse players only
--   seasons     nflverse players (rookie_season, last_season)
-- The *_source columns say which source each value came from.
-- These are today's values. Values that change over a career (team, position, jersey)
-- get their own dated history models later, from rosters_weekly.

with role as (
    select r.person_key, r.start_date, r.end_date
    from {{ ref('slv_identity__roles') }} r
    join {{ ref('identity_orgs_reserved') }} o on cast(o.org_key as bigint) = r.org_key
    where r.role = 'player' and o.name = 'National Football League'
),

ids as (
    select person_key, id_type, id_value
    from {{ ref('slv_identity__person_xref') }}
    where source = 'nflverse' and id_type in ('gsis_id', 'espn_id', 'pfr_id')
),

-- A person can have more than one Sleeper ID (Sleeper keeps "Duplicate Player" rows).
-- The main one: not a duplicate, then must-map, then the newest Sleeper ID.
sleeper as (
    select
        x.person_key,
        x.id_value                                          as sleeper_id,
        count(*) over (partition by x.person_key)           as sleeper_ids
    from {{ ref('slv_identity__person_xref') }} x
    left join {{ ref('slv_nfl__player_id_matches') }} m on m.sleeper_id = x.id_value
    where x.id_type = 'sleeper_id'
    qualify row_number() over (
        partition by x.person_key
        order by coalesce(m.full_name, '') = 'Duplicate Player',
                 coalesce(m.is_must_map, false) desc,
                 try_cast(x.id_value as bigint) desc nulls last
    ) = 1
),

sleeper_attrs as (
    select
        player_id                                           as sleeper_id,
        player_json ->> '$.first_name'                      as first_name,
        player_json ->> '$.last_name'                       as last_name,
        full_name,
        position,
        try_cast(player_json ->> '$.birth_date' as date)    as birth_date
    from {{ ref('brz_sleeper__players') }}
    where fetched_at = (select max(fetched_at) from {{ ref('brz_sleeper__players') }})
),

ffids as (
    select gsis_id, any_value(birthdate) as birth_date
    from {{ ref('brz_nflverse__ff_playerids') }}
    where fetched_at = (select max(fetched_at) from {{ ref('brz_nflverse__ff_playerids') }})
      and gsis_id is not null and birthdate is not null
    group by gsis_id
    having count(distinct birthdate) = 1
)

select
    role.person_key,
    g.id_value                                                      as gsis_id,
    s.sleeper_id,
    e.id_value                                                      as espn_id,
    pfr.id_value                                                    as pfr_id,
    coalesce(n.display_name, sa.full_name)                          as display_name,
    coalesce(n.first_name, sa.first_name)                           as first_name,
    coalesce(n.last_name, sa.last_name)                             as last_name,
    n.football_name,
    n.suffix,
    case when n.display_name is not null then 'nflverse'
         when sa.full_name is not null then 'sleeper' end           as name_source,
    coalesce(sa.position, n."position")                             as position,
    {{ nfl_position_group('coalesce(sa.position, n."position")') }} as position_group,
    case when sa.position is not null then 'sleeper'
         when n."position" is not null then 'nflverse' end          as position_source,
    n."position"                                                    as nflverse_position,
    coalesce(n.birth_date, f.birth_date, sa.birth_date)             as birth_date,
    case when n.birth_date is not null then 'nflverse'
         when f.birth_date is not null then 'dynastyprocess'
         when sa.birth_date is not null then 'sleeper' end          as birth_date_source,
    n.draft_year,
    n.draft_round,
    n.draft_pick,
    n.draft_team,
    n.rookie_season,
    n.last_season,
    role.start_date                                                 as player_since,
    role.end_date                                                   as player_until,
    n.latest_team,
    s.sleeper_ids
from role
join ids g on g.person_key = role.person_key and g.id_type = 'gsis_id'
join {{ ref('brz_nflverse__players') }} n on n.gsis_id = g.id_value
left join ids e   on e.person_key = role.person_key and e.id_type = 'espn_id'
left join ids pfr on pfr.person_key = role.person_key and pfr.id_type = 'pfr_id'
left join sleeper s on s.person_key = role.person_key
left join sleeper_attrs sa on sa.sleeper_id = s.sleeper_id
left join ffids f on f.gsis_id = g.id_value
where n.last_season >= 1999
-- A merged person (two nflverse records) shows once: the record with the latest season.
qualify row_number() over (partition by role.person_key order by n.last_season desc) = 1
