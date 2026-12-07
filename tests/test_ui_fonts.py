"""Bundled interface fonts must load offline without changing document fonts."""
import base64
import hashlib
import re

from privataph.ui.app import UI_FONTS_DIR, build_direct_html


def test_bundled_interface_font_is_embedded_and_licensed():
    html = build_direct_html()
    embedded = re.findall(r"data:font/woff2;base64,([A-Za-z0-9+/=]+)", html)
    assert len(embedded) == 1
    font_data = (UI_FONTS_DIR / "Allo-ROND0.woff2").read_bytes()
    assert base64.b64decode(embedded[0]) == font_data
    assert "__PRIVATAPH_FONT_FACES__" not in html
    assert "SIL OPEN FONT LICENSE" in (UI_FONTS_DIR / "OFL.txt").read_text(encoding="utf-8")
    # Pin the verified ROND=0 derivative, not the upstream Friendly (ROND=50) font.
    assert hashlib.sha256(font_data).hexdigest() == "08cda1fb9f5721d185312fa0a2c4a4e9fbe11576dc4f96c637bf74b3ff76fedd"
    assert 'font-weight: 400 700; font-variation-settings: "ROND" 0;' in html
    # WebView2 NavigateToString accepts at most 2 MiB of direct HTML.
    assert len(html.encode("utf-16-le")) < 2 * 1024 * 1024
