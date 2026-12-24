// The writer's own clock with its UTC offset, e.g. 2026-07-11T09:30:00+12:00. toISOString() would
// convert to UTC, and the archive orders entries written on one day by this local time.
function localIsoTimestamp(date) {
  const pad = (value) => String(value).padStart(2, "0");
  const offset = -date.getTimezoneOffset();
  const sign = offset < 0 ? "-" : "+";
  const day = `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
  const time = `${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`;
  return `${day}T${time}${sign}${pad(Math.floor(Math.abs(offset) / 60))}:${pad(Math.abs(offset) % 60)}`;
}

function computeWordCount(text) {
  const cjkPattern = /[\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}\p{Script=Hangul}]/gu;
  const cjkCharacters = text.match(cjkPattern) || [];
  const nonCjkText = text.replace(cjkPattern, " ");
  const words = nonCjkText.match(/[\p{L}\p{N}]+(?:['’-][\p{L}\p{N}]+)*/gu) || [];
  return cjkCharacters.length + words.length;
}

// The entry is already saved. If its reflection cannot start, the entry page says why and offers it
// again (see entry.js).
async function requestReflection(entryId) {
  let message = window.UI_MESSAGES.requestFailed;
  try {
    const response = await fetch(`/entry/${entryId}/commentary`, {
      method: "POST", headers: {"X-CSRF-Token": getCsrfToken()},
    });
    if (response.ok) return;
    message = stableErrorNoticeMessage(await parseStableErrorDetail(response), message);
  } catch {
    // Keeps the general message.
  }
  try {
    sessionStorage.setItem(REFLECTION_ERROR_KEY, message);
  } catch {
    // Storage is blocked. The entry page still offers the reflection.
  }
}

function initNewEntryPage(doc = document, storage = window.localStorage) {
  const form = doc.getElementById("new-entry-form");
  if (!form) return;
  const dateInput = doc.getElementById("new-date");
  const titleInput = doc.getElementById("new-title");
  const contentInput = doc.getElementById("new-content");
  const draftStatus = doc.getElementById("draft-status");
  const dateError = doc.getElementById("new-date-error");
  const notice = doc.getElementById("new-entry-notice");
  const submitButtons = [...form.querySelectorAll('button[type="submit"]')];
  const dayOfWeekEl = doc.getElementById("entry-day-of-week");
  const wordCountEl = doc.getElementById("entry-word-count");
  const today = localDateString(new Date());
  dateInput.value = today;
  dateInput.max = today;

  // Day-of-week reflects whatever date is picked (not always "today"), same as the native
  // date input itself -- entirely client-side, no i18n key needed (Intl already localizes it).
  const updateDayOfWeek = () => {
    if (!dayOfWeekEl) return;
    const value = dateInput.value;
    if (!value) {
      dayOfWeekEl.textContent = "";
      return;
    }
    const [year, month, day] = value.split("-").map(Number);
    try {
      const weekday = new Intl.DateTimeFormat(doc.documentElement.lang || undefined, {weekday: "long"})
        .format(new Date(year, month - 1, day));
      dayOfWeekEl.textContent = weekday;
    } catch {
      dayOfWeekEl.textContent = "";
    }
  };
  const updateWordCount = () => {
    if (!wordCountEl) return;
    const template = form.dataset.wordCountLabel || "";
    contentInput.style.height = "auto";
    contentInput.style.height = `${contentInput.scrollHeight}px`;
    wordCountEl.textContent = template.replace("{count}", String(computeWordCount(contentInput.value)));
  };
  updateDayOfWeek();
  updateWordCount();
  dateInput.addEventListener("input", updateDayOfWeek);
  contentInput.addEventListener("input", updateWordCount);

  const draft = loadDraft(storage);
  if (draft) {
    if (draft.date) dateInput.value = draft.date;
    titleInput.value = draft.title || "";
    contentInput.value = draft.content || "";
    draftStatus.textContent = form.dataset.draftSaved;
    updateDayOfWeek();
    updateWordCount();
  }

  // With a keyboard at hand the page is ready to write. On a phone this would raise the keyboard.
  if (window.matchMedia?.("(pointer: fine)").matches) contentInput.focus({preventScroll: true});

  let saveTimer = null;
  const flushDraft = () => {
    if (saveTimer === null) return;
    window.clearTimeout(saveTimer);
    saveTimer = null;
    saveDraft(storage, {
      date: dateInput.value,
      title: titleInput.value,
      content: contentInput.value,
    });
    draftStatus.textContent = form.dataset.draftSaved;
  };
  const scheduleSave = () => {
    draftStatus.textContent = form.dataset.draftSaving;
    window.clearTimeout(saveTimer);
    saveTimer = window.setTimeout(flushDraft, 500);
  };
  window.addEventListener("pagehide", flushDraft);
  [dateInput, titleInput, contentInput].forEach((field) => field.addEventListener("input", scheduleSave));

  // Going back to a page the browser kept in memory would show the saved text in a locked form.
  window.addEventListener("pageshow", (event) => {
    if (event.persisted && form.dataset.busy === "1") window.location.reload();
  });

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (form.dataset.busy === "1") return;
    clearNotice(notice);
    dateError.hidden = true;
    if (!contentInput.value.trim()) {
      setNotice(notice, form.dataset.contentRequired, "failed");
      contentInput.focus();
      return;
    }
    form.dataset.busy = "1";
    submitButtons.forEach((button) => { button.disabled = true; });
    let saved = false;
    try {
      const response = await fetch("/new", {
        method: "POST",
        headers: {"Content-Type": "application/json", "X-CSRF-Token": getCsrfToken()},
        body: JSON.stringify({
          title: titleInput.value,
          content: contentInput.value,
          entry_date: dateInput.value,
          written_at: localIsoTimestamp(new Date()),
        }),
      });
      if (!response.ok) {
        const message = response.status === 400 ? form.dataset.saveFailed : form.dataset.requestFailed;
        if (response.status === 400) {
          dateError.textContent = message;
          dateError.hidden = false;
          dateInput.focus();
        }
        setNotice(notice, message, "failed");
        return;
      }
      // Stored from here on. The form stays locked while the browser navigates, because a second
      // submission would store the entry twice.
      saved = true;
      const {entry_id: entryId} = await response.json();
      window.clearTimeout(saveTimer);
      saveTimer = null;
      clearDraft(storage);
      if (event.submitter?.dataset.reflect !== undefined) {
        await requestReflection(entryId);
      }
      window.location.href = `/entry/${entryId}`;
    } catch {
      setNotice(notice, form.dataset.requestFailed, "failed");
    } finally {
      if (!saved) {
        delete form.dataset.busy;
        submitButtons.forEach((button) => { button.disabled = false; });
      }
    }
  });
}
if (typeof document !== "undefined") {
  document.addEventListener("DOMContentLoaded", () => initNewEntryPage(document));
}
if (typeof module !== "undefined" && module.exports) {
  module.exports = {localIsoTimestamp, computeWordCount, initNewEntryPage};
}
