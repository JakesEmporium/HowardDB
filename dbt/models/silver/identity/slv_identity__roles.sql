-- Roles people hold in organisations, with when (decision 0013): one row per person,
-- role and org. "Player" is a role, not a kind of person, so a player who later coaches
-- is one person with two roles.
--
-- So far: role player in the NFL (org_key 1, seed identity_orgs_reserved) for every
-- person from nflverse players. Rebuilt each run from bronze: nothing here is a key.
--
-- Dates are season bounds, from schedules (1999 on): start_date is the first game of
-- the rookie season, end_date the last game (playoffs included) of the last season,
-- null while the player's last season is the current one. Before 1999 there are no
-- schedules, so start_date is 1 September of the season and dates_estimated is true.
-- Team stints (with team org keys) come with silver teams.

with seasons as (
    select
        season,
        min(gameday) filter (game_type = 'REG')   as first_game,
        max(gameday)                              as last_game,
        bool_or(home_score is not null)           as has_played
    from {{ ref('brz_nflverse__schedules') }}
    group by season
),

current_season as (
    select max(season) as season from seasons where has_played
),

players_fetch as (
    select max(fetched_at) as fetched_at
    from {{ ref('brz_fetch_log') }}
    where source = 'nflverse' and dataset = 'players' and status = 'saved'
),

persons as (
    select anchor_id_value as gsis_id,
           coalesce(merged_into_person_key, person_key) as person_key
    from {{ ref('slv_identity__person_registry') }}
    where anchor_id_type = 'gsis_id'
),

nfl_league as (
    select cast(org_key as bigint) as org_key
    from {{ ref('identity_orgs_reserved') }}
    where org_type = 'league' and name = 'National Football League'
)

select
    p.person_key,
    'player'                                                    as role,
    (select org_key from nfl_league)                            as org_key,
    coalesce(s1.first_game, make_date(n.rookie_season, 9, 1))   as start_date,
    case
        when n.last_season >= (select season from current_season) then null
        else coalesce(s2.last_game, make_date(n.last_season + 1, 2, 15))
    end                                                         as end_date,
    n.rookie_season                                             as start_season,
    case when n.last_season < (select season from current_season) then n.last_season end
                                                                as end_season,
    s1.first_game is null
        or (n.last_season < (select season from current_season) and s2.last_game is null)
                                                                as dates_estimated,
    'nflverse.players'                                          as traced_dataset,
    n._source_file                                              as traced_file,
    (select fetched_at from players_fetch)                      as traced_fetched_at
from {{ ref('brz_nflverse__players') }} n
join persons p using (gsis_id)
left join seasons s1 on s1.season = n.rookie_season
left join seasons s2 on s2.season = n.last_season
-- Two nflverse records merged into one person keep one role: the record with the latest
-- last season (rare; none yet).
qualify row_number() over (partition by p.person_key order by n.last_season desc nulls last) = 1
