# Kino Berlin for Tesserae

A widget for [Tesserae](https://github.com/dmellok/tesserae) that shows the films
currently showing in Berlin's cinemas. Each comes with its poster and, under it,
the title, the genre, the running time, the age rating and a short summary. The
programme comes from [Berlin.de](https://www.berlin.de/kino/), the official portal
of the city of Berlin.

[Deutsche Fassung dieser Seite](README.de.md)

![The widget with eight invented films and drawn posters](assets/kino-berlin.png)

*The widget with invented films, as `tools/make_demo.py` writes them for pictures.*

## Install

This repository receives every change automatically from the project's main
repository, which is not on GitHub. Issues and pull requests are welcome here.

**From the catalog:** once the widget is listed in the Tesserae catalog, install it
under **Settings → Widgets → Browse catalog**.

**By upload:** download a release archive, or zip the `kino_berlin` folder so that
the archive holds `kino_berlin/plugin.json`. In Tesserae, open
**Widgets → Installed widgets** and choose **Upload widget**.

The widget lands in `data/authored/kino_berlin/`, survives updates and is in the
widget picker at once. Uploading the same file again replaces the earlier version.

## Cell options

| Option | Values | Meaning |
|---|---|---|
| Cinemas | All Berlin cinemas, Chosen cinemas | All cinemas shows the top films of Berlin.de and the recent starts. Chosen cinemas shows the programme of the cinemas you pick, each film with its cinema and its next shows. |
| Choose cinemas | the cinemas of Berlin.de | Up to six cinemas whose programme is shown. The list comes from Berlin.de. |
| Films per page | 6 films, 8 films, 9 films | 6 films stand in three columns and two rows, 8 in four columns and two rows, 9 in three columns and three rows. The more films, the smaller the posters and the text. |
| Films | Only films running now; Only upcoming releases; Running films and upcoming releases | Which films of the programme are shown. A film runs from its first day. With upcoming releases, the line of data says from which day a film comes to the cinema. Among the running films it says "New" for one that started only a few days ago. |
| Page | 0 or a number | 0 shows the next page on every render for the display, and after the last page the first again. A number from 1 on always shows that page. |
| Summarise with AI | on, off | Has an AI summarise a film's description in two or three sentences. |
| Language of the summaries (More options) | German, English | The language of the AI summaries. |

In a cell too small for the chosen layout the widget leaves out rows and shortens
the summaries before anything is cut off.

Every poster has the same shape and is exactly as wide as the text under it. What
does not fit is cut at the edges: at the top only for a poster, so that its title
and its day stay at the bottom; on all sides for a picture from the film, which is
wider.

## AI summaries

With access to an OpenAI-compatible API, such as Mistral, the widget sums up the
description of Berlin.de in two or three sentences. The settings are in Tesserae
under **Settings → Widgets**, in the section **Plugin: Kino Berlin**:

| Setting | Meaning |
|---|---|
| AI address | The base address of the API, by default `https://api.mistral.ai/v1`. The widget calls its `/chat/completions`. |
| AI API key | The access key. It is stored as a secret and never appears on the display. |
| AI model | The name of the model, by default `mistral-small-latest`. |

Each film is summarised once; the answer is kept. Without a key, or when the API
does not answer, the first sentences of the description of Berlin.de are shown.
After a failure the widget leaves the API alone for half an hour.

The summary is as long as the cards of the layout have room for: about 220
characters with 8 films per page, about 105 with 6 films and about 85 with 9 films
(on a page of 1200 × 1600 pixels). That way it is shown whole wherever possible.

For its own safety the widget may only talk to `www.berlin.de` and
`api.mistral.ai`. Another API address works once its host is listed under
`requires` in `plugin.json`.

## What is shown

- **All Berlin cinemas:** With **Only films running now** (the default) the widget
  shows the top films of Berlin.de and then the starts of the past weeks, the
  newest first. **Only upcoming releases** shows the films that start in the weeks
  ahead, the soonest first, each with the day it starts. **Running films and
  upcoming releases** shows the running films first and then the upcoming ones.
  The option **Page** decides which page is shown.
- **Chosen cinemas:** the films of the chosen cinemas that still have a show ahead.
  Under the text stand the cinema and up to three showtimes, among them today and
  tomorrow. A film that runs in several of the chosen cinemas has the other
  cinemas in a line of their own.

A film that Berlin.de lists a second time as another version (such as
"Eisensturm 3D") is shown once: the version without a suffix, otherwise the one
without 3D.

A film without a poster gets a coloured tile with a film icon in the same frame.
When it has a picture from the film instead, that picture is shown.

When Berlin.de cannot be reached, the widget shows the programme it loaded last,
with a note saying so.

**Page 0:** every render for a display (a send, a schedule) shows the next page and
after the last page the first again. Every placement of the widget (each cell on
each page for each display) turns its own pages. A preview, such as the editor's,
shows the page the display will paint next and does not turn.

## Development

```sh
python3 kino_berlin/tests/test_server.py          # check server.py
python3 tools/make_fixtures.py                    # write the saved pages the tests read
python3 tools/make_demo.py                        # write invented films with drawn posters
python3 tools/preview.py --out preview/sheet.png  # render the widget in headless Chrome
```

A picture of the widget shows film posters that belong to others. For a picture
that many people will see, render the invented films instead:

```sh
python3 tools/preview.py --fixtures tools/demo/programme.json --clean --cells 1200x1600 --width 1200 --height 1600 --out demo.png
```

The tests need nothing from the network. They read pages in
`kino_berlin/tests/fixtures/`, which `tools/make_fixtures.py` writes with invented
films, and they talk to a fake AI. The saved pages show the programme of
9 December 2026, which is "today" in the tests.

`tools/preview.py` loads the styles, the fonts and the widget stylesheet from a
Tesserae server (`--server`, by default `http://127.0.0.1:8765`) and builds
cells the way Tesserae's composer does. `--cells` picks the cell sizes; `--theme`,
`--style` and `--locale` the look. `--options` holds the cell's options, one
object for every cell or one per cell. `--fixtures` shows saved `fetch()` results;
`--ai-settings` is a file with the AI settings. The pictures it writes go to
`preview/`, which is not part of the repository: they show film posters.

## How it works

```
kino_berlin/
  plugin.json        the manifest: options, AI settings, allowed hosts
  server.py          reads Berlin.de, picks the page, summarises with AI
  client.js          draws the title bar and the grid of posters
  strings/           the texts of the interface (de, en)
  tests/             checks for server.py, without the network
    fixtures/        saved pages with invented films, written by tools/make_fixtures.py
tools/
  make_fixtures.py   writes the saved pages
  preview.py         renders the widget in headless Chrome
```

`server.py` reads three kinds of page from Berlin.de: the overview with its teasers
(poster, title, the first words of the description), the page of a cinema with its
programme, and the page of a film with the full description and the film's data.
What it reads stays in `data/kino_berlin/`: the overview for six hours, the
programme of a cinema for three hours and the page of a film for two days.

## Source and licence

The programme, the descriptions and the posters come from Berlin.de, the official
portal of the German capital, and are the content of the Land of Berlin and of the
respective rights holders. The widget names its source on the display. Berlin.de
offers no interface for its programme: the widget reads its pages, and if they
change, the reading in `server.py` has to be adapted.

The code of this widget is licensed under the GNU Affero General Public License,
version 3 or later; see [LICENSE](LICENSE).
