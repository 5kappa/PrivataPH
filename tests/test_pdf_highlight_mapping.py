"""Synthetic geometry and rendered-output checks; no application inspection."""
import base64
from dataclasses import replace
import io
from pathlib import Path

import pdfplumber
from PIL import Image, ImageChops
from pypdf import PdfReader, PdfWriter
import pytest
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from privataph.automata import compile_catalog
from privataph.catalog import load_catalog
from privataph.documents.pdf_adapter import import_pdf_bytes
from privataph.engine import RedactionEngine
from privataph.previews import pdf_highlights
from privataph.previews.docx_preview import PreviewError, prepare_pdf_preview, render_docx_page


FIXTURES = Path(__file__).parent / "fixtures/phase4_pdf"
FONT = Path(__file__).resolve().parent.parent / "assets/vendor/noto-sans/NotoSans-Regular.ttf"


@pytest.fixture(scope="module")
def engine():
    return RedactionEngine(compile_catalog(load_catalog()))


def synthetic_pdf(*lines):
    pdfmetrics.registerFont(TTFont("PdfMappingTest", str(FONT)))
    stream = io.BytesIO()
    pdf = canvas.Canvas(stream, pagesize=(612, 792))
    pdf.setFont("PdfMappingTest", 11)
    for index, text in enumerate(lines):
        pdf.drawString(72, 720 - index * 30, text)
    pdf.save()
    return stream.getvalue()


def analyze(engine, data):
    document = import_pdf_bytes(data)
    return document, engine.analyze_document(document).findings


def mapping(data, document, findings):
    return pdf_highlights.map_pdf_findings(data, document, findings, check_active=lambda: None)


def test_repeated_values_map_to_their_own_offsets_and_lines(engine):
    value = "000-111-222"
    prefix = "TIN: "
    separator = "; TIN: "
    data = synthetic_pdf(prefix + value + separator + value, prefix + value)
    document, findings = analyze(engine, data)
    assert len(findings) == 3
    result = mapping(data, document, findings)
    assert result.unmapped_ids == ()
    assert [r.finding_id for r in result.rectangles] == [f.finding_id for f in findings]
    first, second, third = result.rectangles
    width = lambda text: pdfmetrics.stringWidth(text, "PdfMappingTest", 11)
    assert first.bbox[0] == pytest.approx(72 + width(prefix))
    assert first.bbox[2] == pytest.approx(72 + width(prefix + value))
    assert second.bbox[0] == pytest.approx(72 + width(prefix + value + separator))
    assert third.bbox[0] == pytest.approx(first.bbox[0])
    assert third.bbox[1] == pytest.approx(first.bbox[1] + 30)


@pytest.mark.parametrize("prefix", ["José — TIN: ", "ﬃ TIN: "])
def test_unicode_and_expanded_ligature_before_finding_preserve_offsets(engine, prefix):
    data = synthetic_pdf(prefix + "000-111-222")
    document, findings = analyze(engine, data)
    assert len(findings) == 1
    result = mapping(data, document, findings)
    assert result.unmapped_ids == ()
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        # Independently select the final eleven digit/separator glyphs.
        chars = pdf.pages[0].chars[-11:]
        expected = (min(c["x0"] for c in chars), min(c["top"] for c in chars),
                    max(c["x1"] for c in chars), max(c["bottom"] for c in chars))
    assert result.rectangles[0].bbox == pytest.approx(expected)


def test_non_bmp_offsets_with_a_controlled_extraction_map(engine, monkeypatch):
    # The bundled font has no emoji glyph; model a valid non-BMP glyph explicitly.
    data = synthetic_pdf("X TIN: 000-111-222")
    original = pdfplumber.page.Page._get_textmap

    def non_bmp(page, **kwargs):
        textmap = original(page, **kwargs)
        tuples = [("😀", {**char, "text": "😀"}) if letter == "X" else (letter, char)
                  for letter, char in textmap.tuples]
        return type(textmap)(tuples, textmap.line_dir_render, textmap.char_dir_render)

    monkeypatch.setattr(pdfplumber.page.Page, "_get_textmap", non_bmp)
    document, findings = analyze(engine, data)
    assert document.units[0].text == "😀 TIN: 000-111-222"
    assert findings[0].start == 7
    result = mapping(data, document, findings)
    assert result.unmapped_ids == ()
    expected_x = 72 + pdfmetrics.stringWidth("X TIN: ", "PdfMappingTest", 11)
    assert result.rectangles[0].bbox[0] == pytest.approx(expected_x)


def test_missing_zero_width_font_glyph_stays_unmapped(engine):
    data = synthetic_pdf("😀 TIN: 000-111-222")
    document, findings = analyze(engine, data)
    assert len(findings) == 1
    result = mapping(data, document, findings)
    assert result.rectangles == () and result.unmapped_ids == (findings[0].finding_id,)


def test_implicit_spaces_use_the_extraction_offset_map(engine):
    stream = io.BytesIO()
    pdf = canvas.Canvas(stream, pagesize=(612, 792))
    pdf.setFont("Helvetica", 11)
    pdf.drawString(72, 720, "TIN:")
    pdf.drawString(110, 720, "000-111-222")
    pdf.save()
    data = stream.getvalue()
    document, findings = analyze(engine, data)
    assert document.units[0].text == "TIN: 000-111-222"
    assert len(findings) == 1
    result = mapping(data, document, findings)
    assert result.unmapped_ids == ()
    assert result.rectangles[0].bbox[0] == pytest.approx(110)


@pytest.mark.parametrize("change", ["text", "bbox", "line", "page", "offset", "unit"])
def test_mismatched_anchors_text_or_offsets_stay_unmapped(engine, change):
    data = synthetic_pdf("TIN: 000-111-222")
    document, findings = analyze(engine, data)
    unit = document.units[0]
    anchor = unit.anchors[0]
    finding = findings[0]
    if change == "text":
        unit = replace(unit, text=unit.text.replace("TIN", "SSS"))
    elif change == "bbox":
        unit = replace(unit, anchors=(replace(anchor, bbox=(0, 0, 1, 1)),))
    elif change == "line":
        unit = replace(unit, anchors=(replace(anchor, line_index=1),))
    elif change == "page":
        unit = replace(unit, anchors=(replace(anchor, page_index=1),))
    elif change == "offset":
        finding = replace(finding, end=len(unit.text) + 1)
    else:
        finding = replace(finding, unit_id="missing")
    result = mapping(data, replace(document, units=(unit,)), (finding,))
    assert result.rectangles == () and result.unmapped_ids == (finding.finding_id,)


def test_wrapped_findings_map_exact_line_segments_and_preserve_hyphens(engine):
    data = (FIXTURES / "wrapped_identifiers.pdf").read_bytes()
    document, findings = analyze(engine, data)
    assert len(findings) == 4
    result = mapping(data, document, findings)
    assert result.unmapped_ids == ()
    expected = [
        [(1, 0, "000-111-222")],
        [(2, len("Primary applicant contact number listed on synthetic application record is "), "+63"),
         (3, 0, "900 111 2222")],
        [(4, len("Synthetic identity confirmation card reference PhilSys Card Number: "), "1234-5678-"),
         (5, 0, "9012-3456")],
        [(6, len("Secondary tax filing record referencing synthetic applicant BIR TIN "), "000-111-"),
         (7, 0, "222")],
    ]
    assert len(result.rectangles) == 7
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        raw_lines = pdf.pages[0].extract_text_lines()
        for finding, expected_segments in zip(findings, expected, strict=True):
            rectangles = [r for r in result.rectangles if r.finding_id == finding.finding_id]
            assert len(rectangles) == len(expected_segments)
            for rect, (line_index, start, text) in zip(rectangles, expected_segments, strict=True):
                # These fixture lines use explicit spaces and one glyph per code point.
                line_top = raw_lines[line_index]["top"]
                line_chars = sorted((c for c in pdf.pages[0].chars if abs(c["top"] - line_top) < 0.01),
                                    key=lambda c: c["x0"])
                chars = line_chars[start:start + len(text)]
                assert "".join(c["text"] for c in chars) == text
                assert rect.bbox == pytest.approx((min(c["x0"] for c in chars), min(c["top"] for c in chars),
                                                   max(c["x1"] for c in chars), max(c["bottom"] for c in chars)))


@pytest.mark.parametrize("start,end,mapped", [(0, 1, False), (1, 3, False), (0, 3, True)])
def test_expanded_glyph_must_be_selected_whole(engine, start, end, mapped):
    data = synthetic_pdf("ﬃ TIN: 000-111-222")
    document, findings = analyze(engine, data)
    assert document.units[0].text.startswith("ffi ")
    finding = replace(findings[0], start=start, end=end)
    result = mapping(data, document, (finding,))
    assert bool(result.rectangles) is mapped
    assert result.unmapped_ids == (() if mapped else (finding.finding_id,))


@pytest.mark.parametrize("fault", ["overlap", "nonfinite", "missing_digit", "reordered"])
def test_ambiguous_or_invalid_glyph_maps_are_rejected(engine, monkeypatch, fault):
    data = synthetic_pdf("TIN: 000-111-222")
    document, findings = analyze(engine, data)
    original = pdfplumber.page.Page._get_textmap

    def invalid_glyphs(page, **kwargs):
        textmap = original(page, **kwargs)
        tuples = list(textmap.tuples)
        index = findings[0].start
        letter, char = tuples[index + 1]
        if fault == "overlap":
            tuples[index + 1] = (letter, {**char, "x0": tuples[index][1]["x0"]})
        elif fault == "nonfinite":
            tuples[index + 1] = (letter, {**char, "x0": float("nan")})
        elif fault == "missing_digit":
            tuples[index + 1] = (letter, None)
        if fault == "reordered":
            return type(textmap)(tuples, "ttb", "rtl")
        return type(textmap)(tuples, textmap.line_dir_render, textmap.char_dir_render)

    monkeypatch.setattr(pdfplumber.page.Page, "_get_textmap", invalid_glyphs)
    result = mapping(data, document, findings)
    assert result.rectangles == () and result.unmapped_ids == (findings[0].finding_id,)


def test_preparation_keeps_mapping_private_and_reports_highlight_counts(engine):
    data = synthetic_pdf("TIN: 000-111-222")
    document, findings = analyze(engine, data)
    preview = prepare_pdf_preview(data, findings, document=document)
    assert preview.pdf_mapping.rectangles[0].finding_id == findings[0].finding_id
    assert preview.pdf_mapping.unmapped_ids == ()
    assert preview.mapped_ids == (findings[0].finding_id,) and preview.unmapped_ids == ()
    assert "pdf_mapping" not in repr(preview) and "000-111-222" not in repr(preview)
    assert preview.pdf_bytes is data


def test_cancellation_during_mapping_propagates(engine):
    data = synthetic_pdf("TIN: 000-111-222")
    document, findings = analyze(engine, data)
    calls = 0

    def cancel():
        nonlocal calls
        calls += 1
        if calls == 3:
            raise PreviewError("PREVIEW_CANCELLED", "Original-page preview was cancelled.")

    with pytest.raises(PreviewError) as error:
        pdf_highlights.map_pdf_findings(data, document, findings, check_active=cancel)
    assert error.value.code == "PREVIEW_CANCELLED"


@pytest.mark.parametrize("cancelled,timeout,code", [
    (True, 30, "PREVIEW_CANCELLED"),
    (False, 0, "PREVIEW_TIMEOUT"),
])
def test_preparation_obeys_cancellation_and_budget(engine, cancelled, timeout, code):
    data = synthetic_pdf("TIN: 000-111-222")
    document, findings = analyze(engine, data)
    with pytest.raises(PreviewError) as error:
        prepare_pdf_preview(data, findings, document=document, cancel_check=lambda: cancelled,
                            timeout_seconds=timeout)
    assert error.value.code == code


def decoded_page(preview, page_index=0):
    data = render_docx_page(preview, page_index)
    with Image.open(io.BytesIO(base64.b64decode(data.split(",", 1)[1]))) as image:
        return image.copy()


def assert_highlight_pixels(preview, viewport):
    plain = replace(preview, pdf_mapping=None)
    with decoded_page(plain) as before, decoded_page(preview) as after:
        assert before.size == after.size
        assert after.width <= 1001 and after.height <= 4097
        assert after.width * after.height < 4_010_000
        box = preview.pdf_mapping.rectangles[0].bbox
        scale = after.width / (viewport[2] - viewport[0])
        expected = (int((box[0] - viewport[0]) * scale), int((box[1] - viewport[1]) * scale),
                    int((box[2] - viewport[0]) * scale) + 1, int((box[3] - viewport[1]) * scale) + 1)
        with ImageChops.difference(before, after) as difference:
            assert difference.getbbox() == expected
        with after.crop(expected) as highlighted:
            colors = {color for _, color in highlighted.getcolors(highlighted.width * highlighted.height)}
            assert (255, 255, 175) in colors  # Translucent yellow on white.
            assert (80, 80, 0) in colors  # Printed black text is still distinguishable.


@pytest.mark.parametrize("page_size", [(612, 792), (1000, 1000), (300, 6000)])
def test_png_highlights_follow_actual_page_scale_and_stay_bounded(engine, page_size):
    stream = io.BytesIO()
    pdf = canvas.Canvas(stream, pagesize=page_size)
    pdf.setFont("Helvetica", 11)
    pdf.drawString(72, page_size[1] - 72, "TIN: 000-111-222")
    pdf.save()
    data = stream.getvalue()
    document, findings = analyze(engine, data)
    preview = prepare_pdf_preview(data, findings, document=document)
    assert len(preview.mapped_ids) == 1 and preview.unmapped_ids == ()
    assert_highlight_pixels(preview, (0, 0, *page_size))
    assert preview.pdf_bytes == data


def test_cropped_page_origin_and_hidden_finding_counts(engine):
    reader = PdfReader(io.BytesIO(synthetic_pdf("TIN: 000-111-222", "TIN: 000-111-222")))
    reader.pages[0].cropbox.lower_left = (36, 36)
    reader.pages[0].cropbox.upper_right = (576, 700)
    writer = PdfWriter()
    writer.add_page(reader.pages[0])
    stream = io.BytesIO()
    writer.write(stream)
    data = stream.getvalue()
    document, findings = analyze(engine, data)
    assert len(findings) == 2
    preview = prepare_pdf_preview(data, findings, document=document)
    assert preview.mapped_ids == (findings[1].finding_id,)
    assert preview.unmapped_ids == (findings[0].finding_id,)
    assert dict(preview.finding_pages) == {f.finding_id: 0 for f in findings}
    assert_highlight_pixels(preview, (36, 92, 576, 756))


def test_highlights_are_drawn_only_on_their_page(engine, tmp_path):
    stream = io.BytesIO()
    pdf = canvas.Canvas(stream, pagesize=(612, 792))
    pdf.drawString(72, 720, "Synthetic page one: TIN: 000-111-222")
    pdf.showPage()
    pdf.drawString(72, 720, "Synthetic page two without findings")
    pdf.save()
    data = stream.getvalue()
    document, findings = analyze(engine, data)
    preview = prepare_pdf_preview(data, findings, document=document)
    plain = replace(preview, pdf_mapping=None)
    with decoded_page(plain, 1) as before, decoded_page(preview, 1) as after:
        with ImageChops.difference(before, after) as difference:
            assert difference.getbbox() is None
    with decoded_page(preview) as image:
        output = tmp_path / "synthetic-highlighted-page.png"
        image.save(output)
        print(f"Synthetic output: {output}")


def test_wrapped_png_draws_each_segment_and_counts_findings_once(engine, tmp_path):
    data = (FIXTURES / "wrapped_identifiers.pdf").read_bytes()
    document, findings = analyze(engine, data)
    preview = prepare_pdf_preview(data, findings, document=document)
    assert preview.mapped_ids == tuple(f.finding_id for f in findings)
    assert preview.unmapped_ids == ()
    with decoded_page(preview) as after, decoded_page(replace(preview, pdf_mapping=None)) as before:
        with ImageChops.difference(before, after) as difference:
            with pdfplumber.open(io.BytesIO(data)) as pdf:
                scale = after.width / pdf.pages[0].width
            for rect in preview.pdf_mapping.rectangles:
                x0, top, x1, bottom = rect.bbox
                expected = (int(x0 * scale), int(top * scale), int(x1 * scale) + 1, int(bottom * scale) + 1)
                with difference.crop(expected) as segment:
                    assert segment.getbbox() is not None
                # Remove all expected segments; no other pixel should have changed.
                difference.paste((0, 0, 0), expected)
            assert difference.getbbox() is None
        output = tmp_path / "synthetic-wrapped-highlights.png"
        after.save(output)
        print(f"Synthetic wrapped output: {output}")


@pytest.mark.parametrize("fault", ["join_offset", "join_reason", "anchor", "missing_line", "order", "text"])
def test_uncertain_wrapped_unit_never_returns_partial_highlights(engine, fault):
    data = (FIXTURES / "wrapped_identifiers.pdf").read_bytes()
    document, findings = analyze(engine, data)
    unit = document.units[2]
    finding = findings[2]
    if fault == "join_offset":
        unit = replace(unit, soft_joins=(replace(unit.soft_joins[0], offset=1),))
    elif fault == "join_reason":
        unit = replace(unit, soft_joins=(replace(unit.soft_joins[0], reason="visual_line_wrap"),))
    elif fault == "anchor":
        unit = replace(unit, anchors=(unit.anchors[0], replace(unit.anchors[1], bbox=(0, 0, 1, 1))))
    elif fault == "missing_line":
        unit = replace(unit, anchors=unit.anchors[:1])
    elif fault == "order":
        unit = replace(unit, anchors=tuple(reversed(unit.anchors)))
    else:
        unit = replace(unit, text=unit.text.replace("1234-", "1234 "))
    changed = replace(document, units=tuple(unit if u.unit_id == unit.unit_id else u for u in document.units))
    result = mapping(data, changed, (finding,))
    assert result.rectangles == () and result.unmapped_ids == (finding.finding_id,)


def test_partly_cropped_wrapped_finding_is_fully_unmapped(engine):
    reader = PdfReader(FIXTURES / "wrapped_identifiers.pdf")
    # Keep the first physical PCN segment visible, but crop away its continuation.
    reader.pages[0].cropbox.lower_left = (0, 689)
    writer = PdfWriter()
    writer.add_page(reader.pages[0])
    stream = io.BytesIO()
    writer.write(stream)
    data = stream.getvalue()
    document, findings = analyze(engine, data)
    preview = prepare_pdf_preview(data, findings, document=document)
    assert findings[2].finding_id in preview.unmapped_ids
    assert all(r.finding_id != findings[2].finding_id for r in preview.pdf_mapping.rectangles)


def test_three_line_finding_maps_all_three_segments(engine):
    stream = io.BytesIO()
    pdf = canvas.Canvas(stream, pagesize=(110, 200))
    pdf.setFont("Helvetica", 11)
    for index, text in enumerate(("PCN: 1234-", "5678-9012-", "3456")):
        pdf.drawString(10, 170 - index * 15, text)
    pdf.save()
    data = stream.getvalue()
    document, findings = analyze(engine, data)
    assert len(findings) == 1
    preview = prepare_pdf_preview(data, findings, document=document)
    assert preview.mapped_ids == (findings[0].finding_id,)
    assert preview.unmapped_ids == () and len(preview.pdf_mapping.rectangles) == 3
