"""The write-ups: one card a place in `places/<slug>.json`, and the page built from them.

A card is written by hand in a chat session, in Russian, from pages the hut's owner publishes.
`render()` turns all of them into `places/README.md`, which GitHub shows as the folder's page.

Fields of a card:

- `slug`, `name`, `area`, `owner`; `doc_id` is the hut's id in `base/doc-huts.json`, null for a
  hut DOC does not own.
- `status`: the walkers' own layer, one of `STATUS`. `fit`: whether the place suits
  `profile.json`, one of `FIT`. Both `fit` and `versus` (the comparison with their yardstick
  tracks) are the writer's judgment, and `versus` says so when it is.
- `verdict`: two or three sentences a reader can decide on.
- `drive`: `rough_min` (from the base, see `base.py` for what it is worth) and `start`, the car
  park in words.
- `routes`: every way in the owner describes, most suitable first: `name`, `from`, `km`,
  `time`, `note`. A null `km` and a `time` that says "не указано" are facts about the source.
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


def load(folder):
    """Every card in `folder`, most suitable first, then nearest first."""
    cards = [json.loads(path.read_text()) for path in sorted(folder.glob("*.json"))]
    return sorted(cards, key=lambda c: (FIT_ORDER.index(c["fit"]), c["drive"]["rough_min"]))


def hours(minutes):
    """145 -> "2:25"."""
    return f"{minutes // 60}:{minutes % 60:02d}"


def cheapest(card):
    """The lowest adult price among the card's price lines, as "от 28"."""
    numbers = []
    for text in card["booking"]["adult_nzd"].values():
        numbers += [int(word) for word in text.replace(",", " ").split() if word.isdigit()]
    return f"от {min(numbers)}" if len(numbers) > 1 else str(numbers[0])


def summary(cards):
    lines = ["| Место | За рулём | Пешком | Мест | Взрослый, $ | Нам |", "|---|---|---|---|---|---|"]
    for c in cards:
        walk = c["routes"][0]["time"].split(";")[0]
        lines.append(f"| [{c['name']}](#{c['slug']}) | ~{hours(c['drive']['rough_min'])} | {walk} "
                     f"| {c['hut']['bunks']} | {cheapest(c)} | {FIT[c['fit']]} |")
    return lines


def section(c):
    hut, booking = c["hut"], c["booking"]
    out = [f'<a id="{c["slug"]}"></a>', "", f"## {c['name']}", "",
           f"{c['area']}. Владелец: {c['owner']}. Статус: {STATUS[c['status']]}.", "",
           f"**{FIT[c['fit']].capitalize()}.** {c['verdict']}", "",
           f"**Против мерки.** {c['versus']}", "",
           f"**Дорога.** Примерно {hours(c['drive']['rough_min'])} за рулём. {c['drive']['start']}", "",
           "| Подход | Откуда | Км | Время | Что за тропа |", "|---|---|---|---|---|"]
    for r in c["routes"]:
        km = "не указано" if r["km"] is None else str(r["km"]).replace(".", ",")
        out.append(f"| {r['name']} | {r['from']} | {km} | {r['time']} | {r['note']} |")
    out.append("")
    if c["side_trips"]:
        out += ["**От хижины.** " + " ".join(c["side_trips"]), ""]
    out += [f"**Хижина.** Мест: {hut['bunks']}. {hut['has']} {hut['lacks']} С собой: {hut['bring']}"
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


def render(cards):
    """The whole `places/README.md`."""
    lines = ["# Места", "",
             "Хижины с бронью в пределах трёх часов езды от дома. Страница собрана командой",
             "`python3 -m tracks cards` из файлов этой папки; править надо их, а не её.", "",
             "Время за рулём примерное. Колонка «Нам» и сравнения с меркой — оценка автора карточек,",
             "всё остальное взято со страниц владельцев хижин.", ""]
    lines += summary(cards) + [""]
    for card in cards:
        lines += section(card)
    return "\n".join(lines).rstrip() + "\n"
