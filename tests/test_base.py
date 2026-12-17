import unittest

from tracks import base

AUCKLAND = {"lat": -36.8485, "lon": 174.7633}

PINNACLES = {
    "attributes": {
        "TechObjectName": "Pinnacles Main Hut", "FlocID": "KAUAERKT-HS01-HT01",
        "SubObjectType": "Serviced Hut", "CharValue2": "OPEN",
        "CharValue3": "Cooking, Heating, Mattresses", "CharValue4": "80 each",
    },
    "geometry": {"x": 175.71265715256337, "y": -37.04201696144051},
}


class Bunks(unittest.TestCase):
    def test_number_before_each(self):
        self.assertEqual(base.bunks("80 each"), 80)

    def test_zero_is_zero_not_missing(self):
        self.assertEqual(base.bunks("0 each"), 0)

    def test_nothing_given(self):
        self.assertIsNone(base.bunks(None))
        self.assertIsNone(base.bunks(""))


class Hut(unittest.TestCase):
    def test_row_shape(self):
        row = base.hut(PINNACLES)
        self.assertEqual(row["id"], "KAUAERKT-HS01-HT01")
        self.assertEqual(row["name"], "Pinnacles Main Hut")
        self.assertTrue(row["open"])
        self.assertEqual(row["bunks"], 80)
        self.assertEqual(row["facilities"], ["Cooking", "Heating", "Mattresses"])
        self.assertEqual((row["lat"], row["lon"]), (-37.04202, 175.71266))

    def test_closed_and_bare(self):
        closed = {**PINNACLES, "attributes": {**PINNACLES["attributes"], "CharValue2": "CLSD", "CharValue3": None}}
        row = base.hut(closed)
        self.assertFalse(row["open"])
        self.assertEqual(row["facilities"], [])


class Distance(unittest.TestCase):
    def test_auckland_to_pinnacles(self):
        km = base.straight_km((AUCKLAND["lat"], AUCKLAND["lon"]), (-37.04202, 175.71266))
        self.assertAlmostEqual(km, 87, delta=2)

    def test_near_keeps_what_is_in_reach_nearest_first(self):
        far = {"name": "Luxmore Hut", "lat": -45.38523, "lon": 167.61916}
        close = {"name": "Pinnacles Main Hut", "lat": -37.04202, "lon": 175.71266}
        closer = {"name": "Somewhere in town", "lat": -36.9, "lon": 174.8}
        kept = base.near([far, close, closer], AUCKLAND)
        self.assertEqual([h["name"] for h in kept], ["Somewhere in town", "Pinnacles Main Hut"])
        self.assertEqual(kept[1]["straight_km"], 87)


class Ferry(unittest.TestCase):
    def test_a_road_trip_is_not_a_ferry(self):
        self.assertFalse(base.is_ferry(129, 143))

    def test_great_barrier_is(self):
        self.assertTrue(base.is_ferry(2490, 116))

    def test_no_route(self):
        self.assertFalse(base.is_ferry(None, None))


if __name__ == "__main__":
    unittest.main()
