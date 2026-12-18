"""Wikidata fetcher: which IDs it reads from the seed and finds inside an entity."""

import csv
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from ingest import wikidata


def snak(pid, item=None):
    s = {"snaktype": "value", "property": pid}
    if item:
        s["datavalue"] = {"type": "wikibase-entityid",
                          "value": {"entity-type": "item", "id": item, "numeric-id": int(item[1:])}}
    else:
        s["datavalue"] = {"type": "string", "value": "x"}
    return s


ENTITY = {
    "id": "Q1",
    "claims": {
        "P17": [{"mainsnak": snak("P17", "Q30"),
                 "qualifiers": {"P580": [snak("P580")]},
                 "references": [{"snaks": {"P248": [snak("P248", "Q999")]}}]}],
        "P1083": [{"mainsnak": snak("P1083"), "qualifiers": {"P642": [snak("P642", "Q42")]}}],
    },
}


class WikidataTests(unittest.TestCase):
    def test_property_ids_include_qualifiers_and_references(self):
        self.assertEqual(wikidata.property_ids(ENTITY), {"P17", "P580", "P248", "P1083", "P642"})

    def test_linked_items_skip_references(self):
        self.assertEqual(wikidata.linked_item_ids(ENTITY), {"Q30", "Q42"})

    def test_batches_sorted_numerically_and_capped(self):
        ids = [f"Q{n}" for n in range(120, 0, -1)]
        got = wikidata.batches(ids, size=50)
        self.assertEqual([len(b) for b in got], [50, 50, 20])
        self.assertEqual(got[0][:3], ["Q1", "Q2", "Q3"])

    def test_entity_of_follows_redirect(self):
        self.assertEqual(wikidata.entity_of({"entities": {"Q9": {"id": "Q9"}}}, "Q1"), {"id": "Q9"})

    def test_load_place_ids_dedupes_and_skips_blank(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "places.csv"
            with open(path, "w", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh)
                w.writerow(["place_id", "kind", "wikidata_id", "name", "roof_type", "notes"])
                w.writerows([["Q2", "venue", "Q2", "a", "dome", ""], ["Q2", "venue", "Q2", "a", "dome", ""],
                             ["home", "home", "", "b", "", ""], ["Q1", "venue", "Q1", "c", "outdoor", ""]])
            self.assertEqual(wikidata.load_place_ids(path), ["Q2", "Q1"])

    def test_real_seed_ids_look_like_qids(self):
        ids = wikidata.load_place_ids()
        self.assertTrue(ids)
        self.assertTrue(all(i.startswith("Q") and i[1:].isdigit() for i in ids))

    def test_target_path(self):
        t = wikidata.target("entities", "Q1.json", datetime(2026, 12, 17, 3, 0, tzinfo=timezone.utc))
        self.assertIn("domain=reference/source=wikidata/dataset=entities/fetched_at=", t.path.as_posix())


if __name__ == "__main__":
    unittest.main()
