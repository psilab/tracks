"""Huts DOC does not run: club, station and private huts, from Hut Bagger's list.

`build()` asks hutbagger.co.nz for the huts it files as "Private Hut", then for its own
record of each, and returns the document that `python3 -m tracks others` writes to
`base/other-huts.json`. The site publishes no robots file and its terms say nothing about
automated reading or reuse; the walkers chose to read it without asking. It is one person's
site, so the reading is one slow pass: a call every `PAUSE_S` seconds under a plain client
name, about half an hour for the country. Do not run it more often than the list changes.

What is kept and what is not:

- Kept: facts about the hut. Its name, where it stands, how many it sleeps, what land it is
  on, and the address of its page on Hut Bagger.
- Not kept: anything a member wrote or shot. The note about the hut, comments, photographs,
  ratings, and the names of the people who added or visited it never reach this repository.
- The note is where the site says how a hut is used, so it is read and boiled down to
  `says`, a few flags found by key words, and `links`, the web addresses it gives. A flag is
  a hint that the note speaks of something, not a finding: "permission" is flagged whether
  the note says it is needed or not. The note itself is a click away on Hut Bagger.

`says` holds any of: "book" (the note speaks of booking, reserving, renting or hiring it, and
not to say it cannot be done), "ask" (of permission), "locked", "members" (members only or
membership), "open" (unlocked or open to the public), "fee" (money), "ruin" (derelict, burnt
or gone), "staff" (a hut for workers, not for visitors). An address with "@" in it is
somebody's mailbox, not a web page, and is not kept.

`raw`, when given, is a folder outside the repository where every answer is saved as it
comes and read back on the next run, so the parsing can be reworked without asking again.

Fields of a row: `slug`, `url`, `name`, `park`, `region`, `island`, `bunks`, `elevation`,
`lat`, `lon`, `says`, `links`.
"""

import json
import re
import subprocess
import time

API = "https://hutbagger.co.nz/api/"
PAGE = "https://hutbagger.co.nz/huts/"
AGENT = "hut-list-builder"
PRIVATE = 8  # the site's own number for the category it calls "Private Hut"
PAUSE_S = 2.5
GIVE_UP = 8  # failed calls in a row before the run stops: the site is down or says no

SAYS = (
    ("book", r"\bbook(?:ing|ings|ed|able)\b|\b(?:to|can|must|please) book\b|\bbook (?:online|ahead|in advance|through|via|with|at|by|a bunk|the hut)\b|\breserv(?:e|ed|ation|ations)\b|\brent(?:ed|ing|al)?\b|\bfor hire\b|\bhired?\b"),
    ("ask", r"\bpermission\b|\bpermit\b"),
    ("locked", r"(?<!un)\blocked\b|\bkey\b|\bcombination\b"),
    ("members", r"\bmembers? only\b|\bclub members\b|\bfor members\b|\bmembership\b"),
    ("open", r"\bunlocked\b|\bopen to (?:the )?public\b|\bpublic (?:use|access)\b|\bfree to use\b"),
    ("fee", r"\$\s?\d|\bfees?\b|\bkoha\b|\bdonation\b|\bper night\b"),
    ("ruin", r"\bderelict\b|\bruins?\b|\bcollapsed\b|\bburnt? down\b|\bdemolished\b|\bunfit\b|\bno longer (?:exists|there|standing)\b"),
    ("staff", r"\bstaff\b|\bworkers\b|\bcontractors\b|\bnot (?:for|open to|available to) (?:the )?public\b|\baccess is (?:restricted|limited)\b"),
)
LINK = re.compile(r"(?:https?://|www\.)[^\s<>\"')\]]+", re.I)
NOT = re.compile(r"\b(?:not|cannot|can't|isn't|never|no longer|no)\s+(?:be\s+|available\s+(?:for|to)\s+)?"
                 r"(?:book\w*|reserv\w*|rent\w*|(?:for\s+)?hire\w*|open to|the public)", re.I)


def island_at(lat, lon):
    """Which island a point is on: "north", "south", "stewart" or "chatham"."""
    if lon < 0 or lon > 180:
        return "chatham"
    if lat < -46.63 and lon < 168.3:
        return "stewart"
    if lat < -41.7 or (lat < -40.4 and lon < 174.5):
        return "south"
    return "north"


def says(note):
    """The flags a note raises, in the order of `SAYS`."""
    text = note or ""
    plain = NOT.sub(" ", text)  # "not bookable" and "not open to the public" must not raise "book" and "open"
    return [name for name, pattern in SAYS if re.search(pattern, text if name == "staff" else plain, re.I)]


def links(note):
    """The web addresses a note gives, each once, as written but with a scheme."""
    found = []
    for hit in LINK.findall(note or ""):
        address = hit.rstrip(".,;:!?")
        if "@" in address:
            continue
        if not address.lower().startswith("http"):
            address = "https://" + address
        if address not in found:
            found.append(address)
    return found


def row(hut):
    """One hut of Hut Bagger's in this project's shape: facts only."""
    lat, lon = round(float(hut["location"]["lat"]), 5), round(float(hut["location"]["long"]), 5)
    return {
        "slug": hut["url"],
        "url": PAGE + hut["url"],
        "name": hut["name"].strip(),
        "park": (hut.get("park") or "").strip() or None,
        "region": (hut.get("region") or "").strip() or None,
        "island": island_at(lat, lon),
        "bunks": hut.get("bunks") or None,
        "elevation": hut.get("elevation") or None,
        "lat": lat,
        "lon": lon,
        "says": says(hut.get("notes")),
        "links": links(hut.get("notes")),
    }


def ask(path):
    """One call to the site's data address, after the pause. None when it fails."""
    time.sleep(PAUSE_S)
    done = subprocess.run(["curl", "-sS", "--fail", "--max-time", "40", "-A", AGENT, "-H", "Accept: application/json",
                           API + path], capture_output=True, text=True)
    if done.returncode != 0:
        return None
    try:
        json.loads(done.stdout)
    except ValueError:
        return None
    return done.stdout


def record(slug, raw=None):
    """Hut Bagger's record of one hut, from `raw` when it is there, else from the site."""
    kept = raw / f"{slug}.json" if raw else None
    if kept and kept.exists():
        return json.loads(kept.read_text())["hut"]
    answer = ask(f"huts/{slug}")
    if answer is None:
        return None
    if kept:
        kept.write_text(answer)
    return json.loads(answer)["hut"]


def build(today, raw=None, report=lambda line: None):
    """The whole document. Stops with an error when the site keeps failing."""
    listed = ask(f"huts?category={PRIVATE}&show=all&display=map")
    if listed is None:
        raise RuntimeError("Hut Bagger did not give its list")
    huts, failed = [], 0
    names = [hut for hut in json.loads(listed)["huts"] if not hut.get("removed")]
    for at, entry in enumerate(names, 1):
        hut = record(entry["url"], raw)
        if hut is None:
            failed += 1
            report(f"no answer for {entry['url']}")
            if failed >= GIVE_UP:
                raise RuntimeError("Hut Bagger keeps failing; stopped")
            continue
        failed = 0
        if not hut.get("removed"):
            huts.append(row(hut))
        if at % 50 == 0:
            report(f"{at}/{len(names)}")
    huts.sort(key=lambda hut: (hut["island"], hut["region"] or "", hut["name"]))
    return {
        "built": today,
        "sources": {"huts": "Hut Bagger NZ, hutbagger.co.nz: its list of huts that DOC does not run"},
        "huts": huts,
    }
