"""Bundled interface fonts must load offline without changing document fonts."""
import base64
import re

import pytest
from reportlab.pdfbase.ttfonts import TTFont

from privataph.ui.app import UI_FONTS_DIR, build_direct_html


@pytest.mark.parametrize("filename,license_file", [
    ("AtkinsonHyperlegible-Regular.ttf", "OFL-AtkinsonHyperlegible.txt"),
    ("AtkinsonHyperlegibleNext-Variable.ttf", "OFL-AtkinsonHyperlegibleNext.txt"),
])
def test_bundled_interface_font_is_embedded_and_licensed(filename, license_file):
    html = build_direct_html()
    embedded = re.findall(r"data:font/ttf;base64,([A-Za-z0-9+/=]+)", html)
    assert len(embedded) == 2
    assert (UI_FONTS_DIR / filename).read_bytes() in [base64.b64decode(value) for value in embedded]
    assert "__PRIVATAPH_FONT_FACES__" not in html
    assert "SIL OPEN FONT LICENSE" in (UI_FONTS_DIR / license_file).read_text(encoding="utf-8")
    font = TTFont("coverage", str(UI_FONTS_DIR / filename))
    assert all(ord(char) in font.face.charToGlyph for char in "0O1Il\u00f1\u00d1")
    # Both chosen families rely on the documented system fallback for formal symbols.
    assert all(ord(char) not in font.face.charToGlyph for char in "\u03b5\u2192")
