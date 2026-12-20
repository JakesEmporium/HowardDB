"""Open-Meteo fetcher: which places it asks for and how it checks the reply."""

import csv
import datetime as dt
import json
import os
import re
import tempfile
import unittest
import urllib.error
import urllib.parse
from pathlib import Path
from unittest import mock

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


def reply(day, **extra):
    first = dt.date.fromisoformat(day) - dt.timedelta(days=1)
    time = [f"{first + dt.timedelta(days=d)}T{h:02d}:00" for d in range(3) for h in range(24)]
    return {"hourly": {"time": time, **{v: [1.0] * 72 for v in open_meteo.VARIABLES}, **extra}}


class ObservedTests(unittest.TestCase):
    A = {"place_id": "Q1", "latitude": 42.774, "longitude": -78.787}
    B = {"place_id": "Q2", "latitude": 39.049, "longitude": -94.484}

    def test_closed_places_are_kept_only_when_asked(self):
        entity = {"claims": {"P625": [coord(1.0, 2.0)], "P576": [date()]}}
        self.assertIsNone(open_meteo.place_from_entity("Q1", entity))
        self.assertIsNotNone(open_meteo.place_from_entity("Q1", entity, include_closed=True))

    def test_each_place_gets_its_own_three_days(self):
        query = urllib.parse.parse_qs(urllib.parse.urlparse(
            open_meteo.observed_url([(self.A, "2025-01-05"), (self.B, "2024-12-31")])).query)
        self.assertEqual(query["start_date"], ["2025-01-04,2024-12-30"])
        self.assertEqual(query["end_date"], ["2025-01-06,2025-01-01"])
        self.assertEqual(query["hourly"], [",".join(open_meteo.VARIABLES)])

    def test_reply_must_match_exactly_what_was_asked(self):
        batch = [(self.A, "2025-01-05")]
        open_meteo.check_observed(reply("2025-01-05"), batch)
        for bad in (reply("2025-01-05", cloud_cover=[1] * 72), reply("2025-01-04"),
                    reply("2025-01-05", temperature_2m=[None] * 72)):
            with self.assertRaises(ValueError):
                open_meteo.check_observed(bad, batch)

    def test_due_is_old_enough_not_saved_and_newest_first(self):
        wanted = {("Q1", "2026-12-14"), ("Q2", "2026-12-13"), ("Q1", "2026-12-15"), ("Q1", "1999-09-12")}
        due = open_meteo.due_game_days(wanted, {("Q2", "2026-12-13")}, dt.date(2026, 12, 20))
        self.assertEqual(due, [("Q1", "2026-12-14"), ("Q1", "1999-09-12")])

    def test_saved_game_days_are_read_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "domain=weather" / "source=open_meteo"
            for dataset, name, data in (
                ("observed", "observed.json", json.dumps([reply("2025-01-05"), reply("2024-12-31")]).encode()),
                ("observed_places", "places.json", open_meteo.manifest([self.A, self.B])),
            ):
                folder = base / f"dataset={dataset}" / "fetched_at=20261220T000000Z"
                folder.mkdir(parents=True)
                (folder / name).write_bytes(data)
            self.assertEqual(open_meteo.saved_game_days(Path(tmp)),
                             {("Q1", "2025-01-05"), ("Q2", "2024-12-31")})


class GameDayTests(unittest.TestCase):
    def test_override_beats_stadium_id(self):
        try:
            import duckdb
        except ImportError:
            self.skipTest("needs duckdb")
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            duckdb.sql("select * from (values ('g1', 'X', '2025-10-05'), ('g2', 'X', '2025-10-12')) "
                       "t(game_id, stadium_id, gameday)").write_parquet(str(tmp / "s.parquet"))
            (tmp / "m.csv").write_text("stadium_id,place_id\nX,Q1\n")
            (tmp / "o.csv").write_text("game_id,place_id,notes\ng2,Q2,London\n")
            self.assertEqual(open_meteo.game_days(tmp / "s.parquet", tmp / "m.csv", tmp / "o.csv"),
                             {("Q1", "2025-10-05"), ("Q2", "2025-10-12")})


class LimitTests(unittest.TestCase):
    def test_daily_limit_fails_instead_of_waiting(self):
        error = urllib.error.HTTPError("u", 429, "x", {"Retry-After": "33090"}, None)
        with mock.patch("urllib.request.urlopen", side_effect=error), mock.patch("time.sleep") as sleep:
            with self.assertRaises(urllib.error.HTTPError):
                open_meteo.download("https://x.example")
        sleep.assert_not_called()

    def test_second_observed_run_refuses_to_start(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, PIPELINE_DATA_ROOT=tmp):
            with mock.patch.object(open_meteo, "_run_observed", side_effect=lambda: open_meteo.run_observed()):
                self.assertEqual(open_meteo.run_observed(), 1)
            with mock.patch.object(open_meteo, "_run_observed", return_value=0):
                self.assertEqual(open_meteo.run_observed(), 0)


class ColumnTests(unittest.TestCase):
    """No column without a description (Jake, 2026-12-20), and observed adds none."""

    def columns(self, model):
        import yaml
        folder = Path(__file__).resolve().parents[1] / "dbt" / "models" / "bronze" / "weather"
        models = yaml.safe_load((folder / "_models_open_meteo.yml").read_text(encoding="utf-8"))["models"]
        described = {c["name"]: c.get("description") for m in models if m["name"] == model for c in m["columns"]}
        sql = (folder / f"{model}.sql").read_text(encoding="utf-8")
        body = re.search(r"^select\n(.*?)^from ", sql, flags=re.M | re.S).group(1)
        selected = [re.split(r"\s", line.strip().rstrip(","))[-1] for line in body.splitlines()]
        return selected, described

    def test_observed_has_the_forecast_columns_all_described(self):
        for suffix in ("", "_places"):
            forecast, _ = self.columns(f"brz_open_meteo__forecast{suffix}")
            observed, described = self.columns(f"brz_open_meteo__observed{suffix}")
            self.assertEqual(observed, forecast)
            self.assertEqual(set(observed), {name for name, text in described.items() if text})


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
