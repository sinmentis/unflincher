// src/unflincher/static/js/entry.js -- entry-detail interactions. Loaded only by entry_detail.html
// via {% block scripts %}, after app.js, evidence.js, and threads.js.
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

// Quotations from this entry: marks both sides, then threads.js draws the lines.
function initQuotePairs(doc) {
  const diary = doc.getElementById("diary-text");
  const reflection = doc.getElementById("ai-commentary");
  if (!diary || !reflection || !doc.getElementById("evidence-wire")) return;
  const layout = doc.querySelector(".entry-layout");
  const currentEntry = Number(layout.dataset.currentEntry);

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
  connectQuotes(layout, pairs);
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
  module.exports = {initEntryPage, neighborForKey};
}
