# Copyright (C) 2026 Matti Riemer
# Licensed under the GNU Affero General Public License, version 3 or later:
# https://github.com/mattiri/tesserae-kino-berlin/blob/main/LICENSE

"""Write a programme of invented films, with drawn posters, for pictures.

The widget reads Berlin.de, so a picture of it shows film posters that
belong to others. For a picture that many people will see, such as one in
a catalog or in a README, this writes a demo instead: eight invented films
with posters that are only shapes and their titles, and a saved result of
``fetch()`` that says they come from a demo.

Render it with ``tools/preview.py --fixtures tools/demo/programme.json``, or with
``programme-six.json`` for six films per page.

Run from anywhere:

    python3 tools/make_demo.py
"""

from __future__ import annotations

import json
from html import escape
from pathlib import Path

OUT = Path(__file__).resolve().parent / "demo"
PICTURES = "/demo/"  # where tools/preview.py serves this folder

# title, lines of the title on the poster, colour, shape, genre, running
# time, age rating, day it started, summary
FILMS = (
    ("Der Wolkenberg", ("Der", "Wolkenberg"), "#2F4A6B", "peaks", "Abenteuer", 134, "12", "2026-11-19",
     "Lena wird als Botin zu den Wolkenpielen gerufen, die zu Ehren des fünfzigsten Jahrestags verschärfte Regeln haben."),
    ("Ein Sommer am Kanal", ("Ein Sommer", "am Kanal"), "#B4552D", "sun", "Komödie", 117, "6", "2026-10-22",
     "Vier Freunde mieten ein altes Boot und wollen einen Sommer ohne Termine verbringen. Schon die erste Fahrt geht schief."),
    ("Die Nachbarin und der Vogelfänger", ("Die Nachbarin", "und der", "Vogelfänger"), "#55703C", "leaf", "Tragikomödie", 108, "0", "2026-11-19",
     "In einem Kleingarten treffen eine Rentnerin und ein junger Vogelfänger aufeinander und teilen bald ein Geheimnis."),
    ("Der Laternenanzünder", ("Der", "Laternenanzünder"), "#4A5A78", "lamp", "Fantasy", 116, "6", "2026-11-12",
     "In einer Stadt wird jede Laterne von Hand angezündet. Als der Laternenanzünder verschwindet, geht ein Mädchen ihm nach."),
    ("Roter Komet", ("Roter", "Komet"), "#7A4159", "comet", "Science Fiction", 118, "12", "2026-11-12",
     "Im Herbst 1973 werden zwei Boten auf eine abgelegene Insel geschickt, um dort einen ehemaligen Kollegen zu finden."),
    ("Der Farbenfisch", ("Der", "Farbenfisch"), "#2C7A78", "fish", "Animationsfilm", 68, "0", "2026-11-19",
     "Ein Fisch mit bunten Schuppen ist der stolzeste Bewohner des Sees. Dann verliert er eine Schuppe und gewinnt eine Freundin."),
    ("Die Zeitungsjäger", ("Die", "Zeitungsjäger"), "#C08A2A", "paper", "Kinderfilm", 100, "6", "2026-11-05",
     "Ein Junge verliert auf der Fahrt zu seiner Großmutter sein Geld. Mit Kindern aus der Stadt jagt er dem Dieb nach."),
    ("Schwarzer Mond", ("Schwarzer", "Mond"), "#8E3B2F", "moon", "Drama", 160, "12", "2026-11-05",
     "Drei Leben, die sich über vierzig Jahre kreuzen: eine Sängerin, ein Lehrer und eine Fotografin. Am Ende stehen sie vor einem Haus."),
)


def shape(kind: str) -> str:
    """A picture made of a few shapes, in light colour on the poster."""
    light = "#F4F0E6"
    ink = "#141310"
    if kind == "peaks":  # three mountains and a moon
        return (f'<polygon points="0,900 170,330 340,900" fill="{light}" opacity="0.92"/>'
                f'<polygon points="210,900 400,420 600,900" fill="{light}" opacity="0.7"/>'
                f'<polygon points="400,900 520,540 640,900" fill="{light}" opacity="0.5"/>'
                f'<circle cx="150" cy="170" r="62" fill="{light}"/>')
    if kind == "sun":  # a sun over water
        return (f'<circle cx="300" cy="330" r="130" fill="{light}"/>'
                f'<rect x="0" y="560" width="600" height="14" fill="{light}" opacity="0.9"/>'
                f'<rect x="60" y="600" width="480" height="14" fill="{light}" opacity="0.65"/>'
                f'<rect x="130" y="640" width="340" height="14" fill="{light}" opacity="0.45"/>')
    if kind == "leaf":  # a leaf
        return (f'<path d="M300 110 C 520 240, 520 470, 300 610 C 80 470, 80 240, 300 110 Z" fill="{light}"/>'
                f'<path d="M300 140 L300 600" stroke="{ink}" stroke-width="10" opacity="0.55"/>'
                f'<path d="M300 300 L180 230 M300 380 L420 310" stroke="{ink}" stroke-width="8" opacity="0.4"/>')
    if kind == "lamp":  # a street lamp and its light
        return (f'<circle cx="300" cy="300" r="150" fill="{light}" opacity="0.35"/>'
                f'<circle cx="300" cy="300" r="78" fill="{light}"/>'
                f'<rect x="288" y="360" width="24" height="330" fill="{light}"/>'
                f'<rect x="210" y="670" width="180" height="20" fill="{light}"/>')
    if kind == "comet":  # a comet
        return (f'<circle cx="420" cy="250" r="70" fill="{light}"/>'
                f'<polygon points="0,120 370,225 370,275 0,180" fill="{light}" opacity="0.55"/>'
                f'<polygon points="60,290 380,262 380,290 60,340" fill="{light}" opacity="0.3"/>')
    if kind == "fish":  # a fish of discs
        discs = "".join(
            f'<circle cx="{x}" cy="{300 + (x - 300) // 9}" r="{54 - i * 4}" fill="{light}" opacity="{1 - i * 0.11}"/>'
            for i, x in enumerate(range(90, 511, 60))
        )
        return discs + f'<polygon points="540,290 600,230 600,350" fill="{light}"/>'
    if kind == "paper":  # sheets of paper in the wind
        return (f'<g fill="{light}"><rect x="110" y="150" width="250" height="330" opacity="0.95"/>'
                f'<rect x="250" y="260" width="250" height="330" opacity="0.7" transform="rotate(8 375 425)"/>'
                f'<rect x="40" y="430" width="220" height="290" opacity="0.45" transform="rotate(-10 150 575)"/></g>'
                f'<g stroke="{ink}" stroke-width="9" opacity="0.45">'
                f'<path d="M145 215h180M145 265h180M145 315h130"/></g>')
    # moon: a crescent and stars
    return (f'<circle cx="330" cy="330" r="160" fill="{light}"/>'
            f'<circle cx="400" cy="290" r="150" fill="COLOR"/>'
            f'<circle cx="120" cy="160" r="12" fill="{light}"/><circle cx="180" cy="520" r="9" fill="{light}"/>'
            f'<circle cx="500" cy="120" r="8" fill="{light}"/><circle cx="90" cy="360" r="7" fill="{light}"/>')


def poster(title_lines: tuple[str, ...], colour: str, kind: str) -> str:
    """A poster: shapes in its upper part and, on the plain colour below, a
    short line and the title in white."""
    picture = shape(kind).replace("COLOR", colour)
    size = {1: 96, 2: 76, 3: 58}[len(title_lines)]
    step = size + 10
    text = ""
    for index, line in enumerate(title_lines):
        baseline = 892 - (len(title_lines) - 1 - index) * step
        # a long line is squeezed into the poster's width instead of cut
        width = len(line) * size * 0.58
        fit = ' textLength="520" lengthAdjust="spacingAndGlyphs"' if width > 520 else ""
        text += (
            f'<text x="40" y="{baseline}" font-family="Helvetica, Arial, sans-serif" font-weight="800" '
            f'font-size="{size}" fill="#F4F0E6" letter-spacing="-1"{fit}>{escape(line)}</text>'
        )
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="600" height="900" viewBox="0 0 600 900">'
        '<defs><clipPath id="upper"><rect x="0" y="0" width="600" height="640"/></clipPath></defs>'
        f'<rect width="600" height="900" fill="{colour}"/>'
        f'<g clip-path="url(#upper)">{picture}</g>'
        '<rect x="40" y="648" width="64" height="10" fill="#F4F0E6" opacity="0.9"/>'
        f"{text}</svg>\n"
    )


def slug(title: str) -> str:
    """The poster's file name: the title in small letters, with hyphens."""
    folded = "".join(
        {"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"}.get(char, char) for char in title.lower()
    )
    return "-".join(part for part in __import__("re").findall(r"[a-z0-9]+", folded) if part)


def main() -> None:
    (OUT / "posters").mkdir(parents=True, exist_ok=True)
    items = []
    for number, (title, lines, colour, kind, genre, runtime, fsk, start, summary) in enumerate(FILMS, start=1):
        name = f"{slug(title)}.svg"
        (OUT / "posters" / name).write_text(poster(lines, colour, kind), encoding="utf-8")
        items.append({
            "id": number, "title": title, "image": f"{PICTURES}posters/{name}", "image_kind": "poster",
            "genre": genre, "runtime": runtime, "fsk": fsk, "start": start, "director": "", "cast": "",
            "year": 2026, "top": number <= 6, "upcoming": False, "url": "",
            "summary": summary[:220], "ai": "demo", "cinemas": [],
        })
    programme = {
        "kind": "programme", "date": "2026-12-09", "updated": "2026-12-09T17:01+01:00", "stale": False,
        "scope": "all", "selection": "now", "cinemas": [], "layout": "8", "page": 1, "pages": 1,
        "total": len(items), "items": items, "ai_used": 0,
        # said in the footer of the widget, so that nobody takes the films for real ones
        "source": "Demo mit erfundenen Filmen",
    }
    for name, layout, pages in (("programme.json", "8", 1), ("programme-six.json", "6", 2)):
        saved = {**programme, "layout": layout, "pages": pages}
        (OUT / name).write_text(json.dumps(saved, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {len(items)} posters, programme.json (8 films per page) "
          f"and programme-six.json (6) to {OUT}")


if __name__ == "__main__":
    main()
