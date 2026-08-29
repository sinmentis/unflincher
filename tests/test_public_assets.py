import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FONTS = ROOT / "site" / "assets" / "fonts"
CSS = ROOT / "site" / "assets" / "css" / "site.css"
DEMO_CSS = ROOT / "site" / "assets" / "css" / "demo.css"
SOCIAL_PREVIEW = ROOT / "tools" / "public-assets" / "social-preview.html"

EXPECTED_SHA256 = {
    "IBMPlexSans-Regular.woff2": "ba711a3085ff9f27440b6b9c4550cfc47c97bf36591d5da958b975bb3add8c1a",
    "IBMPlexSans-SemiBold.woff2": "f78048030eab62e860efa39a0df79e2e5581bf122eb95b9bc42c0b8a4988d205",
    "IBMPlexSansCondensed-Regular.woff2": "490b0b8a1f738857f90063ed9ff5d9c29a4dde2139db83ed80252e2a676f3226",
    "IBMPlexSansCondensed-SemiBold.woff2": "ec28b4f7f62878e81f86936dee2c49dd688bf0a654469e088d5cb758ee1fbbff",
    "IBMPlexMono-Regular.woff2": "49ce58b41a0e1cb921c0f58d9a5b8b96a2cc21437c7066f3ba4f24873076d131",
    "Newsreader-Regular.woff2": "6e4f2958c3a7c4a80acde4e5a679abe7e01bc1e30b92be3c7a8b696ef401d101",
}


def test_public_fonts_match_pinned_hashes():
    for name, expected in EXPECTED_SHA256.items():
        content = (FONTS / name).read_bytes()
        assert hashlib.sha256(content).hexdigest() == expected


def test_public_fonts_ship_license_notices():
    for name in ("OFL-IBMPlex.txt", "OFL-Newsreader.txt"):
        text = (FONTS / name).read_text(encoding="utf-8", errors="ignore")
        assert "SIL Open Font License" in text
    # The vendored OFL notices are stored byte-for-byte (upstream IBM Plex uses
    # CRLF and both texts carry a canonical trailing space), so Git's whitespace
    # gate must be disabled for them or `git diff --check` fails. Assert the exact
    # rule that exempts vendored *.txt from both EOL normalization and whitespace.
    rules = (FONTS / ".gitattributes").read_text(encoding="utf-8").splitlines()
    assert "*.txt -text -whitespace" in rules


def test_site_css_uses_optical_instrument_tokens():
    css = CSS.read_text(encoding="utf-8")
    for declaration in (
        "--bg: #0c0d0d",
        "--chrome: #101313",
        "--entry-plane: #151919",
        "--commentary-plane: #1a1f1e",
        "--text: #f0eee8",
        "--prose: #cfcdc6",
        "--rule: #303735",
        "--control-border: #68716c",
        "--accent: #b78a68",
    ):
        assert declaration in css
    assert css.count("--accent: #b78a68") == 1
    assert "@font-face" in css
    assert "IBMPlexSans-Regular.woff2" in css
    assert "IBMPlexSansCondensed-Regular.woff2" in css
    assert "IBMPlexMono-Regular.woff2" in css
    assert "blur(" not in css
    assert "radial-gradient" in css
    assert "repeating-linear-gradient" in css


def test_public_favicon_matches_the_optical_product_mark():
    svg = (ROOT / "site" / "assets" / "images" / "favicon.svg").read_text(encoding="utf-8")
    assert "#b78a68" in svg
    assert "#0c0d0d" in svg
    assert "#f0eee8" in svg
    assert ">U<" in svg


def test_public_demo_uses_calibrated_report_readouts_and_mobile_scroll_cue():
    css = DEMO_CSS.read_text(encoding="utf-8")
    assert ".product-report-stats div::before" in css
    assert ".demo-viewbar::after" in css
    assert "position: sticky" in css


def test_social_preview_uses_a_truthful_calibrated_readout():
    html = SOCIAL_PREVIEW.read_text(encoding="utf-8")
    assert ".stats div::before" in html
    assert '<div><strong>1</strong><span>Report</span></div>' in html
    assert "preview::before" not in html
