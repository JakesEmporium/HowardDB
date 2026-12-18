"""Bronze fetcher for Wikidata: the full record of every place in the places seed, the
properties those records use, and the names of the items they point to.

Writes raw/domain=reference/source=wikidata/dataset=.../fetched_at=.../ using
ingest.common, so every file is saved safely, skipped when unchanged and logged.

    entities/      <QID>.json, one per place, exactly as Special:EntityData serves it
                   (every claim, label and sitelink: keep-all, decision 0007).
    properties/    <PID>.json, one per property any place uses: its label and
                   description, which is what each field means (like the nflverse
                   dictionaries). Fetched once; Wikidata rarely redefines a property.
    linked_labels/ items_<n>.json: English labels and descriptions of the items the
                   places point to (city, country, surface, owner...), 50 per request,
                   so silver can show names instead of QIDs.

Which places: dbt/seeds/silver/reference/places.csv, rows with a wikidata_id. The seed is
hand-checked (stadium_id -> wikidata_id), so the fetcher never searches Wikidata.

Usage, on the server as the pipeline user:

    python3 -m ingest.wikidata list            # the places it would fetch
    python3 -m ingest.wikidata fetch           # monthly is plenty; places rarely change
    python3 -m ingest.wikidata fetch --dry-run

Wikidata content is CC0. Read-only GETs (decision 0001), paced, and Retry-After is obeyed
on 429 (Wikidata rate-limits bursts; seen 2026-12-17).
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
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

from ingest import common

DOMAIN = "reference"
SOURCE = "wikidata"
#: Every dataset= folder this module writes. dbt/models/bronze/reference/_sources_wikidata.yml
#: must list the same names (tests/test_dbt_sources.py).
DATASETS = ["entities", "properties", "linked_labels"]

ENTITY_DATA = "https://www.wikidata.org/wiki/Special:EntityData/{id}.json"
API = "https://www.wikidata.org/w/api.php"
#: wbgetentities takes at most 50 IDs per request.
BATCH = 50
PAUSE = 1.0
MAX_RETRIES = 5

ROOT = Path(__file__).resolve().parents[1]
PLACES_SEED = ROOT / "dbt" / "seeds" / "silver" / "reference" / "places.csv"


def target(dataset: str, filename: str, fetched_at: datetime) -> common.Target:
    """Every file of one run shares one fetched_at folder; unchanged files are skipped."""
    return common.Target(DOMAIN, SOURCE, dataset, filename, snapshot=True, fetched_at=fetched_at)


def load_place_ids(path: Path = PLACES_SEED) -> list[str]:
    """The distinct wikidata_ids in the places seed, in seed order."""
    with open(path, encoding="utf-8", newline="") as fh:
        ids = [row["wikidata_id"].strip() for row in csv.DictReader(fh)]
    return list(dict.fromkeys(i for i in ids if i))


def entity_of(data: dict, entity_id: str) -> dict:
    """The one entity in a Special:EntityData reply. Wikidata follows redirects, so the
    key can be the merged-into ID rather than the one asked for."""
    entities = data["entities"]
    return entities.get(entity_id) or next(iter(entities.values()))


def property_ids(entity: dict) -> set[str]:
    """Every property the entity uses: on its claims, their qualifiers and references."""
    found: set[str] = set()
    for pid, statements in entity.get("claims", {}).items():
        found.add(pid)
        for st in statements:
            found.update(st.get("qualifiers", {}))
            for ref in st.get("references", []):
                found.update(ref.get("snaks", {}))
    return found


def _item_ids_in(snak: dict) -> Iterable[str]:
    value = snak.get("datavalue", {}).get("value")
    if isinstance(value, dict) and value.get("entity-type") == "item" and value.get("id"):
        yield value["id"]


def linked_item_ids(entity: dict) -> set[str]:
    """Items the entity's claims and qualifiers point to (city, country, owner...).
    References are left out: they point to sources (newspapers, databases), not facts."""
    found: set[str] = set()
    for statements in entity.get("claims", {}).values():
        for st in statements:
            found.update(_item_ids_in(st.get("mainsnak", {})))
            for snaks in st.get("qualifiers", {}).values():
                for snak in snaks:
                    found.update(_item_ids_in(snak))
    return found


def batches(ids: Iterable[str], size: int = BATCH) -> list[list[str]]:
    ordered = sorted(set(ids), key=lambda i: (i[0], int(i[1:])))
    return [ordered[i:i + size] for i in range(0, len(ordered), size)]


def labels_url(ids: list[str]) -> str:
    return API + "?" + urllib.parse.urlencode({
        "action": "wbgetentities", "ids": "|".join(ids), "props": "labels|descriptions",
        "languages": "en", "format": "json",
    })


class Fetcher:
    """One request at a time, paced, obeying Retry-After. A failure is logged and
    counted; the run carries on."""

    def __init__(self, fetched_at: datetime, pause: float = PAUSE) -> None:
        self.fetched_at = fetched_at
        self.pause = pause
        self.failures = 0

    def _download(self, url: str) -> bytes:
        request = urllib.request.Request(url, headers={"User-Agent": common.USER_AGENT})
        for attempt in range(MAX_RETRIES):
            if self.pause:
                time.sleep(self.pause)
            try:
                with urllib.request.urlopen(request, timeout=60) as response:
                    return response.read()
            except urllib.error.HTTPError as exc:
                if exc.code != 429 or attempt == MAX_RETRIES - 1:
                    raise
                wait = int(exc.headers.get("Retry-After") or 15) + 1
                print(f"  rate-limited, waiting {wait}s", file=sys.stderr)
                time.sleep(wait)
        raise RuntimeError("unreachable")

    def fetch(self, url: str, dataset: str, filename: str) -> Any:
        """Download, check it parses, save (or skip unchanged), log. Parsed JSON or None."""
        dest = target(dataset, filename, self.fetched_at)
        try:
            content = self._download(url)
            data = json.loads(content)
            if "error" in data:
                raise ValueError(f"API error: {data['error']}")
        except Exception as exc:
            self.failures += 1
            code = exc.code if isinstance(exc, urllib.error.HTTPError) else None
            common.log_failure(dest, url=url, error=f"{type(exc).__name__}: {exc}", http_status=code)
            print(f"FAILED {url}: {exc}", file=sys.stderr)
            return None
        row = common.save_bytes(content, dest, url=url, http_status=200)
        print(f"{row['status']:<18} {dataset}/{filename} {row['bytes']:,} bytes")
        return data


def run(place_ids: list[str], *, with_properties: bool = True) -> int:
    f = Fetcher(common.utc_now())
    props: set[str] = set()
    linked: set[str] = set()
    for qid in place_ids:
        data = f.fetch(ENTITY_DATA.format(id=qid), "entities", f"{qid}.json")
        if data is None:
            continue
        entity = entity_of(data, qid)
        props |= property_ids(entity)
        linked |= linked_item_ids(entity)
    if with_properties:
        for pid in sorted(props, key=lambda p: int(p[1:])):
            f.fetch(ENTITY_DATA.format(id=pid), "properties", f"{pid}.json")
    for n, ids in enumerate(batches(linked - set(place_ids)), start=1):
        f.fetch(labels_url(ids), "linked_labels", f"items_{n:03d}.json")
    print(f"done: {len(place_ids)} places, {len(props)} properties, {len(linked)} linked items, "
          f"{f.failures} failed")
    return f.failures


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python3 -m ingest.wikidata", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("mode", choices=["list", "fetch"])
    parser.add_argument("--ids", help="comma-separated QIDs (default: every place in the seed)")
    parser.add_argument("--skip-properties", action="store_true",
                        help="don't refetch the property definitions")
    parser.add_argument("--dry-run", action="store_true", help="print the URLs, fetch nothing")
    args = parser.parse_args(argv)

    ids = args.ids.split(",") if args.ids else load_place_ids()
    if args.mode == "list" or args.dry_run:
        for qid in ids:
            print(ENTITY_DATA.format(id=qid))
        print(f"{len(ids)} places", file=sys.stderr)
        return 0
    common.start()
    return 1 if run(ids, with_properties=not args.skip_properties) else 0


if __name__ == "__main__":
    sys.exit(main())
