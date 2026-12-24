import hashlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FONTS = ROOT / "site" / "assets" / "fonts"
APP_STATIC = ROOT / "src" / "unflincher" / "static"


def test_public_font_is_the_application_font_with_its_license():
    # tests/test_static_assets.py pins the application's copy to its upstream digest.
    def digest(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    assert digest(FONTS / "InterTight-latin.woff2") == digest(
        APP_STATIC / "fonts" / "InterTight-latin.woff2"
    )
    license_text = (FONTS / "OFL-InterTight.txt").read_text(encoding="utf-8")
    assert "SIL Open Font License" in license_text
    # Vendored notices are stored byte for byte, so Git must not check their whitespace.
    rules = (FONTS / ".gitattributes").read_text(encoding="utf-8").splitlines()
    assert "*.txt -text -whitespace" in rules


def test_demo_stylesheet_is_built_from_the_current_application_css():
    result = subprocess.run(
        [sys.executable, "tools/build_demo_css.py", "verify"], cwd=ROOT, capture_output=True, text=True
    )
    assert result.returncode == 0, result.stdout


def test_every_public_page_loads_the_application_tokens():
    for page in ("index.html", "404.html", "demo/index.html"):
        assert "assets/css/app.css" in (ROOT / "site" / page).read_text(encoding="utf-8")


def test_public_favicon_matches_the_application():
    public = ROOT / "site" / "assets" / "images" / "favicon.svg"
    assert public.read_bytes() == (APP_STATIC / "favicon.svg").read_bytes()
