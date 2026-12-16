-- Thin bronze model: Sleeper's NFL state, one row per fetch. Names and types only.
select
    {{ jcast('season', 'integer') }}          as season,
    {{ jcast('week', 'integer') }}            as week,
    {{ jcast('leg', 'integer') }}             as leg,
    {{ jcast('display_week', 'integer') }}    as display_week,
    {{ jtext('season_type') }}                as season_type,
    {{ jtext('league_season') }}              as league_season,
    {{ jtext('previous_season') }}            as previous_season,
    {{ jtext('league_create_season') }}       as league_create_season,
    {{ jcast('season_start_date', 'date') }}  as season_start_date,
    {{ jcast('season_has_scores', 'boolean') }} as season_has_scores,
    {{ fetched_at_ts() }}                     as fetched_at,
    filename                                  as _source_file
from {{ source('sleeper', 'state') }}
