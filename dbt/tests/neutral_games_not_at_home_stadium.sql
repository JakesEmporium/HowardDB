-- Fails if a neutral-site game is filed at the home team's usual stadium and has no
-- override: nflverse did that to all seven 2025 international games. A Super Bowl can
-- really be at the home team's stadium (2020, Tampa Bay), so those are left out.
with usual as (
    select season, home_team, mode(stadium_id) as stadium_id
    from {{ ref('brz_nflverse__schedules') }}
    where location = 'Home'
    group by all
)

select s.game_id, s.stadium_id
from {{ ref('brz_nflverse__schedules') }} s
join usual using (season, home_team, stadium_id)
left join {{ ref('nfl_game_stadium_overrides') }} o using (game_id)
where s.location = 'Neutral' and s.game_type <> 'SB' and o.game_id is null
