-- Which gsis_id (nflverse player) each Sleeper player is, and why: one row per Sleeper
-- player in the newest saved copy of the player file, team defenses left out (they wait
-- for silver teams). Match rules from decision 0013, in order:
--   override  the hand-checked seed nfl_player_id_overrides wins over everything
--   1 dynastyprocess  ff_playerids, newest saved copy
--   2 rosters         nflverse rosters_weekly, any season
--   3 sleeper         Sleeper's own gsis_id field, trimmed
--   4 espn_id / sportradar_id  Sleeper's IDs matched to nflverse players or rosters_weekly
--   5 name            strict name match, only when no step above has a gsis_id
-- Steps 1-4 are exact IDs. When they give more than one gsis_id, nothing is picked
-- (is_conflict): an override must settle it. Only gsis_ids in nflverse players count
-- (older ones look like WIL123456 rather than 00-0012345; both are fine).
-- Everything each step offered is kept in offers, for review.

with sleeper as (
    select
        player_id                                   as sleeper_id,
        full_name,
        position,
        team,
        status,
        nullif(trim(gsis_id), '')                   as gsis_id,
        nullif(trim(espn_id), '')                   as espn_id,
        nullif(trim(sportradar_id), '')             as sportradar_id,
        fetched_at,
        _source_file
    from {{ ref('brz_sleeper__players') }}
    where fetched_at = (select max(fetched_at) from {{ ref('brz_sleeper__players') }})
      and coalesce(position, '') <> 'DEF'
),

nflverse as (
    select gsis_id, display_name, latest_team, position_group,
           cast(espn_id as varchar) as espn_id, _source_file
    from {{ ref('brz_nflverse__players') }}
    where gsis_id is not null
),

ffids as (
    select * from {{ ref('brz_nflverse__ff_playerids') }}
    where fetched_at = (select max(fetched_at) from {{ ref('brz_nflverse__ff_playerids') }})
),

rosters as (
    select
        sleeper_id, gsis_id,
        cast(espn_id as varchar)        as espn_id,
        cast(sportradar_id as varchar)  as sportradar_id,
        season, _source_file
    from {{ ref('brz_nflverse__rosters_weekly') }}
    where gsis_id is not null
),

-- One row per Sleeper player, step and gsis_id offered, with where it came from.
offers as (
    select sleeper_id, 1 as step, 'dynastyprocess' as matched_by, gsis_id,
           'nflverse.ff_playerids' as matched_dataset, _source_file as matched_file,
           fetched_at as matched_fetched_at
    from ffids
    where sleeper_id is not null and gsis_id is not null

    union all
    select sleeper_id, 2, 'nflverse_rosters', gsis_id,
           'nflverse.rosters_weekly', arg_max(_source_file, season), null
    from rosters
    where sleeper_id is not null
    group by sleeper_id, gsis_id

    union all
    select sleeper_id, 3, 'sleeper', gsis_id,
           'sleeper.players', _source_file, fetched_at
    from sleeper
    where gsis_id is not null

    union all
    select s.sleeper_id, 4, 'espn_id', n.gsis_id,
           'nflverse.players', n._source_file, null
    from sleeper s
    join nflverse n on n.espn_id = s.espn_id
    -- only where that ESPN ID names one player in nflverse
    qualify count(*) over (partition by s.sleeper_id) = 1

    union all
    select s.sleeper_id, 4,
           case when r.espn_id = s.espn_id then 'espn_id' else 'sportradar_id' end,
           r.gsis_id, 'nflverse.rosters_weekly', arg_max(r._source_file, r.season), null
    from sleeper s
    join rosters r on r.espn_id = s.espn_id or r.sportradar_id = s.sportradar_id
    group by all
),

valid_offers as (
    select o.* from offers o
    where o.gsis_id in (select gsis_id from nflverse)
),

exact as (
    select
        sleeper_id,
        count(distinct gsis_id)                                  as gsis_ids_offered,
        arg_min(gsis_id, step)                                   as gsis_id,
        arg_min(matched_by, step)                                as matched_by,
        arg_min(matched_dataset, step)                           as matched_dataset,
        arg_min(matched_file, step)                              as matched_file,
        arg_min(matched_fetched_at, step)                        as matched_fetched_at,
        string_agg(distinct matched_by || ' ' || gsis_id, '; ' order by matched_by || ' ' || gsis_id) as offers
    from valid_offers
    group by sleeper_id
),

-- Step 5: strict name match for Sleeper players with no exact ID at all.
name_keys as (
    select
        sleeper_id,
        {{ person_name_key('full_name') }}                       as name_key,
        case when team = 'LAR' then 'LA' else team end           as team,
        case
            when position in ('QB')                              then 'QB'
            when position in ('RB', 'FB')                        then 'RB'
            when position in ('WR')                              then 'WR'
            when position in ('TE')                              then 'TE'
            when position in ('K', 'P', 'LS')                    then 'SPEC'
            when position in ('OL', 'OT', 'OG', 'G', 'T', 'C')   then 'OL'
            when position in ('DL', 'DE', 'DT', 'NT')            then 'DL'
            when position in ('LB', 'ILB', 'OLB', 'MLB')         then 'LB'
            when position in ('DB', 'CB', 'S', 'SS', 'FS')       then 'DB'
        end                                                      as position_group
    from sleeper
    where sleeper_id not in (select sleeper_id from exact)
      and team is not null
),

name_candidates as (
    select
        n.gsis_id,
        {{ person_name_key('n.display_name') }}                  as name_key,
        n.latest_team                                            as team,
        n.position_group,
        n._source_file
    from nflverse n
    -- a gsis_id an exact ID already gave to another Sleeper player is taken
    where n.gsis_id not in (select gsis_id from exact where gsis_ids_offered = 1)
),

name_matches as (
    select k.sleeper_id, c.gsis_id, c._source_file as matched_file
    from name_keys k
    join name_candidates c using (name_key, team, position_group)
    -- exactly one candidate on each side
    qualify count(*) over (partition by k.sleeper_id) = 1
        and count(*) over (partition by c.gsis_id) = 1
),

overrides as (
    select o.sleeper_id, o.gsis_id
    from {{ ref('nfl_player_id_overrides') }} o
),

must_map as (
    select player_id as sleeper_id, 'projection' as why
    from {{ ref('brz_sleeper__projections') }}
    group by player_id
    having max(try_cast(stats ->> '$.pts_ppr' as double)) > 0

    union all
    select distinct unnest(
        coalesce(from_json(players, '["varchar"]'), [])
        || coalesce(from_json(reserve, '["varchar"]'), [])
        || coalesce(from_json(taxi, '["varchar"]'), [])
    ), 'league roster'
    from {{ ref('brz_sleeper__rosters') }}
),

must_map_by_player as (
    select sleeper_id, string_agg(distinct why, ' + ' order by why) as must_map_because
    from must_map
    group by sleeper_id
)

select
    s.sleeper_id,
    s.full_name,
    s.position,
    s.team,
    s.status,
    case
        when o.sleeper_id is not null   then o.gsis_id
        when e.gsis_ids_offered = 1     then e.gsis_id
        when e.sleeper_id is null       then nm.gsis_id
    end                                                          as gsis_id,
    case
        when o.sleeper_id is not null   then 'override'
        when e.gsis_ids_offered = 1     then 'exact_id'
        when nm.gsis_id is not null and e.sleeper_id is null then 'name_match'
    end                                                          as match_method,
    case
        when o.sleeper_id is not null   then 'override'
        when e.gsis_ids_offered = 1     then e.matched_by
        when nm.gsis_id is not null and e.sleeper_id is null then 'name'
    end                                                          as matched_by,
    case
        when o.sleeper_id is not null   then 'seed.nfl_player_id_overrides'
        when e.gsis_ids_offered = 1     then e.matched_dataset
        when nm.gsis_id is not null and e.sleeper_id is null then 'nflverse.players'
    end                                                          as matched_dataset,
    case
        when o.sleeper_id is not null   then 'nfl_player_id_overrides.csv'
        when e.gsis_ids_offered = 1     then e.matched_file
        when nm.gsis_id is not null and e.sleeper_id is null then nm.matched_file
    end                                                          as matched_file,
    case when o.sleeper_id is null and e.gsis_ids_offered = 1 then e.matched_fetched_at end
                                                                 as matched_fetched_at,
    coalesce(e.gsis_ids_offered > 1, false)                      as is_conflict,
    e.offers,
    m.sleeper_id is not null                                     as is_must_map,
    m.must_map_because,
    s.fetched_at                                                 as sleeper_fetched_at,
    s._source_file                                               as sleeper_file
from sleeper s
left join overrides o           using (sleeper_id)
left join exact e               using (sleeper_id)
left join name_matches nm       using (sleeper_id)
left join must_map_by_player m  using (sleeper_id)
