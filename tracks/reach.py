"""Which huts of the base pass the profile: enough road time, a bed, a booking.

`base/doc-bookable.json` is kept by hand. It lists the DOC huts whose own pages say "Bookings
required" (see `doc.py`), under the page's title and the id of DOC's huts dataset, for the
regions named in the file, on the date in `checked`; a test holds it to the pages. A hut of
those regions that is missing from it takes no bookings. A hut of any other region is simply
unchecked, so widen `regions` before trusting the list further afield. `boat` marks a hut the
router puts on a road though it stands on an island.
"""


def within(huts, limit_min, bookable=None):
    """Huts with bunks that a car reaches in `limit_min` minutes, nearest first.

    `bookable` maps hut id to its entry in `doc-bookable.json`; when given, only those huts
    pass, and not the ones marked `boat`. With None, booking is not looked at.
    """
    kept = []
    for hut in huts:
        if hut["ferry"] or hut["drive_min"] is None or hut["drive_min"] > limit_min:
            continue
        if not hut["bunks"]:
            continue
        if bookable is not None:
            entry = bookable.get(hut["id"])
            if entry is None or entry.get("boat"):
                continue
        kept.append(hut)
    return sorted(kept, key=lambda hut: hut["drive_min"])
