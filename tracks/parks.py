"""The tracks of Auckland's regional parks, from the council's own map layer.

Auckland Council keeps a public map layer of the tracks it looks after (`TRACKS_URL`, the layer
behind its "Auckland Track Status" map): a line for every stretch, with the track's name, the
park and whether the stretch is open. `build()` keeps the stretches that lie in regional parks,
joins the stretches of one name in one park into a track, measures it and returns the document
that `python3 -m tracks parks` writes to `base/parks.json`.

The council's website is closed to programs by its terms; this layer is a separate public
service, described by the council as a "Feature Layer for Public Use". It is copyright
Auckland Council and carries no open licence: the source and the copyright are named wherever
the tracks are shown, and the council's own warning goes with them (illustrative only, to be
checked on site).

What a row is worth:

- `km` is the length of the council's line, one way. The line is detailed, a point every few
  metres, so it is close to the real length.
- `state` is "open" when every stretch is open, "shut" when none is, "part" in between and
  "unsaid" when the layer gives no status at all. `states` is the length under each status in
  the layer's own words (`STATUSES` gives the council's explanation of each), `open_km` the
  open part. All of it is as of the day the layer was read: kauri dieback and slips close
  tracks and reopen them, so the council's status map is the thing to check before going.
  `layer_edited` in the document is the day the council last refreshed its public copy.
- `shape` says how the track brings a walker back, and it is this module's reading of the
  lines, not the council's word (few tracks the council calls a loop close by themselves):
  "loop" when the track's own line closes on itself; "ring" when the layer's other open
  tracks lead from one end of it back to the other, with `back_km` for the shortest such way
  and `back_by` for the named tracks it follows (empty when it keeps to stretches without a
  name) and `back_line` for its line; "near" when
  nothing in the layer joins its ends but they lie close together, usually along a road or a
  car park, with `back_km` the straight line between them; "line" otherwise. A way back more
  than `BACK_MOST` times the track is not taken, roads are unknown to the layer, and a track
  drawn in pieces that do not meet stays a "line".
- The layer has no walking time and no grade. `out_km`, `climb_m` and `walk_min` are this
  module's estimate for the outing the track gives: once around with the way back for a
  loop, a ring or a near-loop, there and back for a line. `climb_m` sums every rise of at
  least `routes.NOISE_M` on LINZ's height model; `walk_min` is `routes.WALK_KMH` along the
  line plus an hour for every `routes.CLIMB_M_PER_H` of climb, the same guess the card routes
  carry. Never show any of them as the council's.
- `low_m` and `top_m` are the lowest and highest points of the line.
- `lat` and `lon` are the end of the track a car gets nearest to: among the ends within
  `base.KNOWN_ROAD_KM` of a road the quickest to drive to, otherwise the one nearest a road.
  `drive_min`, `drive_km`, `road_km` and `ferry` are `base.drive()`'s rough figures for it. A
  large `road_km` means the track starts deep in the park and is reached along other tracks.
- A row whose `name` is null gathers a park's stretches that carry no name: only their length,
  state and lines. Parks with under `UNNAMED_KM` of them have no such row.
- `lines` and `shut_lines` are the open and the closed stretches, thinned for a map.
"""

import collections
import datetime
import heapq
import json
import re
import time
import unicodedata
import urllib.parse

from . import base
from . import routes

TRACKS_URL = (
    "https://services1.arcgis.com/n4yPwebTjJCmXB6W/arcgis/rest/services/"
    "TrackTrailCycleway/FeatureServer/0"
)
STATUS_MAP = "https://experience.arcgis.com/experience/4f79ad8200854e21b057670e9baf759c"
FIELDS = "OBJECTID,TRACKNAME,CONDITIONSOFUSE,STATUS,WEBLINK"  # its edit dates are the day of the council's own copy: no use
WHERE = "UPPER(CONDITIONSOFUSE) LIKE '%REGIONAL PARK%'"
PAGE = 400  # stretches a call: their lines are heavy
PAUSE_S = 1.5

# The layer's statuses with the council's own explanation of each, from the layer's description.
STATUSES = {
    "Open": "Open track",
    "Open pending upgrade": "Open track - pending upgrade",
    "Open pending closure": "Open track - pending closure",
    "Temp Closed": "Temporarily closed pending repairs",
    "Closed upgrade": "Temporarily closed pending upgrade",
    "Closed": "Indefinite closure",
    "Closed Dieback": "Closed Dieback",
    "Permanent": "Permanently closed",
}
OPEN = ("Open", "Open pending upgrade", "Open pending closure")
UNBUILT = ("Proposed", "New Track")  # not on the ground yet: left out
UNSAID = "unsaid"

SAMPLE_M = 40  # a height at least this often along a line; also how fine the stored line is
LINK_M = 45  # an end this close to a sampled point of another line joins it: a junction, give or take half a sample
SELF_M = 150  # an end joins its own line only this far along it: a loop, not the line's own start
LOOP_SPOT_M = 500  # a loop has no ends: the car is looked for this often along it
BACK_MOST = 2.0  # a way back longer than this many lengths of the track does not make it a ring
BACK_NONE_KM = 0.15  # a way back shorter than this: the ends as good as meet, a loop
HOP_M = 700  # ends no further apart than this, and than HOP_SHARE of the track, are a near-loop
HOP_SHARE = 1 / 3
STEM_RATIO = 2.0  # a loop on a stem is at least this many times longer than it is wide
CELL = 0.0006  # of a degree: the side of a square of the junction index, a little over LINK_M
ISLAND_PARKS = ("whakanewha regional park",)  # on Waiheke: the router rides the car ferry without saying so
SPOTS = 12  # at most this many places to look for the car, for a row without ends
UNNAMED_KM = 1.0
LOOP_KM = 0.2  # a line shorter than this whose ends meet is a stub, not a loop
HEIGHTS_CHUNK = 1000  # points between two savings of the heights already read


def plain(text):
    """Lower case without macrons or stray spaces: the council spells one park several ways."""
    folded = unicodedata.normalize("NFKD", text or "")
    return " ".join("".join(c for c in folded if not unicodedata.combining(c)).lower().split())


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", plain(text)).strip("-")


def stretch(feature):
    """One stretch of the layer as this module uses it, or None when it is not a track on the ground."""
    told = feature["attributes"]
    paths = [[(lat, lon) for lon, lat in path] for path in (feature.get("geometry") or {}).get("paths", [])]
    paths = [path for path in paths if len(path) > 1]
    if not paths or told["STATUS"] in UNBUILT or not (told["CONDITIONSOFUSE"] or "").strip():
        return None
    return {
        "park": " ".join(told["CONDITIONSOFUSE"].split()),
        "name": " ".join((told["TRACKNAME"] or "").split()) or None,
        "status": told["STATUS"] or UNSAID,
        "link": told.get("WEBLINK") or None,
        "paths": paths,
    }


def length_km(path):
    return sum(routes.metres(a, b) for a, b in zip(path, path[1:])) / 1000


def sampled(path, step_m=SAMPLE_M):
    """(points, gaps): the path with points dropped until none are closer than `step_m`, both
    ends kept, and the metres along the full path between each kept point and the next."""
    points, gaps, run = [path[0]], [], 0.0
    for at in range(1, len(path)):
        point = path[at]
        run += routes.metres(path[at - 1], point)
        if routes.metres(points[-1], point) >= step_m or at == len(path) - 1:
            points.append(point)
            gaps.append(run)
            run = 0.0
    return [(round(lat, 5), round(lon, 5)) for lat, lon in points], gaps


def sample(path, step_m=SAMPLE_M):
    return sampled(path, step_m)[0]


def loose_ends(paths):
    """The ends of a track's lines that meet nothing of the track itself.

    An end meets the track when another of its lines passes within `LINK_M`, or its own line
    does `SELF_M` or more further along: a loop has no loose end, a loop on a stem has one.
    """
    lines = [sampled(path) for path in paths]
    loose = []
    for number, (points, gaps) in enumerate(lines):
        for end, along, steps in ((points[0], points[1:], gaps), (points[-1], points[-2::-1], gaps[::-1])):
            met = any(routes.metres(end, point) <= LINK_M
                      for other, (others, _) in enumerate(lines) if other != number for point in others)
            run = 0.0
            for point, gap in zip(along, steps):
                run += gap
                if met or (run >= SELF_M and routes.metres(end, point) <= LINK_M):
                    met = True
                    break
            if not met:
                loose.append(end)
    return loose


def width_km(paths):
    """The longest straight line between two points of the track."""
    points = [point for path in paths for point in sample(path, 100)]
    return max((routes.metres(a, b) for i, a in enumerate(points) for b in points[i + 1:]), default=0.0) / 1000


def square(point):
    return int(point[0] // CELL), int(point[1] // CELL)


def web(stretches):
    """The open stretches as one graph, for finding a way from one end of a track to the other.

    Returns (nodes, owner, edges, index): the sampled points of every line; for each the track
    and the line it lies on; {node: [(node, metres)]} joining neighbours along a line and each
    end of a line to the nearest point of every other line within `LINK_M`; and the nodes by
    map square.
    """
    nodes, owner, edges, ends = [], [], collections.defaultdict(list), []
    line = 0
    for piece in stretches:
        if piece["status"] not in OPEN and piece["status"] != UNSAID:
            continue
        track = (plain(piece["park"]), plain(piece["name"]) if piece["name"] else None)
        for path in piece["paths"]:
            points, gaps = sampled(path)
            first = len(nodes)
            nodes += points
            owner += [(track, line)] * len(points)
            for i, gap in enumerate(gaps, first):
                edges[i].append((i + 1, gap))
                edges[i + 1].append((i, gap))
            ends += [first, len(nodes) - 1]
            line += 1
    index = collections.defaultdict(list)
    for i, node in enumerate(nodes):
        index[square(node)].append(i)
    for end in ends:
        best = {}
        for i in around(nodes, index, nodes[end]):
            same = owner[i][1] == owner[end][1]
            if same and abs(i - end) * SAMPLE_M < SELF_M:
                continue
            gap = routes.metres(nodes[end], nodes[i])
            if gap < best.get(owner[i][1], (LINK_M + 1, None))[0]:
                best[owner[i][1]] = (gap, i)
        for gap, i in best.values():
            edges[end].append((i, gap))
            edges[i].append((end, gap))
    return nodes, owner, edges, index


def around(nodes, index, point):
    """The nodes within `LINK_M` of the point."""
    row, column = square(point)
    return [i for r in (row - 1, row, row + 1) for c in (column - 1, column, column + 1) for i in index.get((r, c), ())
            if routes.metres(nodes[i], point) <= LINK_M]


def way_back(net, start, end, barred, most_m):
    """The shortest way from `start` to `end` over open tracks other than `barred`.

    Returns (metres, [node, ...]) or None when there is none within `most_m`.
    """
    nodes, owner, edges, index = net
    targets = {i: routes.metres(nodes[i], end) for i in around(nodes, index, end) if owner[i][0] != barred}
    best, came, queue = {}, {}, []
    for i in around(nodes, index, start):
        if owner[i][0] != barred:
            best[i] = routes.metres(nodes[i], start)
            heapq.heappush(queue, (best[i], i))
    while queue and targets:
        far, at = heapq.heappop(queue)
        if far > most_m:
            return None
        if far > best[at]:
            continue
        if at in targets:
            way = [at]
            while way[-1] in came:
                way.append(came[way[-1]])
            return far + targets[at], way[::-1]
        for neighbour, gap in edges[at]:
            if owner[neighbour][0] != barred and far + gap < best.get(neighbour, float("inf")):
                best[neighbour], came[neighbour] = far + gap, at
                heapq.heappush(queue, (far + gap, neighbour))
    return None


def shape(paths, km, net=None, barred=None):
    """How the track brings a walker back: ("loop" | "ring" | "near" | "line", way back or None).

    The way back is (kilometres, [node, ...]) for a ring and (kilometres, []) for a near-loop.
    """
    loose = loose_ends(paths)
    if km < LOOP_KM:
        return "line", None
    if not loose or (len(loose) == 1 and km >= STEM_RATIO * width_km(paths)):
        return "loop", None
    if len(loose) != 2:
        return "line", None
    found = way_back(net, loose[1], loose[0], barred, BACK_MOST * km * 1000) if net else None
    if found:
        return ("loop", None) if found[0] / 1000 < BACK_NONE_KM else ("ring", (found[0] / 1000, found[1]))
    hop_km = routes.metres(*loose) / 1000
    if hop_km <= HOP_M / 1000 and hop_km <= HOP_SHARE * km:
        return "near", (hop_km, [])
    return "line", None


def spread(points, most=SPOTS):
    """At most `most` of the points, evenly taken."""
    if len(points) <= most:
        return list(points)
    return [points[round(i * (len(points) - 1) / (most - 1))] for i in range(most)]


def car_spots(paths):
    """Where to look for the car: the loose ends of the track, or points along it when it has none."""
    loose = loose_ends(paths)
    if loose:
        return spread(loose)
    along = []
    for path in paths:
        along += sample(path, LOOP_SPOT_M)
    return spread(along)


def nearest_car(spots):
    """The spot to drive to: the quickest among those at a road, otherwise the one nearest a road."""
    reached = [s for s in spots if s["drive_min"] is not None]
    if not reached:
        return spots[0]
    at_road = [s for s in reached if s["road_km"] <= base.KNOWN_ROAD_KM]
    if at_road:
        return min(at_road, key=lambda s: (s["drive_min"], s["road_km"]))
    return min(reached, key=lambda s: (s["road_km"], s["drive_min"]))


def state(states):
    """One word for a track from the length under each status."""
    opened = sum(km for status, km in states.items() if status in OPEN)
    unsaid = states.get(UNSAID, 0)
    shut = sum(states.values()) - opened - unsaid
    if shut < 0.005:
        return "open" if opened else "unsaid"
    return "part" if opened + unsaid >= 0.005 else "shut"


def walk_min(km, climb_m):
    """A guess at the walking time in minutes, to the nearest five."""
    return max(5, 5 * round((km / routes.WALK_KMH + climb_m / routes.CLIMB_M_PER_H) * 60 / 5))


def outing(paths, heights, form="line", back_km=0.0, back=()):
    """The estimate for the outing the track gives: there and back for a line, otherwise once
    around, `back_km` longer. `back` is the heights along the way back, in walking order."""
    ups = km = 0.0
    low, top, ends = [], [], []
    for path in paths:
        along = [heights[point] for point in sample(path)]
        ups += sum(routes.climb(along))
        km += length_km(path)
        low.append(min(along))
        top.append(max(along))
        ends += [along[0], along[-1]]
    if form == "line":
        # There and back every rise is walked once and every fall is climbed on the return.
        out_km, climb_m = 2 * km, ups
    else:
        # Once around, the rises equal the falls: half of the two together, whichever way it
        # is walked. The way back adds its own; a hop between near ends, the height between them.
        hop = max(ends) - min(ends) if form == "near" else 0
        out_km, climb_m = km + back_km, (ups + (sum(routes.climb(list(back))) if back else 0) + hop) / 2
    return {
        "out_km": round(out_km, 1),
        "climb_m": round(climb_m),
        "walk_min": walk_min(out_km, climb_m),
        "low_m": round(min(low)),
        "top_m": round(max(top)),
    }


def gather(stretches):
    """{(park key, name key or None): [stretch, ...]} with one spelling of each park and name."""
    groups = collections.defaultdict(list)
    for piece in stretches:
        groups[(plain(piece["park"]), plain(piece["name"]) if piece["name"] else None)].append(piece)
    return groups


def spelling(pieces, field):
    """The spelling most of the length carries; mixed case beats capitals.

    Lengths within ten metres of each other count as equal, and then the spelling with more
    capital letters wins: the choice must not hang on the last digit of a sum.
    """
    weight = collections.Counter()
    for piece in pieces:
        weight[piece[field]] += sum(length_km(path) for path in piece["paths"])
    best = max(weight, key=lambda text: (not text.isupper(), round(weight[text], 2), sum(c.isupper() for c in text), text))
    return best.title() if best.isupper() else best


def track(park, pieces, heights, net=None, titles=None):
    """One row from the stretches of one name in one park, and where to look for the car.

    A row without a name is not measured. `net` is the `web()` a way back is looked for in and
    `titles` the spelling of each track in it.
    """
    named = pieces[0]["name"] is not None
    states = collections.Counter()
    for piece in pieces:
        states[piece["status"]] += sum(length_km(path) for path in piece["paths"])
    paths = [path for piece in pieces for path in piece["paths"]]
    key = (plain(pieces[0]["park"]), plain(pieces[0]["name"]) if named else None)
    form, back = shape(paths, sum(states.values()), net if state(states) != "shut" else None, key) if named else ("line", None)
    walked = []  # the tracks the way back follows, in order, each once; a stretch without a name is not listed
    for i in (back[1] if back else ()):
        other = net[1][i][0]
        if other[1] and other[1] != key[1] and titles[other] not in walked:
            walked.append(titles[other])
    row = {
        "key": f"{slug(park)}/{slug(pieces[0]['name']) if named else '-'}",
        "park": park,
        "name": spelling(pieces, "name") if named else None,
        "km": round(sum(states.values()), 1),
        "open_km": round(sum(km for status, km in states.items() if status in OPEN), 1),
        "state": state(states),
        "states": {status: round(km, 1) for status, km in sorted(states.items())},
        "shape": form,
        "back_km": round(back[0], 1) if back else None,
        "back_by": walked,
        "back_line": [list(net[0][i]) for i in back[1]] if back and back[1] else None,
        "out_km": None, "climb_m": None, "walk_min": None, "low_m": None, "top_m": None,
        "lines": [[list(p) for p in sample(path)] for piece in pieces if piece["status"] in OPEN or piece["status"] == UNSAID
                  for path in piece["paths"]],
        "shut_lines": [[list(p) for p in sample(path)] for piece in pieces if piece["status"] not in OPEN and piece["status"] != UNSAID
                       for path in piece["paths"]],
    }
    if named:
        row.update(outing(paths, heights, form, back[0] if back else 0.0, [heights[net[0][i]] for i in back[1]] if back else ()))
    return row, car_spots(paths)


def wanted_heights(stretches):
    """Every point a height is needed at: the sampled lines of the stretches."""
    return sorted({point for piece in stretches for path in piece["paths"] for point in sample(path)})


def fetch(report=lambda line: None):
    """Every stretch of the layer that lies in a regional park, with its line in WGS84, and the day the layer was last edited."""
    told = base.get_json(f"{TRACKS_URL}?f=json")
    edited = (told.get("editingInfo") or {}).get("dataLastEditDate")
    features, offset = [], 0
    while True:
        query = urllib.parse.urlencode({
            "where": WHERE, "outFields": FIELDS, "outSR": 4326, "geometryPrecision": 5, "f": "json",
            "orderByFields": "OBJECTID", "resultOffset": offset, "resultRecordCount": PAGE,
        })
        time.sleep(PAUSE_S)
        page = base.get_json(f"{TRACKS_URL}/query?{query}")
        if "features" not in page:
            raise RuntimeError(f"council layer: {page.get('error')}")
        features += page["features"]
        report(f"{len(features)} stretches read")
        if len(page["features"]) < PAGE:
            break
        offset = len(features)
    return {
        "edited": datetime.datetime.fromtimestamp(edited / 1000, datetime.timezone.utc).date().isoformat() if edited else None,
        "features": features,
    }


def read(raw=None, fresh=False, report=lambda line: None):
    """(layer, heights) for `build()`, from the network, or from the folder `raw` where both are kept.

    The layer is read again only when `fresh` is set or the folder has none; heights are asked
    only for the points the folder lacks, and saved as they come.
    """
    kept_layer, kept_heights = (raw / "layer.json", raw / "heights.json") if raw else (None, None)
    if kept_layer and kept_layer.exists() and not fresh:
        layer = json.loads(kept_layer.read_text())
    else:
        layer = fetch(report)
        if kept_layer:
            kept_layer.write_text(json.dumps(layer))
    heights = {}
    if kept_heights and kept_heights.exists():
        heights = {tuple(float(n) for n in key.split(",")): m for key, m in json.loads(kept_heights.read_text()).items()}
    missing = [point for point in wanted_heights([piece for piece in map(stretch, layer["features"]) if piece])
               if point not in heights]
    for at in range(0, len(missing), HEIGHTS_CHUNK):
        if at:
            time.sleep(routes.HEIGHTS_PAUSE_S)
        heights.update(routes.fetch_heights(missing[at:at + HEIGHTS_CHUNK]))
        if kept_heights:
            kept_heights.write_text(json.dumps({f"{lat:.5f},{lon:.5f}": m for (lat, lon), m in heights.items()}))
        report(f"heights: {min(at + HEIGHTS_CHUNK, len(missing))} of {len(missing)} points read")
    return layer, heights


def build(layer, heights, who, today, drive=base.drive):
    """The document for `base/parks.json`. `layer` is what `fetch()` returns; `heights` maps a point to metres."""
    stretches = [piece for piece in map(stretch, layer["features"]) if piece]
    groups = gather(stretches)
    by_park = collections.defaultdict(list)
    for (park_key, _), pieces in groups.items():
        by_park[park_key] += pieces
    names = {park_key: spelling(pieces, "park") for park_key, pieces in by_park.items()}

    net = web(stretches)
    titles = {key: spelling(pieces, "name") for key, pieces in groups.items() if key[1]}
    rows, looked = [], []
    for (park_key, name_key), pieces in sorted(groups.items(), key=lambda item: (item[0][0], item[0][1] or "")):
        row, spots = track(names[park_key], pieces, heights, net, titles)
        if name_key is None and row["km"] < UNNAMED_KM:
            continue
        rows.append(row)
        looked.append([{"lat": round(lat, 5), "lon": round(lon, 5)} for lat, lon in spots])

    # One spot may serve several tracks (a car park where they meet): ask the router once for each.
    asked = {(s["lat"], s["lon"]): dict(s) for spots in looked for s in spots}
    drive(who["origin"], list(asked.values()))
    for row, spots in zip(rows, looked):
        best = nearest_car([asked[(s["lat"], s["lon"])] for s in spots])
        row.update({key: best[key] for key in ("lat", "lon", "drive_min", "drive_km", "road_km", "ferry")})
        row["ferry"] = row["ferry"] or plain(row["park"]) in ISLAND_PARKS

    parks = []
    for park_key, pieces in sorted(by_park.items()):
        mine = [row for row in rows if row["park"] == names[park_key]]
        links = collections.Counter(piece["link"] for piece in pieces if piece["link"])
        states = collections.Counter()
        for piece in pieces:
            states[piece["status"]] += sum(length_km(path) for path in piece["paths"])
        driven = [row["drive_min"] for row in mine if row["drive_min"] is not None and not row["ferry"]]
        parks.append({
            "name": names[park_key],
            "link": links.most_common(1)[0][0] if links else None,
            "km": round(sum(states.values()), 1),
            "open_km": round(sum(km for status, km in states.items() if status in OPEN), 1),
            "named": sum(1 for row in mine if row["name"]),
            "drive_min": min(driven) if driven else None,
            "ferry": bool(mine) and all(row["ferry"] for row in mine),
        })
    return {
        "built": today,
        "origin": who["origin"]["name"],
        "layer_edited": layer.get("edited"),
        "status_map": STATUS_MAP,
        "sources": {
            "tracks": "Auckland Council, map layer TrackTrailCycleway. Copyright Auckland Council. The council's note: "
                      "illustrative only, to be verified on site",
            "heights": "NZ 8m Digital Elevation Model, Toitū Te Whenua LINZ, CC BY 4.0, read through Open Topo Data",
            "driving": "OSRM public router over OpenStreetMap data, ODbL",
        },
        "statuses": STATUSES,
        "parks": parks,
        "tracks": rows,
    }


def packed(found):
    """The document as JSON text with a track a line: a track's lines are long lists of numbers."""
    head = json.dumps({key: value for key, value in found.items() if key != "tracks"}, ensure_ascii=False, indent=0)
    body = ",\n".join(json.dumps(row, ensure_ascii=False, separators=(",", ":")) for row in found["tracks"])
    return f'{head[:-2]},\n"tracks": [\n{body}\n]\n}}\n'
