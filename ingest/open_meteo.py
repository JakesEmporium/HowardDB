"""Bronze fetcher for Open-Meteo: forecasts at every current place, observed weather at every game.

Writes raw/domain=weather/source=open_meteo/dataset=.../fetched_at=.../ using ingest.common:

    forecast/forecast.json     one multi-location request (weather plan decision 8): every
                               current place, every model, hourly, 16 days. A JSON list,
                               one element per place, in the order of places.json.
    forecast_places/places.json  which place each element is (index, place_id, the
                               latitude/longitude sent). Saved with every forecast, since
                               Open-Meteo's reply only gives the grid point it used.
    observed/observed.json     what the weather was (issue #19): the same ten variables, hourly,
                               from the day before to the day after each NFL game, at its
                               stadium. A JSON list, one element per place and game day.
    observed_places/places.json  which place each element of observed.json is, the same
                               shape as forecast_places. The dates are in the reply itself.
    dictionary/docs.html       Open-Meteo's forecast API docs page, byte for byte: the only
                               place it publishes what each variable means. Plus a CSV of
                               each table on it (hourly_variables.csv, daily_variables.csv,
                               response_fields.csv, weather_codes.csv, models.csv), headers
                               and cells as published. Store-on-change, like the nflverse
                               dictionaries: every bronze source keeps its published
                               descriptions (Jake, 2026-12-17).

Weather plan decisions (notes/weather-plan.md): places from the places seed (3), with
coordinates from their saved Wikidata records (2), forecast 4x a day (5), best_match plus
GFS, ECMWF IFS and ICON (6), the ten hourly variables in VARIABLES (7). Elevation comes in
every reply (4); timestamps are UTC (timezone=GMT), so DST never makes an hour ambiguous.

Which places: every row of dbt/seeds/silver/reference/places.csv whose saved Wikidata
record has coordinates and no closure or demolition date. Fetchers never open the
database, so this reads the raw Wikidata files directly (run ingest.wikidata first).

Usage, on the server as the pipeline user:

    python3 -m ingest.open_meteo list              # the places and the request it would send
    python3 -m ingest.open_meteo forecast          # one snapshot (4x a day by timer)
    python3 -m ingest.open_meteo observed          # every game day not saved yet (weekly; the
                                                   # first run takes about 90 minutes, and can
                                                   # be stopped and restarted)
    python3 -m ingest.open_meteo dictionary        # the docs page and its tables (weekly)

Free tier (checked 2026-12-17): non-commercial, 10,000 calls/day, 5,000/hour, 600/minute.
A call over 10 variables or 2 weeks counts extra (16 days = ~1.14). Assuming every place
and model counts separately, a snapshot is 53 places x 4 models x 1.14 = ~240 calls (~970 a day).
Data is CC BY 4.0: credit "Weather data by Open-Meteo.com" wherever it is shown.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import fcntl
import html
import io
import re
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from ingest import common, wikidata

DOMAIN = "weather"
SOURCE = "open_meteo"
#: Every dataset= folder this module writes. dbt/models/bronze/weather/_sources_open_meteo.yml
#: must list the same names (tests/test_dbt_sources.py).
DATASETS = ["forecast", "forecast_places", "observed", "observed_places", "dictionary"]

FORECAST_API = "https://api.open-meteo.com/v1/forecast"
VARIABLES = [
    "temperature_2m", "apparent_temperature", "wind_speed_10m", "wind_gusts_10m",
    "wind_direction_10m", "precipitation", "snowfall", "weather_code",
    "relative_humidity_2m", "dew_point_2m",
]
MODELS = ["best_match", "gfs_seamless", "ecmwf_ifs025", "icon_seamless"]
FORECAST_DAYS = 16

# Observed weather: Open-Meteo's Historical Weather API (reanalysis: models corrected by
# observations, not a station reading). Checked 2026-12-20: it has all ten VARIABLES from
# 1999 on, and takes a separate date range for each place in one request.
ARCHIVE_API = "https://archive-api.open-meteo.com/v1/archive"
#: A game day is fetched only once it is this old, so late corrections are in.
OBSERVED_LAG_DAYS = 6
#: Places per request (the URL has to fit), and the pause between requests: each place
#: counts as one call, and 100 every 75 seconds stays under 5,000 an hour.
OBSERVED_BATCH = 100
OBSERVED_PAUSE = 75
STADIUM_PLACES_SEED = wikidata.PLACES_SEED.parents[1] / "nfl" / "nfl_stadium_places.csv"
OVERRIDES_SEED = STADIUM_PLACES_SEED.with_name("nfl_game_stadium_overrides.csv")
DOCS_URL = "https://open-meteo.com/en/docs"
#: Which docs table becomes which CSV: its header row, and (for two tables that share a
#: header) a variable that only that table lists. Checked against the page 2026-12-17.
DOCS_TABLES = {
    "hourly_variables": (["Variable", "Valid time", "Unit", "Description"], "temperature_2m"),
    "daily_variables": (["Variable", "Unit", "Description"], "temperature_2m_max"),
    "response_fields": (["Parameter", "Format", "Description"], None),
    "weather_codes": (["Code", "Description"], None),
    "models": (["Weather Model", "Region", "National Weather Provider", "Origin Country",
                "Resolution", "Forecast Length", "Update frequency"], None),
}
MAX_RETRIES = 5
#: Wait out a limit this long at most. Longer is the daily limit: fail, and let a later run
#: carry on.
MAX_WAIT = 900


# --- Places -------------------------------------------------------------------

def _best_statement(entity: dict, pid: str) -> dict | None:
    """Preferred rank first, else the first normal one; never deprecated."""
    statements = [s for s in entity.get("claims", {}).get(pid, []) if s.get("rank") != "deprecated"]
    preferred = [s for s in statements if s.get("rank") == "preferred"]
    return (preferred or statements or [None])[0]


def place_from_entity(place_id: str, entity: dict, *, include_closed: bool = False) -> dict | None:
    """The place's coordinates (3 decimals, decision 2), or None if it has none or is
    closed or demolished (Wikidata P3999 / P576), since nobody plays there now. Past games
    were played there, so observed weather asks for closed places too."""
    if not include_closed and (_best_statement(entity, "P3999") or _best_statement(entity, "P576")):
        return None
    st = _best_statement(entity, "P625")
    value = (st or {}).get("mainsnak", {}).get("datavalue", {}).get("value")
    if not value:
        return None
    return {"place_id": place_id, "latitude": round(value["latitude"], 3),
            "longitude": round(value["longitude"], 3)}


def latest_entity_file(qid: str, root: Path | None = None) -> Path | None:
    """The newest saved Wikidata record of qid. fetched_at folders sort by time as text."""
    folder = (root or common.raw_root()) / f"domain={wikidata.DOMAIN}" / f"source={wikidata.SOURCE}" / "dataset=entities"
    files = sorted(folder.glob(f"fetched_at=*/{qid}.json"))
    return files[-1] if files else None


def load_places(seed: Path = wikidata.PLACES_SEED, root: Path | None = None,
                *, include_closed: bool = False) -> tuple[list[dict], list[str]]:
    """(current places with coordinates, place_ids skipped with the reason)."""
    places, skipped = [], []
    with open(seed, encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    for row in rows:
        qid = row["wikidata_id"].strip()
        path = latest_entity_file(qid, root) if qid else None
        if path is None:
            skipped.append(f"{row['place_id']}: no saved Wikidata record")
            continue
        entity = wikidata.entity_of(json.loads(path.read_bytes()), qid)
        place = place_from_entity(row["place_id"], entity, include_closed=include_closed)
        if place is None:
            skipped.append(f"{row['place_id']}: closed, demolished or no coordinates")
        else:
            places.append(place)
    places.sort(key=lambda p: p["place_id"])
    return places, skipped


# --- Request ------------------------------------------------------------------

def forecast_url(places: list[dict]) -> str:
    return FORECAST_API + "?" + urllib.parse.urlencode({
        "latitude": ",".join(f"{p['latitude']:.3f}" for p in places),
        "longitude": ",".join(f"{p['longitude']:.3f}" for p in places),
        "hourly": ",".join(VARIABLES),
        "models": ",".join(MODELS),
        "forecast_days": FORECAST_DAYS,
        "timezone": "GMT",
    })


def manifest(places: list[dict]) -> bytes:
    rows = [{"index": i, **p} for i, p in enumerate(places)]
    return (json.dumps(rows, indent=1) + "\n").encode("utf-8")


def download(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": common.USER_AGENT})
    for attempt in range(MAX_RETRIES):
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                return response.read()
        except urllib.error.HTTPError as exc:
            if exc.code != 429 or attempt == MAX_RETRIES - 1:
                raise
            wait = int(exc.headers.get("Retry-After") or 60) + 1
            if wait > MAX_WAIT:
                raise
            print(f"  rate-limited, waiting {wait}s", file=sys.stderr)
            time.sleep(wait)
    raise RuntimeError("unreachable")


def _as_list(data: Any) -> list:
    return data if isinstance(data, list) else [data]


def check_reply(data: Any, expected: int) -> None:
    """Open-Meteo answers one location as an object and several as a list."""
    if isinstance(data, dict) and data.get("error"):
        raise ValueError(f"API error: {data.get('reason')}")
    items = _as_list(data)
    if len(items) != expected:
        raise ValueError(f"expected {expected} locations, got {len(items)}")


def forecast(places: list[dict]) -> int:
    """One snapshot: the manifest and the forecast share one fetched_at folder."""
    fetched_at = common.utc_now()
    url = forecast_url(places)
    dest = common.Target(DOMAIN, SOURCE, "forecast", "forecast.json", snapshot=True, fetched_at=fetched_at)
    try:
        content = download(url)
        check_reply(json.loads(content), len(places))
    except Exception as exc:
        code = exc.code if isinstance(exc, urllib.error.HTTPError) else None
        common.log_failure(dest, url=url, error=f"{type(exc).__name__}: {exc}", http_status=code)
        print(f"FAILED forecast: {exc}", file=sys.stderr)
        return 1
    places_target = common.Target(DOMAIN, SOURCE, "forecast_places", "places.json",
                                  snapshot=True, fetched_at=fetched_at)
    common.save_bytes(manifest(places), places_target, url=None, http_status=None,
                      row_count=len(places), store_on_change=False)
    row = common.save_bytes(content, dest, url=url, http_status=200, row_count=len(places),
                            store_on_change=False)
    print(f"{row['status']:<18} forecast {len(places)} places, {row['bytes']:,} bytes")
    return 0


# --- Observed weather --------------------------------------------------------------

GameDay = tuple[str, str]  # (place_id, gameday as YYYY-MM-DD)


def game_days(schedules: Path, seed: Path = STADIUM_PLACES_SEED,
              overrides: Path = OVERRIDES_SEED) -> set[GameDay]:
    """Every place and day with a game in the saved schedules, past or future. Domes
    included (weather plan). Games nflverse files under the wrong stadium use the overrides
    seed, as slv_nfl__game_places does; after a new override, the next run fetches it."""
    import duckdb
    with open(seed, encoding="utf-8", newline="") as fh:
        place_of = {r["stadium_id"]: r["place_id"] for r in csv.DictReader(fh)}
    with open(overrides, encoding="utf-8", newline="") as fh:
        real_place = {r["game_id"]: r["place_id"] for r in csv.DictReader(fh)}
    with duckdb.connect() as con:  # in memory: never touches the database file
        rows = con.execute("select game_id, stadium_id, cast(gameday as varchar) from read_parquet(?) "
                           "where gameday is not null", [str(schedules)]).fetchall()
    unmapped = sorted({str(s) for _, s, _ in rows if s not in place_of})
    if unmapped:
        raise RuntimeError(f"stadium_id not in {seed.name}: {', '.join(unmapped)}")
    return {(real_place.get(game, place_of[s]), day) for game, s, day in rows}


def saved_game_days(root: Path | None = None) -> set[GameDay]:
    """The place and game day of every element already saved. The game day is the middle of
    the three days in each reply."""
    base = (root or common.raw_root()) / f"domain={DOMAIN}" / f"source={SOURCE}"
    found = set()
    for path in sorted((base / "dataset=observed").glob("fetched_at=*/observed.json")):
        places = json.loads((base / "dataset=observed_places" / path.parent.name / "places.json").read_bytes())
        for place, item in zip(places, _as_list(json.loads(path.read_bytes())), strict=True):
            first = dt.date.fromisoformat(item["hourly"]["time"][0][:10])
            found.add((place["place_id"], str(first + dt.timedelta(days=1))))
    return found


def observed_url(batch: list[tuple[dict, str]]) -> str:
    days = [dt.date.fromisoformat(day) for _, day in batch]
    return ARCHIVE_API + "?" + urllib.parse.urlencode({
        "latitude": ",".join(f"{p['latitude']:.3f}" for p, _ in batch),
        "longitude": ",".join(f"{p['longitude']:.3f}" for p, _ in batch),
        "start_date": ",".join(str(d - dt.timedelta(days=1)) for d in days),
        "end_date": ",".join(str(d + dt.timedelta(days=1)) for d in days),
        "hourly": ",".join(VARIABLES),
        "timezone": "GMT",
    })


def check_observed(data: Any, batch: list[tuple[dict, str]]) -> None:
    """Refuse a reply with the wrong dates, gaps, or any field we didn't ask for: every
    column in bronze is one the data dictionary describes (Jake, 2026-12-20)."""
    check_reply(data, len(batch))
    for (place, day), item in zip(batch, _as_list(data)):
        hourly, where = item["hourly"], f"{place['place_id']} {day}"
        if set(hourly) != {"time", *VARIABLES}:
            raise ValueError(f"{where}: unexpected or missing fields: {sorted(set(hourly) ^ {'time', *VARIABLES})}")
        first = dt.date.fromisoformat(day) - dt.timedelta(days=1)
        if len(hourly["time"]) != 72 or hourly["time"][0] != f"{first}T00:00":
            raise ValueError(f"{where}: not the three days asked for")
        if None in hourly["temperature_2m"]:
            raise ValueError(f"{where}: hours without data")


def observed(places: list[dict], due: list[GameDay], *, pause: float = OBSERVED_PAUSE) -> int:
    """Fetch the given game days in batches, each saved as it arrives. Stops at the first
    failure; the next run carries on from there."""
    by_id = {p["place_id"]: p for p in places}
    missing = sorted({pid for pid, _ in due if pid not in by_id})
    for pid in missing:
        print(f"FAILED observed: no coordinates for {pid}", file=sys.stderr)
    wanted = [(by_id[pid], day) for pid, day in due if pid in by_id]
    for start in range(0, len(wanted), OBSERVED_BATCH):
        if start:
            time.sleep(pause)
        batch = wanted[start:start + OBSERVED_BATCH]
        fetched_at, url = common.utc_now(), observed_url(batch)
        dest = common.Target(DOMAIN, SOURCE, "observed", "observed.json", snapshot=True, fetched_at=fetched_at)
        try:
            content = download(url)
            check_observed(json.loads(content), batch)
        except Exception as exc:
            code = exc.code if isinstance(exc, urllib.error.HTTPError) else None
            common.log_failure(dest, url=url, error=f"{type(exc).__name__}: {exc}", http_status=code)
            print(f"FAILED observed: {exc}", file=sys.stderr)
            return 1
        places_target = common.Target(DOMAIN, SOURCE, "observed_places", "places.json",
                                      snapshot=True, fetched_at=fetched_at)
        common.save_bytes(manifest([p for p, _ in batch]), places_target, url=None, http_status=None,
                          row_count=len(batch), store_on_change=False)
        row = common.save_bytes(content, dest, url=url, http_status=200, row_count=len(batch),
                                store_on_change=False)
        print(f"{row['status']:<18} observed {start + len(batch)}/{len(wanted)} game days, {row['bytes']:,} bytes",
              flush=True)
    return 1 if missing else 0


def due_game_days(wanted: set[GameDay], saved: set[GameDay], today: dt.date) -> list[GameDay]:
    """Old enough and not saved yet, newest first."""
    cutoff = str(today - dt.timedelta(days=OBSERVED_LAG_DAYS))
    return sorted((g for g in wanted - saved if g[1] <= cutoff), key=lambda g: (g[1], g[0]), reverse=True)


def run_observed() -> int:
    """One run at a time: on 2026-12-20 a scheduled run overlapped the first big one, fetched
    the same games again and used up the daily limit."""
    with open(common.data_root() / ".open_meteo_observed.lock", "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)  # freed when the process ends
        except BlockingIOError:
            print("FAILED observed: another run is still fetching", file=sys.stderr)
            return 1
        return _run_observed()


def _run_observed() -> int:
    from ingest import nflverse
    schedules = nflverse.Job(nflverse.BY_NAME["schedules"], None).target().path
    due = due_game_days(game_days(schedules), saved_game_days(), common.utc_now().date())
    places, _ = load_places(include_closed=True)
    print(f"{len(due)} game days to fetch", flush=True)
    return observed(places, due)


# --- Dictionary ------------------------------------------------------------------

def _cell_text(cell_html: str) -> str:
    """A table cell as plain text. Separate elements (several variable names in one cell)
    become separate words, not run together."""
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", cell_html)).split())


def html_tables(page: str) -> list[list[list[str]]]:
    """Every <table> on the page as rows of cell texts (header row first)."""
    tables = []
    for table in re.findall(r"<table.*?</table>", page, flags=re.S):
        rows = []
        for row in re.findall(r"<tr.*?</tr>", table, flags=re.S):
            cells = re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row, flags=re.S)
            if cells:
                rows.append([_cell_text(c) for c in cells])
        if rows:
            tables.append(rows)
    return tables


def docs_csvs(page: str) -> dict[str, tuple[bytes, int]]:
    """name -> (CSV bytes, row count) for each table in DOCS_TABLES found on the page.
    A table that has gone missing or changed its header is simply absent."""
    out = {}
    for name, (header, must_list) in DOCS_TABLES.items():
        for rows in html_tables(page):
            if rows[0] != header:
                continue
            if must_list and not any(must_list in r[0].split() for r in rows[1:]):
                continue
            buffer = io.StringIO()
            writer = csv.writer(buffer, lineterminator="\n")
            writer.writerows(r for r in rows if len(r) == len(header))
            out[name] = (buffer.getvalue().encode("utf-8"), len(rows) - 1)
            break
    return out


def dictionary() -> int:
    """Save the docs page and a CSV of each known table. Returns failures."""
    fetched_at = common.utc_now()
    page_target = common.Target(DOMAIN, SOURCE, "dictionary", "docs.html", snapshot=True, fetched_at=fetched_at)
    try:
        content = download(DOCS_URL)
    except Exception as exc:
        code = exc.code if isinstance(exc, urllib.error.HTTPError) else None
        common.log_failure(page_target, url=DOCS_URL, error=f"{type(exc).__name__}: {exc}", http_status=code)
        print(f"FAILED docs page: {exc}", file=sys.stderr)
        return 1
    row = common.save_bytes(content, page_target, url=DOCS_URL, http_status=200)
    print(f"{row['status']:<18} docs.html {row['bytes']:,} bytes")
    found = docs_csvs(content.decode("utf-8", errors="replace"))
    failures = 0
    for name in DOCS_TABLES:
        target = common.Target(DOMAIN, SOURCE, "dictionary", f"{name}.csv", snapshot=True, fetched_at=fetched_at)
        if name not in found:
            failures += 1
            common.log_failure(target, url=DOCS_URL, error="table not found on the docs page (layout changed?)")
            print(f"FAILED {name}: table not found", file=sys.stderr)
            continue
        csv_bytes, rows = found[name]
        row = common.save_bytes(csv_bytes, target, url=DOCS_URL, http_status=None, row_count=rows,
                                extra={"converted_from": "docs.html"})
        print(f"{row['status']:<18} {name}.csv {rows} rows")
    return failures


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python3 -m ingest.open_meteo", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("mode", choices=["list", "forecast", "observed", "dictionary"])
    args = parser.parse_args(argv)

    if args.mode == "dictionary":
        common.start()
        return 1 if dictionary() else 0
    if args.mode == "observed":
        common.start()
        return run_observed()
    places, skipped = load_places()
    if args.mode == "list":
        for p in places:
            print(f"{p['place_id']:<12} {p['latitude']:>8.3f} {p['longitude']:>9.3f}")
        for s in skipped:
            print(f"skipped {s}", file=sys.stderr)
        print(f"{len(places)} places; request: {forecast_url(places)}", file=sys.stderr)
        return 0
    if not places:
        print("no places: run python3 -m ingest.wikidata fetch first", file=sys.stderr)
        return 1
    common.start()
    return forecast(places)


if __name__ == "__main__":
    sys.exit(main())
