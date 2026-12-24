// src/unflincher/static/js/evidence.js -- ties quotations to the journal text they came from.
// Loaded by the entry, report, and conversation pages. The server decides which quotations are real
// (see quotes.py); this file only marks them up. Without it every page still reads normally.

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

// Quotations from other entries become links. The entry page passes its own id as `currentEntry`
// and handles that entry's quotations itself.
function linkOtherEntries(doc, containers, links, currentEntry = null) {
  links.filter((link) => link.entry !== currentEntry).forEach((link) => {
    containers.forEach((container) => {
      const pieces = wrapText(doc, container, link.text, () => {
        const anchor = doc.createElement("a");
        anchor.className = "quote-link";
        anchor.href = `/entry/${link.entry}`;
        anchor.dataset.peek = link.entry;
        anchor.dataset.peekText = link.text;
        anchor.dataset.day = link.day;
        return anchor;
      });
      if (!pieces.length) return;
      const date = doc.createElement("time");
      date.dateTime = link.day;
      date.textContent = link.date;
      pieces[pieces.length - 1].append(date);
    });
  });
}

async function openPeek(doc, entry, text) {
  const dialog = doc.getElementById("peek");
  const response = await fetch(`/entry/${entry}/peek`);
  if (!response.ok) throw new Error(`peek failed: ${response.status}`);
  dialog.innerHTML = await response.text();
  localizeEntryDates(dialog);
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

// In a conversation the quoted passage also stands beside the reply. Pointing at one lights the other.
function pairPassages(doc) {
  doc.querySelectorAll(".conversation-message.has-evidence").forEach((message) => {
    const links = [...message.querySelectorAll("[data-peek-text]")];
    links.forEach((link) => {
      const same = links.filter((other) => other.dataset.peekText === link.dataset.peekText);
      const light = (on) => () => same.forEach((other) => other.classList.toggle("is-lit", on));
      ["pointerenter", "focus"].forEach((name) => link.addEventListener(name, light(true)));
      ["pointerleave", "blur"].forEach((name) => link.addEventListener(name, light(false)));
    });
  });
}

function initEvidence(doc = document) {
  const links = readQuoteLinks(doc);
  const replies = [...doc.querySelectorAll(".conversation-message.is-assistant .message-copy")];
  const reflection = doc.getElementById("ai-commentary");
  const currentEntry = Number(doc.querySelector("[data-current-entry]")?.dataset.currentEntry) || null;
  linkOtherEntries(doc, reflection ? [reflection, ...replies] : replies, links, currentEntry);
  pairPassages(doc);

  doc.addEventListener("click", (event) => {
    const link = event.target.closest?.("[data-peek]");
    if (!link || event.ctrlKey || event.metaKey || event.shiftKey) return;
    event.preventDefault();
    // An SVG link's href is an object, so read the attribute.
    openPeek(doc, link.dataset.peek, link.dataset.peekText).catch(() => { window.location.href = link.getAttribute("href"); });
  });
}

if (typeof document !== "undefined") {
  document.addEventListener("DOMContentLoaded", () => initEvidence(document));
}
if (typeof module !== "undefined" && module.exports) {
  module.exports = {textSlices, readQuoteLinks};
}
