-- Thin bronze model over the schedules file: picks and types columns, no logic.
-- The template for the other bronze models once you've looked at each dataset.
select
    game_id,
    cast(season as integer)   as season,
    game_type,
    cast(week as integer)     as week,
    cast(gameday as date)     as gameday,
    gametime,                 -- local kickoff "HH:MM" (US Eastern); converted in silver
    away_team,
    home_team,
    cast(away_score as integer) as away_score,
    cast(home_score as integer) as home_score,
    location,
    roof,
    surface,
    stadium_id,
    stadium,
    cast(away_rest as integer)  as away_rest,
    cast(home_rest as integer)  as home_rest,
    cast(spread_line as double) as spread_line,
    cast(total_line as double)  as total_line,
    filename                    as _source_file
from {{ source('nflverse', 'schedules') }}
