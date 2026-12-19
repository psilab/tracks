import json
import pathlib
import unittest

from tracks import walks

ROOT = pathlib.Path(__file__).resolve().parent.parent


def track(url, **over):
    row = {"url": url, "kind": "track", "title": url, "region": "waikato", "place": "some-forest-park", "intro": None,
           "grade": "Grade 2: Moderate", "grades": [2], "grade_n": 2, "time": "2 hr", "hours": [2, 2], "distance": "4 km",
           "km": 4.0, "way": None, "alerts": None, "lat": -37.0, "lon": 175.0}
    row.update(over)
    return row


class Pieces(unittest.TestCase):
    def test_park_name_from_its_address(self):
        self.assertEqual(walks.park("pirongia-forest-park"), "Pirongia Forest Park")
        self.assertEqual(walks.park(None), "")

    def test_an_island_is_known_by_its_parks_address(self):
        self.assertTrue(walks.island("tiritiri-matangi-island"))
        self.assertTrue(walks.island("motutapu-island-recreation-reserve"))
        self.assertFalse(walks.island("pirongia-forest-park"))
        self.assertFalse(walks.island(None))

    def test_one_way_is_doubled_into_a_day(self):
        self.assertEqual(walks.day(track("a", way="one way", hours=[3, 5], km=6.5)), ([6, 10], 13.0))

    def test_a_return_a_loop_and_an_unsaid_way_stay_as_given(self):
        for way in ("return", "loop", None):
            self.assertEqual(walks.day(track("a", way=way)), ([2, 2], 4.0))

    def test_no_figures_no_day(self):
        self.assertEqual(walks.day(track("a", hours=None, km=None)), (None, None))

    def test_a_page_without_a_map_stands_in_the_middle_of_its_park(self):
        rows = [track("a", lat=-37.0, lon=175.0), track("b", lat=-37.2, lon=175.2), track("c", lat=None, lon=None),
                track("d", lat=None, lon=None, place="a-park-nobody-placed")]
        placed = walks.spots(rows)
        self.assertEqual(placed["a"], (-37.0, 175.0, "page"))
        self.assertEqual(placed["c"], (-37.1, 175.1, "park"))
        self.assertNotIn("d", placed)

    def test_a_page_nobody_can_place_is_kept_only_in_the_regions_within_reach(self):
        rows = [track("near", lat=None, lon=None, place="a"), track("far", lat=None, lon=None, place="b", region="otago")]
        who = {"origin": {"name": "somewhere", "lat": -36.85, "lon": 174.76}}
        found = walks.build({"built": "2026-12-20", "sources": {"pages": "DOC"}, "rows": rows}, who, "2026-12-21", ("waikato",))
        self.assertEqual([row["url"] for row in found["walks"]], ["near"])

    def test_marks_come_from_the_yardstick(self):
        who = {"yardstick": [{"track": "x", "score": 6, "felt": "hard", "pages": ["u"]}, {"track": "y", "felt": "fine"}]}
        self.assertEqual(walks.marks(who), {"u": {"score": 6, "felt": "hard"}})


class Built(unittest.TestCase):
    """The walks base as committed."""

    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads((ROOT / "base" / "walks.json").read_text())
        cls.pages = json.loads((ROOT / "base" / "doc-pages.json").read_text())

    def test_it_was_built_from_the_pages_as_they_stand(self):
        self.assertEqual(self.doc["pages_read"], self.pages["built"], "run: python3 -m tracks walks")

    def test_every_walk_is_a_track_page_and_not_a_trip_of_days(self):
        tracks = {row["url"] for row in self.pages["rows"] if row["kind"] == "track"}
        for row in self.doc["walks"]:
            self.assertIn(row["url"], tracks)
            self.assertTrue(row["hours"] is None or row["hours"][0] < walks.DAY_H)

    def test_nearest_first_then_the_islands_and_the_unplaced_last(self):
        by_road = [row["drive_min"] for row in self.doc["walks"] if not row["boat"]]
        known = [t for t in by_road if t is not None]
        self.assertEqual(known, sorted(known))
        self.assertEqual(by_road[:len(known)], known)
        boats = [row["boat"] for row in self.doc["walks"]]
        self.assertEqual(boats, sorted(boats))

    def test_the_origin_is_named_without_coordinates(self):
        self.assertIsInstance(self.doc["origin"], str)

    def test_the_walkers_marks_are_on_their_tracks(self):
        marked = [row for row in self.doc["walks"] if row["mark"]]
        self.assertTrue(any(row["mark"].get("score") == 6 for row in marked))


if __name__ == "__main__":
    unittest.main()
