"""Shared by the pages: where the public extracts are, and how to read one.

The build sets HOWARDDB_SITE_DATA to the folder export.py wrote. Pages read only from
there, never from the database, so the site can only show what export.py made public.
"""
import json
import os
from datetime import datetime
from pathlib import Path

import duckdb
import pandas as pd

DATA = Path(os.environ.get("HOWARDDB_SITE_DATA", "data"))


def extract(name: str) -> pd.DataFrame:
    """One public extract, by the name it has in export.py."""
    return duckdb.read_parquet(str(DATA / f"{name}.parquet")).df()


def built_at() -> str:
    """The day export.py ran (UTC), for the 'data as of' box on each page."""
    meta = json.loads((DATA / "_export.json").read_text())
    day = datetime.strptime(meta["exported_at"][:10], "%Y-%m-%d")
    return f"{day:%b} {day.day}"  # "Dec 19": short enough for a value box
