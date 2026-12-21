-- Same shape as the NFL model of the same name (bronze/nfl), over the NBA files.
-- Thin bronze model: one row per team per league, season and fetch. Player lists and
-- settings (wins, points for, waiver budget...) stay JSON for silver.
select
    league                                    as league_id,
    cast(season as integer)                   as season,
    {{ jcast('roster_id', 'integer') }}       as roster_id,
    {{ jtext('owner_id') }}                   as owner_id,
    co_owners,
    players,
    starters,
    reserve,
    taxi,
    keepers,
    settings,
    metadata,
    {{ fetched_at_ts() }}                     as fetched_at,
    filename                                  as _source_file
from {{ source('sleeper_nba', 'rosters') }}
