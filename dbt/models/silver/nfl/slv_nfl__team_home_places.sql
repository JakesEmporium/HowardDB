-- Each team's home stadium per season: where it played most of its home games (neutral
-- sites left out). On a tie, the stadium it used first.
with home_games as (
    select s.season, s.home_team as team, g.place_id, count(*) as games, min(s.gameday) as first_used
    from {{ ref('brz_nflverse__schedules') }} s
    join {{ ref('slv_nfl__game_places') }} g using (game_id)
    where s.location = 'Home'
    group by all
)

select season, team, place_id
from home_games
qualify row_number() over (partition by season, team order by games desc, first_used) = 1
