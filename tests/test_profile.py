import pathlib
import unittest

from tracks import profile

ROOT = pathlib.Path(__file__).resolve().parent.parent


class Load(unittest.TestCase):
    def test_the_profile_names_where_the_drives_start_and_the_limits(self):
        who = profile.load(ROOT)
        self.assertEqual(set(who["origin"]), {"name", "lat", "lon"})
        self.assertLess(who["drive_max_min"]["day_walk"], who["drive_max_min"]["one_night"])

    def test_a_mark_is_out_of_ten(self):
        for entry in profile.load(ROOT)["yardstick"]:
            if "score" in entry:
                self.assertTrue(0 <= entry["score"] <= 10, entry["track"])


if __name__ == "__main__":
    unittest.main()
