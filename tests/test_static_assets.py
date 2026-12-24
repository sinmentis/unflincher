import hashlib
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "src" / "unflincher" / "static"

EXPECTED_SHA256 = {
    "fonts/InterTight-cyrillic-ext.woff2": "9bba92a871106008d89cc9734c218a3660b92ff647bdfb6879bf0440fba002c0",
    "fonts/InterTight-cyrillic.woff2": "3937173d62f238179ca073aee632d53ebc088967ac841bf213211be05720881a",
    "fonts/InterTight-latin-ext.woff2": "fd9beddaaec644945809da574cf1caf342073c7e4b46a2ea5bd136c8cf1a9eca",
    "fonts/InterTight-latin.woff2": "77fefe8ca19b9f69b5284832c519e0493127c1f091f0a8936884be7721c4e618",
    "fonts/OFL.txt": "1e1c8b3dc6dfcbd5498a33f17fcc68ff2d39c599f6e8195fbf14601261dbef6a",
}


# Of the `sha256sum *` listing of fonts/noto-sans-sc.
CHINESE_FONT_SHA256 = "66966ccfe43d5071c8603918fb064ab4905a4a49f0829b3cdb4ce1fa302cca1f"


def test_pinned_font_assets_match_expected_hashes():
    shipped = {f"fonts/{path.name}" for path in (STATIC / "fonts").glob("[!.]*") if path.is_file()}
    assert shipped == set(EXPECTED_SHA256)
    for relative_path, expected in EXPECTED_SHA256.items():
        content = (STATIC / relative_path).read_bytes()
        assert hashlib.sha256(content).hexdigest() == expected


def test_chinese_font_slices_match_the_pinned_release_and_their_stylesheet():
    folder = STATIC / "fonts" / "noto-sans-sc"
    names = sorted(path.name for path in folder.glob("[!.]*"))
    listing = "".join(
        f"{hashlib.sha256((folder / name).read_bytes()).hexdigest()}  {name}\n" for name in names
    )
    assert hashlib.sha256(listing.encode()).hexdigest() == CHINESE_FONT_SHA256
    css = (STATIC / "css" / "noto-sans-sc.css").read_text()
    loaded = re.findall(r'url\("/static/fonts/noto-sans-sc/([^"]+)"\)', css)
    assert sorted(loaded) == [name for name in names if name.endswith(".woff2")]
    assert css.count("unicode-range:") == len(loaded)


def test_stylesheets_load_only_the_pinned_fonts():
    tokens = (STATIC / "css" / "tokens.css").read_text()
    loaded = set(re.findall(r'url\("/static/(fonts/[^"]+)"\)', tokens))
    assert loaded == {name for name in EXPECTED_SHA256 if name.endswith(".woff2")}
    for name in ("base.css", "shell.css", "components.css", "pages.css", "motion.css"):
        assert "@font-face" not in (STATIC / "css" / name).read_text()


def test_chinese_japanese_and_korean_use_their_own_faces():
    tokens = (STATIC / "css" / "tokens.css").read_text()
    assert ':root:lang(ja) { --font-cjk: "Hiragino Sans"' in tokens
    assert ':root:lang(ko) { --font-cjk: "Apple SD Gothic Neo"' in tokens
    assert '--font-cjk: "PingFang SC"' in tokens


def test_shared_components_live_in_the_component_layer():
    css = (STATIC / "css" / "components.css").read_text()
    for selector in (
        ".page-heading", ".button", ".status-mark", ".empty-state", ".confirmation-dialog",
        ".conversation-message", ".dialog", ".quote", "mark",
    ):
        assert f"\n{selector}" in css
