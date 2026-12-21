-- Same shape as the NFL model of the same name (bronze/nfl), over the NBA files.
-- Thin bronze model: one row per draft per fetch. Times stay as Sleeper's epoch
-- milliseconds; draft_order (keyed by user ID) and settings stay JSON for silver.
select
    league                                    as league_id,
    cast(season as integer)                   as season,
    {{ jtext('draft_id') }}                   as draft_id,
    {{ jtext('"type"') }}                       as draft_type,
    {{ jtext('"status"') }}                     as status,
    {{ jtext('season_type') }}                as season_type,
    {{ jcast('start_time', 'bigint') }}       as start_time_ms,
    {{ jcast('created', 'bigint') }}          as created_ms,
    {{ jcast('last_picked', 'bigint') }}      as last_picked_ms,
    creators,
    draft_order,
    settings,
    metadata,
    {{ fetched_at_ts() }}                     as fetched_at,
    filename                                  as _source_file
from {{ source('sleeper_nba', 'drafts') }}
