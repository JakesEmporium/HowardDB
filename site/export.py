"""Write the public extracts the website reads (decision 0011).

    python site/export.py OUT_DIR

This file decides what is public. Each entry in EXTRACTS is one SQL query against the
HowardDB DuckDB file, saved as OUT_DIR/<name>.parquet; the pages in site/ read only these
files. Rules for adding one:

- Public sources only (nflverse, Open-Meteo, Wikidata...). Never Sleeper league tables,
  league IDs, league names, rosters or usernames: those are friends' data (CLAUDE.md).
- Aggregate or trim to what a page shows. The extracts are copied to the open internet
  only through the pages, but keep them small anyway.
- Read from silver or gold where it exists; bronze is fine until then.

The database is opened read-only. While dbt is writing (by hand or in Dagster), DuckDB
refuses a second process, so this waits and retries rather than failing the night's build.
"""
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import duckdb

DB = Path(os.environ.get("PIPELINE_DATA_ROOT", "/srv/data")) / "db" / "howarddb.duckdb"

# The latest season with regular-season games played; every NFL page uses it.
LATEST_SEASON = """
    select max(season) from bronze_nfl.brz_nflverse__player_stats where season_type = 'REG'
"""

EXTRACTS = {
    # One row per player for the latest regular season: fantasy points, standard and PPR.
    "nfl_fantasy_season": f"""
        select
            player_id,
            player_display_name                    as player,
            any_value(position_group)              as position,
            arg_max(team, week)                    as team,
            season,
            count(*)                               as games,
            round(sum(fantasy_points), 1)          as points_std,
            round(sum(fantasy_points_ppr), 1)      as points_ppr,
            round(avg(fantasy_points_ppr), 1)      as ppr_per_game
        from bronze_nfl.brz_nflverse__player_stats
        where season_type = 'REG'
          and season = ({LATEST_SEASON})
          and position_group in ('QB', 'RB', 'WR', 'TE')
        group by player_id, player_display_name, season
    """,
    # Week by week PPR points for the latest regular season, same players.
    "nfl_fantasy_weekly": f"""
        select
            player_id,
            player_display_name                    as player,
            position_group                         as position,
            season,
            week,
            round(fantasy_points_ppr, 1)           as points_ppr
        from bronze_nfl.brz_nflverse__player_stats
        where season_type = 'REG'
          and season = ({LATEST_SEASON})
          and position_group in ('QB', 'RB', 'WR', 'TE')
    """,
}


def connect(retries: int = 20, wait_s: int = 60) -> duckdb.DuckDBPyConnection:
    """Open the database read-only, waiting while a writer holds the lock."""
    for attempt in range(1, retries + 1):
        try:
            return duckdb.connect(str(DB), read_only=True)
        except duckdb.IOException as err:
            if attempt == retries:
                raise
            print(f"database busy ({err}); retry {attempt}/{retries} in {wait_s}s", flush=True)
            time.sleep(wait_s)
    raise AssertionError("unreachable")


def main(out_dir: str) -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    con = connect()
    try:
        for name, sql in EXTRACTS.items():
            path = out / f"{name}.parquet"
            con.execute(f"copy ({sql}) to '{path}' (format parquet)")
            rows = con.execute(f"select count(*) from '{path}'").fetchone()[0]
            print(f"{name}: {rows} rows", flush=True)
    finally:
        con.close()
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    (out / "_export.json").write_text(json.dumps({"exported_at": stamp}) + "\n")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python site/export.py OUT_DIR")
    main(sys.argv[1])
