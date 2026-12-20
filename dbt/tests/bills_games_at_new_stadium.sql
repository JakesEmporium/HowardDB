-- Fails if a game from 2026 on is still filed under BUF00 (the old stadium) without an
-- override, e.g. a playoff game added later. Delete this once nflverse has a new ID.
select s.game_id
from {{ ref('brz_nflverse__schedules') }} s
left join {{ ref('nfl_game_stadium_overrides') }} o using (game_id)
where s.stadium_id = 'BUF00' and s.season >= 2026 and o.game_id is null
