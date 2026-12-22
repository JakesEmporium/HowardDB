-- Every team abbreviation Sleeper uses for NBA players maps to an ESPN team. A failure
-- means ESPN and Sleeper spell a team differently: add a row to
-- seeds/silver/nba/nba_team_abbreviations.csv.
select distinct m.team as sleeper_team
from {{ ref('slv_nba__player_id_matches') }} m
where m.team is not null
  and m.team not in (select sleeper_abbreviation from {{ ref('slv_nba__teams') }})
