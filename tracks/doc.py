"""DOC's own pages, read as they are served: what a track or hut page says about itself.

DOC's dataset of tracks holds lines, not facts a walker chooses by. The facts are on the site:
every track page names its length, its time and its grade, and every hut page says whether it
must be booked. They sit in the page's HTML inside `<template>` parts and attributes that a
browser turns into the visible summary, so a reader that keeps only visible text sees nothing.
`read()` takes them straight from the HTML.

`build()` lists the activity pages of the chosen regions from DOC's sitemap, fetches them one
by one with a pause, and returns the document that `python3 -m tracks pages` writes to
`base/doc-pages.json`. The site's content is Crown copyright under CC BY 4.0; its robots file
leaves these pages open and closes `/api/`, which is where alert texts come from, so alerts
are not read here. `alerts` on a row is only the count DOC shows on a tile that links to it,
and null when no page that was read carries such a tile.

Fields of a row: `url`, `kind` ("track" or "hut"), `title`, `region`, `place`, `intro`, `lat`,
`lon` (the centre of the page's map, not the start of the track; null on the pages whose map
finds its track by `asset`, DOC's own id of it, with a script), `duration` and `activities`
(DOC's own tags, "Over 4 hours, Overnight"), `read` (the day the page was fetched), and for a
track `distance` and `time` (DOC's words), `km`, `hours` ([low, high]; 24 a day for a time in
days), `way` ("one way", "return", "loop" or null), `grade` (DOC's words, "Grade 4:
Advanced"), `grades` (every grade number in those words) and `grade_n` (the hardest of
them); for a hut `category`, `booking` (DOC's words), `bunks`, `facilities`, `book_url`,
`tracks` (the pages DOC lists as leading to it).

What the figures are worth:

- `km` and `hours` are the first figures on the page. A page that describes several walks
  ("3 hr to the lookout | 5 hr to the summit") gives the first; `time` and `distance` keep all
  the words. Most pages give a time, about half give a length.
- `way` is DOC's own mark beside the length when the page has one, else it is read from the
  words of the time, else from a "Loop" in the title. Null means DOC did not say, not that
  the track is a loop.
- A grade is DOC's judgment of the whole page; one page may cover an easy start and a hard
  end, and then it carries two or three grades. Grade 1 is Easy, 5 is Expert. A "Wheelchair
  accessible short walk" has no number.
"""

import html
import json
import math
import re
import time

from . import base

SITEMAP_URL = "https://www.doc.govt.nz/sitemap.xml"
SITE = "https://www.doc.govt.nz"
PLACES = SITE + "/parks-and-recreation/places-to-go/"
PAUSE_S = 1.2
SAVE_EVERY = 40  # pages between two saves of a long run, so that a run cut short can go on
SHAPE = 2  # raised when a row gains a field, so that older rows are read again
FOLDERS = ("tracks", "huts")  # sub-folders of things-to-do worth reading; campsites and lodges are not
ZERO_WIDTH = dict.fromkeys(map(ord, "\u200b\ufeff"))


def to_wgs84(east, north):
    """(lat, lon) of a point given in NZTM2000, the grid DOC's maps are centred in."""
    a, f = 6378137.0, 1 / 298.257222101
    k0, lon0, east0, north0 = 0.9996, math.radians(173.0), 1600000.0, 10000000.0
    e2 = 2 * f - f * f
    n = f / (2 - f)
    # footpoint latitude from the meridian distance
    g = a * (1 - n) * (1 - n * n) * (1 + 9 * n ** 2 / 4 + 225 * n ** 4 / 64) * math.radians(1)
    sigma = math.radians((north - north0) / k0 / g)
    foot = (sigma + (3 * n / 2 - 27 * n ** 3 / 32) * math.sin(2 * sigma)
            + (21 * n ** 2 / 16 - 55 * n ** 4 / 32) * math.sin(4 * sigma)
            + (151 * n ** 3 / 96) * math.sin(6 * sigma) + (1097 * n ** 4 / 512) * math.sin(8 * sigma))
    sin, tan = math.sin(foot), math.tan(foot)
    rho = a * (1 - e2) / (1 - e2 * sin * sin) ** 1.5
    nu = a / math.sqrt(1 - e2 * sin * sin)
    psi, x, t2 = nu / rho, (east - east0) / (k0 * nu), tan * tan
    lat = foot - tan / (k0 * rho) * (east - east0) * (
        x / 2
        - x ** 3 / 24 * (-4 * psi ** 2 + 9 * psi * (1 - t2) + 12 * t2)
        + x ** 5 / 720 * (8 * psi ** 4 * (11 - 24 * t2) - 12 * psi ** 3 * (21 - 71 * t2)
                          + 15 * psi ** 2 * (15 - 98 * t2 + 15 * t2 ** 2) + 180 * psi * (5 * t2 - 3 * t2 ** 2)
                          + 360 * t2 ** 2)
        - x ** 7 / 40320 * (1385 + 3633 * t2 + 4095 * t2 ** 2 + 1575 * t2 ** 3))
    lon = lon0 + (x - x ** 3 / 6 * (psi + 2 * t2)
                  + x ** 5 / 120 * (-4 * psi ** 3 * (1 - 6 * t2) + psi ** 2 * (9 - 68 * t2) + 72 * psi * t2 + 24 * t2 ** 2)
                  - x ** 7 / 5040 * (61 + 662 * t2 + 1320 * t2 ** 2 + 720 * t2 ** 3)) / math.cos(foot)
    return round(math.degrees(lat), 5), round(math.degrees(lon), 5)


def listed(sitemap, regions):
    """The addresses of activity pages in the given regions, from the text of DOC's sitemap."""
    found = []
    for url in re.findall(r"<loc>([^<]+)</loc>", sitemap):
        if not url.startswith(PLACES) or "/things-to-do/" not in url:
            continue
        if url[len(PLACES):].split("/")[0] not in regions:
            continue
        tail = url.split("/things-to-do/")[1].strip("/").split("/")
        if tail == [""] or len(tail) > 2 or (len(tail) == 2 and tail[0] not in FOLDERS):
            continue
        found.append(url)
    return sorted(set(found))


def text(fragment):
    """A piece of HTML as plain text on one line."""
    plain = html.unescape(re.sub(r"<[^>]+>", " ", fragment)).translate(ZERO_WIDTH)
    return re.sub(r"\s+", " ", plain).strip()


def first(pattern, page):
    found = re.search(pattern, page, re.S)
    return text(found.group(1)) if found else None


def clauses(words):
    """DOC's words cut where it lists several walks: "1 hr to the hut | 3 hr return" -> two pieces."""
    return [piece.strip() for piece in re.split(r"[|;,(]", words or "") if piece.strip()]


def first_time(words):
    """(hours, the piece they were read from) for the first piece of DOC's words that holds a time."""
    for piece in clauses(words):
        if span(piece):
            return span(piece), piece
    return None, None


def span(words):
    """DOC's time in hours as [low, high]: "3–5 hr one way" -> [3, 5]. None when it is not a time."""
    words = re.sub(r"[–—]|\bto\b(?=\s*\d)", "-", (words or "").lower())
    unit = r"(hr|hrs|hour|hours|h|min|mins|minutes|day|days)\b"
    size = {"h": 1.0, "m": 1 / 60, "d": 24.0}
    both = re.search(rf"(\d+(?:\.\d+)?)\s*-\s*(\d+(?:\.\d+)?)\s*{unit}", words)
    if both:
        scale = size[both.group(3)[0]]
        return [round(float(both.group(1)) * scale, 2), round(float(both.group(2)) * scale, 2)]
    times = []
    for hours, minutes, alone in re.findall(
            r"(\d+(?:\.\d+)?)\s*(?:hr|hrs|hour|hours|h)\b(?:\s*(\d+)\s*(?:min|mins|minutes)\b)?|(\d+)\s*(?:min|mins|minutes)\b",
            words):
        times.append(float(hours) + int(minutes or 0) / 60 if hours else int(alone) / 60)
    days = re.search(r"(\d+)\s*days?\b", words)
    if not times and days:
        times = [int(days.group(1)) * 24.0]
    if not times:
        return None
    return [round(min(times[:2]), 2), round(max(times[:2]), 2)]


def way(*words):
    """Whether DOC's figures are for one way, there and back, or a loop."""
    joined = " ".join(w.lower() for w in words if w)
    for word, answer in (("loop", "loop"), ("circuit", "loop"), ("return", "return"), ("one way", "one way"), ("one-way", "one way")):
        if word in joined:
            return answer
    return None


def read(page, url, today=None):
    """One page as a row, or None when it is neither a track nor a hut."""
    parts = url[len(PLACES):].strip("/").split("/")
    row = {
        "url": url,
        "kind": None,
        "title": first(r"<doc-page-title[^>]*>(.*?)</doc-page-title>", page),
        "region": parts[0],
        "place": parts[2] if len(parts) > 2 and parts[1] == "places" else None,
        "intro": first(r"<doc-introduction-text>(.*?)</doc-introduction-text>", page),
        "lat": None, "lon": None,
        "duration": first(r'<meta property="idio:Duration" content="([^"]*)"', page),
        "activities": first(r'<meta property="idio:Activities" content="([^"]*)"', page),
        "read": today,
        "alerts": None,
    }
    centre = re.search(r'<doc-map[^>]*\bextent="([\d.]+),([\d.]+),2193', page)
    if centre:
        row["lat"], row["lon"] = to_wgs84(float(centre.group(1)), float(centre.group(2)))
    asset = re.search(r'<doc-map[^>]*\bsearch-data="[^":]*:([0-9a-f-]{36})"', page)
    if 'category-name="HutCategory"' in page:
        row["kind"] = "hut"
        facilities = re.search(r"header=\"Facilities\"\s+:categories='([^']*)'", page)
        bunks = first(r'icon="bunk-beds">.*?<span>(.*?)</span>', page)
        book = re.search(r'<doc-call-to-action[^>]*\blink="(https://bookings\.doc\.govt\.nz[^"]*)"', page)
        row.update({
            "category": first(r'category-name="HutCategory".*?<a[^>]*>(.*?)</a>', page),
            "booking": first(r'header="Bookings".*?<template #description>(.*?)</template>', page),
            "bunks": base.bunks(bunks),
            "facilities": [f["description"] for f in json.loads(html.unescape(facilities.group(1)))] if facilities else [],
            "book_url": html.unescape(book.group(1)) if book else None,
            "tracks": sorted({SITE + link for link in re.findall(r'<doc-park-rec-link-tile link="(/[^"]+)"', page)}),
        })
        return row
    grade = first(r'track-categories/">(.*?)</a>', page)
    words = first(r'<meta property="idio:Completiontime" content="([^"]*)"', page)
    if not grade and not words:
        return None
    marked = re.search(r'category-name="DistanceType"\s+icon="([^"]*)"[^>]*>\s*<template #description>(.*?)</template>', page, re.S)
    plain = first(r'icon="distance">\s*<template #description>(.*?)</template>', page)
    distance = text(marked.group(2)) if marked else plain
    number = re.search(r"(\d+(?:\.\d+)?)\s*(km|m)\b", distance or "")
    levels = sorted({int(n) for n in re.findall(r"Grade (\d)", grade or "")})
    hours, piece = first_time(words)
    row.update({
        "kind": "track",
        "asset": asset.group(1) if asset else None,
        "distance": distance,
        "km": None if not number else float(number.group(1)) if number.group(2) == "km" else float(number.group(1)) / 1000,
        "time": words,
        "hours": hours,
        "way": way(marked.group(1) if marked else None) or way(piece, distance) or way(row["title"] if "loop" in (row["title"] or "").lower() else None),
        "grade": grade,
        "grades": levels,
        "grade_n": levels[-1] if levels else None,
    })
    return row


def tiles(page):
    """{address: alert count} for every tile on a page that links to another activity page."""
    counts = {}
    for link, body in re.findall(r'<doc-park-rec-link-tile link="(/[^"]+)"(.*?)</doc-park-rec-link-tile>', page, re.S):
        alert = re.search(r'<doc-alert alerts="(\d+)"', body)
        counts[SITE + link] = int(alert.group(1)) if alert else 0
    return counts


def regions_of(sitemap):
    """Every region name the sitemap has activity pages for."""
    return sorted({url[len(PLACES):].split("/")[0] for url in re.findall(r"<loc>([^<]+)</loc>", sitemap)
                   if url.startswith(PLACES) and "/things-to-do/" in url})


def build(regions, today, known=None, report=None, save=None, fresh=False):
    """The whole pages document for the given regions ("all" among them means every region).

    `known` is the document as it stands: its rows are kept and only the pages it lacks are
    fetched, unless `fresh` asks for everything again or its rows are of an older shape.
    `save` is called with the document so far every `SAVE_EVERY` pages; `report` with a line.
    """
    usable = bool(known) and known.get("shape") == SHAPE and not fresh
    kept = {row["url"]: row for row in known["rows"]} if usable else {}
    skipped = set(known.get("not_walks", [])) if usable else set()
    sitemap = base.get_text(SITEMAP_URL)
    regions = set(regions_of(sitemap)) if "all" in regions else set(regions)
    urls = listed(sitemap, regions)
    rows, seen, fetched = [], {}, 0

    def document():
        for row in rows:
            if row["url"] in seen:
                row["alerts"] = max(seen[row["url"]], row["alerts"] or 0)
        return {
            "built": today,
            "shape": SHAPE,
            "regions": sorted(regions),
            "sources": {"pages": "Department of Conservation website, Crown copyright, CC BY 4.0"},
            "rows": rows + [kept[url] for url in urls[len(done):] if url in kept],
            "not_walks": sorted(skipped),
        }

    done = []
    for url in urls:
        done.append(url)
        if url in kept:
            rows.append(kept[url])
            continue
        if url in skipped:
            continue
        time.sleep(PAUSE_S)
        try:
            page = base.get_text(url)
        except Exception as problem:  # one dead page must not lose the other thousands
            if report:
                report(f"skipped {url}: {problem}")
            continue
        row = read(page, url, today)
        if row:
            rows.append(row)
        else:
            skipped.add(url)
        for link, count in tiles(page).items():
            seen[link] = max(count, seen.get(link, 0))
        fetched += 1
        if fetched % SAVE_EVERY == 0:
            if save:
                save(document())
            if report:
                report(f"{len(done)}/{len(urls)}")
    return document()
