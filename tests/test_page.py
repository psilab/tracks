import json
import pathlib
import unittest

from tracks import cards, page

ROOT = pathlib.Path(__file__).resolve().parent.parent


def built():
    measured = json.loads((ROOT / "base" / "routes.json").read_text())
    huts = json.loads((ROOT / "base" / "doc-huts.json").read_text())["huts"]
    pages = {row["url"]: row for row in json.loads((ROOT / "base" / "doc-pages.json").read_text())["rows"]}
    walks = json.loads((ROOT / "base" / "walks.json").read_text())
    trips = json.loads((ROOT / "base" / "trips.json").read_text())
    every = json.loads((ROOT / "base" / "huts.json").read_text())
    parks = json.loads((ROOT / "base" / "parks.json").read_text())
    return page.document(cards.load(ROOT / "places"), measured["routes"], huts, measured["built"], pages, walks, trips,
                         every, origin=measured["origin"], parks=parks)


class Document(unittest.TestCase):
    def setUp(self):
        self.data = built()

    def test_every_place_has_a_point_and_labels(self):
        for place in self.data["places"]:
            with self.subTest(place=place["slug"]):
                self.assertEqual(len(place["point"]), 2)
                self.assertTrue(place["fit_label"])
                self.assertTrue(place["status_label"])

    def test_routes_carry_figures_and_not_the_recipe(self):
        routes = [r for place in self.data["places"] for r in place["routes"]]
        self.assertTrue(any(r["m"] for r in routes))
        for r in routes:
            self.assertNotIn("path", r)
            self.assertIn("hours", r)
            self.assertIn("grade", r)
            if r["m"]:
                self.assertNotIn("recipe", r["m"])

    def test_doc_routes_carry_a_grade(self):
        graded = [r for place in self.data["places"] for r in place["routes"] if r.get("page")]
        self.assertTrue(graded)
        for r in graded:
            self.assertIn(r["grade"][0], (1, 2, 3, 4, 5), r["name"])

    def test_loops_carry_both_legs(self):
        loops = [loop for place in self.data["places"] for loop in place["loops"]]
        self.assertTrue(loops)
        for loop in loops:
            self.assertEqual(set(loop["m"]), {"out", "back", "gap_km"})

    def test_walks_are_on_the_page(self):
        self.assertTrue(self.data["walks"])
        self.assertEqual(set(self.data["walks"][0]), set(page.WALK))

    def test_the_rest_of_the_country_is_on_the_page(self):
        self.assertEqual(set(self.data["trips"][0]), set(page.TRIP))
        self.assertEqual(set(self.data["far_huts"][0]), set(page.FAR_HUT))
        named = {url for hut in self.data["far_huts"] for url in hut["tracks"]}
        self.assertEqual(named, set(self.data["far_tracks"]))

    def test_the_regional_parks_are_on_the_page(self):
        self.assertGreater(len(self.data["park_tracks"]), 250)
        self.assertEqual({row["park"] for row in self.data["park_tracks"]} - {park["name"] for park in self.data["parks"]}, set())
        self.assertTrue(self.data["parks_read"])
        self.assertIn("Open", self.data["park_statuses"])

    def test_a_hut_with_a_card_takes_the_cards_drive(self):
        carded = [hut for hut in self.data["far_huts"] if hut["card"]]
        self.assertTrue(carded)
        drives = {place["slug"]: place for place in self.data["places"]}
        for hut in carded:
            self.assertEqual(hut["spot"], "card")
            self.assertIn(hut["card"], drives)

    def test_the_page_names_where_the_drives_start(self):
        self.assertEqual(self.data["origin"], json.loads((ROOT / "profile.json").read_text())["origin"]["name"])


class Render(unittest.TestCase):
    def test_data_cannot_close_its_script(self):
        html = page.render({"x": "</script><b>"}, "<script>/*DATA*/</script>")
        self.assertEqual(html, '<script>{"x":"<\\/script><b>"}</script>')

    def test_template_without_a_gap(self):
        with self.assertRaises(ValueError):
            page.render({}, "<html></html>")

    def test_the_page_is_up_to_date(self):
        self.assertEqual((ROOT / "docs" / "index.html").read_text(), page.render(built()),
                         "run: python3 -m tracks page")


if __name__ == "__main__":
    unittest.main()
