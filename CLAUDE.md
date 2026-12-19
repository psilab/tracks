# Working in this repository

A personal catalogue of places to walk to in New Zealand, for two people who live in Auckland.
`README.md` (Russian) is the overview. This file holds what a maintainer needs beyond it.

## Who it is for

`profile.json` is the source of truth for the limits; code and write-ups read it instead of
repeating numbers. In short: two walkers with little experience who keep to signposted times,
at most 3 hours of driving for an overnight trip and 2 hours for a day walk, huts only, and only
huts that can be booked, whoever owns them. Their three finished tracks in `yardstick` are how
difficulty is explained to them: "easier than Pinnacles", "like Pirongia".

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

`python3 -m tracks base` rebuilds `base/doc-huts.json`; the docstring of `tracks/base.py` says
what each field is worth. Two things to remember when reading it:

- `drive_min` is to the nearest road point, not to the trailhead. Treat it as a sieve with a
  margin (look up to about 3.5 hours), then put the real driving time in the place's card.
- The dataset has no booking flag, and DOC's hut category is not one either. Booking comes
  from `base/doc-bookable.json`, kept by hand; `tracks/reach.py` says how to read it. To refresh
  or widen it, open DOC's hut search in a browser (the page is drawn by script), tick Bookable,
  pick one region, switch to List view and press Load more until every result shows. Match huts
  to the base by `id`, because DOC's site and dataset spell names differently (Pinnacles Hut is
  "Pinnacles Main Hut", Puketī Forest Hut is "Puketi Trampers Hut").

The public router asks for at most one call a second and takes 100 points a call. A rebuild is
two calls. Do not loop it.

## The cards

`places/<slug>.json`, one a place; the docstring of `tracks/cards.py` is the field reference.
Three built files follow from the cards, and a test fails when any of them is stale. After a
card changes, run what applies, in this order:

1. `python3 -m tracks routes`, only when a route's `path` changed: it rebuilds
   `base/routes.json` (see the docstring of `tracks/routes.py` for what the figures are worth).
   That is one call to DOC, about forty to the height service (100 points a call, a call a
   second, 1000 calls a day) and one to the router. Do not loop it.
2. `python3 -m tracks cards` for `places/README.md`.
3. `python3 -m tracks page` for `docs/index.html`, from the template `tracks/page.html`. Never
   edit the built page by hand.

To give a route a `path`, list the DOC track pieces near the hut (query the tracks dataset by
a box around it) and pick the ones the owner's page describes, and the end of the first piece
as `start`. The dataset's own category and open/closed flag disagree with DOC's pages: do not
copy them into a card.

- A fact comes from a page the hut's owner publishes and is listed in `sources`. DOC draws its
  "Tracks to this hut" list and its alerts by script: take the track addresses from the hut
  page in a browser, then the track pages read as plain pages.
- What the pages do not say goes into `gaps` in plain words. An unread alert is a gap and an
  alert at once. To read a DOC alert, open the hut page in a browser, scroll the red bar into
  view and click it: its text is not in the page until then.
- The owner's time goes into `hours`; a guess never does. The guess lives in `base/routes.json`
  and is shown with "≈".
- `fit` and `versus` are judgment against `profile.json`; say whose estimate it is.
- A hut enters only if a stranger can book it. Member-only and locked huts get no card.

## Routine

1. Change code or data.
2. `python3 -m unittest discover -s tests`. One test checks that the private starting point
   is in no tracked file; it runs only where `profile.local.json` exists, so run the tests
   here before every commit and do not rely on the ones GitHub runs.
3. Commit with the GitHub no-reply address already set in this clone's git config.
