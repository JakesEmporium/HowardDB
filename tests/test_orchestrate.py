"""orchestrate/fetch_jobs.py, the table Dagster builds fetch assets and schedules from,
must match the fetchers and the dbt sources, and a source moved to Dagster must not keep
a systemd timer (two schedulers for one fetch). No Dagster import: runs in the pipeline
venv like the other tests."""

import re
import unittest
from importlib import import_module
from pathlib import Path

from orchestrate.fetch_jobs import FETCHES

REPO = Path(__file__).resolve().parents[1]
BRONZE = REPO / "dbt" / "models" / "bronze"


def dbt_source_tables(source: str) -> set[str]:
    """Every table of a dbt source, across all bronze _sources_*.yml files."""
    tables: set[str] = set()
    for path in BRONZE.glob("*/_sources_*.yml"):
        text = path.read_text(encoding="utf-8")
        for block in re.split(r"^  - name: ", text, flags=re.MULTILINE)[1:]:
            if block.split("\n", 1)[0].strip() == source:
                tables |= set(re.findall(r"^      - name: (\w+)$", block, flags=re.MULTILINE))
    return tables


class FetchJobsTests(unittest.TestCase):
    def test_names_unique(self):
        names = [f.name for f in FETCHES]
        self.assertEqual(len(names), len(set(names)))

    def test_datasets_are_dbt_source_tables(self):
        for f in FETCHES:
            with self.subTest(f.name):
                self.assertTrue(set(f.datasets) <= dbt_source_tables(f.dbt_source),
                                f"{f.datasets} not all tables of dbt source {f.dbt_source}")

    def test_each_dataset_has_one_fetcher(self):
        keys = [(f.dbt_source, d) for f in FETCHES for d in f.datasets]
        self.assertEqual(len(keys), len(set(keys)))

    def test_datasets_match_fetcher_module(self):
        for f in FETCHES:
            with self.subTest(f.name):
                mod = import_module(f.module)
                written = {getattr(d, "name", d) for d in getattr(mod, "DATASETS", None) or [mod.DATASET]}
                written |= set(getattr(mod, "NBA_DATASETS", ()))  # Sleeper: the NBA adds stats
                self.assertTrue(set(f.datasets) <= written)
                # A fetcher for several sports (Sleeper) lists them in DOMAINS.
                self.assertIn(f.domain, getattr(mod, "DOMAINS", (mod.DOMAIN,)))

    def test_reads_are_fetched_datasets(self):
        fetched = {(f.dbt_source, d) for f in FETCHES for d in f.datasets}
        for f in FETCHES:
            for r in f.reads:
                self.assertIn(r, fetched, f.name)

    def test_nflverse_lists_every_dataset(self):
        from ingest import nflverse
        f = next(f for f in FETCHES if f.module == "ingest.nflverse")
        self.assertEqual(f.datasets, tuple(d.name for d in nflverse.DATASETS))

    def test_sleeper_lists_every_dataset(self):
        from ingest import sleeper
        f = next(f for f in FETCHES if f.module == "ingest.sleeper")
        self.assertEqual(f.datasets, tuple(sleeper.DATASETS))

    def test_schedules(self):
        names = [s.name for f in FETCHES for s in f.schedules]
        self.assertEqual(len(names), len(set(names)))
        for f in FETCHES:
            for s in f.schedules:
                with self.subTest(s.name):
                    self.assertEqual(len(s.cron.split()), 5)
                    if s.datasets:
                        self.assertIsNotNone(f.subset_flag, "a subset schedule needs subset_flag")
                        self.assertTrue(set(s.datasets) <= set(f.datasets))

    def test_moved_timers_are_gone_from_ops_systemd(self):
        for f in FETCHES:
            for s in filter(lambda s: s.replaces_timer, f.schedules):
                unit = REPO / "ops" / "systemd" / s.replaces_timer
                self.assertFalse(unit.exists(), f"{unit.name} still in ops/systemd/; Dagster runs it now")


    def test_sleeper_nba_lists_every_nba_dataset(self):
        from ingest import sleeper
        f = next(f for f in FETCHES if f.name == "sleeper_nba")
        self.assertEqual(f.datasets, tuple(sleeper.NBA_DATASETS))
        self.assertEqual(f.args[-2:], ("--sport", "nba"))


if __name__ == "__main__":
    unittest.main()
