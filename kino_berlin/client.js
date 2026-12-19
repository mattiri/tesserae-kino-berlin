// Copyright (C) 2026 Matti Riemer
// Licensed under the GNU Affero General Public License, version 3 or later:
// https://github.com/mattiri/tesserae-kino-berlin/blob/main/LICENSE

// kino_berlin, the films showing in Berlin's cinemas, from Berlin.de.
//
// The title bar names the page. A line under it says whose programme this
// is and how many films it lists. The films follow as a grid of cards: the
// poster, and under it the title, a line of data (genre, running time, age
// rating) and a short summary. In the programme of chosen cinemas a card
// also names the cinema and its next shows. A footer names the source.
//
// Every poster has the same shape and is as wide as the text under it:
// the picture fills its frame and is cut at its edges (cover). A frame is
// as wide as the card; when the card is lower than that, poster and text
// together grow narrower until they fit.
//
// The cell's "layout" option says how many films a page holds (6, 8 or 9)
// and so how many cards stand beside and above each other. In a cell too
// small for that, cards are left out: fewer rows, then fewer columns, and
// the summaries get shorter before any of that.
//
// Every part of a card's text keeps its room even when it has nothing to
// show (a short title, a film without an age rating), so that the titles
// and the posters of a row line up. Type follows the width of a card's
// content (cqi), so the same layout reads at the same relative size in a
// narrow cell and on a large panel.

const LAYOUTS = { "6": [3, 2], "8": [4, 2], "9": [3, 3] };
// per layout: the row height (in em) its summaries need, how many lines of
// summary they take, and the most they may take when the card has room
const LINES = { "6": [21, 4, 4], "8": [21, 6, 10], "9": [14, 3, 3] };
const SHOWS = { "6": 3, "8": 2, "9": 2 }; // showtimes a card names
const BOX = 3 / 4; // a picture frame's width as a share of its height
const NEW_DAYS = 8; // a film that started within these days is new
// a version at the end of a film's title, as in "French Connection (OmU)":
// the shows say which version they are
const VERSION_END = /\s*\(([^()\s]{1,12})\)$/;

function escapeHtml(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));
}

function fill(text, values) {
  return String(text).replace(/\{(\w+)\}/g, (match, key) => (key in values ? String(values[key]) : match));
}

const FORMATTERS = new Map();

function formatted(date, locale, options) {
  const key = `${locale}|${JSON.stringify(options)}`;
  if (!FORMATTERS.has(key)) {
    FORMATTERS.set(key, new Intl.DateTimeFormat(locale, { timeZone: "UTC", ...options }));
  }
  try {
    return FORMATTERS.get(key).format(date);
  } catch {
    return "";
  }
}

// server.py sends days as ISO dates. Format such a day itself, whatever
// time zone the browser is in.
function utcDate(iso) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(iso || ""));
  return m ? new Date(Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3]))) : null;
}

function dayAndMonth(date, locale) {
  return formatted(date, locale, { day: "2-digit", month: "2-digit" });
}

function showDay(iso, todayIso, locale, t) {
  const date = utcDate(iso);
  const today = utcDate(todayIso);
  if (!date || !today) return "";
  if (iso === todayIso) return t("today", "Today");
  const tomorrow = new Date(today);
  tomorrow.setUTCDate(tomorrow.getUTCDate() + 1);
  if (iso === tomorrow.toISOString().slice(0, 10)) return t("tomorrow", "Tomorrow");
  const weekday = formatted(date, locale, { weekday: "short" }).replace(/\.$/, "");
  return `${weekday} ${dayAndMonth(date, locale)}`;
}

function isNew(film, todayIso) {
  const start = utcDate(film.start);
  const today = utcDate(todayIso);
  if (!start || !today || start > today) return false;
  return (today - start) / 86400000 < NEW_DAYS;
}

// The shows of a film's first cinema. A version (OmU, OV...) that all of
// them share is named once at the end instead of after every time.
function showtimes(place, today, locale, t, count) {
  const shows = (place.shows || []).slice(0, count);
  if (!shows.length) return "";
  const notes = [...new Set(shows.map((show) => String(show.note || "").trim()).filter(Boolean))];
  const shared = notes.length === 1 ? notes[0] : "";
  const times = shows.map((show) => {
    const time = `${showDay(show.date, today, locale, t)} ${escapeHtml(show.time)}`;
    return !shared && show.note ? `${time} ${escapeHtml(show.note)}` : time;
  });
  return shared ? `${times.join(" · ")} · ${escapeHtml(shared)}` : times.join(" · ");
}

// Text and posters are measured below, so wait for what changes their
// size: the widget stylesheet (the link loads on its own) and the page's
// font.
async function whenStyled(shadow) {
  const link = shadow.querySelector('link[rel="stylesheet"]');
  if (link && !link.sheet) {
    await new Promise((resolve) => {
      link.addEventListener("load", resolve, { once: true });
      link.addEventListener("error", resolve, { once: true });
    });
  }
  try {
    const fonts = shadow.host?.ownerDocument?.fonts;
    if (fonts?.ready) {
      void shadow.querySelector(".kb-title")?.scrollHeight; // a first layout starts the font
      await fonts.ready;
    }
  } catch {
    // measure in whatever font is there
  }
}

// Loads every poster. One that fails at an address is tried at its second
// address, and when that fails too, the coloured tile behind it shows.
// What is not there after a few seconds is left out too: the renderer must
// not wait for it.
function whenPictures(shadow) {
  const pictures = [...shadow.querySelectorAll("img.kb-img")];
  const settled = Promise.allSettled(pictures.map(async (img) => {
    for (let attempt = 0; attempt < 2; attempt++) {
      try {
        await img.decode();
        return;
      } catch {
        // the next address, if there is one
      }
      const next = img.dataset.fallback || "";
      delete img.dataset.fallback;
      if (!next) break;
      img.src = next;
    }
    img.parentElement?.classList.add("is-missing");
    img.remove();
  }));
  const timeout = new Promise((resolve) => setTimeout(resolve, 5000));
  return Promise.race([settled, timeout]);
}

// Fewer cards and shorter summaries until they fit the cell. Returns how
// many cards are shown.
function fit(root, layout) {
  const grid = root.querySelector(".kb-grid");
  if (!grid) return 0;
  const cards = [...grid.querySelectorAll(".kb-card")];
  if (!cards.length) return 0;
  const em = parseFloat(getComputedStyle(grid).fontSize) || 16;
  const box = grid.getBoundingClientRect();
  const style = getComputedStyle(grid);
  const columnGap = parseFloat(style.columnGap) || 0;
  const rowGap = parseFloat(style.rowGap) || 0;

  let [columns, rows] = LAYOUTS[layout] || LAYOUTS["6"];
  const columnFits = (n) => (box.width - columnGap * (n - 1)) / n >= Math.max(120, 5.4 * em);
  while (columns > 1 && !columnFits(columns)) columns--;
  const [needed, full, most] = LINES[layout] || LINES["6"];
  const cardWidth = (box.width - columnGap * (columns - 1)) / columns;
  const cardGap = parseFloat(getComputedStyle(cards[0].querySelector(".kb-content")).rowGap) || 0;
  const rowHeight = (total) => (box.height - rowGap * (total - 1)) / total;
  const linesFor = (height) =>
    height >= needed ? full : height >= 11 ? Math.max(1, Math.round(full / 2)) : height >= 7.5 ? 1 : 0;

  // The first card's text, as tall as it is in a card as wide as the column
  cards.forEach((card, index) => { card.hidden = index >= columns; });
  const textAsWideAsTheCard = textProbe(grid, full);
  // How wide poster and text are in a row of ``height`` with ``lines`` of
  // summary: a poster is as wide as the room the text leaves it, and the
  // text gets smaller as both grow narrower, so its height counts at that
  // narrower width.
  const contentWidth = (height, lines) => {
    const text = textAsWideAsTheCard(lines);
    return Math.min(cardWidth, (0.75 * Math.max(0, height - cardGap)) / (1 + (0.75 * text) / cardWidth));
  };
  // Rows are given up from the bottom as long as they would leave poster
  // and text too little of the card's width; a row that is left shows
  // fewer lines first.
  let chosen = null;
  for (let total = rows; total >= 1; total--) {
    const lines = linesFor(rowHeight(total) / em);
    if (contentWidth(rowHeight(total), lines) >= 0.62 * cardWidth) {
      chosen = { rows: total, lines };
      break;
    }
  }
  rows = chosen ? chosen.rows : 1;
  let lines = chosen ? chosen.lines : linesFor(rowHeight(1) / em);

  grid.style.setProperty("--kb-cols", columns);
  grid.style.setProperty("--kb-rows", rows);
  cards.forEach((card, index) => { card.hidden = index >= columns * rows; });
  // A card that is narrower than its row is tall has room above its poster:
  // the summary may take it, line by line.
  if (lines === full && most > full) lines = Math.max(full, Math.min(most, roomyLines(grid, lines)));
  grid.style.setProperty("--kb-lines", lines);
  root.classList.toggle("kb--no-summary", lines === 0);
  return columns * rows;
}

// Measures the first card's text with poster and text as wide as the card
// and gives a function: the text's height for a count of lines. A line's
// height and the height of the rest of the text do not change with the
// count.
function textProbe(grid, lines) {
  const card = [...grid.querySelectorAll(".kb-card")].find((one) => !one.hidden);
  const text = card?.querySelector(".kb-text");
  if (!text) return () => 0;
  grid.style.setProperty("--kb-lines", lines);
  const before = text.offsetHeight;
  grid.style.setProperty("--kb-lines", lines + 1);
  const lineHeight = text.offsetHeight - before;
  grid.style.setProperty("--kb-lines", lines);
  const rest = before - lines * lineHeight; // title, line of data and the gaps
  return (count) => rest + count * lineHeight;
}

// How many lines of summary a card has room for when poster and text are
// as wide as the card. Measured on the first card: a line's height and the
// height of the rest of the text do not change with the count of lines.
function roomyLines(grid, lines) {
  const card = [...grid.querySelectorAll(".kb-card")].find((one) => !one.hidden);
  const content = card?.querySelector(".kb-content");
  const text = card?.querySelector(".kb-text");
  if (!content || !text) return lines;
  const gap = parseFloat(getComputedStyle(content).rowGap) || 0;
  const width = card.clientWidth;
  content.style.width = `${width}px`;
  grid.style.setProperty("--kb-lines", lines);
  const before = text.offsetHeight;
  grid.style.setProperty("--kb-lines", lines + 1);
  const lineHeight = text.offsetHeight - before;
  if (!(lineHeight > 0)) return lines;
  const rest = before - lines * lineHeight; // title, line of data and the gaps
  const room = card.clientHeight - gap - width / BOX - rest;
  return Math.max(0, Math.floor(room / lineHeight + 0.5));
}

// Gives the poster and the text under it one width, the same on every
// card of the page. It is the card's width, unless the card is lower than
// a poster of that width and the text need: then both grow narrower, step
// by step, until they fit. The text gets smaller with the width, which is
// why the steps are measured.
function sizeContent(root) {
  const cards = [...root.querySelectorAll(".kb-card")].filter((card) => !card.hidden);
  const first = cards[0];
  const content = first?.querySelector(".kb-content");
  const text = first?.querySelector(".kb-text");
  if (!content || !text) return;
  const gap = parseFloat(getComputedStyle(content).rowGap) || 0;
  const cardWidth = first.clientWidth;
  const roomFor = (width) => first.clientHeight - text.offsetHeight - gap;
  let width = cardWidth;
  for (let pass = 0; pass < 8; pass++) {
    content.style.width = `${width}px`;
    const next = Math.min(cardWidth, Math.floor(roomFor(width) * BOX));
    if (Math.abs(next - width) < 3) break;
    width = Math.max(80, next);
  }
  // whatever the steps came to, the poster must fit the room that is left
  content.style.width = `${width}px`;
  const fitted = Math.floor(roomFor(width) * BOX);
  if (fitted < width) width = Math.max(80, fitted);
  for (const card of cards) card.querySelector(".kb-content")?.style.setProperty("width", `${width}px`);
}

export default async function render(shadow, ctx) {
  const t = ctx?.t || ((key, fallback) => fallback ?? key);
  const data = ctx?.data;
  const size = ctx?.cell?.size || "lg";
  const locale = ctx?.locale || "en";
  const css = `<link rel="stylesheet" href="/static/style/spectra-widgets.css">`;

  if (!data || data.error || !Array.isArray(data.items)) {
    shadow.innerHTML = `${css}
      <div class="w kb" data-widget="kino_berlin">
        <div class="w-title"><i class="ph-bold ph-warning-circle"></i><h3>${escapeHtml(t("title", "Cinema Berlin"))}</h3></div>
        <div class="w-body"><p class="u-muted">${escapeHtml(data?.error || t("error_title", "The programme could not be loaded"))}</p></div>
      </div>`;
    return;
  }

  const layout = LAYOUTS[data.layout] ? data.layout : "6";
  const today = data.date || "";
  const items = data.items;
  const inCinemas = data.scope === "cinemas";
  const cinemas = inCinemas && Array.isArray(data.cinemas) ? data.cinemas : [];
  const filmsText = data.total === 1 ? t("one_film", "1 film") : fill(t("films", "{n} films"), { n: data.total ?? items.length });
  const selectionText = {
    upcoming: t("selection_upcoming", "Upcoming releases"),
    both: t("selection_both", "Running films and upcoming releases"),
  }[data.selection] || "";
  const scopeParts = [cinemas.length ? cinemas.join(", ") : t("scope_all", "All Berlin cinemas"), selectionText].filter(Boolean);
  const pageText = data.pages > 1 ? escapeHtml(fill(t("page", "Page {page} of {pages}"), { page: data.page, pages: data.pages })) : "";
  const anyOtherCinema = items.some((film) => Array.isArray(film.cinemas) && film.cinemas.length > 1);
  const anyStart = items.some((film) => film.upcoming && utcDate(film.start));

  let footer;
  if (data.stale) {
    footer = `<p class="kb-foot is-stale"><i class="ph-bold ph-warning-circle"></i>${escapeHtml(t("stale", "Berlin.de cannot be reached right now."))}</p>`;
  } else {
    const updated = new Date(data.updated);
    const stamp = Number.isNaN(updated.getTime())
      ? dayAndMonth(utcDate(today), locale)
      : `${dayAndMonth(updated, locale)} ${formatted(updated, locale, { hour: "2-digit", minute: "2-digit", timeZone: "Europe/Berlin" })}`;
    footer = `<p class="kb-foot"><span>${escapeHtml(fill(t("source", "Source: {name}"), { name: data.source || "Berlin.de" }))}</span><span>${escapeHtml(fill(t("updated", "As of {date}"), { date: stamp }))}</span></p>`;
  }

  const cards = items.map((film, index) => {
    const accent = (index % 6) + 1;
    const meta = [];
    const start = utcDate(film.start);
    if (film.upcoming && start) {
      meta.push(`<span class="kb-new">${escapeHtml(fill(t("starts", "From {date}"), { date: dayAndMonth(start, locale) }))}</span>`);
    } else if (isNew(film, today)) {
      meta.push(`<span class="kb-new">${escapeHtml(t("new", "New"))}</span>`);
    }
    if (film.genre) meta.push(escapeHtml(film.genre));
    if (Number.isFinite(film.runtime)) meta.push(escapeHtml(fill(t("minutes", "{n} min"), { n: film.runtime })));
    if (film.fsk) meta.push(escapeHtml(fill(t("fsk", "FSK {age}"), { age: film.fsk })));
    const metaLine = `<p class="kb-meta">${meta.join('<span class="kb-dot">·</span>')}</p>`;

    // the title without a version the shows name anyway
    const places = inCinemas && Array.isArray(film.cinemas) ? film.cinemas : [];
    let title = String(film.title || "");
    const version = VERSION_END.exec(title);
    if (version && places.some((place) => (place.shows || []).some((show) => show.note === version[1]))) {
      title = title.slice(0, version.index);
    }

    let where = "";
    if (places.length) {
      const others = places.slice(1).map((place) => place.name).filter(Boolean);
      where = `<div class="kb-where">
          <p class="kb-cinema"><i class="ph-bold ph-map-pin"></i>${escapeHtml(places[0].name)}</p>
          <p class="kb-times">${showtimes(places[0], today, locale, t, SHOWS[layout] || 3)}</p>
        </div>
        <p class="kb-also">${others.length ? escapeHtml(fill(t("also_in", "Also in {names}"), { names: others.join(", ") })) : ""}</p>`;
    }

    const picture = film.image
      ? `<img class="kb-img${film.image_kind === "still" ? " is-still" : ""}" src="${escapeHtml(film.image)}"${film.image_fallback ? ` data-fallback="${escapeHtml(film.image_fallback)}"` : ""} alt="" decoding="sync" referrerpolicy="no-referrer">`
      : "";
    return `<article class="kb-card" style="--kb-accent: var(--accent-${accent}); --kb-accent-soft: var(--accent-${accent}-soft);">
        <div class="kb-content">
          <div class="kb-picture${film.image ? "" : " is-missing"}" aria-hidden="true">
            <div class="kb-tile"><i class="ph-bold ph-film-strip"></i></div>
            ${picture}
          </div>
          <div class="kb-text">
            <h2 class="kb-title">${escapeHtml(title)}</h2>
            ${metaLine}
            <p class="kb-summary">${escapeHtml(film.summary)}</p>
            ${where}
          </div>
        </div>
      </article>`;
  }).join("");

  const empty = items.length
    ? ""
    : `<p class="kb-empty">${escapeHtml(t("no_films", "No films are listed for this selection right now."))}</p>`;

  const [columns, rows] = LAYOUTS[layout] || LAYOUTS["6"];
  const lines = (LINES[layout] || LINES["6"])[1];
  const layoutCss = `
    .w.kb {
      /* one colour for the marks in the text; the cards' own accents are
         for the tiles that stand in for a poster */
      --kb-mark: var(--accent-1);
      --kb-cols: ${columns};
      --kb-rows: ${rows};
      --kb-lines: ${lines};
      --kb-title-lines: 2;
      /* four narrow columns leave room above the posters: larger type fills it */
      --kb-type: ${layout === "8" ? 1.2 : 1};
      gap: 0.5em;
    }
    .kb-scope {
      margin: 0;
      font-size: var(--fs-caption);
      font-weight: var(--fw-semi);
      color: var(--text-muted);
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }
    .kb-body { gap: 0; }
    .kb-grid {
      flex: 1 1 auto;
      min-height: 0;
      display: grid;
      grid-template-columns: repeat(var(--kb-cols), minmax(0, 1fr));
      grid-template-rows: repeat(var(--kb-rows), minmax(0, 1fr));
      gap: 0.75em 0.9em;
    }
    /* A card holds its content (poster and text) from below; when the
       card is lower than the content needs, the room stays free above. */
    .kb-card {
      container-type: inline-size;
      display: flex;
      flex-direction: column;
      justify-content: flex-end;
      align-items: center;
      min-width: 0;
      min-height: 0;
      overflow: hidden;
    }
    .kb-card[hidden] { display: none; }
    .kb-content {
      container-type: inline-size;
      width: var(--kb-content-w, 100%);
      max-width: 100%;
      display: grid;
      grid-template-rows: auto auto;
      row-gap: 0.5em;
    }

    /* Every poster fills the same frame and is cut at its edges. A poster
       is cut at its top only, which keeps its title and its day at the
       bottom; a picture from the film, which is wider, is cut on all
       sides around its middle. The frame shows the page's shaded colour
       while a poster loads, and the coloured tile when a film has no
       poster or it cannot be loaded. */
    .kb-picture {
      position: relative;
      width: 100%;
      aspect-ratio: 3 / 4;
      overflow: hidden;
      background: var(--surface-sunken);
    }
    .kb-tile {
      position: absolute;
      inset: 0;
      display: grid;
      place-items: center;
      background: var(--kb-accent-soft);
      color: var(--kb-accent);
      visibility: hidden;
    }
    .kb-picture.is-missing .kb-tile { visibility: visible; }
    .kb-tile .ph-bold { font-size: 24cqi; }
    .kb-img {
      position: absolute;
      inset: 0;
      width: 100%;
      height: 100%;
      object-fit: cover;
      object-position: 50% 100%;
    }
    .kb-img.is-still { object-position: 50% 40%; }

    .kb-text {
      display: grid;
      gap: 0.14em;
      min-width: 0;
    }
    .kb-title {
      margin: 0;
      font-size: clamp(12px, calc(7.4cqi * var(--kb-type)), calc(1em * var(--kb-type)));
      font-weight: var(--fw-black);
      line-height: var(--lh-snug);
      letter-spacing: var(--ls-tight);
      overflow-wrap: anywhere;
      display: -webkit-box;
      -webkit-box-orient: vertical;
      -webkit-line-clamp: var(--kb-title-lines);
      overflow: hidden;
      min-height: calc(var(--kb-title-lines) * var(--lh-snug) * 1em);
    }
    .kb-meta,
    .kb-times,
    .kb-also {
      margin: 0;
      font-size: clamp(9px, calc(5.1cqi * var(--kb-type)), calc(0.72em * var(--kb-type)));
      line-height: 1.2;
      min-height: 1.2em;
      overflow-wrap: anywhere;
    }
    .kb-meta {
      font-weight: var(--fw-semi);
      color: var(--text-muted);
      display: -webkit-box;
      -webkit-box-orient: vertical;
      -webkit-line-clamp: 2;
      overflow: hidden;
    }
    /* On a page that says when a film starts, every card keeps the room
       for a second line, so that the lines of a row line up */
    .kb--starts .kb-meta { min-height: 2.4em; }
    .kb-new { color: var(--kb-mark); font-weight: var(--fw-black); }
    .kb-dot { color: var(--text-muted); font-weight: var(--fw-regular); margin: 0 0.22em; }
    .kb-summary {
      margin: 0;
      font-size: clamp(11px, calc(5.9cqi * var(--kb-type)), calc(0.8em * var(--kb-type)));
      line-height: 1.28;
      overflow-wrap: anywhere;
      display: -webkit-box;
      -webkit-box-orient: vertical;
      -webkit-line-clamp: var(--kb-lines);
      overflow: hidden;
      min-height: calc(var(--kb-lines) * 1.28em);
    }
    .kb--no-summary .kb-summary { display: none; }
    .kb-where { display: grid; gap: 0.14em; }
    .kb-cinema {
      margin: 0;
      font-size: clamp(9px, calc(5.1cqi * var(--kb-type)), calc(0.72em * var(--kb-type)));
      font-weight: var(--fw-bold);
      line-height: 1.2;
      color: var(--kb-mark);
      display: flex;
      align-items: center;
      gap: 0.3em;
      overflow-wrap: anywhere;
    }
    .kb-times {
      font-weight: var(--fw-bold);
      color: var(--text-primary);
      display: -webkit-box;
      -webkit-box-orient: vertical;
      -webkit-line-clamp: 2;
      overflow: hidden;
      min-height: 2.4em;
    }
    .kb-also { font-weight: var(--fw-semi); color: var(--text-muted); }
    .kb--one-cinema .kb-also { display: none; }
    .kb-empty,
    .kb-foot {
      margin: 0;
      font-size: var(--fs-caption);
      font-weight: var(--fw-semi);
      color: var(--text-muted);
      line-height: 1.25;
      overflow-wrap: anywhere;
    }
    .kb-foot {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 0.3em 0.8em;
    }
    .kb-foot.is-stale { color: var(--text-secondary); }
    .kb-foot .ph-bold { font-size: 1.15em; line-height: 1; }

    /* A short cell has no room for the line about the cinemas and the
       line about the source */
    .size-sm .kb-scope,
    .size-sm .kb-foot { display: none; }
  `;

  shadow.innerHTML = `${css}
    <style>${layoutCss}</style>
    <div class="w kb size-${escapeHtml(size)} layout-${layout}${anyOtherCinema ? "" : " kb--one-cinema"}${anyStart ? " kb--starts" : ""}" data-widget="kino_berlin">
      <div class="w-title">
        <i class="ph-bold ph-popcorn"></i>
        <h3>${escapeHtml(t("title", "Cinema Berlin"))}</h3>
        ${pageText ? `<span class="w-title-meta">${pageText}</span>` : ""}
      </div>
      <p class="kb-scope">${escapeHtml(scopeParts.join(" · "))} · ${escapeHtml(filmsText)}</p>
      <div class="w-body kb-body">
        <div class="kb-grid">${cards}</div>
        ${empty}
      </div>
      ${footer}
    </div>`;

  // The posters start loading at once; they are waited for below.
  const pictures = whenPictures(shadow);
  const root = shadow.querySelector(".w");
  await whenStyled(shadow);
  await pictures;
  fit(root, layout);
  sizeContent(root);
}
