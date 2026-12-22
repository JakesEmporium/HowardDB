-- Warning only: Sleeper NBA players that more than one ESPN athlete fits, left unmapped
-- until an override settles them. Must-map ones also fail nba_must_map_players_mapped.
{{ config(severity='warn') }}
select sleeper_nba_id, full_name, position, team, status, candidates
from {{ ref('slv_nba__player_id_matches') }}
where is_conflict
