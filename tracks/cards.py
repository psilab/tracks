"""The write-ups: one card a place in `places/<slug>.json`, and the page built from them.

A card is written by hand in a chat session, in Russian, from pages the hut's owner publishes.
`render()` turns all of them into `places/README.md`, which GitHub shows as the folder's page,
and sets beside the owner's words the figures of `base/routes.json` (see `routes.py`) and the
grade DOC gives the route's page in `base/doc-pages.json` (see `doc.py`).

Fields of a card:

- `slug`, `name`, `area`, `owner`; `doc_id` is the hut's id in `base/doc-huts.json`, null for a
  hut DOC does not own, which carries its own `point` ([lat, lon]) instead.
- `status`: the walkers' own layer, one of `STATUS`. For a place they have been to it comes
  with what they said: `score` (their own mark of how hard it was, out of 10), `felt` (their
  words) and `walked` (which way they went), each only when they gave it. `fit`: whether the
  place suits `profile.json`, one of `FIT`. Both `fit` and `versus` (the comparison with
  their yardstick tracks) are the writer's judgment, and `versus` says so when it is.
- `verdict`: two or three sentences a reader can decide on.
- `drive`: `start`, the car parks in words, and `rough_min` from the base, used only while no
  route of the card is measured.
- `routes`: every way in the owner describes, most suitable first: `name`, `from`, `km`,
  `time` (the owner's words), `hours` (the owner's one-way time to the hut as [low, high], or
  null when the owner gives none), `note`, `closed` (true while the owner has it shut),
  `page` (the address of DOC's page about the track, which is where its grade is read from;
  absent when there is none), and optionally `path`: where the walk starts and which pieces
  of DOC's tracks dataset lead to the hut (`start` [lat, lon], `segments`, and `car` [lat, lon]
  when the car stays somewhere else, as it does when a boat takes the walkers to the start).
  A null `km` and a null `hours` are facts about the source. Ways in that are far longer than
  the others may be named together in `drive.start` instead of getting a row each.
- `loops`: round trips made of two of the card's routes, because the walkers prefer a loop to
  going back the same way: `out` and `back` (route names), `note` (how the two ends meet and
  what to mind), `owner` (the owner's own figures for the circuit, in words, or null) and
  `walked` (true when the walkers did it). The list is absent when no two routes make one.
- `hut`: `bunks`, `has`, `lacks`, `bring`, `note`.
- `booking`: `required`, `by`, `url`, `adult_nzd` (label -> price as text), `note`.
- `alerts`, `rules`, `side_trips`.
- `gaps`: what the card does not know. Never drop a gap to make a card look finished.
- `sources`: every page a fact came from. `checked`: the day they were read.
"""

import json

from . import base
from . import routes as measuring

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


def about(minutes):
    """A driving time as it is shown: to five minutes, because it is worth no more. 122 -> "~2:00"."""
    return f"~{clock(5 * round(minutes / 5))}"


def grade(route, pages):
    """DOC's grade of the page a route points at, as [4, "Advanced"]; None when there is none."""
    row = pages.get(route.get("page") or "")
    if not row or not row.get("grade_n"):
        return None
    return [row["grade_n"], row["grade"].split(":")[-1].strip()]


def grade_text(route, pages):
    found = grade(route, pages)
    return f"{found[0]}, {found[1]}" if found else "—"


def loop(entry, rows):
    """A round trip in figures: out by one measured route and back down another.

    The way back is the second route walked downhill, so its climb is that route's descent.
    `gap_km` is the straight line between the two car parks. None when a leg is not measured.
    """
    out, back = rows.get(entry["out"]), rows.get(entry["back"])
    if not out or not back:
        return None
    return {
        "out": {key: out[key] for key in ("line_km", "climb_m", "descent_m", "walk_h")},
        "back": {"line_km": back["line_km"], "climb_m": back["descent_m"], "descent_m": back["climb_m"],
                 "walk_h": measuring.walk_hours(back["line_km"], back["descent_m"])},
        "gap_km": round(base.straight_km(out["start"], back["start"]), 1),
    }


def mark(card):
    """What the walkers said about a place they have been to, in a few words; "" when nothing."""
    said = []
    if card.get("score") is not None:
        said.append(f"{card['score']} из 10")
    if card.get("felt"):
        said.append(f"«{card['felt']}»")
    return ", ".join(said)


def number(value):
    """2.5 -> "2,5", 3.0 -> "3"."""
    return f"{value:g}".replace(".", ",")


def span(pair):
    """[2.5, 3] -> "2,5–3 ч", [5, 5] -> "5 ч", under an hour in minutes, [0, 0] -> "у дороги"."""
    low, high = pair
    if high == 0:
        return "у дороги"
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


def summary(cards, measured, pages):
    lines = ["| Место | За рулём | Пешком | Набор | Ступень DOC | Кольцо | Мест | Взрослый, $ | Вы | Нам |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for c in cards:
        first = c["routes"][0]
        row = figures(c, measured).get(first["name"])
        lines.append(f"| [{c['name']}](#{c['slug']}) | {about(drive_min(c, measured))} | {walk(first, row)} "
                     f"| {rise(row)} | {grade_text(first, pages)} | {'есть' if c.get('loops') else '—'} "
                     f"| {c['hut']['bunks']} | {cheapest(c)} | {mark(c) or '—'} | {FIT[c['fit']]} |")
    return lines


def leg(figures_of_leg):
    return (f"≈{number(figures_of_leg['line_km'])} км, +{figures_of_leg['climb_m']} / −{figures_of_leg['descent_m']} м, "
            f"≈{number(figures_of_leg['walk_h'])} ч")


def section(c, measured, pages):
    hut, booking, rows = c["hut"], c["booking"], figures(c, measured)
    said = f" Ваша оценка: {mark(c)}." if mark(c) else ""
    said += f" Шли: {c['walked']}." if c.get("walked") else ""
    out = [f'<a id="{c["slug"]}"></a>', "", f"## {c['name']}", "",
           f"{c['area']}. Владелец: {c['owner']}. Статус: {STATUS[c['status']]}.{said}", "",
           f"**{FIT[c['fit']].capitalize()}.** {c['verdict']}", "",
           f"**Против мерки.** {c['versus']}", "",
           f"**Дорога.** {c['drive']['start']}", "",
           "| Подход | За рулём | Км | Набор | Ступень DOC | Время владельца | Оценка | Что за тропа |",
           "|---|---|---|---|---|---|---|---|"]
    for r in c["routes"]:
        row = rows.get(r["name"])
        if r["km"] is not None:
            km = number(r["km"])
        else:
            km = f"≈{number(row['line_km'])}\\*" if row else "—"
        drive = about(row["drive_min"] if row else c["drive"]["rough_min"])
        guess = f"≈{number(row['walk_h'])} ч\\*" if row else "—"
        name = f"{r['name']}, закрыт" if r.get("closed") else r["name"]
        out.append(f"| **{name}**<br>{r['from']} | {drive} | {km} | {rise(row)} | {grade_text(r, pages)} | {r['time']} "
                   f"| {guess} | {r['note']} |")
    out.append("")
    if c.get("loops"):
        out += ["**Кольца.**", ""]
        for entry in c["loops"]:
            made = loop(entry, rows)
            line = f"- **{entry['out']} туда, {entry['back']} обратно**"
            line += " (так вы и шли)" if entry.get("walked") else ""
            if made:
                line += (f": туда {leg(made['out'])}\\*; обратно {leg(made['back'])}\\*. "
                         f"Между началами троп {number(made['gap_km'])} км по прямой.")
            else:
                line += "."
            line += f" У владельца: {entry['owner']}." if entry.get("owner") else ""
            out.append(f"{line} {entry['note']}")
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


def render(cards, measured, pages):
    """The whole `places/README.md`. `pages` maps a DOC page address to its row of the pages base."""
    cards = ordered(cards, measured)
    lines = ["# Места", "",
             "Хижины с бронью в пределах трёх часов езды от дома. Страница собрана командой",
             "`python3 -m tracks cards` из файлов этой папки и из `base/routes.json`; править надо их,",
             "а не её. То же самое с картой и сравнением: [страница](../docs/index.html).", "",
             "Время за рулём примерное, до начала первого подхода, с точностью до пяти минут. «Ступень DOC» —",
             "сложность трека по шкале DOC от 1 (Easy) до 5 (Expert), как на странице трека. «Вы» — ваша",
             "собственная оценка пройденного. Колонка «Нам» и сравнения с меркой — оценка автора карточек;",
             "слова о тропах и хижинах взяты со страниц их владельцев.", ""]
    lines += summary(cards, measured, pages) + ["", STAR, ""]
    for card in cards:
        lines += section(card, measured, pages)
    return "\n".join(lines).rstrip() + "\n"
