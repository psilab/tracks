import json
import pathlib
import unittest

from tracks import cards

ROOT = pathlib.Path(__file__).resolve().parent.parent
PLACES = ROOT / "places"


class Helpers(unittest.TestCase):
    def test_hours(self):
        self.assertEqual(cards.hours(145), "2:25")
        self.assertEqual(cards.hours(48), "0:48")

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
        order = [cards.FIT_ORDER.index(card["fit"]) for card in self.cards]
        self.assertEqual(order, sorted(order))

    def test_the_page_is_up_to_date(self):
        self.assertEqual((PLACES / "README.md").read_text(), cards.render(self.cards),
                         "run: python3 -m tracks cards")


if __name__ == "__main__":
    unittest.main()
