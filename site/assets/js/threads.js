// src/unflincher/static/js/threads.js -- draws the lines between quotations in a reflection and the
// journal text they came from. Used by the entry page and, through tools/build_demo_css.py, by the
// public demo. Callers mark up the quotations; this file only measures and draws.

// The line leaves the entry along the gap under its text line, so it never crosses words, then
// turns through the space between the two columns.
function wirePath({fromX, fromY, columnEdge, toX, toY}) {
  const bend = (toX - columnEdge) * 0.6;
  return `M${fromX} ${fromY}H${columnEdge}C${columnEdge + bend} ${fromY} ${toX - bend} ${toY} ${toX} ${toY}`;
}

const STRIP_CLEARANCE = 9;

// A quotation from another entry leads down the gutter to its place in the year strip.
function stripPath({fromX, fromY, gutter, toX, toY}) {
  const turn = Math.min(48, Math.max(0, (toY - fromY) / 3));
  const run = toY - STRIP_CLEARANCE;
  const side = toX < gutter ? -1 : 1;
  const corner = Math.min(STRIP_CLEARANCE, Math.abs(toX - gutter) / 2);
  return `M${fromX} ${fromY}C${gutter} ${fromY} ${gutter} ${fromY} ${gutter} ${fromY + turn}`
    + `V${run - corner}Q${gutter} ${run} ${gutter + side * corner} ${run}`
    + `H${toX - side * corner}Q${toX} ${run} ${toX} ${run + corner}V${toY}`;
}

// Which bar of a year holds this day. The strip has 26 two-week bars (see routes/timeline.py).
function stripSlot(day, slots) {
  const [year, month, date] = day.split("-").map(Number);
  const dayOfYear = (Date.UTC(year, month - 1, date) - Date.UTC(year, 0, 1)) / 86400000;
  return Math.min(Math.floor(dayOfYear / 14), slots - 1);
}

// `pairs` holds {quotes, marks}: the elements on the analysis side and on the journal side.
// Returns a function that draws the lines again after a layout change.
function connectQuotes(layout, pairs) {
  const doc = layout.ownerDocument;
  const record = layout.querySelector(".entry-record");
  const analysis = layout.querySelector(".entry-analysis");
  const diary = layout.querySelector(".diary-prose");
  const reflection = layout.querySelector("#ai-commentary");
  const dock = analysis.querySelector(".conversation-dock");
  const wire = layout.querySelector(".evidence-wire");
  const strip = layout.parentElement.querySelector(".year-strip");
  const [threads, glow, line, pulse] = wire.querySelectorAll("path");
  const dots = wire.querySelectorAll("circle");
  const still = window.matchMedia("(prefers-reduced-motion: reduce)");
  let active = 0;
  let distant = null;

  // The layout, not the window, decides when the columns stack: the demo runs inside a frame.
  const isStacked = () => window.getComputedStyle(layout).display === "flex";
  const originOf = () => layout.getBoundingClientRect();

  // Where a line meets a quotation, or null while the quotation is scrolled out of its pane.
  const quoteEnd = (element, origin) => {
    const quote = element.getClientRects()[0];
    if (!quote) return null;
    const y = quote.top + quote.height / 2;
    if (y < analysis.getBoundingClientRect().top + 8 || y > dock.getBoundingClientRect().top - 8) return null;
    return {x: reflection.getBoundingClientRect().left - origin.left - 16, y: y - origin.top};
  };

  const pairLine = ({quotes, marks}, origin) => {
    const mark = [...marks[marks.length - 1].getClientRects()].at(-1);
    const to = quoteEnd(quotes[0], origin);
    const box = record.getBoundingClientRect();
    if (!mark || !to || mark.bottom < box.top + 8 || mark.bottom > box.bottom - 8) return null;
    const from = {x: mark.right - origin.left, y: mark.bottom - origin.top + 2};
    const columnEdge = Math.max(from.x, diary.getBoundingClientRect().right - origin.left + 4);
    return {from, to, light: to.y, path: wirePath({fromX: from.x, fromY: from.y, toX: to.x, toY: to.y, columnEdge})};
  };

  const stripBar = (link) => {
    const day = link.querySelector("time")?.dateTime || link.dataset.day;
    const bars = strip?.querySelectorAll(`[data-year="${day?.slice(0, 4)}"] rect`);
    return bars?.length ? bars[stripSlot(day, bars.length)] : null;
  };

  const distantLine = (link, origin) => {
    const bar = stripBar(link)?.getBoundingClientRect();
    const from = quoteEnd(link, origin);
    if (!bar?.width || !from) return null;
    const to = {x: bar.left + bar.width / 2 - origin.left, y: bar.top - origin.top - 4};
    const gutter = analysis.getBoundingClientRect().left - origin.left;
    return {from, to, light: from.y, path: stripPath({fromX: from.x, fromY: from.y, toX: to.x, toY: to.y, gutter})};
  };

  const draw = () => {
    // SVG elements have no `hidden` property, only the attribute.
    wire.setAttribute("hidden", "");
    if (isStacked()) return false;
    const origin = originOf();
    const lines = pairs.map((pair) => pairLine(pair, origin));
    const shown = distant ? distantLine(distant, origin) : lines[active];
    threads.setAttribute("d", lines.filter((item) => item && item !== shown).map((item) => item.path).join(""));
    [glow, line, pulse].forEach((path) => path.setAttribute("d", shown?.path || ""));
    dots.forEach((dot, index) => {
      const end = index ? shown?.to : shown?.from;
      dot.setAttribute("r", end ? dot.dataset.r : "0");
      dot.setAttribute("cx", end?.x || 0);
      dot.setAttribute("cy", end?.y || 0);
    });
    // The panel is lit from the point where the line arrives.
    if (shown) {
      const top = analysis.getBoundingClientRect().top - origin.top;
      analysis.style.setProperty("--light-y", `${Math.round(shown.light - top)}px`);
    }
    wire.removeAttribute("hidden");
    return Boolean(shown);
  };

  const animate = () => {
    if (still.matches || !line.getAttribute("d") || !line.animate) return;
    const length = line.getTotalLength();
    line.animate(
      [{strokeDasharray: `${length} ${length}`, strokeDashoffset: length},
        {strokeDasharray: `${length} ${length}`, strokeDashoffset: 0}],
      {duration: 620, easing: "cubic-bezier(0.16, 1, 0.3, 1)"},
    );
    const spark = Math.min(90, length / 4);
    pulse.animate(
      [{strokeDasharray: `${spark} ${length * 2}`, strokeDashoffset: spark, opacity: 1},
        {strokeDasharray: `${spark} ${length * 2}`, strokeDashoffset: -length, opacity: 1}],
      {duration: 900, easing: "cubic-bezier(0.3, 0, 0.2, 1)"},
    );
  };

  const paint = () => {
    pairs.forEach((pair, index) => [...pair.quotes, ...pair.marks].forEach((element) => {
      element.classList.toggle("is-active", !distant && index === active);
    }));
  };
  const setDistant = (link) => {
    if (distant) stripBar(distant)?.classList.remove("is-lit");
    distant = link;
    if (distant) stripBar(distant)?.classList.add("is-lit");
  };
  const select = (index) => {
    const changed = index !== active || distant;
    setDistant(null);
    active = index;
    paint();
    draw();
    if (changed) animate();
  };
  // Scrolls only the pane, or the page when the columns are stacked. The demo sits in a longer page.
  const reveal = (element) => {
    const behavior = still.matches ? "auto" : "smooth";
    if (isStacked()) {
      element.scrollIntoView({block: "center", behavior});
      return;
    }
    const pane = element.closest(".entry-record, .entry-analysis");
    const box = element.getBoundingClientRect();
    const paneBox = pane.getBoundingClientRect();
    const floor = pane === analysis ? dock.getBoundingClientRect().top : paneBox.bottom;
    if (box.top < paneBox.top || box.bottom > floor) {
      pane.scrollTo({top: pane.scrollTop + box.top - paneBox.top - paneBox.height / 3, behavior});
    }
  };
  // While a passage is being traced, the words around it step back.
  const trace = (element, start) => {
    element.addEventListener("pointerenter", (event) => {
      if (event.pointerType !== "mouse") return;
      layout.classList.add("is-tracing");
      start();
    });
    element.addEventListener("pointerleave", () => layout.classList.remove("is-tracing"));
  };

  pairs.forEach(({quotes, marks}, index) => {
    const sides = [[quotes, marks], [marks, quotes]];
    sides.forEach(([side, other]) => side.forEach((element) => {
      trace(element, () => select(index));
      element.addEventListener("click", () => {
        select(index);
        reveal(other[0]);
      });
    }));
    quotes[0].addEventListener("focus", () => select(index));
    quotes[0].addEventListener("keydown", (event) => {
      if (event.key !== "Enter" && event.key !== " ") return;
      event.preventDefault();
      reveal(marks[0]);
    });
  });
  reflection.querySelectorAll(".quote-link").forEach((link) => {
    const start = () => {
      if (distant === link) return;
      setDistant(link);
      paint();
      draw();
      animate();
    };
    const end = () => { if (distant === link) select(active); };
    trace(link, start);
    link.addEventListener("focus", start);
    link.addEventListener("pointerleave", end);
    link.addEventListener("blur", end);
  });

  // Opens on the first quotation whose two ends are both on screen.
  const open = () => {
    const visible = pairs.findIndex((pair, index) => {
      active = index;
      return draw();
    });
    active = Math.max(visible, 0);
    paint();
    draw();
  };
  [record, analysis].forEach((pane) => pane.addEventListener("scroll", draw, {passive: true}));
  new ResizeObserver(draw).observe(layout);
  open();
  (doc.fonts?.ready || Promise.resolve()).then(() => {
    open();
    animate();
  });
  return draw;
}

if (typeof module !== "undefined" && module.exports) {
  module.exports = {stripPath, stripSlot, wirePath};
}
