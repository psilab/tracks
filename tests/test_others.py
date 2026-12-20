import json
import pathlib
import unittest

from tracks import others

ROOT = pathlib.Path(__file__).resolve().parent.parent
FIELDS = {"slug", "url", "name", "park", "region", "island", "bunks", "elevation", "lat", "lon", "says", "links"}


def record(**over):
    hut = {"url": "some-hut", "name": " Some Hut ", "park": "Private land", "region": "Otago", "bunks": 6, "elevation": 900,
           "location": {"lat": "-44.912345678", "long": "169.012345678"}, "notes": "", "removed": 0,
           "photos": [{"user": {"name": "A Member"}}], "visits": [{"name": "A Member"}], "comments": ["nice"], "rating": 4,
           "addedBy": {"name": "A Member"}}
    hut.update(over)
    return hut


class Pieces(unittest.TestCase):
    def test_islands_by_position(self):
        places = {
            "north": [(-41.29, 174.78), (-41.61, 175.29), (-39.06, 174.08), (-40.85, 174.92), (-36.2, 175.4)],
            "south": [(-41.29, 174.0), (-42.4, 173.68), (-40.8, 173.85), (-40.5, 172.9), (-46.6, 168.33), (-41.09, 174.38)],
            "stewart": [(-46.9, 168.13), (-47.2, 167.6)],
            "chatham": [(-43.95, -176.55), (-43.8, 183.6)],
        }
        for island, points in places.items():
            for lat, lon in points:
                self.assertEqual(others.island_at(lat, lon), island, (lat, lon))

    def test_a_note_raises_flags_by_its_words(self):
        self.assertEqual(others.says("Can be booked via the trust. $20 per night."), ["book", "fee"])
        self.assertEqual(others.says("Permission to visit must be obtained in advance."), ["ask"])
        self.assertEqual(others.says("An old gold miners hut that is locked."), ["locked"])
        self.assertEqual(others.says("It is unlocked & owned by the station."), ["open"])
        self.assertEqual(others.says("Club members only. Bookings essential."), ["book", "members"])
        self.assertEqual(others.says("As of 2022 the hut is derelict."), ["ruin"])
        self.assertEqual(others.says(None), [])

    def test_the_hut_book_is_not_a_booking(self):
        self.assertEqual(others.says("The hut book goes back to 1978."), [])
        self.assertEqual(others.says("Sign the visitors book."), [])

    def test_a_note_that_says_it_cannot_be_booked_raises_no_booking(self):
        self.assertEqual(others.says("Private hut. Hut is not bookable."), [])
        self.assertEqual(others.says("It cannot be booked."), [])
        self.assertEqual(others.says("The hut is no longer bookable."), [])
        self.assertEqual(others.says("Now managed by the trust, but is not available for hire."), [])

    def test_a_hut_closed_to_the_public_is_for_staff_and_not_open(self):
        self.assertEqual(others.says("Not open to the public. Used by volunteers undertaking pest control."), ["staff"])
        self.assertEqual(others.says("A DOC hut. Access is restricted to workers & volunteers on the island."), ["staff"])

    def test_renting_counts_as_booking(self):
        self.assertEqual(others.says("Owned by the club, it is available for renting out."), ["book"])
        self.assertEqual(others.says("Use of the hut requires club membership."), ["members"])

    def test_a_mailbox_is_not_a_link(self):
        self.assertEqual(others.links("Contact the owner at www.someone@example.co.nz or see www.example.org"), ["https://www.example.org"])

    def test_links_are_taken_once_with_a_scheme_and_without_the_full_stop(self):
        note = "Refer to www.example.org/hunting. See also https://club.example/huts, or https://club.example/huts"
        self.assertEqual(others.links(note), ["https://www.example.org/hunting", "https://club.example/huts"])
        self.assertEqual(others.links(""), [])

    def test_a_row_keeps_facts_and_nothing_a_member_wrote(self):
        row = others.row(record(notes="Can be booked at www.example.org"))
        self.assertEqual(set(row), FIELDS)
        self.assertEqual(row["name"], "Some Hut")
        self.assertEqual((row["lat"], row["lon"], row["island"]), (-44.91235, 169.01235, "south"))
        self.assertEqual(row["url"], "https://hutbagger.co.nz/huts/some-hut")
        self.assertEqual((row["says"], row["links"]), (["book"], ["https://www.example.org"]))
        self.assertNotIn("A Member", json.dumps(row))

    def test_no_bunks_is_unknown(self):
        self.assertIsNone(others.row(record(bunks=0))["bunks"])


class Built(unittest.TestCase):
    """The file as committed: facts only."""

    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads((ROOT / "base" / "other-huts.json").read_text())

    def test_rows_hold_the_agreed_fields_and_no_more(self):
        self.assertTrue(self.doc["huts"])
        for row in self.doc["huts"]:
            self.assertEqual(set(row), FIELDS, row.get("name"))

    def test_flags_are_from_the_known_set_and_links_are_web_addresses(self):
        known = {name for name, _ in others.SAYS}
        for row in self.doc["huts"]:
            self.assertLessEqual(set(row["says"]), known, row["name"])
            for link in row["links"]:
                self.assertTrue(link.startswith("http"), row["name"])

    def test_every_hut_is_on_the_map_of_new_zealand(self):
        for row in self.doc["huts"]:
            self.assertTrue(-53 < row["lat"] < -29, row["name"])


if __name__ == "__main__":
    unittest.main()
