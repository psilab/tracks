"""Command line: `base`, `pages`, `others`, `huts`, `routes`, `walks`, `trips` and `parks` rebuild the
machine-made data, `reach` lists the huts that pass the profile, `cards` and `page` build the two
readable pages."""

import argparse
import datetime
import json
import pathlib

from . import base
from . import cards
from . import doc
from . import huts as hut_list
from . import others
from . import page
from . import parks
from . import profile as profiles
from . import reach
from . import routes
from . import trips
from . import walks

ROOT = pathlib.Path(__file__).resolve().parent.parent
BASE_FILE = ROOT / "base" / "doc-huts.json"
BOOKABLE_FILE = ROOT / "base" / "doc-bookable.json"
PLACES = ROOT / "places"
ROUTES_FILE = ROOT / "base" / "routes.json"
PAGE_FILE = ROOT / "docs" / "index.html"
PAGES_FILE = ROOT / "base" / "doc-pages.json"
WALKS_FILE = ROOT / "base" / "walks.json"
TRIPS_FILE = ROOT / "base" / "trips.json"
OTHERS_FILE = ROOT / "base" / "other-huts.json"
HUTS_FILE = ROOT / "base" / "huts.json"
PARKS_FILE = ROOT / "base" / "parks.json"
# DOC's regions a car reaches from Auckland in about three hours; the rest of the country is for trips by air.
NEAR = ("northland", "auckland", "coromandel", "waikato", "bay-of-plenty", "central-north-island")


def profile():
    return profiles.load(ROOT)


def cmd_base(_):
    doc = base.build(profile(), datetime.date.today().isoformat())
    BASE_FILE.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n")
    print(f"{len(doc['huts'])} huts written to {BASE_FILE.relative_to(ROOT)}")


def cmd_reach(args):
    who = profile()
    limit = args.minutes or who["drive_max_min"]["one_night"]
    listed = json.loads(BOOKABLE_FILE.read_text())
    bookable = {entry["id"]: entry for entry in listed["huts"]}
    only_bookable = who["sleep"]["booking_only"] and not args.all
    huts = json.loads(BASE_FILE.read_text())["huts"]
    for h in reach.within(huts, limit, bookable if only_bookable else None):
        state = "" if h["open"] else "  CLOSED"
        booked = "booked" if h["id"] in bookable else "      "
        print(f"{h['drive_min']:>4} min  {booked}  {h['category']:<16} {h['bunks']:>3} bunks  {h['name']}{state}")
    print(f"Booking checked {listed['checked']} for: {', '.join(listed['regions'])}.")


def cmd_pages(args):
    target = pathlib.Path(args.out) if args.out else PAGES_FILE
    known = json.loads(target.read_text()) if target.exists() else None
    regions = set(args.regions) | set((known or {}).get("regions", NEAR))

    def save(found):
        target.write_text(json.dumps(found, ensure_ascii=False, indent=0) + "\n")

    found = doc.build(regions, datetime.date.today().isoformat(), known, fresh=args.fresh, save=save,
                      report=lambda line: print(line, flush=True))
    save(found)
    kinds = [row["kind"] for row in found["rows"]]
    print(f"{kinds.count('track')} tracks and {kinds.count('hut')} huts written to {target}")


def cmd_routes(_):
    huts = json.loads(BASE_FILE.read_text())["huts"]
    known = json.loads(ROUTES_FILE.read_text()) if ROUTES_FILE.exists() else None
    doc = routes.build(cards.load(PLACES), huts, profile(), datetime.date.today().isoformat(), known)
    ROUTES_FILE.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")) + "\n")
    print(f"{len(doc['routes'])} routes written to {ROUTES_FILE.relative_to(ROOT)}")


def cmd_walks(_):
    found = walks.build(json.loads(PAGES_FILE.read_text()), profile(), datetime.date.today().isoformat(), NEAR)
    WALKS_FILE.write_text(json.dumps(found, ensure_ascii=False, indent=0) + "\n")
    print(f"{len(found['walks'])} walks written to {WALKS_FILE.relative_to(ROOT)}")


def cmd_trips(_):
    found = trips.build(json.loads(PAGES_FILE.read_text()), profile(), datetime.date.today().isoformat())
    TRIPS_FILE.write_text(json.dumps(found, ensure_ascii=False, indent=0) + "\n")
    print(f"{len(found['tracks'])} tracks of several days written to {TRIPS_FILE.relative_to(ROOT)}")


def cmd_others(args):
    raw = pathlib.Path(args.raw) if args.raw else None
    if raw:
        raw.mkdir(parents=True, exist_ok=True)
    found = others.build(datetime.date.today().isoformat(), raw, report=lambda line: print(line, flush=True))
    OTHERS_FILE.write_text(json.dumps(found, ensure_ascii=False, indent=0) + "\n")
    print(f"{len(found['huts'])} huts DOC does not run written to {OTHERS_FILE.relative_to(ROOT)}")


def cmd_huts(_):
    found = hut_list.build(json.loads(PAGES_FILE.read_text()), json.loads(OTHERS_FILE.read_text()), profile(),
                           datetime.date.today().isoformat(), cards.load(PLACES))
    HUTS_FILE.write_text(json.dumps(found, ensure_ascii=False, indent=0) + "\n")
    print(f"{len(found['huts'])} huts written to {HUTS_FILE.relative_to(ROOT)}")


def cmd_parks(args):
    raw = pathlib.Path(args.raw) if args.raw else None
    if raw:
        raw.mkdir(parents=True, exist_ok=True)
    layer, heights = parks.read(raw, args.fresh, report=lambda line: print(line, flush=True))
    found = parks.build(layer, heights, profile(), datetime.date.today().isoformat())
    PARKS_FILE.write_text(parks.packed(found))
    print(f"{len(found['tracks'])} tracks in {len(found['parks'])} regional parks written to {PARKS_FILE.relative_to(ROOT)}")


def measured():
    return json.loads(ROUTES_FILE.read_text())["routes"]


def pages():
    """{address: row} of the pages base."""
    return {row["url"]: row for row in json.loads(PAGES_FILE.read_text())["rows"]}


def cmd_cards(_):
    loaded = cards.load(PLACES)
    (PLACES / "README.md").write_text(cards.render(loaded, measured(), pages()))
    print(f"{len(loaded)} cards written to places/README.md")


def cmd_page(_):
    huts = json.loads(BASE_FILE.read_text())["huts"]
    routed = json.loads(ROUTES_FILE.read_text())
    day_walks = json.loads(WALKS_FILE.read_text()) if WALKS_FILE.exists() else None
    far = json.loads(TRIPS_FILE.read_text()) if TRIPS_FILE.exists() else None
    every = json.loads(HUTS_FILE.read_text()) if HUTS_FILE.exists() else None
    park_tracks = json.loads(PARKS_FILE.read_text()) if PARKS_FILE.exists() else None
    data = page.document(cards.load(PLACES), measured(), huts, routed["built"], pages(), day_walks, far, every,
                         origin=routed["origin"], parks=park_tracks)
    PAGE_FILE.parent.mkdir(exist_ok=True)
    PAGE_FILE.write_text(page.render(data))
    print(f"{len(data['places'])} places, {len(data['walks'])} walks, {len(data['park_tracks'])} park tracks, "
          f"{len(data['trips'])} long tracks and {len(data['far_huts'])} huts across the country written to "
          f"{PAGE_FILE.relative_to(ROOT)}")


def main():
    parser = argparse.ArgumentParser(prog="tracks")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("base", help="download DOC huts and work out driving times").set_defaults(run=cmd_base)
    listing = commands.add_parser("reach", help="list huts that pass the profile within the driving limit")
    listing.add_argument("--minutes", type=int, help="driving limit; default is the profile's one-night limit")
    listing.add_argument("--all", action="store_true", help="include huts that take no bookings")
    listing.set_defaults(run=cmd_reach)
    reading = commands.add_parser("pages", help="read DOC's track and hut pages: grade, length, time, booking")
    reading.add_argument("regions", nargs="*", help="DOC region names as in its addresses, or all, to add to the ones already read")
    reading.add_argument("--fresh", action="store_true", help="read every page again, not only the missing ones")
    reading.add_argument("--out", help="write here and not to base/doc-pages.json: a long run saves as it goes, half-done")
    reading.set_defaults(run=cmd_pages)
    commands.add_parser("routes", help="measure the card routes: length, climb, drive to the start").set_defaults(run=cmd_routes)
    commands.add_parser("walks", help="list DOC's day walks within reach, with a rough drive to each").set_defaults(run=cmd_walks)
    commands.add_parser("trips", help="list tracks of several days, country-wide").set_defaults(run=cmd_trips)
    reading = commands.add_parser("others", help="read from Hut Bagger the huts DOC does not run: one slow pass, half an hour")
    reading.add_argument("--raw", help="a folder outside the repository to keep each answer in and read it back from")
    reading.set_defaults(run=cmd_others)
    commands.add_parser("huts", help="list every hut in the country, with a rough drive to the ones on the North Island").set_defaults(run=cmd_huts)
    reading = commands.add_parser("parks", help="read Auckland Council's map layer: the tracks of the regional parks, open or closed")
    reading.add_argument("--raw", help="a folder outside the repository to keep the layer and the heights in and read them back from")
    reading.add_argument("--fresh", action="store_true", help="read the layer again even when the folder holds it: statuses change")
    reading.set_defaults(run=cmd_parks)
    commands.add_parser("cards", help="build places/README.md from the cards").set_defaults(run=cmd_cards)
    commands.add_parser("page", help="build docs/index.html: map, filters, comparison").set_defaults(run=cmd_page)
    args = parser.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
