# Kino Berlin für Tesserae

Ein Widget für [Tesserae](https://github.com/dmellok/tesserae), das die Filme zeigt, die gerade in den Berliner Kinos laufen. Jedes mit seinem Plakat, darunter Titel, Genre, Laufzeit, Altersfreigabe und eine kurze Zusammenfassung. Das Programm stammt von [Berlin.de](https://www.berlin.de/kino/), dem offiziellen Portal der Stadt Berlin.

[English version of this page](README.md)

![Das Widget mit acht erfundenen Filmen und gezeichneten Plakaten](assets/kino-berlin.png)

*Das Widget mit erfundenen Filmen, wie sie `tools/make_demo.py` für Bilder schreibt.*

## Installieren

Dieses Repository erhält jede Änderung automatisch aus dem Haupt-Repository des
Projekts, das nicht auf GitHub liegt. Fehlermeldungen und Pull Requests sind hier willkommen.

**Aus dem Katalog:** Sobald das Widget im Tesserae-Katalog gelistet ist, lässt es sich unter **Settings → Widgets → Browse catalog** installieren.

**Per Upload:** ein Release-Archiv herunterladen oder den Ordner `kino_berlin` so als Zip verpacken, dass das Archiv `kino_berlin/plugin.json` enthält. In Tesserae unter **Widgets → Installed widgets** bei **Upload widget** die Datei auswählen.

Das Widget landet in `data/authored/kino_berlin/`, übersteht Updates und steht sofort in der Widget-Auswahl. Dieselbe Datei noch einmal hochzuladen ersetzt die frühere Fassung.

## Einstellungen der Zelle

| Option | Werte | Bedeutung |
|---|---|---|
| Kinos | Alle Berliner Kinos, Ausgewählte Kinos | Bei allen Kinos zeigt das Widget die Top-Filme von Berlin.de und die Neustarts der letzten Wochen. Bei ausgewählten Kinos zeigt es deren Programm; unter jedem Film stehen das Kino und seine nächsten Spielzeiten. |
| Kinos auswählen | die Kinos von Berlin.de | Bis zu sechs Kinos, deren Programm gezeigt wird. Die Liste stammt von Berlin.de. |
| Filme pro Seite | 6 Filme, 8 Filme, 9 Filme | 6 Filme stehen in drei Spalten und zwei Reihen, 8 in vier Spalten und zwei Reihen, 9 in drei Spalten und drei Reihen. Je mehr Filme, desto kleiner werden Plakate und Text. |
| Filme | Nur Filme, die jetzt laufen; Nur kommende Neustarts; Laufende Filme und kommende Neustarts | Welche Filme aus dem Programm gezeigt werden. Ein Film läuft ab seinem Starttag. Bei kommenden Filmen steht in der Datenzeile, ab welchem Tag er ins Kino kommt. Bei den laufenden Filmen steht dort „Neu", wenn ein Film erst seit wenigen Tagen läuft. |
| Seite | 0 oder eine Zahl | 0 zeigt bei jedem Bildaufbau für das Display die nächste Seite, nach der letzten wieder die erste. Eine Zahl von 1 an zeigt immer diese Seite. |
| Mit KI zusammenfassen | an, aus | fasst die Beschreibung eines Films mit KI in zwei bis drei Sätze zusammen |
| Sprache der Zusammenfassung (More options) | Deutsch, English | Sprache der KI-Zusammenfassung |

In einer Zelle, die für das gewählte Layout zu klein ist, lässt das Widget Reihen weg und kürzt die Zusammenfassungen, bevor etwas abgeschnitten wird.

Alle Plakate haben dasselbe Format und sind genau so breit wie der Text darunter. Was nicht in die Fläche passt, wird an den Rändern abgeschnitten: bei Plakaten nur oben, damit Titel und Startdatum am unteren Rand erhalten bleiben; bei Filmbildern im Querformat ringsum.

## Zusammenfassung mit KI

Mit einem Zugang zu einer OpenAI-kompatiblen API, etwa Mistral, fasst das Widget die Beschreibung von Berlin.de in zwei bis drei Sätzen zusammen. Die Einstellungen stehen in Tesserae unter **Settings → Widgets** im Abschnitt **Plugin: Kino Berlin**:

| Einstellung | Bedeutung |
|---|---|
| AI address | Basisadresse der API, Vorgabe `https://api.mistral.ai/v1`. Das Widget ruft dort `/chat/completions` auf. |
| AI API key | der Zugriffsschlüssel; er wird als Geheimnis gespeichert und erscheint nicht auf dem Display |
| AI model | Name des Modells, Vorgabe `mistral-small-latest` |

Jeder Film wird nur einmal zusammengefasst; die Antwort wird gespeichert. Ohne Schlüssel, oder wenn die API nicht antwortet, übernehmen die ersten Sätze der Beschreibung von Berlin.de. Nach einem Fehler lässt das Widget die API eine halbe Stunde lang in Ruhe.

Die Zusammenfassung ist so lang, wie die Karten des Layouts Platz haben: rund 220 Zeichen bei 8 Filmen pro Seite, rund 105 bei 6 Filmen und rund 85 bei 9 Filmen (bei einer Seite von 1200 × 1600 Pixeln). So wird sie möglichst nie abgeschnitten.

Das Widget darf aus Sicherheitsgründen nur `www.berlin.de` und `api.mistral.ai` ansprechen. Eine andere API-Adresse funktioniert, nachdem ihr Host in `plugin.json` unter `requires` eingetragen ist.

## Was gezeigt wird

- **Alle Berliner Kinos:** Mit **Nur Filme, die jetzt laufen** (die Voreinstellung) zeigt das Widget die Top-Filme von Berlin.de und danach die Neustarts der letzten Wochen, die neuesten zuerst. **Nur kommende Neustarts** zeigt die Filme, die in den kommenden Wochen starten, den frühesten zuerst, jeden mit dem Tag, an dem er startet. **Laufende Filme und kommende Neustarts** zeigt zuerst die laufenden und danach die kommenden Filme. Welche Seite gezeigt wird, entscheidet die Option **Seite**.
- **Ausgewählte Kinos:** die Filme der gewählten Kinos, die noch eine Vorstellung vor sich haben. Unter dem Text stehen das Kino und bis zu drei Spielzeiten, darunter auch heute und morgen. Läuft ein Film in mehreren der gewählten Kinos, stehen die weiteren Kinos in einer eigenen Zeile.

Einen Film, den Berlin.de ein zweites Mal als andere Fassung listet (etwa „Eisensturm 3D"), zeigt das Widget nur einmal: die Fassung ohne Zusatz, sonst die ohne 3D.

Ein Film ohne Plakat bekommt ein farbiges Feld mit Film-Symbol in derselben Fläche. Hat er statt eines Plakats ein Filmbild, wird das Filmbild gezeigt.

Kann Berlin.de nicht erreicht werden, zeigt das Widget das zuletzt geladene Programm mit einem Hinweis darauf.

**Seite 0:** Jeder Bildaufbau, der für ein Display bestimmt ist (Senden, Zeitplan), zeigt die nächste Seite und nach der letzten wieder die erste. Jede Platzierung des Widgets (jede Zelle auf jeder Seite für jedes Display) dreht dabei ihre eigenen Seiten. Eine Vorschau, etwa im Editor, zeigt die Seite, die das Display als Nächstes zeigt, und dreht nicht weiter.

## Entwicklung

```sh
python3 kino_berlin/tests/test_server.py          # server.py prüfen
python3 tools/make_fixtures.py                    # die gespeicherten Seiten der Tests schreiben
python3 tools/make_demo.py                        # erfundene Filme mit gezeichneten Plakaten schreiben
python3 tools/preview.py --out preview/sheet.png  # das Widget im Headless-Chrome darstellen
```

Ein Bild des Widgets zeigt Filmplakate, die anderen gehören. Für ein Bild, das
viele Menschen sehen werden, stelle stattdessen die erfundenen Filme dar:

```sh
python3 tools/preview.py --fixtures tools/demo/programme.json --clean --cells 1200x1600 --width 1200 --height 1600 --out demo.png
```

Die Prüfungen brauchen nichts aus dem Internet. Sie lesen Seiten unter `kino_berlin/tests/fixtures/`, die `tools/make_fixtures.py` mit erfundenen Filmen schreibt, und sie sprechen mit einer nachgestellten KI. Die gespeicherten Seiten zeigen das Programm vom 9. Dezember 2026; dieses Datum ist dort „heute".

`tools/preview.py` lädt die Styles, Schriften und das Stylesheet der Widgets von einem Tesserae-Server (`--server`, Vorgabe `http://127.0.0.1:8765`) und baut die Zellen so auf wie der Tesserae-Komposer. `--cells` wählt die Zellgrößen, `--theme`, `--style` und `--locale` das Aussehen. `--options` enthält die Einstellungen der Zelle, ein Objekt für alle Zellen oder eines je Zelle. Mit `--fixtures` werden gespeicherte Ergebnisse von `fetch()` dargestellt, mit `--ai-settings` eine Datei mit den KI-Einstellungen. Die Bilder landen in `preview/`; dieser Ordner gehört nicht zum Repository, denn sie zeigen Filmplakate.

## Aufbau

```
kino_berlin/
  plugin.json        Manifest: Optionen, KI-Einstellungen, erlaubte Hosts
  server.py          liest Berlin.de, wählt die Seite, fasst mit KI zusammen
  client.js          zeichnet Kopfzeile und das Raster aus Plakaten
  strings/           die Texte der Oberfläche (de, en)
  tests/             Prüfungen für server.py, ohne Internet
    fixtures/        gespeicherte Seiten mit erfundenen Filmen, geschrieben von tools/make_fixtures.py
tools/
  make_fixtures.py   schreibt die gespeicherten Seiten
  preview.py         stellt das Widget im Headless-Chrome dar
```

`server.py` liest drei Arten von Seite von Berlin.de: die Übersichtsseite mit ihren Teasern (Plakat, Titel, Anreißertext), die Seite eines Kinos mit seinem Programm und die Seite eines Films mit der vollständigen Beschreibung und den Filmdaten. Was gelesen wurde, bleibt in `data/kino_berlin/` liegen: die Übersicht sechs Stunden lang, das Programm eines Kinos drei Stunden lang, die Seite eines Films zwei Tage lang.

## Herkunft und Lizenz

Programm, Beschreibungen und Plakate stammen von Berlin.de, dem offiziellen Hauptstadtportal, und sind Inhalte des Landes Berlin bzw. der jeweiligen Rechtegeber. Das Widget nennt seine Quelle auf dem Display. Berlin.de bietet keine eigene Schnittstelle für das Kinoprogramm an: Das Widget liest seine Seiten; ändern sie ihren Aufbau, muss die Auswertung in `server.py` angepasst werden.

Der Code dieses Widgets steht unter der GNU Affero General Public License, Version 3 oder später; siehe [LICENSE](LICENSE).
