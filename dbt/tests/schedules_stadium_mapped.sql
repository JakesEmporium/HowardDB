-- Fails if any game's stadium_id has no row in the nfl_stadium_places seed.
select distinct s.stadium_id
from {{ ref('brz_nflverse__schedules') }} s
left join {{ ref('nfl_stadium_places') }} m using (stadium_id)
where m.stadium_id is null
