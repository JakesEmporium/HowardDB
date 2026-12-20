-- Where each game was really played: the hand-checked correction if there is one, else the
-- place nflverse's stadium_id maps to. Use this, not stadium_id, to join games to places
-- or weather.
select
    s.game_id,
    coalesce(o.place_id, m.place_id) as place_id
from {{ ref('brz_nflverse__schedules') }} s
left join {{ ref('nfl_game_stadium_overrides') }} o using (game_id)
left join {{ ref('nfl_stadium_places') }} m using (stadium_id)
