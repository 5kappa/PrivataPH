"""Phase 2 adapter and dependency feasibility tests on synthetic probes.

Validates TXT decoding/normalization, pdfplumber/pypdf PDF extraction &
eligibility checks, docx2python/lxml DOCX extraction & unsupported-structure
detection, and ReportLab + Noto Sans sanitized PDF generation/reopen verification.
"""

from __future__ import annotations

import json
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape
import zipfile

from docx2python import docx2python
from lxml import etree
import pdfplumber
from pypdf import PdfReader
import pytest
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Table, TableStyle

REPO_ROOT = Path(__file__).resolve().parent.parent
PROBES_DIR = REPO_ROOT / "tests" / "fixtures" / "phase2_probes"
EXPECTATIONS_PATH = PROBES_DIR / "expectations.json"
FONT_REGULAR_PATH = REPO_ROOT / "assets" / "vendor" / "noto-sans" / "NotoSans-Regular.ttf"
FONT_BOLD_PATH = REPO_ROOT / "assets" / "vendor" / "noto-sans" / "NotoSans-Bold.ttf"

_SAFE_XML_PARSER = etree.XMLParser(
    resolve_entities=False,
    no_network=True,
    dtd_validation=False,
    load_dtd=False,
)
_W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def _load_expectations() -> dict:
    return json.loads(EXPECTATIONS_PATH.read_text(encoding="utf-8"))


def _normalize_txt_bytes(raw: bytes) -> str:
    text = raw.decode("utf-8", errors="strict")
    if text.startswith("\ufeff"):
        text = text[1:]
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _strip_unicode_whitespace(text: str) -> str:
    return "".join(ch for ch in text if not ch.isspace())


def _inspect_docx_unsupported(docx_path: Path) -> dict[str, bool]:
    """Narrow safe lxml/ZIP check for unsupported OOXML parts and nested tables."""
    flags = {
        "has_nonempty_header": False,
        "has_nonempty_footer": False,
        "has_nonempty_footnotes": False,
        "has_nonempty_endnotes": False,
        "has_nested_table": False,
    }
    with zipfile.ZipFile(docx_path, "r") as zf:
        for name in zf.namelist():
            lower = name.lower()
            if lower.startswith("word/header") and lower.endswith(".xml"):
                root = etree.fromstring(zf.read(name), parser=_SAFE_XML_PARSER)
                if "".join(root.itertext()).strip():
                    flags["has_nonempty_header"] = True
            elif lower.startswith("word/footer") and lower.endswith(".xml"):
                root = etree.fromstring(zf.read(name), parser=_SAFE_XML_PARSER)
                if "".join(root.itertext()).strip():
                    flags["has_nonempty_footer"] = True
            elif lower == "word/footnotes.xml":
                root = etree.fromstring(zf.read(name), parser=_SAFE_XML_PARSER)
                if "".join(root.itertext()).strip():
                    flags["has_nonempty_footnotes"] = True
            elif lower == "word/endnotes.xml":
                root = etree.fromstring(zf.read(name), parser=_SAFE_XML_PARSER)
                if "".join(root.itertext()).strip():
                    flags["has_nonempty_endnotes"] = True
            elif lower == "word/document.xml":
                root = etree.fromstring(zf.read(name), parser=_SAFE_XML_PARSER)
                nested = root.xpath(".//w:tc//w:tbl", namespaces={"w": _W_NS})
                if nested:
                    flags["has_nested_table"] = True
    return flags


def _check_font_coverage(font_names: list[str], text: str) -> list[str]:
    """Return sorted list of distinct non-whitespace unsupported characters."""
    unsupported: set[str] = set()
    faces = [pdfmetrics.getFont(name).face for name in font_names]
    for ch in text:
        if ch.isspace():
            continue
        code = ord(ch)
        if not any(code in face.charWidths for face in faces):
            unsupported.add(ch)
    return sorted(unsupported)


def test_txt_probes_and_non_bmp_offset_mapping() -> None:
    exp = _load_expectations()["txt"]

    sample_spec = exp["sample_utf8_bom_crlf"]
    raw = (PROBES_DIR / sample_spec["filename"]).read_bytes()
    normalized = _normalize_txt_bytes(raw)
    assert normalized == sample_spec["expected_normalized_text"]
    assert normalized.split("\n") == sample_spec["expected_logical_lines"]

    token = sample_spec["target_token"]
    cp_start = normalized.index(token)
    cp_end = cp_start + len(token)
    assert [cp_start, cp_end] == sample_spec["expected_codepoint_span"]

    utf16_prefix_len = len(normalized[:cp_start].encode("utf-16-le")) // 2
    utf16_token_len = len(token.encode("utf-16-le")) // 2
    assert [utf16_prefix_len, utf16_prefix_len + utf16_token_len] == sample_spec[
        "expected_utf16_span"
    ]

    invalid_spec = exp["invalid_utf8"]
    invalid_raw = (PROBES_DIR / invalid_spec["filename"]).read_bytes()
    with pytest.raises(UnicodeDecodeError):
        _normalize_txt_bytes(invalid_raw)


def test_pdf_ordinary_probe_extraction_and_geometry() -> None:
    spec = _load_expectations()["pdf"]["ordinary_single_col"]
    pdf_path = PROBES_DIR / spec["filename"]

    reader = PdfReader(str(pdf_path))
    assert reader.is_encrypted is spec["is_encrypted"]
    assert ("/AcroForm" in reader.trailer["/Root"]) is spec["has_acroform"]
    assert len(reader.pages) == spec["expected_page_count"]
    assert [int(page.get("/Rotate", 0) or 0) for page in reader.pages] == spec[
        "expected_rotations"
    ]

    with pdfplumber.open(pdf_path) as pdf:
        assert len(pdf.pages) == spec["expected_page_count"]
        p1_text = pdf.pages[0].extract_text(x_tolerance=3, y_tolerance=3) or ""
        p2_text = pdf.pages[1].extract_text(x_tolerance=3, y_tolerance=3) or ""
        for required in spec["page1_required_substrings"]:
            assert required in p1_text
        for required in spec["page2_required_substrings"]:
            assert required in p2_text

        words = pdf.pages[0].extract_words(x_tolerance=3, y_tolerance=3)
        assert len(words) > 10
        assert all({"text", "x0", "top", "x1", "bottom"} <= set(w) for w in words)
        distinct_tops = {round(w["top"], 1) for w in words}
        assert len(distinct_tops) >= spec["min_wrapped_line_tops_page1"]


def test_pdf_rejected_probes_eligibility_checks() -> None:
    exp = _load_expectations()["pdf"]

    enc_path = PROBES_DIR / exp["encrypted_probe"]["filename"]
    enc_reader = PdfReader(str(enc_path))
    assert enc_reader.is_encrypted is exp["encrypted_probe"]["is_encrypted"]

    rot_path = PROBES_DIR / exp["rotated_probe"]["filename"]
    rot_reader = PdfReader(str(rot_path))
    assert int(rot_reader.pages[0].get("/Rotate", 0) or 0) == exp["rotated_probe"][
        "expected_page_rotation"
    ]
    with pdfplumber.open(rot_path) as rot_pdf:
        chars = rot_pdf.pages[0].chars
        assert len(chars) > 0
        assert any(not ch.get("upright", True) for ch in chars)

    img_path = PROBES_DIR / exp["image_only_probe"]["filename"]
    with pdfplumber.open(img_path) as img_pdf:
        assert len(img_pdf.pages) == exp["image_only_probe"]["expected_page_count"]
        extracted = (img_pdf.pages[0].extract_text() or "").strip()
        assert extracted == exp["image_only_probe"]["expected_extracted_text"]
        assert len(img_pdf.pages[0].images) >= exp["image_only_probe"]["min_images_page1"]

    form_path = PROBES_DIR / exp["acroform_probe"]["filename"]
    form_reader = PdfReader(str(form_path))
    assert ("/AcroForm" in form_reader.trailer["/Root"]) is exp["acroform_probe"][
        "has_acroform"
    ]
    fields = form_reader.get_fields()
    assert fields is not None and "synthetic_field" in fields


def test_docx_ordinary_probe_and_unsupported_detection() -> None:
    exp = _load_expectations()["docx"]

    ord_spec = exp["ordinary_body_and_table"]
    ord_path = PROBES_DIR / ord_spec["filename"]
    with docx2python(ord_path, html=False) as doc:
        # doc.body[block][row][cell] -> list[str]
        body = doc.body
        assert len(body) == 2
        para_lines = [line for line in body[0][0][0] if line]
        assert para_lines == ord_spec["expected_body_paragraphs"]
        extracted_table = [
            [cell[0] for cell in row] for row in body[1]
        ]
        assert [extracted_table] == ord_spec["expected_tables"]

    assert _inspect_docx_unsupported(ord_path) == ord_spec["expected_unsupported"]

    unsup_spec = exp["unsupported_structures"]
    unsup_path = PROBES_DIR / unsup_spec["filename"]
    with docx2python(unsup_path, html=False) as doc:
        para_lines = [line for line in doc.body[0][0][0] if line]
        assert any(
            unsup_spec["expected_body_paragraphs"][0] in line for line in para_lines
        )
    assert _inspect_docx_unsupported(unsup_path) == unsup_spec["expected_unsupported"]


def test_reportlab_sanitized_pdf_generation_and_roundtrip(tmp_path: Path) -> None:
    if "NotoSans" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("NotoSans", str(FONT_REGULAR_PATH)))
    if "NotoSans-Bold" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("NotoSans-Bold", str(FONT_BOLD_PATH)))

    # Verify font coverage pre-check catches unsupported glyphs before generation.
    assert _check_font_coverage(["NotoSans", "NotoSans-Bold"], "José Niño [REDACTED]") == []
    missing = _check_font_coverage(["NotoSans"], "TIN 漢 📄")
    assert missing == ["漢", "📄"]

    logical_paragraphs = [
        "SYNTHETIC SANITIZED DOCUMENT",
        'Escaped markup check: <script>alert("x")</script> & \'apos\' -> [REDACTED]',
        "Ligature & Unicode check: profile official filing offline — José Dela Cruz — Niño",
    ]
    # Add enough lines to force multi-page flow on A4 with 20mm margins.
    filler_lines = [
        f"Sanitized synthetic record line {idx:02d}: identifier replaced with [REDACTED]."
        for idx in range(1, 36)
    ]
    table_rows = [
        ["Field", "Sanitized Value"],
        ["PhilHealth PIN", "[REDACTED]"],
        ["Pag-IBIG MID", "[REDACTED]"],
    ]

    out_pdf = tmp_path / "sanitized_probe.pdf"
    margin = 20 * mm
    doc = SimpleDocTemplate(
        str(out_pdf),
        pagesize=A4,
        leftMargin=margin,
        rightMargin=margin,
        topMargin=margin,
        bottomMargin=margin,
        title="Sanitized Synthetic Output",
    )
    heading_style = ParagraphStyle(
        "SanitizedHeading",
        fontName="NotoSans-Bold",
        fontSize=12,
        leading=16,
        spaceAfter=8,
    )
    body_style = ParagraphStyle(
        "SanitizedBody",
        fontName="NotoSans",
        fontSize=11,
        leading=15,
        spaceAfter=6,
    )

    story = [Paragraph(xml_escape(logical_paragraphs[0]), heading_style)]
    for p in logical_paragraphs[1:] + filler_lines:
        story.append(Paragraph(xml_escape(p), body_style))
    story.append(PageBreak())
    story.append(
        Table(
            [[xml_escape(c) for c in row] for row in table_rows],
            style=TableStyle(
                [
                    ("FONTNAME", (0, 0), (-1, 0), "NotoSans-Bold"),
                    ("FONTNAME", (0, 1), (-1, -1), "NotoSans"),
                    ("FONTSIZE", (0, 0), (-1, -1), 11),
                    ("GRID", (0, 0), (-1, -1), 0.5, "#999999"),
                ]
            ),
        )
    )
    doc.build(story)

    reader = PdfReader(str(out_pdf))
    assert len(reader.pages) >= 2
    assert not reader.is_encrypted
    assert "/AcroForm" not in reader.trailer["/Root"]

    extracted = "\n".join((page.extract_text() or "") for page in reader.pages)
    expected_sequence = "\n".join(
        logical_paragraphs + filler_lines + [cell for row in table_rows for cell in row]
    )
    assert _strip_unicode_whitespace(extracted) == _strip_unicode_whitespace(
        expected_sequence
    )
    assert "[REDACTED]" in extracted
    for forbidden in ("000-111-222", "00-111111111-2", "0000-1111-2222"):
        assert forbidden not in extracted
