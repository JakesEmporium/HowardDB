"""Tests for ingest.nflverse_dictionaries (no network). Run: python3 -m unittest -v

The fixture tests/fixtures/dictionary_officials.rda is nflreadr's real file (MIT),
copied 2026-12-15, so the conversion is tested on what nflverse actually publishes.
"""

import csv
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ingest import common, nflverse, nflverse_dictionaries as nd

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "dictionary_officials.rda"

try:
    import rdata
except ImportError:
    rdata = None


class ListTests(unittest.TestCase):
    def test_covers_only_real_datasets(self):
        for d in nd.DICTIONARIES:
            for name in d.covers:
                self.assertIn(name, nflverse.BY_NAME, f"{d.name} covers unknown dataset {name}")

    def test_urls(self):
        self.assertEqual(nd.BY_NAME["pbp"].url, f"{nd.NFLREADR}/data/dictionary_pbp.rda")
        self.assertEqual(nd.BY_NAME["ftn_charting"].url, f"{nd.NFLREADR}/data-raw/dictionary_ftn_charting.csv")

    def test_names_are_unique(self):
        self.assertEqual(len(nd.BY_NAME), len(nd.DICTIONARIES))


@unittest.skipIf(rdata is None, "rdata not installed (run on the Pi)")
class ConvertTests(unittest.TestCase):
    def test_rda_to_csv_keeps_columns_and_rows(self):
        out, rows = nd.rda_to_csv(FIXTURE.read_bytes())
        table = list(csv.DictReader(io.StringIO(out.decode("utf-8"))))
        self.assertEqual(rows, len(table))
        self.assertGreater(rows, 0)
        self.assertEqual(list(table[0]), ["field", "data_type", "description"])

    def test_same_input_same_bytes(self):
        # store-on-change compares sha256, so the CSV must not vary between runs.
        content = FIXTURE.read_bytes()
        self.assertEqual(nd.rda_to_csv(content)[0], nd.rda_to_csv(content)[0])


@unittest.skipIf(rdata is None, "rdata not installed (run on the Pi)")
class FetchOneTests(unittest.TestCase):
    """fetch_one with the download faked: saves into a temp data root."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = mock.patch.dict(os.environ, {common.DATA_ROOT_ENV: self.tmp.name})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def fetch(self, d, content):
        with mock.patch.object(nd, "download", return_value=(content, 200)):
            return nd.fetch_one(d, common.utc_now())

    def test_saves_rda_and_csv_then_skips_when_unchanged(self):
        d = nd.BY_NAME["officials"]
        first = self.fetch(d, FIXTURE.read_bytes())
        self.assertEqual([r["status"] for r in first], ["saved", "saved"])
        self.assertIn("dataset=dictionaries/fetched_at=", first[0]["path"])
        self.assertTrue(first[1]["path"].endswith("dictionary_officials.csv"))
        self.assertEqual(first[1]["extra"], {"converted_from": "dictionary_officials.rda"})

        again = self.fetch(d, FIXTURE.read_bytes())
        self.assertEqual([r["status"] for r in again], ["skipped_unchanged", "skipped_unchanged"])

    def test_csv_dictionary_saved_as_is(self):
        d = nd.BY_NAME["ftn_charting"]
        rows = self.fetch(d, b"field_name,description\na,x\nb,y\n")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["row_count"], 2)
        self.assertTrue(rows[0]["path"].endswith("dictionary_ftn_charting.csv"))


if __name__ == "__main__":
    unittest.main()


class SilverCoversTests(unittest.TestCase):
    """The lookup table's covers list (SQL) must match covers= in the fetcher."""

    def test_sql_matches_python(self):
        sql = (Path(__file__).resolve().parents[1] / "dbt" / "models" / "silver" / "nfl"
               / "slv_nfl__field_dictionary.sql").read_text(encoding="utf-8")
        import re
        in_sql = set(re.findall(r"\('([a-z_]+)', '([a-z_]+)'\)", sql))
        in_python = {(d.name, c) for d in nd.DICTIONARIES for c in d.covers}
        self.assertEqual(in_sql, in_python)


class DocBlockTests(unittest.TestCase):
    """tools/dictionary_docs.py on a tiny fake dictionaries folder."""

    def test_latest_copy_wins_and_odd_rows_are_skipped(self):
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
        import dictionary_docs as dd
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for stamp, text in (("20261201T000000Z", "old"), ("20261215T000000Z", "new")):
                folder = root / f"fetched_at={stamp}"
                folder.mkdir()
                (folder / "dictionary_schedules.csv").write_text(
                    f"field,data_type,description\ngame_id,character,{text}\n", encoding="utf-8")
            (root / "fetched_at=20261215T000000Z" / "dictionary_roster_status.csv").write_text(
                "status,description\nACT,Active\n", encoding="utf-8")
            seed = root / "seed.csv"
            seed.write_text("dataset,field,data_type,description,described_by\n"
                            "league,name,text,League name,sleeper_docs\n"
                            "projections,stats.pts_ppr,number,PPR points,inferred\n", encoding="utf-8")
            blocks = dd.build(root, seed)
        self.assertEqual(blocks, {"nflverse__schedules__game_id": "new", "sleeper__league__name": "League name"})
