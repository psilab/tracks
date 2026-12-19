"""The measured ways in: each card route as a line, with its length, climb and driving time.

A card route may carry `path`: where the walk begins and which pieces of DOC's tracks dataset
lead from there to the hut. `build()` joins those pieces into one line, reads the ground height
along it, asks the router for the drive to the start, and returns the document that
`python3 -m tracks routes` writes to `base/routes.json`.

What a row is worth:

- `line_km` is the length of DOC's line, and DOC's lines are simplified, so the real track is
  longer, sometimes by a third. The owner's own figure, when there is one, stays in the card.
- `climb_m` and `descent_m` are sums of every rise and fall of at least `NOISE_M` along that
  line, on a height model interpolated from 20 m contours. Good for telling a flat valley from
  a ridge with a 700 m climb, not for telling 450 m from 500 m.
- `start_m`, `end_m`, `top_m` are heights at the start, at the hut and at the highest point.
- `profile_m` is the height every `PROFILE_STEP_M` along the line, for drawing.
- `drive_min` and `drive_km` are the mended drive to the start (`base.drive_to()` says what is
  mended and against what it was checked); `park_km` is how far the router's last road point
  is from the start, and a stretch it does not know is guessed and included.
- `walk_h` is a guess at the walking time one way: `WALK_KMH` along the line plus an hour for
  every `CLIMB_M_PER_H` of climb. On the seven routes where DOC states a time it lands within a
  quarter of it, in both directions. It is there so that routes DOC gives no time for can be
  set beside the others, and it is never shown as DOC's.
- The dataset's own track category and open/closed flag are not used: they disagree with DOC's
  pages (it calls summit tracks with chains "Walking Track" and a closed track open).
"""

import heapq
import json
import time
import urllib.parse

from . import base

TRACKS_URL = (
    "https://services1.arcgis.com/3JjYDyG3oajxU6HO/arcgis/rest/services/"
    "DOC_Tracks_Open_Data/FeatureServer/0/query"
)
HEIGHTS_URL = "https://api.opentopodata.org/v1/nzdem8m"

STEP_M = 40  # a point at least this often along every piece
LINK_M = 80  # ends of pieces closer than this to another piece are joined to it
REACH_M = 300  # the start and the hut must be this close to the pieces
NOISE_M = 10  # rises and falls smaller than this are the height model, not the hill
PROFILE_STEP_M = 100
HEIGHTS_BATCH = 100  # the public service takes 100 points a call, a call a second,
HEIGHTS_PAUSE_S = 1.2  # and 1000 calls a day
WALK_KMH = 4.0
CLIMB_M_PER_H = 350.0
ROUTER_PAUSE_S = 1.5


def metres(a, b):
    return base.straight_km(a, b) * 1000


def densify(piece, step_m=STEP_M):
    """The same line of (lat, lon) points with extra points so that none are over `step_m` apart."""
    out = [piece[0]]
    for a, b in zip(piece, piece[1:]):
        gaps = max(1, int(metres(a, b) // step_m) + 1)
        for i in range(1, gaps + 1):
            out.append((a[0] + (b[0] - a[0]) * i / gaps, a[1] + (b[1] - a[1]) * i / gaps))
    return out


def nearest(nodes, point):
    """(distance in metres, index) of the node closest to `point`."""
    return min((metres(node, point), i) for i, node in enumerate(nodes))


def network(pieces):
    """Nodes and edges of the pieces taken together: `(nodes, {index: [(index, metres)]})`.

    Neighbours along a piece are joined, and each end of a piece is joined to the nearest point
    of every other piece within `LINK_M`, which is how a junction looks in DOC's data.
    """
    nodes, owner, edges = [], [], {}
    for number, piece in enumerate(pieces):
        first = len(nodes)
        nodes += piece
        owner += [number] * len(piece)
        for i in range(first, len(nodes) - 1):
            gap = metres(nodes[i], nodes[i + 1])
            edges.setdefault(i, []).append((i + 1, gap))
            edges.setdefault(i + 1, []).append((i, gap))
    ends = [i for i in range(len(nodes))
            if i == 0 or i == len(nodes) - 1 or owner[i - 1] != owner[i] or owner[i + 1] != owner[i]]
    for end in ends:
        best = {}
        for i, node in enumerate(nodes):
            if owner[i] != owner[end]:
                gap = metres(nodes[end], node)
                if gap <= LINK_M and gap < best.get(owner[i], (LINK_M + 1, None))[0]:
                    best[owner[i]] = (gap, i)
        for gap, i in best.values():
            edges.setdefault(end, []).append((i, gap))
            edges.setdefault(i, []).append((end, gap))
    return nodes, edges


def shortest(pieces, start, end):
    """The shortest line through the pieces from near `start` to near `end`, as (lat, lon) points."""
    nodes, edges = network(pieces)
    (start_gap, source), (end_gap, target) = nearest(nodes, start), nearest(nodes, end)
    if start_gap > REACH_M or end_gap > REACH_M:
        raise ValueError(f"the pieces pass {round(start_gap)} m from the start and {round(end_gap)} m from the end")
    best, came, queue = {source: 0.0}, {}, [(0.0, source)]
    while queue:
        far, at = heapq.heappop(queue)
        if at == target:
            break
        if far > best[at]:
            continue
        for neighbour, gap in edges.get(at, []):
            if far + gap < best.get(neighbour, float("inf")):
                best[neighbour], came[neighbour] = far + gap, at
                heapq.heappush(queue, (far + gap, neighbour))
    if target not in best:
        raise ValueError("the pieces do not join up between the start and the end")
    line, at = [nodes[target]], target
    while at != source:
        at = came[at]
        line.append(nodes[at])
    return line[::-1]


def climb(heights, noise_m=NOISE_M):
    """(metres up, metres down) along a list of heights, ignoring wobbles under `noise_m`."""
    up = down = 0.0
    held = heights[0]
    for height in heights[1:]:
        if height - held >= noise_m:
            up += height - held
            held = height
        elif held - height >= noise_m:
            down += held - height
            held = height
    return round(up), round(down)


def profile(line, heights, step_m=PROFILE_STEP_M):
    """Heights every `step_m` along the line, first and last point included."""
    out, travelled, due = [round(heights[0])], 0.0, step_m
    for i in range(1, len(line)):
        travelled += metres(line[i - 1], line[i])
        if travelled >= due:
            out.append(round(heights[i]))
            due += step_m
    if len(out) < 2 or travelled - (due - step_m) > step_m / 2:
        out.append(round(heights[-1]))
    return out


def walk_hours(line_km, climb_m):
    """A guess at the walking time one way, to the nearest half hour."""
    return round((line_km / WALK_KMH + climb_m / CLIMB_M_PER_H) * 2) / 2


def measure(line, heights):
    """The figures of one route from its line and the height at every point of it."""
    up, down = climb(heights)
    line_km = round(sum(metres(a, b) for a, b in zip(line, line[1:])) / 1000, 1)
    return {
        "line_km": line_km,
        "walk_h": walk_hours(line_km, up),
        "climb_m": up,
        "descent_m": down,
        "start_m": round(heights[0]),
        "end_m": round(heights[-1]),
        "top_m": round(max(heights)),
        "profile_m": profile(line, heights),
    }


def thin(line, keep_m=60):
    """The line with points dropped while it stays within reach of a map: for storing."""
    out = [line[0]]
    for point in line[1:-1]:
        if metres(out[-1], point) >= keep_m:
            out.append(point)
    return [[round(lat, 5), round(lon, 5)] for lat, lon in out + [line[-1]]]


def fetch_pieces(ids):
    """{DOC id: [line, ...]} for the given track ids, each line dense and in (lat, lon)."""
    quoted = ",".join(f"'{i}'" for i in sorted(ids))
    query = urllib.parse.urlencode({
        "where": f"FlocID IN ({quoted})", "outFields": "FlocID", "outSR": 4326, "f": "geojson",
    })
    found = {}
    for feature in base.get_json(f"{TRACKS_URL}?{query}")["features"]:
        shape = feature["geometry"]
        lines = shape["coordinates"] if shape["type"] == "MultiLineString" else [shape["coordinates"]]
        for line in lines:
            if len(line) > 1:
                found.setdefault(feature["properties"]["FlocID"], []).append(
                    densify([(lat, lon) for lon, lat in line]))
    missing = sorted(set(ids) - set(found))
    if missing:
        raise ValueError(f"not in DOC's tracks dataset: {', '.join(missing)}")
    return found


def fetch_heights(points):
    """{point: metres above sea level} for (lat, lon) points, from LINZ's 8 m model."""
    wanted, known = sorted(set(points)), {}
    for at in range(0, len(wanted), HEIGHTS_BATCH):
        if at:
            time.sleep(HEIGHTS_PAUSE_S)
        batch = wanted[at:at + HEIGHTS_BATCH]
        places = "|".join(f"{lat:.5f},{lon:.5f}" for lat, lon in batch)
        answer = base.get_json(f"{HEIGHTS_URL}?interpolation=bilinear&locations={urllib.parse.quote(places)}")
        if answer.get("status") != "OK":
            raise RuntimeError(f"heights: {answer.get('status')} {answer.get('error', '')}")
        for point, row in zip(batch, answer["results"]):
            known[point] = row["elevation"] or 0.0
    return known


def drive(origin, rows):
    """Add `drive_min`, `drive_km` and `park_km` to each row: a call for every different car park.

    The car park is the row's `car` when it has one (the walk starts at a boat landing), and
    the start of the walk otherwise.
    """
    seen = {}
    for row in rows:
        start = tuple(row.get("car") or row["start"])
        if start not in seen:
            if seen:
                time.sleep(ROUTER_PAUSE_S)
            seen[start] = base.drive_to(origin, start)
        row.update(seen[start])


def recipe(slug, route):
    """What a measured line depends on. A row whose recipe is unchanged is not measured again."""
    return [slug, route["name"], route["path"]["start"], route["path"]["segments"], route["path"].get("end")]


def build(cards, huts, who, today, known=None):
    """The whole routes document: every card route that has a `path`.

    A route ends at the card's hut, or at `path.end` ([lat, lon]) when the card is not about a
    DOC hut. `path.car` ([lat, lon]) is where the car is left when that is not where the walk
    starts. `known` is the previous document: lines and heights of unchanged routes are taken
    from it, and only the driving is asked for again.
    """
    spots = {h["id"]: (h["lat"], h["lon"]) for h in huts}
    old = {json.dumps(row.get("recipe")): row for row in (known or {}).get("routes", [])}
    wanted = [(card, route) for card in cards for route in card["routes"] if route.get("path")]
    fresh = [(card, route) for card, route in wanted if json.dumps(recipe(card["slug"], route)) not in old]
    pieces = fetch_pieces({i for _, route in fresh for i in route["path"]["segments"]}) if fresh else {}
    lines = {}
    for card, route in fresh:
        chosen = [line for i in route["path"]["segments"] for line in pieces[i]]
        end = tuple(route["path"]["end"]) if route["path"].get("end") else spots[card["doc_id"]]
        try:
            lines[(card["slug"], route["name"])] = shortest(chosen, tuple(route["path"]["start"]), end)
        except ValueError as problem:
            raise ValueError(f"{card['slug']}, {route['name']}: {problem}") from None
    heights = fetch_heights([(round(lat, 5), round(lon, 5)) for line in lines.values() for lat, lon in line]) if lines else {}
    rows = []
    for card, route in wanted:
        made = recipe(card["slug"], route)
        line = lines.get((card["slug"], route["name"]))
        if line is None:
            row = {k: v for k, v in old[json.dumps(made)].items() if k not in ("drive_min", "drive_km", "park_km", "car")}
        else:
            along = [heights[(round(lat, 5), round(lon, 5))] for lat, lon in line]
            row = {"place": card["slug"], "name": route["name"], "start": route["path"]["start"],
                   **measure(line, along), "line": thin(line), "recipe": made}
        if route["path"].get("car"):
            row["car"] = route["path"]["car"]
        rows.append(row)
    drive(who["origin"], rows)
    return {
        "built": today,
        "origin": who["origin"]["name"],
        "sources": {
            "lines": "DOC Tracks, Department of Conservation, CC BY 4.0",
            "heights": "NZ 8m Digital Elevation Model, Toitū Te Whenua LINZ, CC BY 4.0, read through Open Topo Data",
            "driving": "OSRM public router over OpenStreetMap data, ODbL",
        },
        "routes": rows,
    }
