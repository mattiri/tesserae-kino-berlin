# Copyright (C) 2026 Matti Riemer
# Licensed under the GNU Affero General Public License, version 3 or later:
# https://github.com/mattiri/tesserae-kino-berlin/blob/main/LICENSE

"""Write the saved pages the tests work with.

``kino_berlin/tests/test_server.py`` reads Berlin.de pages from
``tests/fixtures/``. Those pages are written by this script, not copied
from Berlin.de: they have the markup of the three kinds of page the widget
reads (the overview, a film's page and a cinema's page), but every title,
description and name in them is invented. So the tests run anywhere,
whatever the day, and nothing of Berlin.de or of a film's maker ships with
the widget. Poster addresses point to files that do not exist; no test
loads a picture.

The pages show the programme of Wednesday, 9 December 2026: that is
"today" in the tests. The films that did not start by then start on
10, 12 and 16 December.

Run from anywhere:

    python3 tools/make_fixtures.py
"""

from __future__ import annotations

from datetime import date, timedelta
from html import escape
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "kino_berlin" / "tests" / "fixtures"
TODAY = date(2026, 12, 9)
PICTURES = "https://www.berlin.de/kino/_img/filmbilder/"
# Berlin.de shows its pictures through an image proxy; what follows
# /plain/ is the picture itself
PROXY = "https://imgproxy.berlinonline.net/0a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d/pr:kino/cb:1794240066/plain/"
WEEKDAYS = ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")

# The cinemas of Berlin.de's search form, with the numbers Berlin.de uses.
CINEMAS = (
    ("30151", "Acud Kino"),
    ("30152", "Adria Filmtheater"),
    ("38567", "Arsenal"),
    ("30157", "Astra-Filmpalast"),
    ("35211", "B-ware! Ladenkino"),
    ("30161", "Babylon"),
    ("30158", "Babylon Kreuzberg"),
    ("30160", "Bali-Kino"),
    ("30162", "Blauer Stern"),
    ("30211", "BrotfabrikKINO"),
    ("30166", "Bundesplatz-Kino"),
    ("1011", "Capitol"),
    ("30168", "Capitol Dahlem"),
    ("30169", "Casablanca"),
    ("30170", "Central"),
    ("30173", "Cinema Paris"),
    ("30176", "CinemaxX Berlin"),
    ("30174", "CineMotion Berlin Hohenschönhausen"),
    ("34187", "Cineplex Alhambra"),
    ("30209", "Cineplex Neukölln Arcaden"),
    ("30215", "Cineplex Spandau"),
    ("30236", "Cineplex Titania"),
    ("30560", "Cinestar"),
    ("30177", "CineStar - Der Filmpalast Berlin-Hellersdorf"),
    ("30178", "CineStar - Der Filmpalast Wildau"),
    ("32139", "CineStar Cubix am Alexanderplatz"),
    ("30181", "CineStar Tegel"),
    ("30182", "City Kino Wedding"),
    ("30175", "Colosseum Filmtheater"),
    ("30304", "Concerthaus-Kinos"),
    ("30183", "Cosima-Filmtheater"),
    ("30184", "Delphi Filmpalast"),
    ("36969", "Delphi LUX"),
    ("30189", "Eva-Lichtspiele"),
    ("31487", "FilmforUM"),
    ("30666", "Filmgalerie"),
    ("31345", "Filmmuseum Potsdam"),
    ("31295", "Filmpalast"),
    ("30248", "Filmpalast Bernau"),
    ("30193", "Filmrauschpalast"),
    ("30195", "Filmtheater am Friedrichshain"),
    ("34177", "Fontane Klub"),
    ("30200", "fsk"),
    ("30203", "Hackesche Höfe Kino"),
    ("31364", "Haveltorkino"),
    ("36448", "Il Kino"),
    ("30206", "International"),
    ("30208", "Kant Kino"),
    ("37981", "Kino & Bar in der Königstadt"),
    ("31986", "Kino im Hof"),
    ("30154", "Kino im Kulturhaus Spandau"),
    ("30245", "Kino in der KulturBrauerei Berlin"),
    ("30207", "Kino Intimes"),
    ("34313", "Kino Spreehöfe"),
    ("35972", "Kino Zukunft"),
    ("30382", "Kino-Café"),
    ("37946", "KLICK Kino"),
    ("30226", "Krokodil"),
    ("38321", "Li-Li Kino"),
    ("30219", "Lichtblick"),
    ("30466", "Movie Magic"),
    ("30504", "Movieland"),
    ("30223", "Moviemento"),
    ("31730", "Movietown Wust"),
    ("31574", "Multikulturelles Centrum Templin e.V."),
    ("30902", "Neue Kammerspiele"),
    ("30224", "Neues Off"),
    ("30371", "OBENKINO im Glad-House"),
    ("30227", "Odeon"),
    ("30228", "Passage"),
    ("30231", "Rollberg Kinos"),
    ("34474", "Scala Kulturpalast"),
    ("36676", "Sinema Transtopia"),
    ("31035", "Spreewald-Lichtspiele"),
    ("31975", "Sputnik Südstern"),
    ("31347", "Thalia"),
    ("30222", "Thalia - Movie Magic"),
    ("30235", "Tilsiter-Lichtspiele"),
    ("30201", "Toni & Tonino"),
    ("30239", "UCI Kinowelt am Eastgate"),
    ("30663", "UCI Kinowelt Am Lausitzpark"),
    ("30238", "UCI Kinowelt Gropius Passagen"),
    ("31348", "UCI Kinowelt Potsdam"),
    ("37112", "UCI Luxe Mercedes Platz"),
    ("31770", "Union Filmtheater"),
    ("31216", "Union Filmtheater Neuruppin"),
    ("34524", "Union Friedrichshagen"),
    ("30243", "Urania"),
    ("34150", "Weltspiegel"),
    ("30534", "Weltspiegel Kino Finsterwalde"),
    ("38197", "Wolf Kino"),
    ("30246", "Xenon"),
    ("30202", "Yorck/New Yorck"),
    ("32149", "Z-inema"),
    ("34147", "Zeiss-Großplanetarium"),
    ("30247", "Zeughauskino"),
    ("30241", "Zoo Palast"),
)

# a film of the overview: number, title, teaser (None: it has no text)
TOP = (
    (317282, "Der Wolkenberg", "Lena wird als Botin zu den Wolkenpielen gerufen, die zu Ehren des fünfzigsten Jahrestags verschärfte Regeln haben ..."),
    (316653, "Ein Sommer am Kanal", "Vier Freunde mieten ein altes Boot und wollen einen ganzen Sommer ohne Termine verbringen. Schon die erste Fahrt ..."),
    (315668, "Die Nachbarin und der Vogelfänger", "In einem Kleingarten treffen eine Rentnerin und ein junger Vogelfänger aufeinander und beschließen ..."),
    (317161, "Der Laternenanzünder", "In einer Stadt, in der jeden Abend jede Laterne von Hand angezündet wird, verschwindet der Laternenanzünder ..."),
    (317167, "Roter Komet", "Im Herbst 1973 werden zwei Boten einer Firma auf eine abgelegene Insel geschickt, um dort einen ehemaligen Kollegen ..."),
    (317003, "Der Farbenfisch", "Ein Fisch mit bunten Schuppen ist der stolzeste Bewohner des Sees und lässt es alle spüren. Doch mit seinem ..."),
    (316016, "Die Zeitungsjäger", "Ein Junge verliert auf der Fahrt zu seiner Großmutter sein Geld. Mit Hilfe von Kindern aus der Stadt ..."),
    (317252, "Schwarzer Mond", "Drei Leben, die sich über vierzig Jahre kreuzen: ein Sänger, ein Lehrer und eine Fotografin ..."),
    (317019, "Wildholz", "Ein Sturm trägt ein Mädchen in einen Wald, in dem die Tiere sprechen und niemand je wieder ..."),
)
STARTS = {
    date(2026, 12, 16): (
        (317119, "Eisensturm", "Drei Reiche geraten in Streit und schließen ein Bündnis gegen einen neuen Gegner, der alle drei ..."),
        (317120, "Eisensturm 3D", "Drei Reiche geraten in Streit und schließen ein Bündnis gegen einen neuen Gegner, der alle drei ..."),
    ),
    date(2026, 12, 12): (
        (317802, "Das Rennen am Sonntag", "Eine junge Läuferin bekommt einen Platz an einer Akademie und trainiert für das große Rennen, bei dem ..."),
    ),
    date(2026, 12, 10): (
        (317796, "Nacht aus Glas", None),
        (316864, "Die Inselimkerin", "Eine junge Frau lebt allein auf einer kleinen Insel und sammelt am Strand, was das Meer ..."),
        (317599, "Aufschlag", "Eine sechzehnjährige Tennisspielerin bekommt einen Platz an einer Akademie. Dort stellt sie fest ..."),
        (317797, "Das graue Eichhorn", "In einer Zukunft, in der es Tiere nur noch als Bilder gibt, findet ein Gestalter ein echtes ..."),
        (317798, "Die Festlandbrüder", "Zwei Geschwister leben auf einer Insel, bis ein Mann kommt, der sie aufs Festland ..."),
        (317794, "Herr Lindgrün", "Ein Nachbar mit grünem Hut bekommt von einem geheimnisvollen Amt den Auftrag, zwei Kindern in einer neuen Stadt ..."),
        (317799, "Herr Lindgrün 3D", "Ein Nachbar mit grünem Hut bekommt von einem geheimnisvollen Amt den Auftrag, zwei Kindern in einer neuen Stadt ..."),
        (317800, "Die Heilquelle", "1999 entwickelt ein Doktorand in einem Labor ein neues Verfahren. Außer ihm glaubt niemand an ..."),
        (318457, "Konzert für drei", "Eine Familie sitzt beim Abendessen, als eine Nachricht das Beisammensein jäh ..."),
        (262247, "Theater live: Die Gärtnerin", "Nach einem großen Erfolg im Fernsehen kehrt eine Schauspielerin als Gärtnerin auf die Bühne ..."),
        (315153, "Kein Weg zurück", "Eine Kamerafrau beim Fernsehen einer Hauptstadt hat genug von der Arbeit. Nach einer Trennung ..."),
        (317801, "Das Truppenlager", "Auf einem Übungsplatz steht eine Modellstadt, in der Truppen aus vielen Ländern ..."),
    ),
    date(2026, 12, 3): (
        (317708, "Zwischen zwei Ufern", "Im ersten Teil hat Fikret die Rolle des Vaters übernommen. Im zweiten Teil kehrt ..."),
        (317570, "Der schmale Raum", "Ein Bestatter begleitet Familien durch den Abschied und merkt, dass er selbst einen Ort ..."),
        (317710, "Unter der Wasserlinie", "Eine Crew kommt von einer Mission zurück und gerät in eine Lage, aus der es ..."),
        (317711, "Der Hinkelstein", "Zwei Freunde kommen von der Jagd zurück und stellen fest, dass ihr Dorf ..."),
        (317712, "Cello", "Ein Cellist kündigt nach zwanzig Jahren bei einem Orchester und sucht nach einem ..."),
        (316127, "Ohne Fest", "Ein Mann lebt getrennt von seiner Frau und nimmt eine Stelle in einem Hotel ..."),
        (317713, "Reise im roten Bus", "Ein Musiklehrer träumt davon, mit einer Band auf der Bühne zu stehen, und findet einen ..."),
        (317715, "Das Holz der Kathedrale", "Ein Regisseur und ein Botaniker reisen zu den ältesten Bäumen des Landes ..."),
        (317716, "Paradiesvorstadt", "Eine Kleinstadt gilt als Stadt der Legenden. Ein Filmteam hört zu, wie die Menschen ..."),
        (317718, "Taktgeber", "Eine Komponistin und ein Tongestalter arbeiten an einem Stück über die Geräusche ..."),
        (317719, "Bis morgens um acht", "Drei Freunde beschließen, eine Nacht lang wach zu bleiben und die Stadt ..."),
        (316731, "Die Fracht der Papageien", "Ein Papagei verlässt als erster seine Insel und fliegt über das Meer, wo er ..."),
        (317720, "Strahlenpatrouille", "Ein junger Mann folgt den Spuren seines Vaters und gerät in den stärksten ..."),
        (316570, "Stille Nacht, laute Nacht", "In der Heiligabendnacht fällt eine Gruppe von Räubern in ein Haus ..."),
        (317721, "Bescherung im Schnee", "Ein Weihnachtsmann gerät in einen Überfall und muss zeigen, was ..."),
        (317722, "Was man von hier sieht", "Eine Beobachterin sieht von ihrem Fenster aus mehr, als sie ..."),
        (311318, "Näher als gedacht", "Zwei Paare, die sich kaum kennen, verbringen ein Wochenende auf einem ..."),
    ),
}
# a few films are shown with a still from the film instead of a poster
STILLS = {317282: 979469, 317599: 980830, 317797: 980857, 317794: 980887, 318457: 981692,
          262247: 980983, 317708: 979950, 317710: 979998, 316731: 980280}


def picture(number: int) -> str:
    if number in STILLS:
        name = f"pic_{number}_{STILLS[number]}.jpg"
    else:
        name = f"p_{number}_Plakat600.jpg"
    return f"{PROXY}{PICTURES}{name}"


def page(title: str, body: str) -> str:
    return (
        "<!doctype html>\n"
        '<!-- A page written by tools/make_fixtures.py for the tests: the markup of a Berlin.de\n'
        "     page with invented films. Nothing here comes from Berlin.de. -->\n"
        f'<html lang="de"><head><meta charset="utf-8"><title>{escape(title)}</title></head>\n'
        f"<body>{body}</body></html>\n"
    )


def teaser(number: int, title: str, text: str | None) -> str:
    more = f'<a href="/kino/_bin/filmdetail.php/{number}/" class="more" data-mainlink="true" title="Link zu:">mehr</a>'
    para = f"{escape(text)} {more}" if text else more
    return (
        '<li class="swiper-slide">\n'
        '<article class="modul-teaser" data-add-clickable-area="smart">\n'
        '<div class="image"><div class="image__image">\n'
        f'<img src="{picture(number)}" alt="Filmplakat {escape(title)}">\n'
        "</div></div>\n"
        f'<h3 class="title">{escape(title)}</h3>\n'
        f'<div class="inner"><p class="text">{para}</p></div>\n'
        "</article>\n</li>\n"
    )


def cinema_select(selected: str = "") -> str:
    options = ["<option value=\"\">&lt;Alle Kinos&gt;</option>"]
    mark = ' selected="selected"'
    options += [
        f'<option value="{value}"{mark if value == selected else ""}>{escape(label)}</option>'
        for value, label in CINEMAS
    ]
    return (
        '<div class="block form-moviesearch" id="filmsuche">\n'
        '<form method="GET" action="/kino/_bin/trefferliste.php" class="form--base panel--heavy">\n'
        "<fieldset><div class=\"row\"><div class=\"span6\"><div class=\"form-group\">\n"
        '<label for="kino_kino" class="form-label">Kino</label>\n'
        f'<select class="form-control" id="kino_kino" name="kino">{"".join(options)}</select>\n'
        "</div></div></div></fieldset></form></div>\n"
    )


def overview() -> str:
    body = "<h1>Kino in Berlin</h1>\n"
    body += '<section class="modul-carousel swiper-hero"><h2 class="title">Top-Filme</h2>\n<ul class="swiper-wrapper">\n'
    body += "".join(teaser(number, title, text) for number, title, text in TOP)
    body += "</ul></section>\n"
    for day, films in sorted(STARTS.items(), reverse=True):
        body += f"<h2>Filmstarts am {day:%d.%m.%Y} </h2>\n<ul class=\"flexgrid grid--4\">\n"
        body += "".join(teaser(number, title, text) for number, title, text in films)
        body += "</ul>\n"
    body += cinema_select()
    return page("Kino Berlin", body)


def film_page(number: int, title: str, description: str, data: list[tuple[str, str]], stills: list[int]) -> str:
    body = '<div id="layout-grid__area--maincontent">\n'
    body += f"<h1>{escape(title)}</h1>\n"
    if stills:
        body += '<div class="modul-bildergalerie swiper-articleimage"><ul class="swiper-wrapper">\n'
        for index, still in enumerate(stills):
            body += (
                f'<li class="swiper-slide" data-hash="slide{index}"><div class="image"><div class="image__image">\n'
                f'<img class="js-imageblur" src="{PICTURES}pic_{number}_{still}.jpg" alt="Filmbild" />\n'
                "</div><p class=\"image__copyright\"></p></div></li>\n"
            )
        body += "</ul></div>\n"
    body += f"<p>{escape(description)} </p>\n"
    body += '<div class="block article-attributes"><h2 class="title">Filmdaten</h2>\n<dl class="list--horizontal">\n'
    for term, value in data:
        shown = escape(value) if value.startswith("http") else escape(value) + "&nbsp;"
        link = f'<a href="{shown}" target="_blank">{escape(value)}</a>' if value.startswith("http") else shown
        body += f'<dt class="title">{escape(term)}:</dt><dd class="text">{link}</dd>\n'
    body += "</dl></div>\n"
    body += "<!--start: trefferlistefilm_beginn-->\n"
    body += '<div class="modul-accordion"><h2 class="title">In diesen Kinos wird der Film gezeigt</h2>\n'
    body += "<ul><li>Astra-Filmpalast (Treptow)</li></ul></div>\n"
    body += "<!--start: trefferlistekino_ende-->\n" + cinema_select() + "</div>\n"
    return page(title, body)


def films() -> None:
    (OUT / "film.html").write_text(film_page(
        317282, "Der Wolkenberg",
        "Lena wird als Botin zu den Wolkenpielen gerufen, die zu Ehren des fünfzigsten Jahrestags verschärfte "
        "Regeln haben. Gemeinsam mit drei weiteren Wanderern aus dem Tal reist sie hinauf zum Berg, wo sie auf "
        "die Spiele vorbereitet werden. Dabei wird ihnen klar, dass die Wolkenspiele eine wichtige Rolle im "
        "herrschenden System spielen. Lena muss sich in der Arena beweisen.",
        [("Filmstart", "19.11.26"), ("Genre", "Action"), ("Darsteller", "Jana Feldmann, Oskar Lindt, Mira Rehberg"),
         ("Regie", "Friedrich Danner"), ("Länge", "158 min"), ("FSK", "12"), ("Land", "Deutschland"), ("Jahr", "2026"),
         ("Filmwebsite", "https://example.org/wolkenberg")],
        [979518, 979521, 979524, 979527],
    ), encoding="utf-8")
    # a film without a start, a picture or a running time
    (OUT / "film_noPoster.html").write_text(film_page(
        75910, "Hafenkante (OmU)",
        "Die Ermittlerin Hanne Krüger und ihr Kollege Boy Lohmann werden bei einer Routinekontrolle am Hafen "
        "auf einen geplanten Schmuggel aufmerksam. Drahtzieher ist ein Geschäftsmann, der mit einer Bande einen "
        "lukrativen Deal abschließen will. Ein bekannter Fernsehmoderator soll die Ware unbemerkt in die Stadt bringen.",
        [("Genre", "Action"), ("Darsteller", "Benno Wirth, Marcel Hoff, Frédéric Laurent"), ("Länge", "100 min"),
         ("FSK", "16"), ("Land", "Frankreich"), ("Jahr", "1971"), ("Filmwebsite", "https://example.org/hafenkante")],
        [],
    ), encoding="utf-8")


def day_label(day: date) -> str:
    return f"{WEEKDAYS[day.weekday()]}, {day:%d.%m.%y}"


def cinema_page(name: str, number: str, program: list[tuple[int, str, list[tuple[date, str]]]]) -> str:
    body = f'<h1 class="top">{escape(name)}</h1>\n<p>Eine Beschreibung des Kinos.</p>\n'
    # other lists on the page, which are no films
    body += (
        '<section class="modul-publictransport"><h2 class="title">Verkehrsanbindungen</h2>\n'
        '<ul class="types js-accordion" aria-label="Verkehrsmittel"><li class="type">\n'
        '<h3 class="js-accordion__heading type__name sbahn"><span class="title">S-Bahn</span></h3>\n'
        '<ul class="stops js-accordion__panel" aria-label="Haltestellen"><li class="stop">\n'
        '<ul class="lines" aria-label="Linien"><li class="line">S1</li><li class="line">S2</li></ul>\n'
        "</li></ul></li></ul></section>\n"
    )
    body += "<!--start: trefferlistekino_beginn-->\n"
    body += f'<div class="modul-accordion"><h2 class="title">Filme im {escape(name)}</h2>\n'
    body += '<ul class="js-accordion" role="presentation" data-allow-toggle="data-allow-toggle" data-allow-multiple="data-allow-multiple">\n'
    for index, (film_number, title, shows) in enumerate(program):
        last = index == len(program) - 1
        body += (
            "<!--start: trefferlistekino_erstezeile-->\n<li>\n"
            '<span class="js-accordion__heading" aria-expanded="false" role="button" tabindex="0">\n'
            f'<span class="js-accordion__trigger">{escape(title)}</span></span>\n'
            '<div class="js-accordion__panel" role="region" style="display: none"><p>\n'
            f'"<a href="/kino/_bin/filmdetail.php/{film_number}/" title="Link auf Detailansicht zum Film">{escape(title)}</a>" '
            f'läuft im "{escape(name)}" zu folgenden Zeiten:\n'
            '</p><div class="table-responsive-wrapper"><table class="table--compact">\n'
            "<thead><tr><th>Tag</th><th>Zeit</th></tr></thead><tbody>\n"
        )
        for day, times in shows:
            body += f"<tr><td>{day_label(day)}</td><td>{escape(times)}</td></tr>\n"
        body += "</tbody></table></div></div></li>\n"
        if last:
            body += "<!--start: trefferlistekino_ende-->\n"
    body += "</ul></div>\n<!-- /div echo trefferliste -->\n"
    body += cinema_select(number)
    return page(f"{name} - Kinoprogramm", body)


def cinemas() -> None:
    def d(month_day: int) -> date:
        return date(2026, 12, month_day)
    every = [date(2026, 12, day) for day in range(10, 17)]
    yorck = [
        (317159, "Die Werkstatt im Tannenwald", [(d(13), "13:50")]),
        (148571, "Tagebuch einer Redakteurin (OmU)", [(d(13), "11:30 (OmU)")]),
        (75910, "Hafenkante (OmU)", [(day, "21:00 (OmU)") for day in every]),
        (317048, "Häuser aus Licht", [(d(9), "17:20"), (d(9), "20:00 (DFmEnglU)")] + [(day, "18:20 (DFmEnglU)") for day in every]),
        # one row with two times
        (315668, "Die Nachbarin und der Vogelfänger", [(d(9), "14:45, 17:45")] + [(day, "15:45") for day in every]),
        (317333, "Der Taschendieb", [(day, "15:30") for day in every[:3]] + [(d(13), "14:30")] + [(day, "15:30") for day in every[4:]]),
        (317167, "Roter Komet (OmU)", [
            (d(9), "20:30 (OmU)"), (d(9), "15:00"), (d(10), "17:45"), (d(10), "20:30 (OmU)"),
            (d(11), "17:45"), (d(11), "20:30 (OmU)"), (d(12), "17:45"), (d(12), "20:30 (OmU)"),
            (d(13), "19:30 (OmU)"), (d(13), "16:45"), (d(14), "20:30 (OmU)"), (d(14), "17:45"),
            (d(15), "17:45"), (d(15), "20:30 (OmU)"), (d(16), "17:45"), (d(16), "20:30 (OmU)"),
        ]),
    ]
    fsk = [
        (316127, "Ohne Fest (OmU)", [(day, "18:30 (OmU)" if day == d(9) else "18:15 (OmU)") for day in every]),
        (309946, "Der Fotograf (OmU)", [(d(9), "18:00 (OmU)"), (d(10), "18:00 (OmU)"), (d(11), "18:00 (OmU)"),
                                         (d(12), "14:30 (OmU)"), (d(13), "13:00 (OmU)"), (d(16), "18:00 (OmU)")]),
        (317718, "Taktgeber (OmenglU)", [(day, "18:00 (OmenglU)") for day in every[2:6]]),
        (316687, "Wüstenlied (OmU)", [(d(12), "14:00 (OmU)"), (d(13), "14:00 (OmU)")]),
        (317641, "Leben auf Abstand (OmU)", [(day, "20:00 (OmU)" if day == d(14) else "19:45 (OmU)") for day in every]),
        (317335, "Halbzeit", [(d(12), "15:45"), (d(13), "15:45")]),
        (315936, "Blues für zwei", [(d(12), "16:00"), (d(13), "16:00")]),
        (317167, "Roter Komet (OmU)", [(day, "20:30 (OmU)" if day in (d(9), d(14)) else "20:15 (OmU)") for day in every]),
    ]
    (OUT / "cinema.html").write_text(cinema_page("Yorck/New Yorck", "30202", yorck), encoding="utf-8")
    (OUT / "cinema_fsk.html").write_text(cinema_page("fsk", "30200", fsk), encoding="utf-8")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "index.html").write_text(overview(), encoding="utf-8")
    films()
    cinemas()
    print(f"wrote {len(TOP) + sum(len(films) for films in STARTS.values())} teasers and 4 pages to {OUT}")


if __name__ == "__main__":
    main()
