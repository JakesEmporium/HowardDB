"""orchestrate/alerts.py (nothing is really sent) and the staleness limits. No Dagster import."""

import io
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from orchestrate import alerts
from orchestrate.fetch_jobs import FETCHES, is_stale

URL = "https://ntfy.example/secret-topic"


class MessageTests(unittest.TestCase):
    def test_names_job_and_steps_once(self):
        self.assertEqual(alerts.failure_message("j", ["b", "a", "b"]),
                         "j failed at: a, b. Details in the Dagster UI.")
        self.assertEqual(alerts.failure_message("j", []), "j failed. Details in the Dagster UI.")


class ConfigTests(unittest.TestCase):
    def load(self, text):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "alerts.yml"
            path.write_text(text, encoding="utf-8")
            return alerts.load_url(path)

    def test_reads_url(self):
        self.assertEqual(self.load(f'ntfy_url: "{URL}"'), URL)

    def test_missing_empty_or_example_config_is_an_error(self):
        with self.assertRaisesRegex(RuntimeError, "alerts.example.yml"):
            alerts.load_url(Path("/nonexistent/alerts.yml"))
        example = (alerts.CONFIG.parent / "alerts.example.yml").read_text(encoding="utf-8")
        for text in ("", example):
            with self.assertRaisesRegex(RuntimeError, "ntfy_url"):
                self.load(text)

    def test_real_config_is_ignored_by_git(self):
        ignored = (alerts.CONFIG.parents[1] / ".gitignore").read_text(encoding="utf-8").splitlines()
        self.assertIn("config/alerts.yml", ignored)


@mock.patch.object(alerts, "PAUSE", 0)
@mock.patch.object(alerts, "load_url", return_value=URL)
class SendTests(unittest.TestCase):
    def test_retries_then_succeeds(self, _):
        with mock.patch("urllib.request.urlopen",
                        side_effect=[urllib.error.URLError("down"), io.BytesIO()]) as urlopen:
            alerts.send("hello")
        self.assertEqual(urlopen.call_count, 2)
        self.assertEqual(urlopen.call_args.args[0].data, b"hello")

    def test_gives_up_loudly_without_leaking_the_topic(self, _):
        error = urllib.error.HTTPError(URL, 500, "x", {}, None)
        with mock.patch("urllib.request.urlopen", side_effect=error):
            with self.assertRaises(RuntimeError) as caught:
                alerts.send("hello")
        self.assertNotIn("secret-topic", str(caught.exception))


class StaleTests(unittest.TestCase):
    def test_is_stale(self):
        hour = 3600
        self.assertFalse(is_stale(0, 24 * hour, 25))
        self.assertTrue(is_stale(0, 26 * hour, 25))
        self.assertTrue(is_stale(None, 0, 25))  # never fetched

    def test_every_schedule_allows_its_normal_gap(self):
        gap = {"sleeper_daily": 24, "nflverse_daily_player_ids": 24, "open_meteo_forecast_4x_daily": 6,
               "nflverse_daily_snapshot": 4 * 24, "nflverse_weekly_refresh": 7 * 24,
               "open_meteo_dictionary_weekly": 7 * 24, "wikidata_monthly": 31 * 24,
               "nflverse_dictionaries_monthly": 31 * 24, "open_meteo_observed_weekly": 7 * 24,
               "espn_nba_daily": 24, "espn_nba_injuries": 12, "sleeper_nba_daily": 24,
               "sportsdataverse_nba_daily": 24}
        limits = {s.name: s.stale_after_hours for f in FETCHES for s in f.schedules}
        self.assertEqual(set(limits), set(gap))
        for name, hours in gap.items():
            self.assertGreater(limits[name], hours, name)


if __name__ == "__main__":
    unittest.main()
