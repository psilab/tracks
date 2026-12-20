import json
import pathlib
import unittest

from tracks import cards, huts, profile

ROOT = pathlib.Path(__file__).resolve().parent.parent
SITE = "https://www.doc.govt.nz/"
WHO = {"origin": {"name": "somewhere", "lat": -36.85, "lon": 174.76}}


def track(name, **over):
    row = {"url": SITE + name, "kind": "track", "title": name, "region": "waikato", "place": "pirongia-forest-park",
           "intro": None, "grade": "Grade 3: Intermediate", "grades": [3], "grade_n": 3, "time": "3 hr one way", "hours": [3, 3],
           "distance": "6 km one way", "km": 6.0, "way": "one way", "alerts": 0, "lat": -38.0, "lon": 175.1,
           "duration": "1-4 hours"}
    row.update(over)
    return row


def hut(name, tracks, **over):
    row = {"url": SITE + name, "kind": "hut", "title": name, "region": "waikato", "place": "pirongia-forest-park",
           "intro": "A hut.", "category": "Serviced", "booking": "Bookings required", "bunks": 20, "book_url": "https://book/",
           "alerts": 1, "lat": -38.0, "lon": 175.1, "tracks": [SITE + t for t in tracks]}
    row.update(over)
    return row


def other(name, **over):
    row = {"slug": name, "url": "https://hutbagger.co.nz/huts/" + name, "name": name, "park": "Private land",
           "region": "Waikato", "island": "north", "bunks": 8, "elevation": 300, "lat": -37.5, "lon": 175.5,
           "says": ["book"], "links": ["https://club.example/"]}
    row.update(over)
    return row


def fake_drive(origin, rows):
    for row in rows:
        row.update({"drive_min": 100, "drive_km": 120, "road_km": 3.2, "ferry": False})


class Build(unittest.TestCase):
    def setUp(self):
        pages = {"built": "2026-12-20", "regions": ["waikato"], "sources": {"pages": "DOC"}, "rows": [
            track("Day Track"),
            track("There And Back", hours=[10, 10], time="10 hr return", way="return", grades=[4]),
            track("Long Track", hours=[72, 96], time="3-4 days", grades=[5], duration="Multi-night"),
            hut("Near Hut", ["There And Back", "Long Track", "Day Track", "Not Read"]),
            hut("Free Hut", ["Long Track"], booking="Bookings not required - first come, first served", book_url=None),
            hut("South Hut", [], region="fiordland", place="fiordland-national-park", lat=-45.4, lon=167.6),
            hut("Island Hut", [], place="great-barrier-island-aotea"),
            hut("Lost Hut", [], region="taranaki", place="nowhere", lat=None, lon=None),
        ]}
        listed = {"built": "2026-12-21", "sources": {"huts": "Hut Bagger"}, "huts": [
            other("Club Hut"), other("Station Hut", island="south", lat=-44.0, lon=170.0, says=["ask"], links=[])]}
        self.doc = huts.build(pages, listed, WHO, "2026-12-22", [{"name": "Near Hut", "slug": "near-hut"}], drive=fake_drive)
        self.huts = {row["title"]: row for row in self.doc["huts"]}

    def test_every_hut_of_both_kinds_is_listed(self):
        self.assertEqual(len(self.huts), 7)
        self.assertEqual({row["owner"] for row in self.doc["huts"]}, {"doc", "other"})

    def test_booking_is_docs_word_and_unknown_for_the_rest(self):
        self.assertEqual(self.huts["Near Hut"]["booking"], "required")
        self.assertEqual(self.huts["Free Hut"]["booking"], "free")
        self.assertIsNone(self.huts["Club Hut"]["booking"])
        self.assertEqual(self.huts["Club Hut"]["says"], ["book"])

    def test_a_huts_tracks_short_ones_first_and_unread_ones_left_out(self):
        listed = [self.doc["tracks"][url]["title"] for url in self.huts["Near Hut"]["tracks"]]
        self.assertEqual(listed, ["Day Track", "There And Back", "Long Track"])
        self.assertEqual(set(self.doc["tracks"]), {SITE + "Day Track", SITE + "There And Back", SITE + "Long Track"})
        self.assertTrue(self.doc["tracks"][SITE + "Long Track"]["multi"])

    def test_the_sieve_takes_the_shortest_and_the_easiest_day_track(self):
        self.assertEqual((self.huts["Near Hut"]["walk_h"], self.huts["Near Hut"]["grade_n"]), (3, 3))
        self.assertEqual((self.huts["Free Hut"]["walk_h"], self.huts["Free Hut"]["grade_n"]), (None, 5))

    def test_only_the_north_island_is_driven_to(self):
        self.assertEqual(self.huts["Near Hut"]["drive_min"], 100)
        self.assertEqual(self.huts["Club Hut"]["road_km"], 3.2)
        for name in ("South Hut", "Station Hut", "Lost Hut"):
            self.assertIsNone(self.huts[name]["drive_min"], name)

    def test_a_hut_on_an_island_is_across_water(self):
        self.assertTrue(self.huts["Island Hut"]["boat"])
        self.assertFalse(self.huts["Near Hut"]["boat"])

    def test_a_hut_is_linked_to_its_card(self):
        self.assertEqual(self.huts["Near Hut"]["card"], "near-hut")
        self.assertIsNone(self.huts["Club Hut"]["card"])

    def test_the_north_comes_first(self):
        self.assertEqual([row["island"] for row in self.doc["huts"]][-2:], ["south", "south"])


class Built(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads((ROOT / "base" / "huts.json").read_text())
        cls.pages = json.loads((ROOT / "base" / "doc-pages.json").read_text())
        cls.others = json.loads((ROOT / "base" / "other-huts.json").read_text())

    def test_it_is_what_the_pages_the_list_and_the_cards_make_today(self):
        """Everything but the driving, which only the router can say again."""
        driven = {row["url"]: row for row in self.doc["huts"]}

        def as_built(origin, rows):
            for row in rows:
                row.update({key: driven.get(row["url"], {}).get(key) for key in ("drive_min", "drive_km", "road_km", "ferry")})

        again = huts.build(self.pages, self.others, profile.load(ROOT), self.doc["built"], cards.load(ROOT / "places"), drive=as_built)
        self.assertEqual(self.doc, again, "run: python3 -m tracks huts")

    def test_the_card_huts_are_linked(self):
        linked = {row["card"] for row in self.doc["huts"] if row["card"]}
        mine = {card["slug"] for card in cards.load(ROOT / "places")}
        self.assertEqual(linked, mine)

    def test_most_of_the_north_island_has_a_drive(self):
        north = [row for row in self.doc["huts"] if row["island"] == "north" and row["lat"] is not None]
        self.assertTrue(north)
        self.assertGreater(sum(row["drive_min"] is not None for row in north), len(north) * 0.9)


if __name__ == "__main__":
    unittest.main()
