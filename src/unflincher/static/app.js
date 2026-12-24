// src/unflincher/static/app.js — shared SSE-consumer, reused by Task 10 (chat) and Task 14 (test-run)

function getCsrfToken() {
  const match = document.cookie.match(/(?:^|; )csrf_token=([^;]+)/);
  return match ? match[1] : "";
}

document.body.addEventListener("htmx:configRequest", (event) => {
  event.detail.headers["X-CSRF-Token"] = getCsrfToken();
});

// Per the SSE spec a data payload containing newlines is serialized as MULTIPLE `data: ` lines
// inside one event frame (sse-starlette does exactly this). Collect every `data: ` line and
// rejoin them with "\n" instead of a single greedy capture, which would otherwise embed literal
// "data: " fragments into multi-line streamed text.
function parseSseFrame(frame) {
  const lines = frame.split("\n");
  const ev = (lines.find((l) => l.startsWith("event: ")) || "event: token").slice(7);
  const data = lines
    .filter((l) => l.startsWith("data: "))
    .map((l) => l.slice(6))
    .join("\n");
  return {ev, data};
}

// Carries the stable generation-safety JSON body (see routes/errors.py's
// generation_safety_http_exception) alongside the HTTP status, so the catch block in streamInto
// can render a specific, actionable notice for reasons it recognizes (currently
// "context_too_large") while falling through to the existing generic notice for everything else
// (network errors, unrecognized/non-JSON error bodies, and mid-stream `error` SSE events).
class StreamRequestError extends Error {
  constructor(status, detail) {
    super(`stream request failed: ${status}`);
    this.status = status;
    this.detail = detail;
  }
}

// The server ended an opened stream with an `error` event. Its detail has the same `{reason}` shape,
// but unlike a StreamRequestError the turn was already stored.
class GenerationFailedError extends Error {
  constructor(detail) {
    super(`generation failed: ${detail?.reason}`);
    this.detail = detail;
  }
}

// Reads FastAPI's `detail` object out of an already-parsed JSON response body if it has the
// stable `{reason: "..."}` shape this app's routes always use for generation-safety errors (see
// routes/errors.py). Returns null for anything else -- callers must treat null as "unrecognized
// failure", never guess a reason. Synchronous and reusable from both a `fetch` Response body
// (already parsed) and an htmx XHR's responseText (parsed separately, see
// parseStableErrorDetailFromText) -- ONE shape-check, not two copies that could drift.
function extractStableErrorDetail(parsedBody) {
  if (
    parsedBody
    && typeof parsedBody.detail === "object"
    && parsedBody.detail
    && typeof parsedBody.detail.reason === "string"
  ) {
    return parsedBody.detail;
  }
  return null;
}

// Reads the failed response's JSON body once and returns the stable detail, or null. Used by
// every plain `fetch()`-based caller (streamInto, entry.js's single-entry trigger, workshop.js's
// apply-all) so the exact same parsing logic backs all of them.
async function parseStableErrorDetail(res) {
  try {
    return extractStableErrorDetail(await res.json());
  } catch {
    // Not JSON (or no body) -- fall through to null.
  }
  return null;
}

// Same parse, but for htmx's XHR-based `htmx:responseError` event, whose body is already
// available synchronously as `event.detail.xhr.responseText` rather than a fetch Response to
// await .json() on.
function parseStableErrorDetailFromText(text) {
  try {
    return extractStableErrorDetail(JSON.parse(text));
  } catch {
    return null;
  }
}

// Fills the two dynamic numbers into the localized "{estimated} > {limit}" template. Plain
// string substitution, not a templating library, matching this app's dependency-free JS.
function contextTooLargeMessage(detail) {
  const template = UI_MESSAGES.contextTooLarge || "";
  return template
    .replace("{estimated}", detail.estimated_tokens)
    .replace("{limit}", detail.limit);
}

// One shared renderer for the small single-line `.notice` divs used outside streamInto's own
// (larger, two-paragraph) rendering: entry.js's single-entry commentary trigger, workshop.js's
// apply/apply-all/test-run, and the htmx retry handler below. Combines the capacity message with
// its actions into ONE string (these notices are plain text nodes, see setNotice) for
// context_too_large; a handful of OTHER Workshop typed-contract reasons (Task: Workshop) get
// their own short localized message; anything else (an unrecognized reason, or no parseable
// detail at all) falls through to `fallbackMessage`, preserving each caller's exact previous
// generic-failure text.
function stableErrorNoticeMessage(detail, fallbackMessage) {
  if (!detail) return fallbackMessage;
  if (detail.reason === "context_too_large") {
    return `${contextTooLargeMessage(detail)} ${UI_MESSAGES.contextTooLargeActions || ""}`.trim();
  }
  if (detail.reason === "unsupported_model") {
    return UI_MESSAGES.unsupportedModel || fallbackMessage;
  }
  if (detail.reason === "model_limits_unavailable") {
    return UI_MESSAGES.modelCatalogOutage || fallbackMessage;
  }
  if (detail.reason === "empty_instructions") {
    return UI_MESSAGES.emptyInstructions || fallbackMessage;
  }
  if (detail.reason === "target_busy") {
    return UI_MESSAGES.busy || fallbackMessage;
  }
  if (detail.reason === "maintenance_locked") {
    return UI_MESSAGES.maintenance || fallbackMessage;
  }
  if (detail.reason === "model_rate_limited") {
    return UI_MESSAGES.modelRateLimited || fallbackMessage;
  }
  if (detail.reason === "model_auth_failed") {
    return UI_MESSAGES.modelAuthFailed || fallbackMessage;
  }
  if (detail.reason === "reply_incomplete") {
    return UI_MESSAGES.replyIncomplete || fallbackMessage;
  }
  return fallbackMessage;
}

// Targeted htmx error handler for the ONE htmx-driven generation-adjacent action in this app:
// the failed-job-item retry button in partials/job_progress.html (hx-post .../retry). Scoped to
// elements explicitly marked `data-generation-retry` so this never fires for this app's other,
// unrelated htmx requests (job-progress polling, commentary-status polling). Renders into
// #workshop-notice, the page-level notice element already present alongside the htmx-swapped
// #regen-progress region on workshop.html.
document.body.addEventListener("htmx:responseError", (event) => {
  const elt = event.detail && event.detail.elt;
  if (!elt || typeof elt.matches !== "function" || !elt.matches("[data-generation-retry]")) return;
  const notice = document.getElementById("workshop-notice");
  if (!notice) return;
  const detail = parseStableErrorDetailFromText(event.detail.xhr ? event.detail.xhr.responseText : "");
  setNotice(notice, stableErrorNoticeMessage(detail, UI_MESSAGES.requestFailed), "failed");
});

function keepStreamVisible(targetEl, {force = false} = {}) {
  if (typeof targetEl.closest !== "function") return;
  const container = targetEl.closest("[data-stream-scroll]");
  if (!container) return;
  const distanceFromBottom = container.scrollHeight - container.scrollTop - container.clientHeight;
  if (force || distanceFromBottom <= 96) {
    container.scrollTop = container.scrollHeight;
  }
}

const GENERATION_POLL_MS = 3000;
const GENERATION_POLL_ATTEMPTS = 200;  // ten minutes

// A dropped connection does not stop a generation whose result is stored, so wait for the server to
// finish it instead of reporting a failure. Resolves to false if that cannot be established.
async function waitForGeneration(statusUrl, delayMs = GENERATION_POLL_MS) {
  for (let attempt = 0; attempt < GENERATION_POLL_ATTEMPTS; attempt += 1) {
    await new Promise((resolve) => { setTimeout(resolve, delayMs); });
    try {
      const res = await fetch(statusUrl);
      if (res.status === 204) return true;
      if (!res.ok) return false;
    } catch {
      // Still offline.
    }
  }
  return false;
}

// Reads one SSE response to its end. Resolves to whether the `done` event arrived.
async function readStream(res, targetEl, {onDone, onSession}) {
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let completed = false;
  for (;;) {
    const {value, done} = await reader.read();
    if (done) return completed;
    buffer += decoder.decode(value, {stream: true});
    let boundary;
    while ((boundary = buffer.indexOf("\n\n")) >= 0) {
      const frame = buffer.slice(0, boundary);
      buffer = buffer.slice(boundary + 2);
      const {ev, data} = parseSseFrame(frame);
      if (ev === "token") {
        targetEl.textContent += data;
        keepStreamVisible(targetEl);
      } else if (ev === "restart") {
        // The model connection dropped and the answer starts over from this text.
        targetEl.textContent = JSON.parse(data).text;
      } else if (ev === "session") {
        onSession?.(JSON.parse(data));
      } else if (ev === "error") {
        let detail = null;
        try {
          detail = JSON.parse(data);
        } catch {
          // An unexplained failure gets the generic notice.
        }
        throw new GenerationFailedError(detail);
      } else if (ev === "done") {
        // Persisted surfaces reload the page from onDone. The Workshop preview never reloads, so its
        // rendered HTML is swapped in here, while data-streaming still preserves the raw text's
        // white space and no frame shows it unformatted.
        let payload = {};
        try {
          payload = JSON.parse(data);
        } catch {
          payload = {};
        }
        if (payload.html) targetEl.innerHTML = payload.html;
        completed = true;
        onDone?.(payload);
      }
    }
  }
}

async function streamInto(url, body, targetEl, onDone, onError, {onSession, pollMs} = {}) {
  // Re-entrancy guard: the CSS-only "disable while streaming" treatment
  // (main:has([data-streaming="1"]) #trigger-btn { pointer-events: none }) only blocks MOUSE
  // clicks -- it does nothing against a keyboard Enter/Space on the still-focused button, or any
  // programmatic .click(). Without this check, a second invocation while the first is still
  // reading its response body races the first: both loops end up appending tokens to the same
  // targetEl concurrently, and this call's own `textContent = ""` below wipes whatever the first
  // stream had already written, producing corrupted, spliced-together output. Ignoring a
  // re-invocation while already streaming is the actual fix; the CSS is just a visual hint.
  if (targetEl.dataset.streaming === "1") return;
  targetEl.hidden = false;
  targetEl.style.display = "block";
  targetEl.textContent = "";
  document.querySelector?.("[data-failed-notice]")?.remove();
  targetEl.dataset.streaming = "1";
  targetEl.dataset.streamState = "running";
  keepStreamVisible(targetEl, {force: true});
  try {
    const res = await fetch(url, {
      method: "POST",
      headers: {"Content-Type": "application/json", "X-CSRF-Token": getCsrfToken()},
      body: body ? JSON.stringify(body) : undefined,
    });
    if (res.ok === false || !res.body) {
      // Read the JSON body BEFORE any SSE handling -- a failed preflight (413/503/409) never
      // opens an SSE stream at all, so this is the only chance to see the stable detail.
      const detail = res.ok === false ? await parseStableErrorDetail(res) : null;
      throw new StreamRequestError(res.status, detail);
    }
    let completed = false;
    try {
      completed = await readStream(res, targetEl, {onDone, onSession});
    } catch (error) {
      if (error instanceof GenerationFailedError) throw error;
      // Otherwise the connection broke while reading.
    }
    if (!completed) {
      const statusUrl = res.headers?.get("X-Generation-Status");
      if (!statusUrl || !(await waitForGeneration(statusUrl, pollMs))) {
        throw new Error("stream ended before the done event");
      }
      onDone?.({});
    }
    targetEl.dataset.streamState = "done";
  } catch (error) {
    // Failed HTTP, network drop, a server `error` event, or premature EOF all land here. Keep
    // whatever partial tokens already streamed in, expose the failed state for CSS/tests, append
    // an accessible localized failure notice, and hand the error to the caller.
    targetEl.dataset.streamState = "failed";
    const errorNode = document.createElement("p");
    errorNode.className = "notice notice--failed";
    if (error instanceof StreamRequestError && error.detail?.reason === "context_too_large") {
      // Plan lines 174-175: the owner must see both the estimated size and the model's limit,
      // plus actionable next steps -- a generic "interrupted" notice loses that detail.
      errorNode.textContent = contextTooLargeMessage(error.detail);
      const actionsNode = document.createElement("p");
      actionsNode.className = "notice notice--failed-actions";
      actionsNode.textContent = UI_MESSAGES.contextTooLargeActions || "";
      targetEl.append(errorNode, actionsNode);
    } else {
      // Any OTHER stable typed-contract reason (Workshop's unsupported model / catalog outage /
      // empty instructions) gets its own short localized message via the SAME shared renderer
      // used by the plain-fetch callers below; anything unrecognized (or a network error) keeps
      // the existing generic "stream interrupted" text.
      const fallback = UI_MESSAGES.streamInterrupted || UI_MESSAGES.requestFailed || "";
      errorNode.textContent = stableErrorNoticeMessage(error.detail, fallback);
      targetEl.append(errorNode);
    }
    onError?.(error);
  } finally {
    // Always clear the re-entrancy flag, success or failure, so the surface can be retried.
    delete targetEl.dataset.streaming;
  }
}

// New-entry draft autosave (see docs/superpowers/specs/2026-07-10-diary-new-entry-draft-autosave-
// design.md). Pure functions taking a `storage` argument (rather than touching window.localStorage
// directly) so they're unit-testable from Node with a plain in-memory fake, matching parseSseFrame's
// testing pattern above. There is only ever one "in-progress new entry" at a time (a single,
// unparameterized /new route), so one fixed key is sufficient -- no per-session namespacing needed.
const DRAFT_KEY = "diary-new-entry-draft";
// Carries the reason a reflection could not start from the writing page to the entry page.
const REFLECTION_ERROR_KEY = "unflincher-reflection-error";

function saveDraft(storage, draft) {
  storage.setItem(DRAFT_KEY, JSON.stringify(draft));
}

// Returns null if there's no stored draft, the stored JSON is malformed, or every field is
// empty (an all-empty draft is indistinguishable from "no draft" and must not override the
// date field's own "today" default with a blank).
function loadDraft(storage) {
  const raw = storage.getItem(DRAFT_KEY);
  if (!raw) return null;
  let draft;
  try {
    draft = JSON.parse(raw);
  } catch {
    return null;
  }
  if (!draft.date && !draft.title && !draft.content) return null;
  return draft;
}

function clearDraft(storage) {
  storage.removeItem(DRAFT_KEY);
}

// Shared editorial UI primitives (Task 3). UI_MESSAGES replaces Task 2's temporary window.I18N
// shim: it is read once from the base document's #ui-messages JSON at load. readUiMessages is
// exported too so callers/tests can re-read from an explicit document.
function readUiMessages(doc = document) {
  if (!doc || typeof doc.getElementById !== "function") return {};
  const node = doc.getElementById("ui-messages");
  if (!node) return {};
  try {
    return JSON.parse(node.textContent || "{}");
  } catch {
    return {};
  }
}

const UI_MESSAGES = typeof document === "undefined" ? {} : readUiMessages(document);

// Expose UI_MESSAGES to page-specific modules (entry.js) that read localized notices from a
// browser global. Guarded so Node-based unit tests (where `window` is undefined) stay unaffected.
if (typeof window !== "undefined") {
  window.UI_MESSAGES = UI_MESSAGES;
}

// Titles and analysis arrive with motion, except right after a reply, when the page reloads to show
// the stored turn, and for readers who asked for less motion. Runs before the first paint.
const QUIET_KEY = "unflincher-quiet";

function initMotion() {
  let isQuiet = false;
  try {
    isQuiet = window.sessionStorage.getItem(QUIET_KEY) !== null;
    window.sessionStorage.removeItem(QUIET_KEY);
  } catch {
    // Storage is blocked. The page arrives with motion.
  }
  if (isQuiet || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  document.documentElement.classList.add("has-motion");
}

if (typeof window !== "undefined" && typeof document !== "undefined" && document.documentElement && window.matchMedia) {
  initMotion();
}

function setNotice(element, message, tone = "info") {
  element.textContent = message;
  element.dataset.tone = tone;
  element.hidden = false;
}

function clearNotice(element) {
  element.textContent = "";
  delete element.dataset.tone;
  element.hidden = true;
}

// Enter submits, Shift+Enter inserts a newline, and an IME composition keystroke never submits.
// Safari ends the composition before it reports the Enter that accepted a candidate, so there
// isComposing is already false and only the legacy key code 229 identifies the keystroke.
function shouldSubmitComposer(event) {
  return event.key === "Enter" && !event.shiftKey && !event.isComposing && event.keyCode !== 229;
}

function padTwo(value) {
  return String(value).padStart(2, "0");
}

function localDateString(date) {
  return `${date.getFullYear()}-${padTwo(date.getMonth() + 1)}-${padTwo(date.getDate())}`;
}

function localTimeString(date) {
  return `${padTwo(date.getHours())}:${padTwo(date.getMinutes())}`;
}

// The server stores and renders record times in UTC and cannot know the reader's time zone.
// Entry dates are the owner's own calendar dates and must never carry data-local.
function localizeTimes(root = document) {
  root.querySelectorAll("time[data-local]").forEach((element) => {
    const date = new Date(element.dateTime);
    if (Number.isNaN(date.getTime())) return;
    const parts = {
      date: localDateString(date),
      time: localTimeString(date),
      datetime: `${localDateString(date)} ${localTimeString(date)}`,
    };
    element.textContent = parts[element.dataset.local] || element.textContent;
  });
}

// An entry date is a calendar date, so it is read as local midnight and never shifted by a time zone.
function localizeEntryDates(root = document) {
  const format = new Intl.DateTimeFormat(document.documentElement.lang || undefined, {
    year: "numeric", month: "long", day: "numeric", weekday: "short",
  });
  root.querySelectorAll("time[data-entry-date]").forEach((element) => {
    const [year, month, day] = element.dateTime.slice(0, 10).split("-").map(Number);
    if (year && month && day) element.textContent = format.format(new Date(year, month - 1, day));
  });
}

// The finder link opens as a dialog. `data-finder-open` may carry a query to start from.
function initFinder(doc = document) {
  const finder = doc.getElementById("finder");
  const input = doc.getElementById("finder-input");
  if (!finder?.showModal || !input) return;
  const open = (query = "") => {
    input.value = query;
    if (!finder.open) finder.showModal();
    input.focus();
    window.htmx?.trigger(input, "finder-open");
  };
  doc.addEventListener("click", (event) => {
    const link = event.target.closest?.("[data-finder-open]");
    if (!link || event.ctrlKey || event.metaKey || event.shiftKey) return;
    event.preventDefault();
    open(link.dataset.finderOpen);
  });
  // Browsers use the first Escape to empty a search field. Here it closes the dialog.
  input.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || event.isComposing) return;
    event.preventDefault();
    finder.close();
  });
  doc.addEventListener("keydown", (event) => {
    if (!(event.ctrlKey || event.metaKey) || event.key.toLowerCase() !== "k") return;
    if (doc.querySelector("dialog[open]:not(#finder)")) return;
    event.preventDefault();
    open(finder.open ? input.value : "");
  });
}

// Close buttons may arrive with fetched content, so one listener serves every dialog.
function initDialogs(doc = document) {
  doc.addEventListener("click", (event) => {
    const dialog = event.target.closest?.("dialog[open]");
    if (dialog && (event.target === dialog || event.target.closest("[data-dialog-close]"))) dialog.close();
  });
}

if (typeof document !== "undefined" && typeof document.addEventListener === "function") {
  document.addEventListener("DOMContentLoaded", () => {
    localizeTimes(document);
    localizeEntryDates(document);
    initFinder(document);
    initDialogs(document);
  });
}

// Wires an auto-growing chat composer: the textarea grows to a 192px cap, Enter submits via the
// form, and the single-flight `data-busy` guard blocks a duplicate turn while onSubmit is pending.
function bindComposer(form, onSubmit) {
  const input = form.querySelector("textarea");
  const submit = form.querySelector('button[type="submit"]');
  const resize = () => {
    input.style.height = "auto";
    input.style.height = `${Math.min(input.scrollHeight, 192)}px`;
  };
  input.addEventListener("input", resize);
  input.addEventListener("keydown", (event) => {
    if (!shouldSubmitComposer(event)) return;
    event.preventDefault();
    form.requestSubmit();
  });
  if (input.value) resize();
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (form.dataset.busy === "1") return;
    const message = input.value.trim();
    if (!message) return;
    form.dataset.busy = "1";
    submit.disabled = true;
    try {
      await onSubmit(message);
    } finally {
      delete form.dataset.busy;
      submit.disabled = false;
    }
  });
}

// Mirrors the server-rendered article in entry_detail.html and chat_session.html. The page reloads
// after a completed reply, which replaces this with the stored turn.
function createUserTurn(message, doc = document) {
  const article = doc.createElement("article");
  article.className = "conversation-message is-user";
  const stamp = doc.createElement("div");
  stamp.className = "message-stamp";
  const author = doc.createElement("span");
  author.textContent = UI_MESSAGES.me || "";
  const time = doc.createElement("time");
  const now = new Date();
  time.dateTime = now.toISOString();
  time.textContent = localTimeString(now);
  stamp.append(author, time);
  const copy = doc.createElement("div");
  copy.className = "message-copy";
  copy.textContent = message;
  article.append(stamp, copy);
  return article;
}

// Sends one Conversation turn for either composer. The message moves into the thread at once. If
// the reply fails it returns to the composer, unless something new was typed there meanwhile, and
// sending the same text again continues the turn the server already stored.
async function sendConversationTurn(form, message, onDone) {
  const input = form.querySelector("textarea");
  const thread = document.getElementById("chat-thread");
  const target = document.getElementById(form.dataset.streamTarget);
  const setDraft = (value) => {
    input.value = value;
    input.dispatchEvent(new Event("input"));
  };

  const failed = thread.querySelector("[data-failed-turn]");
  if (failed) {
    if (failed.dataset.failedTurn === message) failed.remove();
    else delete failed.dataset.failedTurn;
  }
  const turn = createUserTurn(message);
  thread.insertBefore(turn, target.parentNode === thread ? target : null);
  setDraft("");

  const finish = (payload) => {
    try {
      window.sessionStorage?.setItem(QUIET_KEY, "1");
    } catch {
      // Storage is blocked. The page arrives with motion again.
    }
    onDone(payload);
  };
  await streamInto(form.dataset.endpoint, {message}, target, finish, (error) => {
    // An HTTP refusal happens before the server stores anything.
    if (error instanceof StreamRequestError) turn.remove();
    else turn.dataset.failedTurn = message;
    if (!input.value) setDraft(message);
  }, {
    onSession: ({session_id: sessionId}) => {
      form.dataset.endpoint = `/chat/${sessionId}/message`;
      window.history.replaceState(window.history.state, "", `/chat/${sessionId}`);
    },
  });
}

// Exposed for Node-based unit testing; harmless in the browser where `module` is undefined.
if (typeof module !== "undefined" && module.exports) {
  module.exports = {
    REFLECTION_ERROR_KEY,
    parseSseFrame,
    keepStreamVisible,
    streamInto,
    StreamRequestError,
    waitForGeneration,
    extractStableErrorDetail,
    parseStableErrorDetail,
    parseStableErrorDetailFromText,
    contextTooLargeMessage,
    stableErrorNoticeMessage,
    saveDraft,
    loadDraft,
    clearDraft,
    DRAFT_KEY,
    readUiMessages,
    setNotice,
    clearNotice,
    shouldSubmitComposer,
    localDateString,
    localTimeString,
    localizeTimes,
    localizeEntryDates,
    bindComposer,
    sendConversationTurn,
  };
}
