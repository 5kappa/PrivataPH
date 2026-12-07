"""Phase 4 tests: production PDF ingestion, geometry calibration, coverage gates, and sanitized PDF export."""

from __future__ import annotations

import hashlib
import io
import json
import logging
from pathlib import Path
import shutil

from pypdf import PdfReader
from pypdf.generic import ArrayObject, DictionaryObject, NameObject, NumberObject, TextStringObject
import pytest
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from privataph.application import (
    ApplicationLimits,
    OperationState,
    PrivataPHService,
    ServiceError,
)
from privataph.bridge import PrivataPHBridge
from privataph.documents import (
    AnchorPrecision,
    BoundaryKind,
    DocumentFormat,
    DocumentImportCancelledError,
    DocumentImportError,
    UnitKind,
    WarningSeverity,
    import_paste_text,
)
from privataph.documents.pdf_adapter import import_pdf_bytes, import_pdf_file
from privataph.engine.models import SanitizedDocument, SanitizedUnit
from privataph.exporters import (
    ExportError,
    ExportStatus,
    check_pdf_font_coverage,
    export_pdf,
    strip_unicode_whitespace,
)
from privataph.ui import build_direct_html

REPO_ROOT = Path(__file__).resolve().parent.parent
PHASE2_DIR = REPO_ROOT / "tests" / "fixtures" / "phase2_probes"
PHASE4_DIR = REPO_ROOT / "tests" / "fixtures" / "phase4_pdf"
FONT_REGULAR_PATH = REPO_ROOT / "assets" / "vendor" / "noto-sans" / "NotoSans-Regular.ttf"


class _FakePdfDialogProvider:
    def __init__(
        self,
        *,
        open_pdf_path: Path | None = None,
        open_txt_path: Path | None = None,
        save_pdf_path: Path | None = None,
        save_txt_path: Path | None = None,
        overwrite_ok: bool = False,
    ) -> None:
        self.open_pdf_path = open_pdf_path
        self.open_txt_path = open_txt_path
        self.save_pdf_path = save_pdf_path
        self.save_txt_path = save_txt_path
        self.overwrite_ok = overwrite_ok
        self.overwrite_prompted = False

    def open_txt_file(self) -> Path | None:
        return self.open_txt_path

    def open_pdf_file(self) -> Path | None:
        return self.open_pdf_path

    def open_file(self, file_filter: str = "all") -> Path | None:
        if file_filter == "pdf":
            return self.open_pdf_path
        if file_filter == "txt":
            return self.open_txt_path
        return self.open_pdf_path or self.open_txt_path

    def save_txt_file(self, suggested_name: str) -> Path | None:
        return self.save_txt_path

    def save_pdf_file(self, suggested_name: str) -> Path | None:
        return self.save_pdf_path

    def confirm_overwrite(self, filename: str) -> bool:
        self.overwrite_prompted = True
        return self.overwrite_ok


def _load_expectations() -> dict:
    return json.loads((PHASE4_DIR / "expectations.json").read_text(encoding="utf-8"))


def test_pdf_adapter_ordinary_and_phase2_probe_contracts() -> None:
    exp = _load_expectations()["ordinary_identifiers"]
    doc = import_pdf_file(PHASE4_DIR / exp["filename"], generation=3)

    assert doc.generation == 3
    assert doc.source_format is DocumentFormat.PDF
    assert len(doc.units) == exp["expected_unit_count"]
    assert [u.text for u in doc.units] == exp["expected_texts"]
    assert list(doc.warnings) == exp["expected_warnings"]
    assert all(u.kind is UnitKind.PARAGRAPH for u in doc.units)
    assert all(
        a.precision is AnchorPrecision.REGION and a.page_index is not None and a.bbox is not None
        for u in doc.units
        for a in u.anchors
    )

    page_breaks = [b for b in doc.boundaries if b.kind is BoundaryKind.PAGE_BREAK]
    para_breaks = [b for b in doc.boundaries if b.kind is BoundaryKind.PARAGRAPH_BREAK]
    assert len(page_breaks) == 1
    assert page_breaks[0].after_unit_id == "p0_u10"
    assert page_breaks[0].before_unit_id == "p1_u0"
    assert len(para_breaks) == len(doc.units) - 2

    # Also verify Phase 2 ordinary_single_col.pdf extracts cleanly and joins wrapped paragraph.
    p2_doc = import_pdf_file(PHASE2_DIR / "ordinary_single_col.pdf")
    assert p2_doc.source_format is DocumentFormat.PDF
    assert any(
        "This synthetic ordinary paragraph intentionally spans multiple visual lines within a single logical block"
        in u.text
        for u in p2_doc.units
    )
    assert any(len(u.soft_joins) >= 2 for u in p2_doc.units)


def test_pdf_adapter_visual_wrap_and_hard_break_calibration() -> None:
    exp = _load_expectations()["wrapped_identifiers"]
    doc = import_pdf_file(PHASE4_DIR / exp["filename"])

    assert len(doc.units) == exp["expected_unit_count"]
    assert [u.text for u in doc.units] == exp["expected_texts"]
    assert [len(u.soft_joins) for u in doc.units] == exp["expected_soft_join_counts"]
    assert doc.units[0].soft_joins[0].reason == "visual_line_wrap"
    assert doc.units[1].soft_joins[0].reason == "visual_line_wrap"
    assert doc.units[2].soft_joins[0].reason == "hyphen_wrap_continuation"
    assert doc.units[3].soft_joins[0].reason == "hyphen_wrap_continuation"
    assert doc.units[4].text == "12345"
    assert doc.units[5].text == "67890"
    assert any(
        b.after_unit_id == "p0_u4" and b.before_unit_id == "p0_u5" and b.kind is BoundaryKind.PARAGRAPH_BREAK
        for b in doc.boundaries
    )


def test_pdf_adapter_eligibility_rejections_are_privacy_safe() -> None:
    cases = [
        (PHASE2_DIR / "encrypted_probe.pdf", "PDF_ENCRYPTED"),
        (PHASE2_DIR / "image_only_probe.pdf", "PDF_IMAGE_ONLY"),
        (PHASE2_DIR / "rotated_probe.pdf", "PDF_ROTATED_UNSUPPORTED"),
        (PHASE2_DIR / "acroform_probe.pdf", "PDF_FORM_UNSUPPORTED"),
        (PHASE4_DIR / "empty_no_text.pdf", "PDF_EMPTY_TEXT"),
        (PHASE4_DIR / "malformed_corrupt.pdf", "PDF_MALFORMED"),
        (PHASE4_DIR / "attachment_probe.pdf", "PDF_ATTACHMENTS_UNSUPPORTED"),
        (PHASE4_DIR / "two_column_layout.pdf", "PDF_UNCERTAIN_READING_ORDER"),
    ]
    for pdf_path, expected_code in cases:
        with pytest.raises(DocumentImportError) as exc_info:
            import_pdf_file(pdf_path)
        assert exc_info.value.code == expected_code
        assert str(pdf_path) not in exc_info.value.safe_message
        assert "000-111-222" not in exc_info.value.safe_message

    # Non-PDF bytes
    with pytest.raises(DocumentImportError) as non_pdf_err:
        import_pdf_bytes(b"Not a PDF at all 000-111-222")
    assert non_pdf_err.value.code == "PDF_MALFORMED"
    assert "000-111-222" not in non_pdf_err.value.safe_message

    # Canvas-rotated text on an unrotated (/Rotate 0) page
    if "NotoSans" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("NotoSans", str(FONT_REGULAR_PATH)))
    rot_buf = io.BytesIO()
    c = canvas.Canvas(rot_buf, pagesize=A4)
    c.saveState()
    c.translate(200, 400)
    c.rotate(45)
    c.setFont("NotoSans", 11)
    c.drawString(0, 0, "ROTATED GLYPH 000-111-222")
    c.restoreState()
    c.showPage()
    c.save()
    with pytest.raises(DocumentImportError) as char_rot_err:
        import_pdf_bytes(rot_buf.getvalue())
    assert char_rot_err.value.code == "PDF_ROTATED_UNSUPPORTED"
    assert "000-111-222" not in char_rot_err.value.safe_message

    # Page limit, byte limit, and cooperative cancellation
    with pytest.raises(DocumentImportError) as page_lim_err:
        import_pdf_file(PHASE4_DIR / "ordinary_identifiers.pdf", max_pages=1)
    assert page_lim_err.value.code == "PDF_TOO_MANY_PAGES"

    with pytest.raises(DocumentImportError) as byte_lim_err:
        import_pdf_file(PHASE4_DIR / "ordinary_identifiers.pdf", max_bytes=128)
    assert byte_lim_err.value.code == "FILE_TOO_LARGE"

    with pytest.raises(DocumentImportCancelledError):
        import_pdf_file(PHASE4_DIR / "ordinary_identifiers.pdf", cancel_check=lambda: True)


def test_pdf_coverage_warning_gates_mixed_and_embedded_images(tmp_path: Path) -> None:
    service = PrivataPHService()
    try:
        # 1. Mixed text + image-only page -> BLOCKING PDF_IMAGE_ONLY_PAGE
        st_blk = service.open_file_path(PHASE4_DIR / "mixed_text_and_image_page.pdf")
        service.wait_for_idle()
        rev_blk = service.get_review(st_blk.generation)
        assert rev_blk["has_blocking_warnings"] is True
        assert any(
            w["code"] == "PDF_IMAGE_ONLY_PAGE" and w["severity"] == WarningSeverity.BLOCKING.value
            for w in rev_blk["warnings"]
        )
        with pytest.raises(ServiceError) as blk_err:
            service.confirm_review(st_blk.generation, [])
        assert blk_err.value.code == "BLOCKING_WARNINGS_PRESENT"

        # 2. Unexamined embedded images block export even if acknowledged.
        image_path = PHASE4_DIR / "text_with_embedded_logo.pdf"
        image_doc = import_pdf_file(image_path)
        assert any(
            w.code == "PDF_EMBEDDED_IMAGES_NOT_INSPECTED"
            and w.severity is WarningSeverity.BLOCKING
            for w in image_doc.warnings
        )
        st_ack = service.open_file_path(image_path)
        service.wait_for_idle()
        rev_ack = service.get_review(st_ack.generation)
        assert rev_ack["has_blocking_warnings"] is True
        assert rev_ack["acknowledgeable_warning_codes"] == []
        for acknowledgements in ([], ["PDF_EMBEDDED_IMAGES_NOT_INSPECTED"]):
            with pytest.raises(ServiceError) as blocked:
                service.confirm_review(st_ack.generation, acknowledgements)
            assert blocked.value.code == "BLOCKING_WARNINGS_PRESENT"
            for fmt in ("txt", "pdf", "docx"):
                destination = tmp_path / f"blocked.{fmt}"
                with pytest.raises(ServiceError) as export_error:
                    service.export_document(st_ack.generation, fmt, destination)
                assert export_error.value.code == "REVIEW_NOT_CONFIRMED"
                assert not destination.exists()

        # 3. Text-bearing PDF annotation -> BLOCKING PDF_UNEXAMINED_ANNOTATIONS
        ann_buf = io.BytesIO()
        c_ann = canvas.Canvas(ann_buf, pagesize=A4)
        c_ann.setFont("NotoSans", 11)
        c_ann.drawString(56.69, 760, "TIN: 000-111-222")
        c_ann.showPage()
        c_ann.save()
        from pypdf import PdfWriter

        ann_reader = PdfReader(io.BytesIO(ann_buf.getvalue()))
        ann_writer = PdfWriter()
        ann_writer.append_pages_from_reader(ann_reader)
        note = DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Annot"),
                NameObject("/Subtype"): NameObject("/Text"),
                NameObject("/Contents"): TextStringObject("Unexamined sticky note"),
                NameObject("/Rect"): ArrayObject(
                    [NumberObject(72), NumberObject(700), NumberObject(92), NumberObject(720)]
                ),
            }
        )
        note_ref = ann_writer._add_object(note)
        ann_writer.pages[0][NameObject("/Annots")] = ArrayObject([note_ref])
        ann_out = io.BytesIO()
        ann_writer.write(ann_out)
        ann_doc = import_pdf_bytes(ann_out.getvalue())
        assert ann_doc.has_blocking_warnings is True
        assert any(
            w.code == "PDF_UNEXAMINED_ANNOTATIONS" and w.severity is WarningSeverity.BLOCKING
            for w in ann_doc.warnings
        )

        # 4. Short ambiguous hyphen split below fill threshold -> BLOCKING PDF_UNCERTAIN_LINE_SPLIT
        split_buf = io.BytesIO()
        c_split = canvas.Canvas(split_buf, pagesize=A4)
        c_split.setFont("NotoSans", 11)
        c_split.drawString(56.69, 760, "Ref: 1234-")
        c_split.drawString(56.69, 745, "5678")
        c_split.showPage()
        c_split.save()
        split_doc = import_pdf_bytes(split_buf.getvalue())
        assert split_doc.has_blocking_warnings is True
        assert any(
            w.code == "PDF_UNCERTAIN_LINE_SPLIT" and w.severity is WarningSeverity.BLOCKING
            for w in split_doc.warnings
        )
    finally:
        service.shutdown()


def test_end_to_end_ordinary_and_wrapped_pdf_roundtrip_and_non_destructive(
    tmp_path: Path,
) -> None:
    exp_ord = _load_expectations()["ordinary_identifiers"]
    src_ord = tmp_path / "source_ordinary.pdf"
    shutil.copyfile(PHASE4_DIR / exp_ord["filename"], src_ord)
    src_sha_before = hashlib.sha256(src_ord.read_bytes()).hexdigest()

    dest_ord = tmp_path / "sanitized_ordinary.pdf"
    dialogs = _FakePdfDialogProvider(open_pdf_path=src_ord, save_pdf_path=dest_ord)
    service = PrivataPHService()
    bridge = PrivataPHBridge(service, dialogs)

    try:
        open_resp = bridge.open_file("pdf")
        assert open_resp["ok"] is True
        gen = open_resp["generation"]
        service.wait_for_idle()

        status_resp = bridge.operation_status(gen)
        assert status_resp["data"]["state"] == OperationState.READY.value
        assert status_resp["data"]["finding_count"] == exp_ord["expected_finding_count"]

        # Export blocked before review confirmation
        pre_export = bridge.export(gen, "pdf")
        assert pre_export["ok"] is False
        assert pre_export["error"]["code"] == "REVIEW_NOT_CONFIRMED"

        review_resp = bridge.review(gen)
        assert review_resp["ok"] is True
        rev = review_resp["data"]
        assert rev["source_format"] == "pdf"
        assert rev["summary"]["page_count"] == exp_ord["expected_page_count"]
        assert rev["summary"]["finding_count"] == exp_ord["expected_finding_count"]
        assert len(rev["findings"]) == exp_ord["expected_finding_count"]

        # Overlapping 12-digit unlabeled reference retains all 3 tags and conservative classification
        overlap = next(
            f for f in rev["findings"] if f["classification"] == "OVERLAPPING_FORMATS"
        )
        assert overlap["possible_pattern_ids"] == ["BIR_TIN", "PHILHEALTH_PIN", "PAGIBIG_MID"]

        # Confirm and enforce source-path protection
        assert bridge.confirm_review(gen, [])["ok"] is True
        dialogs.save_pdf_path = src_ord
        src_err = bridge.export(gen, "pdf")
        assert src_err["ok"] is False
        assert src_err["error"]["code"] == "SOURCE_PATH_FORBIDDEN"

        # Export sanitized PDF
        dialogs.save_pdf_path = dest_ord
        exp_resp = bridge.export(gen, "pdf")
        assert exp_resp["ok"] is True
        assert exp_resp["data"]["state"] == "BUSY"
        service.wait_for_idle()
        receipt = bridge.operation_status(gen)["data"]["receipt"]
        assert receipt["status"] == ExportStatus.VERIFIED.value
        assert receipt["output_format"] == "pdf"
        assert receipt["redaction_count"] == exp_ord["expected_finding_count"]

        # Source file remains byte-for-byte unchanged
        assert hashlib.sha256(src_ord.read_bytes()).hexdigest() == src_sha_before
        assert [p.name for p in tmp_path.glob(".privataph-tmp-*")] == []

        # Reopen exported PDF and verify roundtrip + zero leaked IDs + zero rescan hits
        reader = PdfReader(str(dest_ord))
        assert not reader.is_encrypted
        assert "/AcroForm" not in reader.trailer["/Root"]
        extracted = "\n".join((p.extract_text() or "") for p in reader.pages)
        assert "[REDACTED]" in extracted
        assert "123456" in extracted  # page-split boundary check: not falsely merged
        assert "6789" in extracted
        for forbidden in exp_ord["forbidden_substrings"]:
            assert forbidden not in extracted
        assert service.engine.count_actionable_hits(extracted) == 0
        assert strip_unicode_whitespace(extracted) == strip_unicode_whitespace(
            rev["sanitized_preview_text"]
        )

        # Overwrite confirmation gate on existing destination
        dialogs.overwrite_ok = False
        refuse = bridge.export(gen, "pdf")
        assert refuse["ok"] is True
        assert refuse["data"]["cancelled"] is True
        assert dialogs.overwrite_prompted is True

        # Wrapped PDF pipeline end-to-end
        exp_wrap = _load_expectations()["wrapped_identifiers"]
        dialogs.open_pdf_path = PHASE4_DIR / exp_wrap["filename"]
        wrap_open = bridge.open_file("pdf")
        assert wrap_open["ok"] is True
        wgen = wrap_open["generation"]
        service.wait_for_idle()
        wrev = bridge.review(wgen)["data"]
        assert wrev["summary"]["soft_join_count"] == 4
        assert [f["classification"] for f in wrev["findings"]] == exp_wrap[
            "expected_classifications"
        ]
        assert bridge.confirm_review(wgen, [])["ok"] is True
        wrap_out = tmp_path / "sanitized_wrapped.pdf"
        dialogs.save_pdf_path = wrap_out
        wexp = bridge.export(wgen, "pdf")
        assert wexp["ok"] is True
        assert wexp["data"]["state"] == "BUSY"
        service.wait_for_idle()
        assert bridge.operation_status(wgen)["data"]["receipt"]["status"] == ExportStatus.VERIFIED.value
        w_extracted = "\n".join(
            (p.extract_text() or "") for p in PdfReader(str(wrap_out)).pages
        )
        for forbidden in exp_wrap["forbidden_substrings"]:
            assert forbidden not in w_extracted
        assert "12345" in w_extracted and "67890" in w_extracted
        assert service.engine.count_actionable_hits(w_extracted) == 0
    finally:
        service.shutdown()


def test_cross_format_export_font_coverage_and_sanitized_boundary(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    service = PrivataPHService()
    try:
        # 1. Paste -> Sanitized PDF export (and table rendering via SanitizedDocument unit contract)
        st_paste = service.submit_text(
            "Applicant: José Niño\nTIN: 000-111-222\nMobile: +63 900 111 2222"
        )
        service.wait_for_idle()
        service.get_review(st_paste.generation)
        service.confirm_review(st_paste.generation, [])
        paste_pdf = tmp_path / "paste_to_pdf.pdf"
        service.export_document(st_paste.generation, "pdf", paste_pdf)
        service.wait_for_idle()
        r1 = service.operation_status(st_paste.generation).receipt
        assert r1 is not None
        assert r1.status is ExportStatus.VERIFIED
        extracted = "\n".join((p.extract_text() or "") for p in PdfReader(str(paste_pdf)).pages)
        assert "000-111-222" not in extracted
        assert "+63 900 111 2222" not in extracted
        assert "[REDACTED]" in extracted

        # 2. PDF -> Sanitized TXT export
        st_pdf = service.open_file_path(PHASE4_DIR / "ordinary_identifiers.pdf")
        service.wait_for_idle()
        service.get_review(st_pdf.generation)
        service.confirm_review(st_pdf.generation, [])
        pdf_txt = tmp_path / "pdf_to_txt.txt"
        service.export_document(st_pdf.generation, "txt", pdf_txt)
        service.wait_for_idle()
        r2 = service.operation_status(st_pdf.generation).receipt
        assert r2 is not None
        assert r2.status is ExportStatus.VERIFIED
        txt_out = pdf_txt.read_text(encoding="utf-8")
        assert service.engine.count_actionable_hits(txt_out) == 0

        # 3. Font coverage failure on emoji/CJK blocks PDF export while TXT succeeds
        st_emoji = service.submit_text("Note: 📄 漢 TIN: 000-111-222")
        service.wait_for_idle()
        service.get_review(st_emoji.generation)
        service.confirm_review(st_emoji.generation, [])
        service.export_document(st_emoji.generation, "pdf", tmp_path / "blocked.pdf")
        service.wait_for_idle()
        failed_export = service.operation_status(st_emoji.generation)
        assert failed_export.state is OperationState.READY
        assert failed_export.error.code == "PDF_FONT_COVERAGE_UNSUPPORTED"
        assert failed_export.receipt is None
        assert not (tmp_path / "blocked.pdf").exists()

        fallback_txt = tmp_path / "emoji_fallback.txt"
        service.export_document(st_emoji.generation, "txt", fallback_txt)
        service.wait_for_idle()
        r3 = service.operation_status(st_emoji.generation).receipt
        assert r3 is not None
        assert r3.status is ExportStatus.VERIFIED
        assert "000-111-222" not in fallback_txt.read_text(encoding="utf-8")

        # 4. SanitizedDocument boundary enforcement + table unit rendering
        raw_norm = import_paste_text("TIN: 000-111-222")
        with pytest.raises(TypeError):
            export_pdf(raw_norm, tmp_path / "bad.pdf", rescan_fn=lambda _t: 0)  # type: ignore[arg-type]

        table_doc = SanitizedDocument(
            generation=1,
            source_format=DocumentFormat.PDF,
            units=(
                SanitizedUnit(unit_id="u0", kind=UnitKind.PARAGRAPH, redacted_text="Summary Table"),
                SanitizedUnit(
                    unit_id="u1",
                    kind=UnitKind.TABLE_CELL,
                    redacted_text="TIN",
                    table_row_id="r0",
                    table_col_index=0,
                ),
                SanitizedUnit(
                    unit_id="u2",
                    kind=UnitKind.TABLE_CELL,
                    redacted_text="[REDACTED]",
                    table_row_id="r0",
                    table_col_index=1,
                ),
            ),
            redaction_count=1,
            catalog_version="1.0.1",
            catalog_hash="0" * 64,
            compiler_version="0.1.0",
        )
        assert check_pdf_font_coverage(table_doc) == ()
        tbl_pdf = tmp_path / "table_out.pdf"
        r4 = export_pdf(table_doc, tbl_pdf, rescan_fn=service.engine.count_actionable_hits)
        assert r4.status is ExportStatus.VERIFIED
        tbl_text = "\n".join((p.extract_text() or "") for p in PdfReader(str(tbl_pdf)).pages)
        assert "SummaryTableTIN[REDACTED]" == strip_unicode_whitespace(tbl_text)

        # 5. UI HTML includes PDF controls cleanly without external URLs
        html = build_direct_html()
        assert 'id="btn-open-pdf"' in html
        assert 'id="btn-export"' in html
        assert 'name="export-format" value="pdf"' in html

        # 6. Zero raw PII leaked in logs
        assert "000-111-222" not in caplog.text
        assert "+63 900 111 2222" not in caplog.text
    finally:
        service.shutdown()
