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
    return page.document(cards.load(ROOT / "places"), measured["routes"], huts, measured["built"], pages, walks, trips)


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


class Private(unittest.TestCase):
    """The real starting point must not reach a file git tracks. Runs where that point is known."""

    def test_no_tracked_file_holds_the_starting_point(self):
        local = ROOT / "profile.local.json"
        if not local.exists():
            self.skipTest("no profile.local.json here")
        origin = json.loads(local.read_text())["origin"]
        needles = {str(origin["lat"]), str(origin["lon"])}
        folders = ("base", "docs", "places", "tracks", "tests")
        files = [p for folder in folders for p in (ROOT / folder).rglob("*") if p.suffix in (".json", ".html", ".md", ".py")]
        files += [ROOT / "README.md", ROOT / "CLAUDE.md", ROOT / "profile.json"]
        for path in files:
            text = path.read_text()
            for needle in needles:
                self.assertNotIn(needle, text, f"{path.relative_to(ROOT)} holds the private starting point")


if __name__ == "__main__":
    unittest.main()
