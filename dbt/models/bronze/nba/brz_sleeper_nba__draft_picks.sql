-- Same shape as the NFL model of the same name (bronze/nfl), over the NBA files.
-- Thin bronze model: one row per draft pick per fetch.
select
    league                                    as league_id,
    cast(season as integer)                   as season,
    {{ jtext('draft_id') }}                   as draft_id,
    {{ jcast('pick_no', 'integer') }}         as pick_no,
    {{ jcast('"round"', 'integer') }}           as round,
    {{ jcast('draft_slot', 'integer') }}      as draft_slot,
    {{ jcast('roster_id', 'integer') }}       as roster_id,
    {{ jtext('picked_by') }}                  as picked_by,
    {{ jtext('player_id') }}                  as player_id,
    {{ jcast('is_keeper', 'boolean') }}       as is_keeper,
    metadata,
    reactions,
    {{ fetched_at_ts() }}                     as fetched_at,
    filename                                  as _source_file
from {{ source('sleeper_nba', 'draft_picks') }}
