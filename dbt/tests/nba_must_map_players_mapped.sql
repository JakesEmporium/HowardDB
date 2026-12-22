-- Every must-map Sleeper NBA player (on a current-season roster in my NBA leagues and on
-- an NBA team) has a person. Decision 0014.
-- To fix a failure: find the player's ESPN athlete ID (in brz_espn__rosters, or the
-- number in their ESPN page's address) and add a row to
-- seeds/silver/nba/nba_player_id_overrides.csv. is_conflict = true means more than one
-- ESPN athlete fits the name; candidates = 0 means none did (check the spelling).
select sleeper_nba_id, full_name, position, team, status, candidates, is_conflict
from {{ ref('slv_nba__player_id_matches') }} m
where is_must_map
  and not exists (
      select 1 from {{ ref('slv_identity__person_xref') }} x
      where x.id_type = 'sleeper_nba_id' and x.id_value = m.sleeper_nba_id
  )
