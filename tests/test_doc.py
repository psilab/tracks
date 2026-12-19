import json
import pathlib
import unittest

from tracks import doc

ROOT = pathlib.Path(__file__).resolve().parent.parent
PARK = doc.PLACES + "waikato/places/pirongia-forest-park/things-to-do/"

TRACK = """
<meta property="idio:Duration" content="Over 4 hours, Overnight" />
<meta property="idio:Completiontime" content="3–5 hr one way" />
<meta property="idio:Activities" content="Walking and tramping" />
<doc-page-title id="main-heading">Tirohanga Track</doc-page-title>
<doc-introduction-text> Walk up to P&#257;hautea Hut via the summit. </doc-introduction-text>
<doc-map base-layer="Topo" extent="1786136.1777689273,5794316.400029541,2193,13"> </doc-map>
<doc-single-category header="" icon="distance"> <template #description>
  <span><p><strong>6.5 km</strong></p></span> </template> </doc-single-category>
<doc-single-category header="Walking and tramping" category-name="Difficulty" icon="Advanced" use-mapper>
  <template #description> <div> <span>3–5 hr one way</span><br />
  <a href="/parks-and-recreation/things-to-do/walking-and-tramping/track-categories/"> Grade 4: Advanced </a>
  </div> </template> </doc-single-category>
"""

HUT = """
<doc-page-title id="main-heading">Pāhautea Hut</doc-page-title>
<doc-call-to-action button-text="Book online" link="https://bookings.doc.govt.nz/Web/Default.aspx#!park/846/">
</doc-call-to-action>
<doc-map extent="1783688.0,5792855.0,2193,13"> </doc-map>
<doc-single-category header="Category" icon="Standard" category-name="HutCategory" use-mapper>
  <template #description> <a href="/hut-categories/"> Standard </a> </template> </doc-single-category>
<doc-single-category header="Bookings" icon="bookings"> <template #description>
  <a href="#fees-and-bookings"> Bookings required </a> </template> </doc-single-category>
<doc-multi-category header="Facilities" :categories='[{"name":"Mattresses","description":"Mattresses"}]'
  category-name="HutFacilities" use-mapper> </doc-multi-category>
<doc-single-category icon="bunk-beds"> <template #description> <span>20 bunk beds</span> </template>
</doc-single-category>
<doc-park-rec-link-tile link="/parks-and-recreation/places-to-go/waikato/places/pirongia-forest-park/things-to-do/bell-track/"
  title="Bell Track"> <template #alert=""> <doc-alert alerts="1"></doc-alert> </template> </doc-park-rec-link-tile>
<doc-park-rec-link-tile link="/parks-and-recreation/places-to-go/waikato/places/pirongia-forest-park/things-to-do/mahaukura-track/"
  title="Mahaukura Track"> </doc-park-rec-link-tile>
"""


class Grid(unittest.TestCase):
    def test_two_huts_whose_positions_the_dataset_gives_both_ways(self):
        self.assertEqual(doc.to_wgs84(1783688.0, 5792855.0), (-37.99338, 175.09188))
        self.assertEqual(doc.to_wgs84(1741419.0, 6030747.0), (-35.8573, 174.56622))


class Words(unittest.TestCase):
    def test_times(self):
        for words, hours in (("3–5 hr one way", [3, 5]), ("1 hr 30 min", [1.5, 1.5]), ("45 min return", [0.75, 0.75]),
                             ("6 - 10 hr", [6, 10]), ("2 - 3 days", [48, 72]), ("1 hr 30 min - 2 hr", [1.5, 2]),
                             ("2 hr 30 min – 3 hr one way", [2.5, 3]), ("1 hr 30 min to Maunganui Bluff", [1.5, 1.5])):
            with self.subTest(words=words):
                self.assertEqual(doc.span(words), hours)

    def test_the_first_of_several_walks(self):
        for words, hours, piece in (
                ("3 - 4 hr one way to the lookout | 4 - 6 hr one way to the summit", [3, 4], "3 - 4 hr one way to the lookout"),
                ("8 hr (return), 3-4 hrs one way", [8, 8], "8 hr"),
                ("15 min | 3 hr return", [0.25, 0.25], "15 min"),
                ("4-5 days, see individual track descriptions for times", [96, 120], "4-5 days")):
            with self.subTest(words=words):
                self.assertEqual(doc.first_time(words), (hours, piece))
        self.assertEqual(doc.first_time("Various times"), (None, None))

    def test_no_time_in_the_words(self):
        self.assertIsNone(doc.span("Allow plenty of time"))
        self.assertIsNone(doc.span(None))

    def test_which_way(self):
        self.assertEqual(doc.way("3–5 hr one way", "6.5 km"), "one way")
        self.assertEqual(doc.way("2 hr", "4 km loop"), "loop")
        self.assertEqual(doc.way("45 min return", None), "return")
        self.assertIsNone(doc.way("2 hr", "4 km"))


class Read(unittest.TestCase):
    def test_a_track(self):
        row = doc.read(TRACK, PARK + "tirohanga-track/", "2026-12-20")
        self.assertEqual(row["kind"], "track")
        self.assertEqual(row["title"], "Tirohanga Track")
        self.assertEqual((row["region"], row["place"]), ("waikato", "pirongia-forest-park"))
        self.assertEqual((row["km"], row["hours"], row["way"]), (6.5, [3, 5], "one way"))
        self.assertEqual((row["grade"], row["grades"], row["grade_n"]), ("Grade 4: Advanced", [4], 4))
        self.assertEqual(row["duration"], "Over 4 hours, Overnight")
        self.assertIn("Pāhautea", row["intro"])
        self.assertAlmostEqual(row["lat"], -37.98, places=1)

    def test_a_hut(self):
        row = doc.read(HUT, PARK + "pahautea-hut/", "2026-12-20")
        self.assertEqual(row["kind"], "hut")
        self.assertEqual((row["category"], row["booking"], row["bunks"]), ("Standard", "Bookings required", 20))
        self.assertEqual(row["facilities"], ["Mattresses"])
        self.assertTrue(row["book_url"].startswith("https://bookings.doc.govt.nz/"))
        self.assertEqual(len(row["tracks"]), 2)

    def test_a_track_whose_length_carries_its_way_and_whose_map_has_no_centre(self):
        page = """<doc-page-title>Harataonga Track</doc-page-title>
            <meta property="idio:Completiontime" content="30 min" />
            <doc-map extent="" search-data="Walking and Tramping:a774af6c-eede-49c8-a4c0-ed04aebe4a14"> </doc-map>
            <doc-single-category category-name="DistanceType" icon="Loop" use-mapper> <template #description>
              <p><strong>820 m</strong></p> </template> </doc-single-category>
            <a href="/x/track-categories/"> Grade 2: Moderate<br /> Grade 4: Advanced </a>"""
        row = doc.read(page, PARK + "tracks/harataonga-track/", "2026-12-20")
        self.assertEqual((row["km"], row["way"], row["hours"]), (0.82, "loop", [0.5, 0.5]))
        self.assertEqual((row["grades"], row["grade_n"]), ([2, 4], 4))
        self.assertEqual((row["lat"], row["asset"]), (None, "a774af6c-eede-49c8-a4c0-ed04aebe4a14"))

    def test_a_loop_named_in_the_title_only(self):
        page = '<doc-page-title>Some Loop Track</doc-page-title><meta property="idio:Completiontime" content="2 hr" />'
        self.assertEqual(doc.read(page, PARK + "some-loop-track/")["way"], "loop")

    def test_a_page_that_is_neither(self):
        self.assertIsNone(doc.read("<doc-page-title>Fishing</doc-page-title>", PARK + "fishing/"))

    def test_alert_counts_on_tiles(self):
        self.assertEqual(doc.tiles(HUT), {doc.SITE + PARK[len(doc.SITE):] + "bell-track/": 1,
                                          doc.SITE + PARK[len(doc.SITE):] + "mahaukura-track/": 0})


class Listed(unittest.TestCase):
    def test_only_activity_pages_of_the_regions_asked_for(self):
        sitemap = "".join(f"<url><loc>{u}</loc></url>" for u in (
            PARK + "tirohanga-track/",
            PARK + "tracks/some-track/",
            PARK + "tracks/some-track/other-pages/history/",
            PARK + "campsites/some-campsite/",
            doc.PLACES + "otago/places/somewhere/things-to-do/a-track/",
            doc.PLACES + "waikato/places/pirongia-forest-park/",
        ))
        self.assertEqual(doc.listed(sitemap, {"waikato"}), [PARK + "tirohanga-track/", PARK + "tracks/some-track/"])
        self.assertEqual(doc.regions_of(sitemap), ["otago", "waikato"])


class Built(unittest.TestCase):
    """The pages base as committed."""

    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads((ROOT / "base" / "doc-pages.json").read_text())

    def test_rows_are_tracks_and_huts_with_an_address(self):
        self.assertEqual(self.doc["shape"], doc.SHAPE)
        for row in self.doc["rows"]:
            self.assertIn(row["kind"], ("track", "hut"))
            self.assertTrue(row["url"].startswith(doc.PLACES))

    def test_most_tracks_carry_a_grade(self):
        tracks = [row for row in self.doc["rows"] if row["kind"] == "track"]
        graded = [row for row in tracks if row["grade_n"]]
        self.assertGreater(len(graded), len(tracks) * 0.8)


if __name__ == "__main__":
    unittest.main()
