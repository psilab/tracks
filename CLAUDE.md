# Working in this repository

A personal catalogue of places to walk to in New Zealand, for two people who live in Auckland.
`README.md` (Russian) is the overview. This file holds what a maintainer needs beyond it.

## Who it is for

`profile.json` is the source of truth for the limits; code and write-ups read it instead of
repeating numbers. In short: two walkers with little experience who keep to signposted times,
at most 3 hours of driving for an overnight trip and 2 hours for a day walk, huts only, and only
huts that can be booked, whoever owns them. They prefer a round trip to going back the same
way, unless it is much harder. Their finished tracks in `yardstick` are how difficulty is
explained to them: "easier than Crosbies", "like Pirongia". Two of those carry their own score
out of ten, and the scores say something the figures do not: the shorter, lower track over rock
and chains felt harder to them than the long one on a plain path. Weigh the ground under foot
above kilometres and climb when judging `fit`.

## The repository is public

- Never commit trip dates, bookings or money. A dated plan tells strangers when the house is
  empty. The season plan and cost estimates live outside this repository.
- Driving times start from the point in `profile.local.json`, which git ignores. The committed
  `profile.json` carries Auckland city centre as the fallback, and a built file names its origin
  without coordinates. Never commit the real starting point, its suburb or an address, and never
  name it in a commit message.
- Past trips, statuses and ratings may be committed.

## What may go in, and from where

- DOC's open datasets and LINZ's height model (both CC BY 4.0) and OpenStreetMap-derived data
  (ODbL), with the attribution kept in `README.md` and in each built file's `sources`.
- DOC's website: its content is Crown copyright under CC BY 4.0, and its robots file leaves the
  track and hut pages open. It closes `/api/`, which is where the pages' scripts fetch alert
  texts from, so a program never reads alerts; a person-driven browser does (see the cards).
- Facts about a hut that its owner publishes (DOC page, club site), with a link.
- Nothing copied from Hut Bagger (hutbagger.co.nz). It is a one-person site built from its
  members' contributions, and its terms say nothing about reuse, which is not consent. It may
  point at a hut worth looking up (its hut notes sometimes carry the owner's booking link);
  the facts then come from the owner's page. The site's own data address answers a plain
  request without signing in, so no browser is needed, but keep to a handful of huts with a
  pause between calls, and keep only hut facts, never members' names, comments or photos.
  Anything wider, regular, or stored here needs the owner's yes first.
- A request to an outside service carries hut coordinates and the starting point, under a
  generic client name. Nothing about the people or this project.

## The base

Five machine-made files in `base/`; the docstring of the module that builds each says what its
fields are worth.

- `doc-huts.json`, by `python3 -m tracks base` (`tracks/base.py`): DOC's huts with a rough
  drive. `drive_min` is to the nearest road point, not to the trailhead. Treat it as a sieve
  with a margin, then put the real driving time in the place's card.
- `doc-pages.json`, by `python3 -m tracks pages` (`tracks/doc.py`): what DOC's own track and
  hut pages say: grade, time, length, which way, whether a hut must be booked. The facts sit
  in the page's HTML inside `<template>` parts and attributes; a reader that keeps only the
  visible text (a web-fetch summary, for one) misses them and will report that DOC gives no
  grade. Do not believe it: look at the HTML. `pages` reads only what the file lacks;
  `pages all` adds every region of the country; `--fresh` reads everything again. It pauses
  between pages, so the whole country takes about two hours: run it with `--out` to a scratch
  file and move the result in when it is done.
- `routes.json`, by `python3 -m tracks routes` (`tracks/routes.py`): the card routes, measured.
- `walks.json`, by `python3 -m tracks walks` (`tracks/walks.py`): day walks from the pages,
  with a rough drive to each. Rebuild it after `pages`; a test fails when it is older.
- `trips.json`, by `python3 -m tracks trips` (`tracks/trips.py`): tracks of several days and
  huts that take bookings, for the whole country, from the pages. No driving and no network.
  Rebuild it after `pages` and after a card is added or renamed (a hut links to its card); a
  test fails when it is stale. The Great Walks are a hand-kept list of names in the module:
  a test counts them in the built file, so a renamed page shows up there.

Driving times. The public router drives slower than people do. `base.drive_to()` mends its
per-stretch speeds and was set against the one trip whose real time the walkers gave (two
hours to the end of the Kauaeranga Valley road); `profile.json` keeps that trip as
`drive_check` and a test holds the measured route to it. One trip is thin evidence: when the
walkers report another real driving time, add it and re-tune `ROUTER_SLOW` and `MINOR_KMH`
against both. The router asks for at most one call a second: a rebuild of the base or the
walks is a few calls, of the routes one call a trailhead. Do not loop any of them.

Booking. DOC's dataset has no booking flag; the hut's page says "Bookings required" or "not
required". `base/doc-bookable.json` joins the pages to the dataset by hand, because the two
spell names differently (Pinnacles Hut is "Pinnacles Main Hut", Puketī Forest Hut is "Puketi
Trampers Hut"): it lists dataset ids under the page's title, for the regions it names. A test
compares it with the pages. To widen it, add the region, then add every hut of that region
whose page says "Bookings required".

## The cards

`places/<slug>.json`, one a place with a night in a hut; the docstring of `tracks/cards.py` is
the field reference. Day walks, long tracks and huts far from home have no cards. Four built
files follow from the cards, and a test fails when any of them is stale. After a card changes, run what applies, in this order:

1. `python3 -m tracks routes`, only when a route's `path` or name changed: it rebuilds
   `base/routes.json`. Routes whose recipe is unchanged keep their line and heights; only new
   ones go to DOC and to the height service (100 points a call, a call a second, 1000 calls a
   day). The drive is asked again for every trailhead.
2. `python3 -m tracks trips`, only when a card was added or renamed.
3. `python3 -m tracks cards` for `places/README.md`.
4. `python3 -m tracks page` for `docs/index.html`, from the template `tracks/page.html`. Never
   edit the built page by hand.

To give a route a `path`, list the DOC track pieces near the hut (query the tracks dataset by
a box around it) and pick the ones the owner's page describes, and the end of the first piece
as `start`. When the walk starts where no car goes (a boat landing), `car` in the `path` says
where the car is left, and the drive is counted to there. The dataset's own category and
open/closed flag disagree with DOC's pages: do not copy them into a card.

- A fact comes from a page the hut's owner publishes and is listed in `sources`. For a DOC hut
  the tracks to it are the `tracks` of its row in `base/doc-pages.json`. Give each route the
  `page` of its track: the grade shown beside the route is read from that page's row, never
  typed into the card.
- `km` and `hours` are the owner's figures to the hut. The summary at the top of a DOC track
  page is sometimes for another stretch (to a junction, to a summit beyond the hut, there and
  back): read the page's text for the figure to the hut, and say in `time` what the summary
  covers. A guess never goes into `hours`; it lives in `base/routes.json` and is shown with "≈".
- Alerts: open the hut page in a browser, scroll the red bar into view and click it: its text
  is not in the page until then. An unread alert is a gap and an alert at once.
- Two routes to one hut that start near each other make a loop: add it to `loops`, with how
  the two ends meet in the owner's words when the owner describes the circuit.
- What the pages do not say goes into `gaps` in plain words.
- `fit` and `versus` are judgment against `profile.json`; say whose estimate it is.
- `score`, `felt` and `walked` are the walkers' own words; never fill them in for them.
- A hut enters only if a stranger can book it. Member-only and locked huts get no card.

## The page

Wide screens and the dark theme are what the walkers use; do not spend time on phones or on
the light theme. Check a change in a real browser before committing: serve `docs/` on
127.0.0.1 and look at every tab. The two country-wide tabs show nothing the pages do not say:
a hut's own walking time is not known there, only the tracks DOC lists on its page, so the
table gives those tracks and the filters are named as the sieve they are. A hash alone does
not reload the page; change the query.

## Routine

1. Change code or data.
2. `python3 -m unittest discover -s tests`. One test checks that the private starting point
   is in no tracked file; it runs only where `profile.local.json` exists, so run the tests
   here before every commit and do not rely on the ones GitHub runs.
3. Commit with the GitHub no-reply address already set in this clone's git config.
