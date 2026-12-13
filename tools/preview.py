# Copyright (C) 2026 Matti Riemer
# Licensed under the GNU Affero General Public License, version 3 or later:
# https://github.com/mattiri/tesserae-kino-berlin/blob/main/LICENSE

"""Render the widget the way Tesserae's composer would, in headless Chrome.

Starts a small local server that serves a harness page and the widget
folder under ``/plugins/kino_berlin/``; everything else under ``/static/``
and ``/plugins/`` comes from a Tesserae server (its real tokens, fonts and
widget stylesheet, kept under ``preview/static-cache/``). The harness builds
the same cell markup as Tesserae's compose page, calls the widget's
``render()`` with a ``ctx`` like the composer's, and Chrome takes a
screenshot.

The widget's data comes from its own ``fetch()``, reading Berlin.de; what
it reads is kept under ``preview/data/``, so a second run is quick.

Usage:
    python3 tools/preview.py --out preview/sheet-6.png --cells 1200x1600 --options '{"layout": "6"}'
    python3 tools/preview.py --out preview/sheet-sizes.png \\
        --cells 1200x1600,480x800,800x480,380x240 --options '{"layout": "9"}'
    python3 tools/preview.py --out preview/sheet-cinemas.png --cells 1200x1600 \\
        --options '{"scope": "cinemas", "cinemas": ["30202", "30200"]}' \\
        --server http://tesserae.example:8765

``--server`` is a Tesserae server, by default the one on this computer. Its
styles, fonts and widget stylesheet are what the widget is drawn with.
``--fixtures tools/demo/programme.json`` shows invented films with drawn
posters (written by ``tools/make_demo.py``), for a picture that many people
will see. ``--clean`` leaves out the margin and the label.
``--options`` may hold a list with one object per cell. ``--fixtures`` shows
saved fetch() results instead of reading Berlin.de. ``--ai-settings`` is a
JSON file with ``ai_base_url``, ``ai_api_key`` and ``ai_model`` for the
summaries; without it the descriptions' first sentences are shown.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

ROOT = Path(__file__).resolve().parent.parent
WIDGET = ROOT / "kino_berlin"
PREVIEW = ROOT / "preview"
CACHE = PREVIEW / "static-cache"
DATA = PREVIEW / "data"
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
PROFILE = PREVIEW / "chrome-profile"
SIZES = {"xs": 180, "sm": 400, "md": 700}  # longer side -> size token, as composer.js

sys.path.insert(0, str(WIDGET))
import server as widget_server  # noqa: E402


def size_token(w: int, h: int) -> str:
    longest = max(w, h)
    for name, limit in SIZES.items():
        if longest <= limit:
            return name
    return "lg"


def harness(specs: list[dict], theme: str, style: str, clean: bool = False) -> str:
    cells = []
    for spec in specs:
        strings = json.loads((WIDGET / "strings" / f"{spec['lang-file']}.json").read_text(encoding="utf-8"))
        ctx = {
            "cell": {
                "w": spec["w"], "h": spec["h"], "size": size_token(spec["w"], spec["h"]),
                "plugin": "kino_berlin", "plugin_id": "kino_berlin",
                "options": spec["options"], "fragment": "full",
            },
            "panel": {"w": 1200, "h": 1600, "portrait": True},
            "font": {"family": "Inter", "weight": 400},
            "data": spec["data"],
            "fragment": "full",
            "locale": spec["locale"],
            "strings": strings,
            "preview": False,
        }
        cells.append({"ctx": ctx, "label": spec["label"]})
    payload = json.dumps(cells)
    body_class = ' class="clean"' if clean else ""
    return f"""<!doctype html>
<html><head><meta charset="utf-8">
<link rel="stylesheet" href="/static/icons/phosphor/bold/style.css">
<link rel="stylesheet" href="/static/style/spectra-tokens.css">
<link rel="stylesheet" href="/static/style/spectra-styles.css">
<style>
  @font-face {{ font-family: "Inter"; font-weight: 400; src: url("/plugins/fonts_core/static/inter/400.woff2") format("woff2"); }}
  @font-face {{ font-family: "Inter"; font-weight: 700; src: url("/plugins/fonts_core/static/inter/700.woff2") format("woff2"); }}
  @font-face {{ font-family: "Inter"; font-weight: 800; src: url("/plugins/fonts_core/static/inter/800.woff2") format("woff2"); }}
  html, body {{ margin: 0; padding: 0; }}
  body {{
    --font-family: "Inter", system-ui, sans-serif;
    font-family: "Inter", system-ui, sans-serif;
    background: #777;
  }}
  .sheet {{ display: flex; flex-wrap: wrap; align-items: flex-start; gap: 20px; padding: 20px; }}
  .frame {{ position: relative; }}
  .cell {{
    position: relative; box-sizing: border-box; overflow: hidden;
    background: var(--bg); --cell-corner-radius: 8px;
  }}
  .cell-content {{ position: absolute; top: 0; left: 0; width: 100%; height: 100%; container-type: size; }}
  .tag {{
    position: absolute; left: 0; bottom: 0; z-index: 3; padding: 2px 5px;
    font: 11px/1.3 Menlo, monospace; background: #000; color: #fff;
  }}
  /* a picture of the widget alone, as for a catalog: no margin, no label */
  body.clean {{ background: var(--surface); }}
  body.clean .sheet {{ padding: 0; gap: 0; }}
</style></head>
<body data-theme="{theme}" data-style="{style}"{body_class}>
<div class="sheet" id="sheet"></div>
<script type="module">
  const cells = {payload};
  const sheet = document.getElementById("sheet");
  // Like the composer: no waiting for fonts before a widget renders.
  const mod = await import("/plugins/kino_berlin/client.js");
  for (const spec of cells) {{
    const frame = document.createElement("div");
    frame.className = "frame";
    const cell = document.createElement("div");
    cell.className = "cell";
    cell.style.width = spec.ctx.cell.w + "px";
    cell.style.height = spec.ctx.cell.h + "px";
    const content = document.createElement("div");
    content.className = "cell-content";
    cell.appendChild(content);
    const tag = document.createElement("span");
    if (!{json.dumps(clean)}) {{
      tag.className = "tag";
      tag.textContent = spec.label;
    }}
    frame.appendChild(cell);
    if (!{json.dumps(clean)}) frame.appendChild(tag);
    sheet.appendChild(frame);
    const strings = spec.ctx.strings;
    spec.ctx.t = (key, fallback) => strings[key] ?? fallback ?? key;
    const shadow = content.attachShadow({{ mode: "open" }});
    try {{
      await mod.default(shadow, spec.ctx);
    }} catch (err) {{
      content.textContent = "render failed: " + err;
      console.error(err);
    }}
    const grid = shadow.querySelector(".kb-grid");
    if (grid) {{
      const shown = [...shadow.querySelectorAll(".kb-card")].filter((c) => !c.hidden);
      const boxes = shown.map((c) => {{
        const b = c.querySelector(".kb-picture")?.getBoundingClientRect();
        const x = c.querySelector(".kb-text")?.getBoundingClientRect();
        return b && x ? `${{Math.round(b.width)}}x${{Math.round(b.height)}}@${{Math.round(b.left)}} text ${{Math.round(x.width)}}@${{Math.round(x.left)}}` : "";
      }});
      // how many characters a line of summary holds, and how many are cut off
      const first = shown[0]?.querySelector(".kb-summary");
      let cpl = 0;
      if (first) {{
        const probe = document.createElement("p");
        probe.className = "kb-summary";
        probe.style.cssText = "display:block;min-height:0;position:absolute;visibility:hidden;width:" + Math.round(first.getBoundingClientRect().width) + "px";
        probe.textContent = "Der Film erzählt von einer Frau, die eines Morgens aufwacht und feststellt, dass nichts mehr so ist wie vorher. ".repeat(6).trim();
        first.parentElement.appendChild(probe);
        const lh = parseFloat(getComputedStyle(probe).lineHeight) || 1;
        cpl = Math.round(probe.textContent.length / Math.max(1, Math.round(probe.getBoundingClientRect().height / lh)));
        probe.remove();
      }}
      const lines = Number(getComputedStyle(grid).getPropertyValue("--kb-lines")) || 0;
      const lens = shown.map((c) => c.querySelector(".kb-summary")?.textContent.length || 0);
      const cut = shown.filter((c) => {{ const s = c.querySelector(".kb-summary"); return s && s.scrollHeight > s.clientHeight + 1; }}).length;
      console.log(`[metrics] ${{spec.label}} ${{spec.ctx.cell.w}}x${{spec.ctx.cell.h}} grid ${{getComputedStyle(grid).getPropertyValue("--kb-cols")}}x${{getComputedStyle(grid).getPropertyValue("--kb-rows")}} lines ${{lines}} cpl ${{cpl}} cap ~${{lines * cpl}} cut ${{cut}}/${{shown.length}} lens ${{lens.join(",")}} shown ${{shown.length}} boxes ${{boxes.slice(0, 2).join(" | ")}}`);
    }}
  }}
  await document.fonts.ready;
  window.__done = true;
</script>
</body></html>
"""


class Handler(BaseHTTPRequestHandler):
    origin = ""
    page = ""

    def log_message(self, *args: object) -> None:  # quiet
        pass

    def _send(self, body: bytes, ctype: str) -> None:
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        path = unquote(urlparse(self.path).path)
        if path in ("/", "/index.html"):
            return self._send(self.page.encode("utf-8"), "text/html; charset=utf-8")
        if path.startswith("/plugins/kino_berlin/"):
            local = (WIDGET / path[len("/plugins/kino_berlin/"):]).resolve()
            if WIDGET in local.parents and local.is_file():
                ctype = {".js": "text/javascript; charset=utf-8", ".json": "application/json",
                         ".svg": "image/svg+xml"}.get(local.suffix, "application/octet-stream")
                return self._send(local.read_bytes(), ctype)
            self.send_error(404)
            return
        if path.startswith("/demo/"):  # the invented films of tools/demo
            demo = (ROOT / "tools" / "demo").resolve()
            local = (demo / path[len("/demo/"):]).resolve()
            if demo in local.parents and local.is_file():
                ctype = {".svg": "image/svg+xml", ".json": "application/json"}.get(
                    local.suffix, "application/octet-stream")
                return self._send(local.read_bytes(), ctype)
            self.send_error(404)
            return
        if path.startswith("/static/") or path.startswith("/plugins/"):
            cached = (CACHE / path.lstrip("/")).resolve()
            if CACHE not in cached.parents:
                self.send_error(404)
                return
            if not cached.is_file():
                try:
                    with urllib.request.urlopen(self.origin + path, timeout=20) as resp:
                        body = resp.read()
                except Exception as err:  # noqa: BLE001
                    self.send_error(502, str(err))
                    return
                cached.parent.mkdir(parents=True, exist_ok=True)
                cached.write_bytes(body)
            ctype = {".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8",
                     ".woff2": "font/woff2", ".woff": "font/woff", ".json": "application/json",
                     ".svg": "image/svg+xml"}.get(cached.suffix, "application/octet-stream")
            return self._send(cached.read_bytes(), ctype)
        self.send_error(404)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="preview/sheet.png")
    ap.add_argument("--theme", default="light")
    ap.add_argument("--style", default="standard")
    ap.add_argument("--locale", default="de")
    ap.add_argument("--lang-file", default="", help="strings file; default: the locale's base language")
    ap.add_argument("--server", default="http://127.0.0.1:8765")
    ap.add_argument("--cells", default="1200x1600")
    ap.add_argument("--options", default="{}", help="one object for every cell, or a list, one per cell")
    ap.add_argument("--fixtures", default="", help="JSON list of fetch() results, one per cell (cycled)")
    ap.add_argument("--ai-settings", default="", help="JSON file with ai_base_url, ai_api_key, ai_model")
    ap.add_argument("--clean", action="store_true",
                    help="a picture of the widget alone, without margin and label")
    ap.add_argument("--width", type=int, default=1300)
    ap.add_argument("--height", type=int, default=1700)
    args = ap.parse_args()

    cells = [tuple(int(n) for n in c.lower().split("x")) for c in args.cells.split(",")]
    options = json.loads(args.options)
    if isinstance(options, dict):
        options = [options]
    ai = json.loads(Path(args.ai_settings).read_text(encoding="utf-8")) if args.ai_settings else {}
    fixtures = json.loads(Path(args.fixtures).read_text(encoding="utf-8")) if args.fixtures else None
    if isinstance(fixtures, dict):  # one saved result serves every cell
        fixtures = [fixtures]

    specs = []
    for index, (w, h) in enumerate(cells):
        cell_options = options[index % len(options)]
        if fixtures:
            data = fixtures[index % len(fixtures)]
        else:
            data = widget_server.fetch(cell_options, ai, ctx={"data_dir": str(DATA)})
        label = " ".join(f"{key}={value}" for key, value in cell_options.items() if value not in ("", [], None, False))
        specs.append({
            "w": w, "h": h, "locale": args.locale,
            "lang-file": args.lang_file or args.locale.split("-")[0],
            "options": cell_options, "data": data,
            "label": f"{w}x{h} {args.locale} {label}".strip(),
        })

    Handler.origin = args.server
    Handler.page = harness(specs, args.theme, args.style, args.clean)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    port = httpd.server_address[1]

    out = (ROOT / args.out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--enable-logging=stderr",
        f"--user-data-dir={PROFILE}", f"--window-size={args.width},{args.height}",
        "--virtual-time-budget=25000", f"--screenshot={out}", f"http://127.0.0.1:{port}/",
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    httpd.shutdown()
    errors = [line for line in result.stderr.splitlines() if "CONSOLE" in line or "Uncaught" in line]
    for line in errors[:30]:
        print(line[line.find("[metrics]"):] if "[metrics]" in line else line, file=sys.stderr)
    print(f"{out} ({out.stat().st_size if out.exists() else 0} bytes)")


if __name__ == "__main__":
    main()
