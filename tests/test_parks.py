import json
import pathlib
import unittest

from tracks import parks

ROOT = pathlib.Path(__file__).resolve().parent.parent
WHO = {"origin": {"name": "Somewhere", "lat": -36.7, "lon": 174.7}}
STEP = 0.001  # of a degree: about 110 m north to south, 90 m east to west


def feature(name, status, points, park="Some Regional Park", link="https://example.org/park"):
    return {
        "attributes": {"OBJECTID": 1, "TRACKNAME": name, "CONDITIONSOFUSE": park, "STATUS": status, "WEBLINK": link},
        "geometry": {"paths": [[[lon, lat] for lat, lon in points]]},
    }


def line(lat, lon, north, east, steps=10):
    """Points from (lat, lon), `steps` of them further by (north, east) thousandths of a degree each."""
    return [(round(lat + i * north * STEP, 5), round(lon + i * east * STEP, 5)) for i in range(steps + 1)]


def flat(layer, metres=20.0):
    """A height for every point `build()` will ask about: the same everywhere."""
    pieces = [piece for piece in map(parks.stretch, layer["features"]) if piece]
    return {point: metres for point in parks.wanted_heights(pieces)}


def near_road(origin, spots):
    """A router that finds a road at every spot, and a longer drive the further east it is."""
    for spot in spots:
        spot.update({"drive_min": round((spot["lon"] - 174) * 100), "drive_km": 10, "road_km": 0.0, "ferry": False})


class Pieces(unittest.TestCase):
    def test_one_park_spelt_three_ways_is_one_park(self):
        self.assertEqual(parks.plain("  WAITAKERE  WEST Regional Park"), parks.plain("Waitākere West Regional Park"))
        self.assertEqual(parks.slug("Āwhitu Regional Park"), "awhitu-regional-park")

    def test_the_spelling_of_a_name_does_not_hang_on_a_metre(self):
        longer = parks.stretch(feature("Red track", "Open", line(-36.9, 174.5, 1, 0, steps=10)))
        shorter = parks.stretch(feature("Red Track", "Open", line(-36.9, 174.5, 1.00001, 0, steps=10)))
        self.assertEqual(parks.spelling([longer, shorter], "name"), "Red Track")
        self.assertEqual(parks.spelling([shorter, longer], "name"), "Red Track")
        much = parks.stretch(feature("Red track", "Open", line(-36.9, 174.5, 1, 0, steps=30)))
        self.assertEqual(parks.spelling([much, shorter], "name"), "Red track")
        shouted = parks.stretch(feature("RED TRACK", "Open", line(-36.9, 174.5, 1, 0, steps=30)))
        self.assertEqual(parks.spelling([shouted, shorter], "name"), "Red Track")
        self.assertEqual(parks.spelling([shouted], "name"), "Red Track")

    def test_a_stretch_not_yet_built_is_left_out(self):
        self.assertIsNone(parks.stretch(feature("New Track", "New Track", line(-36.9, 174.5, 1, 0))))
        self.assertIsNone(parks.stretch(feature("Planned Track", "Proposed", line(-36.9, 174.5, 1, 0))))
        self.assertIsNone(parks.stretch(feature("No Park Track", "Open", line(-36.9, 174.5, 1, 0), park=" ")))

    def test_a_stretch_keeps_what_the_layer_says(self):
        piece = parks.stretch(feature(" Coastal  Track ", None, line(-36.9, 174.5, 1, 0)))
        self.assertEqual((piece["name"], piece["status"], piece["park"]), ("Coastal Track", "unsaid", "Some Regional Park"))
        self.assertEqual(piece["paths"][0][0], (-36.9, 174.5))
        self.assertIsNone(parks.stretch(feature("", "Open", line(-36.9, 174.5, 1, 0)))["name"])

    def test_a_sampled_line_keeps_its_ends(self):
        path = line(-36.9, 174.5, 0.1, 0, steps=100)  # a point every 11 m for 1.1 km
        kept = parks.sample(path)
        self.assertEqual((kept[0], kept[-1]), (path[0], path[-1]))
        self.assertLess(len(kept), 35)
        self.assertGreater(len(kept), 20)

    def test_state_in_one_word(self):
        self.assertEqual(parks.state({"Open": 3.2}), "open")
        self.assertEqual(parks.state({"Open": 1.0, "Open pending closure": 0.4}), "open")
        self.assertEqual(parks.state({"Open": 1.0, "unsaid": 0.5}), "open")
        self.assertEqual(parks.state({"Temp Closed": 2.0, "Permanent": 1.0}), "shut")
        self.assertEqual(parks.state({"Open": 1.0, "Closed Dieback": 0.2}), "part")
        self.assertEqual(parks.state({"unsaid": 1.0}), "unsaid")

    def test_every_status_of_the_layer_has_the_councils_words(self):
        for status in parks.OPEN:
            self.assertIn(status, parks.STATUSES)
        self.assertFalse(set(parks.UNBUILT) & set(parks.STATUSES))

    def test_a_line_that_closes_has_no_loose_end(self):
        around = line(-36.9, 174.5, 1, 0) + line(-36.89, 174.5, 0, 1)[1:] + line(-36.89, 174.51, -1, -1)[1:]
        self.assertEqual(parks.loose_ends([around]), [])
        self.assertEqual(parks.loose_ends([around[:12], around[11:]]), [])
        self.assertEqual(parks.loose_ends([around[:12]]), [around[0], around[11]])
        stem = line(-36.9, 174.5, -1, 0)
        self.assertEqual(parks.loose_ends([around, stem]), [stem[-1]])  # a loop on a stem: where the stem starts

    def test_the_shape_of_a_track_by_itself(self):
        around = line(-36.9, 174.5, 1, 0) + line(-36.89, 174.5, 0, 1)[1:] + line(-36.89, 174.51, -1, -1)[1:]
        self.assertEqual(parks.shape([around], 3.5), ("loop", None))
        self.assertEqual(parks.shape([around[:12]], 1.2), ("line", None))
        self.assertEqual(parks.shape([around[:2]], 0.1), ("line", None))
        self.assertEqual(parks.shape([around, line(-36.9, 174.5, -1, 0, steps=3)], 3.8), ("loop", None))
        self.assertEqual(parks.shape([around, line(-36.9, 174.5, -1, 0, steps=40)], 7.9), ("line", None))  # mostly stem
        horseshoe = line(-36.9, 174.5, 1, 0) + line(-36.89, 174.5, 0, 1, steps=3)[1:] + line(-36.89, 174.503, -1, 0)[1:]
        form, back = parks.shape([horseshoe], 2.5)
        self.assertEqual((form, round(back[0], 2), back[1]), ("near", 0.27, []))
        self.assertEqual(parks.shape([horseshoe], 0.7), ("line", None))  # the gap is too much of so short a track

    def test_a_way_back_keeps_off_the_track_itself_and_off_closed_stretches(self):
        there = line(-36.9, 174.5, 1, 0)
        back = line(-36.89, 174.5, 0, 1, steps=5) + line(-36.89, 174.505, -1, 0)[1:] + line(-36.9, 174.505, 0, -1, steps=5)[1:]
        pieces = [parks.stretch(feature("There Track", "Open", there)), parks.stretch(feature("Back Track", "Open", back))]
        net = parks.web(pieces)
        key = (parks.plain("Some Regional Park"), "there track")
        metres, way = parks.way_back(net, there[-1], there[0], key, 5000)
        self.assertAlmostEqual(metres, 2000, delta=30)
        self.assertEqual({net[1][i][0][1] for i in way}, {"back track"})
        self.assertIsNone(parks.way_back(net, there[-1], there[0], key, 1500))
        shut = parks.web([pieces[0], parks.stretch(feature("Back Track", "Temp Closed", back))])
        self.assertIsNone(parks.way_back(shut, there[-1], there[0], key, 5000))

    def test_the_car_is_looked_for_at_loose_ends_or_along_a_loop(self):
        there = line(-36.9, 174.5, 1, 0)
        self.assertEqual(parks.car_spots([there[:6], there[5:]]), [there[0], there[-1]])
        around = line(-36.9, 174.5, 1, 0) + line(-36.89, 174.5, 0, 1)[1:] + line(-36.89, 174.51, -1, -1)[1:]
        self.assertGreater(len(parks.car_spots([around])), 3)
        self.assertLessEqual(len(parks.car_spots([around])), parks.SPOTS)

    def test_the_car_goes_to_the_quickest_end_at_a_road(self):
        deep = {"drive_min": 20, "road_km": 1.4}
        far = {"drive_min": 50, "road_km": 0.0}
        close = {"drive_min": 35, "road_km": 0.2}
        self.assertIs(parks.nearest_car([deep, far, close]), close)
        self.assertIs(parks.nearest_car([deep, {"drive_min": 15, "road_km": 2.0}]), deep)
        self.assertIs(parks.nearest_car([{"drive_min": None, "road_km": 0.0}, far]), far)

    def test_walking_time_is_never_nothing(self):
        self.assertEqual(parks.walk_min(0.1, 0), 5)
        self.assertEqual(parks.walk_min(8.0, 350), 180)

    def test_there_and_back_climbs_every_rise_and_every_fall(self):
        path = line(-36.9, 174.5, 1, 0)
        up_then_down = [0, 20, 40, 60, 80, 100, 90, 80, 70, 60, 50]
        kept = parks.sample(path)
        heights = dict(zip(kept, up_then_down))
        self.assertEqual(len(kept), len(path))
        told = parks.outing([path], heights)
        self.assertEqual((told["out_km"], told["climb_m"], told["low_m"], told["top_m"]), (2.2, 150, 0, 100))
        around = parks.outing([path], heights, "loop")
        self.assertEqual((around["out_km"], around["climb_m"]), (1.1, 75))
        self.assertGreater(told["walk_min"], around["walk_min"])

    def test_a_ring_adds_the_way_back_and_a_near_loop_the_height_between_its_ends(self):
        path = line(-36.9, 174.5, 1, 0)
        kept = parks.sample(path)
        heights = dict(zip(kept, [0, 20, 40, 60, 80, 100, 90, 80, 70, 60, 50]))
        ring = parks.outing([path], heights, "ring", 2.0, [50, 90, 30, 0])
        self.assertEqual((ring["out_km"], ring["climb_m"]), (3.1, (150 + 40 + 90) // 2))
        near = parks.outing([path], heights, "near", 0.3)
        self.assertEqual((near["out_km"], near["climb_m"]), (1.4, (150 + 50) // 2))


class Build(unittest.TestCase):
    def setUp(self):
        coast = line(-36.9, 174.5, 1, 0)
        ring = line(-36.8, 174.6, 1, 0) + line(-36.79, 174.6, 0, 1)[1:] + line(-36.79, 174.61, -1, -1)[1:]
        inland = line(-36.89, 174.5, 0, 1, steps=5) + line(-36.89, 174.505, -1, 0)[1:] + line(-36.9, 174.505, 0, -1, steps=5)[1:]
        self.layer = {"edited": "2026-12-19", "features": [
            feature("Coastal Track", "Open", coast[:6]),
            feature("Coastal track", "Temp Closed", coast[5:]),
            feature("Inland Track", "Open", inland),
            feature("Ring Walk", "Open", ring),
            feature(None, "Open", line(-36.85, 174.55, 1, 0, steps=12)),
            feature(None, "Open", line(-36.7, 174.7, 1, 0, steps=3), park="Small Regional Park"),
            feature("Ghost Track", "Proposed", line(-36.6, 174.7, 1, 0)),
            feature("Far Track", "Closed Dieback", line(-36.95, 174.4, 1, 0), park="OTHER REGIONAL PARK", link=None),
        ]}
        self.found = parks.build(self.layer, flat(self.layer), WHO, "2026-12-20", drive=near_road)
        self.rows = {row["key"]: row for row in self.found["tracks"]}

    def test_stretches_of_one_name_make_one_track(self):
        self.assertEqual(sorted(self.rows), ["other-regional-park/far-track", "some-regional-park/-",
                                             "some-regional-park/coastal-track", "some-regional-park/inland-track",
                                             "some-regional-park/ring-walk"])
        coast = self.rows["some-regional-park/coastal-track"]
        self.assertEqual((coast["name"], coast["km"], coast["open_km"], coast["state"]), ("Coastal Track", 1.1, 0.6, "part"))
        self.assertEqual(coast["states"], {"Open": 0.6, "Temp Closed": 0.6})
        self.assertEqual((len(coast["lines"]), len(coast["shut_lines"])), (1, 1))

    def test_a_loop_is_measured_once_around(self):
        ring = self.rows["some-regional-park/ring-walk"]
        self.assertEqual((ring["shape"], ring["back_km"], ring["back_by"], ring["out_km"]), ("loop", None, [], ring["km"]))
        self.assertEqual((ring["climb_m"], ring["low_m"], ring["top_m"]), (0, 20, 20))
        self.assertEqual(ring["walk_min"], parks.walk_min(ring["km"], 0))

    def test_a_track_whose_ends_another_open_track_joins_is_a_ring(self):
        coast = self.rows["some-regional-park/coastal-track"]
        self.assertEqual((coast["shape"], coast["back_km"], coast["back_by"], coast["out_km"]), ("ring", 2.0, ["Inland Track"], 3.1))
        self.assertEqual(coast["walk_min"], parks.walk_min(3.1, 0))
        self.assertEqual((coast["back_line"][0], coast["back_line"][-1]), ([-36.89, 174.5], [-36.9, 174.5]))
        # The other way round the coast is half closed, so the inland track has no way back and is walked there and back.
        inland = self.rows["some-regional-park/inland-track"]
        self.assertEqual((inland["shape"], inland["back_km"], inland["back_line"], inland["out_km"]), ("line", None, None, 4.0))

    def test_unnamed_stretches_are_one_row_a_park_and_only_when_long_enough(self):
        rest = self.rows["some-regional-park/-"]
        self.assertIsNone(rest["name"])
        self.assertEqual((rest["km"], rest["climb_m"], rest["walk_min"], rest["shape"]), (1.3, None, None, "line"))
        self.assertNotIn("small-regional-park/-", self.rows)
        self.assertIn("Small Regional Park", [park["name"] for park in self.found["parks"]])

    def test_a_shut_track_and_capitals(self):
        far = self.rows["other-regional-park/far-track"]
        self.assertEqual((far["park"], far["state"], far["open_km"], far["lines"]), ("Other Regional Park", "shut", 0.0, []))
        self.assertEqual(len(far["shut_lines"]), 1)

    def test_the_drive_is_to_the_quicker_end(self):
        coast = self.rows["some-regional-park/coastal-track"]
        self.assertEqual((coast["lat"], coast["lon"], coast["drive_min"], coast["ferry"]), (-36.9, 174.5, 50, False))

    def test_parks_sum_their_tracks(self):
        some = next(park for park in self.found["parks"] if park["name"] == "Some Regional Park")
        self.assertEqual((some["named"], some["link"], some["drive_min"]), (3, "https://example.org/park", 50))
        self.assertAlmostEqual(some["km"], 1.1 + 2.0 + 1.3 + self.rows["some-regional-park/ring-walk"]["km"], delta=0.11)
        other = next(park for park in self.found["parks"] if park["name"] == "Other Regional Park")
        self.assertEqual((other["link"], other["open_km"]), (None, 0.0))

    def test_the_source_and_the_day_are_named(self):
        self.assertEqual((self.found["built"], self.found["layer_edited"], self.found["origin"]),
                         ("2026-12-20", "2026-12-19", "Somewhere"))
        self.assertIn("Copyright Auckland Council", self.found["sources"]["tracks"])

    def test_the_file_reads_back_the_same(self):
        self.assertEqual(json.loads(parks.packed(self.found)), self.found)


class Built(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.found = json.loads((ROOT / "base" / "parks.json").read_text())
        cls.rows = cls.found["tracks"]

    def test_every_track_is_in_a_listed_park_and_keys_differ(self):
        names = {park["name"] for park in self.found["parks"]}
        self.assertEqual({row["park"] for row in self.rows} - names, set())
        self.assertEqual(len({row["key"] for row in self.rows}), len(self.rows))
        self.assertGreater(len(self.rows), 250)
        for name in names:
            self.assertIn("Regional Park", name)

    def test_every_track_has_a_line_a_length_and_a_state(self):
        for row in self.rows:
            with self.subTest(track=row["key"]):
                self.assertGreaterEqual(row["km"], 0)  # a lookout stub of 30 m rounds to nothing
                self.assertTrue(row["lines"] or row["shut_lines"])
                self.assertIn(row["state"], ("open", "part", "shut", "unsaid"))
                self.assertLessEqual(row["open_km"], row["km"] + 0.1)
                self.assertEqual(set(row["states"]) - set(self.found["statuses"]) - {"unsaid"}, set())
                self.assertEqual(row["state"] == "shut", not row["lines"])

    def test_the_lines_lie_around_auckland(self):
        for row in self.rows:
            for path in row["lines"] + row["shut_lines"]:
                for lat, lon in (path[0], path[-1]):
                    self.assertTrue(-37.4 < lat < -36.0 and 174.1 < lon < 175.7, (row["key"], lat, lon))

    def test_a_named_track_is_measured_and_an_unnamed_row_is_not(self):
        for row in self.rows:
            with self.subTest(track=row["key"]):
                if row["name"]:
                    self.assertGreaterEqual(row["climb_m"], 0)
                    self.assertGreaterEqual(row["walk_min"], 5)
                    self.assertLessEqual(row["low_m"], row["top_m"])
                    self.assertIn(row["shape"], ("loop", "ring", "near", "line"))
                    self.assertEqual(row["back_km"] is not None, row["shape"] in ("ring", "near"))
                    self.assertGreaterEqual(row["out_km"], row["km"] - 0.1)
                    if row["shape"] == "ring":
                        self.assertLessEqual(row["back_km"], parks.BACK_MOST * row["km"] + 0.1)
                        self.assertNotIn(row["name"], row["back_by"])
                else:
                    self.assertIsNone(row["walk_min"])
                    self.assertGreaterEqual(row["km"], parks.UNNAMED_KM)

    def test_most_tracks_have_a_drive(self):
        driven = [row for row in self.rows if row["drive_min"] is not None]
        self.assertGreater(len(driven), len(self.rows) * 0.95)

    def test_the_island_park_is_across_water(self):
        waiheke = [row for row in self.rows if row["park"] == "Whakanewha Regional Park"]
        self.assertTrue(waiheke and all(row["ferry"] for row in waiheke))

    def test_some_tracks_come_back_by_other_tracks(self):
        rings = [row for row in self.rows if row["shape"] == "ring" and row["back_by"]]
        self.assertGreater(len(rings), 15)

    def test_the_source_is_named(self):
        self.assertIn("Auckland Council", self.found["sources"]["tracks"])
        self.assertTrue(self.found["status_map"].startswith("https://"))


if __name__ == "__main__":
    unittest.main()
