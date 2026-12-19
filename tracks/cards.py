"""The write-ups: one card a place in `places/<slug>.json`, and the page built from them.

A card is written by hand in a chat session, in Russian, from pages the hut's owner publishes.
`render()` turns all of them into `places/README.md`, which GitHub shows as the folder's page,
and sets the figures of `base/routes.json` (see `routes.py`) beside the owner's words.

Fields of a card:

- `slug`, `name`, `area`, `owner`; `doc_id` is the hut's id in `base/doc-huts.json`, null for a
  hut DOC does not own, which carries its own `point` ([lat, lon]) instead.
- `status`: the walkers' own layer, one of `STATUS`, with `felt`, their own words about a
  place they have been to, when they gave any. `fit`: whether the place suits
  `profile.json`, one of `FIT`. Both `fit` and `versus` (the comparison with their yardstick
  tracks) are the writer's judgment, and `versus` says so when it is.
- `verdict`: two or three sentences a reader can decide on.
- `drive`: `start`, the car parks in words, and `rough_min` from the base, used only while no
  route of the card is measured.
- `routes`: every way in the owner describes, most suitable first: `name`, `from`, `km`,
  `time` (the owner's words), `hours` (the owner's one-way time to the hut as [low, high], or
  null when the owner gives none), `note`, `closed` (true while the owner has it shut), and
  optionally `path`: where the walk starts and which pieces of DOC's tracks dataset lead to
  the hut (`start` [lat, lon], `segments`).
  A null `km` and a null `hours` are facts about the source.
- `hut`: `bunks`, `has`, `lacks`, `bring`, `note`.
- `booking`: `required`, `by`, `url`, `adult_nzd` (label -> price as text), `note`.
- `alerts`, `rules`, `side_trips`.
- `gaps`: what the card does not know. Never drop a gap to make a card look finished.
- `sources`: every page a fact came from. `checked`: the day they were read.
"""

import json

FIT = {"yes": "подходит", "base": "база без подхода", "edge": "на грани", "no": "не подходит"}
STATUS = {
    "want": "в очереди",
    "done": "были",
    "done-mountain": "на горе были; ночевали ли в хижине, неизвестно",
}
REQUIRED = ("slug", "name", "area", "owner", "doc_id", "status", "fit", "verdict", "versus", "drive",
            "routes", "side_trips", "hut", "booking", "alerts", "rules", "gaps", "sources", "checked")
FIT_ORDER = list(FIT)
STAR = ("\\* Длина по линии трека из открытого набора DOC: линии упрощены, настоящая тропа длиннее. "
        "Набор высоты посчитан по той же линии и по модели рельефа LINZ, это порядок величины. "
        "Оценка времени моя: 4 км/ч по линии плюс час на каждые 350 м набора; там, где DOC даёт "
        "время, она расходится с ним до четверти в обе стороны.")


def load(folder):
    """Every card in `folder`, by file name."""
    return [json.loads(path.read_text()) for path in sorted(folder.glob("*.json"))]


def figures(card, measured):
    """{route name: its row of `base/routes.json`} for one card."""
    return {row["name"]: row for row in measured if row["place"] == card["slug"]}


def drive_min(card, measured):
    """Driving minutes to the start of the card's first route, or the rough figure of the base."""
    row = figures(card, measured).get(card["routes"][0]["name"])
    return row["drive_min"] if row else card["drive"]["rough_min"]


def ordered(cards, measured):
    """Most suitable first, then nearest first."""
    return sorted(cards, key=lambda c: (FIT_ORDER.index(c["fit"]), drive_min(c, measured)))


def clock(minutes):
    """145 -> "2:25"."""
    return f"{minutes // 60}:{minutes % 60:02d}"


def number(value):
    """2.5 -> "2,5", 3.0 -> "3"."""
    return f"{value:g}".replace(".", ",")


def span(pair):
    """[2.5, 3] -> "2,5–3 ч", [5, 5] -> "5 ч", anything under an hour in minutes."""
    low, high = pair
    if high < 1:
        return f"{round(high * 60)} мин"
    return f"{number(low)} ч" if low == high else f"{number(low)}–{number(high)} ч"


def walk(route, row):
    """The walking time of a route for a table cell: the owner's, else the guess, else a dash."""
    if route.get("hours"):
        return span(route["hours"])
    return f"≈{number(row['walk_h'])} ч\\*" if row else "—"


def rise(row):
    """ "+517 м", with the descent when it is a real part of the day."""
    if not row:
        return "—"
    if row["descent_m"] >= 100:
        return f"+{row['climb_m']} / −{row['descent_m']} м"
    return f"+{row['climb_m']} м"


def cheapest(card):
    """The lowest adult price among the card's price lines, as "от 28"."""
    numbers = []
    for text in card["booking"]["adult_nzd"].values():
        numbers += [int(word) for word in text.replace(",", " ").split() if word.isdigit()]
    return f"от {min(numbers)}" if len(numbers) > 1 else str(numbers[0])


def summary(cards, measured):
    lines = ["| Место | За рулём | Пешком | Набор | Мест | Взрослый, $ | Нам |", "|---|---|---|---|---|---|---|"]
    for c in cards:
        first = c["routes"][0]
        row = figures(c, measured).get(first["name"])
        lines.append(f"| [{c['name']}](#{c['slug']}) | ~{clock(drive_min(c, measured))} | {walk(first, row)} "
                     f"| {rise(row)} | {c['hut']['bunks']} | {cheapest(c)} | {FIT[c['fit']]} |")
    return lines


def section(c, measured):
    hut, booking, rows = c["hut"], c["booking"], figures(c, measured)
    out = [f'<a id="{c["slug"]}"></a>', "", f"## {c['name']}", "",
           f"{c['area']}. Владелец: {c['owner']}. Статус: {STATUS[c['status']]}.", "",
           f"**{FIT[c['fit']].capitalize()}.** {c['verdict']}", "",
           f"**Против мерки.** {c['versus']}", "",
           f"**Дорога.** {c['drive']['start']}", "",
           "| Подход | За рулём | Км | Набор | Время владельца | Оценка | Что за тропа |",
           "|---|---|---|---|---|---|---|"]
    for r in c["routes"]:
        row = rows.get(r["name"])
        if r["km"] is not None:
            km = number(r["km"])
        else:
            km = f"≈{number(row['line_km'])}\\*" if row else "—"
        drive = f"~{clock(row['drive_min'])}" if row else f"~{clock(c['drive']['rough_min'])}"
        guess = f"≈{number(row['walk_h'])} ч\\*" if row else "—"
        name = f"{r['name']}, закрыт" if r.get("closed") else r["name"]
        out.append(f"| **{name}**<br>{r['from']} | {drive} | {km} | {rise(row)} | {r['time']} "
                   f"| {guess} | {r['note']} |")
    out.append("")
    if c["side_trips"]:
        out += ["**От хижины.** " + " ".join(c["side_trips"]), ""]
    bring = hut["bring"][0].lower() + hut["bring"][1:]
    out += [f"**Хижина.** Мест: {hut['bunks']}. {hut['has']} {hut['lacks']} С собой: {bring}"
            + (f" {hut['note']}" if hut["note"] else ""), ""]
    prices = "; ".join(f"{label}: {price}" for label, price in booking["adult_nzd"].items())
    out += [f"**Бронь.** Обязательна, {booking['by']}: [забронировать]({booking['url']}). "
            f"Взрослый за ночь, NZD: {prices}. {booking['note']}", ""]
    if c["alerts"]:
        out += ["**Предупреждения.** " + " ".join(c["alerts"]), ""]
    out += [f"**Правила.** {c['rules']}", "", "**Чего карточка не знает.**", ""]
    out += [f"- {gap}" for gap in c["gaps"]]
    out += ["", "**Источники** (прочитаны " + c["checked"] + "): "
            + ", ".join(f"[{s['title']}]({s['url']})" for s in c["sources"]) + ".", ""]
    return out


def render(cards, measured):
    """The whole `places/README.md`."""
    cards = ordered(cards, measured)
    lines = ["# Места", "",
             "Хижины с бронью в пределах трёх часов езды от дома. Страница собрана командой",
             "`python3 -m tracks cards` из файлов этой папки и из `base/routes.json`; править надо их,",
             "а не её. То же самое с картой и сравнением: [страница](../docs/index.html).", "",
             "Время за рулём примерное, до начала первого подхода. Колонка «Нам» и сравнения с меркой —",
             "оценка автора карточек; слова о тропах и хижинах взяты со страниц их владельцев.", ""]
    lines += summary(cards, measured) + ["", STAR, ""]
    for card in cards:
        lines += section(card, measured)
    return "\n".join(lines).rstrip() + "\n"
