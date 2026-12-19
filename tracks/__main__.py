"""Command line: `base` and `routes` rebuild the measured data, `reach` lists what passes the profile,
`cards` and `page` build the two readable pages."""

import argparse
import datetime
import json
import pathlib

from . import base
from . import cards
from . import page
from . import profile as profiles
from . import reach
from . import routes

ROOT = pathlib.Path(__file__).resolve().parent.parent
BASE_FILE = ROOT / "base" / "doc-huts.json"
BOOKABLE_FILE = ROOT / "base" / "doc-bookable.json"
PLACES = ROOT / "places"
ROUTES_FILE = ROOT / "base" / "routes.json"
PAGE_FILE = ROOT / "docs" / "index.html"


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


def cmd_routes(_):
    huts = json.loads(BASE_FILE.read_text())["huts"]
    doc = routes.build(cards.load(PLACES), huts, profile(), datetime.date.today().isoformat())
    ROUTES_FILE.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")) + "\n")
    print(f"{len(doc['routes'])} routes written to {ROUTES_FILE.relative_to(ROOT)}")


def measured():
    return json.loads(ROUTES_FILE.read_text())["routes"]


def cmd_cards(_):
    loaded = cards.load(PLACES)
    (PLACES / "README.md").write_text(cards.render(loaded, measured()))
    print(f"{len(loaded)} cards written to places/README.md")


def cmd_page(_):
    huts = json.loads(BASE_FILE.read_text())["huts"]
    built = json.loads(ROUTES_FILE.read_text())["built"]
    data = page.document(cards.load(PLACES), measured(), huts, built)
    PAGE_FILE.parent.mkdir(exist_ok=True)
    PAGE_FILE.write_text(page.render(data))
    print(f"{len(data['places'])} places written to {PAGE_FILE.relative_to(ROOT)}")


def main():
    parser = argparse.ArgumentParser(prog="tracks")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("base", help="download DOC huts and work out driving times").set_defaults(run=cmd_base)
    listing = commands.add_parser("reach", help="list huts that pass the profile within the driving limit")
    listing.add_argument("--minutes", type=int, help="driving limit; default is the profile's one-night limit")
    listing.add_argument("--all", action="store_true", help="include huts that take no bookings")
    listing.set_defaults(run=cmd_reach)
    commands.add_parser("routes", help="measure the card routes: length, climb, drive to the start").set_defaults(run=cmd_routes)
    commands.add_parser("cards", help="build places/README.md from the cards").set_defaults(run=cmd_cards)
    commands.add_parser("page", help="build docs/index.html: map, filters, comparison").set_defaults(run=cmd_page)
    args = parser.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
