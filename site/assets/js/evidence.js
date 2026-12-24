// src/unflincher/static/js/evidence.js -- ties quotations to the journal text they came from.
// Loaded by the entry, report, and conversation pages. The server decides which quotations are real
// (see quotes.py); this file only marks them up. Without it every page still reads normally.
// tools/build_demo_css.py copies it for the public demo, which marks up its own quotations.

function readQuoteLinks(doc) {
  try {
    return JSON.parse(doc.getElementById("quote-links")?.textContent || "[]");
  } catch {
    return [];
  }
}

// Splits [start, end) of a container's text into one slice per text node, so a passage that crosses
// <em> or <br> can still be marked. `lengths` are the text nodes' lengths in document order.
function textSlices(lengths, start, end) {
  const slices = [];
  let offset = 0;
  lengths.forEach((length, node) => {
    const from = Math.max(start - offset, 0);
    const to = Math.min(end - offset, length);
    if (from < to) slices.push({node, from, to});
    offset += length;
  });
  return slices;
}

// Wraps the first occurrence of `text` in elements from `createElement` and returns them.
function wrapText(doc, container, text, createElement) {
  const nodes = [];
  const walker = doc.createTreeWalker(container, NodeFilter.SHOW_TEXT);
  while (walker.nextNode()) nodes.push(walker.currentNode);
  const start = nodes.map((node) => node.data).join("").indexOf(text);
  if (start < 0) return [];
  return textSlices(nodes.map((node) => node.length), start, start + text.length).map((slice) => {
    const range = doc.createRange();
    range.setStart(nodes[slice.node], slice.from);
    range.setEnd(nodes[slice.node], slice.to);
    const element = createElement();
    range.surroundContents(element);
    return element;
  });
}

// Quotations from other entries become links.
function linkOtherEntries(doc, containers, links, currentEntry = null) {
  links.filter((link) => link.entry !== currentEntry).forEach((link, linkIndex) => {
    containers.forEach((container, containerIndex) => {
      const pieces = wrapText(doc, container, link.text, () => {
        const anchor = doc.createElement("a");
        anchor.className = "quote-link";
        anchor.href = `/entry/${link.entry}`;
        anchor.dataset.peek = link.entry;
        anchor.dataset.peekText = link.text;
        anchor.dataset.pair = `other-${containerIndex}-${linkIndex}`;
        return anchor;
      });
      if (!pieces.length) return;
      const date = doc.createElement("time");
      date.dateTime = link.date.replace(".", "-");
      date.textContent = link.date;
      pieces[pieces.length - 1].append(date);
    });
  });
}

// Quotations from the open entry: marks both sides with the same pair, which scene.js ties together.
function pairOwnQuotes(doc, containers, links, currentEntry) {
  const diary = doc.getElementById("diary-text");
  if (!diary) return;
  links.filter((link) => link.entry === currentEntry).forEach((link, index) => {
    const pair = `own-${index}`;
    const tag = (element) => { element.dataset.pair = pair; return element; };
    const quotes = containers.flatMap((container) => wrapText(doc, container, link.text, () => {
      const quote = tag(doc.createElement("span"));
      quote.className = "quote";
      return quote;
    }));
    if (!quotes.length) return;
    if (!wrapText(doc, diary, link.text, () => tag(doc.createElement("mark"))).length) {
      quotes.forEach((quote) => quote.replaceWith(...quote.childNodes));
      return;
    }
    quotes[0].tabIndex = 0;
    quotes[0].setAttribute("role", "button");
  });
}

async function openPeek(doc, link) {
  const dialog = doc.getElementById("peek");
  const response = await fetch(`/entry/${link.dataset.peek}/peek`);
  if (!response.ok) throw new Error(`peek failed: ${response.status}`);
  dialog.innerHTML = await response.text();
  localizeEntryDates(dialog);
  const text = link.dataset.peekText;
  const marks = text
    ? wrapText(doc, dialog.querySelector("[data-peek-body]"), text, () => {
      const mark = doc.createElement("mark");
      mark.className = "is-active";
      return mark;
    })
    : [];
  dialog.showModal();
  marks[0]?.scrollIntoView({block: "nearest"});
}

function initEvidence(doc = document) {
  const links = readQuoteLinks(doc);
  const replies = [...doc.querySelectorAll(".conversation-message.is-assistant .message-copy")];
  const reflection = doc.getElementById("ai-commentary");
  const currentEntry = Number(doc.querySelector("[data-current-entry]")?.dataset.currentEntry) || null;
  const readings = reflection ? [reflection, ...replies] : replies;
  pairOwnQuotes(doc, readings, links, currentEntry);
  linkOtherEntries(doc, readings, links, currentEntry);

  doc.addEventListener("click", (event) => {
    const link = event.target.closest?.("[data-peek]");
    if (!link || event.defaultPrevented || event.ctrlKey || event.metaKey || event.shiftKey) return;
    event.preventDefault();
    // An SVG link's href is an object, so read the attribute.
    openPeek(doc, link).catch(() => { window.location.href = link.getAttribute("href"); });
  });
}

if (typeof document !== "undefined" && document.getElementById?.("quote-links")) {
  document.addEventListener("DOMContentLoaded", () => initEvidence(document));
}
if (typeof module !== "undefined" && module.exports) {
  module.exports = {textSlices, readQuoteLinks};
}
