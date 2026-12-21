-- Warning only: Sleeper players whose sources disagree on the gsis_id, left unmapped
-- until an override settles them. Must-map ones also fail nfl_must_map_players_mapped.
{{ config(severity='warn') }}
select sleeper_id, full_name, position, team, status, offers
from {{ ref('slv_nfl__player_id_matches') }}
where is_conflict and gsis_id is null
