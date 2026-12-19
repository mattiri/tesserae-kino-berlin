# Copyright (C) 2026 Matti Riemer
# Licensed under the GNU Affero General Public License, version 3 or later:
# https://github.com/mattiri/tesserae-kino-berlin/blob/main/LICENSE

"""Checks for the widget's server side. Nothing here goes online: Berlin.de
and the AI answer from pages written by tools/make_fixtures.py and from
fakes. Run from anywhere:

    python3 kino_berlin/tests/test_server.py
"""

from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import time
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import server  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"
# The saved pages show the programme of Wednesday, 9 December 2026.
TODAY = "2026-12-09T12:00:00+01:00"

DESCRIPTION = (
    "Lena wird als Botin zu den Wolkenpielen gerufen. "
    "Gemeinsam mit drei weiteren Wanderern aus dem Tal reist sie hinauf zum Berg. "
    "Dabei wird ihnen klar, dass die Wolkenspiele eine wichtige Rolle im herrschenden "
    "System spielen. Lena muss sich in der Arena beweisen."
)
LONG_FIRST = (
    "Ein sehr langer erster Satz über eine Familie, die an einem Abend im Dezember "
    "zusammensitzt und eine erschütternde Nachricht erhält, die das familiäre Miteinander "
    "jäh beendet, und dann noch weiter geht, bis er viel länger ist als die Grenze. "
    "Der zweite Satz kommt danach."
)


def page(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def frozen_now() -> "server.datetime":
    return server.datetime.fromisoformat(TODAY)


class FakeBerlin:
    """What Berlin.de answers, and how often it was asked."""

    def __init__(self, reachable: bool = True) -> None:
        self.reachable = reachable
        self.urls: list[str] = []

    def __call__(self, url: str, timeout: float = 0) -> str:
        self.urls.append(url)
        if not self.reachable:
            raise OSError("Berlin.de is down")
        if url == server.INDEX_URL:
            return page("index.html")
        if url == server.CINEMA_URL + "30202":
            return page("cinema.html")
        if url == server.CINEMA_URL + "30200":
            return page("cinema_fsk.html")
        if url == server.FILM_URL + "317282/":
            return page("film.html")
        if url == server.FILM_URL + "75910/":
            return page("film_noPoster.html")
        if url.startswith(server.FILM_URL):
            raise OSError("no such film in the fixtures")
        raise AssertionError(f"unexpected address: {url}")


class FakeAI:
    """An OpenAI-compatible API: it answers, counts its calls and can fail."""

    def __init__(self, fail: bool = False, refuse_json_mode: bool = False) -> None:
        self.fail = fail
        # a server that does not know ``response_format`` answers 400 to it
        self.refuse_json_mode = refuse_json_mode
        self.calls = 0
        self.payloads: list[dict] = []

    def __call__(self, url: str, headers: dict, body: dict, timeout: float) -> dict:
        self.calls += 1
        self.payloads.append(body)
        if self.fail:
            raise OSError("the API is down")
        if self.refuse_json_mode and "response_format" in body:
            raise urllib.error.HTTPError(url, 400, "Bad Request", {}, io.BytesIO(b""))
        text = body["messages"][1]["content"]
        title = text.split("\n")[0].removeprefix("Titel: ")
        return {"choices": [{"message": {"content": json.dumps(
            {"summary": f"KI-Text zu {title}: Zwei Sätze, ganz kurz."}
        )}}]}


def data_dir() -> Path:
    return Path(tempfile.mkdtemp(prefix="kino_berlin_test_"))


def settings() -> dict:
    return {"ai_api_key": "secret", "ai_model": "mistral-small-latest",
            "ai_base_url": "https://api.mistral.ai/v1"}


class ParseOverview(unittest.TestCase):
    def setUp(self) -> None:
        self.overview = server.parse_overview(page("index.html"))

    def test_reads_every_teaser_once(self) -> None:
        ids = [film["id"] for film in self.overview["films"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertGreater(len(ids), 30)

    def test_top_films_come_first(self) -> None:
        films = self.overview["films"]
        self.assertTrue(all(film["top"] for film in films[:9]))
        self.assertFalse(any(film["top"] for film in films[9:]))
        self.assertEqual(films[0]["title"], "Der Wolkenberg")

    def test_a_teaser_has_poster_title_and_text(self) -> None:
        film = next(f for f in self.overview["films"] if f["id"] == 317119)
        self.assertEqual(film["title"], "Eisensturm")
        own = "https://www.berlin.de/kino/_img/filmbilder/p_317119_Plakat600.jpg"
        self.assertTrue(film["poster"].startswith("https://imgproxy.berlinonline.net/"))
        self.assertTrue(film["poster"].endswith(f"/plain/{own}"))
        self.assertEqual(film["poster_fallback"], own)
        self.assertTrue(film["teaser"].startswith("Drei Reiche geraten"))
        self.assertFalse(film["teaser"].endswith("mehr"))
        self.assertEqual(film["start"], "2026-12-16")
        self.assertFalse(film["top"])

    def test_a_poster_is_loaded_the_way_berlin_de_shows_it(self) -> None:
        """Berlin.de turns a browser away from a picture's own address at
        times, but not from its image proxy: the poster comes from the
        proxy, as on Berlin.de's own page, with the picture's own address
        behind it."""
        for film in self.overview["films"]:
            if film["poster"]:
                self.assertIn("/plain/", film["poster"])
                self.assertEqual(film["poster_fallback"], film["poster"].rsplit("/plain/", 1)[1])

    def test_the_address_of_a_picture(self) -> None:
        proxy = "https://imgproxy.berlinonline.net/sig/pr:kino/cb:1/plain/"
        own = "https://www.berlin.de/kino/_img/filmbilder/p.jpg"
        self.assertEqual(server._picture(proxy + own), (proxy + own, own))
        self.assertEqual(server._picture(proxy + "/kino/_img/filmbilder/p.jpg"),
                         (proxy + "/kino/_img/filmbilder/p.jpg", own))
        self.assertEqual(server._picture("/kino/_img/filmbilder/p.jpg"), (own, None))
        self.assertEqual(server._picture("//www.berlin.de/kino/_img/filmbilder/p.jpg"), (own, None))
        self.assertEqual(server._picture(own), (own, None))
        self.assertEqual(server._picture(""), (None, None))
        self.assertEqual(server._picture(None), (None, None))

    def test_starts_are_newest_first(self) -> None:
        starts = [film["start"] for film in self.overview["films"] if not film["top"] and film["start"]]
        self.assertEqual(starts, sorted(starts, reverse=True))

    def test_a_teaser_without_text_is_no_error(self) -> None:
        film = next(f for f in self.overview["films"] if f["id"] == 317796)
        self.assertEqual(film["title"], "Nacht aus Glas")
        self.assertEqual(film["teaser"], "")

    def test_cinemas_are_offered_for_the_editor(self) -> None:
        rows = self.overview["cinemas"]
        yorck = next(row for row in rows if row["value"] == "30202")
        self.assertEqual(yorck["label"], "Yorck/New Yorck")
        self.assertFalse(any(row["label"].startswith("<") for row in rows))
        self.assertGreater(len(rows), 80)

    def test_a_page_without_films(self) -> None:
        self.assertEqual(server.parse_overview("<html><h1>nichts</h1></html>")["films"], [])


class ParseFilm(unittest.TestCase):
    def test_title_description_and_data(self) -> None:
        film = server.parse_film(page("film.html"), 317282)
        self.assertEqual(film["title"], "Der Wolkenberg")
        self.assertTrue(film["description"].startswith("Lena wird als Botin"))
        self.assertEqual(film["genre"], "Action")
        self.assertEqual(film["runtime"], 158)
        self.assertEqual(film["fsk"], "12")
        self.assertEqual(film["start"], "2026-11-19")
        self.assertEqual(film["director"], "Friedrich Danner")
        self.assertIn("Mira Rehberg", film["cast"])
        self.assertEqual(film["still"], "https://www.berlin.de/kino/_img/filmbilder/pic_317282_979518.jpg")

    def test_a_film_without_start_picture_or_running_time(self) -> None:
        film = server.parse_film(page("film_noPoster.html"), 75910)
        self.assertEqual(film["title"], "Hafenkante (OmU)")
        self.assertNotIn("start", film)
        self.assertIsNone(film["still"])
        self.assertEqual(film["genre"], "Action")
        self.assertEqual(film["runtime"], 100)
        self.assertEqual(film["year"], 1971)


class ParseCinema(unittest.TestCase):
    def test_films_with_their_shows(self) -> None:
        cinema = server.parse_cinema(page("cinema.html"))
        self.assertEqual(cinema["name"], "Yorck/New Yorck")
        by_id = {film["id"]: film for film in cinema["films"]}
        self.assertEqual(len(cinema["films"]), 7)
        french = by_id[75910]
        self.assertEqual(french["title"], "Hafenkante (OmU)")
        self.assertEqual(french["shows"][0], {"date": "2026-12-10", "time": "21:00", "note": "OmU"})
        self.assertEqual(len(french["shows"]), 7)
        self.assertEqual(by_id[317159]["shows"], [{"date": "2026-12-13", "time": "13:50", "note": ""}])
        # a row that names two times makes two shows
        self.assertEqual(by_id[315668]["shows"][:2],
                         [{"date": "2026-12-09", "time": "14:45", "note": ""},
                          {"date": "2026-12-09", "time": "17:45", "note": ""}])

    def test_the_public_transport_lists_are_not_films(self) -> None:
        for name in ("cinema.html", "cinema_fsk.html"):
            cinema = server.parse_cinema(page(name))
            self.assertTrue(cinema["name"])
            self.assertTrue(cinema["films"])
            for film in cinema["films"]:
                self.assertTrue(film["title"])
                self.assertTrue(film["shows"])
                self.assertTrue(all(show["time"][:2].isdigit() for show in film["shows"]))


class Versions(unittest.TestCase):
    """A film that Berlin.de lists again as another version is shown once."""

    def test_the_version_at_the_end_of_a_title(self) -> None:
        plain = "2m² - Wo ist dein Platz für die Ewigkeit"
        for title, base, rank in (
            ("Eisensturm 3D", "Eisensturm", 2),
            ("Hafenkante (OmU)", "Hafenkante", 1),
            ("Ein Film (Deutsch/MXP 2D)", "Ein Film", 1),
            ("Ein Film (OV)", "Ein Film", 1),
            ("Film (IMAX 3D)", "Film", 2),
            ("Film IMAX 3D", "Film", 2),
            ("Film OV", "Film", 1),
            ("Ach, du Fröhliche (1995)", "Ach, du Fröhliche (1995)", 0),
            (plain, plain, 0),
            ("2 Aile Arasinda", "2 Aile Arasinda", 0),
        ):
            self.assertEqual(server._version(title), (base, rank), title)

    def test_a_kept_overview_loses_its_twins_too(self) -> None:
        # an overview read by an earlier version of the widget still has both versions
        twins = [
            {"id": 1, "title": "Film", "poster": None, "teaser": "", "top": False, "start": None, "rank": 1},
            {"id": 2, "title": "Film 3D", "poster": None, "teaser": "", "top": False, "start": None, "rank": 2},
        ]
        running, _ = server._all_films({"films": twins}, "2026-12-09", "now")
        self.assertEqual([film["id"] for film in running], [1])

    def test_a_film_listed_again_as_3d_is_shown_once(self) -> None:
        films = server.parse_overview(page("index.html"))["films"]
        titles = [film["title"] for film in films]
        self.assertIn("Eisensturm", titles)
        self.assertNotIn("Eisensturm 3D", titles)
        self.assertIn("Herr Lindgrün", titles)
        self.assertNotIn("Herr Lindgrün 3D", titles)
        self.assertEqual(len(films), 39)
        self.assertEqual(len(films), len({film["id"] for film in films}))

    def test_which_version_stays(self) -> None:
        films = [
            {"id": 1, "title": "Film 3D", "poster": "p3d", "top": False, "start": "2026-12-16"},
            {"id": 2, "title": "Film (OmU)", "poster": None, "top": True, "start": None},
            {"id": 3, "title": "film", "poster": None, "top": False, "start": None},
        ]
        kept = server._without_versions(films)
        self.assertEqual([film["id"] for film in kept], [3], "the film without a version, in the first one's place")
        self.assertEqual(kept[0]["title"], "film")
        self.assertEqual(kept[0]["poster"], "p3d", "it takes the poster of the other")
        self.assertTrue(kept[0]["top"])
        self.assertEqual(kept[0]["start"], "2026-12-16")

    def test_a_film_without_a_twin_stays_as_it_is(self) -> None:
        films = [
            {"id": 1, "title": "Film (OmU)", "poster": "a", "top": False},
            {"id": 2, "title": "Anderer Film 3D", "poster": "b", "top": False},
            {"id": 3, "title": "Ach, du Fröhliche", "poster": "c", "top": False},
            {"id": 4, "title": "Ach, Du Fröhliche (1995)", "poster": "d", "top": False},
        ]
        kept = server._without_versions([dict(film) for film in films])
        self.assertEqual([film["id"] for film in kept], [1, 2, 3, 4])

    def test_the_shows_of_the_versions_are_joined(self) -> None:
        films = [
            {"id": 1, "title": "Film 3D", "cinemas": [
                {"name": "A", "shows": [{"date": "2026-12-10", "time": "20:00", "note": ""}]}]},
            {"id": 2, "title": "Film", "cinemas": [
                {"name": "A", "shows": [{"date": "2026-12-11", "time": "21:00", "note": "OmU"}]},
                {"name": "B", "shows": [{"date": "2026-12-12", "time": "19:30", "note": ""}]},
            ]},
        ]
        kept = server._without_versions(films)
        self.assertEqual(len(kept), 1)
        self.assertEqual(kept[0]["title"], "Film")
        self.assertEqual(kept[0]["id"], 2)
        self.assertEqual([(c["name"], [s["time"] for s in c["shows"]]) for c in kept[0]["cinemas"]],
                         [("A", ["20:00", "21:00"]), ("B", ["19:30"])])


class Summaries(unittest.TestCase):
    def test_the_first_sentences_up_to_the_limit(self) -> None:
        summary = server.shorten(DESCRIPTION, limit=150)
        self.assertLessEqual(len(summary), 150)
        self.assertEqual(summary, "Lena wird als Botin zu den Wolkenpielen gerufen. "
                         "Gemeinsam mit drei weiteren Wanderern aus dem Tal reist sie hinauf zum Berg.")

    def test_a_short_text_stays_as_it_is(self) -> None:
        self.assertEqual(server.shorten("Ein kurzer Text. Noch einer."), "Ein kurzer Text. Noch einer.")
        self.assertEqual(server.shorten(""), "")
        self.assertEqual(server.shorten(None), "")

    def test_at_most_three_sentences(self) -> None:
        sentences = " ".join(
            f"Satz Nummer {number} ist ein Satz mit vielen Worten, damit er lang wird."
            for number in range(1, 6)
        )
        self.assertEqual(server.shorten(sentences, limit=200).count("."), 3)

    def test_a_first_sentence_longer_than_the_limit_is_cut_at_a_word(self) -> None:
        summary = server.shorten(LONG_FIRST, limit=80)
        self.assertTrue(summary.endswith(" …"))
        self.assertLessEqual(len(summary), 81)
        self.assertNotIn("zweite Satz", summary)

    def test_a_period_after_a_number_or_an_abbreviation_ends_no_sentence(self) -> None:
        text = ("Lena wird zu den 50. Spielen gerufen, z. B. im Kapitol. Nr. 3 ist das Kapitol. "
                "Dann kommt der Dr. Winter. Es ist soweit!")
        self.assertEqual(server._sentences(text), [
            "Lena wird zu den 50. Spielen gerufen, z. B. im Kapitol.",
            "Nr. 3 ist das Kapitol.",
            "Dann kommt der Dr. Winter.",
            "Es ist soweit!",
        ])
        self.assertEqual(server.shorten("Lena wird zu den 50. Spielen gerufen, die strengere Regeln haben. Noch ein Satz.", 40),
                         "Lena wird zu den 50. Spielen gerufen …")

    def test_the_teaser_ends_with_an_ellipsis(self) -> None:
        self.assertEqual(server._teaser_text("Lena wird auserwählt ..."), "Lena wird auserwählt …")
        self.assertEqual(server._teaser_text("Alles klar."), "Alles klar.")
        self.assertEqual(server._teaser_text(""), "")

    def test_the_answer_of_the_api(self) -> None:
        self.assertEqual(server._parse_ai('{"summary": "Zwei Sätze."}', 220), "Zwei Sätze.")
        self.assertEqual(server._parse_ai('```json\n{"summary": "In Klammern."}\n```', 220), "In Klammern.")
        self.assertEqual(server._parse_ai('Hier ist der Text: {"summary": "Gefunden."} Ende', 220), "Gefunden.")
        self.assertIsNone(server._parse_ai("Kein JSON.", 220))
        self.assertIsNone(server._parse_ai('{"text": "anderes Feld"}', 220))

    def test_a_long_answer_loses_its_last_sentences(self) -> None:
        three = ("Erster Satz. Zweiter Satz, der etwas länger ist. Dritter Satz, der diesmal "
                 "ganz viel länger ist als die beiden anderen Sätze zusammen.")
        self.assertEqual(server._fitted(three, 220), three)
        self.assertEqual(server._fitted(three, 60), "Erster Satz. Zweiter Satz, der etwas länger ist.")
        self.assertEqual(server._fitted(three, 40), "Erster Satz.")
        self.assertEqual(server._fitted("Ein einziger Satz, der viel zu lang ist für die Karte.", 20),
                         "Ein einziger Satz …")
        self.assertEqual(server._parse_ai(json.dumps({"summary": three}), 40), "Erster Satz.")

    def test_the_prompt_asks_for_the_language_and_the_length(self) -> None:
        system, user = server._prompt("de", 150)
        self.assertIn("Schreibe in Deutsch", system)
        self.assertIn("höchstens 150 Zeichen", system)
        self.assertIn("{title}", user)
        self.assertIn("Englisch", server._prompt("en", 220)[0])


class Programme(unittest.TestCase):
    def setUp(self) -> None:
        patcher = patch.object(server, "_now", frozen_now)
        patcher.start()
        self.addCleanup(patcher.stop)

    def run_fetch(self, options: dict, folder: Path, ai: FakeAI | None = None,
                  berlin: FakeBerlin | None = None, preview: bool = False,
                  placement: str = "") -> dict:
        berlin = berlin or FakeBerlin()
        ai = ai or FakeAI()
        with patch.object(server, "_get", berlin), patch.object(server, "_post_json", ai), \
                patch.object(server, "_picture_exists", lambda url: True):
            return server.fetch(options, settings(), ctx={
                "data_dir": str(folder), "preview": preview, "placement_id": placement,
            })

    def ids_of(self, options: dict, folder: Path) -> set[int]:
        seen: set[int] = set()
        number = 1
        while True:
            data = self.run_fetch({**options, "page": number}, folder)
            seen |= {film["id"] for film in data["items"]}
            if number >= data["pages"]:
                return seen
            number += 1

    def test_all_cinemas_show_top_films_and_the_starts_up_to_today(self) -> None:
        data = self.run_fetch({"layout": "6", "page": 1}, data_dir())
        self.assertEqual(data["scope"], "all")
        self.assertEqual(data["page"], 1)
        self.assertEqual(len(data["items"]), 6)
        self.assertEqual(data["items"][0]["title"], "Der Wolkenberg")
        self.assertTrue(all(film["start"] is None or film["start"] <= data["date"] for film in data["items"]))
        self.assertEqual(data["source"], "Berlin.de")
        self.assertFalse(data["stale"])
        self.assertTrue(data["updated"].startswith("2026-"))

    def test_every_page_has_films_and_none_twice(self) -> None:
        folder = data_dir()
        seen: list[int] = []
        number = 1
        while True:
            data = self.run_fetch({"layout": "6", "page": number}, folder)
            self.assertEqual(len(data["items"]), min(6, data["total"] - len(seen)))
            seen += [film["id"] for film in data["items"]]
            if number >= data["pages"]:
                break
            number += 1
        self.assertEqual(len(seen), data["total"])
        self.assertEqual(len(seen), len(set(seen)))

    def test_running_upcoming_or_both(self) -> None:
        folder = data_dir()
        running = self.ids_of({"programme": "now"}, folder)
        upcoming = self.ids_of({"programme": "upcoming"}, folder)
        both = self.ids_of({"programme": "both"}, folder)
        self.assertLess(len(running), 39, "the starts of the weeks ahead are not running yet")
        self.assertEqual(len(running) + len(upcoming), 39)
        self.assertFalse(running & upcoming)
        self.assertEqual(both, running | upcoming)
        # what is shown by default
        self.assertEqual(self.ids_of({}, folder), running)

    def test_upcoming_films_come_soonest_first_and_say_when_they_start(self) -> None:
        folder = data_dir()
        data = self.run_fetch({"programme": "upcoming", "layout": "9", "page": 1}, folder)
        self.assertEqual(data["selection"], "upcoming")
        self.assertEqual(len(data["items"]), 9)
        starts = [film["start"] for film in data["items"]]
        self.assertEqual(starts, sorted(starts))
        self.assertGreater(starts[0], data["date"])
        self.assertTrue(all(film["upcoming"] for film in data["items"]))

    def test_both_shows_the_running_films_first(self) -> None:
        folder = data_dir()
        flags: list[bool] = []
        number = 1
        while True:
            data = self.run_fetch({"programme": "both", "page": number}, folder)
            flags += [film["upcoming"] for film in data["items"]]
            if number >= data["pages"]:
                break
            number += 1
        self.assertEqual(flags, sorted(flags))
        self.assertIn(True, flags)
        self.assertIn(False, flags)
        self.assertTrue(all(not film["upcoming"] for film in self.run_fetch({"programme": "now", "page": 1}, folder)["items"]))

    def test_an_unknown_selection_shows_the_running_films(self) -> None:
        folder = data_dir()
        self.assertEqual(self.ids_of({"programme": "nonsense"}, folder), self.ids_of({"programme": "now"}, folder))
        self.assertEqual(self.ids_of({"upcoming": True}, folder), self.ids_of({"programme": "both"}, folder),
                         "the option of an earlier version of the widget")

    def test_the_chosen_cinemas_know_no_upcoming_films(self) -> None:
        data = self.run_fetch({"scope": "cinemas", "cinemas": ["30202"], "programme": "upcoming"}, data_dir())
        self.assertEqual(data["selection"], "now")
        self.assertTrue(all(not film["upcoming"] for film in data["items"]))

    def test_the_layout_decides_how_many_films_a_page_holds(self) -> None:
        folder = data_dir()
        for layout, count in (("6", 6), ("8", 8), ("9", 9)):
            data = self.run_fetch({"layout": layout, "page": 1}, folder)
            self.assertEqual(len(data["items"]), count, layout)
            self.assertEqual(data["layout"], layout)
            self.assertEqual(data["pages"], -(-data["total"] // count))
        unknown = self.run_fetch({"layout": "nonsense", "page": 1}, folder)
        self.assertEqual(len(unknown["items"]), 6)

    def test_a_page_beyond_the_last_shows_the_last(self) -> None:
        data = self.run_fetch({"page": 99}, data_dir())
        self.assertEqual(data["page"], data["pages"])
        self.assertTrue(data["items"])

    def test_the_page_zero_shows_the_next_page_on_every_render(self) -> None:
        # thirteen films make three pages: every render shows the next page,
        # and after the last one the first again
        overview = {"films": [{"id": number, "title": f"Film {number}", "poster": None, "teaser": "",
                               "top": False, "start": None, "rank": number} for number in range(1, 14)]}
        folder = data_dir()
        with patch.object(server, "_overview", lambda data_dir, overview=overview: (overview, False)):
            pages = [self.run_fetch({"page": 0}, folder)["page"] for _ in range(5)]
            fixed = [self.run_fetch({"page": 2}, folder)["page"] for _ in range(3)]
            after = self.run_fetch({"page": 0}, folder)["page"]
            unreadable = self.run_fetch({"page": "keine Zahl"}, folder)["page"]
        self.assertEqual(pages, [1, 2, 3, 1, 2])
        self.assertEqual(fixed, [2, 2, 2])
        self.assertEqual(after, 3, "a page chosen by number does not turn")
        self.assertEqual(unreadable, 1)

    def test_a_preview_shows_the_next_page_without_turning(self) -> None:
        overview = {"films": [{"id": number, "title": f"Film {number}", "poster": None, "teaser": "",
                               "top": False, "start": None, "rank": number} for number in range(1, 14)]}
        folder = data_dir()
        with patch.object(server, "_overview", lambda data_dir, overview=overview: (overview, False)):
            seen = [self.run_fetch({"page": 0}, folder, preview=True)["page"] for _ in range(3)]
            shown = [self.run_fetch({"page": 0}, folder)["page"] for _ in range(2)]
        self.assertEqual(seen, [1, 1, 1])
        self.assertEqual(shown, [1, 2], "the display paints the page the preview promised, then the next")

    def test_every_placement_turns_on_its_own(self) -> None:
        overview = {"films": [{"id": number, "title": f"Film {number}", "poster": None, "teaser": "",
                               "top": False, "start": None, "rank": number} for number in range(1, 14)]}
        folder = data_dir()
        with patch.object(server, "_overview", lambda data_dir, overview=overview: (overview, False)):
            first = self.run_fetch({"page": 0}, folder, placement="page/a@display")["page"]
            second = self.run_fetch({"page": 0}, folder, placement="page/b@display")["page"]
            again = self.run_fetch({"page": 0}, folder, placement="page/a@display")["page"]
        self.assertEqual((first, second, again), (1, 1, 2))

    def test_one_page_needs_no_turn(self) -> None:
        overview = {"films": [{"id": 1, "title": "Film", "poster": None, "teaser": "", "top": False,
                               "start": None, "rank": 1}]}
        folder = data_dir()
        with patch.object(server, "_overview", lambda data_dir, overview=overview: (overview, False)):
            pages = [self.run_fetch({"page": 0}, folder)["page"] for _ in range(3)]
        self.assertEqual(pages, [1, 1, 1])
        self.assertFalse((folder / "turn_0.json").exists())

    def test_a_film_has_summary_and_data(self) -> None:
        data = self.run_fetch({"page": 1}, data_dir())
        film = next(f for f in data["items"] if f["id"] == 317282)
        self.assertEqual(film["genre"], "Action")
        self.assertEqual(film["runtime"], 158)
        self.assertEqual(film["fsk"], "12")
        self.assertEqual(film["start"], "2026-11-19")
        self.assertTrue(film["image"].startswith("https://imgproxy.berlinonline.net/"))
        self.assertTrue(film["image_fallback"].startswith("https://www.berlin.de/kino/_img/filmbilder/"))
        self.assertTrue(film["summary"])
        self.assertEqual(film["url"], "https://www.berlin.de/kino/_bin/filmdetail.php/317282/")
        self.assertNotIn("description", film, "the widget is given only what it shows")

    def test_a_film_whose_page_is_missing_still_gets_its_teaser(self) -> None:
        data = self.run_fetch({"page": 1}, data_dir(), FakeAI(fail=True))
        film = next(f for f in data["items"] if f["id"] == 316653)
        self.assertEqual(film["title"], "Ein Sommer am Kanal")
        self.assertTrue(film["summary"].endswith("…"), film["summary"])
        self.assertTrue(film["image"])

    def test_without_a_key_the_description_is_shortened(self) -> None:
        ai = FakeAI()
        folder = data_dir()
        with patch.object(server, "_get", FakeBerlin()):
            data = server.fetch({"page": 1}, {}, ctx={"data_dir": str(folder)})
        self.assertEqual(ai.calls, 0)
        film = next(f for f in data["items"] if f["id"] == 317282)
        self.assertTrue(film["summary"].startswith("Lena wird als Botin"))
        self.assertLessEqual(len(film["summary"]), server.SUMMARY_CHARS["6"], "as long as a card has room for")
        self.assertEqual(film["ai"], "no_api_key")
        self.assertEqual(data["ai_used"], 0)

    def test_a_wide_cell_gets_shorter_summaries(self) -> None:
        ai = FakeAI()
        folder = data_dir()
        with patch.object(server, "_get", FakeBerlin()), patch.object(server, "_post_json", ai):
            server.programme({"layout": "6", "page": 1}, settings(), folder,
                             ctx={"data_dir": str(folder), "cell_w": 1200, "cell_h": 1600})
            server.programme({"layout": "6", "page": 1}, settings(), folder,
                             ctx={"data_dir": str(folder), "cell_w": 1200, "cell_h": 800})
        asked = [p["messages"][0]["content"] for p in ai.payloads]
        self.assertTrue(any(f"höchstens {server.SUMMARY_CHARS['6']} Zeichen" in text for text in asked))
        self.assertTrue(any(f"höchstens {server.SUMMARY_CHARS_WIDE['6']} Zeichen" in text for text in asked))
        self.assertFalse(server._is_wide({}), "a cell of unknown shape")

    def test_the_summary_is_as_long_as_the_layout_has_room_for(self) -> None:
        ai = FakeAI()
        folder = data_dir()
        self.run_fetch({"layout": "6", "page": 1}, folder, ai)
        self.assertIn(f"höchstens {server.SUMMARY_CHARS['6']} Zeichen", ai.payloads[0]["messages"][0]["content"])
        self.run_fetch({"layout": "8", "page": 1}, folder, ai)
        self.assertIn("höchstens 220 Zeichen", ai.payloads[-1]["messages"][0]["content"])
        eight = self.run_fetch({"layout": "8", "page": 1}, folder, FakeAI(fail=True))
        film = next(f for f in eight["items"] if f["id"] == 317282)
        self.assertLessEqual(len(film["summary"]), server.SUMMARY_CHARS["8"])

    def test_the_api_summarises_every_film_once(self) -> None:
        ai = FakeAI()
        folder = data_dir()
        first = self.run_fetch({"page": 1}, folder, ai)
        self.assertEqual(ai.calls, 6)
        self.assertEqual(first["ai_used"], 6)
        self.assertTrue(all(film["summary"].startswith("KI-Text zu ") for film in first["items"]))
        self.assertTrue(any("Lena" in p["messages"][1]["content"] for p in ai.payloads),
                        "the API is given the film's description")
        second = self.run_fetch({"page": 1}, folder, ai)
        self.assertEqual(ai.calls, 6, "the second render reads the kept summaries")
        self.assertEqual([f["ai"] for f in second["items"]], ["cache"] * 6)

    def test_a_server_without_json_mode_is_asked_again(self) -> None:
        ai = FakeAI(refuse_json_mode=True)
        data = self.run_fetch({"page": 1}, data_dir(), ai)
        self.assertEqual(data["ai_used"], 6)
        self.assertEqual(ai.calls, 12)

    def test_a_failing_api_is_left_alone(self) -> None:
        ai = FakeAI(fail=True)
        folder = data_dir()
        data = self.run_fetch({"page": 1}, folder, ai)
        self.assertEqual(data["ai_used"], 0)
        film = next(f for f in data["items"] if f["id"] == 317282)
        self.assertTrue(film["summary"].startswith("Lena wird als Botin"))
        self.assertEqual(film["ai"], "OSError")
        self.assertGreaterEqual(ai.calls, 1)
        self.assertLessEqual(ai.calls, server.AI_WORKERS, "the films are asked about four at a time")
        calls = ai.calls
        later = self.run_fetch({"page": 2}, folder, ai)
        self.assertEqual(ai.calls, calls, "after the failure the API is left in peace")
        self.assertTrue(all(film["ai"] == "OSError" for film in later["items"]))

    def test_switched_off_the_api_is_not_asked(self) -> None:
        ai = FakeAI()
        data = self.run_fetch({"page": 1, "ai_summary": False}, data_dir(), ai)
        self.assertEqual(ai.calls, 0)
        self.assertTrue(all(film["ai"] == "off" for film in data["items"]))

    def test_when_the_time_ran_out_the_description_serves(self) -> None:
        ai = FakeAI()
        with patch.object(server, "AI_BUDGET_S", -1):
            data = self.run_fetch({"page": 1}, data_dir(), ai)
        self.assertEqual(ai.calls, 0)
        self.assertTrue(all(film["ai"] == "budget" for film in data["items"]))
        self.assertTrue(all(film["summary"] for film in data["items"] if film["id"] != 317796))
    def test_the_chosen_cinemas_and_their_shows(self) -> None:
        data = self.run_fetch({"page": 1, "scope": "cinemas", "cinemas": ["30202"]}, data_dir(),
                              ai=FakeAI(fail=True))
        self.assertEqual(data["scope"], "cinemas")
        self.assertEqual(data["cinemas"], ["Yorck/New Yorck"])
        self.assertEqual(data["total"], 7)
        film = next(f for f in data["items"] if f["id"] == 75910)
        self.assertEqual(film["cinemas"][0]["name"], "Yorck/New Yorck")
        self.assertEqual(film["cinemas"][0]["shows"][0], {"date": "2026-12-10", "time": "21:00", "note": "OmU"})
        self.assertEqual(len(film["cinemas"][0]["shows"]), 3)
        self.assertTrue(all(show["date"] >= data["date"] for show in film["cinemas"][0]["shows"]))
        self.assertTrue(film["summary"].startswith("Die Ermittlerin Hanne Krüger"))

    def test_a_film_whose_last_show_was_yesterday_is_left_out(self) -> None:
        # on 14 December only the films with a show from that day on remain
        with patch.object(server, "_now", lambda: server.datetime.fromisoformat("2026-12-14T12:00:00+01:00")):
            data = self.run_fetch({"page": 1, "scope": "cinemas", "cinemas": ["30202"]}, data_dir())
        shown = [film["id"] for film in data["items"]]
        self.assertNotIn(317159, shown)  # its only show was on Sunday
        self.assertNotIn(148571, shown)
        self.assertIn(317167, shown)
        self.assertEqual(data["total"], 5)

    def test_a_film_in_two_cinemas_is_listed_once(self) -> None:
        folder = data_dir()
        yorck = self.ids_of({"scope": "cinemas", "cinemas": ["30202"]}, folder)
        fsk = self.ids_of({"scope": "cinemas", "cinemas": ["30200"]}, folder)
        both = self.ids_of({"scope": "cinemas", "cinemas": ["30202", "30200"]}, folder)
        self.assertEqual(both, yorck | fsk)
        self.assertGreater(len(yorck), 0)
        self.assertGreater(len(fsk), 0)

        pages = {
            "1": {"name": "Eins", "films": [{"id": 7, "title": "Sieben (OmU)", "shows": [
                {"date": "2026-12-10", "time": "20:00", "note": "OmU"}]}]},
            "2": {"name": "Zwei", "films": [
                {"id": 7, "title": "Sieben", "shows": [{"date": "2026-12-11", "time": "21:30", "note": ""}]},
                {"id": 8, "title": "Acht", "shows": [{"date": "2026-12-01", "time": "21:30", "note": ""}]},
            ]},
        }
        with patch.object(server, "_cinema", lambda cinema_id, folder: pages[cinema_id]):
            films, names = server._cinema_films(["1", "2"], folder, "2026-12-09")
        self.assertEqual(names, ["Eins", "Zwei"])
        self.assertEqual([film["id"] for film in films], [7])
        self.assertEqual([(c["name"], c["shows"][0]["time"]) for c in films[0]["cinemas"]],
                         [("Eins", "20:00"), ("Zwei", "21:30")])

    def test_at_most_six_cinemas_are_read(self) -> None:
        self.assertEqual(server._chosen_cinemas({"cinemas": ["1", "2", "3", "4", "5", "6", "7", "8"]}),
                         ["1", "2", "3", "4", "5", "6"])
        self.assertEqual(server._chosen_cinemas({"cinemas": "30202"}), ["30202"])
        self.assertEqual(server._chosen_cinemas({"cinemas": ["a", "", None, "30202", "30202"]}), ["30202"])

    def test_without_a_chosen_cinema_all_are_shown(self) -> None:
        self.assertEqual(self.run_fetch({"page": 1, "scope": "cinemas"}, data_dir())["scope"], "all")
        data = self.run_fetch({"page": 1, "scope": "cinemas", "cinemas": "not a number"}, data_dir())
        self.assertEqual(data["scope"], "all")

    def test_a_film_without_a_poster_gets_the_picture_from_its_page(self) -> None:
        data = self.run_fetch({"page": 1, "scope": "cinemas", "cinemas": ["30202"]}, data_dir())
        film = next(f for f in data["items"] if f["id"] == 315668)
        self.assertEqual(film["image_kind"], "poster")
        self.assertIn("p_315668_Plakat600.jpg", film["image"])
        film = next(f for f in data["items"] if f["id"] == 75910)  # no poster of its own, no picture
        self.assertEqual(film["image"], "https://www.berlin.de/kino/_img/filmbilder/p_75910_Plakat600.jpg",
                         "the poster is looked for under the film's number")

        def only_known(url: str) -> bool:
            return "p_315668_" in url

        folder = data_dir()
        with patch.object(server, "_get", FakeBerlin()), patch.object(server, "_post_json", FakeAI()), \
                patch.object(server, "_picture_exists", only_known):
            data = server.fetch({"scope": "cinemas", "cinemas": ["30202"]}, settings(), ctx={"data_dir": str(folder)})
        self.assertIn("p_315668_Plakat600.jpg", next(f for f in data["items"] if f["id"] == 315668)["image"])
        french = next(f for f in data["items"] if f["id"] == 75910)
        self.assertIsNone(french["image"], "it has neither a poster nor a picture")

    def test_a_missing_poster_is_looked_for_again(self) -> None:
        folder = data_dir()
        answers = iter([False, True])
        old = time.time() - 7 * 3600
        with patch.object(server, "_picture_exists", lambda url: next(answers)):
            self.assertIsNone(server._named_poster(1, folder))
            self.assertIsNone(server._named_poster(1, folder), "kept for six hours")
            os.utime(folder / "poster_1.json", (old, old))
            self.assertTrue(server._named_poster(1, folder), "asked for again")
            os.utime(folder / "poster_1.json", (old, old))
            self.assertTrue(server._named_poster(1, folder), "a poster found is kept for a week")

    def test_berlin_de_unreachable_with_nothing_kept(self) -> None:
        data = self.run_fetch({"page": 1}, data_dir(), berlin=FakeBerlin(reachable=False))
        self.assertIn("nicht erreichbar", data["error"])
        with patch.object(server, "_get", FakeBerlin(reachable=False)):
            english = server.fetch({"page": 1, "language": "en"}, {}, ctx={"data_dir": str(data_dir())})
        self.assertIn("not reachable", english["error"])

    def test_berlin_de_unreachable_shows_the_last_programme(self) -> None:
        folder = data_dir()
        self.run_fetch({"page": 1}, folder)
        old = time.time() - 7 * 3600  # the kept programme is older than six hours
        os.utime(folder / "programme.json", (old, old))
        berlin = FakeBerlin(reachable=False)
        data = self.run_fetch({"page": 1}, folder, berlin=berlin)
        self.assertTrue(data["stale"])
        self.assertEqual(len(data["items"]), 6)
        self.assertEqual(berlin.urls, [server.INDEX_URL])

    def test_the_overview_is_read_once_and_kept(self) -> None:
        berlin = FakeBerlin()
        folder = data_dir()
        self.run_fetch({"page": 1}, folder, berlin=berlin)
        self.assertEqual(berlin.urls.count(server.INDEX_URL), 1)
        before = len(berlin.urls)
        self.run_fetch({"page": 1}, folder, berlin=berlin)
        self.assertEqual(len(berlin.urls), before, "everything on the page is kept")

    def test_an_overview_read_earlier_is_read_again(self) -> None:
        # an earlier version of the widget kept the posters at their own addresses
        folder = data_dir()
        berlin = FakeBerlin()
        self.run_fetch({"page": 1}, folder, berlin=berlin)
        old = json.loads((folder / "programme.json").read_text(encoding="utf-8"))
        old.pop("read")
        for film in old["films"]:
            film["poster"] = film.pop("poster_fallback", None) or film["poster"]
        (folder / "programme.json").write_text(json.dumps(old), encoding="utf-8")
        before = berlin.urls.count(server.INDEX_URL)
        data = self.run_fetch({"page": 1}, folder, berlin=berlin)
        self.assertEqual(berlin.urls.count(server.INDEX_URL), before + 1, "the overview is read again")
        self.assertTrue(data["items"][0]["image"].startswith("https://imgproxy.berlinonline.net/"))

    def test_the_choices_for_the_editor(self) -> None:
        server._MEMORY.update(t=0.0, rows=None)
        with patch.object(server, "_get", FakeBerlin()):
            rows = server.choices("cinemas")
        self.assertIn({"value": "30202", "label": "Yorck/New Yorck"}, rows)
        self.assertEqual(server.choices("anything else"), [])
        server._MEMORY.update(t=0.0, rows=None)
        with patch.object(server, "_get", FakeBerlin(reachable=False)):
            rows = server.choices("cinemas")
        self.assertEqual(len(rows), len(server.FALLBACK_CINEMAS))
        self.assertIn({"value": "30202", "label": "Yorck/New Yorck"}, rows)


if __name__ == "__main__":
    unittest.main(verbosity=1)
