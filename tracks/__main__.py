"""Command line: `python3 -m tracks base` rebuilds the base, `python3 -m tracks reach` prints it."""

import argparse
import datetime
import json
import pathlib

from . import base
from . import profile as profiles

ROOT = pathlib.Path(__file__).resolve().parent.parent
BASE_FILE = ROOT / "base" / "doc-huts.json"


def profile():
    return profiles.load(ROOT)


def cmd_base(_):
    doc = base.build(profile(), datetime.date.today().isoformat())
    BASE_FILE.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n")
    print(f"{len(doc['huts'])} huts written to {BASE_FILE.relative_to(ROOT)}")


def cmd_reach(args):
    limit = args.minutes or profile()["drive_max_min"]["one_night"]
    for h in json.loads(BASE_FILE.read_text())["huts"]:
        if h["ferry"] or h["drive_min"] is None or h["drive_min"] > limit:
            continue
        if not h["bunks"]:
            continue
        state = "" if h["open"] else "  CLOSED"
        print(f"{h['drive_min']:>4} min  {h['category']:<16} {h['bunks']:>3} bunks  {h['name']}{state}")


def main():
    parser = argparse.ArgumentParser(prog="tracks")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("base", help="download DOC huts and work out driving times").set_defaults(run=cmd_base)
    reach = commands.add_parser("reach", help="list huts with bunks within the driving limit")
    reach.add_argument("--minutes", type=int, help="driving limit; default is the profile's one-night limit")
    reach.set_defaults(run=cmd_reach)
    args = parser.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
