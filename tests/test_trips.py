import json
import pathlib
import unittest

from tracks import cards, profile, trips

ROOT = pathlib.Path(__file__).resolve().parent.parent
SITE = "https://www.doc.govt.nz/"


def track(name, **over):
    row = {"url": SITE + name, "kind": "track", "title": name, "region": "fiordland", "place": "fiordland-national-park",
           "intro": None, "grade": "Grade 3: Intermediate", "grades": [3], "grade_n": 3, "time": "3 days", "hours": [72, 72],
           "distance": "60 km loop", "km": 60.0, "way": "loop", "alerts": 0, "lat": -45.4, "lon": 167.6,
           "duration": "Multi-night"}
    row.update(over)
    return row


def hut(name, tracks, **over):
    row = {"url": SITE + name, "kind": "hut", "title": name, "region": "fiordland", "place": "fiordland-national-park",
           "intro": None, "category": "Serviced", "booking": trips.BOOKED, "bunks": 20, "book_url": "https://book/",
           "alerts": 0, "lat": -45.5, "lon": 167.7, "tracks": [SITE + t for t in tracks]}
    row.update(over)
    return row


def pages(*rows):
    return {"built": "2026-12-20", "regions": ["fiordland"], "sources": {"pages": "DOC"}, "rows": list(rows)}


class Pieces(unittest.TestCase):
    def test_islands(self):
        self.assertEqual(trips.island("waikato", "pirongia-forest-park"), "north")
        self.assertEqual(trips.island("fiordland", "fiordland-national-park"), "south")
        self.assertEqual(trips.island("southland", "stewart-island-rakiura"), "stewart")
        self.assertEqual(trips.island("chatham-islands", None), "chatham")

    def test_days(self):
        self.assertEqual(trips.days(track("a", hours=[72, 96])), [3, 4])
        self.assertEqual(trips.days(track("a", hours=[36, 48])), [1.5, 2])
        self.assertIsNone(trips.days(track("a", hours=[4, 4])))
        self.assertIsNone(trips.days(track("a", hours=None)))

    def test_a_track_takes_nights_by_its_time_or_by_docs_shelf(self):
        self.assertTrue(trips.several(track("a", hours=[48, 48], duration="Overnight")))
        self.assertTrue(trips.several(track("a", hours=[18.5, 18.5], duration="Multi-night")))
        self.assertFalse(trips.several(track("a", hours=[4, 4], duration="Over 4 hours, Overnight")))
        self.assertFalse(trips.several(track("a", hours=[4, 4], duration=None)))

    def test_great_walks_are_known_by_name_and_their_side_pages_are_not(self):
        self.assertTrue(trips.great("Kepler Track"))
        self.assertTrue(trips.great("Tongariro Northern Circuit"))
        self.assertFalse(trips.great("Kepler Track: carpark to Luxmore Hut"))
        self.assertFalse(trips.great("Round the Mountain Track"))

    def test_a_return_time_is_halved(self):
        self.assertEqual(trips.one_way({"hours": [6, 8], "way": "return"}), 4)
        self.assertEqual(trips.one_way({"hours": [3, 4], "way": "one way"}), 4)
        self.assertEqual(trips.one_way({"hours": [3, 4], "way": None}), 4)
        self.assertIsNone(trips.one_way({"hours": None, "way": "return"}))


class Build(unittest.TestCase):
    def setUp(self):
        rows = [
            track("Kepler Track"),
            track("Long Route", hours=[96, 120], grade="Grade 5: Expert", grades=[5], grade_n=5, way="one way"),
            track("Day Track", hours=[3, 4], time="3-4 hr one way", way="one way", duration="1-4 hours",
                  grade="Grade 2: Moderate", grades=[2], grade_n=2),
            track("There And Back", hours=[10, 10], time="10 hr return", way="return", duration="Over 4 hours",
                  grade="Grade 4: Advanced", grades=[4], grade_n=4),
            hut("Luxmore Hut", ["Kepler Track", "Day Track", "There And Back", "Not Read"], category="Great Walk"),
            hut("Iris Burn Hut", ["Kepler Track"], category="Great Walk"),
            hut("Far Hut", ["Long Route"]),
            hut("Free Hut", ["Long Route"], booking="Bookings not required - first come, first served"),
        ]
        self.doc = trips.build(pages(*rows), {"yardstick": [{"felt": "понравилось", "pages": [SITE + "Kepler Track"]}]},
                               "2026-12-21", [{"name": "Far Hut", "slug": "far-hut"}])
        self.tracks = {row["title"]: row for row in self.doc["tracks"]}
        self.huts = {row["title"]: row for row in self.doc["huts"]}

    def test_only_tracks_of_several_days_are_listed(self):
        self.assertEqual(set(self.tracks), {"Kepler Track", "Long Route"})

    def test_great_walks_come_first(self):
        self.assertEqual(self.doc["tracks"][0]["title"], "Kepler Track")
        self.assertTrue(self.tracks["Kepler Track"]["great_walk"])

    def test_a_track_knows_the_huts_that_name_it(self):
        kepler, long = self.tracks["Kepler Track"], self.tracks["Long Route"]
        self.assertEqual([h["title"] for h in kepler["huts"]], ["Iris Burn Hut", "Luxmore Hut"])
        self.assertTrue(kepler["all_booked"])
        self.assertEqual((long["booked"], len(long["huts"]), long["all_booked"]), (1, 2, False))

    def test_the_walkers_word_is_on_their_track(self):
        self.assertEqual(self.tracks["Kepler Track"]["mark"], {"felt": "понравилось"})
        self.assertIsNone(self.tracks["Long Route"]["mark"])

    def test_only_huts_that_take_bookings_are_listed(self):
        self.assertEqual(set(self.huts), {"Luxmore Hut", "Iris Burn Hut", "Far Hut"})

    def test_a_huts_tracks_short_ones_first_and_unread_ones_left_out(self):
        legs = self.huts["Luxmore Hut"]["tracks"]
        self.assertEqual([leg["title"] for leg in legs], ["Day Track", "There And Back", "Kepler Track"])
        self.assertEqual([leg["multi"] for leg in legs], [False, False, True])

    def test_the_sieve_takes_the_shortest_and_the_easiest_day_track(self):
        self.assertEqual(self.huts["Luxmore Hut"]["walk_h"], 4)
        self.assertEqual(self.huts["Luxmore Hut"]["grade_n"], 2)

    def test_a_hut_on_long_tracks_only_has_no_walk_time_but_has_their_grade(self):
        self.assertIsNone(self.huts["Far Hut"]["walk_h"])
        self.assertEqual(self.huts["Far Hut"]["grade_n"], 5)

    def test_a_hut_is_linked_to_its_card(self):
        self.assertEqual(self.huts["Far Hut"]["card"], "far-hut")
        self.assertIsNone(self.huts["Luxmore Hut"]["card"])


class Built(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads((ROOT / "base" / "trips.json").read_text())
        cls.pages = json.loads((ROOT / "base" / "doc-pages.json").read_text())

    def test_it_is_what_the_pages_and_the_cards_make_today(self):
        again = trips.build(self.pages, profile.load(ROOT), self.doc["built"], cards.load(ROOT / "places"))
        self.assertEqual(self.doc, again, "run: python3 -m tracks trips")

    def test_every_great_walk_is_found(self):
        found = {row["title"] for row in self.doc["tracks"] if row["great_walk"]}
        self.assertEqual(len(found), len(trips.GREAT_WALKS), sorted(found))

    def test_the_card_huts_are_linked(self):
        linked = {row["card"] for row in self.doc["huts"] if row["card"]}
        mine = {card["slug"] for card in cards.load(ROOT / "places") if card["doc_id"]}
        self.assertEqual(linked, mine)


if __name__ == "__main__":
    unittest.main()
