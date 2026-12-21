-- Thin bronze model over the sportsdataverse NBA player box scores: every column as
-- published (hoopR documents 52). athlete_id and team_id are ESPN's IDs, the same as in
-- brz_espn__rosters. Columns get named and cast once the first files have been
-- looked at on the server (DESCRIBE the source).
select
    * exclude (filename),
    filename as _source_file
from {{ source('sportsdataverse', 'player_box') }}
