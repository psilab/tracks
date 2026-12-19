"""The page: `docs/index.html`, a map, filters and a side-by-side comparison of the cards.

`python3 -m tracks page` writes it from the cards, `base/routes.json` and the hut positions of
the base. Everything the page shows is inside the file; from the network it takes only the map
library and the map tiles. `page.html` beside this module is the page with a gap for the data.
"""

import json
import pathlib

from . import cards as write_ups

TEMPLATE = pathlib.Path(__file__).with_name("page.html")
GAP = "/*DATA*/"


def document(cards, measured, huts, built):
    """What the page needs, as one object."""
    spots = {h["id"]: [h["lat"], h["lon"]] for h in huts}
    places = []
    for card in write_ups.ordered(cards, measured):
        rows = write_ups.figures(card, measured)
        place = {key: value for key, value in card.items() if key not in ("routes", "point", "doc_id")}
        place["point"] = spots[card["doc_id"]] if card["doc_id"] else card["point"]
        place["fit_label"] = write_ups.FIT[card["fit"]]
        place["status_label"] = write_ups.STATUS[card["status"]]
        place["routes"] = []
        for route in card["routes"]:
            row = rows.get(route["name"])
            shown = {key: value for key, value in route.items() if key != "path"}
            shown["m"] = {key: value for key, value in row.items() if key not in ("place", "name")} if row else None
            place["routes"].append(shown)
        places.append(place)
    return {"built": built, "places": places}


def render(data, template=None):
    """The page with the data put in. `</` is broken up so the data cannot end its own script."""
    template = TEMPLATE.read_text() if template is None else template
    if template.count(GAP) != 1:
        raise ValueError("the template must hold the data gap exactly once")
    packed = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return template.replace(GAP, packed)
