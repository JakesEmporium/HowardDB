-- How well can each Sleeper player be tied to an nflverse gsis_id, and where do the
-- sources disagree? Read-only: it builds temp views and changes nothing in the database.
-- Written 2026-12-21 for silver NFL player identity, before any model is built.
--
-- Run on the server (the database must not be mid-build; hdb opens it read-only):
--   curl -sL https://raw.githubusercontent.com/JakesEmporium/HowardDB/claude/project-thread-dg56yt/tools/player_id_coverage.sql | hdb
-- or from a clone:  hdb < tools/player_id_coverage.sql
--
-- Sources for a Sleeper player's gsis_id, in match-rule order (1 is nflverse players,
-- the gsis_id registry itself, which has no sleeper_id, so it only confirms a gsis_id):
--   2 sleeper : Sleeper's own gsis_id field, newest saved copy of the player file
--   3 ffids   : DynastyProcess ff_playerids, newest saved copy
--   4 rosters : nflverse rosters_weekly, any season (a sleeper_id can map to more than one)
-- Proposed 2026-12-21 after the first run (exact IDs too, but through another ID):
--   5 espn    : Sleeper's espn_id = nflverse players' espn_id (only where that espn_id is one gsis_id)
--   6 rosters_other : Sleeper's espn_id or sportradar_id = rosters_weekly's
--
-- Must-map scope: in any Sleeper projection, or on any roster (players, reserve, taxi) in
-- any saved copy of my leagues' rosters. Team defenses (position DEF) are left out and
-- counted on their own; they wait for silver teams.

.mode box
.maxrows 60

create or replace temp view sl as
select
    player_id                                         as sleeper_id,
    full_name, position, team, status, active,
    nullif(trim(espn_id), '')                         as espn_id,
    nullif(trim(sportradar_id), '')                   as sportradar_id,
    nullif(trim(gsis_id), '')                         as gsis_raw,
    gsis_id                                           as gsis_as_sent
from bronze_nfl.brz_sleeper__players
where fetched_at = (select max(fetched_at) from bronze_nfl.brz_sleeper__players);

create or replace temp view nv as
select distinct gsis_id from bronze_nfl.brz_nflverse__players where gsis_id is not null;

create or replace temp view in_scope as
with proj as (
    select player_id as sleeper_id,
           case when max(try_cast(stats ->> '$.pts_ppr' as double)) > 0
                then 'projection' else 'zero projection' end as why
    from bronze_nfl.brz_sleeper__projections
    group by player_id
),
rost as (
    select distinct unnest(
        coalesce(from_json(players, '["varchar"]'), [])
        || coalesce(from_json(reserve, '["varchar"]'), [])
        || coalesce(from_json(taxi, '["varchar"]'), [])
    ) as sleeper_id, 'league roster' as why
    from bronze_nfl.brz_sleeper__rosters
)
select sleeper_id, string_agg(distinct why, ' + ' order by why) as why
from (from proj union all from rost)
group by sleeper_id;

-- One row per sleeper_id and source that offers a gsis_id.
create or replace temp view offers as
select sleeper_id, 'sleeper' as src, 2 as priority, gsis_raw as gsis_id from sl where gsis_raw is not null
union all
select sleeper_id, 'ffids', 3, gsis_id
from bronze_nfl.brz_nflverse__ff_playerids
where fetched_at = (select max(fetched_at) from bronze_nfl.brz_nflverse__ff_playerids)
  and sleeper_id is not null and gsis_id is not null
union all
select distinct sleeper_id, 'rosters', 4, gsis_id
from bronze_nfl.brz_nflverse__rosters_weekly
where sleeper_id is not null and gsis_id is not null
union all
select s.sleeper_id, 'espn', 5, any_value(p.gsis_id)
from sl s join bronze_nfl.brz_nflverse__players p on cast(p.espn_id as varchar) = s.espn_id
where p.gsis_id is not null
group by s.sleeper_id having count(distinct p.gsis_id) = 1
union all
select distinct s.sleeper_id, 'rosters_other', 6, r.gsis_id
from sl s join bronze_nfl.brz_nflverse__rosters_weekly r
  on cast(r.espn_id as varchar) = s.espn_id or cast(r.sportradar_id as varchar) = s.sportradar_id
where r.gsis_id is not null;

-- Each Sleeper player (newest copy) with what every source says.
create or replace temp view wide as
select
    s.sleeper_id, s.full_name, s.position, s.team, s.status, s.active,
    s.position = 'DEF'                                                      as is_team_defense,
    i.why                                                                   as must_map_because,
    s.gsis_as_sent,
    (select string_agg(distinct gsis_id, ',') from offers o where o.sleeper_id = s.sleeper_id and src = 'sleeper') as g_sleeper,
    (select string_agg(distinct gsis_id, ',') from offers o where o.sleeper_id = s.sleeper_id and src = 'ffids')   as g_ffids,
    (select string_agg(distinct gsis_id, ',') from offers o where o.sleeper_id = s.sleeper_id and src = 'rosters') as g_rosters,
    (select string_agg(distinct gsis_id, ',') from offers o where o.sleeper_id = s.sleeper_id and src = 'espn')    as g_espn,
    (select string_agg(distinct gsis_id, ',') from offers o where o.sleeper_id = s.sleeper_id and src = 'rosters_other') as g_rosters_other,
    (select count(distinct gsis_id) from offers o where o.sleeper_id = s.sleeper_id)                              as distinct_gsis,
    (select arg_min(gsis_id, priority) from offers o where o.sleeper_id = s.sleeper_id)                            as picked_gsis,
    (select arg_min(src, priority) from offers o where o.sleeper_id = s.sleeper_id)                                as picked_from,
    (select min(priority) from offers o where o.sleeper_id = s.sleeper_id)                                         as picked_priority
from sl s
left join in_scope i using (sleeper_id);

.print ''
.print '1. Sleeper players in the newest copy, and how many are must-map'
select
    count(*)                                                       as sleeper_players,
    count(*) filter (is_team_defense)                              as team_defenses,
    count(*) filter (must_map_because is not null and not is_team_defense) as must_map,
    count(*) filter (not is_team_defense and (must_map_because like '%league roster%' or must_map_because like 'projection%' or must_map_because like '%+ projection%')) as must_map_if_points_needed,
    (select count(*) from in_scope where sleeper_id not in (select sleeper_id from sl)) as in_scope_but_missing_from_newest_copy
from wide;

.print ''
.print '2. Coverage per source: how many Sleeper players each source gives a gsis_id (people only, no DEF)'
select
    src,
    count(distinct w.sleeper_id)                                                  as all_players,
    count(distinct w.sleeper_id) filter (w.must_map_because is not null)          as must_map_players,
    count(distinct w.sleeper_id) filter (o.gsis_id not in (select gsis_id from nv)) as gsis_not_in_nflverse_players,
    count(distinct w.sleeper_id) filter (not regexp_full_match(o.gsis_id, '\d{2}-\d{7}')) as gsis_bad_format
from offers o join wide w using (sleeper_id)
where not w.is_team_defense
group by src order by min(priority);

.print ''
.print '3. Waterfall: which source decides each player under the match rules (first that has one)'
select
    coalesce(picked_from, '(unmapped)')                                   as decided_by,
    count(*)                                                              as all_players,
    count(*) filter (must_map_because is not null)                        as must_map_players,
    count(*) filter (must_map_because is not null and active)             as must_map_active,
    count(*) filter (must_map_because like '%league roster%' or regexp_matches(must_map_because, '(^|\+ )projection')) as must_map_if_points_needed,
    count(*) filter (picked_gsis not in (select gsis_id from nv))         as picked_gsis_not_in_nflverse_players
from wide where not is_team_defense
group by all order by min(coalesce(picked_priority, 99));

.print ''
.print '4. Sleeper sent a gsis_id with stray spaces (trimmed above)'
select count(*) as with_spaces from sl where gsis_as_sent <> trim(gsis_as_sent);

.print ''
.print '5. Disagreements: players where the sources give more than one gsis_id'
select
    (g_sleeper is not null and g_ffids is not null and g_sleeper <> g_ffids)           as sleeper_vs_ffids,
    (g_sleeper is not null and g_rosters is not null and g_sleeper <> g_rosters)       as sleeper_vs_rosters,
    (g_ffids is not null and g_rosters is not null and g_ffids <> g_rosters)           as ffids_vs_rosters,
    coalesce(contains(g_sleeper, ',') or contains(g_ffids, ',') or contains(g_rosters, ','), false) as one_source_gives_two,
    distinct_gsis > (select count(distinct gsis_id) from offers o where o.sleeper_id = wide.sleeper_id and src in ('sleeper','ffids','rosters')) as new_sources_add_one,
    count(*)                                         as players,
    count(*) filter (must_map_because is not null)   as must_map_players
from wide where distinct_gsis > 1 and not is_team_defense
group by all order by players desc;

.print ''
.print '5b. The disagreements themselves (must-map first)'
select sleeper_id, full_name, position, team, active, must_map_because,
       g_sleeper, g_ffids, g_rosters, g_espn, g_rosters_other, picked_gsis
from wide where distinct_gsis > 1 and not is_team_defense
order by must_map_because is null, active desc, full_name
limit 60;

.print ''
.print '6. One gsis_id claimed by more than one Sleeper player (after the waterfall)'
select picked_gsis, count(distinct sleeper_id) as sleeper_ids, left(string_agg(distinct sleeper_id || ' ' || full_name || ' (' || coalesce(status, '?') || ')', '; '), 160) as who
from wide where picked_gsis is not null
group by picked_gsis having count(distinct sleeper_id) > 1
order by sleeper_ids desc, picked_gsis
limit 40;

.print ''
.print '7. Must-map players still unmapped after all sources (only those with projected points or on a league roster)'
select sleeper_id, full_name, position, team, status, active, must_map_because
from wide
where picked_gsis is null and not is_team_defense
  and (must_map_because like '%league roster%' or regexp_matches(must_map_because, '(^|\+ )projection'))
order by position, full_name
limit 60;

.print ''
.print '8. Unmapped must-map players by position'
select position,
       count(*) as players,
       count(*) filter (must_map_because like '%league roster%' or regexp_matches(must_map_because, '(^|\+ )projection')) as with_points_or_rostered
from wide
where picked_gsis is null and must_map_because is not null and not is_team_defense
group by all order by players desc;
