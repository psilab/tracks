import json
import pathlib
import unittest
from unittest import mock

from tracks import base, cards, routes

ROOT = pathlib.Path(__file__).resolve().parent.parent

# Two pieces that meet at a junction: one runs east along a parallel, the other leaves its
# middle and runs north. A hundredth of a degree is about 1.1 km of latitude.
EAST = [(-37.0, 175.00), (-37.0, 175.01), (-37.0, 175.02)]
NORTH = [(-37.0002, 175.01), (-36.99, 175.01)]


class Lines(unittest.TestCase):
    def test_densify_keeps_the_ends_and_closes_the_gaps(self):
        dense = routes.densify(EAST)
        self.assertEqual((dense[0], dense[-1]), (EAST[0], EAST[-1]))
        self.assertLessEqual(max(routes.metres(a, b) for a, b in zip(dense, dense[1:])), routes.STEP_M)

    def test_shortest_turns_at_the_junction(self):
        pieces = [routes.densify(EAST), routes.densify(NORTH)]
        line = routes.shortest(pieces, EAST[0], NORTH[-1])
        length = sum(routes.metres(a, b) for a, b in zip(line, line[1:]))
        direct = routes.metres(EAST[0], EAST[1]) + routes.metres(EAST[1], NORTH[-1])
        self.assertAlmostEqual(length, direct, delta=80)

    def test_pieces_that_do_not_meet(self):
        far = [(-36.9, 175.2), (-36.9, 175.21)]
        with self.assertRaisesRegex(ValueError, "do not join"):
            routes.shortest([routes.densify(EAST), routes.densify(far)], EAST[0], far[-1])

    def test_a_start_away_from_every_piece(self):
        with self.assertRaisesRegex(ValueError, "from the start"):
            routes.shortest([routes.densify(EAST)], (-36.5, 175.0), EAST[-1])

    def test_thin_keeps_both_ends(self):
        dense = routes.densify(EAST)
        thinned = routes.thin(dense)
        self.assertLess(len(thinned), len(dense))
        self.assertEqual((thinned[0], thinned[-1]), ([-37.0, 175.0], [-37.0, 175.02]))


class Heights(unittest.TestCase):
    def test_climb_ignores_wobble(self):
        self.assertEqual(routes.climb([100, 104, 99, 103, 100]), (0, 0))

    def test_climb_counts_both_ways(self):
        self.assertEqual(routes.climb([100, 150, 300, 280, 200, 260]), (260, 100))

    def test_profile_has_both_ends(self):
        dense = routes.densify(EAST)
        heights = list(range(len(dense)))
        drawn = routes.profile(dense, heights)
        self.assertEqual((drawn[0], drawn[-1]), (0, len(dense) - 1))
        self.assertAlmostEqual(len(drawn), routes.metres(EAST[0], EAST[-1]) / routes.PROFILE_STEP_M, delta=2)

    def test_walk_hours_rounds_to_half(self):
        self.assertEqual(routes.walk_hours(5.8, 517), 3.0)
        self.assertEqual(routes.walk_hours(2.6, 215), 1.5)


class Driving(unittest.TestCase):
    def test_a_known_road_adds_nothing(self):
        self.assertEqual(base.last_road_min(0.2), 0)

    def test_an_unknown_stretch_is_driven_slowly_and_winds(self):
        self.assertAlmostEqual(base.last_road_min(4.0), 4.0 * base.WINDING / base.MINOR_KMH * 60)

    def test_mended_speeds(self):
        crawl, highway, fast = 25 / 3.6, 80 / 3.6, 110 / 3.6
        self.assertAlmostEqual(base.mended_s([crawl], [1000]), 1000 / (base.MINOR_KMH / 3.6))
        self.assertAlmostEqual(base.mended_s([highway], [1000]), 1000 / (highway * base.ROUTER_SLOW))
        self.assertAlmostEqual(base.mended_s([fast], [1000]), 1000 / (base.TOP_KMH / 3.6))

    def test_the_drive_goes_to_the_car_park_when_the_walk_starts_elsewhere(self):
        asked = []

        def answer(origin, point):
            asked.append(tuple(point))
            return {"drive_min": 100, "drive_km": 90, "park_km": 0.0}

        rows = [{"start": [-35.2, 174.3], "car": [-35.23, 174.26]}, {"start": [-35.23, 174.26]}]
        with mock.patch.object(base, "drive_to", answer), mock.patch.object(routes.time, "sleep"):
            routes.drive({"lat": -36.85, "lon": 174.76}, rows)
        self.assertEqual(asked, [(-35.23, 174.26)])
        self.assertEqual([row["drive_min"] for row in rows], [100, 100])


class Built(unittest.TestCase):
    def setUp(self):
        self.doc = json.loads((ROOT / "base" / "routes.json").read_text())
        self.cards = cards.load(ROOT / "places")

    def test_every_card_route_with_a_path_is_measured(self):
        want = {(c["slug"], r["name"]) for c in self.cards for r in c["routes"] if r.get("path")}
        have = {(row["place"], row["name"]) for row in self.doc["routes"]}
        self.assertEqual(want, have, "run: python3 -m tracks routes")

    def test_rows_start_where_the_cards_say(self):
        starts = {(c["slug"], r["name"]): r["path"]["start"] for c in self.cards for r in c["routes"] if r.get("path")}
        for row in self.doc["routes"]:
            self.assertEqual(row["start"], starts[(row["place"], row["name"])])

    def test_rows_make_sense(self):
        for row in self.doc["routes"]:
            with self.subTest(route=f"{row['place']}, {row['name']}"):
                self.assertGreater(row["line_km"], 0)
                self.assertGreaterEqual(row["top_m"], max(row["start_m"], row["end_m"]))
                self.assertGreaterEqual(row["climb_m"], row["end_m"] - row["start_m"] - routes.NOISE_M)
                self.assertGreater(row["drive_min"], 0)
                self.assertGreaterEqual(len(row["line"]), 2)

    def test_the_origin_is_named_without_coordinates(self):
        self.assertNotIn("lat", json.dumps(self.doc["origin"]))

    def test_the_drive_the_walkers_timed(self):
        """The one real trip: the mended router must land within a tenth of it."""
        check = json.loads((ROOT / "profile.json").read_text())["drive_check"]
        row = next(r for r in self.doc["routes"] if r["place"] == check["place"] and r["name"] == check["route"])
        self.assertAlmostEqual(row["drive_min"], check["real_min"], delta=check["real_min"] * 0.1)


if __name__ == "__main__":
    unittest.main()
