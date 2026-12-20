"""Every hut in the country: DOC's, from its own pages, and the ones DOC does not run.

`build()` takes the hut rows of `base/doc-pages.json` (see `doc.py`) and the rows of
`base/other-huts.json` (see `others.py`), asks the router for a rough drive to the ones on the
North Island, and returns the document that `python3 -m tracks huts` writes to
`base/huts.json`. Nobody writes these up by hand; a hut worth a closer look gets a card.
A DOC hut is here when it has a page of its own on DOC's site. Hut Bagger lists a few hundred
more of DOC's (bivvies and shelters, none of them bookable); they are left out, because its
names and positions do not match DOC's closely enough to tell which are already here.

What a row is worth:

- `owner` is "doc" or "other". For a DOC hut every fact is from DOC's page. For another hut
  the facts are the few that Hut Bagger's list gives (see `others.py`), and its `url` is the
  hut's page there, which shows in full only to someone signed in.
- `booking` is "required" when DOC's page says "Bookings required" and "free" when it says
  first come, first served. It is null for a hut DOC does not run: nobody states it in one
  place. There `says` holds the flags raised by the note on Hut Bagger and `links` the web
  addresses the note gives; "book" among the flags means the note speaks of booking, which is
  as close as this list gets. Whether a stranger can book is settled on the owner's own site.
- `tracks` of a DOC hut are the addresses of the tracks its page lists; their figures are in
  the document's own `tracks`, once each: DOC's figures for the whole track, which is not
  always the walk to the hut, and `multi` for a trip of several days. `walk_h` is the
  shortest of DOC's times among the day tracks, halved when DOC marks the time as there and
  back, and `grade_n` the easiest of their grades (a track of several grades counts by its
  hardest). Both are a sieve, not the walk to the hut: a listed track may end short of it or
  pass it. A hut DOC does not run has no tracks here.
- `drive_min` is the base's rough figure (see `base.py`) to the road point nearest the hut,
  and `road_km` how far that point is from it: the walk in, as the crow flies, at the least.
  Only huts on the North Island have them; the rest are a flight away. `boat` is true when
  the hut is across water: the router's route crawls like a ferry, or the park is an island.
- `lat`, `lon` of a DOC hut are the centre of the map on its page; `spot` is "park" when the
  page has no map and the middle of its park's other pages stands in.
- `card` is the slug of the hut's card in `places/` when it has one.

Fields of a row: `url`, `title`, `owner`, `park`, `region`, `island`, `lat`, `lon`, `spot`,
`category`, `bunks`, `booking`, `book_url`, `alerts`, `intro`, `tracks`, `walk_h`, `grade_n`,
`says`, `links`, `card`, `straight_km`, `drive_min`, `drive_km`, `road_km`, `ferry`, `boat`.
"""

from . import base
from . import trips
from . import walks

BOOKING = {"Bookings required": "required", "Bookings not required - first come, first served": "free"}
OTHER = "Not DOC"
LEG = ("title", "time", "hours", "distance", "km", "grades", "way")
ORDER = ("north", "south", "stewart", "chatham")
DRIVEN = ("straight_km", "drive_min", "drive_km", "road_km", "ferry")


def words(slug):
    """ "bay-of-plenty" -> "Bay Of Plenty": a name as far as DOC's address tells it."""
    return " ".join(word.capitalize() for word in (slug or "").split("-"))


def on_island(park):
    """True when the park's name says it is an island."""
    return bool({"island", "islands"} & set((park or "").lower().split()))


def sieve(legs):
    """(walk_h, grade_n) of a hut from the tracks its page lists."""
    near = [leg for leg in legs if not leg["multi"]]
    short = [trips.one_way(leg) for leg in near if leg["hours"]]
    graded = [leg["grades"][-1] for leg in (near or legs) if leg["grades"]]
    return (min(short) if short else None), (min(graded) if graded else None)


def doc_hut(hut, legs, spots, own):
    lat, lon, spot = spots.get(hut["url"], (None, None, None))
    listed = [url for url in hut["tracks"] if url in legs]
    listed.sort(key=lambda url: (legs[url]["multi"], legs[url]["hours"][1] if legs[url]["hours"] else 999, legs[url]["title"]))
    walk_h, grade_n = sieve([legs[url] for url in listed])
    return {
        "url": hut["url"], "title": hut["title"], "owner": "doc",
        "park": walks.park(hut["place"]), "region": words(hut["region"]),
        "island": trips.island(hut["region"], hut["place"]),
        "lat": lat, "lon": lon, "spot": spot,
        "category": hut["category"], "bunks": hut["bunks"],
        "booking": BOOKING.get(hut["booking"]), "book_url": hut["book_url"], "alerts": hut["alerts"],
        "intro": hut["intro"],
        "tracks": listed, "walk_h": walk_h, "grade_n": grade_n,
        "says": [], "links": [],
        "card": own.get(hut["title"]),
    }


def other_hut(hut, own):
    return {
        "url": hut["url"], "title": hut["name"], "owner": "other",
        "park": hut["park"], "region": hut["region"], "island": hut["island"],
        "lat": hut["lat"], "lon": hut["lon"], "spot": "page",
        "category": OTHER, "bunks": hut["bunks"],
        "booking": None, "book_url": None, "alerts": None, "intro": None,
        "tracks": [], "walk_h": None, "grade_n": None,
        "says": hut["says"], "links": hut["links"],
        "card": own.get(hut["name"]),
    }


def build(pages, others, who, today, cards=(), drive=base.drive):
    """The whole huts document. `cards` are the hand-written cards, to link a hut to its own."""
    rows = pages["rows"]
    spots = walks.spots(rows)
    own = {card["name"]: card["slug"] for card in cards}
    legs = {row["url"]: {**{key: row[key] for key in LEG}, "multi": trips.several(row)}
            for row in rows if row["kind"] == "track"}
    huts = [doc_hut(row, legs, spots, own) for row in rows if row["kind"] == "hut"]
    huts += [other_hut(row, own) for row in others["huts"]]
    here = (who["origin"]["lat"], who["origin"]["lon"])
    driven = [hut for hut in huts if hut["island"] == "north" and hut["lat"] is not None]
    for hut in driven:
        hut["straight_km"] = round(base.straight_km(here, (hut["lat"], hut["lon"])))
    drive(who["origin"], driven)
    for hut in huts:
        for key in DRIVEN:
            hut.setdefault(key, None)
        hut["boat"] = bool(hut["ferry"]) or on_island(hut["park"])
    huts.sort(key=lambda hut: (ORDER.index(hut["island"]), hut["region"] or "", hut["title"]))
    named = {url for hut in huts for url in hut["tracks"]}
    return {
        "built": today,
        "origin": who["origin"]["name"],
        "pages_read": pages["built"],
        "others_read": others["built"],
        "sources": {
            "doc": pages["sources"]["pages"],
            "others": others["sources"]["huts"],
            "driving": "OSRM public router over OpenStreetMap data, ODbL",
        },
        "tracks": {url: legs[url] for url in sorted(named)},
        "huts": huts,
    }
