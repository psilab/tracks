import json
import pathlib
import unittest

from tracks import cards

ROOT = pathlib.Path(__file__).resolve().parent.parent
PLACES = ROOT / "places"


MEASURED = json.loads((ROOT / "base" / "routes.json").read_text())["routes"]
PAGES = {row["url"]: row for row in json.loads((ROOT / "base" / "doc-pages.json").read_text())["rows"]}


class Helpers(unittest.TestCase):
    def test_clock(self):
        self.assertEqual(cards.clock(145), "2:25")
        self.assertEqual(cards.clock(48), "0:48")

    def test_a_drive_is_shown_to_five_minutes(self):
        self.assertEqual(cards.about(122), "~2:00")
        self.assertEqual(cards.about(97), "~1:35")

    def test_grade_comes_from_the_page_the_route_points_at(self):
        pages = {"u": {"grade": "Grade 2: Moderate Grade 4: Advanced", "grade_n": 4}, "w": {"grade": "Wheelchair accessible short walk", "grade_n": None}}
        self.assertEqual(cards.grade({"page": "u"}, pages), [4, "Advanced"])
        self.assertIsNone(cards.grade({"page": "w"}, pages))
        self.assertIsNone(cards.grade({"page": "elsewhere"}, pages))
        self.assertIsNone(cards.grade({}, pages))
        self.assertEqual(cards.grade_text({"page": "u"}, pages), "4, Advanced")

    def test_what_the_walkers_said(self):
        self.assertEqual(cards.mark({"score": 4, "felt": "легко"}), "4 из 10, «легко»")
        self.assertEqual(cards.mark({"felt": "несложно"}), "«несложно»")
        self.assertEqual(cards.mark({}), "")

    def test_a_loop_goes_out_by_one_route_and_down_the_other(self):
        rows = {"up": {"line_km": 6.0, "climb_m": 700, "descent_m": 100, "walk_h": 3.5, "start": [-37.0, 175.0]},
                "down": {"line_km": 8.0, "climb_m": 650, "descent_m": 50, "walk_h": 4.0, "start": [-37.0, 175.01]}}
        made = cards.loop({"out": "up", "back": "down"}, rows)
        self.assertEqual(made["out"], {"line_km": 6.0, "climb_m": 700, "descent_m": 100, "walk_h": 3.5})
        self.assertEqual((made["back"]["climb_m"], made["back"]["descent_m"], made["back"]["walk_h"]), (50, 650, 2.0))
        self.assertAlmostEqual(made["gap_km"], 0.9, delta=0.1)
        self.assertIsNone(cards.loop({"out": "up", "back": "unmeasured"}, rows))

    def test_span(self):
        self.assertEqual(cards.span([2.5, 3]), "2,5–3 ч")
        self.assertEqual(cards.span([5, 5]), "5 ч")
        self.assertEqual(cards.span([0.08, 0.08]), "5 мин")
        self.assertEqual(cards.span([0, 0]), "у дороги")

    def test_rise_names_a_real_descent(self):
        self.assertEqual(cards.rise({"climb_m": 517, "descent_m": 90}), "+517 м")
        self.assertEqual(cards.rise({"climb_m": 215, "descent_m": 223}), "+215 / −223 м")
        self.assertEqual(cards.rise(None), "—")

    def test_walk_prefers_the_owner(self):
        row = {"walk_h": 3.0}
        self.assertEqual(cards.walk({"hours": [2.5, 3]}, row), "2,5–3 ч")
        self.assertEqual(cards.walk({"hours": None}, row), "≈3 ч\\*")
        self.assertEqual(cards.walk({"hours": None}, None), "—")

    def test_cheapest_of_several_bands(self):
        card = {"booking": {"adult_nzd": {"зима": "28", "лето": "36 в будни, 38 в выходные"}}}
        self.assertEqual(cards.cheapest(card), "от 28")

    def test_single_price(self):
        self.assertEqual(cards.cheapest({"booking": {"adult_nzd": {"круглый год": "15"}}}), "15")


class Files(unittest.TestCase):
    def setUp(self):
        self.cards = cards.load(PLACES)

    def test_there_are_cards(self):
        self.assertGreater(len(self.cards), 0)

    def test_every_card_is_whole(self):
        for card in self.cards:
            with self.subTest(card=card.get("slug")):
                self.assertEqual([key for key in cards.REQUIRED if key not in card], [])
                self.assertIn(card["fit"], cards.FIT)
                self.assertIn(card["status"], cards.STATUS)
                self.assertTrue(card["routes"])
                self.assertTrue(card["doc_id"] or len(card["point"]) == 2)
                names = [route["name"] for route in card["routes"]]
                for route in card["routes"]:
                    self.assertIn("hours", route)
                    if "page" in route:
                        self.assertEqual(PAGES[route["page"]]["kind"], "track", "run: python3 -m tracks pages")
                for entry in card.get("loops", []):
                    self.assertIn(entry["out"], names)
                    self.assertIn(entry["back"], names)
                    self.assertTrue(entry["note"])
                if card.get("score") is not None:
                    self.assertTrue(card["status"].startswith("done"))
                    self.assertTrue(0 <= card["score"] <= 10)
                self.assertTrue(card["sources"])
                self.assertTrue(card["booking"]["url"].startswith("https://"))
                self.assertEqual((PLACES / f"{card['slug']}.json").exists(), True)

    def test_doc_huts_are_in_the_base_and_take_bookings(self):
        base_ids = {h["id"] for h in json.loads((ROOT / "base" / "doc-huts.json").read_text())["huts"]}
        bookable = {h["id"] for h in json.loads((ROOT / "base" / "doc-bookable.json").read_text())["huts"]}
        for card in self.cards:
            if card["doc_id"] is not None:
                with self.subTest(card=card["slug"]):
                    self.assertIn(card["doc_id"], base_ids)
                    self.assertIn(card["doc_id"], bookable)

    def test_most_suitable_first(self):
        order = [cards.FIT_ORDER.index(card["fit"]) for card in cards.ordered(self.cards, MEASURED)]
        self.assertEqual(order, sorted(order))

    def test_a_card_without_measured_routes_falls_back_to_the_rough_drive(self):
        card = next(c for c in self.cards if c["doc_id"] is None)
        self.assertEqual(cards.drive_min(card, MEASURED), card["drive"]["rough_min"])

    def test_the_page_is_up_to_date(self):
        self.assertEqual((PLACES / "README.md").read_text(), cards.render(self.cards, MEASURED, PAGES),
                         "run: python3 -m tracks cards")


if __name__ == "__main__":
    unittest.main()
