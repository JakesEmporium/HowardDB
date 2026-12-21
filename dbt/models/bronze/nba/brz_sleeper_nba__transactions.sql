-- Same shape as the NFL model of the same name (bronze/nfl), over the NBA files.
-- Thin bronze model: one row per transaction (trade, waiver, free agent) per fetch.
-- adds/drops map player ID -> roster ID; they and the other nested fields stay JSON.
select
    league                                    as league_id,
    cast(season as integer)                   as season,
    cast(week as integer)                     as week,
    {{ jtext('transaction_id') }}             as transaction_id,
    {{ jtext('"type"') }}                       as transaction_type,
    {{ jtext('"status"') }}                     as status,
    {{ jtext('creator') }}                    as creator,
    {{ jcast('leg', 'integer') }}             as leg,
    {{ jcast('created', 'bigint') }}          as created_ms,
    {{ jcast('status_updated', 'bigint') }}   as status_updated_ms,
    roster_ids,
    consenter_ids,
    adds,
    drops,
    draft_picks,
    waiver_budget,
    settings,
    metadata,
    {{ fetched_at_ts() }}                     as fetched_at,
    filename                                  as _source_file
from {{ source('sleeper_nba', 'transactions') }}
