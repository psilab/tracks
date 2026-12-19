"""Day walks: DOC's track pages within reach, each with a rough drive and the day it makes.

`build()` takes the track rows of `base/doc-pages.json` (see `doc.py`), keeps the ones within
`REACH_KM` of the origin that are not a trip of several days, asks the router for the time to
each, and returns the document that `python3 -m tracks walks` writes to `base/walks.json`.
Nobody writes these up by hand: a row is what DOC's page says, plus the drive.

What a row is worth:

- `drive_min` is the base's rough figure (see `base.py`) to the road point nearest `lat`,
  `lon`. That point is the centre of the map on DOC's page, not the car park. `road_km` is how
  far the road point is from it: when large, the walk is on an island or deep in the hills,
  and the figure says little. `spot` is "page" when the position is the page's own and "park"
  when the page has none and the middle of its park's other pages stands in for it.
- `day_h` and `day_km` are DOC's figures turned into the whole outing: doubled when DOC marks
  them one way, as given otherwise. When DOC does not say which way (`way` is null) they are
  as given, which is too little for a track walked there and back.
- `boat` is true when the walk is across water: the router's route crawls like a ferry, or
  the park's name in DOC's address has "island" in it. The router snaps such a walk to the
  nearest road on the mainland, so its `drive_min` is the drive to somewhere near the wharf
  at best. An island whose park is not called one is not caught.
- `mark` is the walkers' own word on a track they have done, from `yardstick` in the profile.

Fields of a row: `url`, `title`, `region`, `place`, `park`, `intro`, `grade`, `grades`,
`grade_n`, `time`, `hours`, `distance`, `km`, `way`, `day_h`, `day_km`, `alerts`, `lat`, `lon`,
`spot`, `straight_km`, `drive_min`, `drive_km`, `road_km`, `ferry`, `boat`, `mark`.
"""

from . import base

REACH_KM = 260  # as the crow flies: a little over three hours of road
DAY_H = 24  # DOC's time of a day or more is a trip with nights, not a day walk
KEPT = ("url", "title", "region", "place", "intro", "grade", "grades", "grade_n", "time", "hours",
        "distance", "km", "way", "alerts")


def park(place):
    """ "pirongia-forest-park" -> "Pirongia Forest Park": the park's name as far as its address tells it."""
    return " ".join(word.capitalize() for word in (place or "").split("-"))


def island(place):
    """True when the park's address names an island: "tiritiri-matangi-island"."""
    return bool({"island", "islands"} & set((place or "").split("-")))


def day(row):
    """(hours, km) of the whole outing: DOC's figures, doubled when they are for one way."""
    times = 2 if row["way"] == "one way" else 1
    hours = [round(h * times, 2) for h in row["hours"]] if row["hours"] else None
    km = round(row["km"] * times, 1) if row["km"] is not None else None
    return hours, km


def spots(rows):
    """{address: (lat, lon, "page" or "park")} for every row that can be placed at all."""
    parks = {}
    for row in rows:
        if row["lat"] is not None:
            parks.setdefault((row["region"], row["place"]), []).append((row["lat"], row["lon"]))
    placed = {}
    for row in rows:
        if row["lat"] is not None:
            placed[row["url"]] = (row["lat"], row["lon"], "page")
        elif (row["region"], row["place"]) in parks:
            around = parks[(row["region"], row["place"])]
            placed[row["url"]] = (round(sum(p[0] for p in around) / len(around), 5),
                                  round(sum(p[1] for p in around) / len(around), 5), "park")
    return placed


def marks(who):
    """{address: what the walkers said} from the profile's yardstick."""
    said = {}
    for entry in who.get("yardstick", []):
        for url in entry.get("pages", []):
            said[url] = {key: entry[key] for key in ("score", "felt") if key in entry}
    return said


def build(pages, who, today, near=None):
    """The whole walks document for the origin in `who`.

    `near` names DOC's regions within reach: a page with no position of its own or of its
    park is kept only when it is in one of them, since nothing else says how far it is.
    """
    origin = who["origin"]
    here = (origin["lat"], origin["lon"])
    placed, said, rows = spots(pages["rows"]), marks(who), []
    for page in pages["rows"]:
        if page["kind"] != "track" or (page["hours"] and page["hours"][0] >= DAY_H):
            continue
        row = {key: page[key] for key in KEPT}
        row["park"] = park(page["place"])
        row["day_h"], row["day_km"] = day(page)
        row["lat"], row["lon"], row["spot"] = placed.get(page["url"], (None, None, None))
        row["mark"] = said.get(page["url"])
        if row["lat"] is not None:
            row["straight_km"] = round(base.straight_km(here, (row["lat"], row["lon"])))
            if row["straight_km"] > REACH_KM:
                continue
        elif near is not None and page["region"] not in near:
            continue
        rows.append(row)
    base.drive(origin, [row for row in rows if row["lat"] is not None])
    for row in rows:
        for key in ("straight_km", "drive_min", "drive_km", "road_km", "ferry"):
            row.setdefault(key, None)
        row["boat"] = bool(row["ferry"]) or island(row["place"])
    rows.sort(key=lambda row: (row["boat"], row["drive_min"] is None, row["drive_min"] or 0, row["title"]))
    return {
        "built": today,
        "origin": origin["name"],
        "pages_read": pages["built"],
        "sources": {
            "walks": pages["sources"]["pages"],
            "driving": "OSRM public router over OpenStreetMap data, ODbL",
        },
        "walks": rows,
    }
