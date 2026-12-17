"""District coverage and the online feed import contract."""

import json
import unittest

from helpers import ecoton_row

from import_feed import SCOPE, parse_feed
from pilot_area import in_petrograd_district
from sources import SourceError


class DistrictTest(unittest.TestCase):
    def test_district_includes_other_islands_and_excludes_neighbouring_banks(self):
        self.assertTrue(in_petrograd_district((30.2971, 59.9577)))
        self.assertTrue(in_petrograd_district((30.2578548, 59.9602191)))
        self.assertFalse(in_petrograd_district((30.2401, 59.9403)))


class FeedTest(unittest.TestCase):
    def test_invalid_card_prevents_treating_absence_as_removal(self):
        row = ecoton_row()
        bad = {**row, "source_id": "2", "rent_rub_month": ""}
        response = parse_feed(
            json.dumps(
                {
                    "platform": "ecoton",
                    "scope": SCOPE,
                    "complete": True,
                    "rows": [row, bad],
                }
            ).encode(),
            "ecoton",
        )
        self.assertEqual(len(response.rows), 1)
        self.assertFalse(response.complete)
        self.assertEqual(len(response.errors), 1)

    def test_complete_feed_requires_explicit_matching_scope(self):
        payload = {"platform": "cian", "scope": SCOPE, "complete": True, "rows": []}
        self.assertTrue(parse_feed(json.dumps(payload).encode(), "cian").complete)
        for substitute in (
            {"scope": "metro"},
            {"complete": "true"},
            {"platform": "avito"},
        ):
            with self.assertRaises(SourceError):
                parse_feed(json.dumps(payload | substitute).encode(), "cian")


if __name__ == "__main__":
    unittest.main()
