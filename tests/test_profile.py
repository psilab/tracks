import json
import pathlib
import tempfile
import unittest

from tracks import profile


class Load(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.dir.name)
        (self.root / "profile.json").write_text(json.dumps({
            "party": 2,
            "origin": {"name": "Auckland city centre", "lat": -36.8485, "lon": 174.7633},
        }))

    def tearDown(self):
        self.dir.cleanup()

    def test_committed_profile_alone(self):
        self.assertEqual(profile.load(self.root)["origin"]["name"], "Auckland city centre")

    def test_local_file_replaces_the_origin_and_keeps_the_rest(self):
        (self.root / "profile.local.json").write_text(json.dumps({
            "origin": {"name": "home area", "lat": -36.7, "lon": 174.7},
        }))
        loaded = profile.load(self.root)
        self.assertEqual(loaded["origin"], {"name": "home area", "lat": -36.7, "lon": 174.7})
        self.assertEqual(loaded["party"], 2)


if __name__ == "__main__":
    unittest.main()
