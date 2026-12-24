// src/unflincher/static/js/entry.js -- entry-detail interactions. Loaded only by entry_detail.html
// via {% block scripts %}, after app.js and evidence.js.
const CONVERSATION_STATE_KEY = "unflincherOpenConversation";

function bindReflectionTriggers(doc) {
  const notice = doc.getElementById("commentary-notice");
  const carriedError = window.sessionStorage?.getItem(REFLECTION_ERROR_KEY);
  if (carriedError) {
    window.sessionStorage.removeItem(REFLECTION_ERROR_KEY);
    setNotice(notice, carriedError, "failed");
  }
  const triggers = [...doc.querySelectorAll("[data-generate]")];
  triggers.forEach((trigger) => trigger.addEventListener("click", async () => {
    triggers.forEach((button) => { button.disabled = true; });
    clearNotice(notice);
    try {
      const response = await fetch(trigger.dataset.endpoint, {
        method: "POST",
        headers: {"Content-Type": "application/json", "X-CSRF-Token": getCsrfToken()},
        body: JSON.stringify({perspective: trigger.dataset.perspective || null}),
      });
      if (response.status === 409) {
        setNotice(notice, window.UI_MESSAGES.busy, "busy");
        return;
      }
      if (!response.ok) {
        // Surface the estimated size + model limit + actions for a stable 413
        // context_too_large exactly like streamInto does elsewhere; any other stable reason
        // (or an unparseable body) keeps the prior generic failure notice unchanged.
        const detail = await parseStableErrorDetail(response);
        setNotice(notice, stableErrorNoticeMessage(detail, window.UI_MESSAGES.requestFailed), "failed");
        return;
      }
      window.location.reload();
    } catch {
      setNotice(notice, window.UI_MESSAGES.requestFailed, "failed");
    } finally {
      triggers.forEach((button) => { button.disabled = false; });
    }
  }));
}

// The line leaves the entry along the gap under its text line, so it never crosses words, then
// turns through the space between the two columns.
function wirePath({fromX, fromY, columnEdge, toX, toY}) {
  const bend = (toX - columnEdge) * 0.6;
  return `M${fromX} ${fromY}H${columnEdge}C${columnEdge + bend} ${fromY} ${toX - bend} ${toY} ${toX} ${toY}`;
}

// Quotations from this entry: marks both sides and draws a line between the selected pair.
function initQuotePairs(doc) {
  const diary = doc.getElementById("diary-text");
  const reflection = doc.getElementById("ai-commentary");
  const wire = doc.getElementById("evidence-wire");
  if (!diary || !reflection || !wire) return;
  const layout = doc.querySelector(".entry-layout");
  const record = doc.querySelector(".entry-record");
  const analysis = doc.querySelector(".entry-analysis");
  const dock = analysis.querySelector(".conversation-dock");
  const currentEntry = Number(layout.dataset.currentEntry);
  const stacked = window.matchMedia("(max-width: 56rem)");
  const still = window.matchMedia("(prefers-reduced-motion: reduce)");

  const pairs = [];
  readQuoteLinks(doc).filter((link) => link.entry === currentEntry).forEach((link) => {
    const quotes = wrapText(doc, reflection, link.text, () => {
      const quote = doc.createElement("span");
      quote.className = "quote";
      return quote;
    });
    if (!quotes.length) return;
    const marks = wrapText(doc, diary, link.text, () => doc.createElement("mark"));
    if (!marks.length) {
      quotes.forEach((quote) => quote.replaceWith(...quote.childNodes));
      return;
    }
    quotes[0].tabIndex = 0;
    quotes[0].setAttribute("role", "button");
    pairs.push({quotes, marks});
  });
  if (!pairs.length) return;

  let active = 0;
  const [glow, line] = wire.querySelectorAll("path");
  const [startDot, endDot] = wire.querySelectorAll("circle");

  const drawWire = () => {
    // SVG elements have no `hidden` property, only the attribute.
    wire.setAttribute("hidden", "");
    if (stacked.matches) return;
    const {quotes, marks} = pairs[active];
    const origin = layout.getBoundingClientRect();
    const mark = [...marks[marks.length - 1].getClientRects()].at(-1);
    const quote = quotes[0].getClientRects()[0];
    if (!mark || !quote) return;
    const recordBox = record.getBoundingClientRect();
    const analysisBox = analysis.getBoundingClientRect();
    const quoteY = quote.top + quote.height / 2;
    const isVisible = mark.bottom > recordBox.top + 8 && mark.bottom < recordBox.bottom - 8
      && quoteY > analysisBox.top + 8 && quoteY < dock.getBoundingClientRect().top - 8;
    if (!isVisible) return;
    const from = {x: mark.right - origin.left, y: mark.bottom - origin.top + 2};
    const to = {x: reflection.getBoundingClientRect().left - origin.left - 16, y: quoteY - origin.top};
    const path = wirePath({
      fromX: from.x, fromY: from.y, toX: to.x, toY: to.y,
      columnEdge: Math.max(from.x, diary.getBoundingClientRect().right - origin.left + 4),
    });
    glow.setAttribute("d", path);
    line.setAttribute("d", path);
    startDot.setAttribute("cx", from.x);
    startDot.setAttribute("cy", from.y);
    endDot.setAttribute("cx", to.x);
    endDot.setAttribute("cy", to.y);
    wire.removeAttribute("hidden");
  };

  const animateWire = () => {
    if (wire.hasAttribute("hidden") || still.matches) return;
    const length = line.getTotalLength();
    line.animate(
      [{strokeDasharray: `${length} ${length}`, strokeDashoffset: length},
        {strokeDasharray: `${length} ${length}`, strokeDashoffset: 0}],
      {duration: 520, easing: "cubic-bezier(0.16, 1, 0.3, 1)"},
    );
  };

  const select = (index) => {
    const changed = index !== active;
    active = index;
    pairs.forEach((pair, position) => {
      [...pair.quotes, ...pair.marks].forEach((element) => {
        element.classList.toggle("is-active", position === active);
      });
    });
    drawWire();
    if (changed) animateWire();
  };
  const reveal = (element) => element.scrollIntoView({
    block: stacked.matches ? "center" : "nearest", behavior: still.matches ? "auto" : "smooth",
  });

  pairs.forEach(({quotes, marks}, index) => {
    [...quotes, ...marks].forEach((element) => element.addEventListener("pointerenter", (event) => {
      if (event.pointerType === "mouse") select(index);
    }));
    quotes.forEach((quote) => quote.addEventListener("click", () => {
      select(index);
      reveal(marks[0]);
    }));
    marks.forEach((mark) => mark.addEventListener("click", () => {
      select(index);
      reveal(quotes[0]);
    }));
    quotes[0].addEventListener("focus", () => select(index));
    quotes[0].addEventListener("keydown", (event) => {
      if (event.key !== "Enter" && event.key !== " ") return;
      event.preventDefault();
      reveal(marks[0]);
    });
  });
  [record, analysis].forEach((pane) => pane.addEventListener("scroll", drawWire, {passive: true}));
  new ResizeObserver(drawWire).observe(layout);
  doc.fonts?.ready.then(drawWire);
  select(0);
  animateWire();
}

// Left and right move through the archive unless the reader is typing, or a pane or dialog needs them.
function neighborForKey(event, doc) {
  if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return null;
  if (event.target.closest?.("input, textarea, select, dialog, [contenteditable]")) return null;
  if (event.key === "ArrowLeft") return doc.querySelector("[data-older]");
  if (event.key === "ArrowRight") return doc.querySelector("[data-newer]");
  return null;
}

function initEntryPage(doc = document) {
  bindReflectionTriggers(doc);

  const form = doc.getElementById("entry-chat-composer");
  if (form) {
    const analysis = doc.querySelector(".entry-analysis");
    bindComposer(form, (message) => {
      const turn = sendConversationTurn(form, message, () => {
        window.history.replaceState({...window.history.state, [CONVERSATION_STATE_KEY]: true}, "");
        window.location.reload();
      });
      analysis?.scrollTo?.({top: analysis.scrollHeight});
      return turn;
    });
    // The page reloads after a reply. Return to it rather than to the top of the reflection.
    if (window.history?.state?.[CONVERSATION_STATE_KEY]) {
      window.history.replaceState({...window.history.state, [CONVERSATION_STATE_KEY]: false}, "");
      [...doc.querySelectorAll(".conversation-message.is-user")].at(-1)?.scrollIntoView({block: "start"});
    }
  }

  initQuotePairs(doc);
  const menu = doc.querySelector(".perspective-menu");
  if (menu) {
    doc.addEventListener("click", (event) => { if (!menu.contains(event.target)) menu.open = false; });
    menu.addEventListener("keydown", (event) => {
      if (event.key !== "Escape") return;
      menu.open = false;
      menu.querySelector("summary").focus();
    });
  }
  doc.addEventListener?.("keydown", (event) => {
    const link = neighborForKey(event, doc);
    if (link) window.location.href = link.href;
  });
}

if (typeof document !== "undefined") {
  document.addEventListener("DOMContentLoaded", () => initEntryPage(document));
}
if (typeof module !== "undefined" && module.exports) {
  module.exports = {initEntryPage, neighborForKey, wirePath};
}
