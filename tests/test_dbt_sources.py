"""The dbt bronze sources must list exactly the datasets ingest/nflverse.py fetches,
so a new dataset can't be fetched without being visible to dbt (or the reverse)."""

import re
import unittest
from pathlib import Path

from ingest import espn, nflverse, nflverse_dictionaries, open_meteo, sleeper, sportsdataverse, wikidata

SOURCES = Path(__file__).resolve().parents[1] / "dbt" / "models" / "bronze" / "nfl" / "_sources_nflverse.yml"
SLEEPER_SOURCES = SOURCES.with_name("_sources_sleeper.yml")
WIKIDATA_SOURCES = SOURCES.parents[1] / "reference" / "_sources_wikidata.yml"
OPEN_METEO_SOURCES = SOURCES.parents[1] / "weather" / "_sources_open_meteo.yml"
NBA = SOURCES.parents[1] / "nba"
SLEEPER_DICTIONARY = SOURCES.parents[3] / "seeds" / "bronze" / "nfl" / "dictionary_sleeper.csv"


class DbtSourcesTests(unittest.TestCase):
    def test_sources_match_fetcher(self):
        text = SOURCES.read_text(encoding="utf-8")
        tables = text.split("tables:", 1)[1]
        names = re.findall(r"^      - name: (\w+)$", tables, flags=re.MULTILINE)
        # The dictionaries come from their own fetcher and sit last in the list.
        self.assertEqual(names, [d.name for d in nflverse.DATASETS] + [nflverse_dictionaries.DATASET])

    def test_every_nflverse_dataset_has_bronze_model(self):
        models = {p.stem for p in SOURCES.parent.glob("brz_nflverse__*.sql")}
        expected = {f"brz_nflverse__{d.name}" for d in nflverse.DATASETS}
        self.assertEqual(expected - models, set())

    def test_wikidata_sources_match_fetcher(self):
        text = WIKIDATA_SOURCES.read_text(encoding="utf-8")
        tables = text.split("tables:", 1)[1]
        names = re.findall(r"^      - name: (\w+)$", tables, flags=re.MULTILINE)
        self.assertEqual(names, wikidata.DATASETS)

    def test_open_meteo_sources_match_fetcher(self):
        text = OPEN_METEO_SOURCES.read_text(encoding="utf-8")
        tables = text.split("tables:", 1)[1]
        names = re.findall(r"^      - name: (\w+)$", tables, flags=re.MULTILINE)
        self.assertEqual(names, open_meteo.DATASETS)

    def test_sleeper_sources_match_fetcher(self):
        text = SLEEPER_SOURCES.read_text(encoding="utf-8")
        tables = text.split("tables:", 1)[1]
        names = re.findall(r"^      - name: (\w+)$", tables, flags=re.MULTILINE)
        self.assertEqual(names, sleeper.DATASETS)

    def test_every_sleeper_dataset_has_dictionary_rows(self):
        import csv
        with open(SLEEPER_DICTIONARY, encoding="utf-8", newline="") as fh:
            described = {row["dataset"] for row in csv.DictReader(fh)}
        self.assertEqual(described, set(sleeper.DATASETS))


    def test_nba_sources_match_fetchers(self):
        for file, expected in [("_sources_espn.yml", espn.DATASETS),
                               ("_sources_sleeper_nba.yml", sleeper.NBA_DATASETS),
                               ("_sources_sportsdataverse.yml", [d.name for d in sportsdataverse.DATASETS])]:
            with self.subTest(file):
                tables = (NBA / file).read_text(encoding="utf-8").split("tables:", 1)[1]
                names = re.findall(r"^      - name: (\w+)$", tables, flags=re.MULTILINE)
                self.assertEqual(names, expected)

    def test_every_nba_dataset_has_bronze_model(self):
        models = {p.stem for p in NBA.glob("brz_*.sql")}
        expected = ({f"brz_espn__{d}" for d in espn.DATASETS}
                    | {f"brz_sleeper_nba__{d}" for d in sleeper.NBA_DATASETS}
                    | {f"brz_sportsdataverse__{d.name}" for d in sportsdataverse.DATASETS})
        self.assertEqual(expected - models, set())

    def test_every_nba_model_is_described(self):
        described = set()
        for path in NBA.glob("_models_*.yml"):
            described |= set(re.findall(r"^  - name: (\w+)$", path.read_text(encoding="utf-8"), flags=re.MULTILINE))
        self.assertEqual({p.stem for p in NBA.glob("brz_*.sql")} - described, set())


if __name__ == "__main__":
    unittest.main()
