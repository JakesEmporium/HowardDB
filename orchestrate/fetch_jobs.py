"""Which fetcher runs when, and which raw datasets it writes: the table Dagster builds
its fetch assets and schedules from (orchestrate/fetchers.py).

Plain Python, no Dagster import, so tests/test_orchestrate.py can check it against the
fetchers and the dbt sources with the pipeline venv's unittest.

Each schedule replaced one systemd timer (issue #35; their files, once in ops/systemd/,
are in git history). The datasets
become the asset keys dagster-dbt already gives the dbt sources, [dbt source, table], so
the graph runs from the download through bronze to silver.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Schedule:
    name: str
    cron: str                              # UTC, the same times as the timer it replaces
    replaces_timer: str                    # the systemd timer Dagster took over from ("" if none)
    description: str
    # Older than this, check_freshness alerts (orchestrate/health.py): the longest normal gap
    # between runs, plus some slack.
    stale_after_hours: int
    datasets: tuple[str, ...] | None = None  # None: every dataset of the fetcher


@dataclass(frozen=True)
class Fetch:
    name: str                    # the asset's name: fetch_<name>
    module: str                  # run as: <pipeline venv>/bin/python -m <module> <args>
    args: tuple[str, ...]
    domain: str                  # raw/domain=<domain>/
    dbt_source: str              # the dbt source the datasets are tables of; group raw_<source>
    datasets: tuple[str, ...]    # the tables (dataset= folders) one full run writes
    schedules: tuple[Schedule, ...]
    description: str
    # A run still going after this long is stopped and fails (the timers' TimeoutStartSec).
    timeout_minutes: int = 30
    # Raw datasets this fetcher reads, as (dbt source, table): drawn as arrows into it.
    reads: tuple[tuple[str, str], ...] = ()
    # The fetcher's flag for fetching only some datasets (`--datasets a,b`). With it, a
    # run of a few selected datasets fetches only those.
    subset_flag: str | None = None
    # True when the fetcher prints "FAILED <dataset> ..." per failed file and carries on:
    # then a run with one failure still marks the other datasets as fetched.
    reports_failed_datasets: bool = False


def is_stale(last_success: float | None, now: float, stale_after_hours: int) -> bool:
    """Times are Unix seconds; None means it has never succeeded."""
    return last_success is None or now - last_success > stale_after_hours * 3600


NFLVERSE_DATASETS = (
    "schedules", "players", "teams", "ngs_passing", "ngs_receiving", "ngs_rushing",
    "contracts", "draft_picks", "combine", "trades", "officials", "qbr_weekly",
    "qbr_season", "ff_playerids", "ff_rankings", "pbp", "player_stats", "team_stats",
    "snap_counts", "rosters_weekly", "participation", "ftn_charting", "pfr_advstats_pass",
    "pfr_advstats_rush", "pfr_advstats_rec", "pfr_advstats_def", "ff_opportunity",
    "injuries", "depth_charts",
)

FETCHES: tuple[Fetch, ...] = (
    Fetch(
        name="wikidata",
        module="ingest.wikidata", args=("fetch",),
        domain="reference", dbt_source="wikidata",
        datasets=("entities", "properties", "linked_labels"),
        schedules=(Schedule("wikidata_monthly", "0 4 1 * *", "howarddb-wikidata.timer",
                            "Monthly, the 1st at 04:00 UTC.", stale_after_hours=32 * 24),),
        description="Wikidata records for every place in the places seed, the properties they use, and linked labels.",
        timeout_minutes=60,
    ),
    Fetch(
        name="open_meteo_dictionary",
        module="ingest.open_meteo", args=("dictionary",),
        domain="weather", dbt_source="open_meteo",
        datasets=("dictionary",),
        schedules=(Schedule("open_meteo_dictionary_weekly", "0 5 * * 1",
                            "howarddb-open-meteo-dictionary.timer", "Weekly, Mondays 05:00 UTC.", stale_after_hours=8 * 24),),
        description="What each Open-Meteo variable means, from the tables on its docs page.",
        timeout_minutes=10,
    ),
    Fetch(
        name="nflverse_dictionaries",
        module="ingest.nflverse_dictionaries", args=("fetch",),
        domain="nfl", dbt_source="nflverse",
        datasets=("dictionaries",),
        schedules=(Schedule("nflverse_dictionaries_monthly", "0 4 2 * *",
                            "howarddb-nflverse-dictionaries.timer", "Monthly, the 2nd at 04:00 UTC.", stale_after_hours=32 * 24),),
        description="The nflverse data dictionaries (what each column means), saved only when one changes.",
    ),
    Fetch(
        name="nflverse",
        module="ingest.nflverse", args=("refresh",),
        domain="nfl", dbt_source="nflverse",
        datasets=NFLVERSE_DATASETS,
        subset_flag="--datasets",
        reports_failed_datasets=True,
        schedules=(
            Schedule("nflverse_weekly_refresh", "0 12 * * 2", "howarddb-nflverse-refresh.timer",
                     "Every dataset's current season, Tuesdays 12:00 UTC, after Monday night's game.",
                     stale_after_hours=8 * 24),
            Schedule("nflverse_daily_snapshot", "0 23 * * 3-6", "howarddb-nflverse-snapshot.timer",
                     "Injuries and depth charts, Wednesday to Saturday 23:00 UTC: they change daily and old versions aren't kept upstream.",
                     stale_after_hours=5 * 24, datasets=("injuries", "depth_charts")),
            Schedule("nflverse_daily_player_ids", "0 10 * * *", "howarddb-ff-playerids.timer",
                     "The player ID crosswalk, daily 10:00 UTC.",
                     stale_after_hours=25, datasets=("ff_playerids",)),
        ),
        timeout_minutes=90,
        description="nflverse, ffverse and DynastyProcess files: the current season of each (schedules is always fetched first, to know the season).",
    ),
    Fetch(
        name="open_meteo_forecast",
        module="ingest.open_meteo", args=("forecast",),
        domain="weather", dbt_source="open_meteo",
        datasets=("forecast", "forecast_places"),
        schedules=(Schedule("open_meteo_forecast_4x_daily", "30 0,6,12,18 * * *",
                            "howarddb-open-meteo-forecast.timer",
                            "4 times a day, 30 minutes after the 00/06/12/18 UTC model runs.",
                            stale_after_hours=12),),
        timeout_minutes=15,
        reads=(("wikidata", "entities"),),
        description="Forecasts for every current place: four models, ten hourly variables, 16 days. Places and coordinates come from the saved Wikidata records.",
    ),
    Fetch(
        name="open_meteo_observed",
        module="ingest.open_meteo", args=("observed",),
        domain="weather", dbt_source="open_meteo",
        datasets=("observed", "observed_places"),
        schedules=(Schedule("open_meteo_observed_weekly", "0 6 * * 0", "",
                            "Weekly, Sundays 06:00 UTC: last week's games, Monday night included, are 6 days old by then.",
                            stale_after_hours=8 * 24),),
        # The first run backfills every game day since 1999: about 100 game days a request,
        # one request per 75 seconds to stay under Open-Meteo's hourly limit, so hours,
        # not minutes. Each request is saved as it arrives, so a stopped run loses nothing;
        # the weekly runs after it take a minute or two.
        timeout_minutes=4 * 60,
        reads=(("wikidata", "entities"), ("nflverse", "schedules")),
        description="What the weather was at every NFL game since 1999: hourly, the day before to the day after. Fetches only the game days not saved yet.",
    ),
    Fetch(
        name="sleeper",
        module="ingest.sleeper", args=("refresh",),
        domain="nfl", dbt_source="sleeper",
        datasets=("state", "players", "trending_adds", "trending_drops", "league", "users",
                  "rosters", "drafts", "draft_picks", "matchups", "transactions", "projections"),
        schedules=(Schedule("sleeper_daily", "0 17 * * *", "howarddb-sleeper.timer",
                            "Daily 17:00 UTC (noon US Eastern in winter): after Sunday inactives for the early games, before kickoff. Projections can't be backfilled later, so this is the one that matters most.",
                            stale_after_hours=25),),
        description="Sleeper's current week: projections, players, trending adds and drops, and each league in config/leagues.yml.",
    ),
    # NBA (decision 0014). ESPN's scoreboard runs by the US Eastern day; games end by
    # about 06:00 UTC, so the daily runs come after that.
    Fetch(
        name="espn_nba",
        module="ingest.espn", args=("refresh",),
        domain="nba", dbt_source="espn",
        datasets=("teams", "rosters", "injuries", "scoreboard"),
        subset_flag="--datasets",
        reports_failed_datasets=True,
        schedules=(
            Schedule("espn_nba_daily", "0 11 * * *", "",
                     "Daily 11:00 UTC: teams, every roster, injuries, and the scoreboard from yesterday to a week ahead.",
                     stale_after_hours=25),
            Schedule("espn_nba_injuries", "0 17,21,23 * * *", "",
                     "Injuries again at 17:00, 21:00 and 23:00 UTC, as teams post game-day statuses before tip-off. With the daily run's 11:00 copy, the longest gap is 12 hours.",
                     stale_after_hours=13, datasets=("injuries",)),
        ),
        description="ESPN's NBA teams, rosters with coaches, injury list and daily scoreboard.",
    ),
    Fetch(
        name="sleeper_nba",
        module="ingest.sleeper", args=("refresh", "--sport", "nba"),
        domain="nba", dbt_source="sleeper_nba",
        datasets=("state", "players", "trending_adds", "trending_drops", "league", "users",
                  "rosters", "drafts", "draft_picks", "matchups", "transactions", "projections",
                  "stats"),
        schedules=(Schedule("sleeper_nba_daily", "0 16 * * *", "",
                            "Daily 16:00 UTC (11:00 US Eastern), before the night's games: projections can't be fetched as they stood later. Also the player list (injury status) once a day, as Sleeper asks, trending, stats and each NBA league in config/leagues.yml.",
                            stale_after_hours=25),),
        description="Sleeper's NBA projections and stats, player list, trending adds and drops, and each NBA league in config/leagues.yml.",
    ),
    Fetch(
        name="sportsdataverse_nba",
        module="ingest.sportsdataverse", args=("refresh",),
        domain="nba", dbt_source="sportsdataverse",
        datasets=("schedules", "player_box"),
        subset_flag="--datasets",
        reports_failed_datasets=True,
        schedules=(Schedule("sportsdataverse_nba_daily", "0 13 * * *", "",
                            "Daily 13:00 UTC: the current season's schedule and player box scores, as sportsdataverse republishes them.",
                            stale_after_hours=25),),
        timeout_minutes=30,
        description="sportsdataverse's ESPN NBA schedules and player box scores, the current season (the backfill from 2002 is run by hand).",
    ),
)
