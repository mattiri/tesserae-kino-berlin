# Copyright (C) 2026 Matti Riemer
# Licensed under the GNU Affero General Public License, version 3 or later:
# https://github.com/mattiri/tesserae-kino-berlin/blob/main/LICENSE

"""kino_berlin: the films showing in Berlin's cinemas, from Berlin.de.

Berlin.de publishes the programme of every cinema in Berlin and its
surroundings (https://www.berlin.de/kino/). The widget reads three kinds
of page there:

* the overview, whose teasers carry a film's poster, its title and the
  first words of its description. They come in two groups: "Top-Filme",
  the editorial picks, and "Filmstarts", by the day the films started;
* a cinema's page, which lists the cinema's films with their showtimes;
* a film's page, with the full description and the film's data (genre,
  running time, age rating, director, cast).

The cell's ``scope`` option chooses what is shown. ``all``, the default,
shows the top films and the starts of the overview in all cinemas;
``cinemas`` shows the programme of the cinemas chosen in the cell, each
film with the cinema's next shows.

With ``all``, the ``programme`` option chooses among the overview's
films: those running now (the default), only those that start later, or
both. A film that did not start yet carries its day, and the widget
shows it.

The ``layout`` option says how many films a page holds, and ``page``
which page is shown: a fixed number, or, with 0, a new one on every
render for a display (after the last page the first again). A film that
Berlin.de lists a second time as another version (3D, OV, OmU) is shown
once.

Each film's description is shortened to two or three sentences. When an
OpenAI-compatible API is set up in the widget's settings, it writes that
summary; without one, the first sentences of the description are used.
A summary is as long as the layout's cards have room for, so that it
shows whole. Every summary is kept on disk, so a film is summarised once.
"""

from __future__ import annotations

import html
import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

try:  # the server's own timezone, for a system without zone data
    from app.tz_resolve import app_timezone
except Exception:  # noqa: BLE001 - an older server: the host's local time then
    app_timezone = None  # type: ignore[assignment]

INDEX_URL = "https://www.berlin.de/kino/_bin/index.php"
CINEMA_URL = "https://www.berlin.de/kino/_bin/kinodetail.php/"
FILM_URL = "https://www.berlin.de/kino/_bin/filmdetail.php/"
SOURCE_URL = "https://www.berlin.de/kino/"
PICTURES = "https://www.berlin.de/kino/_img/filmbilder/"
# Most films have their poster under this name. The overview names the
# picture of each film it shows, so this is only asked for a film that
# comes from a cinema's programme.
POSTER = PICTURES + "p_{id}_Plakat600.jpg"

USER_AGENT = "tesserae-widget-kino-berlin/0.1 (+kino_berlin)"
HTTP_TIMEOUT_S = 12

PROGRAM_CACHE_S = 6 * 3600
# What a kept overview must have been written by. One read before the
# pictures came through Berlin.de's image proxy holds addresses a browser
# is no longer given, so it is read again once.
OVERVIEW_READ = 2
CINEMA_CACHE_S = 3 * 3600
FILM_CACHE_S = 2 * 86400
FILM_RETRY_S = 1800
POSTER_CACHE_S = 7 * 86400

AI_TIMEOUT_S = 15
# The summaries of a page are asked for in parallel, four at a time. A
# render spends at most this much on them; films left over get the
# description's first sentences and are asked for again next time.
AI_WORKERS = 4
AI_BUDGET_S = 15
# After the API failed once it is left alone for this long.
AI_RETRY_S = 1800
DEFAULT_AI_BASE = "https://api.mistral.ai/v1"
DEFAULT_AI_MODEL = "mistral-small-latest"
PROMPT_VERSION = "2"
AI_TEXT_CHARS = 3000
# How many characters of summary a card of a layout has room for (on a
# panel of 1200 by 1600). A longer summary would be cut at its last line.
# Measured on a panel of 1200 by 1600: a line holds about 34 characters
# in the layouts with three columns and 28 in the one with four; the
# budgets leave a tenth of the room for lines that break early.
SUMMARY_CHARS = {"6": 105, "8": 220, "9": 85}
# The same for a cell that is wider than it is tall: with six films the
# poster and the text of a card are narrower there, so fewer characters fit.
SUMMARY_CHARS_WIDE = {"6": 90, "8": 220, "9": 85}
DEFAULT_SUMMARY = 220
# what the API may go over that before the summary loses its last sentences
SUMMARY_SLACK = 10

LAYOUTS = {"6": (3, 2), "8": (4, 2), "9": (3, 3)}  # films per page -> columns, rows
# what the cell shows of the overview: the films that run now, only those
# that start later, or both
SELECTIONS = ("now", "upcoming", "both")
# A render of one placement turns the pages one at a time.
_TURN_LOCK = threading.Lock()
MAX_CINEMAS = 6
SHOWS_PER_CINEMA = 3
CINEMAS_PER_FILM = 3

# Berlin's cinemas, for the editor when Berlin.de cannot be asked. The
# numbers are Berlin.de's own.
FALLBACK_CINEMAS = (
    ("30161", "Babylon"), ("30158", "Babylon Kreuzberg"), ("30200", "fsk"),
    ("30203", "Hackesche Höfe Kino"), ("30231", "Rollberg Kinos"), ("30202", "Yorck/New Yorck"),
    ("30151", "Acud Kino"), ("38567", "Arsenal"), ("35972", "Kino Zukunft"), ("36448", "Il Kino"),
    ("30207", "Kino Intimes"), ("30208", "Kant Kino"), ("38197", "Wolf Kino"), ("30224", "Neues Off"),
    ("30223", "Moviemento"), ("30219", "Lichtblick"), ("30246", "Xenon"), ("32149", "Z-inema"),
    ("30195", "Filmtheater am Friedrichshain"), ("30211", "BrotfabrikKINO"), ("30166", "Bundesplatz-Kino"),
    ("36969", "Delphi LUX"), ("30184", "Delphi Filmpalast"), ("30170", "Central"), ("30175", "Colosseum Filmtheater"),
    ("30241", "Zoo Palast"), ("30176", "CinemaxX Berlin"), ("30245", "Kino in der KulturBrauerei Berlin"),
    ("32139", "CineStar Cubix am Alexanderplatz"), ("37112", "UCI Luxe Mercedes Platz"),
    ("34147", "Zeiss-Großplanetarium"), ("30247", "Zeughauskino"), ("31345", "Filmmuseum Potsdam"),
)


# --------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------
def _hash(value: str) -> int:
    """FNV-1a, 32 bit, over the UTF-8 bytes of ``value``."""
    result = 0x811C9DC5
    for byte in value.encode("utf-8"):
        result ^= byte
        result = (result * 0x01000193) & 0xFFFFFFFF
    return result


def _timezone() -> Any:
    """Berlin's time: the programme's days are Berlin days."""
    try:
        return ZoneInfo("Europe/Berlin")
    except Exception:  # noqa: BLE001 - no zone data on this system
        get_tz = app_timezone
        if callable(get_tz):
            tz = get_tz()
            if tz is not None:
                return tz
    return None


def _now() -> datetime:
    return datetime.now(_timezone())


def _is_on(value: Any) -> bool:
    """An option that is on unless it is switched off."""
    return not (value is False or value == 0 or str(value).lower() in ("false", "0"))


def _yes(value: Any) -> bool:
    """An option that is off unless it is switched on."""
    return value is True or str(value).lower() in ("true", "1")


_TAG = re.compile(r"<[^>]+>")


def _text(markup: str) -> str:
    """The text of an HTML fragment, with any run of space as one space."""
    return re.sub(r"\s+", " ", html.unescape(_TAG.sub(" ", markup))).strip()


def _attr(tag: str, name: str) -> str:
    # \x22 and \x27 are the two kinds of quote
    found = re.search(r"\b" + name + r"\s*=\s*([\x22\x27])(.*?)\1", tag, re.S | re.I)
    return html.unescape(found.group(2)).strip() if found else ""


def _absolute(src: str) -> str:
    """A picture's own address on Berlin.de, made absolute."""
    if src.startswith("//"):
        return "https:" + src
    if src.startswith("/"):
        return "https://www.berlin.de" + src
    return src


def _picture(src: str) -> tuple[str | None, str | None]:
    """The address a picture is loaded from, and a second one to try when
    that one fails.

    Berlin.de shows its pictures through an image proxy, whose address ends
    in ``/plain/`` and the picture's own address. A browser is given the
    picture at its own address only sometimes (Berlin.de turns away
    requests that look like a browser's), so the widget loads a picture the
    way Berlin.de's own page does, through the proxy, and falls back on the
    picture's own address."""
    src = (src or "").strip()
    if not src:
        return None, None
    if "/plain/" in src:
        own = urllib.parse.unquote(src.rsplit("/plain/", 1)[1])
        if not own.startswith(("http://", "https://")):
            own = _absolute(own)
        return src, own
    return _absolute(src), None


def _iso_german(value: str) -> str | None:
    """``19.11.26`` or ``19.11.2026`` -> ``2026-11-19``."""
    found = re.search(r"(\d{1,2})\.(\d{1,2})\.(\d{2,4})", value or "")
    if not found:
        return None
    year = found.group(3)
    year = year if len(year) == 4 else "20" + year
    try:
        return date(int(year), int(found.group(2)), int(found.group(1))).isoformat()
    except ValueError:
        return None


def _get(url: str, timeout: float = HTTP_TIMEOUT_S) -> str:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT, "Accept": "text/html", "Accept-Encoding": "identity"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 - Berlin.de
        return resp.read().decode("utf-8", "replace")


def _post_json(
    url: str, headers: dict[str, str], body: dict[str, Any], timeout: float
) -> dict[str, Any]:
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={**headers, "User-Agent": USER_AGENT, "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 - the operator's own address
        return json.loads(resp.read().decode("utf-8"))


# --------------------------------------------------------------------------
# Files in data_dir: what was read is kept, so a day of cards costs a
# handful of requests and a failure falls back on an older answer.
# --------------------------------------------------------------------------
def _cache_read(path: Path, max_age_s: float | None) -> dict[str, Any] | None:
    """The JSON object in ``path`` when it is no older than ``max_age_s``
    (any age when that is None), else None."""
    try:
        if max_age_s is not None and time.time() - path.stat().st_mtime > max_age_s:
            return None
        got = json.loads(path.read_text(encoding="utf-8"))
        return got if isinstance(got, dict) else None
    except (OSError, ValueError):
        return None


def _cache_write(path: Path, data: dict[str, Any]) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + f".{threading.get_ident()}.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)
    except OSError:
        pass  # a cache that cannot be written is only slower, never wrong


# --------------------------------------------------------------------------
# Berlin.de's pages
# --------------------------------------------------------------------------
_OVERVIEW_TOKEN = re.compile(r"(<h2[^>]*>.*?</h2>)|(<article\b[^>]*>.*?</article>)", re.S)
_START_HEADING = re.compile(r"Filmstarts?\s+am\s+(\d{1,2})\.(\d{1,2})\.(\d{2,4})", re.I)
_FILM_LINK = re.compile(r"filmdetail\.php/(\d+)")


def _teaser(block: str, section: str, start: str | None, rank: int) -> dict[str, Any] | None:
    """One film of the overview: its number, title, poster and teaser."""
    link = _FILM_LINK.search(block)
    if not link:
        return None
    poster = fallback = None
    for img in re.finditer(r"<img\b[^>]*>", block, re.S):
        poster, fallback = _picture(_attr(img.group(0), "data-src") or _attr(img.group(0), "src"))
        if poster:
            break
    title = ""
    for heading in re.finditer(r"<h[23][^>]*>(.*?)</h[23]>", block, re.S):
        title = _text(heading.group(1))
        if title:
            break
    if not title:
        for img in re.finditer(r"<img\b[^>]*>", block, re.S):
            title = re.sub(r"^\s*Filmplakat\s+", "", _attr(img.group(0), "alt")).strip()
            if title:
                break
    if not title:
        title = "Film " + link.group(1)

    teaser = ""
    found = re.search(r'<p class="text">(.*?)</p>', block, re.S)
    if found:
        teaser = _text(re.sub(r"<a\b.*?</a>", " ", found.group(1), flags=re.S))
    return {
        "id": int(link.group(1)),
        "title": title,
        "poster": poster,
        "poster_fallback": fallback,
        "teaser": teaser,
        "top": section == "top",
        "start": start,
        "rank": rank,
    }


def _cinema_choices(markup: str) -> list[dict[str, str]]:
    """The cinemas of Berlin.de's search form."""
    found = re.search(r'<select[^>]*\bid="kino_kino"[^>]*>(.*?)</select>', markup, re.S)
    if not found:
        return []
    rows: list[dict[str, str]] = []
    for value, label in re.findall(r'<option value="(\d+)"[^>]*>(.*?)</option>', found.group(1), re.S):
        name = _text(label)
        if name and not name.startswith("<"):
            rows.append({"value": value, "label": name})
    return rows


# A version at the end of a film's title, as Berlin.de writes it:
# "Avengers: Doomsday 3D", "French Connection (OmU)", "Ein Film (Deutsch/MXP 2D)"
_VERSION_WORD = (
    r"(?:3D|2D|4DX|MX4D|MXP|PLF|IMAX(?:\s*3D)?|OV|OF|OmU|OmuU|OVmuU|DFmEnglU|mgU|Deutsch|Englisch)"
)
_VERSION_END = re.compile(
    r"(?:\s*\(\s*" + _VERSION_WORD + r"(?:\s*[/, ]+\s*" + _VERSION_WORD + r")*\s*\)"
    r"|\s+(?:3D|2D|4DX|MX4D|IMAX(?:\s*3D)?|OV|OF|OmU))\s*$",
    re.I,
)
_THREE_D = re.compile(r"3D|4DX", re.I)


def _version(title: str) -> tuple[str, int]:
    """A film's title without the version at its end, and the version's
    rank: 0 is no version, 1 another one, 2 one in 3D."""
    found = _VERSION_END.search(title)
    if not found:
        return title.strip(), 0
    return title[: found.start()].strip(), 2 if _THREE_D.search(found.group(0)) else 1


def _merge_cinemas(film: dict[str, Any], others: list[dict[str, Any]]) -> None:
    """Adds ``others`` to a film's cinemas: the shows of a cinema the film
    already has join its shows."""
    places = film.setdefault("cinemas", [])
    for other in others:
        place = next((p for p in places if p.get("name") == other.get("name")), None)
        if place is None:
            places.append({**other, "shows": list(other.get("shows") or [])})
            continue
        merged = {(s["date"], s["time"], s.get("note", "")): s for s in place.get("shows") or []}
        for show in other.get("shows") or []:
            merged.setdefault((show["date"], show["time"], show.get("note", "")), show)
        place["shows"] = sorted(merged.values(), key=lambda s: (s["date"], s["time"]))[:SHOWS_PER_CINEMA]


def _without_versions(films: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One film per title. Where Berlin.de lists a film again as another
    version (3D, OV, OmU...), only one stays: the one without a version,
    then one that is not 3D. The film that stays takes the other's poster
    when it has none, and the shows the other had."""
    ranks: dict[str, int] = {}
    first_of: dict[str, dict[str, Any]] = {}
    kept: list[dict[str, Any]] = []
    for film in films:
        base, rank = _version(str(film.get("title") or ""))
        key = re.sub(r"\s+", " ", base).casefold()
        first = first_of.get(key)
        if first is None:
            first_of[key] = film
            ranks[key] = rank
            kept.append(film)
            continue
        if rank < ranks[key]:  # this one is the better of the two
            old = dict(first)
            first.clear()
            first.update(film)
            other = old
            ranks[key] = rank
        else:
            other = film
        if not first.get("poster") and other.get("poster"):
            first["poster"] = other["poster"]
            first["poster_fallback"] = other.get("poster_fallback")
        for field in ("teaser", "start"):
            if not first.get(field) and other.get(field):
                first[field] = other[field]
        first["top"] = bool(first.get("top") or other.get("top"))
        _merge_cinemas(first, other.get("cinemas") or [])
    return kept


def parse_overview(markup: str) -> dict[str, Any]:
    """The overview's films, top films first and then the starts of the
    newest week first, each film once."""
    films: list[dict[str, Any]] = []
    section, start = "", None
    for token in _OVERVIEW_TOKEN.finditer(markup):
        if token.group(1):
            heading = _text(token.group(1))
            found = _START_HEADING.search(heading)
            if found:
                section, start = "starts", _iso_german(found.group(0))
            else:
                section, start = ("top", None) if "top-filme" in heading.lower() else ("", None)
            continue
        if not section:
            continue
        film = _teaser(token.group(2), section, start, len(films))
        if film and not any(other["id"] == film["id"] for other in films):
            films.append(film)
    films = _without_versions(films)
    films.sort(key=lambda film: (0 if film["top"] else 1, film["rank"]))
    return {"films": films, "cinemas": _cinema_choices(markup)}


_FILM_KEYS = {
    "filmstart": "start", "genre": "genre", "darsteller": "cast", "regie": "director",
    "länge": "runtime", "fsk": "fsk", "land": "country", "jahr": "year",
}


def parse_film(markup: str, film_id: int) -> dict[str, Any]:
    """A film's page: its title, description, pictures and data."""
    film: dict[str, Any] = {"id": film_id, "description": "", "still": None}
    heading = re.search(r"<h1[^>]*>(.*?)</h1>", markup, re.S)
    if heading:
        film["title"] = _text(heading.group(1))

    main_at = markup.find('id="layout-grid__area--maincontent"')
    main = markup[main_at:] if main_at >= 0 else markup
    # the showtimes follow the film; they are no part of it
    cut = main.find("trefferlistefilm_beginn")
    if cut > 0:
        main = main[:cut]

    for img in re.finditer(r"<img\b[^>]*>", main, re.S):
        src = _attr(img.group(0), "src")
        if "filmbilder" in src:
            film["still"] = _picture(src)[0]
            break

    for paragraph in re.finditer(r"<p[^>]*>(.*?)</p>", main, re.S):
        text = _text(paragraph.group(1))
        if len(text) > 40:
            film["description"] = text
            break

    data = re.search(r"<dl[^>]*>(.*?)</dl>", main, re.S)
    if data:
        for term, value in re.findall(r"<dt[^>]*>(.*?)</dt>\s*<dd[^>]*>(.*?)</dd>", data.group(1), re.S):
            key = _FILM_KEYS.get(_text(term).rstrip(":").strip().lower())
            if key:
                film[key] = _text(value)
    if "start" in film:
        film["start"] = _iso_german(film["start"])
    if "runtime" in film:
        found = re.search(r"\d+", film["runtime"])
        film["runtime"] = int(found.group(0)) if found else None
    if "year" in film:
        found = re.search(r"\d{4}", film["year"])
        film["year"] = int(found.group(0)) if found else None
    if "fsk" in film:
        found = re.search(r"\d+", film["fsk"])
        film["fsk"] = found.group(0) if found else None
    return film


def parse_cinema(markup: str) -> dict[str, Any]:
    """A cinema's page: its name and its films, each with its shows."""
    heading = re.search(r"<h1[^>]*>(.*?)</h1>", markup, re.S)
    listing = re.search(r'<ul class="js-accordion"[^>]*>(.*?)</ul>', markup, re.S)
    if listing:  # the list of films; the page's other lists have other classes
        part = listing.group(1)
    else:  # an older page: the list starts after this mark
        begin = markup.find("trefferlistekino_beginn")
        part = markup[begin:] if begin >= 0 else markup
    films: list[dict[str, Any]] = []
    for item in re.finditer(r"<li>(.*?)</li>", part, re.S):
        block = item.group(1)
        link = _FILM_LINK.search(block)
        if not link:
            continue
        name = re.search(r'class="js-accordion__trigger"[^>]*>(.*?)</span>', block, re.S)
        shows: list[dict[str, str]] = []
        for row in re.finditer(r"<tr>\s*<td>(.*?)</td>\s*<td>(.*?)</td>\s*</tr>", block, re.S):
            day = _iso_german(_text(row.group(1)))
            if day is None:
                continue
            # a cell may name several times, as "14:45, 17:45"
            for when in re.split(r",\s*(?=\d{1,2}:\d{2})", _text(row.group(2))):
                shows.append({"date": day, "time": when[:5], "note": when[5:].strip(" ()")})
        films.append({
            "id": int(link.group(1)),
            "title": _text(name.group(1)) if name else "",
            "shows": shows,
        })
    return {"name": _text(heading.group(1)) if heading else "", "films": films}


def _fresh_overview() -> dict[str, Any]:
    page = parse_overview(_get(INDEX_URL))
    if not page["films"]:
        raise ValueError("Berlin.de lists no film")
    page["fetched"] = time.time()
    page["read"] = OVERVIEW_READ
    return page


def _overview(data_dir: Path) -> tuple[dict[str, Any], bool]:
    """The overview, read again every six hours. When Berlin.de cannot be
    reached, the last one read serves; the second value says so."""
    cache = data_dir / "programme.json"
    cached = _cache_read(cache, PROGRAM_CACHE_S)
    if isinstance(cached, dict) and isinstance(cached.get("films"), list) and cached["films"] \
            and cached.get("read") == OVERVIEW_READ:
        return cached, False
    try:
        fresh = _fresh_overview()
    except Exception:  # noqa: BLE001 - an older programme beats none
        older = _cache_read(cache, None)
        if isinstance(older, dict) and isinstance(older.get("films"), list) and older["films"]:
            return older, True
        raise
    _cache_write(cache, fresh)
    return fresh, False


def _cinema(cinema_id: str, data_dir: Path) -> dict[str, Any] | None:
    """A cinema's programme, read again every three hours since its shows
    change every day. None when it cannot be read and never could."""
    cache = data_dir / f"cinema_{cinema_id}.json"
    cached = _cache_read(cache, CINEMA_CACHE_S)
    if isinstance(cached, dict):
        return cached
    try:
        fresh = parse_cinema(_get(CINEMA_URL + cinema_id))
    except Exception:  # noqa: BLE001
        older = _cache_read(cache, None)
        return older if isinstance(older, dict) else None
    _cache_write(cache, fresh)
    return fresh


def _film(film_id: int, data_dir: Path) -> dict[str, Any]:
    """A film's page, kept for two days: a description does not change. A
    page that cannot be read is not asked for again for half an hour."""
    cache = data_dir / f"film_{film_id}.json"
    cached = _cache_read(cache, FILM_CACHE_S)
    if isinstance(cached, dict):
        return cached
    failed = data_dir / f"film_fail_{film_id}.json"
    if _cache_read(failed, FILM_RETRY_S) is not None:
        return {"id": film_id}
    try:
        fresh = parse_film(_get(FILM_URL + f"{film_id}/"), film_id)
    except Exception:  # noqa: BLE001 - the overview's title and teaser serve
        _cache_write(failed, {"failed": time.time()})
        older = _cache_read(cache, None)
        return older if isinstance(older, dict) else {"id": film_id}
    _cache_write(cache, fresh)
    return fresh


def _picture_exists(url: str) -> bool:
    """Whether an address leads to a picture. Berlin.de redirects a request
    for a picture it does not have; what that leads to is no picture."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT}, method="HEAD")
    try:
        with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT_S) as resp:  # noqa: S310 - Berlin.de
            return resp.status == 200 and str(resp.headers.get("Content-Type") or "").startswith("image/")
    except Exception:  # noqa: BLE001 - anything but a picture means no
        return False


def _named_poster(film_id: int, data_dir: Path) -> str | None:
    """The poster Berlin.de keeps under the film's number, when there is one.
    That there is none is remembered for six hours only: the answer may have
    been a hiccup."""
    cache = data_dir / f"poster_{film_id}.json"
    cached = _cache_read(cache, POSTER_CACHE_S)
    if isinstance(cached, dict) and cached.get("poster"):
        return str(cached["poster"])
    if isinstance(cached, dict) and "poster" in cached and _cache_read(cache, PROGRAM_CACHE_S):
        return None
    url = POSTER.format(id=film_id)
    poster = url if _picture_exists(url) else None
    _cache_write(cache, {"poster": poster})
    return poster


# --------------------------------------------------------------------------
# The list of films
# --------------------------------------------------------------------------
def _chosen_cinemas(options: dict[str, Any]) -> list[str]:
    chosen = options.get("cinemas")
    if isinstance(chosen, str):
        chosen = [chosen]
    if not isinstance(chosen, list):
        return []
    ids: list[str] = []
    for value in chosen:
        value = str(value).strip()
        if value.isdigit() and value not in ids:
            ids.append(value)
    return ids[:MAX_CINEMAS]


def _upcoming_shows(shows: list[dict[str, str]], today: str) -> list[dict[str, str]]:
    upcoming = [show for show in shows if show["date"] >= today]
    upcoming.sort(key=lambda show: (show["date"], show["time"]))
    return upcoming[:SHOWS_PER_CINEMA]


def _all_films(
    overview: dict[str, Any], today: str, selection: str
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """The overview's films of a selection, and among them those that did
    not start yet. A film starts on its day, so in ``now`` (the default)
    one that starts later is left out; ``upcoming`` has only those,
    the soonest first; ``both`` has the running films and then those.

    A film listed again as another version is dropped here as well as when
    the overview is read, so that a kept overview loses its twins too."""
    films = _without_versions(overview["films"])
    upcoming = sorted(
        (film for film in films if film["start"] is not None and film["start"] > today),
        key=lambda film: (film["start"], film["rank"]),
    )
    later = {film["id"] for film in upcoming}
    running = [film for film in films if film["id"] not in later]
    if selection == "upcoming":
        return upcoming, upcoming
    if selection == "both":
        return running + upcoming, upcoming
    return running, []


def _cinema_films(
    cinema_ids: list[str], data_dir: Path, today: str
) -> tuple[list[dict[str, Any]], list[str]]:
    """The films of the chosen cinemas that still have a show ahead, each
    with the cinemas it runs in, plus the cinemas' names."""
    films: list[dict[str, Any]] = []
    names: list[str] = []
    for cinema_id in cinema_ids:
        cinema = _cinema(cinema_id, data_dir)
        if cinema is None:
            continue
        if cinema.get("name"):
            names.append(str(cinema["name"]))
        for entry in cinema.get("films") or []:
            shows = _upcoming_shows(entry.get("shows") or [], today)
            if not shows:
                continue  # its last show was yesterday
            film = next((other for other in films if other["id"] == entry["id"]), None)
            if film is None:
                film = {**entry, "shows": None}
                films.append(film)
            film.setdefault("cinemas", []).append({"name": cinema.get("name") or "", "shows": shows})
    return _without_versions(films), names


# --------------------------------------------------------------------------
# Summaries
# --------------------------------------------------------------------------
# \x22 and \x27 are the two kinds of quote
_SENTENCE_END = re.compile(r"(?<=[.!?…])[\x22\x27„“”’)]*\s+(?=[A-ZÄÖÜ0-9„“‘’(\[\x22\x27])")
# a period that ends no sentence: one after a number ("an den 50. Spielen")
# or after an abbreviation ("z. B.", "Nr.")
_ABBREVIATION_END = re.compile(
    r"(?:\b[A-Za-zÄÖÜäöü]\.){1,2}(?:\s?[A-Za-zÄÖÜäöü]{1,3}\.)?$"
    r"|\b(?:Nr|St|Dr|Prof|approx|etc|bzw|ca|evtl|ggf|inkl|bspw)\.$",
    re.I,
)


def _sentences(paragraph: str) -> list[str]:
    """The sentences of a text. A period after a number or an abbreviation
    does not end one."""
    out: list[str] = []
    start = 0
    for boundary in _SENTENCE_END.finditer(paragraph):
        before = paragraph[: boundary.start()].rstrip()
        number = before.endswith(".") and before[:-1].endswith(tuple("0123456789"))
        if number or _ABBREVIATION_END.search(before):
            continue
        out.append(paragraph[start : boundary.start()])
        start = boundary.end()
    out.append(paragraph[start:])
    return [part.strip() for part in out if part.strip()]


def shorten(text: str, limit: int = DEFAULT_SUMMARY, max_sentences: int = 3) -> str:
    """The first sentences of a text, up to ``limit`` characters. A text
    whose first sentence is longer is cut at the end of a word."""
    text = re.sub(r"\s+", " ", text or "").strip()
    if not text:
        return ""
    if len(text) <= limit:
        return text
    out = ""
    for sentence in _sentences(text)[:max_sentences]:
        if not out:
            if len(sentence) > limit:
                return sentence[:limit].rsplit(" ", 1)[0].rstrip(",;: ") + " …"
            out = sentence
        elif len(out) + 1 + len(sentence) <= limit:
            out += " " + sentence
        else:
            break
    return out


def _teaser_text(teaser: str) -> str:
    """The overview's teaser: a description cut short, marked by dots."""
    text = re.sub(r"(\s*\.\s*){2,}$", "", (teaser or "").strip()).strip()
    if not text:
        return ""
    return text if text.endswith((".", "!", "?", "…")) else text + " …"


def _prompt(lang: str, limit: int) -> tuple[str, str]:
    """The system prompt and the user prompt (with ``{title}`` and ``{text}``)
    for a summary of at most ``limit`` characters."""
    language = "Deutsch" if lang == "de" else "Englisch"
    system = (
        "Du schreibst kurze Texte für ein Kinoprogramm. "
        "Fasse die Beschreibung eines Films in zwei, höchstens drei Sätzen zusammen, "
        f"höchstens {limit} Zeichen. "
        "Erzähle, worum es geht und in welcher Stimmung der Film ist. "
        "Verrate das Ende nicht. Nenne nur, was in der Beschreibung steht. "
        f"Schreibe in {language}. "
        'Antworte ausschließlich mit einem JSON-Objekt der Form {"summary": "..."}. '
        "Keine Markdown-Formatierung und keine Erläuterung."
    )
    user = "Titel: {title}\nGenre: {genre}\nBeschreibung: {text}"
    return system, user


def _fitted(summary: str, limit: int) -> str:
    """A summary of at most ``limit`` characters, so that it shows whole. One
    that is longer loses its last sentences, as long as one stays; a single
    sentence that is too long is cut at the end of a word."""
    if len(summary) <= limit + SUMMARY_SLACK:
        return summary
    out = ""
    for sentence in _sentences(summary):
        if not out:
            if len(sentence) > limit:
                return shorten(sentence, limit)
            out = sentence
        elif len(out) + 1 + len(sentence) <= limit:
            out += " " + sentence
        else:
            break
    return out


def _parse_ai(content: str, limit: int) -> str | None:
    """The summary in an answer, cut to ``limit`` characters, or None when
    the answer has other plans."""
    text = re.sub(r"^```(?:json)?\s*", "", content.strip())
    text = re.sub(r"\s*```$", "", text)
    try:
        got = json.loads(text)
    except ValueError:
        start, end = text.find("{"), text.rfind("}")
        if end <= start:
            return None
        try:
            got = json.loads(text[start : end + 1])
        except ValueError:
            return None
    if not isinstance(got, dict) or not isinstance(got.get("summary"), str):
        return None
    summary = got["summary"].strip().strip('"„“')
    summary = _fitted(re.sub(r"\s+", " ", summary), limit)
    return summary or None


def _failure(err: Exception) -> str:
    """Why a request failed, with nothing secret in it."""
    if type(err).__name__ == "CapabilityDenied":
        return "host_not_allowed"
    if isinstance(err, urllib.error.HTTPError):
        return f"HTTP {err.code}"
    return type(err).__name__ or "error"


def _ai_summary(
    film: dict[str, Any], settings: dict[str, Any], lang: str, data_dir: Path, deadline: float,
    limit: int,
) -> tuple[str | None, str, bool]:
    """A film's summary as the API wrote it, with at most ``limit``
    characters, how it was got, and whether the API itself failed (so that
    it is left alone for a while).

    How: "api" or "cache", or else why not: "no_api_key", "budget",
    "bad_answer", or the kind of error."""
    key = str(settings.get("ai_api_key") or "").strip()
    if not key:
        return None, "no_api_key", False
    model = str(settings.get("ai_model") or "").strip() or DEFAULT_AI_MODEL
    base = str(settings.get("ai_base_url") or "").strip().rstrip("/") or DEFAULT_AI_BASE
    url = base if base.endswith("/chat/completions") else f"{base}/chat/completions"

    tag = _hash(f"{film['id']}|{lang}|{model}|{PROMPT_VERSION}|{limit}")
    cached = _cache_read(data_dir / f"ai_{tag:x}.json", None)
    if isinstance(cached, dict) and isinstance(cached.get("summary"), str) and cached["summary"]:
        return cached["summary"], "cache", False
    failed = _cache_read(data_dir / f"ai_fail_{tag:x}.json", AI_RETRY_S)
    if failed is not None:
        return None, str(failed.get("reason") or "bad_answer"), False
    # an API that failed lately is left alone, whatever the film
    down = _cache_read(data_dir / "ai_down.json", AI_RETRY_S)
    if down is not None:
        return None, str(down.get("reason") or "error"), False
    if time.monotonic() > deadline:
        return None, "budget", False

    system, user = _prompt(lang, limit)
    payload: dict[str, Any] = {
        "model": model,
        "temperature": 0.3,
        "max_tokens": 200,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user.format(
                title=film.get("title") or "", genre=film.get("genre") or "",
                text=(film.get("description") or film.get("teaser") or "")[:AI_TEXT_CHARS],
            )},
        ],
    }
    headers = {"Authorization": f"Bearer {key}"}
    try:
        answer = _post_json(url, headers, {**payload, "response_format": {"type": "json_object"}},
                            AI_TIMEOUT_S)
    except urllib.error.HTTPError as err:
        reason = f"HTTP {err.code}"
        if not 400 <= err.code < 500:
            _cache_write(data_dir / "ai_down.json", {"reason": reason})
            return None, reason, True
        try:  # a server that does not know response_format refuses it: ask again without
            answer = _post_json(url, headers, payload, AI_TIMEOUT_S)
        except Exception as second:  # noqa: BLE001 - the address or the key is wrong
            reason = _failure(second)
            _cache_write(data_dir / "ai_down.json", {"reason": reason})
            return None, reason, True
    except Exception as err:  # noqa: BLE001 - the API is down or not allowed
        reason = _failure(err)
        _cache_write(data_dir / "ai_down.json", {"reason": reason})
        return None, reason, True

    choices = answer.get("choices") or [{}]
    content = str(((choices[0] or {}).get("message") or {}).get("content") or "")
    summary = _parse_ai(content, limit)
    if summary is None:  # this film's answer was no use; the next film may still get one
        _cache_write(data_dir / f"ai_fail_{tag:x}.json", {"reason": "bad_answer"})
        return None, "bad_answer", False
    _cache_write(data_dir / f"ai_{tag:x}.json", {"summary": summary})
    return summary, "api", False


def _summaries(
    items: list[dict[str, Any]], settings: dict[str, Any], lang: str, data_dir: Path, limit: int
) -> None:
    """Asks the API for every film's summary, up to four films at a time,
    and fills each film's ``summary`` and ``ai``."""
    deadline = time.monotonic() + AI_BUDGET_S

    def work(item: dict[str, Any]) -> None:
        try:
            summary, reason, _ = _ai_summary(item, settings, lang, data_dir, deadline, limit)
        except Exception as err:  # noqa: BLE001 - one film must not hold up the page
            summary, reason = None, _failure(err)
        item["ai"] = reason
        if summary:
            item["summary"] = summary

    with ThreadPoolExecutor(max_workers=AI_WORKERS) as pool:
        for _ in pool.map(work, items):
            pass


# --------------------------------------------------------------------------
# fetch()
# --------------------------------------------------------------------------
def _layout(options: dict[str, Any]) -> str:
    layout = str(options.get("layout") or "6")
    return layout if layout in LAYOUTS else "6"


def _is_wide(ctx: dict[str, Any]) -> bool:
    """Whether the cell the widget is drawn in is wider than it is tall
    (the host says so in ``ctx``; a cell of unknown shape is not)."""
    try:
        return int(ctx["cell_w"]) > int(ctx["cell_h"])
    except (KeyError, TypeError, ValueError):
        return False


def _page_number(page_option: Any, pages: int, data_dir: Path, ctx: dict[str, Any]) -> int:
    """The page to show: the one chosen, or, with 0, the next of the
    placement's turn."""
    try:
        chosen = int(page_option or 0)
    except (TypeError, ValueError):
        chosen = 0
    if chosen > 0:
        return min(chosen, pages)
    return _turned_page(pages, data_dir, ctx)


def _turned_page(pages: int, data_dir: Path, ctx: dict[str, Any]) -> int:
    """The page of a render that turns the pages itself: the one after the
    page this placement showed last, and after the last page the first.

    Every render for a display turns. A preview, such as the editor's,
    shows the page the display will paint next and leaves the turn where
    it is, so that looking at a page does not skip one."""
    path = data_dir / f"turn_{_hash(str(ctx.get('placement_id') or '')):x}.json"
    with _TURN_LOCK:
        kept = _cache_read(path, None)
        try:
            turn = int(kept.get("turn")) if kept else 0
        except (TypeError, ValueError):
            turn = 0
        if not ctx.get("preview") and pages > 1:
            _cache_write(path, {"turn": turn + 1})
    return turn % pages + 1


def _error(lang: str) -> dict[str, Any]:
    return {"error": (
        "Berlin.de is not reachable right now." if lang == "en"
        else "Berlin.de ist gerade nicht erreichbar."
    )}


def fetch(
    options: dict[str, Any], settings: dict[str, Any], *, ctx: dict[str, Any], **kw: Any
) -> dict[str, Any]:
    del kw
    data_dir = Path(str(ctx.get("data_dir") or "."))
    data_dir.mkdir(parents=True, exist_ok=True)
    lang = "en" if str(options.get("language") or "de") == "en" else "de"
    try:
        return programme(options, settings, data_dir, lang, ctx)
    except Exception:  # noqa: BLE001 - said in the widget's language
        return _error(lang)


def programme(
    options: dict[str, Any], settings: dict[str, Any], data_dir: Path, lang: str = "de",
    ctx: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """The widget's data: one page of films."""
    ctx = ctx or {}
    now = _now()
    today = now.date().isoformat()

    overview, stale = _overview(data_dir)
    cinema_ids = _chosen_cinemas(options) if str(options.get("scope") or "all") == "cinemas" else []
    upcoming_ids: set[int] = set()
    if cinema_ids:
        listing, cinema_names = _cinema_films(cinema_ids, data_dir, today)
        scope = "cinemas"
        selection = "now"
    else:
        selection = str(options.get("programme") or "now")
        if _yes(options.get("upcoming")):  # an option of an earlier version of the widget
            selection = "both"
        if selection not in SELECTIONS:
            selection = "now"
        listing, upcoming = _all_films(overview, today, selection)
        upcoming_ids = {film["id"] for film in upcoming}
        cinema_names = []
        scope = "all"

    per_page = int(_layout(options))
    pages = max(1, -(-len(listing) // per_page))
    page = _page_number(options.get("page"), pages, data_dir, ctx)
    # a summary is as long as a card of this layout has room for
    table = SUMMARY_CHARS_WIDE if _is_wide(ctx) else SUMMARY_CHARS
    budget = table.get(_layout(options), table["6"])

    items: list[dict[str, Any]] = []
    for entry in listing[(page - 1) * per_page : page * per_page]:
        film_id = int(entry["id"])
        film = _film(film_id, data_dir)
        title = entry.get("title") or film.get("title") or f"Film {film_id}"

        picture = entry.get("poster")
        picture_fallback = entry.get("poster_fallback")
        picture_kind = "poster"
        if not picture:
            picture = _named_poster(film_id, data_dir)
            picture_fallback = None
        if not picture and film.get("still"):
            picture, picture_fallback, picture_kind = film["still"], None, "still"

        item: dict[str, Any] = {
            "id": film_id,
            "title": title,
            "image": picture,
            "image_fallback": picture_fallback,
            "image_kind": picture_kind,
            "genre": film.get("genre") or "",
            "runtime": film.get("runtime"),
            "fsk": film.get("fsk"),
            "start": film.get("start") or entry.get("start"),
            # a film that did not start yet says so from its day, wherever
            # the overview lists it
            "upcoming": scope == "all" and (film_id in upcoming_ids or (
                film.get("start") is not None and film["start"] > today
            )),
            "director": film.get("director") or "",
            "cast": film.get("cast") or "",
            "year": film.get("year"),
            "top": bool(entry.get("top")),
            "url": FILM_URL + f"{film_id}/",
            "summary": "",
            "ai": "off",
            # for the summary only; the widget does not show them
            "description": film.get("description") or "",
            "teaser": entry.get("teaser") or "",
            "cinemas": (entry.get("cinemas") or [])[:CINEMAS_PER_FILM] if scope == "cinemas" else [],
        }
        items.append(item)

    if _is_on(options.get("ai_summary", True)):
        _summaries(items, settings, lang, data_dir, budget)

    summarised = 0
    for item in items:
        if item["summary"]:
            summarised += item["ai"] in ("api", "cache")
        else:
            # without an API, or when it did not answer: the description's
            # first sentences, or the overview's teaser
            item["summary"] = shorten(item["description"], budget) or _teaser_text(item["teaser"])
        del item["description"], item["teaser"]

    fetched = datetime.fromtimestamp(float(overview.get("fetched") or time.time()), _timezone())
    return {
        "kind": "programme",
        "date": today,
        "updated": fetched.isoformat(timespec="minutes"),
        "stale": stale,
        "scope": scope,
        "selection": selection,
        "cinemas": cinema_names,
        "layout": str(per_page),
        "page": page,
        "pages": pages,
        "total": len(listing),
        "items": items,
        "ai_used": summarised,
        "source": "Berlin.de",
        "source_url": SOURCE_URL,
    }


# --------------------------------------------------------------------------
# What the editor offers for a ``choices_from`` option
# --------------------------------------------------------------------------
_MEMORY: dict[str, Any] = {"t": 0.0, "rows": None}


def cinema_choices() -> list[dict[str, str]]:
    """Berlin.de's cinemas for the editor, kept for six hours."""
    if _MEMORY["rows"] and time.time() - _MEMORY["t"] < PROGRAM_CACHE_S:
        return _MEMORY["rows"]
    try:
        rows = parse_overview(_get(INDEX_URL))["cinemas"]
        if not rows:
            raise ValueError("Berlin.de lists no cinema")
    except Exception:  # noqa: BLE001 - an empty list would leave nothing to choose
        rows = [{"value": value, "label": label} for value, label in FALLBACK_CINEMAS]
    _MEMORY.update(t=time.time(), rows=rows)
    return rows


def choices(name: str, options: dict[str, Any] | None = None) -> list[dict[str, str]]:
    del options
    return cinema_choices() if name == "cinemas" else []
