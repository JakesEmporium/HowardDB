-- How well do the NBA sources' player IDs line up? Read-only: it builds temp views and
-- changes nothing in the database. Written 2026-12-21 (decision 0014), before any NBA
-- silver model, so the match rules for NBA people are chosen from real counts.
--
-- Run on the server after the NBA fetchers and `dbt build -s bronze_nba` (or the nightly
-- build) have run once; the database must not be mid-build:
--   hdb < tools/nba_id_coverage.sql
--
-- The anchor is ESPN's athlete ID (decision 0014). Questions, in order:
--   1. How many people does each source list?
--   2. Do the sportsdataverse box scores use the same athlete IDs as ESPN's rosters?
--   3. How many Sleeper NBA players carry an ESPN ID, and does it point at the same person?
--   4. For the rest, how many have exactly one strict name match?
--   5. Must-map: everyone on a current ESPN roster, on a roster in my NBA leagues, or on
--      ESPN's injury list. How many of them have no route to an ESPN ID?
--   6. The two reserved people (person_key 1 and 2): their ESPN and Sleeper IDs.

.mode box
.maxrows 60

-- Names compared without case, accents, punctuation or a Jr/Sr/II/III suffix.
create or replace temp macro norm_name(n) as
    regexp_replace(
        regexp_replace(lower(strip_accents(coalesce(n, ''))), '\b(jr|sr|ii|iii|iv|v)\b\.?', '', 'g'),
        '[^a-z]', '', 'g');

-- ESPN: the newest copy of each team's roster.
create or replace temp view espn_roster as
select r.*
from bronze_nba.brz_espn__rosters r
where r.fetched_at = (select max(fetched_at) from bronze_nba.brz_espn__rosters x where x.team_id = r.team_id);

create or replace temp view espn_teams as
select team_id, abbreviation
from bronze_nba.brz_espn__teams
where fetched_at = (select max(fetched_at) from bronze_nba.brz_espn__teams);

create or replace temp view espn_injured as
select distinct athlete_id, athlete_name, team_id
from bronze_nba.brz_espn__injuries
where fetched_at = (select max(fetched_at) from bronze_nba.brz_espn__injuries);

-- Every ESPN athlete we have a name for: rosters (any copy) and box scores (any season).
create or replace temp view espn_people as
select athlete_id, any_value(full_name) as name
from (
    select athlete_id, full_name from bronze_nba.brz_espn__rosters
    union all
    select cast(athlete_id as varchar), athlete_display_name from bronze_nba.brz_sportsdataverse__player_box
)
where athlete_id is not null
group by athlete_id;

create or replace temp view box as
select cast(athlete_id as varchar) as athlete_id, max(season) as last_season, min(season) as first_season
from bronze_nba.brz_sportsdataverse__player_box
where athlete_id is not null
group by all;

-- Sleeper: the newest copy of the NBA player file.
create or replace temp view sl as
select player_id as sleeper_id, full_name, position, team, status, active, injury_status,
       nullif(trim(espn_id), '') as espn_id
from bronze_nba.brz_sleeper_nba__players
where fetched_at = (select max(fetched_at) from bronze_nba.brz_sleeper_nba__players);

-- Sleeper players on a roster in my NBA leagues (newest copy per league).
create or replace temp view my_rostered as
select distinct unnest(cast(players as varchar[])) as sleeper_id
from bronze_nba.brz_sleeper_nba__rosters r
where r.fetched_at = (select max(fetched_at) from bronze_nba.brz_sleeper_nba__rosters x where x.league_id = r.league_id);

.print '1. How many people each source lists'
select 'ESPN rosters, newest copy' as source, count(distinct athlete_id) as people from espn_roster
union all select 'ESPN coaches, newest copy', count(distinct coach_id) from bronze_nba.brz_espn__coaches c
    where c.fetched_at = (select max(fetched_at) from bronze_nba.brz_espn__coaches x where x.team_id = c.team_id)
union all select 'ESPN injury list, newest copy', count(distinct athlete_id) from espn_injured
union all select 'sportsdataverse box scores, all seasons', count(*) from box
union all select 'Sleeper NBA players, newest copy', count(*) from sl
union all select 'Sleeper NBA players, active', count(*) from sl where active
union all select 'Sleeper players on my NBA league rosters', count(*) from my_rostered;

.print '2. ESPN roster athletes found in the box scores (same IDs?)'
select
    count(*)                                                        as roster_athletes,
    count(*) filter (b.athlete_id is not null)                      as in_box_scores,
    count(*) filter (b.athlete_id is not null
                     and norm_name(r.full_name) = norm_name(p.name)) as same_name_too,
    count(*) filter (b.athlete_id is null)                          as not_in_box_scores_yet
from (select distinct athlete_id, full_name from espn_roster) r
left join box b using (athlete_id)
left join espn_people p using (athlete_id);

.print '3. Sleeper NBA players with an ESPN ID, and whether it points at the same person'
select
    count(*) filter (active)                                        as active_players,
    count(*) filter (active and espn_id is not null)                as with_espn_id,
    count(*) filter (active and p.athlete_id is not null)           as espn_id_known_to_espn,
    count(*) filter (active and p.athlete_id is not null
                     and norm_name(sl.full_name) = norm_name(p.name)) as same_name,
    count(*) filter (active and p.athlete_id is not null
                     and norm_name(sl.full_name) <> norm_name(p.name)) as different_name
from sl
left join espn_people p on p.athlete_id = sl.espn_id;

.print '3b. Sleeper ESPN IDs that point at someone with another name (check by hand)'
select sl.sleeper_id, sl.full_name as sleeper_name, sl.team, sl.espn_id, p.name as espn_name
from sl join espn_people p on p.athlete_id = sl.espn_id
where norm_name(sl.full_name) <> norm_name(p.name)
order by sl.full_name
limit 25;

.print '3c. One ESPN ID claimed by more than one Sleeper player'
select espn_id, count(*) as sleeper_players, string_agg(full_name, ' / ') as names
from sl where espn_id is not null
group by espn_id having count(*) > 1
order by sleeper_players desc
limit 25;

.print '4. Active Sleeper players without a usable ESPN ID: strict name matches to current ESPN rosters'
create or replace temp view sl_unlinked as
select sl.* from sl
left join espn_people p on p.athlete_id = sl.espn_id
where sl.active and p.athlete_id is null;

create or replace temp view name_candidates as
select u.sleeper_id, u.full_name, u.team, r.athlete_id, r.full_name as espn_name, t.abbreviation as espn_team
from sl_unlinked u
join espn_roster r on norm_name(r.full_name) = norm_name(u.full_name)
left join espn_teams t on t.team_id = r.team_id;

select
    (select count(*) from sl_unlinked)                                                   as unlinked_active,
    count(distinct sleeper_id) filter (n = 1)                                             as one_candidate,
    count(distinct sleeper_id) filter (n = 1 and team_agrees)                             as one_candidate_same_team,
    count(distinct sleeper_id) filter (n > 1)                                             as several_candidates,
    (select count(*) from sl_unlinked) - count(distinct sleeper_id)                       as no_candidate
from (
    select sleeper_id, count(*) over (partition by sleeper_id) as n,
           coalesce(team = espn_team, false) as team_agrees
    from name_candidates
);

.print '4b. Team abbreviations that differ between Sleeper and ESPN for the same player (for a team crosswalk)'
select sl.team as sleeper_team, t.abbreviation as espn_team, count(*) as players
from sl
join espn_roster r on r.athlete_id = sl.espn_id
join espn_teams t on t.team_id = r.team_id
where sl.team is distinct from t.abbreviation
group by all order by players desc;

.print '5. Must-map people and whether each has a route to an ESPN ID'
create or replace temp view must_map as
select 'espn_roster' as why, athlete_id, null as sleeper_id from espn_roster
union
select 'espn_injury', athlete_id, null from espn_injured
union
select 'my_league_roster', s.espn_id, m.sleeper_id
from my_rostered m left join sl s using (sleeper_id);

select
    why,
    count(*)                                                        as people,
    count(*) filter (athlete_id is not null)                        as with_espn_id,
    count(*) filter (athlete_id is null)                            as no_espn_id
from must_map
group by why order by why;

.print '5b. Players on my NBA league rosters with no ESPN ID (they need a name match or an override)'
select m.sleeper_id, s.full_name, s.team, s.position
from my_rostered m left join sl s using (sleeper_id)
where s.espn_id is null or s.espn_id not in (select athlete_id from espn_people)
order by s.full_name;

.print '6. The reserved people (person_key 1 and 2): IDs to put in the override seed'
select k.person_key, k.name, p.athlete_id as espn_athlete_id, s.sleeper_id, s.espn_id as sleeper_espn_id
from read_csv('dbt/seeds/silver/identity/identity_person_keys_reserved.csv') k
left join espn_people p on norm_name(p.name) = norm_name(k.name)
left join sl s on norm_name(s.full_name) = norm_name(k.name)
order by k.person_key;
