import json
import pathlib
import unittest

from tracks import reach

ROOT = pathlib.Path(__file__).resolve().parent.parent


def hut(id, drive_min, bunks=8, ferry=False):
    return {"id": id, "name": id, "drive_min": drive_min, "bunks": bunks, "ferry": ferry}


class Within(unittest.TestCase):
    def test_limit_beds_and_boats(self):
        huts = [hut("far", 200), hut("near", 100), hut("no-beds", 90, bunks=0),
                hut("unknown-beds", 90, bunks=None), hut("island", 60, ferry=True),
                hut("no-route", None)]
        self.assertEqual([h["id"] for h in reach.within(huts, 180)], ["near"])

    def test_the_limit_itself_passes(self):
        self.assertEqual(len(reach.within([hut("edge", 180)], 180)), 1)

    def test_nearest_first(self):
        huts = [hut("b", 150), hut("a", 120)]
        self.assertEqual([h["id"] for h in reach.within(huts, 180)], ["a", "b"])

    def test_only_bookable_when_asked(self):
        huts = [hut("booked", 100), hut("walk-in", 110), hut("by-boat", 120)]
        bookable = {"booked": {"id": "booked"}, "by-boat": {"id": "by-boat", "boat": True}}
        self.assertEqual([h["id"] for h in reach.within(huts, 180, bookable)], ["booked"])
        self.assertEqual(len(reach.within(huts, 180)), 3)


class Files(unittest.TestCase):
    def test_every_bookable_hut_is_in_the_base(self):
        base_ids = {h["id"] for h in json.loads((ROOT / "base" / "doc-huts.json").read_text())["huts"]}
        listed = json.loads((ROOT / "base" / "doc-bookable.json").read_text())["huts"]
        missing = [entry["name"] for entry in listed if entry["id"] not in base_ids]
        self.assertEqual(missing, [])

    def test_the_bookable_list_agrees_with_docs_hut_pages(self):
        listed = json.loads((ROOT / "base" / "doc-bookable.json").read_text())
        regions = {name.lower().replace(" ", "-") for name in listed["regions"]}
        pages = json.loads((ROOT / "base" / "doc-pages.json").read_text())["rows"]
        on_pages = {row["title"] for row in pages if row["kind"] == "hut" and row["region"] in regions
                    and row["booking"] == "Bookings required"}
        self.assertEqual({entry["name"] for entry in listed["huts"]}, on_pages)


if __name__ == "__main__":
    unittest.main()
