-- Every must-map Sleeper player (projected above 0 PPR points in some week, or on one of
-- my league rosters) has a person. Decision 0013.
-- To fix a failure: look the player up in nflverse players and add a row to
-- seeds/silver/nfl/nfl_player_id_overrides.csv. is_conflict = true means the sources
-- disagree (offers lists what each said); false means none of them had an answer.
select sleeper_id, full_name, position, team, status, must_map_because, is_conflict, offers
from {{ ref('slv_nfl__player_id_matches') }} m
where is_must_map
  and not exists (
      select 1 from {{ ref('slv_identity__person_xref') }} x
      where x.id_type = 'sleeper_id' and x.id_value = m.sleeper_id
  )
