"""The machine-made base: every DOC hut near the origin, with a rough driving time.

`build()` reads DOC's open huts dataset, keeps the huts within `REACH_KM` of the origin in
`profile.json` as the crow flies, asks a public router for the driving time to each, and returns
the document that `python3 -m tracks base` writes to `base/doc-huts.json`. That document names
the origin and leaves its coordinates out: the real one is private (see `profile.py`).

What a row is worth:

- `drive_min` is the time to the point on the road network nearest the hut, not to the car park
  the track starts from. A hut across a ridge or a strait from that point is wrong by a lot.
  It sorts candidates; the real figure belongs in the place's own card.
- `road_km` is the straight line from that road point to the hut: a hint at the walk in, no more.
- `ferry` is true when the router's route crawls (see `FERRY_KMH`), which is how a sea crossing
  shows up. Islands the router reaches by snapping across the water are not caught.
- The dataset says nothing about booking. Whether a hut can be booked is established by hand.

Fields of a row: `id` (DOC's asset code), `name`, `category`, `open`, `bunks`, `facilities`,
`lat`, `lon`, `straight_km`, `drive_min`, `drive_km`, `road_km`, `ferry`.
"""

import json
import math
import re
import subprocess
import time
import urllib.parse

HUTS_URL = (
    "https://services1.arcgis.com/3JjYDyG3oajxU6HO/arcgis/rest/services/"
    "DOC_Huts_Open_Data/FeatureServer/0/query"
)
ROUTER_URL = "https://router.project-osrm.org/table/v1/driving/"
AGENT = "hut-list-builder"

REACH_KM = 300  # as the crow flies; generous, the driving time does the real cut
ROUTER_BATCH = 80  # the public router takes 100 points a call
ROUTER_PAUSE_S = 1.5  # it asks for no more than a call a second
FERRY_KMH = 15  # a route slower than this on average includes waiting for a boat


def get_json(url):
    """Fetch a URL with curl. The system Python on macOS cannot shake hands with every host."""
    done = subprocess.run(
        ["curl", "-sS", "--fail", "--max-time", "90", "-A", AGENT, url],
        capture_output=True, text=True, check=True,
    )
    return json.loads(done.stdout)


def straight_km(a, b):
    """Great-circle distance between two (lat, lon) points."""
    lat1, lat2 = math.radians(a[0]), math.radians(b[0])
    dlat, dlon = lat2 - lat1, math.radians(b[1] - a[1])
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(h))


def bunks(text):
    """`"80 each"` -> 80. None when DOC gives no number."""
    found = re.match(r"\s*(\d+)", text or "")
    return int(found.group(1)) if found else None


def hut(feature):
    """One row of DOC's dataset in this project's shape, before any distance is known."""
    a, g = feature["attributes"], feature["geometry"]
    return {
        "id": a["FlocID"],
        "name": (a["TechObjectName"] or "").strip(),
        "category": a["SubObjectType"],
        "open": a["CharValue2"] == "OPEN",
        "bunks": bunks(a["CharValue4"]),
        "facilities": [f.strip() for f in (a["CharValue3"] or "").split(",") if f.strip()],
        "lat": round(g["y"], 5),
        "lon": round(g["x"], 5),
    }


def is_ferry(drive_min, drive_km):
    """True when the route's average speed says part of it is a boat."""
    if not drive_min or drive_km is None:
        return False
    return drive_km / (drive_min / 60) < FERRY_KMH


def fetch_huts():
    """Every row of DOC's huts dataset, paged, in WGS84."""
    rows, offset = [], 0
    while True:
        query = urllib.parse.urlencode({
            "where": "1=1", "outFields": "*", "outSR": 4326, "f": "json",
            "orderByFields": "OBJECTID", "resultOffset": offset,
        })
        page = get_json(f"{HUTS_URL}?{query}")
        rows += page["features"]
        if not page.get("exceededTransferLimit"):
            return rows
        offset = len(rows)


def drive(origin, huts):
    """Add `drive_min`, `drive_km`, `road_km` and `ferry` to each hut, in place."""
    start = f"{origin['lon']},{origin['lat']}"
    for at in range(0, len(huts), ROUTER_BATCH):
        if at:
            time.sleep(ROUTER_PAUSE_S)
        batch = huts[at:at + ROUTER_BATCH]
        points = ";".join([start] + [f"{h['lon']},{h['lat']}" for h in batch])
        table = get_json(f"{ROUTER_URL}{points}?sources=0&annotations=duration,distance")
        if table.get("code") != "Ok":
            raise RuntimeError(f"router: {table.get('code')} {table.get('message', '')}")
        rows = zip(batch, table["durations"][0][1:], table["distances"][0][1:],
                   table["destinations"][1:])
        for h, seconds, metres, snapped in rows:
            h["drive_min"] = None if seconds is None else round(seconds / 60)
            h["drive_km"] = None if metres is None else round(metres / 1000)
            h["road_km"] = round(snapped["distance"] / 1000, 1)
            h["ferry"] = is_ferry(h["drive_min"], h["drive_km"])


def near(huts, origin, reach_km=REACH_KM):
    """The huts within reach of the origin as the crow flies, nearest first."""
    here = (origin["lat"], origin["lon"])
    kept = []
    for h in huts:
        km = straight_km(here, (h["lat"], h["lon"]))
        if km <= reach_km:
            kept.append({**h, "straight_km": round(km)})
    return sorted(kept, key=lambda h: h["straight_km"])


def build(profile, today):
    """The whole base document for the origin in `profile`."""
    origin = profile["origin"]
    huts = near([hut(f) for f in fetch_huts()], origin)
    drive(origin, huts)
    huts.sort(key=lambda h: (h["ferry"], h["drive_min"] is None, h["drive_min"] or 0))
    return {
        "built": today,
        "origin": origin["name"],
        "sources": {
            "huts": "DOC Huts, Department of Conservation, CC BY 4.0",
            "driving": "OSRM public router over OpenStreetMap data, ODbL",
        },
        "huts": huts,
    }
