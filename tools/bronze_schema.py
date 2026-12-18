"""Print the real columns of every nflverse bronze dataset, to write bronze models from.

For each dataset in ingest/nflverse.py DATASETS: files, rows, seasons, then one line per
column inside the files (folder keys such as season= are left out) with its DuckDB type.
A column is flagged when its type differs between files, when it is missing from some
seasons, or when the dataset's nflverse dictionary does not list it. Reads file metadata
and the latest saved dictionaries only; writes nothing.

Run on the server as ADMIN_USER, from the repo folder:
    /var/lib/PIPELINE_USER/venv/bin/python tools/bronze_schema.py > bronze_schema.txt
    /var/lib/PIPELINE_USER/venv/bin/python tools/bronze_schema.py pbp snap_counts   # some only
Point PIPELINE_DATA_ROOT at a copy to run it on the desktop.
"""

import os
import re
import sys
from collections import defaultdict
from pathlib import Path

import duckdb

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ingest.nflverse import DATASETS  # noqa: E402
from ingest.nflverse_dictionaries import DICTIONARIES  # noqa: E402

root = Path(os.environ.get("PIPELINE_DATA_ROOT", "/srv/data"))
base = root / "raw" / "domain=nfl" / "source=nflverse"
con = duckdb.connect()  # in memory: reads files, writes nothing


def season_of(path: Path) -> int | None:
    m = re.search(r"season=(\d{4})", str(path)) or re.search(r"_(\d{4})\.(parquet|csv)$", path.name)
    return int(m.group(1)) if m else None


def reader(path: Path) -> str:
    fn = "read_csv_auto" if path.suffix == ".csv" else "read_parquet"
    # Columns inside the file only; dbt adds the folder keys (season=, fetched_at=).
    return f"{fn}('{path.as_posix()}', hive_partitioning = false)"


def dictionary_fields() -> dict[str, set[str]]:
    """Dataset name -> field names from the latest saved copy of its dictionaries."""
    folder = base / "dataset=dictionaries"
    versions = sorted(folder.glob("fetched_at=*")) if folder.exists() else []
    if not versions:
        return {}
    latest = versions[-1]
    out: dict[str, set[str]] = defaultdict(set)
    for d in DICTIONARIES:
        csv = latest / f"dictionary_{d.name}.csv"
        if d.name == "roster_status" or not csv.exists():
            continue
        cols = {c[0].lower(): c[0] for c in con.execute(f"select * from {reader(csv)} limit 0").description}
        field_col = cols.get("field") or cols.get("field_name")
        if not field_col:
            continue
        names = {r[0].lower() for r in con.execute(f'select "{field_col}" from {reader(csv)}').fetchall() if r[0]}
        for ds in d.covers:
            out[ds] |= names
    return out


def describe(name: str, dict_fields: dict[str, set[str]]) -> None:
    folder = base / f"dataset={name}"
    files = sorted(p for p in folder.rglob("*") if p.suffix in (".parquet", ".csv")) if folder.exists() else []
    print(f"\n## {name}")
    if not files:
        print("   (no files)")
        return

    types: dict[str, dict[str, list[Path]]] = defaultdict(lambda: defaultdict(list))
    order: list[str] = []
    rows = 0
    for f in files:
        for col, typ, *_ in con.execute(f"describe select * from {reader(f)}").fetchall():
            if col not in types:
                order.append(col)
            types[col][typ].append(f)
        rows += con.execute(f"select count(*) from {reader(f)}").fetchone()[0]

    seasons = sorted({s for f in files if (s := season_of(f)) is not None})
    versions = len({m.group(0) for f in files if (m := re.search(r"fetched_at=[^/\\]+", str(f)))})
    if not seasons and "season" in types:
        lo, hi = con.execute(
            f"select min(season), max(season) from {reader(files[-1])}").fetchone()
        span = f"seasons {lo}-{hi} (column)"
    else:
        span = f"seasons {seasons[0]}-{seasons[-1]}" if seasons else "no season"
    extra = f", {versions} fetched_at versions" if versions else ""
    print(f"   {len(files)} files, {rows:,} rows, {span}{extra}, {len(order)} columns")

    known = dict_fields.get(name)
    if known is None:
        print("   (no nflverse dictionary)")
    for col in order:
        by_type = types[col]
        flags = []
        if len(by_type) > 1:
            flags.append("types differ: " + ", ".join(
                f"{t} ({len(fs)} files)" for t, fs in sorted(by_type.items(), key=lambda kv: -len(kv[1]))))
        present = [f for fs in by_type.values() for f in fs]
        if len(present) < len(files):
            ss = sorted({s for f in present if (s := season_of(f)) is not None})
            flags.append(f"in {len(present)}/{len(files)} files" + (f", seasons {ss[0]}-{ss[-1]}" if ss else ""))
        if known is not None and col.lower() not in known:
            flags.append("not in dictionary")
        typ = max(by_type, key=lambda t: len(by_type[t]))
        print(f"   {col:<34} {typ:<14}" + ("  ! " + "; ".join(flags) if flags else ""))
    if known:
        unused = sorted(known - {c.lower() for c in order})
        if unused:
            print(f"   dictionary fields not in the data: {', '.join(unused)}")


wanted = sys.argv[1:]
unknown = set(wanted) - {d.name for d in DATASETS}
if unknown:
    sys.exit(f"unknown dataset(s): {', '.join(sorted(unknown))}")
print(f"nflverse bronze columns under {base}")
fields = dictionary_fields()
for d in DATASETS:
    if d.name in ("schedules",) and not wanted:
        continue  # already has a bronze model
    if not wanted or d.name in wanted:
        describe(d.name, fields)
