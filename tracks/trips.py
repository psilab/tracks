"""The whole country: tracks of several days and huts that take bookings, from DOC's pages.

`build()` takes the rows of `base/doc-pages.json` (see `doc.py`), read for every region, and
returns the document that `python3 -m tracks trips` writes to `base/trips.json`. Nobody writes
these up by hand: a row is what DOC's pages say, put together. A place the walkers would fly
to has no driving time here.

What a row is worth:

- A track is in `tracks` when DOC gives its time in days, or files it under "Multi-night".
  `days` is that time as [low, high]; null when DOC files the track under several nights and
  gives its time some other way.
- `huts` of a track are the huts whose own pages list it among the tracks to them. The
  track's own page is not asked, so the list can be short of a hut, and a track with none
  listed may still have some. `booked` counts the ones whose pages say "Bookings required";
  `all_booked` is true when there are huts and every one of them does, which is what walkers
  who sleep only where they hold a booking need. It says nothing about a stretch that has
  campsites and no hut, and nothing about whether the huts are a day apart.
- `great_walk` is true for the tracks DOC runs as Great Walks (`GREAT_WALKS`, kept by hand).
  The eleventh Great Walk, the Whanganui Journey, is a river trip by canoe: DOC's page for it
  is not a track page, and it is not here.
- `grades` lists every grade DOC gives the track, easiest first. Some tracks carry several,
  and the page's summary does not say what each is for.
- A hut is in `huts` when its page says "Bookings required". Its `tracks` are the tracks its
  page lists, each with DOC's figures for the whole track, which is not always the walk to
  the hut; `multi` marks the ones that are trips of several days. `walk_h` is the shortest
  of DOC's times among the others, halved when DOC marks the time as there and back, and
  `grade_n` the easiest of their grades (a track of several grades counts by its hardest).
  Both are a sieve, not the walk to the hut: a listed track may end short of it or pass it.
  `card` is the slug of the hut's card in `places/` when it has one.
- `island` is "north", "south", "stewart" or "chatham", told from DOC's region and park.
- `lat`, `lon` are the centre of the map on DOC's page; for a long track that is one point
  somewhere along it. `spot` is "park" when the page has no map and the middle of its
  park's other pages stands in.
- `mark` is the walkers' own word on a track they have done, from `yardstick` in the profile.
"""

from . import walks

DAY_H = 24
BOOKED = "Bookings required"
GREAT_WALKS = ("Abel Tasman Coast Track", "Heaphy Track", "Hump Ridge Track", "Kepler Track", "Lake Waikaremoana Track",
               "Milford Track", "Paparoa Track", "Rakiura Track", "Routeburn Track", "Tongariro Northern Circuit")
SOUTH = {"nelson-tasman", "marlborough", "west-coast", "canterbury", "otago", "southland", "fiordland"}
TRACK = ("url", "title", "region", "intro", "distance", "km", "time", "grade", "grades", "way", "alerts")
HUT = ("url", "title", "region", "intro", "category", "bunks", "book_url", "alerts")
LEG = ("url", "title", "time", "hours", "distance", "km", "grade", "grades", "way")


def island(region, place):
    """Which island a page is about, as far as its address tells."""
    if region == "chatham-islands":
        return "chatham"
    if "stewart-island" in (place or ""):
        return "stewart"
    return "south" if region in SOUTH else "north"


def days(row):
    """DOC's time as [low, high] days when it is a day or more, else None."""
    if not row["hours"] or row["hours"][0] < DAY_H:
        return None
    return [round(h / DAY_H, 1) if h % DAY_H else int(h // DAY_H) for h in row["hours"]]


def several(row):
    """True for a track that takes nights: DOC's time is in days, or DOC files it under "Multi-night"."""
    return days(row) is not None or "Multi-night" in (row["duration"] or "")


def great(title):
    """True when the page is the main page of a Great Walk."""
    return any(title == name or title == f"{name} Great Walk" or title.endswith(f" {name}") for name in GREAT_WALKS)


def one_way(leg):
    """DOC's longer time for a track, in hours, halved when it is for there and back."""
    if not leg["hours"]:
        return None
    return leg["hours"][1] / 2 if leg["way"] == "return" else leg["hours"][1]


def placed(row, spots):
    lat, lon, spot = spots.get(row["url"], (None, None, None))
    return {"park": walks.park(row["place"]), "island": island(row["region"], row["place"]),
            "lat": lat, "lon": lon, "spot": spot}


def build(pages, who, today, cards=()):
    """The whole trips document. `cards` are the hand-written cards, to link a hut to its own."""
    rows = pages["rows"]
    spots, said = walks.spots(rows), walks.marks(who)
    own = {card["name"]: card["slug"] for card in cards}
    tracks = {row["url"]: row for row in rows if row["kind"] == "track"}
    on_track = {}
    for hut in rows:
        if hut["kind"] == "hut":
            for url in hut["tracks"]:
                on_track.setdefault(url, []).append(hut)
    long_tracks = []
    for row in tracks.values():
        if not several(row):
            continue
        huts = sorted(on_track.get(row["url"], []), key=lambda hut: hut["title"])
        booked = sum(hut["booking"] == BOOKED for hut in huts)
        long_tracks.append({
            **{key: row[key] for key in TRACK}, **placed(row, spots),
            "days": days(row),
            "huts": [{"title": hut["title"], "url": hut["url"], "booked": hut["booking"] == BOOKED,
                      "bunks": hut["bunks"], "category": hut["category"]} for hut in huts],
            "booked": booked,
            "all_booked": bool(huts) and booked == len(huts),
            "great_walk": great(row["title"]),
            "mark": said.get(row["url"]),
        })
    booked_huts = []
    for hut in rows:
        if hut["kind"] != "hut" or hut["booking"] != BOOKED:
            continue
        legs = [{**{key: tracks[url][key] for key in LEG}, "multi": several(tracks[url])}
                for url in hut["tracks"] if url in tracks]
        legs.sort(key=lambda leg: (leg["multi"], leg["hours"][1] if leg["hours"] else 999, leg["title"]))
        near = [leg for leg in legs if not leg["multi"]]
        short = [one_way(leg) for leg in near if leg["hours"]]
        graded = [leg["grades"][-1] for leg in (near or legs) if leg["grades"]]
        booked_huts.append({
            **{key: hut[key] for key in HUT}, **placed(hut, spots),
            "tracks": legs,
            "walk_h": min(short) if short else None,
            "grade_n": min(graded) if graded else None,
            "great_walk": hut["category"] == "Great Walk",
            "card": own.get(hut["title"]),
        })
    order = ("north", "south", "stewart", "chatham")
    long_tracks.sort(key=lambda row: (not row["great_walk"], order.index(row["island"]), row["region"], row["title"]))
    booked_huts.sort(key=lambda row: (order.index(row["island"]), row["region"], row["title"]))
    return {
        "built": today,
        "pages_read": pages["built"],
        "regions": pages["regions"],
        "sources": {"pages": pages["sources"]["pages"]},
        "tracks": long_tracks,
        "huts": booked_huts,
    }
