"""Browser behaviour of sending a Conversation turn, showing times, and writing an entry, run against
the real modules in Node with a minimal DOM."""
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parent.parent / "src" / "unflincher" / "static"
pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node runtime not available")


def _run(source: str, *paths: Path, timezone: str = "UTC"):
    out = subprocess.run(
        ["node", "-e", source, *map(str, paths)],
        capture_output=True, text=True, env={**os.environ, "TZ": timezone},
    )
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


_TURN_HARNESS = """
class Node {
  constructor(tag) { this.tag = tag; this.children = []; this.dataset = {}; this.style = {}; this.own = ''; }
  get textContent() { return this.own + this.children.map((c) => c.textContent).join(''); }
  set textContent(value) { this.own = value; this.children = []; }
  append(...nodes) { nodes.forEach((n) => this.insertBefore(n, null)); }
  insertBefore(node, before) {
    node.parentNode = this;
    const at = before ? this.children.indexOf(before) : this.children.length;
    this.children.splice(at, 0, node);
  }
  remove() { this.parentNode.children = this.parentNode.children.filter((n) => n !== this); }
  querySelector() { return this.children.find((n) => 'failedTurn' in n.dataset) || null; }
}
const thread = new Node('div');
const stream = new Node('div');
thread.append(stream);
const ui = {textContent: JSON.stringify({me: 'Me', busy: 'Busy', streamInterrupted: 'Interrupted', modelRateLimited: 'Limited'})};
globalThis.document = {
  body: {addEventListener() {}}, cookie: '',
  createElement: (tag) => new Node(tag),
  getElementById: (id) => ({'chat-thread': thread, 'chat-stream': stream, 'ui-messages': ui})[id],
};
const urls = [];
globalThis.window = {history: {state: null, replaceState(state, title, url) { urls.push(url); }}};
const input = {value: '', dispatchEvent() {}};
const form = {
  dataset: {endpoint: '/chat/message', streamTarget: 'chat-stream'},
  querySelector: () => input,
};
const sse = (text) => ({ok: true, status: 200, body: new Response(text).body});
const turns = () => thread.children.filter((n) => n !== stream).map((n) => n.children[1].textContent);
const requested = [];
let respond;
globalThis.fetch = async (url) => { requested.push(url); return respond(); };
const {sendConversationTurn} = require(process.argv[1]);
"""


def test_a_sent_message_moves_from_the_composer_into_the_thread_before_the_reply():
    result = _run(_TURN_HARNESS + r"""
      let during;
      respond = () => {
        during = {turns: turns(), draft: input.value, streamIsLast: thread.children.at(-1) === stream};
        return sse('event: done\ndata: {}\n\n');
      };
      input.value = 'hello';
      let done = 0;
      sendConversationTurn(form, 'hello', () => { done += 1; }).then(() => {
        process.stdout.write(JSON.stringify({during, done, turns: turns(), draft: input.value}));
      });
    """, STATIC / "app.js")
    assert result == {
        "during": {"turns": ["hello"], "draft": "", "streamIsLast": True},
        "done": 1, "turns": ["hello"], "draft": "",
    }


def test_retrying_a_failed_first_message_continues_the_same_conversation():
    result = _run(_TURN_HARNESS + r"""
      (async () => {
        respond = () => sse('event: session\ndata: {"session_id": 7}\n\nevent: error\ndata: {}\n\n');
        await sendConversationTurn(form, 'hello', () => {});
        const afterFailure = {draft: input.value, turns: turns(), notice: stream.textContent};
        respond = () => sse('event: done\ndata: {}\n\n');
        await sendConversationTurn(form, 'hello', () => {});
        process.stdout.write(JSON.stringify({afterFailure, requested, urls, turns: turns()}));
      })();
    """, STATIC / "app.js")
    assert result["afterFailure"] == {
        "draft": "hello", "turns": ["hello"], "notice": "Interrupted",
    }
    assert result["requested"] == ["/chat/message", "/chat/7/message"]
    assert result["urls"] == ["/chat/7"]
    assert result["turns"] == ["hello"]


def test_a_refused_message_returns_to_the_composer_with_the_reason():
    result = _run(_TURN_HARNESS + r"""
      respond = () => ({ok: false, status: 409, json: async () => ({detail: {reason: 'target_busy'}})});
      sendConversationTurn(form, 'hello', () => {}).then(() => {
        process.stdout.write(JSON.stringify({draft: input.value, turns: turns(), notice: stream.textContent}));
      });
    """, STATIC / "app.js")
    assert result == {"draft": "hello", "turns": [], "notice": "Busy"}


def test_a_failure_never_overwrites_what_was_typed_while_waiting():
    result = _run(_TURN_HARNESS + r"""
      respond = () => { input.value = 'next thought'; return {ok: false, status: 500, json: async () => null}; };
      sendConversationTurn(form, 'hello', () => {}).then(() => {
        process.stdout.write(JSON.stringify(input.value));
      });
    """, STATIC / "app.js")
    assert result == "next thought"


def test_a_reply_that_starts_over_replaces_the_streamed_text():
    result = _run(_TURN_HARNESS + r"""
      respond = () => sse('event: token\ndata: par\n\nevent: restart\ndata: {"text": "kept "}\n\n'
        + 'event: token\ndata: answer\n\nevent: done\ndata: {}\n\n');
      sendConversationTurn(form, 'hello', () => {}).then(() => {
        process.stdout.write(JSON.stringify(stream.textContent));
      });
    """, STATIC / "app.js")
    assert result == "kept answer"


def test_a_failed_generation_gives_its_reason_and_keeps_the_stored_turn():
    result = _run(_TURN_HARNESS + r"""
      respond = () => sse('event: error\ndata: {"reason": "model_rate_limited"}\n\n');
      sendConversationTurn(form, 'hello', () => {}).then(() => {
        process.stdout.write(JSON.stringify({draft: input.value, turns: turns(), notice: stream.textContent}));
      });
    """, STATIC / "app.js")
    assert result == {"draft": "hello", "turns": ["hello"], "notice": "Limited"}


def test_a_dropped_connection_waits_for_the_server_to_finish():
    result = _run(_TURN_HARNESS + r"""
      const {streamInto} = require(process.argv[1]);
      const answers = [
        () => ({...sse('event: token\ndata: par\n\n'), headers: new Headers({'X-Generation-Status': '/s'})}),
        () => { throw new TypeError('offline'); },
        () => ({ok: true, status: 200}),
        () => ({ok: true, status: 204}),
      ];
      respond = () => answers.shift()();
      let done = 0; let failed = 0;
      streamInto('/x', null, stream, () => { done += 1; }, () => { failed += 1; }, {pollMs: 1}).then(() => {
        process.stdout.write(JSON.stringify({done, failed, requested, state: stream.dataset.streamState}));
      });
    """, STATIC / "app.js")
    assert result == {"done": 1, "failed": 0, "requested": ["/x", "/s", "/s", "/s"], "state": "done"}


def test_a_dropped_preview_is_a_failure():
    result = _run(_TURN_HARNESS + r"""
      const {streamInto} = require(process.argv[1]);
      respond = () => sse('event: token\ndata: par\n\n');
      streamInto('/x', null, stream, () => {}).then(() => {
        process.stdout.write(JSON.stringify(stream.textContent));
      });
    """, STATIC / "app.js")
    assert result == "parInterrupted"


def test_enter_that_accepts_an_input_method_candidate_never_sends():
    result = _run("""
      globalThis.document = {body: {addEventListener() {}}, cookie: ''};
      const {shouldSubmitComposer: f} = require(process.argv[1]);
      const enter = {key: 'Enter', shiftKey: false, isComposing: false, keyCode: 13};
      process.stdout.write(JSON.stringify([
        f(enter), f({...enter, isComposing: true}), f({...enter, keyCode: 229}),
      ]));
    """, STATIC / "app.js")
    assert result == [True, False, False]


def test_record_times_are_shown_on_the_readers_clock():
    result = _run("""
      globalThis.document = {body: {addEventListener() {}}, cookie: ''};
      const {localizeTimes} = require(process.argv[1]);
      const at = '2026-07-10T21:30:00Z';
      const nodes = ['time', 'date', 'datetime'].map((kind) => ({dateTime: at, dataset: {local: kind}, textContent: ''}));
      nodes.push({dateTime: 'nonsense', dataset: {local: 'time'}, textContent: 'kept'});
      localizeTimes({querySelectorAll: () => nodes});
      process.stdout.write(JSON.stringify(nodes.map((n) => n.textContent)));
    """, STATIC / "app.js", timezone="Pacific/Auckland")
    assert result == ["09:30", "2026-07-11", "2026-07-11 09:30", "kept"]


@pytest.mark.parametrize(("timezone", "expected"), [
    ("Pacific/Auckland", "2026-07-11T09:30:00+12:00"),
    ("America/St_Johns", "2026-07-10T19:00:00-02:30"),
    ("UTC", "2026-07-10T21:30:00+00:00"),
])
def test_entries_carry_the_writers_clock_and_offset(timezone, expected):
    result = _run("""
      const {localIsoTimestamp} = require(process.argv[1]);
      process.stdout.write(JSON.stringify(localIsoTimestamp(new Date('2026-07-10T21:30:00Z'))));
    """, STATIC / "js" / "new-entry.js", timezone=timezone)
    assert result == expected


_WRITE_HARNESS = """
Object.assign(globalThis, {
  document: {body: {addEventListener() {}}, addEventListener() {}, cookie: ''},
  Intl, notices: [], stored: {}, posts: [], windowHandlers: {},
});
Object.assign(globalThis, require(process.argv[1]));
globalThis.setNotice = (element, message) => notices.push(message);
globalThis.clearNotice = () => {};
globalThis.getCsrfToken = () => '';
globalThis.window = {
  setTimeout: () => 1, clearTimeout() {}, location: {href: ''},
  addEventListener: (type, handler) => { windowHandlers[type] = handler; },
};
const elements = {};
const element = (id) => elements[id] ??= {
  value: '', textContent: '', dataset: {contentRequired: 'Required', requestFailed: 'Failed'},
  handlers: {}, style: {}, focus() {}, querySelectorAll: () => [], addEventListener(type, handler) { this.handlers[type] = handler; },
};
const doc = {getElementById: element, documentElement: {lang: 'en'}};
const storage = {
  getItem: (key) => stored[key] ?? null, removeItem: (key) => { delete stored[key]; },
  setItem: (key, value) => { stored[key] = value; },
};
globalThis.fetch = async (url, options) => {
  posts.push(JSON.parse(options.body));
  return {ok: true, json: async () => ({entry_id: 3})};
};
require(process.argv[2]).initNewEntryPage(doc, storage);
const submit = () => element('new-entry-form').handlers.submit({preventDefault() {}});
"""


def test_blank_entries_are_stopped_before_the_request():
    result = _run(_WRITE_HARNESS + """
      element('new-content').value = '   ';
      submit().then(() => process.stdout.write(JSON.stringify({posts, notices})));
    """, STATIC / "app.js", STATIC / "js" / "new-entry.js")
    assert result == {"posts": [], "notices": ["Required"]}


def test_leaving_the_page_keeps_the_words_typed_since_the_last_autosave():
    result = _run(_WRITE_HARNESS + """
      element('new-content').value = 'last words';
      element('new-content').handlers.input();
      windowHandlers.pagehide();
      process.stdout.write(JSON.stringify(Object.values(stored).map(JSON.parse)[0].content));
    """, STATIC / "app.js", STATIC / "js" / "new-entry.js")
    assert result == "last words"


def test_a_saved_entry_cannot_be_submitted_twice_or_return_as_a_draft():
    result = _run(_WRITE_HARNESS + """
      (async () => {
        element('new-content').value = 'one entry';
        element('new-content').handlers.input();
        await submit();
        await submit();
        windowHandlers.pagehide();
        process.stdout.write(JSON.stringify({posts: posts.length, stored, to: window.location.href}));
      })();
    """, STATIC / "app.js", STATIC / "js" / "new-entry.js")
    assert result == {"posts": 1, "stored": {}, "to": "/entry/3"}


def test_a_conversation_opens_at_its_latest_question():
    result = _run(r"""
      const {showLatestTurn} = require(process.argv[1]);
      const shown = [];
      const thread = (...names) => ({
        querySelectorAll: () => names.map((name) => ({scrollIntoView: () => shown.push(name)})),
      });
      showLatestTurn(thread('first', 'last')); showLatestTurn(thread());
      process.stdout.write(JSON.stringify(shown));
    """, STATIC / "js" / "chat.js")
    assert result == ["last"]


def test_save_and_reflect_starts_the_reflection_and_never_loses_the_entry():
    source = _WRITE_HARNESS + """
      const urls = [];
      const session = {};
      globalThis.sessionStorage = {setItem: (key, value) => { session[key] = value; }};
      window.UI_MESSAGES = {requestFailed: 'Failed'};
      globalThis.fetch = async (url) => {
        urls.push(url);
        if (url === '/new') return {ok: true, json: async () => ({entry_id: 3})};
        return {ok: %s, json: async () => { throw new Error('not json'); }};
      };
      element('new-content').value = 'one entry';
      element('new-entry-form').handlers.submit({
        preventDefault() {}, submitter: {dataset: {reflect: ''}},
      }).then(() => process.stdout.write(JSON.stringify(
        {urls, to: window.location.href, carried: Object.values(session)}
      )));
    """
    modules = (STATIC / "app.js", STATIC / "js" / "new-entry.js")
    started = _run(source % "true", *modules)
    assert started["urls"][1:] == ["/entry/3/commentary"]
    assert started["to"] == "/entry/3"
    assert started["carried"] == []
    refused = _run(source % "false", *modules)
    assert refused["to"] == "/entry/3"
    assert refused["carried"] == ["Failed"]
