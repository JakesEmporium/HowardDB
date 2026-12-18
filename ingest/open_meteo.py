"""Bronze fetcher for Open-Meteo weather forecasts at every current place.

Writes raw/domain=weather/source=open_meteo/dataset=.../fetched_at=.../ using ingest.common:

    forecast/forecast.json     one multi-location request (weather plan decision 8): every
                               current place, every model, hourly, 16 days. A JSON list,
                               one element per place, in the order of places.json.
    forecast_places/places.json  which place each element is (index, place_id, the
                               latitude/longitude sent). Saved with every forecast, since
                               Open-Meteo's reply only gives the grid point it used.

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

Free tier (checked 2026-12-17): non-commercial, 10,000 calls/day, 5,000/hour, 600/minute.
A call over 10 variables or 2 weeks counts extra (16 days = ~1.14). Assuming every place
and model counts separately, a snapshot is 53 places x 4 models x 1.14 = ~240 calls (~970 a day).
Data is CC BY 4.0: credit "Weather data by Open-Meteo.com" wherever it is shown.
"""

from __future__ import annotations

import argparse
import csv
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
DATASETS = ["forecast", "forecast_places"]

FORECAST_API = "https://api.open-meteo.com/v1/forecast"
VARIABLES = [
    "temperature_2m", "apparent_temperature", "wind_speed_10m", "wind_gusts_10m",
    "wind_direction_10m", "precipitation", "snowfall", "weather_code",
    "relative_humidity_2m", "dew_point_2m",
]
MODELS = ["best_match", "gfs_seamless", "ecmwf_ifs025", "icon_seamless"]
FORECAST_DAYS = 16
MAX_RETRIES = 5


# --- Places -------------------------------------------------------------------

def _best_statement(entity: dict, pid: str) -> dict | None:
    """Preferred rank first, else the first normal one; never deprecated."""
    statements = [s for s in entity.get("claims", {}).get(pid, []) if s.get("rank") != "deprecated"]
    preferred = [s for s in statements if s.get("rank") == "preferred"]
    return (preferred or statements or [None])[0]


def place_from_entity(place_id: str, entity: dict) -> dict | None:
    """The place's coordinates (3 decimals, decision 2), or None if it has none or is
    closed or demolished (Wikidata P3999 / P576), since nobody plays there now."""
    if _best_statement(entity, "P3999") or _best_statement(entity, "P576"):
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


def load_places(seed: Path = wikidata.PLACES_SEED, root: Path | None = None) -> tuple[list[dict], list[str]]:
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
        place = place_from_entity(row["place_id"], entity)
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
            print(f"  rate-limited, waiting {wait}s", file=sys.stderr)
            time.sleep(wait)
    raise RuntimeError("unreachable")


def check_reply(data: Any, expected: int) -> None:
    """Open-Meteo answers one location as an object and several as a list."""
    if isinstance(data, dict) and data.get("error"):
        raise ValueError(f"API error: {data.get('reason')}")
    items = data if isinstance(data, list) else [data]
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python3 -m ingest.open_meteo", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("mode", choices=["list", "forecast"])
    args = parser.parse_args(argv)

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
