// src/unflincher/static/js/scene.js -- one line of light that explains each page: it ties a quotation
// to the sentence it came from, becomes the wellbeing curve, trembles while a reply is being written,
// and is the caret on the writing page. Also the arrival of titles and analysis. light.js draws;
// this file reads the page and says where the line should be. Without WebGL the quotations, the
// curve, and the caret keep their plain CSS and SVG form (see the .has-light rules).
// tools/build_demo_css.py copies it for the public demo.
const LIGHT_KEY = "unflincher-light";
const LIGHT_MAX_AGE = 20000;
const IDLE_AFTER = 20;
const IDLE_FRAME = 0.066;
const ROOM_FRAME = 0.032;
const SWEEP_SECONDS = 1.35;

const QUOTE = ".quote, .quote-link";
const WAITING = ".stream-surface[data-streaming='1'], .generation-state[data-state='running']";

// ---- Shapes ----
// A shape is a list of parts. Each part takes its share `n` of the points and maps t in [0, 1] to a
// place, with optional brightness (glow), opening into a spectrum (split), and stillness (hold).
function straight(x0, y0, x1, y1) {
  return (t) => [mix(x0, x1, t), mix(y0, y1, t)];
}

function cubic(points) {
  return (t) => {
    const u = 1 - t;
    return [0, 1].map((axis) => (
      u ** 3 * points[0][axis] + 3 * u * u * t * points[1][axis] + 3 * u * t * t * points[2][axis] + t ** 3 * points[3][axis]
    ));
  };
}

function bend(x0, y0, x1, y1, amount = 0.55) {
  const reach = (x1 - x0) * amount;
  return cubic([[x0, y0], [x0 + reach, y0], [x1 - reach, y1], [x1, y1]]);
}

const valueAt = (value, t, fallback) => (typeof value === "function" ? value(t) : value ?? fallback);

function fillGoal(goal, count, parts, tint, origin) {
  const total = parts.reduce((sum, part) => sum + part.n, 0);
  let index = 0, taken = 0;
  parts.forEach((part, position) => {
    taken += part.n;
    const isLast = position === parts.length - 1;
    const end = isLast ? count : Math.round((taken / total) * count);
    const from = index, span = Math.max(1, end - from - (isLast ? 1 : 0));
    for (; index < end; index += 1) {
      const t = (index - from) / span;
      const [x, y] = part.at(t);
      goal.x[index] = x - origin.left;
      goal.y[index] = y - origin.top;
      goal.glow[index] = valueAt(part.glow, t, 1);
      goal.split[index] = valueAt(part.split, t, 0);
      goal.hold[index] = valueAt(part.hold, t, 0);
      goal.tint.set(typeof tint === "function" ? tint(index / count) : tint, index * 3);
    }
  });
}

// The lines of text an element occupies, first to last. Its pieces on one line count as one.
function textRows(target) {
  const rows = [];
  [...target.getClientRects()].filter((rect) => rect.width > 1).forEach((rect) => {
    const row = rows.find((candidate) => Math.abs(candidate.bottom - rect.bottom) < rect.height * 0.5);
    if (row) {
      row.left = Math.min(row.left, rect.left);
      row.right = Math.max(row.right, rect.right);
    } else {
      rows.push({left: rect.left, right: rect.right, top: rect.top, bottom: rect.bottom});
    }
  });
  return rows;
}

function contentRows(element) {
  const range = document.createRange();
  range.selectNodeContents(element);
  return textRows(range);
}

// Reads the monthly curve at any x, following the same Bezier segments the server drew.
function curveReader(months) {
  const samples = [];
  months.slice(1).forEach((to, index) => {
    const from = months[index];
    const middle = (from.x + to.x) / 2;
    for (let step = 0; step < 16; step += 1) {
      const t = step / 16, u = 1 - t;
      samples.push([
        u ** 3 * from.x + 3 * u * t * middle + t ** 3 * to.x,
        (u ** 3 + 3 * u * u * t) * from.y + (3 * u * t * t + t ** 3) * to.y,
        mix(from.score, to.score, smooth(t)),
      ]);
    }
  });
  const last = months[months.length - 1];
  samples.push([last.x, last.y, last.score]);
  return (x) => {
    let high = samples.findIndex(([at]) => at >= x);
    if (high < 0) high = samples.length - 1;
    if (high === 0) return {y: samples[0][1], score: samples[0][2]};
    const [low, up] = [samples[high - 1], samples[high]];
    const t = clamp((x - low[0]) / (up[0] - low[0] || 1));
    return {y: mix(low[1], up[1], t), score: mix(low[2], up[2], t)};
  };
}

// ---- Text ----
const CJK = /[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]/;
const GLYPHS = /[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]|[^\s\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]+|\s+/gu;
const CJK_PAUSE = /[，。；：！？]$/;
const CLOSING = /^[\s，。、？！：；”’）》」』,.!?:;)\]]+$/;

// Words that must stay whole, each with the punctuation that follows it.
function titleWords(text, lang) {
  const parts = typeof Intl !== "undefined" && Intl.Segmenter
    ? [...new Intl.Segmenter(lang || undefined, {granularity: "word"}).segment(text)].map(({segment}) => segment)
    : text.split(/(?<=\s)/);
  return parts.reduce((words, part) => {
    if (words.length && CLOSING.test(part)) words[words.length - 1] += part;
    else words.push(part);
    return words;
  }, []);
}

// Each word, or each character in Chinese, Japanese, and Korean, rises out of its own line.
function raiseTitle(title, lang) {
  if (!title || title.childElementCount) return;
  const text = title.textContent.trim();
  title.setAttribute("aria-label", text);
  const pieces = [];
  let clause = null;
  const fragment = document.createDocumentFragment();
  titleWords(text, lang).forEach((word) => {
    // Chinese and Japanese clauses start a new line together when they fit on one.
    if (!clause) {
      clause = document.createElement("span");
      clause.className = "title-clause";
      fragment.append(clause);
    }
    const body = word.trimEnd();
    const holder = document.createElement("span");
    holder.className = "title-word";
    holder.setAttribute("aria-hidden", "true");
    (CJK.test(body) ? [...body] : [body]).forEach((piece) => {
      const mask = document.createElement("span");
      const inner = document.createElement("span");
      inner.textContent = piece;
      inner.style.setProperty("--i", pieces.length);
      pieces.push(inner);
      mask.append(inner);
      holder.append(mask);
    });
    clause.append(holder);
    if (CJK_PAUSE.test(body)) clause = null;
    else if (body !== word) clause.append(" ");
  });
  title.replaceChildren(fragment);
  title.style.setProperty("--pace", `${Math.min(42, 1100 / pieces.length)}ms`);
  title.classList.add("is-raised");
}

// Lets a passage land one character at a time, still hot, and then restores its plain text.
function landText(container, {pace = 9, delay = 260} = {}) {
  if (!container) return;
  const nodes = [];
  const walker = document.createTreeWalker(container, NodeFilter.SHOW_TEXT);
  while (walker.nextNode()) {
    if (walker.currentNode.data.trim() && !walker.currentNode.parentElement.closest("time")) nodes.push(walker.currentNode);
  }
  let count = 0;
  nodes.forEach((node) => {
    node.replaceWith(...node.data.match(GLYPHS).map((piece) => {
      if (!piece.trim()) return document.createTextNode(piece);
      const glyph = document.createElement("span");
      glyph.className = "glyph";
      glyph.textContent = piece;
      glyph.style.setProperty("--i", count);
      count += 1;
      return glyph;
    }));
  });
  container.classList.add("is-ready");
  if (!count) return;
  const step = Math.min(pace, 3200 / count);
  container.style.setProperty("--pace", `${step}ms`);
  container.style.setProperty("--late", `${delay}ms`);
  container.querySelectorAll(`${QUOTE}, time`).forEach((element) => {
    const glyph = element.querySelector(".glyph") || element.parentElement.querySelector(".glyph:last-of-type");
    element.style.setProperty("--i", glyph?.style.getPropertyValue("--i") || 0);
  });
  container.classList.add("is-landing");
  window.setTimeout(() => {
    container.classList.remove("is-landing");
    container.querySelectorAll(".glyph").forEach((glyph) => glyph.replaceWith(...glyph.childNodes));
    container.normalize();
  }, delay + count * step + 1000);
}

function rollNumber(element) {
  if (!element || element.childElementCount) return;
  const digits = element.textContent.trim();
  element.classList.add("reels");
  element.replaceChildren(...[...digits].map((digit, index) => {
    const reel = document.createElement("span");
    const strip = document.createElement("span");
    reel.className = "reel";
    strip.textContent = "0123456789".split("").join("\n");
    strip.style.setProperty("--n", digit);
    strip.style.setProperty("--i", index);
    reel.append(strip);
    return reel;
  }));
}

function countUp(element, delay) {
  const goal = Number(element.textContent);
  if (!Number.isFinite(goal)) return;
  const start = performance.now() + delay;
  const tick = (now) => {
    const t = clamp((now - start) / 1300);
    element.textContent = Math.round(goal * (1 - (1 - t) ** 4));
    if (t < 1) window.requestAnimationFrame(tick);
  };
  element.textContent = "0";
  window.requestAnimationFrame(tick);
}

// Where the caret is, measured in a hidden copy of the field's text.
function createCaretReader(host) {
  const mirror = document.createElement("div");
  mirror.className = "caret-mirror";
  mirror.setAttribute("aria-hidden", "true");
  host.append(mirror);
  return (field) => {
    const style = getComputedStyle(field), box = field.getBoundingClientRect();
    const isLine = field.tagName === "INPUT";
    ["font", "letterSpacing", "lineHeight", "fontKerning"].forEach((name) => { mirror.style[name] = style[name]; });
    mirror.style.width = isLine ? "max-content" : `${box.width}px`;
    mirror.style.whiteSpace = isLine ? "pre" : "pre-wrap";
    const position = field.selectionDirection === "backward" ? field.selectionStart : field.selectionEnd;
    const end = document.createElement("span");
    end.textContent = "\u200b";
    mirror.replaceChildren(field.value.slice(0, position), end);
    const from = mirror.getBoundingClientRect(), at = end.getBoundingClientRect();
    const size = parseFloat(style.fontSize);
    return {
      x: box.left + Math.min(box.width, at.left - from.left - field.scrollLeft),
      y: isLine ? box.top + box.height / 2 : box.top + (at.top - from.top) + at.height / 2 - field.scrollTop,
      height: size * 1.25,
    };
  };
}

// ---- The scene ----
// frame: the element whose page this is, or null for the document. The light fills its canvas.
// lights: the {room, line} of an earlier scene on the same canvases, so the line carries on from it.
// loadEntry(id): resolves to an element holding another entry's .record-metadata, h2, and .diary-prose.
// peek(id): opens another entry over the page.  openEntry(id): goes to an entry.
function createScene({
  frame = null, roomCanvas, lineCanvas, backButton = null, still = false, hasMotion = !still, remember = false,
  lights = null, loadEntry = null, peek = () => {}, openEntry = () => {},
}) {
  const root = frame || document;
  const host = frame || document.documentElement;
  const find = (selector) => root.querySelector(selector);
  const findAll = (selector) => [...root.querySelectorAll(selector)];
  const events = new AbortController();
  const listen = (target, type, handler, options = {}) => {
    target.addEventListener(type, handler, {...options, signal: events.signal});
  };

  let {room, line} = lights || {room: null, line: null};
  if (!lights) {
    try {
      room = createRoom(roomCanvas);
      line = room && createLine(lineCanvas);
    } catch (error) {
      console.warn("The light could not start.", error);
    }
  }

  const state = {
    pair: null, quote: null, visit: null, strip: null, probe: -1, section: 0, card: 0, isPast: false, typed: 9, sweep: -1,
    intro: -1, time: 0, quiet: 0, isLost: false, wait: "",
  };
  let origin = {left: 0, top: 0, width: 1, height: 1};
  let unit = 16;
  let curve = null, months = [], readCaret = null;

  const measure = () => {
    const {left, top, width, height} = roomCanvas.getBoundingClientRect();
    origin = {left, top, width: width || 1, height: height || 1};
  };
  const route = (parts, tint = WHITE) => fillGoal(line.goal, LINE_POINTS, parts, tint, origin);
  const lightRoom = (x, y) => {
    if (x !== null) room.state.targetX = clamp((x - origin.left) / origin.width);
    if (y !== null) room.state.targetY = clamp((y - origin.top) / origin.height);
  };
  const turn = (sway) => line?.turn(sway);
  const pulse = (at, speed) => { if (!still) line?.pulse(at, speed); };
  const isStacked = () => getComputedStyle(find(".entry-layout")).display !== "grid";
  const activeQuote = () => {
    if (state.pair === null) return null;
    if (state.quote?.isConnected && state.quote.dataset.pair === state.pair) return state.quote;
    return find(`[data-pair="${state.pair}"]:is(${QUOTE})`);
  };

  // ---- Quotations ----
  // The same words can be quoted twice. `quote` is the one the reader pointed at.
  function select(pair, {trace = false, quote: chosen = null} = {}) {
    const isNew = pair !== state.pair || (chosen !== null && chosen !== activeQuote());
    state.pair = pair;
    state.quote = chosen;
    findAll("[data-pair]").forEach((element) => element.classList.toggle("is-active", element.dataset.pair === pair));
    find(".entry-layout")?.classList.toggle("is-tracing", trace);
    const quote = activeQuote();
    if (state.strip) {
      const other = Number(quote?.dataset.peek) || null;
      state.strip.target = state.visit?.entry ?? other;
      state.strip.wake();
    }
    if (!isNew) return;
    turn(0.6);
    window.setTimeout(() => pulse(0, 1.15), 120);
  }

  // Whether both a quotation and its sentence are on the screen, which a low window may not manage.
  function isTraceable(quote) {
    const mark = find(`.entry-record mark[data-pair="${quote.dataset.pair}"]`);
    const floor = find(".conversation-dock")?.getBoundingClientRect().top ?? window.innerHeight;
    return Boolean(mark) && mark.getBoundingClientRect().bottom < find(".entry-record").getBoundingClientRect().bottom - 8
      && quote.getBoundingClientRect().bottom < floor;
  }

  function reveal(element) {
    const pane = element.closest(".entry-record, .entry-analysis");
    const behavior = still ? "auto" : "smooth";
    if (!pane || isStacked()) {
      element.scrollIntoView({block: "center", behavior});
      return;
    }
    const box = element.getBoundingClientRect(), paneBox = pane.getBoundingClientRect();
    const floor = pane.querySelector(".conversation-dock")?.getBoundingClientRect().top ?? paneBox.bottom;
    if (box.top > paneBox.top + unit * 2 && box.bottom < floor - unit) return;
    pane.scrollTo({top: pane.scrollTop + box.top - paneBox.top - paneBox.height * 0.4, behavior});
  }

  // Follows a quotation back to its day: the journal column changes and the analysis stays.
  async function visit(quote) {
    const entry = Number(quote.dataset.peek), {pair} = quote.dataset;
    select(pair, {trace: true});
    if (state.visit?.entry === entry) return;
    const source = await loadEntry(entry);
    if (state.pair !== pair) return;
    const record = find(".entry-record");
    const own = state.visit?.own ?? record.querySelector(".entry-column");
    const column = document.createElement("div");
    column.className = "entry-column";
    const metadata = source.querySelector(".record-metadata"), prose = source.querySelector(".diary-prose");
    const title = document.createElement("h1");
    title.textContent = source.querySelector("h2").textContent;
    prose.id = "";
    const back = backButton.cloneNode(true);
    back.addEventListener("click", leaveVisit);
    metadata.prepend(back);
    const link = document.createElement("a");
    link.href = quote.getAttribute("href");
    link.textContent = backButton.dataset.openLabel;
    link.addEventListener("click", (event) => {
      if (event.ctrlKey || event.metaKey || event.shiftKey) return;
      event.preventDefault();
      openEntry(entry);
    });
    metadata.append(link);
    column.append(metadata, title, prose);
    wrapText(document, prose, quote.dataset.peekText, () => {
      const mark = document.createElement("mark");
      mark.dataset.pair = pair;
      return mark;
    });
    swapRecord(column, {entry, own}, -1);
    back.focus({preventScroll: true});
  }

  function leaveVisit() {
    if (!state.visit) return;
    const {own} = state.visit;
    swapRecord(own, null, 1);
    const first = find(".quote[data-pair]");
    if (first) select(first.dataset.pair);
  }

  function swapRecord(column, visited, direction) {
    const record = find(".entry-record");
    const old = record.querySelector(".entry-column");
    if (visited === null) state.ownScroll = state.visit.scroll;
    state.visit = visited && {...visited, scroll: state.visit?.scroll ?? record.scrollTop};
    if (state.strip) state.strip.current = visited?.entry ?? Number(find("[data-current-entry]").dataset.currentEntry);
    const show = () => {
      old.replaceWith(column);
      old.classList.remove("is-leaving");
      column.style.setProperty("--from", direction);
      column.classList.add("is-arriving");
      record.scrollTop = visited ? 0 : state.ownScroll;
      if (visited) raise(column.querySelector("h1"));
      const mark = record.querySelector(`mark[data-pair="${state.pair}"]`);
      if (mark) reveal(mark);
      select(state.pair, {trace: Boolean(visited)});
      turn();
      pulse(0, 1);
    };
    if (!hasMotion) { show(); return; }
    old.style.setProperty("--from", direction);
    old.classList.add("is-leaving");
    window.setTimeout(show, 240);
  }

  const raise = (title) => raiseTitle(title, document.documentElement.lang);

  // ---- What the line does on each page ----
  // Every shape function sets a goal and returns whether the line should be seen.
  const tremble = (x0, x1, y, size) => {
    const wave = (t) => Math.sin(t * 21 - state.time * 13) * 0.6 + Math.sin(t * 11 + state.time * 9) * 0.4;
    const swell = 0.65 + 0.35 * Math.sin(state.time * 2.1);
    route([{
      n: 1, hold: 0.9,
      at: (t) => [mix(x0, x1, t), y + Math.sin(Math.PI * t) * wave(t) * size * swell],
      split: (t) => Math.sin(Math.PI * t) * 0.35,
      glow: (t) => Math.sin(Math.PI * t) ** 0.5,
    }]);
  };

  const edgeGlow = (x, top, bottom, strength, tint) => {
    route([{n: 1, at: straight(x, top, x, bottom), hold: 0.9, glow: (t) => Math.sin(Math.PI * t) * strength}], tint);
    return true;
  };

  function shapeWaiting() {
    const element = findAll(WAITING).find((candidate) => !candidate.hidden && candidate.getClientRects().length);
    const kind = element ? (element.matches(".generation-state") ? "state" : element.textContent ? "stream" : "empty") : "";
    if (kind !== state.wait) { state.wait = kind; turn(kind === "stream" ? 0.3 : 1); }
    if (!element) return null;
    const box = element.getBoundingClientRect();
    const pane = element.closest(".entry-analysis, .conversation-thread, .page-shell")?.getBoundingClientRect();
    const dock = find(".conversation-dock")?.getBoundingClientRect();
    const floor = Math.min(pane?.bottom ?? Infinity, dock && dock.bottom > box.top ? dock.top + unit : Infinity, window.innerHeight);
    const isShown = (y) => y > Math.max(pane?.top ?? 0, 0) && y < floor;
    if (kind === "stream") {
      const range = document.createRange();
      range.selectNodeContents(element);
      const last = [...range.getClientRects()].at(-1);
      if (!last || !isShown(last.top + last.height / 2)) return null;
      const y = last.top + last.height / 2, half = unit * 0.75;
      route([{n: 1, at: straight(last.right + 3, y - half, last.right + 3, y + half), hold: 0.8, glow: 0.9}]);
      lightRoom(last.right, y);
      return true;
    }
    const y = kind === "state" ? box.bottom - unit * 2.4 : box.top + box.height / 2;
    if (!isShown(y)) return null;
    const inset = kind === "state" ? unit * 1.2 : 0;
    tremble(box.left + inset, box.right - inset, y, unit * 1.1);
    lightRoom(frame || find(".entry-layout") ? null : (box.left + box.right) / 2, y);
    return true;
  }

  function shapeEntry() {
    const analysis = find(".entry-analysis"), record = find(".entry-record");
    const panel = analysis.getBoundingClientRect(), journal = record.getBoundingClientRect();
    const floor = analysis.querySelector(".conversation-dock")?.getBoundingClientRect().top ?? panel.bottom;
    const stacked = isStacked();
    const score = find(".entry-wellbeing-score")?.dataset.score;
    const tint = moodOf(score ? Number(score) : null);
    room.state.targetMood = tint;
    lightRoom(panel.left, null);
    const quote = activeQuote();
    if (!quote) {
      lightRoom(null, panel.top + panel.height * 0.36);
      return stacked ? false : edgeGlow(panel.left, panel.top + unit * 2, panel.bottom - unit * 2, 0.55, WHITE);
    }
    const first = textRows(quote)[0];
    if (!first) return false;
    const under = (element) => unit * 0.05 + parseFloat(getComputedStyle(element).fontSize) * 0.11;
    const quoteY = first.bottom + under(quote);
    const gutter = quote.closest("p, li, blockquote, h1, h2, h3, h4, .message-copy").getBoundingClientRect().left - unit * 1.1;
    const marks = [...record.querySelectorAll(`mark[data-pair="${state.pair}"]`)];
    let start = null, isDay = false;
    if (marks.length) {
      const last = marks[marks.length - 1], row = textRows(last).at(-1);
      if (row) start = {x: row.right, from: row.left, y: row.bottom + under(last)};
    } else if (!stacked && quote.dataset.peek) {
      const spot = state.strip?.spot(Number(quote.dataset.peek));
      if (spot) { start = {x: spot.x, from: spot.x, y: spot.y}; isDay = true; }
    }
    if (!start) return stacked ? false : edgeGlow(panel.left, panel.top + unit, panel.bottom - unit, 0.5, tint);
    lightRoom(null, (start.y + quoteY) / 2);

    if (stacked) {
      const x = panel.left + unit * 0.55, corner = unit;
      const down = (t) => [x + corner * (1 - Math.min(1, Math.sin(Math.PI * t) * 4)), mix(start.y, quoteY, t)];
      route([
        {n: 3, at: straight(start.x, start.y, start.from, start.y), hold: 1},
        {n: 1, at: straight(start.from, start.y, x + corner, start.y), glow: 0.3, hold: 1},
        {n: 3, at: down, glow: 0.6, hold: 1},
        {n: 1, at: straight(x + corner, quoteY, first.left, quoteY), glow: 0.3, hold: 1},
        {n: 3, at: straight(first.left, quoteY, first.right, quoteY), hold: 1},
      ], tint);
      return true;
    }

    if (quoteY < panel.top + unit * 0.5 || quoteY > floor - unit * 0.3) {
      // This quotation has scrolled away. The line moves on to the first one still in view.
      const next = !state.visit && [...analysis.querySelectorAll(".quote[data-pair]")].find((candidate) => {
        const box = candidate.getBoundingClientRect();
        return box.top > panel.top + unit && box.bottom < floor - unit;
      });
      if (next) select(next.dataset.pair);
      return Boolean(next);
    }
    if (!isDay && (start.y < journal.top + 4 || start.y > journal.bottom - 4)) return false;

    const tail = [
      {n: 0.5 + clamp((first.left - gutter) / (unit * 30)) * 1.6, hold: 0.95, at: straight(gutter, quoteY, first.left, quoteY),
        glow: (t) => 0.16 + 0.5 * (1 - t) ** 4 + 0.5 * t ** 8},
      {n: 2, at: straight(first.left, quoteY, first.right, quoteY), hold: 1},
    ];
    if (isDay) {
      // Rises from that day in the year strip and enters the glass on its way to the words.
      const path = cubic([
        [start.x, start.y], [start.x, start.y - unit * 11.5],
        [Math.min(gutter - unit * 9, start.x + (gutter - start.x) * 0.35), quoteY], [gutter, quoteY],
      ]);
      route([{
        n: 8, at: path, hold: (t) => (t < 0.04 ? 1 : t > 0.96 ? 0.95 : 0.1),
        split: (t) => {
          const [x] = path(t);
          return clamp((x - panel.left) / (unit * 3)) * clamp((gutter - x) / (unit * 4)) * 0.6;
        },
      }, ...tail], tint);
      analysis.style.setProperty("--edge-y", `${panel.height * 0.6}px`);
      return true;
    }
    const columnEdge = record.querySelector(".entry-column").getBoundingClientRect().right - unit * 2.6;
    const inside = Math.min(unit * 3.2, (gutter - panel.left) * 0.4);
    const turnX = Math.max(start.x, Math.min(columnEdge, panel.left - unit * 4));
    const path = bend(turnX, start.y, gutter, quoteY, 0.58);
    const opening = 0.85 * clamp(inside / (unit * 3));
    route([
      {n: 2, at: straight(start.from, start.y, start.x, start.y), hold: 1},
      {n: 0.4 + clamp((turnX - start.x) / (unit * 30)) * 1.6, hold: 0.95, at: straight(start.x, start.y, turnX, start.y),
        glow: (t) => 0.16 + 0.5 * (1 - t) ** 8 + 0.5 * t ** 4},
      {n: 7, at: path, hold: (t) => (t < 0.03 || t > 0.97 ? 0.95 : 0.05),
        split: (t) => {
          const [x] = path(t);
          return smooth(clamp((x - panel.left) / inside)) * smooth(clamp((gutter - x) / inside / 1.3)) * opening;
        }},
      ...tail,
    ], tint);
    let step = 0;
    while (step < 30 && path(step / 30)[0] < panel.left) step += 1;
    analysis.style.setProperty("--edge-y", `${path(step / 30)[1] - panel.top}px`);
    return true;
  }

  function headingRow(section) {
    const heading = section.querySelector("h2, h3, p");
    return heading && contentRows(heading).at(-1);
  }

  function shapeReport() {
    const plot = find(".curve-plot")?.getBoundingClientRect();
    const sections = findAll(".report-section");
    const viewTop = Math.max(origin.top, find(".page-shell").getBoundingClientRect().top, 0);
    const viewBottom = Math.min(origin.top + origin.height, window.innerHeight);
    const isPast = !plot || plot.bottom < viewTop + (viewBottom - viewTop) * 0.24;
    if (isPast !== state.isPast) {
      state.isPast = isPast;
      turn();
      if (isPast) line.state.veil = Math.min(line.state.veil, 0.25);
    }
    line.state.targetVeil = isPast || state.time < state.veilFrom ? 0 : 1;
    if (!isPast) {
      const from = months[0].x, to = months[months.length - 1].x;
      const at = (t) => mix(from, to, t);
      route(
        [{n: 1, at: (t) => [plot.left + at(t) * plot.width, plot.top + curve(at(t)).y * plot.height], hold: 0.5}],
        (t) => moodOf(curve(at(t)).score),
      );
      line.state.veilBase = plot.bottom - origin.top;
      const probe = state.probe >= 0;
      room.state.targetMood = moodOf(probe ? curve(state.probe).score : 64);
      lightRoom(plot.left + plot.width * (probe ? mix(0.5, state.probe, 0.5) : 0.66), plot.top + plot.height * 0.4);
      return true;
    }
    if (!sections.length) return false;

    // Reading on, the light comes down and ties a finding to the words it rests on.
    const middle = mix(viewTop, viewBottom, 0.48);
    let nearest = 0, distance = Infinity;
    sections.forEach((section, index) => {
      const box = section.getBoundingClientRect(), away = Math.abs((box.top + box.bottom) / 2 - middle);
      if (away < distance) { distance = away; nearest = index; }
    });
    if (nearest !== state.section) { state.section = nearest; state.card = 0; turn(0.6); pulse(0, 1); }
    const section = sections[nearest], cards = [...section.querySelectorAll(".report-evidence a")];
    const card = cards[state.card] || cards[0];
    sections.forEach((other, index) => other.classList.toggle("is-lit", index === nearest));
    findAll(".report-evidence a").forEach((other) => other.classList.toggle("is-lit", other === card));
    const head = headingRow(section), box = section.getBoundingClientRect();
    if (!head || box.bottom < viewTop + unit * 4 || head.top > viewBottom || head.bottom < viewTop) return false;
    const headY = head.bottom + unit * 0.35;
    lightRoom(head.right, headY);
    const quote = card && contentRows(card.querySelector("q"))[0];
    if (!quote || getComputedStyle(section).gridTemplateColumns.split(" ").length < 2) {
      route([{n: 1, at: straight(head.left, headY, head.right, headY), hold: 1}]);
      return true;
    }
    const cardBox = card.getBoundingClientRect(), quoteY = quote.bottom + unit * 0.16;
    lightRoom(cardBox.left, cardBox.top);
    const prose = section.querySelector(".report-prose").getBoundingClientRect();
    const turnX = Math.max(head.right + unit, Math.min(prose.right - unit * 6, cardBox.left - unit * 6));
    const path = bend(turnX, headY, cardBox.left + unit * 1.3, quoteY, 0.5);
    route([
      {n: 2, at: straight(head.left, headY, head.right, headY), hold: 1},
      {n: 2, at: straight(head.right, headY, turnX, headY), hold: 0.95, glow: (t) => 0.2 + 0.5 * t ** 5 + 0.6 * (1 - t) ** 6},
      {n: 4, at: path, hold: (t) => (t < 0.05 || t > 0.95 ? 0.95 : 0.1),
        split: (t) => clamp((path(t)[0] - cardBox.left + unit) / unit) * (1 - t) * 1.4},
      {n: 2, at: straight(quote.left, quoteY, quote.right, quoteY), hold: 1},
    ]);
    card.style.setProperty("--edge-y", `${quoteY - cardBox.top}px`);
    return true;
  }

  function shapeConversation() {
    const composer = find(".conversation-composer").getBoundingClientRect();
    lightRoom(origin.left + origin.width / 2, composer.bottom);
    const quote = activeQuote(), row = quote && textRows(quote)[0];
    if (row && row.bottom < composer.top - unit) {
      const y = row.bottom + unit * 0.06;
      route([{n: 1, at: straight(row.left, y, row.right, y), hold: 1}]);
      return true;
    }
    const isTyping = Boolean(document.activeElement?.closest?.(".conversation-composer"));
    route([{
      n: 1, hold: 0.6, at: straight(composer.left + unit, composer.top + 0.5, composer.right - unit, composer.top + 0.5),
      glow: (t) => Math.sin(Math.PI * t) ** 1.2 * (isTyping ? 1 : 0.55),
    }]);
    return true;
  }

  function shapeWriting() {
    const title = find(".writing-title"), body = find(".writing-body"), desk = find(".writing-desk");
    if (state.sweep >= 0) {
      const titleBox = title.getBoundingClientRect(), bodyBox = body.getBoundingClientRect();
      const floor = Math.min(bodyBox.bottom, origin.top + origin.height * 0.8) + unit;
      const passed = smooth(clamp(state.sweep / SWEEP_SECONDS));
      const y = mix(titleBox.top - unit, floor, passed);
      if (passed < 1) {
        route([{n: 1, hold: 0.9, at: straight(bodyBox.left - unit * 3, y, bodyBox.right + unit * 3, y), glow: (t) => Math.sin(Math.PI * t) ** 0.4}]);
      } else {
        tremble(bodyBox.left - unit * 3, bodyBox.right + unit * 3, y, unit * 0.8);
      }
      title.style.setProperty("--swept", `${y - titleBox.top}px`);
      body.style.setProperty("--swept", `${y - bodyBox.top}px`);
      lightRoom((bodyBox.left + bodyBox.right) / 2, y);
      return true;
    }
    const field = [title, body].find((candidate) => candidate === document.activeElement);
    if (!field) return false;
    readCaret ||= createCaretReader(frame || document.body);
    const caret = readCaret(field), page = desk.parentElement.getBoundingClientRect();
    const floor = find(".writing-dock").getBoundingClientRect().top;
    if (caret.y < page.top || caret.y > floor) return false;
    const heat = Math.exp(-state.typed * 5), half = (caret.height * (1 + heat * 0.35)) / 2;
    route([{
      n: 1, hold: 0.75, at: straight(caret.x, caret.y - half, caret.x, caret.y + half),
      glow: 0.62 + 0.3 * Math.sin(state.time * 2.4) + heat * 0.4,
    }]);
    lightRoom(caret.x, caret.y);
    return true;
  }

  function shapeFinder() {
    const box = find(".finder-form").getBoundingClientRect();
    route([{n: 1, hold: 0.8, at: straight(box.left, box.bottom, box.right, box.bottom), glow: (t) => 0.35 + 0.65 * Math.sin(Math.PI * t)}]);
    lightRoom((box.left + box.right) / 2, box.bottom);
    return true;
  }

  // Lists, settings, and messages: the light rests under the page's heading.
  function shapeRest() {
    const heading = find(".page-heading, .error-document h1");
    if (!heading) return false;
    const box = heading.getBoundingClientRect(), y = box.bottom + unit * 0.9;
    const top = find(".app-topbar")?.getBoundingClientRect().bottom ?? 0;
    lightRoom(box.left + unit * 6, y);
    if (y < top + unit * 0.5) return false;
    route([{n: 1, hold: 0.7, at: straight(box.left, y, box.right, y), glow: (t) => (1 - t) ** 1.6}]);
    return true;
  }

  function shapeNow() {
    if (find(".finder[open]")) return shapeFinder();
    if (find(".perspective-menu[open]")) return false; // It would cross the choices.
    const waiting = shapeWaiting();
    if (waiting !== null) return waiting;
    if (find(".entry-layout")) return shapeEntry();
    if (find(".report-layout")) return shapeReport() || shapeRest();
    if (find(".conversation-workspace")) return shapeConversation();
    if (find(".writing-desk")) return shapeWriting();
    return shapeRest();
  }

  // ---- Frames ----
  function advance(dt) {
    state.time += dt;
    state.typed += dt;
    state.quiet += dt;
    measure();
    if (line && !state.isLost) {
      room.state.targetMood = WHITE;
      line.state.targetVeil = 0;
      const isBusy = find(".writing-desk[data-busy='1']");
      state.sweep = isBusy ? Math.max(0, state.sweep + dt) : -1;
      if (state.intro >= 0) {
        // The first visit: the light crosses the dark once, then takes its place.
        state.intro += dt;
        line.state.reveal = smooth(clamp(state.intro / 0.85));
        line.state.targetAlpha = 1;
        const y = origin.top + origin.height / 2;
        route([{n: 1, at: straight(origin.left - 20, y, origin.left + origin.width + 20, y)}]);
        line.snap();
        if (state.intro > 1.05) { state.intro = -1; line.turn(); window.setTimeout(() => pulse(0, 0.9), 900); }
      } else {
        line.state.targetAlpha = shapeNow() ? 1 : 0;
        if (still) line.snap();
      }
      state.roomDue = (state.roomDue ?? 0) - dt;
      if (state.roomDue <= 0) { room.draw(still ? 0 : state.time, ROOM_FRAME); state.roomDue = ROOM_FRAME; }
      line.draw(state.time, dt, state.probe);
    }
    state.strip?.draw(dt);
  }

  let last = 0, handle = 0;
  function loop(now) {
    handle = window.requestAnimationFrame(loop);
    const elapsed = (now - last) / 1000;
    // Nothing has happened for a while, so the room breathes at a lower rate.
    if (state.quiet > IDLE_AFTER && elapsed < IDLE_FRAME) return;
    last = now;
    advance(Math.min(0.05, elapsed || 0.016));
  }

  function resize() {
    measure();
    unit = parseFloat(getComputedStyle(document.documentElement).fontSize);
    if (line && !state.isLost) {
      room.resize(origin.width, origin.height);
      line.resize(origin.width, origin.height, Math.max(1, unit / 16));
      line.state.settle = 9;
    }
    const analysis = find(".entry-analysis");
    analysis?.style.setProperty("--pane-height", `${analysis.clientHeight}px`);
    state.strip?.resize();
  }

  // ---- The wellbeing curve under the pointer ----
  function initCurve() {
    const figure = find(".wellbeing-curve"), data = figure?.querySelector("[data-curve-months]");
    if (!data) return;
    months = JSON.parse(data.textContent);
    curve = curveReader(months);
    state.veilFrom = hasMotion ? 0.6 : 0;
    const plot = figure.querySelector(".curve-plot");
    const needle = document.createElement("span"), label = document.createElement("p");
    needle.className = "curve-needle";
    label.className = "curve-probe";
    [needle, label].forEach((element) => element.setAttribute("aria-hidden", "true"));
    label.append(document.createElement("strong"), document.createElement("span"), document.createElement("em"));
    figure.append(needle, label);
    const monthAt = (event) => {
      const box = plot.getBoundingClientRect(), x = clamp((event.clientX - box.left) / box.width);
      return months.reduce((best, month) => (Math.abs(month.x - x) < Math.abs(best.x - x) ? month : best));
    };
    listen(plot, "pointermove", (event) => {
      if (event.pointerType !== "mouse") return;
      const month = monthAt(event), box = plot.getBoundingClientRect(), outer = figure.getBoundingClientRect();
      state.probe = month.x;
      figure.classList.add("is-probing");
      [month.score, month.month, month.title].forEach((text, index) => { label.children[index].textContent = text; });
      const x = box.left - outer.left + month.x * box.width;
      needle.style.left = `${x}px`;
      needle.style.top = `${box.top - outer.top + month.y * box.height}px`;
      label.style.left = `${x}px`;
      label.classList.toggle("is-flipped", month.x > 0.7);
    });
    listen(plot, "pointerleave", () => { state.probe = -1; figure.classList.remove("is-probing"); });
    listen(plot, "click", (event) => {
      if (event.target.closest("a")) return;
      peek(monthAt(event).entry);
    });
  }

  // ---- Arrival ----
  function arrive() {
    findAll(".entry-record h1, .report-heading h1, .conversation-heading h1, .page-heading h1, .error-document h1").forEach(raise);
    if (!hasMotion) return;
    landText(find("#ai-commentary, .entry-analysis .analysis-prose"));
    rollNumber(find(".entry-wellbeing-score strong"));
    findAll(".curve-score").forEach((score, index) => countUp(score, 500 + index * 130));
    const waiting = findAll(".report-section, .report-rail").filter((element) => (
      element.getBoundingClientRect().top > Math.min(window.innerHeight, origin.top + origin.height) * 0.92
    ));
    if (!waiting.length || typeof IntersectionObserver === "undefined") return;
    const observer = new IntersectionObserver((entries) => entries.forEach((entry) => {
      if (!entry.isIntersecting) return;
      entry.target.classList.remove("is-below");
      observer.unobserve(entry.target);
    }), {rootMargin: "0px 0px -10% 0px"});
    waiting.forEach((element) => { element.classList.add("is-below"); observer.observe(element); });
    events.signal.addEventListener("abort", () => observer.disconnect());
  }

  // A message flies up from where it was typed.
  function watchTurns() {
    const thread = find("#chat-thread");
    if (!thread || !hasMotion) return;
    const observer = new MutationObserver((records) => records.forEach(({addedNodes}) => addedNodes.forEach((node) => {
      const copy = node.nodeType === 1 && node.matches(".conversation-message.is-user") && node.querySelector(".message-copy");
      if (!copy) return;
      const from = find(".conversation-composer").getBoundingClientRect(), to = copy.getBoundingClientRect();
      copy.animate(
        [{transform: `translate(${from.left - to.left}px, ${from.top - to.top}px)`, opacity: 0.5}, {transform: "none", opacity: 1}],
        {duration: 620, easing: "cubic-bezier(0.2, 0.9, 0.2, 1)"},
      );
    })));
    observer.observe(thread, {childList: true});
    events.signal.addEventListener("abort", () => observer.disconnect());
  }

  // ---- Events ----
  function initQuotes() {
    if (find(".entry-layout")) {
      const first = findAll(".quote[data-pair]").find(isTraceable) || find(".quote[data-pair]") || find(".quote-link[data-pair]");
      if (first) select(first.dataset.pair);
    }
    listen(root, "pointerover", (event) => {
      if (event.pointerType !== "mouse") return;
      const hit = event.target.closest?.(":is(.quote, .quote-link, .entry-record mark)[data-pair]");
      const quote = hit?.matches(QUOTE) ? hit : null;
      const card = event.target.closest?.(".report-evidence a");
      if (hit) {
        // While another day is open only its own quotation is on the screen twice.
        if (!state.visit || hit.dataset.pair === state.pair) select(hit.dataset.pair, {trace: true, quote});
      } else if (state.pair !== null && !state.visit) {
        find(".entry-layout")?.classList.remove("is-tracing");
        if (!find(".entry-layout")) select(null);
      }
      if (card && card.closest(".report-section") === findAll(".report-section")[state.section]) {
        const index = [...card.closest(".report-evidence").querySelectorAll("a")].indexOf(card);
        if (index !== state.card) { state.card = index; turn(0.6); pulse(0.1, 1.2); }
      }
    });
    listen(root, "focusin", (event) => {
      const quote = event.target.closest?.(`:is(${QUOTE})[data-pair]`);
      if (quote?.matches(":focus-visible") && !state.visit) select(quote.dataset.pair);
    });
    const follow = (event) => {
      const hit = event.target.closest?.(":is(.quote, .quote-link, .entry-record mark)[data-pair]");
      if (!hit || !find(".entry-layout") || event.ctrlKey || event.metaKey || event.shiftKey) return;
      if (hit.matches(".quote-link")) {
        if (!loadEntry || isStacked()) return;
        event.preventDefault();
        visit(hit).catch(() => { openEntry(Number(hit.dataset.peek)); });
        return;
      }
      event.preventDefault();
      if (state.visit && !hit.matches("mark")) leaveVisit();
      select(hit.dataset.pair);
      const other = hit.matches("mark") ? activeQuote() : find(`.entry-record mark[data-pair="${hit.dataset.pair}"]`);
      if (other) reveal(other);
    };
    // Before evidence.js, which would open the other entry in a dialog.
    listen(root, "click", follow, {capture: true});
    listen(root, "keydown", (event) => {
      if (event.key === "Escape" && state.visit && !document.querySelector("dialog[open]")) { leaveVisit(); return; }
      if ((event.key === "Enter" || event.key === " ") && event.target.matches?.(".quote[data-pair]")) follow(event);
    });
  }

  function initPointer() {
    let pressed = null, before = null;
    listen(window, "pointermove", (event) => {
      state.quiet = 0;
      if (event.pointerType !== "mouse") return;
      if (line && !state.isLost && !still) {
        if (before) {
          const pushX = clamp(event.clientX - before.x, -60, 60) * 5, pushY = clamp(event.clientY - before.y, -60, 60) * 7;
          line.pluck(event.clientX - origin.left, event.clientY - origin.top, pushX, pushY, line.state.unit * 46);
        }
        before = {x: event.clientX, y: event.clientY};
        room.state.pointerX = (event.clientX - origin.left) / origin.width;
        room.state.pointerY = (event.clientY - origin.top) / origin.height;
      }
      const glass = event.target.closest?.(".entry-analysis, .report-evidence a") || find(".entry-analysis");
      if (glass) {
        const box = glass.getBoundingClientRect();
        glass.style.setProperty("--pointer-x", `${event.clientX - box.left}px`);
        glass.style.setProperty("--pointer-y", `${event.clientY - box.top}px`);
      }
      const button = still ? null : event.target.closest?.(".button--accent");
      if (pressed && pressed !== button) pressed.style.translate = "";
      pressed = button;
      if (button) {
        const box = button.getBoundingClientRect();
        button.style.translate = `${((event.clientX - box.left) / box.width - 0.5) * 6}px ${((event.clientY - box.top) / box.height - 0.5) * 6}px`;
      }
    }, {passive: true});
    ["keydown", "wheel", "touchstart", "scroll"].forEach((type) => {
      listen(window, type, () => { state.quiet = 0; }, {passive: true, capture: true});
    });
    listen(root, "input", (event) => {
      state.typed = 0;
      if (event.target.closest(".conversation-composer")) pulse(0, 2);
    });
  }

  // The finder is a modal dialog, so the canvas joins it in the top layer to draw its underline.
  function watchFinder() {
    const finder = find("dialog.finder");
    if (!finder || !line || !lineCanvas.showPopover) return;
    const observer = new MutationObserver(() => {
      if (finder.open) {
        lineCanvas.popover = "manual";
        lineCanvas.showPopover();
      } else if (lineCanvas.popover) {
        lineCanvas.popover = null;
      }
      turn();
    });
    observer.observe(finder, {attributes: true, attributeFilter: ["open"]});
    events.signal.addEventListener("abort", () => observer.disconnect());
  }

  // ---- From one page to the next ----
  function saveLine() {
    const points = [];
    for (let index = 0; index < LINE_POINTS; index += 6) {
      points.push(+(line.x[index] / origin.width).toFixed(4), +(line.y[index] / origin.height).toFixed(4));
    }
    const {x, y, power, mood} = room.state;
    try {
      window.sessionStorage.setItem(LIGHT_KEY, JSON.stringify({at: Date.now(), points, alpha: line.state.alpha, room: {x, y, power, mood}}));
    } catch {
      // Storage is blocked. The next page starts from the dark.
    }
  }

  function restoreLine() {
    let saved = null;
    try {
      saved = JSON.parse(window.sessionStorage.getItem(LIGHT_KEY));
    } catch {
      return false;
    }
    if (!saved?.points || Date.now() - saved.at > LIGHT_MAX_AGE) return false;
    const pairs = saved.points.length / 2;
    route([{n: 1, at: (t) => {
      const position = t * (pairs - 1), index = Math.min(pairs - 2, Math.floor(position));
      return [0, 1].map((axis) => mix(saved.points[index * 2 + axis], saved.points[index * 2 + 2 + axis], position - index)
        * (axis ? origin.height : origin.width) + (axis ? origin.top : origin.left));
    }}]);
    line.snap();
    line.state.alpha = saved.alpha;
    Object.assign(room.state, saved.room);
    line.turn();
    window.setTimeout(() => pulse(0, 0.9), 700);
    return true;
  }

  // ---- Start ----
  host.classList.toggle("has-light", Boolean(line));
  initCurve();
  initQuotes();
  initPointer();
  resize();
  if (line) {
    if (still) state.intro = -1;
    else if (lights) line.turn();
    else if (!(remember && restoreLine())) state.intro = 0;
    if (remember) listen(window, "pagehide", saveLine);
    [roomCanvas, lineCanvas].forEach((canvas) => {
      listen(canvas, "webglcontextlost", (event) => {
        event.preventDefault();
        state.isLost = true;
        host.classList.remove("has-light");
      });
      listen(canvas, "webglcontextrestored", () => {
        room.setup();
        line.setup();
        state.isLost = false;
        host.classList.add("has-light");
        resize();
      });
    });
    watchFinder();
  }
  arrive();
  watchTurns();
  const sizes = new ResizeObserver(resize);
  sizes.observe(frame || document.documentElement);
  listen(window, "resize", resize);
  document.fonts?.ready.then(() => state.strip?.resize());
  handle = window.requestAnimationFrame(loop);

  return {
    state, select, resize, advance, lights: line && {room, line},
    // Whether to draw at all. The public site stops the light while its frame is off the screen.
    run(isRunning) {
      window.cancelAnimationFrame(handle);
      if (isRunning) handle = window.requestAnimationFrame(loop);
    },
    setDays(days) {
      const strip = find(".year-strip"), current = Number(find("[data-current-entry]")?.dataset.currentEntry);
      if (!strip || state.strip) return;
      state.strip = createStrip(strip, days, {current, open: openEntry, host: frame || document.body});
      if (state.strip) select(state.pair);
    },
    stop() {
      window.cancelAnimationFrame(handle);
      sizes.disconnect();
      events.abort();
      host.classList.remove("has-light");
    },
  };
}

// ---- The application ----
async function fetchEntry(id) {
  const response = await fetch(`/entry/${id}/peek`);
  if (!response.ok) throw new Error(`entry failed: ${response.status}`);
  const holder = document.createElement("div");
  holder.innerHTML = await response.text();
  localizeEntryDates(holder);
  return holder;
}

function startScene() {
  const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const openEntry = (id) => { window.location.href = `/entry/${id}`; };
  const scene = createScene({
    roomCanvas: document.getElementById("light-room"),
    lineCanvas: document.getElementById("light-line"),
    backButton: document.getElementById("record-back")?.content.firstElementChild,
    still,
    hasMotion: document.documentElement.classList.contains("has-motion"),
    remember: true,
    loadEntry: fetchEntry,
    openEntry,
    peek(id) {
      const link = document.createElement("a");
      link.href = `/entry/${id}`;
      link.dataset.peek = id;
      openPeek(document, link).catch(() => openEntry(id));
    },
  });
  if (document.querySelector(".year-strip")) {
    fetch("/archive/days").then((response) => (response.ok ? response.json() : [])).then(scene.setDays).catch((error) => console.warn("The year strip keeps its plain form.", error));
  }
}

if (typeof document !== "undefined" && document.getElementById?.("light-line")) {
  document.addEventListener("DOMContentLoaded", startScene);
}
if (typeof module !== "undefined" && module.exports) {
  module.exports = {bend, curveReader, fillGoal, textRows, titleWords};
}
