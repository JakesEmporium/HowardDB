-- Same shape as the NFL model of the same name (bronze/nfl), over the NBA files.
-- Thin bronze model: one row per league, season and fetch. Settings, scoring and roster
-- positions stay JSON for silver. Chat fields (last_message_*) are left in raw.
select
    league                                    as league_id,
    cast(season as integer)                   as season,
    {{ jtext('"name"') }}                       as league_name,
    {{ jtext('"status"') }}                     as status,
    {{ jtext('season_type') }}                as season_type,
    {{ jtext('sport') }}                      as sport,
    {{ jcast('total_rosters', 'integer') }}   as total_rosters,
    {{ jtext('previous_league_id') }}         as previous_league_id,
    {{ jtext('draft_id') }}                   as draft_id,
    {{ jtext('bracket_id') }}                 as bracket_id,
    {{ jtext('loser_bracket_id') }}           as loser_bracket_id,
    {{ jtext('avatar') }}                     as avatar,
    settings,
    scoring_settings,
    roster_positions,
    metadata,
    {{ fetched_at_ts() }}                     as fetched_at,
    filename                                  as _source_file
from {{ source('sleeper_nba', 'league') }}
