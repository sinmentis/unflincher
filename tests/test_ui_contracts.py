import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / "src" / "unflincher" / "templates"
STATIC_JS = ROOT / "src" / "unflincher" / "static"
PAGES_CSS = STATIC_JS / "css" / "pages.css"

# Below this width the two entry panes stack and the page scrolls as one document.
MOBILE_QUERY = "@media (max-width: 56rem)"


def _template_source() -> str:
    return "\n".join(path.read_text() for path in TEMPLATES.rglob("*.html"))


def _all_css() -> str:
    return "\n".join(path.read_text() for path in sorted((STATIC_JS / "css").glob("*.css")))


def _media_block(css: str, query: str) -> str:
    """Return the declarations inside the (single) `@media <query> { ... }` block."""
    start = css.index(query)
    open_brace = css.index("{", start)
    depth = 0
    for index in range(open_brace, len(css)):
        char = css[index]
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return css[open_brace + 1:index]
    raise AssertionError(f"unbalanced braces after {query!r}")


def _rule_body(block: str, selector: str) -> str:
    """Return the declaration body of the rule whose selector list contains `selector` exactly."""
    block = re.sub(r"/\*.*?\*/", "", block, flags=re.DOTALL)
    for match in re.finditer(r"([^{}]*)\{([^{}]*)\}", block):
        selectors = [part.strip() for part in match.group(1).split(",")]
        if selector in selectors:
            return match.group(2)
    raise AssertionError(f"no rule for selector {selector!r} in media block")


def test_templates_have_no_native_dialogs_or_emoji_controls():
    source = _template_source()
    for forbidden in ("alert(", "prompt(", "confirm(", "✎", "🗑"):
        assert forbidden not in source
    browser_source = (STATIC_JS / "app.js").read_text() + "\n".join(
        path.read_text() for path in (STATIC_JS / "js").glob("*.js")
    )
    for forbidden in ("alert(", "prompt(", "confirm("):
        assert forbidden not in browser_source


def test_templates_have_no_executable_inline_scripts():
    source = _template_source()
    inline_script = re.compile(
        r"<script(?![^>]*\bsrc=)(?![^>]*\btype=[\"']application/json[\"'])[^>]*>",
        re.IGNORECASE,
    )
    assert not inline_script.search(source)


def test_templates_have_no_layout_styles_or_event_handler_attributes():
    source = _template_source()
    assert not re.search(r"\sstyle\s*=", source, re.IGNORECASE)
    assert not re.search(r"\son[a-z]+\s*=", source, re.IGNORECASE)


def test_stable_dom_hooks_remain_in_template_sources():
    source = _template_source()
    for hook in (
        "diary-text", "ai-commentary", "chat-section", "chat-thread", "chat-stream",
        "chat-input", "chat-send", "run-commentary", "retry-commentary",
        "commentary-status", "report-stream", "run-report", "prompt-draft",
        "model-select", "test-entry", "run-test", "preview-stream", "apply-btn",
        "apply-all-btn", "regen-progress", "report-body",
    ):
        assert f'id="{hook}"' in source


def test_page_templates_use_semantic_landmarks():
    for name in ("timeline.html", "entry_detail.html", "report.html", "chat_list.html",
                 "chat_session.html", "new_entry.html", "workshop.html"):
        source = (TEMPLATES / name).read_text()
        assert any(tag in source for tag in ("<article", "<section"))


def test_legacy_theme_and_page_inline_scripts_are_removed():
    assert not (STATIC_JS / "theme.css").exists()
    assert 'data-legacy-theme' not in _template_source()
    for name in ("timeline.js", "entry.js", "report.js", "chat.js", "new-entry.js", "workshop.js"):
        assert (STATIC_JS / "js" / name).is_file()


def test_legacy_component_selectors_are_removed():
    source = _template_source()
    for selector in ('class="ai-card', 'class="badge', 'class="side-nav',
                     'class="chat-bubble', 'class="entry-date', 'class="ws-section'):
        assert selector not in source


def test_timeline_archive_no_longer_depends_on_sequence_numbers():
    source = (TEMPLATES / "timeline.html").read_text()
    css = PAGES_CSS.read_text()
    assert "archive-sequence" not in source
    assert ".archive-sequence" not in css
    assert 'data-role="entry-row"' in source


def test_archive_row_hover_has_no_horizontal_motion():
    """Archive rows may change background but must not shift horizontally on hover."""
    css = PAGES_CSS.read_text()
    hover_body = _rule_body(css, ".archive-row:hover")
    assert "transform" not in hover_body, f".archive-row:hover must not translate the row: {hover_body!r}"
    row_body = _rule_body(css, ".archive-row")
    assert "transform" not in row_body, f".archive-row must not transition transform: {row_body!r}"


def test_report_history_follows_report_body_in_source_order():
    source = (TEMPLATES / "report.html").read_text()
    assert source.index('data-role="report-body"') < source.index(
        'data-role="report-history"'
    )


def test_chat_session_relies_on_persistent_chat_nav_pill():
    source = (TEMPLATES / "chat_session.html").read_text()
    topbar = (TEMPLATES / "partials" / "command_navigation.html").read_text()
    assert "mobile-chat-back" not in source
    assert "topbar-back" not in topbar
    assert 'data-nav="chat"' in topbar


def test_primary_page_titles_do_not_repeat_matching_eyebrows():
    for name in ("timeline.html", "report.html", "workshop.html"):
        assert "eyebrow=" not in (TEMPLATES / name).read_text()
    assert '<p class="page-eyebrow">' not in (
        TEMPLATES / "chat_list.html"
    ).read_text()


def test_desktop_workspace_page_roles_exist():
    source = _template_source()
    for role in (
        "primary-task",
        "entry-body",
        "ai-commentary",
        "follow-up",
        "year-filter",
        "archive-index",
        "entry-row",
        "report-body",
        "report-history",
        "session-list",
        "session-row",
        "conversation",
        "composer",
        "entry-metadata",
        "entry-editor",
        "test-preview",
    ):
        assert f'data-role="{role}"' in source


def test_conversation_titles_wrap_instead_of_truncating():
    source = (TEMPLATES / "partials" / "session_list.html").read_text()
    assert 'class="session-title"' in source
    title = _rule_body(PAGES_CSS.read_text(), ".session-title")
    assert "overflow-wrap: anywhere" in title
    assert "text-overflow" not in title


def test_onboarding_steps_form_a_compact_responsive_grid():
    steps = _rule_body(PAGES_CSS.read_text(), ".onboarding-steps")
    assert "repeat(auto-fit" in steps
    assert "minmax(min(" in steps


def test_accessibility_fallbacks_remain_present():
    css = "\n".join(
        path.read_text() for path in sorted((STATIC_JS / "css").glob("*.css"))
    )
    assert "@media (prefers-reduced-motion: reduce)" in css
    assert "@media (forced-colors: active)" in css
    assert ":focus-visible" in css


def _relative_luminance(hex_color: str) -> float:
    channels = [
        int(hex_color[index:index + 2], 16) / 255
        for index in (1, 3, 5)
    ]
    linear = [
        channel / 12.92
        if channel <= 0.04045
        else ((channel + 0.055) / 1.055) ** 2.4
        for channel in channels
    ]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _contrast_ratio(first: str, second: str) -> float:
    high, low = sorted(
        (_relative_luminance(first), _relative_luminance(second)),
        reverse=True,
    )
    return (high + 0.05) / (low + 0.05)


def test_retired_quiet_brutalism_tokens_are_removed():
    css = "\n".join(
        path.read_text() for path in sorted((STATIC_JS / "css").glob("*.css"))
    )
    tokens = (STATIC_JS / "css" / "tokens.css").read_text()
    for legacy in (
        "canvas",
        "surface",
        "surface-raised",
        "ink",
        "ink-soft",
        "font-command",
        "font-reading",
        "font-mono",
        "header-height",
        "radius-1",
        "radius-2",
        "motion-fast",
        "motion-default",
        "z-base",
        "z-sticky",
        "z-header",
        "z-overlay",
    ):
        assert f"var(--{legacy})" not in css
        assert f"--{legacy}:" not in tokens


def test_perspective_indicator_is_one_shared_partial_reused_by_all_three_surfaces():
    """Entry Reflection, Life Report, and Conversation composers must share ONE partial/CSS
    class for the active/historical Perspective indicator rather than three ad-hoc labels."""
    partial = (TEMPLATES / "partials" / "perspective_indicator.html").read_text()
    assert 'data-role="perspective-indicator"' in partial
    assert 'class="perspective-indicator"' in partial

    entry_detail = (TEMPLATES / "entry_detail.html").read_text()
    report = (TEMPLATES / "report.html").read_text()
    composer = (TEMPLATES / "partials" / "conversation_composer.html").read_text()
    for source in (entry_detail, report, composer):
        assert 'partials/perspective_indicator.html' in source

    css = "\n".join(
        path.read_text() for path in sorted((STATIC_JS / "css").glob("*.css"))
    )
    assert ".perspective-indicator" in css
    # Declared exactly once -- one shared rule, not per-surface duplicates.
    assert len(re.findall(r"(?m)^\.perspective-indicator\s*\{", css)) == 1


def test_conversation_messages_never_carry_per_turn_perspective_badges():
    """Non-goal: no per-message Perspective badges or historical message labels -- only the
    composer shows a forward-looking indicator, and only Entry Reflection/Life Report show a
    per-version indicator. Individual conversation-message turns must stay unlabeled."""
    for name in ("entry_detail.html", "chat_session.html"):
        assert "partials/conversation_message.html" in (TEMPLATES / name).read_text()
    turn_markup = (TEMPLATES / "partials" / "conversation_message.html").read_text()
    assert "conversation-message" in turn_markup
    assert "perspective" not in turn_markup.lower()


def test_report_generation_action_sits_under_the_conclusion_as_the_primary_action():
    source = (TEMPLATES / "report.html").read_text()
    assert source.index("<h1") < source.index('class="report-heading-row"') < source.index('id="run-report"')
    assert source.index('id="run-report"') < source.index('id="report-body"')
    button = re.search(r'<button[^>]*\bid="run-report"[^>]*>', source, re.IGNORECASE)
    assert button is not None
    assert "button--accent" in button.group(0)
    heading_row_css = _rule_body(PAGES_CSS.read_text(), ".report-heading-row")
    assert "display: flex" in heading_row_css
    assert "justify-content: space-between" in heading_row_css


def test_conversation_turns_are_unnumbered():
    for name in ("entry_detail.html", "chat_session.html"):
        assert '"%02d" % loop.index' not in (TEMPLATES / name).read_text()


def test_perspective_choices_use_quiet_buttons():
    choices = (TEMPLATES / "partials" / "perspective_choices.html").read_text()
    retry = re.search(
        r'<button[^>]*\bid="retry-commentary"[^>]*>', (TEMPLATES / "entry_detail.html").read_text()
    )
    assert 'id="run-commentary"' in choices
    assert retry is not None
    assert "button--accent" not in choices + retry.group(0)


def test_interaction_motion_is_targeted():
    css = _all_css()
    assert "transition: all" not in css
    assert "scale(0)" not in css
    assert "cubic-bezier(0.16, 1, 0.3, 1)" in css
    assert ".button:active { transform: translateY(1px); }" in css
    # Arrival animations wait for app.js, which skips them when the reader prefers reduced motion.
    motion = (STATIC_JS / "css" / "motion.css").read_text()
    moving = [
        line for line in motion.splitlines()
        if re.search(r"animation: [a-z-]+ \d", line) and not line.startswith("::view-transition")
    ]
    assert moving
    assert all(re.match(r"\.(has-motion|is-landing|reel)\b", line) for line in moving), moving
    assert "prefers-reduced-motion: reduce" in (STATIC_JS / "app.js").read_text()
    assert "prefers-reduced-motion: reduce" in (STATIC_JS / "js" / "scene.js").read_text()


def test_pages_keep_their_meaning_without_the_light():
    """scene.js adds .has-light once WebGL runs. Only then may the plain curve and caret give way."""
    css = _all_css() + (STATIC_JS / "css" / "motion.css").read_text()
    for rule in re.findall(r"(?m)^[^\n{}]*\{[^}]*(?:caret-color: transparent|display: none)[^}]*\}", css):
        if any(name in rule for name in (".curve-line", ".curve-glow", ".curve-area", ".writing-", ".stream-surface")):
            assert rule.startswith(".has-light"), rule


def test_visual_contract_uses_the_dark_precision_language():
    source = _template_source()
    css = _all_css()
    for retired in (
        "brand-seal", "command-navigation", "mobile-command-bar", "archive-sequence",
        "#d0645a", "#a4ded1", "#b78a68", "IBM Plex", "repeating-linear-gradient", "backdrop-filter", "#8ea0ff",
    ):
        assert retired not in source + css
    assert 'font-family: "Inter Tight"' in css
    assert "--accent: #f4f4f3" in css


def test_analysis_is_the_raised_plane_and_the_journal_stays_bare():
    css = PAGES_CSS.read_text()
    assert "grid-template-columns: minmax(0, 1fr) minmax(0, 1fr)" in _rule_body(css, ".entry-layout")
    analysis = "".join(
        match.group(1) for match in re.finditer(r"(?m)^\.entry-analysis \{([^}]*)\}", css)
    )
    assert "var(--glass)" in analysis
    assert "box-shadow" in analysis
    journal = _rule_body(css, ".entry-record")
    assert "background" not in journal
    assert "border:" not in journal
    source = (TEMPLATES / "entry_detail.html").read_text()
    assert source.index('id="diary-text"') < source.index('id="ai-commentary"')
    assert "tablist" not in source


def test_narrow_layouts_stack_in_source_order():
    css = PAGES_CSS.read_text()
    assert css.count(MOBILE_QUERY) == 1
    assert not re.search(r"(?m)^\s*order\s*:", _all_css())
    mobile = _media_block(css, MOBILE_QUERY)
    assert "flex-direction: column" in _rule_body(mobile, ".entry-layout")
    for selector in (".report-section", ".workshop-layout"):
        assert "grid-template-columns: minmax(0, 1fr)" in _rule_body(mobile, selector)


def test_archive_titles_remain_readable_on_mobile():
    mobile = _media_block(PAGES_CSS.read_text(), MOBILE_QUERY)
    assert "white-space: normal" in _rule_body(mobile, ".archive-row .archive-title")


def test_reading_columns_keep_a_comfortable_measure():
    css = PAGES_CSS.read_text()
    assert "max-width: 40rem" in _rule_body(css, ".entry-record .entry-column")
    assert "max-width: 42.5rem" in _rule_body(css, ".entry-analysis .entry-column")
    assert "max-width: 42rem" in _rule_body(css, ".report-section .report-prose")
    assert "47.5rem" in _rule_body(css, ".writing-column")


def test_workshop_selects_can_shrink_below_option_width():
    """A <select> defaults to min-width:auto (its widest <option>), which would floor its grid track
    and overflow the page. Both the selects and their tracks have to be allowed to shrink."""
    css = PAGES_CSS.read_text()
    for selector in (".workshop-test-controls select", ".workshop-settings-row select"):
        assert "min-width: 0" in _rule_body(css, selector)
    assert "minmax(0, 1fr) auto" in _rule_body(css, ".workshop-test-controls")
    assert "white-space: nowrap" in _rule_body(css, ".workshop-test-controls .button")


def test_text_and_action_pairings_meet_wcag_aa():
    tokens = dict(re.findall(
        r"--([a-z-]+): (#[0-9a-f]{6});", (STATIC_JS / "css" / "tokens.css").read_text()
    ))
    surfaces = [tokens[name] for name in ("bg", "panel", "panel-top", "panel-bottom", "raised", "hover")]
    for name in ("text", "prose", "secondary", "tertiary", "accent-text", "danger-text", "warn"):
        for surface in surfaces:
            assert _contrast_ratio(tokens[name], surface) >= 4.5, (name, surface)
    assert _contrast_ratio(tokens["bg"], tokens["action"]) >= 4.5
    # Focus rings and chart lines.
    for surface in surfaces:
        assert _contrast_ratio(tokens["accent"], surface) >= 3.0


def test_the_wellbeing_curve_names_its_data_and_its_limits():
    source = (TEMPLATES / "partials" / "wellbeing_curve.html").read_text()
    assert 'aria-label="{{ t(\'wellbeing.curve_aria\'' in source
    assert '<figcaption>{{ t("wellbeing.curve_caption") }}</figcaption>' in source
