"""The page: `docs/index.html`, a map, filters and a side-by-side comparison.

`python3 -m tracks page` writes it from the cards, `base/routes.json`, the hut positions of the
base, the grades of `base/doc-pages.json`, the day walks of `base/walks.json`, the long
tracks of `base/trips.json`, every hut of `base/huts.json` and the regional-park tracks of
`base/parks.json`. Everything
the page shows is inside the file; from the network it takes only the map library and the map
tiles. `page.html` beside this module is the page with a gap for the data.
"""

import json
import pathlib

from . import cards as write_ups

TEMPLATE = pathlib.Path(__file__).with_name("page.html")
GAP = "/*DATA*/"
WALK = ("url", "title", "park", "region", "intro", "grade", "grades", "grade_n", "time", "hours", "distance", "km",
        "way", "day_h", "day_km", "alerts", "lat", "lon", "spot", "drive_min", "road_km", "boat", "mark")
TRIP = ("url", "title", "park", "region", "island", "intro", "grade", "grades", "time", "days", "distance", "km", "way",
        "alerts", "lat", "lon", "huts", "booked", "all_booked", "great_walk", "mark")
FAR_HUT = ("url", "title", "owner", "park", "region", "island", "intro", "category", "bunks", "booking", "book_url",
           "alerts", "lat", "lon", "spot", "tracks", "walk_h", "grade_n", "says", "links", "card", "drive_min", "road_km",
           "boat")
FAR_TRACK = ("title", "time", "grades", "multi")
PARK_TRACK = ("key", "park", "name", "km", "open_km", "state", "states", "shape", "back_km", "back_by", "back_line", "out_km",
              "climb_m", "walk_min", "low_m", "top_m", "lines", "shut_lines", "lat", "lon", "drive_min", "road_km", "ferry")
PARK = ("name", "link", "km", "open_km", "named", "drive_min", "ferry")


def far_hut(row, drives):
    """A row of `base/huts.json` for the page. A hut with a card takes the card's drive to the trailhead."""
    shown = {key: row[key] for key in FAR_HUT}
    if row["card"] in drives:
        shown.update({"drive_min": drives[row["card"]], "road_km": None, "spot": "card", "boat": False})
    return shown


def document(cards, measured, huts, built, pages, walks=None, trips=None, every=None, origin=None, parks=None):
    """What the page needs, as one object. `pages` maps a DOC page address to its row."""
    spots = {h["id"]: [h["lat"], h["lon"]] for h in huts}
    places = []
    for card in write_ups.ordered(cards, measured):
        rows = write_ups.figures(card, measured)
        place = {key: value for key, value in card.items() if key not in ("routes", "point", "doc_id", "loops")}
        place["point"] = spots[card["doc_id"]] if card["doc_id"] else card["point"]
        place["fit_label"] = write_ups.FIT[card["fit"]]
        place["status_label"] = write_ups.STATUS[card["status"]]
        place["mark"] = write_ups.mark(card)
        place["routes"] = []
        for route in card["routes"]:
            row = rows.get(route["name"])
            shown = {key: value for key, value in route.items() if key != "path"}
            shown["grade"] = write_ups.grade(route, pages)
            shown["m"] = {key: value for key, value in row.items() if key not in ("place", "name", "recipe")} if row else None
            place["routes"].append(shown)
        place["loops"] = [{**entry, "m": write_ups.loop(entry, rows)} for entry in card.get("loops", [])]
        places.append(place)
    return {
        "built": built,
        "origin": origin,
        "places": places,
        "walks": [{key: row[key] for key in WALK} for row in (walks or {}).get("walks", [])],
        "walks_built": (walks or {}).get("built"),
        "pages_read": (walks or {}).get("pages_read"),
        "trips": [{key: row[key] for key in TRIP} for row in (trips or {}).get("tracks", [])],
        "far_huts": [far_hut(row, {card["slug"]: write_ups.drive_min(card, measured) for card in cards})
                     for row in (every or {}).get("huts", [])],
        "far_tracks": {url: {key: row[key] for key in FAR_TRACK} for url, row in (every or {}).get("tracks", {}).items()},
        "huts_read": [(every or {}).get("pages_read"), (every or {}).get("others_read")],
        "trips_read": (trips or {}).get("pages_read"),
        "park_tracks": [{key: row[key] for key in PARK_TRACK} for row in (parks or {}).get("tracks", [])],
        "parks": [{key: row[key] for key in PARK} for row in (parks or {}).get("parks", [])],
        "parks_read": (parks or {}).get("built"),
        "parks_edited": (parks or {}).get("layer_edited"),
        "park_statuses": (parks or {}).get("statuses"),
        "status_map": (parks or {}).get("status_map"),
    }


def render(data, template=None):
    """The page with the data put in. `</` is broken up so the data cannot end its own script."""
    template = TEMPLATE.read_text() if template is None else template
    if template.count(GAP) != 1:
        raise ValueError("the template must hold the data gap exactly once")
    packed = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return template.replace(GAP, packed)
