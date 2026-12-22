-- Warning only: players on a current roster in my NBA leagues who have no NBA team in
-- Sleeper and no person yet (retired, overseas or unsigned). They don't block the build;
-- an override row maps one if it matters.
{{ config(severity='warn') }}
select sleeper_nba_id, full_name, position, status, candidates
from {{ ref('slv_nba__player_id_matches') }}
where is_on_my_roster and not is_must_map and espn_id is null
