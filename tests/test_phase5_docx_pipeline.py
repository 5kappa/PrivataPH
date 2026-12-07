"""Phase 5 tests: production DOCX ingestion, coverage gates, and sanitized DOCX export."""

from __future__ import annotations

import hashlib
import io
import json
import logging
from pathlib import Path
import shutil
import zipfile

from lxml import etree
from pypdf import PdfReader
import pytest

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
    RelationshipKind,
    UnitKind,
    WarningSeverity,
    import_paste_text,
)
from privataph.documents.docx_adapter import import_docx_bytes, import_docx_file
from privataph.engine.models import SanitizedDocument, SanitizedUnit
from privataph.exporters import ExportError, ExportStatus, export_docx, strip_unicode_whitespace
from privataph.ui import build_direct_html

REPO_ROOT = Path(__file__).resolve().parent.parent
PHASE2_DIR = REPO_ROOT / "tests" / "fixtures" / "phase2_probes"
PHASE5_DIR = REPO_ROOT / "tests" / "fixtures" / "phase5_docx"

_SAFE_XML_PARSER = etree.XMLParser(
    resolve_entities=False,
    no_network=True,
    dtd_validation=False,
    load_dtd=False,
    huge_tree=False,
)


class _FakeDocxDialogProvider:
    def __init__(
        self,
        *,
        open_docx_path: Path | None = None,
        open_pdf_path: Path | None = None,
        open_txt_path: Path | None = None,
        save_docx_path: Path | None = None,
        save_pdf_path: Path | None = None,
        save_txt_path: Path | None = None,
        overwrite_ok: bool = False,
    ) -> None:
        self.open_docx_path = open_docx_path
        self.open_pdf_path = open_pdf_path
        self.open_txt_path = open_txt_path
        self.save_docx_path = save_docx_path
        self.save_pdf_path = save_pdf_path
        self.save_txt_path = save_txt_path
        self.overwrite_ok = overwrite_ok
        self.overwrite_prompted = False

    def open_txt_file(self) -> Path | None:
        return self.open_txt_path

    def open_pdf_file(self) -> Path | None:
        return self.open_pdf_path

    def open_docx_file(self) -> Path | None:
        return self.open_docx_path

    def open_file(self, file_filter: str = "all") -> Path | None:
        if file_filter == "docx":
            return self.open_docx_path
        if file_filter == "pdf":
            return self.open_pdf_path
        if file_filter == "txt":
            return self.open_txt_path
        return self.open_docx_path or self.open_pdf_path or self.open_txt_path

    def save_txt_file(self, suggested_name: str) -> Path | None:
        return self.save_txt_path

    def save_pdf_file(self, suggested_name: str) -> Path | None:
        return self.save_pdf_path

    def save_docx_file(self, suggested_name: str) -> Path | None:
        return self.save_docx_path

    def confirm_overwrite(self, filename: str) -> bool:
        self.overwrite_prompted = True
        return self.overwrite_ok


def _load_expectations() -> dict:
    return json.loads((PHASE5_DIR / "expectations.json").read_text(encoding="utf-8"))


def _make_minimal_docx_bytes(
    body_inner: str,
    *,
    include_xmlns_r: bool = True,
    extra_parts: dict[str, bytes | str] | None = None,
    content_types_override: str | None = None,
) -> bytes:
    ct = content_types_override or (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        "</Types>"
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="word/document.xml"/>'
        "</Relationships>"
    )
    ns_r = ' xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"' if include_xmlns_r else ""
    doc_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"{ns_r}>'
        f"<w:body>{body_inner}<w:sectPr/></w:body>"
        "</w:document>"
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", ct)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("word/document.xml", doc_xml)
        for name, content in (extra_parts or {}).items():
            zf.writestr(name, content)
    return buf.getvalue()


def test_docx_adapter_ordinary_split_runs_tables_and_phase2_probe() -> None:
    exp = _load_expectations()["ordinary_split_runs_and_tables"]
    doc = import_docx_file(PHASE5_DIR / exp["filename"], generation=5)

    assert doc.generation == 5
    assert doc.source_format is DocumentFormat.DOCX
    assert len(doc.units) == exp["expected_unit_count"]
    assert [u.text for u in doc.units] == exp["expected_texts"]
    assert list(doc.warnings) == exp["expected_warnings"]

    # Check container anchors and run-merge SoftJoins
    assert all(
        a.precision is AnchorPrecision.CONTAINER and a.container_id is not None
        for u in doc.units
        for a in u.anchors
    )
    assert doc.units[0].kind is UnitKind.PARAGRAPH
    assert [j.offset for j in doc.units[0].soft_joins] == [5, 8, 9]
    assert all(j.reason == "xml_run_merge" for j in doc.units[0].soft_joins)
    assert [j.offset for j in doc.units[2].soft_joins] == [6, 10, 14]

    # <w:br/> produces a hard LINE_BREAK separating "12345" and "67890"
    assert doc.units[3].text == "12345"
    assert doc.units[4].text == "67890"
    assert any(
        b.after_unit_id == doc.units[3].unit_id
        and b.before_unit_id == doc.units[4].unit_id
        and b.kind is BoundaryKind.LINE_BREAK
        for b in doc.boundaries
    )

    # Table cell counts, ROW_BREAK / CELL_BREAK, and ADJACENT_TABLE_LABEL relationships
    table_units = [u for u in doc.units if u.kind is UnitKind.TABLE_CELL]
    assert len(table_units) == exp["expected_table_cell_count"]
    assert len(doc.relationships) == exp["expected_relationship_count"]
    assert all(
        rel.kind is RelationshipKind.ADJACENT_TABLE_LABEL for rel in doc.relationships
    )
    # 3-column table row: col0 -> col1 is adjacent, col0 -> col2 is NOT linked
    rel_pairs = {(rel.source_unit_id, rel.target_unit_id) for rel in doc.relationships}
    t1_c0 = next(u for u in table_units if u.unit_id.startswith("t1_r0_c0_"))
    t1_c1 = next(u for u in table_units if u.unit_id.startswith("t1_r0_c1_"))
    t1_c2 = next(u for u in table_units if u.unit_id.startswith("t1_r0_c2_"))
    assert (t1_c0.unit_id, t1_c1.unit_id) in rel_pairs
    assert (t1_c0.unit_id, t1_c2.unit_id) not in rel_pairs

    # Verify Phase 2 ordinary_body_and_table.docx
    p2_doc = import_docx_file(PHASE2_DIR / "ordinary_body_and_table.docx")
    assert p2_doc.source_format is DocumentFormat.DOCX
    assert p2_doc.warnings == ()
    assert [u.text for u in p2_doc.units] == [
        "TIN: 000-111-222",
        "Applicant: Niño Santos",
        "PhilHealth PIN",
        "00-111111111-2",
        "Pag-IBIG MID",
        "0000-1111-2222",
    ]
    assert len(p2_doc.relationships) == 2

    # Verify resilience when <w:document> omits xmlns:r (docx2python 3.7.2 pitfall)
    no_r_bytes = _make_minimal_docx_bytes(
        "<w:p><w:r><w:t>TIN: 000-111-222</w:t></w:r></w:p>",
        include_xmlns_r=False,
    )
    no_r_doc = import_docx_bytes(no_r_bytes)
    assert [u.text for u in no_r_doc.units] == ["TIN: 000-111-222"]


def test_docx_adapter_eligibility_rejections_and_limits(tmp_path: Path) -> None:
    cases = [
        (PHASE5_DIR / "corrupt_malformed.docx", "DOCX_MALFORMED"),
        (PHASE5_DIR / "encrypted_ole2.docx", "DOCX_ENCRYPTED"),
        (PHASE5_DIR / "image_only.docx", "DOCX_IMAGE_ONLY"),
        (PHASE5_DIR / "macro_embedded.docx", "DOCX_MACRO_UNSUPPORTED"),
    ]
    for docx_path, expected_code in cases:
        with pytest.raises(DocumentImportError) as exc_info:
            import_docx_file(docx_path)
        assert exc_info.value.code == expected_code
        assert str(docx_path) not in exc_info.value.safe_message
        assert "000-111-222" not in exc_info.value.safe_message

    # Legacy .doc OLE2 WordDocument marker
    legacy_ole2 = (
        b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
        + (b"\x00" * 16)
        + "WordDocument".encode("utf-16-le")
    )
    with pytest.raises(DocumentImportError) as leg_err:
        import_docx_bytes(legacy_ole2)
    assert leg_err.value.code == "DOCX_LEGACY_DOC_UNSUPPORTED"

    # Empty body text -> DOCX_EMPTY_TEXT
    empty_bytes = _make_minimal_docx_bytes("<w:p/>")
    with pytest.raises(DocumentImportError) as empty_err:
        import_docx_bytes(empty_bytes)
    assert empty_err.value.code == "DOCX_EMPTY_TEXT"

    # Malformed XML inside valid ZIP -> DOCX_MALFORMED
    bad_xml_buf = io.BytesIO()
    with zipfile.ZipFile(bad_xml_buf, "w") as zf:
        zf.writestr("word/document.xml", b"<w:document><w:body><w:p>000-111-222")
    with pytest.raises(DocumentImportError) as bad_xml_err:
        import_docx_bytes(bad_xml_buf.getvalue())
    assert bad_xml_err.value.code == "DOCX_MALFORMED"
    assert "000-111-222" not in bad_xml_err.value.safe_message

    # Missing word/document.xml -> DOCX_MALFORMED
    missing_doc_buf = io.BytesIO()
    with zipfile.ZipFile(missing_doc_buf, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
    with pytest.raises(DocumentImportError) as missing_err:
        import_docx_bytes(missing_doc_buf.getvalue())
    assert missing_err.value.code == "DOCX_MALFORMED"

    # Encrypted ZIP entry flag bit -> DOCX_ENCRYPTED
    zip_enc_buf = io.BytesIO(_make_minimal_docx_bytes("<w:p><w:r><w:t>Hi</w:t></w:r></w:p>"))
    raw_enc = bytearray(zip_enc_buf.getvalue())
    # Set general purpose bit flag bit 0 (encrypted) in local file header (offset 6)
    raw_enc[6] |= 0x01
    cd_offset = raw_enc.find(b"PK\x01\x02")
    assert cd_offset != -1
    raw_enc[cd_offset + 8] |= 0x01
    with pytest.raises(DocumentImportError) as zenc_err:
        import_docx_bytes(bytes(raw_enc))
    assert zenc_err.value.code == "DOCX_ENCRYPTED"

    # Macro-enabled ContentType -> DOCX_MACRO_UNSUPPORTED
    macro_ct = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" '
        'ContentType="application/vnd.ms-word.document.macroEnabled.main+xml"/>'
        "</Types>"
    )
    with pytest.raises(DocumentImportError) as mct_err:
        import_docx_bytes(
            _make_minimal_docx_bytes(
                "<w:p><w:r><w:t>Hello</w:t></w:r></w:p>",
                content_types_override=macro_ct,
            )
        )
    assert mct_err.value.code == "DOCX_MACRO_UNSUPPORTED"

    # ZIP member count limit, expanded bytes limit, file byte limit, and cancellation
    ord_bytes = (PHASE5_DIR / "ordinary_split_runs_and_tables.docx").read_bytes()
    with pytest.raises(DocumentImportError) as mem_err:
        import_docx_bytes(ord_bytes, max_zip_members=2)
    assert mem_err.value.code == "DOCX_TOO_MANY_MEMBERS"

    with pytest.raises(DocumentImportError) as exp_err:
        import_docx_bytes(ord_bytes, max_expanded_bytes=200)
    assert exp_err.value.code == "DOCX_EXPANDED_TOO_LARGE"

    large_expanded = _make_minimal_docx_bytes(
        "<w:p><w:r><w:t>" + ("A" * 10_000) + "</w:t></w:r></w:p>"
    )
    with pytest.raises(DocumentImportError) as exp_err2:
        import_docx_bytes(large_expanded, max_expanded_bytes=2048)
    assert exp_err2.value.code == "DOCX_EXPANDED_TOO_LARGE"

    with pytest.raises(DocumentImportError) as byte_err:
        import_docx_file(PHASE5_DIR / "ordinary_split_runs_and_tables.docx", max_bytes=128)
    assert byte_err.value.code == "FILE_TOO_LARGE"

    with pytest.raises(DocumentImportCancelledError):
        import_docx_file(
            PHASE5_DIR / "ordinary_split_runs_and_tables.docx",
            cancel_check=lambda: True,
        )

    # Service-level rejection of .doc and .docm
    service = PrivataPHService()
    try:
        for ext in (".doc", ".docm"):
            dummy = tmp_path / f"sample{ext}"
            dummy.write_bytes(b"placeholder")
            with pytest.raises(ServiceError) as fmt_err:
                service.open_file_path(dummy)
            assert fmt_err.value.code == "UNSUPPORTED_FORMAT"
    finally:
        service.shutdown()


def test_docx_coverage_warnings_block_export(tmp_path: Path) -> None:
    service = PrivataPHService()
    try:
        # 1. Phase 2 unsupported_structures.docx -> header, footnotes, nested table (all BLOCKING)
        p2_unsup = import_docx_file(PHASE2_DIR / "unsupported_structures.docx")
        assert p2_unsup.has_blocking_warnings is True
        p2_codes = {w.code for w in p2_unsup.warnings}
        assert {
            "DOCX_UNSUPPORTED_HEADER",
            "DOCX_UNSUPPORTED_FOOTNOTES",
            "DOCX_NESTED_TABLE",
        }.issubset(p2_codes)
        assert all("----footnote" not in u.text for u in p2_unsup.units)

        # 2. Header, footer, comments, endnotes -> all BLOCKING
        st_hfc = service.open_file_path(PHASE5_DIR / "header_footer_comments.docx")
        service.wait_for_idle()
        rev_hfc = service.get_review(st_hfc.generation)
        assert rev_hfc["has_blocking_warnings"] is True
        hfc_codes = {w["code"] for w in rev_hfc["warnings"]}
        assert {
            "DOCX_UNSUPPORTED_HEADER",
            "DOCX_UNSUPPORTED_FOOTER",
            "DOCX_UNSUPPORTED_COMMENTS",
            "DOCX_UNSUPPORTED_ENDNOTES",
        }.issubset(hfc_codes)
        with pytest.raises(ServiceError) as blk_err:
            service.confirm_review(st_hfc.generation, [])
        assert blk_err.value.code == "BLOCKING_WARNINGS_PRESENT"

        # 3. Tracked changes -> BLOCKING DOCX_TRACKED_CHANGES
        rev_doc = import_docx_file(PHASE5_DIR / "tracked_changes.docx")
        assert rev_doc.has_blocking_warnings is True
        assert any(
            w.code == "DOCX_TRACKED_CHANGES" and w.severity is WarningSeverity.BLOCKING
            for w in rev_doc.warnings
        )

        # 4. Text box / drawing text -> BLOCKING DOCX_UNSUPPORTED_TEXTBOX
        tb_doc = import_docx_file(PHASE5_DIR / "textbox_drawing.docx")
        assert tb_doc.has_blocking_warnings is True
        assert any(
            w.code == "DOCX_UNSUPPORTED_TEXTBOX" and w.severity is WarningSeverity.BLOCKING
            for w in tb_doc.warnings
        )

        # 5. Embedded OLE objects, legacy form fields, content controls -> BLOCKING
        ole_doc = import_docx_bytes(
            _make_minimal_docx_bytes(
                "<w:p><w:r><w:t>Body text</w:t></w:r></w:p>",
                extra_parts={"word/embeddings/item1.bin": b"OLE-BIN"},
            )
        )
        assert any(
            w.code == "DOCX_UNSUPPORTED_EMBEDDINGS" and w.severity is WarningSeverity.BLOCKING
            for w in ole_doc.warnings
        )

        ff_doc = import_docx_bytes(
            _make_minimal_docx_bytes(
                "<w:p><w:r><w:t>Body text</w:t></w:r><w:r><w:fldChar w:fldCharType=\"begin\"><w:ffData/></w:fldChar></w:r></w:p>"
            )
        )
        assert any(
            w.code == "DOCX_UNSUPPORTED_FORM_FIELDS" and w.severity is WarningSeverity.BLOCKING
            for w in ff_doc.warnings
        )

        sdt_doc = import_docx_bytes(
            _make_minimal_docx_bytes(
                "<w:p><w:r><w:t>Body text</w:t></w:r></w:p>"
                "<w:sdt><w:sdtContent><w:p><w:r><w:t>Control 000-111-222</w:t></w:r></w:p></w:sdtContent></w:sdt>"
            )
        )
        assert any(
            w.code == "DOCX_UNSUPPORTED_CONTENT_CONTROLS" and w.severity is WarningSeverity.BLOCKING
            for w in sdt_doc.warnings
        )

        # 6. Unexamined embedded images block export even if acknowledged.
        image_path = PHASE5_DIR / "text_with_embedded_image.docx"
        image_doc = import_docx_file(image_path)
        assert any(
            w.code == "DOCX_EMBEDDED_IMAGES_NOT_INSPECTED"
            and w.severity is WarningSeverity.BLOCKING
            for w in image_doc.warnings
        )
        st_img = service.open_file_path(image_path)
        service.wait_for_idle()
        rev_img = service.get_review(st_img.generation)
        assert rev_img["has_blocking_warnings"] is True
        assert rev_img["acknowledgeable_warning_codes"] == []
        for acknowledgements in ([], ["DOCX_EMBEDDED_IMAGES_NOT_INSPECTED"]):
            with pytest.raises(ServiceError) as blocked:
                service.confirm_review(st_img.generation, acknowledgements)
            assert blocked.value.code == "BLOCKING_WARNINGS_PRESENT"
            for fmt in ("txt", "pdf", "docx"):
                destination = tmp_path / f"blocked.{fmt}"
                with pytest.raises(ServiceError) as export_error:
                    service.export_document(st_img.generation, fmt, destination)
                assert export_error.value.code == "REVIEW_NOT_CONFIRMED"
                assert not destination.exists()
    finally:
        service.shutdown()


def test_end_to_end_docx_workflow_raw_xml_leak_check_and_roundtrip_rescan(
    tmp_path: Path,
) -> None:
    exp = _load_expectations()["ordinary_split_runs_and_tables"]
    src_docx = tmp_path / "source_ordinary.docx"
    shutil.copyfile(PHASE5_DIR / exp["filename"], src_docx)
    src_sha_before = hashlib.sha256(src_docx.read_bytes()).hexdigest()

    dest_docx = tmp_path / "sanitized_ordinary.docx"
    dialogs = _FakeDocxDialogProvider(open_docx_path=src_docx, save_docx_path=dest_docx)
    service = PrivataPHService()
    bridge = PrivataPHBridge(service, dialogs)

    try:
        open_resp = bridge.open_file("docx")
        assert open_resp["ok"] is True
        gen = open_resp["generation"]
        service.wait_for_idle()

        status_resp = bridge.operation_status(gen)
        assert status_resp["data"]["state"] == OperationState.READY.value
        assert status_resp["data"]["finding_count"] == exp["expected_finding_count"]

        # Export blocked before review confirmation
        pre_export = bridge.export(gen, "docx")
        assert pre_export["ok"] is False
        assert pre_export["error"]["code"] == "REVIEW_NOT_CONFIRMED"

        review_resp = bridge.review(gen)
        assert review_resp["ok"] is True
        rev = review_resp["data"]
        assert rev["source_format"] == "docx"
        assert rev["summary"]["unit_count"] == exp["expected_unit_count"]
        assert rev["summary"]["table_cell_count"] == exp["expected_table_cell_count"]
        assert rev["summary"]["relationship_count"] == exp["expected_relationship_count"]
        assert rev["summary"]["finding_count"] == exp["expected_finding_count"]
        assert [f["classification"] for f in rev["findings"]] == exp[
            "expected_classifications"
        ]

        # Non-BMP emoji offset on unit 2 ("Ref: 📄000011112222")
        f_emoji = rev["findings"][1]
        assert f_emoji["start"] == 6
        assert f_emoji["end"] == 18
        assert f_emoji["utf16_start"] == 7
        assert f_emoji["utf16_end"] == 19
        assert f_emoji["classification"] == "OVERLAPPING_FORMATS"
        assert f_emoji["possible_pattern_ids"] == ["BIR_TIN", "PHILHEALTH_PIN", "PAGIBIG_MID"]

        # Adjacent table cell label resolves 12-digit ID while keeping all 3 possible types
        f_adj_tin = rev["findings"][2]
        assert f_adj_tin["classification"] == "BIR_TIN"
        assert f_adj_tin["evidence_codes"] == [
            "EXPLICIT_FIELD_LABEL",
            "ADJACENT_TABLE_LABEL",
        ]
        assert f_adj_tin["possible_pattern_ids"] == ["BIR_TIN", "PHILHEALTH_PIN", "PAGIBIG_MID"]

        # Confirm review & enforce source-path protection
        assert bridge.confirm_review(gen, [])["ok"] is True
        dialogs.save_docx_path = src_docx
        src_err = bridge.export(gen, "docx")
        assert src_err["ok"] is False
        assert src_err["error"]["code"] == "SOURCE_PATH_FORBIDDEN"

        # Non-destructive sanitized DOCX export
        dialogs.save_docx_path = dest_docx
        exp_resp = bridge.export(gen, "docx")
        assert exp_resp["ok"] is True
        assert exp_resp["data"]["state"] == "BUSY"
        service.wait_for_idle()
        receipt = bridge.operation_status(gen)["data"]["receipt"]
        assert receipt["status"] == ExportStatus.VERIFIED.value
        assert receipt["output_format"] == "docx"
        assert receipt["redaction_count"] == exp["expected_finding_count"]

        # Source file remains byte-for-byte unchanged and no temp files remain
        assert hashlib.sha256(src_docx.read_bytes()).hexdigest() == src_sha_before
        assert [p.name for p in tmp_path.glob(".privataph-tmp-*")] == []

        # Raw XML inspection of EVERY ZIP member in the exported .docx
        with zipfile.ZipFile(dest_docx, "r") as zf:
            member_names = sorted(zf.namelist())
            assert member_names == [
                "[Content_Types].xml",
                "_rels/.rels",
                "docProps/core.xml",
                "word/_rels/document.xml.rels",
                "word/document.xml",
            ]
            all_xml_text_blobs: list[str] = []
            for name in member_names:
                raw_part = zf.read(name)
                root = etree.fromstring(raw_part, parser=_SAFE_XML_PARSER)
                raw_decoded = raw_part.decode("utf-8")
                all_xml_text_blobs.append(raw_decoded)
                all_xml_text_blobs.append("".join(root.itertext()))
                for forbidden in exp["forbidden_substrings"]:
                    assert forbidden not in raw_decoded
                    assert forbidden not in "".join(root.itertext())

            doc_xml_text = zf.read("word/document.xml").decode("utf-8")
            assert "[REDACTED]" in doc_xml_text
            assert "&lt;tag&gt; &amp;" in doc_xml_text

        # Roundtrip re-scan of exported .docx through PrivataPH -> zero warnings, zero findings!
        reimported = import_docx_file(dest_docx, generation=99)
        assert reimported.warnings == ()
        assert any(u.kind is UnitKind.TABLE_CELL for u in reimported.units)
        assert any("[REDACTED]" in u.text for u in reimported.units)
        reimported_result = service.engine.analyze_document(reimported)
        assert reimported_result.findings == ()

        # Overwrite confirmation gate on existing destination
        dialogs.overwrite_ok = False
        refuse = bridge.export(gen, "docx")
        assert refuse["ok"] is True
        assert refuse["data"]["cancelled"] is True
        assert dialogs.overwrite_prompted is True

        # Session switching: opening a new file invalidates prior DOCX session & wipes prior state
        txt_switch = tmp_path / "switch.txt"
        txt_switch.write_text("Clean note without IDs", encoding="utf-8")
        dialogs.open_txt_path = txt_switch
        switch_resp = bridge.open_file("txt")
        assert switch_resp["ok"] is True
        gen2 = switch_resp["generation"]
        assert gen2 > gen
        service.wait_for_idle()
        stale_docx_rev = bridge.review(gen)
        assert stale_docx_rev["ok"] is False
        assert stale_docx_rev["error"]["code"] == "STALE_GENERATION"
        rev2 = bridge.review(gen2)
        assert rev2["ok"] is True
        assert rev2["data"]["source_format"] == "txt"
        assert rev2["data"]["summary"]["table_cell_count"] == 0
        assert rev2["data"]["summary"]["relationship_count"] == 0
        assert rev2["data"]["summary"]["finding_count"] == 0

        # Closing document invalidates gen2
        close_resp = bridge.close_document(gen2)
        assert close_resp["ok"] is True
        stale_rev2 = bridge.review(gen2)
        assert stale_rev2["ok"] is False
        assert stale_rev2["error"]["code"] == "STALE_GENERATION"
    finally:
        service.shutdown()


def test_cross_format_docx_exports_boundary_and_ui_controls(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    service = PrivataPHService()
    try:
        # 1. DOCX -> TXT (and Noto-unsupported emoji blocks PDF while TXT/DOCX succeed)
        st_docx = service.open_file_path(
            PHASE5_DIR / "ordinary_split_runs_and_tables.docx"
        )
        service.wait_for_idle()
        service.get_review(st_docx.generation)
        service.confirm_review(st_docx.generation, [])

        txt_out_path = tmp_path / "docx_to_txt.txt"
        service.export_document(st_docx.generation, "txt", txt_out_path)
        service.wait_for_idle()
        r_txt = service.operation_status(st_docx.generation).receipt
        assert r_txt is not None
        assert r_txt.status is ExportStatus.VERIFIED
        txt_content = txt_out_path.read_text(encoding="utf-8")
        assert service.engine.count_actionable_hits(txt_content) == 0
        assert "000-111-222" not in txt_content

        service.export_document(st_docx.generation, "pdf", tmp_path / "emoji_blocked.pdf")
        service.wait_for_idle()
        failed_export = service.operation_status(st_docx.generation)
        assert failed_export.state is OperationState.READY
        assert failed_export.error.code == "PDF_FONT_COVERAGE_UNSUPPORTED"
        assert failed_export.receipt is None

        # DOCX -> PDF on Noto-supported ordinary_body_and_table.docx
        st_p2 = service.open_file_path(PHASE2_DIR / "ordinary_body_and_table.docx")
        service.wait_for_idle()
        service.get_review(st_p2.generation)
        service.confirm_review(st_p2.generation, [])
        pdf_out_path = tmp_path / "docx_to_pdf.pdf"
        service.export_document(st_p2.generation, "pdf", pdf_out_path)
        service.wait_for_idle()
        r_pdf = service.operation_status(st_p2.generation).receipt
        assert r_pdf is not None
        assert r_pdf.status is ExportStatus.VERIFIED
        pdf_text = "\n".join((p.extract_text() or "") for p in PdfReader(str(pdf_out_path)).pages)
        assert service.engine.count_actionable_hits(pdf_text) == 0
        assert "000-111-222" not in pdf_text
        assert "00-111111111-2" not in pdf_text
        assert "0000-1111-2222" not in pdf_text

        # 2. Paste -> Sanitized DOCX
        st_paste = service.submit_text(
            "Applicant: José Niño\nTIN: 000-111-222\nMobile: +63 900 111 2222"
        )
        service.wait_for_idle()
        service.get_review(st_paste.generation)
        service.confirm_review(st_paste.generation, [])
        paste_docx = tmp_path / "paste_to_docx.docx"
        service.export_document(st_paste.generation, "docx", paste_docx)
        service.wait_for_idle()
        r_docx = service.operation_status(st_paste.generation).receipt
        assert r_docx is not None
        assert r_docx.status is ExportStatus.VERIFIED
        re_paste = import_docx_file(paste_docx)
        assert service.engine.analyze_document(re_paste).findings == ()

        # 3. SanitizedDocument-only boundary enforcement
        raw_norm = import_paste_text("TIN: 000-111-222")
        with pytest.raises(TypeError):
            export_docx(raw_norm, tmp_path / "bad.docx", rescan_fn=lambda _t: 0)  # type: ignore[arg-type]

        # 4. Illegal XML control char in SanitizedDocument raises DOCX_INVALID_XML_CHAR
        ctrl_doc = SanitizedDocument(
            generation=1,
            source_format=DocumentFormat.TXT,
            units=(
                SanitizedUnit(
                    unit_id="u0",
                    kind=UnitKind.LINE,
                    redacted_text="Bad control: \x07 [REDACTED]",
                ),
            ),
            redaction_count=1,
            catalog_version="1.0.1",
            catalog_hash="0" * 64,
            compiler_version="0.1.0",
        )
        with pytest.raises(ExportError) as ctrl_err:
            export_docx(ctrl_doc, tmp_path / "ctrl.docx", rescan_fn=lambda _t: 0)
        assert ctrl_err.value.code == "DOCX_INVALID_XML_CHAR"
        assert not (tmp_path / "ctrl.docx").exists()

        # 5. UI HTML exposes DOCX controls cleanly
        html = build_direct_html()
        assert 'id="btn-open-docx"' in html
        assert 'id="btn-export"' in html
        assert 'name="export-format" value="docx"' in html

        # 6. Zero raw PII in logs
        assert "000-111-222" not in caplog.text
        assert "+63 900 111 2222" not in caplog.text
    finally:
        service.shutdown()
