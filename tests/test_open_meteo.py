"""Open-Meteo fetcher: which places it asks for and how it checks the reply."""

import csv
import json
import tempfile
import unittest
import urllib.parse
from pathlib import Path

from ingest import open_meteo


def coord(lat, lon, rank="normal"):
    return {"rank": rank, "mainsnak": {"datavalue": {"value": {"latitude": lat, "longitude": lon}}}}


def date(rank="normal"):
    return {"rank": rank, "mainsnak": {"datavalue": {"value": {"time": "+2001-01-01T00:00:00Z"}}}}


class PlaceTests(unittest.TestCase):
    def test_preferred_coordinate_wins_and_rounds(self):
        e = {"claims": {"P625": [coord(1.11111, 2.22222), coord(3.33333, 4.44444, "preferred")]}}
        self.assertEqual(open_meteo.place_from_entity("Q1", e),
                         {"place_id": "Q1", "latitude": 3.333, "longitude": 4.444})

    def test_demolished_or_closed_skipped(self):
        for pid in ("P576", "P3999"):
            e = {"claims": {"P625": [coord(1, 2)], pid: [date()]}}
            self.assertIsNone(open_meteo.place_from_entity("Q1", e))

    def test_deprecated_closure_ignored(self):
        e = {"claims": {"P625": [coord(1, 2)], "P576": [date("deprecated")]}}
        self.assertIsNotNone(open_meteo.place_from_entity("Q1", e))

    def test_no_coordinates_skipped(self):
        self.assertIsNone(open_meteo.place_from_entity("Q1", {"claims": {}}))

    def test_load_places_reads_latest_saved_record(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            seed = root / "places.csv"
            with open(seed, "w", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh)
                w.writerow(["place_id", "kind", "wikidata_id", "name", "roof_type", "notes"])
                w.writerows([["Q2", "venue", "Q2", "b", "dome", ""], ["Q1", "venue", "Q1", "a", "outdoor", ""],
                             ["Q3", "venue", "Q3", "c", "outdoor", ""]])
            base = root / "domain=reference" / "source=wikidata" / "dataset=entities"
            for stamp, lat in (("20261201T000000Z", 10.0), ("20261217T000000Z", 20.0)):
                (base / f"fetched_at={stamp}").mkdir(parents=True)
                for q in ("Q1", "Q2"):
                    (base / f"fetched_at={stamp}" / f"{q}.json").write_text(json.dumps(
                        {"entities": {q: {"claims": {"P625": [coord(lat, 5.0)]}}}}))
            places, skipped = open_meteo.load_places(seed, root)
            self.assertEqual([p["place_id"] for p in places], ["Q1", "Q2"])
            self.assertEqual(places[0]["latitude"], 20.0)
            self.assertEqual(len(skipped), 1)


class RequestTests(unittest.TestCase):
    PLACES = [{"place_id": "Q1", "latitude": 1.5, "longitude": -2.25},
              {"place_id": "Q2", "latitude": 3.0, "longitude": 4.0}]

    def test_url_lists_places_in_order_and_asks_utc(self):
        q = urllib.parse.parse_qs(urllib.parse.urlparse(open_meteo.forecast_url(self.PLACES)).query)
        self.assertEqual(q["latitude"], ["1.500,3.000"])
        self.assertEqual(q["longitude"], ["-2.250,4.000"])
        self.assertEqual(q["timezone"], ["GMT"])
        self.assertEqual(len(q["hourly"][0].split(",")), 10)  # over 10 costs extra calls

    def test_manifest_indexes_match_request_order(self):
        rows = json.loads(open_meteo.manifest(self.PLACES))
        self.assertEqual([(r["index"], r["place_id"]) for r in rows], [(0, "Q1"), (1, "Q2")])

    def test_check_reply(self):
        open_meteo.check_reply([{}, {}], 2)
        open_meteo.check_reply({}, 1)
        with self.assertRaises(ValueError):
            open_meteo.check_reply([{}], 2)
        with self.assertRaises(ValueError):
            open_meteo.check_reply({"error": True, "reason": "bad"}, 1)


class DictionaryTests(unittest.TestCase):
    PAGE = """<h2>x</h2><table><tr><th>Variable</th><th>Valid time</th><th>Unit</th><th>Description</th></tr>
      <tr><td><span>temperature_2m</span></td><td>Instant</td><td>&deg;C</td><td>Air temperature</td></tr>
      <tr><td><span>wind_speed_10m</span><br><span>wind_speed_80m</span></td><td>Instant</td><td>km/h</td><td>Wind
          speed</td></tr></table>
      <table><tr><th>Code</th><th>Description</th></tr><tr><td>0</td><td>Clear sky</td></tr></table>"""

    def test_tables_become_csvs_with_published_headers(self):
        got = open_meteo.docs_csvs(self.PAGE)
        self.assertEqual(sorted(got), ["hourly_variables", "weather_codes"])
        text, rows = got["hourly_variables"]
        self.assertEqual(rows, 2)
        lines = text.decode("utf-8").splitlines()
        self.assertEqual(lines[0], "Variable,Valid time,Unit,Description")
        self.assertEqual(lines[1], "temperature_2m,Instant,\u00b0C,Air temperature")
        self.assertEqual(lines[2], "wind_speed_10m wind_speed_80m,Instant,km/h,Wind speed")

    def test_header_match_needs_the_identifying_variable(self):
        page = self.PAGE.replace("temperature_2m<", "temperature_1000hPa<")
        self.assertNotIn("hourly_variables", open_meteo.docs_csvs(page))


if __name__ == "__main__":
    unittest.main()
