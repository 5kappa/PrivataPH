"""Phase 6 tests: measured admission limits, cooperative cancellation, security/privacy audit, and offline demo kit rehearsal."""

from __future__ import annotations

import ast
import hashlib
import io
import json
import logging
from pathlib import Path
import threading
import time
import zipfile

from lxml import etree
from pypdf import PdfReader
import pytest
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from privataph.application import (
    ApplicationLimits,
    OperationStage,
    OperationState,
    PrivataPHService,
    ServiceError,
)
from privataph.bridge import PrivataPHBridge
from privataph.documents import (
    BoundaryKind,
    DocumentFormat,
    DocumentImportCancelledError,
    DocumentImportError,
    RelationshipKind,
    UnitKind,
    import_paste_text,
    import_txt_bytes,
)
from privataph.documents.docx_adapter import import_docx_bytes, import_docx_file
from privataph.documents.pdf_adapter import import_pdf_bytes, import_pdf_file
from privataph.exporters import ExportStatus, strip_unicode_whitespace
from privataph.ui import build_direct_html

REPO_ROOT = Path(__file__).resolve().parent.parent
DEMO_DIR = REPO_ROOT / "demo_kit"
UI_ASSETS_DIR = REPO_ROOT / "privataph" / "ui" / "assets"
CYTOSCAPE_JS = REPO_ROOT / "assets" / "vendor" / "cytoscape" / "cytoscape.min.js"
FONT_REGULAR = REPO_ROOT / "assets" / "vendor" / "noto-sans" / "NotoSans-Regular.ttf"

EXPECTED_BRIDGE_METHODS = [
    "automaton_view",
    "cancel",
    "catalog_summary",
    "close_document",
    "confirm_review",
    "docx_preview",
    "docx_preview_page",
    "export",
    "open_file",
    "operation_status",
    "review",
    "submit_text",
    "trace",
]

_SAFE_XML_PARSER = etree.XMLParser(
    resolve_entities=False,
    no_network=True,
    dtd_validation=False,
    load_dtd=False,
    huge_tree=False,
)


class _DemoDialogProvider:
    def __init__(
        self,
        *,
        open_txt_path: Path | None = None,
        open_pdf_path: Path | None = None,
        open_docx_path: Path | None = None,
        save_txt_path: Path | None = None,
        save_pdf_path: Path | None = None,
        save_docx_path: Path | None = None,
        overwrite_ok: bool = False,
    ) -> None:
        self.open_txt_path = open_txt_path
        self.open_pdf_path = open_pdf_path
        self.open_docx_path = open_docx_path
        self.save_txt_path = save_txt_path
        self.save_pdf_path = save_pdf_path
        self.save_docx_path = save_docx_path
        self.overwrite_ok = overwrite_ok
        self.overwrite_prompted = False

    def open_txt_file(self) -> Path | None:
        return self.open_txt_path

    def open_pdf_file(self) -> Path | None:
        return self.open_pdf_path

    def open_docx_file(self) -> Path | None:
        return self.open_docx_path

    def open_file(self, file_filter: str = "all") -> Path | None:
        if file_filter == "txt":
            return self.open_txt_path
        if file_filter == "pdf":
            return self.open_pdf_path
        if file_filter == "docx":
            return self.open_docx_path
        return self.open_txt_path or self.open_pdf_path or self.open_docx_path

    def save_txt_file(self, suggested_name: str) -> Path | None:
        return self.save_txt_path

    def save_pdf_file(self, suggested_name: str) -> Path | None:
        return self.save_pdf_path

    def save_docx_file(self, suggested_name: str) -> Path | None:
        return self.save_docx_path

    def confirm_overwrite(self, filename: str) -> bool:
        self.overwrite_prompted = True
        return self.overwrite_ok


def _make_pdf_bytes(n_pages: int, *, rows_per_page: int = 12) -> bytes:
    if "NotoSans" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("NotoSans", str(FONT_REGULAR)))
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    for p in range(n_pages):
        c.setFont("NotoSans", 11)
        y = 770.0
        for r in range(rows_per_page):
            idx = p * rows_per_page + r
            if r % 4 == 0:
                line = f"Page {p + 1} Row {r + 1}: TIN: 000-111-{idx % 1000:03d}"
            else:
                line = f"Page {p + 1} Row {r + 1}: Synthetic ordinary text line."
            c.drawString(56.7, y, line)
            y -= 26.0
        c.showPage()
    c.save()
    return buf.getvalue()


def _make_docx_bytes(
    n_paras: int,
    *,
    extra_members: int = 0,
    pad_chars: int = 0,
) -> bytes:
    pad = "A" * pad_chars
    body = "".join(
        f"<w:p><w:r><w:t>Line {i}: clean synthetic content{pad}</w:t></w:r></w:p>"
        for i in range(n_paras)
    )
    ct = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        "</Types>"
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="word/document.xml"/>'
        "</Relationships>"
    )
    doc_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f"<w:body>{body}<w:sectPr/></w:document>"
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", ct)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("word/document.xml", doc_xml)
        for m in range(extra_members):
            zf.writestr(f"customXml/item{m}.xml", b"<x/>")
    return buf.getvalue()


def test_measured_admission_limits_and_over_limit_rejections(tmp_path: Path) -> None:
    """Verify measured ApplicationLimits and clean rejection across every configured bound."""
    default_limits = ApplicationLimits()
    assert default_limits.is_measured is True
    assert default_limits.max_source_bytes == 5 * 1024 * 1024
    assert default_limits.max_paste_chars == 500_000
    assert default_limits.max_extracted_chars == 500_000
    assert default_limits.max_units == 10_000
    assert default_limits.max_pdf_pages == 50
    assert default_limits.max_pdf_objects == 25_000
    assert default_limits.max_docx_zip_members == 500
    assert default_limits.max_docx_expanded_bytes == 15 * 1024 * 1024
    assert default_limits.max_findings == 5_000
    assert default_limits.max_processing_seconds == 30.0

    # Use tight custom ApplicationLimits so every boundary executes in milliseconds
    tight = ApplicationLimits(
        max_source_bytes=2_048,
        max_paste_chars=300,
        max_extracted_chars=250,
        max_units=8,
        max_pdf_pages=2,
        max_pdf_objects=20,
        max_docx_zip_members=4,
        max_docx_expanded_bytes=2_000,
        max_findings=3,
        max_processing_seconds=10.0,
    )
    service = PrivataPHService(limits=tight)
    try:
        summary = service.catalog_summary()
        assert summary["limits"]["max_processing_seconds"] == 10.0
        assert summary["limits"]["max_pdf_pages"] == 2

        # 1. Preflight paste limit (> max_paste_chars)
        with pytest.raises(ServiceError) as paste_err:
            service.submit_text("000-111-222 " + ("X" * 300))
        assert paste_err.value.code == "INPUT_TOO_LARGE"
        assert "000-111-222" not in paste_err.value.safe_message

        # 2. Preflight file byte limit (> max_source_bytes) for TXT, PDF, DOCX
        for ext in (".txt", ".pdf", ".docx"):
            big_file = tmp_path / f"big{ext}"
            big_file.write_bytes(b"X" * 2_049)
            with pytest.raises(ServiceError) as byte_err:
                service.open_file_path(big_file)
            assert byte_err.value.code == "FILE_TOO_LARGE"
            assert str(big_file) not in byte_err.value.safe_message

        # 3. Worker-stage unit limit (> max_units = 8) without leaking partial state
        many_lines = tmp_path / "many_lines.txt"
        many_lines.write_text("\n".join(["TIN: 000-111-222"] + ["clean"] * 8), encoding="utf-8")
        st_units = service.open_file_path(many_lines)
        service.wait_for_idle()
        res_units = service.operation_status(st_units.generation)
        assert res_units.state is OperationState.FAILED
        assert res_units.error is not None and res_units.error.code == "TOO_MANY_UNITS"
        with pytest.raises(ServiceError) as not_ready:
            service.get_review(st_units.generation)
        assert not_ready.value.code == "DOCUMENT_NOT_READY"

        # 4. Extracted char limit (> max_extracted_chars = 250) on paste
        st_chars = service.submit_text("TIN: 000-111-222 " + ("Z" * 250))
        service.wait_for_idle()
        res_chars = service.operation_status(st_chars.generation)
        assert res_chars.state is OperationState.FAILED
        assert res_chars.error is not None and res_chars.error.code == "INPUT_TOO_LARGE"

        # 5. Findings limit (> max_findings = 3)
        st_find = service.submit_text(
            "000-111-222 000-111-223 000-111-224 000-111-225"
        )
        service.wait_for_idle()
        res_find = service.operation_status(st_find.generation)
        assert res_find.state is OperationState.FAILED
        assert res_find.error is not None and res_find.error.code == "LIMIT_EXCEEDED"

        # 6. PDF page limit (> max_pdf_pages = 2) and object limit (> max_pdf_objects = 20)
        large_service = PrivataPHService(
            limits=ApplicationLimits(max_pdf_pages=2, max_pdf_objects=25_000)
        )
        try:
            pdf_3p = tmp_path / "three_pages.pdf"
            pdf_3p.write_bytes(_make_pdf_bytes(3, rows_per_page=2))
            st_pdf_p = large_service.open_file_path(pdf_3p)
            large_service.wait_for_idle()
            res_pdf_p = large_service.operation_status(st_pdf_p.generation)
            assert res_pdf_p.state is OperationState.FAILED
            assert res_pdf_p.error is not None and res_pdf_p.error.code == "PDF_TOO_MANY_PAGES"

            # Object cap via tight service
            obj_service = PrivataPHService(limits=ApplicationLimits(max_pdf_objects=5))
            try:
                pdf_1p = tmp_path / "one_page.pdf"
                pdf_1p.write_bytes(_make_pdf_bytes(1, rows_per_page=2))
                st_obj = obj_service.open_file_path(pdf_1p)
                obj_service.wait_for_idle()
                res_obj = obj_service.operation_status(st_obj.generation)
                assert res_obj.state is OperationState.FAILED
                assert res_obj.error is not None and res_obj.error.code == "PDF_TOO_MANY_OBJECTS"
            finally:
                obj_service.shutdown()
        finally:
            large_service.shutdown()

        # 7. DOCX ZIP member limit and expanded bytes limit
        docx_service = PrivataPHService(
            limits=ApplicationLimits(max_docx_zip_members=4, max_docx_expanded_bytes=2_000)
        )
        try:
            docx_members = tmp_path / "many_members.docx"
            docx_members.write_bytes(_make_docx_bytes(1, extra_members=3))  # 6 entries > 4
            st_dm = docx_service.open_file_path(docx_members)
            docx_service.wait_for_idle()
            res_dm = docx_service.operation_status(st_dm.generation)
            assert res_dm.state is OperationState.FAILED
            assert res_dm.error is not None and res_dm.error.code == "DOCX_TOO_MANY_MEMBERS"

            docx_exp = tmp_path / "big_expanded.docx"
            docx_exp.write_bytes(_make_docx_bytes(1, pad_chars=3_000))  # > 2,000 expanded
            st_de = docx_service.open_file_path(docx_exp)
            docx_service.wait_for_idle()
            res_de = docx_service.operation_status(st_de.generation)
            assert res_de.state is OperationState.FAILED
            assert res_de.error is not None and res_de.error.code == "DOCX_EXPANDED_TOO_LARGE"
        finally:
            docx_service.shutdown()

        # 8. Processing time budget exceeded (deadline=0.0 -> PROCESSING_TIMEOUT / LIMIT_EXCEEDED)
        timeout_service = PrivataPHService(limits=ApplicationLimits(max_processing_seconds=-1.0))
        try:
            st_to = timeout_service.submit_text("TIN: 000-111-222")
            timeout_service.wait_for_idle()
            res_to = timeout_service.operation_status(st_to.generation)
            assert res_to.state is OperationState.FAILED
            assert res_to.error is not None and res_to.error.code in (
                "PROCESSING_TIMEOUT",
                "LIMIT_EXCEEDED",
            )
        finally:
            timeout_service.shutdown()

        # 9. Clean recovery after multiple rejections on the same service
        ok_st = service.submit_text("TIN: 000-111-222")
        service.wait_for_idle()
        rev_ok = service.get_review(ok_st.generation)
        assert rev_ok["summary"]["finding_count"] == 1
    finally:
        service.shutdown()


def test_cooperative_cancellation_on_large_pdf_and_paste_inputs(tmp_path: Path) -> None:
    """Verify cancel() transitions cleanly CANCELLING -> IDLE without leaking partial state."""
    service = PrivataPHService()
    try:
        # 1. Cancel a larger multi-page PDF mid-flight
        pdf_path = tmp_path / "large_cancel.pdf"
        pdf_path.write_bytes(_make_pdf_bytes(25, rows_per_page=25))

        st = service.open_file_path(pdf_path)
        old_gen = st.generation
        time.sleep(0.08)
        cancel_status = service.cancel(old_gen)
        assert cancel_status.generation > old_gen
        assert cancel_status.state in (OperationState.CANCELLING, OperationState.IDLE)

        service.wait_for_idle(timeout=30.0)
        after_status = service.operation_status(cancel_status.generation)
        assert after_status.state is OperationState.IDLE
        assert after_status.stage is OperationStage.CANCELLED
        assert after_status.finding_count == 0
        assert after_status.unit_count == 0
        assert after_status.cancelling is False

        with pytest.raises(ServiceError) as stale_err:
            service.get_review(old_gen)
        assert stale_err.value.code == "STALE_GENERATION"

        # 2. Cancel a large Paste input mid-flight
        large_paste = "\n".join(
            f"Record {i:05d}: TIN: 000-111-{i % 1000:03d}" if i % 10 == 0 else f"Line {i:05d} text"
            for i in range(4_500)
        )
        st2 = service.submit_text(large_paste)
        gen2 = st2.generation
        cancel2 = service.cancel(gen2)
        service.wait_for_idle(timeout=30.0)
        after2 = service.operation_status(cancel2.generation)
        assert after2.state is OperationState.IDLE
        assert after2.stage is OperationStage.CANCELLED
        assert after2.finding_count == 0

        # 3. Direct adapter-level cooperative cancel on TXT
        with pytest.raises(DocumentImportCancelledError):
            import_txt_bytes(b"line1\nline2", cancel_check=lambda: True)

        # 4. Subsequent document runs cleanly
        st3 = service.submit_text("Mobile: 09171234567")
        service.wait_for_idle(timeout=15.0)
        rev3 = service.get_review(st3.generation)
        assert rev3["summary"]["finding_count"] == 1

        # 5. Concurrent-wait guard check while busy (or idle after completion)
        assert service.operation_status(st3.generation).state is OperationState.READY
    finally:
        service.shutdown()


def test_security_privacy_and_core_invariant_audit() -> None:
    """Audit core imports, offline runtime resources, DOM wipe, and bridge contract."""
    # 1. Every Python file in privataph/ has zero `re` or `regex` imports
    py_files = sorted((REPO_ROOT / "privataph").rglob("*.py"))
    assert len(py_files) >= 20
    for py_file in py_files:
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name.split(".")[0] not in ("re", "regex"), str(py_file)
            elif isinstance(node, ast.ImportFrom) and node.module is not None:
                assert node.module.split(".")[0] not in ("re", "regex"), str(py_file)

    # 2. Allow the exact user-activated repository anchor; runtime resources stay offline.
    index_html = (UI_ASSETS_DIR / "index.html").read_text(encoding="utf-8")
    styles_css = (UI_ASSETS_DIR / "styles.css").read_text(encoding="utf-8")
    app_js = (UI_ASSETS_DIR / "app.js").read_text(encoding="utf-8")

    repository_link = (
        '<a href="https://github.com/5kappa/privataph" target="_blank" '
        'rel="noopener noreferrer">view privataph on github</a>'
    )
    assert index_html.lower().count(repository_link) == 1
    for name, content in (("index.html", index_html), ("styles.css", styles_css), ("app.js", app_js)):
        lower = content.lower()
        if name == "index.html":
            lower = lower.replace(repository_link, "")
        for forbidden in (
            "http://",
            "https://",
            "ws://",
            "wss://",
            "fetch(",
            "xmlhttprequest",
            "websocket(",
            "eventsource(",
            "sendbeacon(",
            "document.cookie",
            "indexeddb",
            "sessionstorage",
            "@import",
            "url(",
        ):
            assert forbidden not in lower, f"Forbidden token {forbidden!r} in {name}"

    # 3. DOM wipe handlers present on pagehide and beforeunload
    assert 'addEventListener("pagehide"' in app_js
    assert 'addEventListener("beforeunload"' in app_js
    assert "clearDocumentUiState()" in app_js

    # 4. Generated HTML has only embedded fonts and the explicit repository navigation.
    html = build_direct_html()
    cytoscape_js = CYTOSCAPE_JS.read_text(encoding="utf-8")
    assert cytoscape_js in html or "<\\/script" in html
    wrapper_only = html.replace(cytoscape_js, "").lower().replace(repository_link, "")
    assert "http://" not in wrapper_only
    assert "https://" not in wrapper_only

    # 5. Allowlisted bridge contract and stale/non-int generation rejection
    service = PrivataPHService()
    try:
        bridge = PrivataPHBridge(service, _DemoDialogProvider())
        assert sorted(m for m in dir(bridge) if not m.startswith("_")) == EXPECTED_BRIDGE_METHODS
        assert hasattr(bridge, "__slots__")

        bad_gen = bridge.review("1")  # type: ignore[arg-type]
        assert bad_gen["ok"] is False
        assert bad_gen["error"]["code"] == "INVALID_GENERATION"

        stale_gen = bridge.review(999)
        assert stale_gen["ok"] is False
        assert stale_gen["error"]["code"] == "STALE_GENERATION"
    finally:
        service.shutdown()


def test_offline_demo_kit_end_to_end_rehearsal(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Run automated end-to-end offline rehearsal across all demo_kit/ synthetic fixtures."""
    caplog.set_level(logging.DEBUG)
    expectations = json.loads((DEMO_DIR / "expectations.json").read_text(encoding="utf-8"))

    # Copy sources into tmp_path so we verify source immutability without writing into demo_kit/
    service = PrivataPHService()
    dialogs = _DemoDialogProvider()
    bridge = PrivataPHBridge(service, dialogs)

    try:
        # --- 1. Paste workflow + Automata Walkthrough & Trace Inspection ---
        exp_txt = expectations["01_paste_and_txt_showcase"]
        txt_src_orig = DEMO_DIR / exp_txt["filename"]
        paste_text = txt_src_orig.read_text(encoding="utf-8")

        p_resp = bridge.submit_text(paste_text)
        assert p_resp["ok"] is True
        p_gen = p_resp["generation"]
        service.wait_for_idle()

        p_rev = bridge.review(p_gen)["data"]
        assert p_rev["summary"]["unit_count"] == exp_txt["expected_unit_count"]
        assert p_rev["summary"]["finding_count"] == exp_txt["expected_finding_count"]
        assert [f["classification"] for f in p_rev["findings"]] == exp_txt[
            "expected_classifications"
        ]
        for untouched in exp_txt["expected_untouched_substrings"]:
            assert untouched in p_rev["sanitized_preview_text"]
        for forbidden in exp_txt["forbidden_substrings"]:
            assert forbidden not in p_rev["sanitized_preview_text"]

        # Verify overlapping 12-digit findings retain all 3 possible pattern tags
        unlabeled_12 = p_rev["findings"][6]
        assert unlabeled_12["classification"] == "OVERLAPPING_FORMATS"
        assert unlabeled_12["possible_pattern_ids"] == ["BIR_TIN", "PHILHEALTH_PIN", "PAGIBIG_MID"]

        inline_12 = p_rev["findings"][7]
        assert inline_12["classification"] == "PHILHEALTH_PIN"
        assert inline_12["possible_pattern_ids"] == ["BIR_TIN", "PHILHEALTH_PIN", "PAGIBIG_MID"]

        # Verify non-BMP emoji UTF-16 offset adjustment on finding 9 ("Non-BMP offset check: 📄000011112222")
        emoji_finding = p_rev["findings"][9]
        assert emoji_finding["utf16_start"] == emoji_finding["start"] + 1
        assert emoji_finding["utf16_end"] == emoji_finding["end"] + 1

        # Automata Walkthrough & Trace Inspection (zero raw digits in trace events)
        for stage in ("epsilon_nfa", "dfa", "completed_dfa", "minimized_dfa"):
            av = bridge.automaton_view("PHILSYS_PCN", stage)
            assert av["ok"] is True
            assert av["data"]["view"]["shown_node_count"] > 0
        comb_av = bridge.automaton_view("COMBINED", "minimized_dfa")
        assert comb_av["ok"] is True

        tr_resp = bridge.trace(p_gen, p_rev["findings"][0]["finding_id"])
        assert tr_resp["ok"] is True
        tr_json = json.dumps(tr_resp["data"])
        for forbidden in exp_txt["forbidden_substrings"]:
            assert forbidden not in tr_json

        assert bridge.confirm_review(p_gen, [])["ok"] is True
        paste_out_txt = tmp_path / "demo_paste_out.txt"
        dialogs.save_txt_path = paste_out_txt
        exp_paste = bridge.export(p_gen, "txt")
        assert exp_paste["ok"] is True
        assert exp_paste["data"]["state"] == "BUSY"
        service.wait_for_idle()
        assert bridge.operation_status(p_gen)["data"]["receipt"]["status"] == ExportStatus.VERIFIED.value
        assert service.engine.count_actionable_hits(paste_out_txt.read_text(encoding="utf-8")) == 0
        assert bridge.close_document(p_gen)["ok"] is True

        # --- 2. UTF-8 TXT file workflow ---
        txt_src = tmp_path / exp_txt["filename"]
        txt_src.write_bytes(txt_src_orig.read_bytes())
        txt_sha = hashlib.sha256(txt_src.read_bytes()).hexdigest()
        dialogs.open_txt_path = txt_src
        t_open = bridge.open_file("txt")
        assert t_open["ok"] is True
        t_gen = t_open["generation"]
        service.wait_for_idle()
        assert bridge.review(t_gen)["ok"] is True
        assert bridge.confirm_review(t_gen, [])["ok"] is True
        txt_out = tmp_path / "demo_txt_sanitized.txt"
        dialogs.save_txt_path = txt_out
        assert bridge.export(t_gen, "txt")["data"]["state"] == "BUSY"
        service.wait_for_idle()
        assert bridge.operation_status(t_gen)["data"]["receipt"]["status"] == ExportStatus.VERIFIED.value
        assert hashlib.sha256(txt_src.read_bytes()).hexdigest() == txt_sha
        assert service.engine.count_actionable_hits(txt_out.read_text(encoding="utf-8")) == 0

        # --- 3. Ordinary PDF workflow ---
        exp_pdf = expectations["02_ordinary_text_document"]
        pdf_src = tmp_path / exp_pdf["filename"]
        pdf_src.write_bytes((DEMO_DIR / exp_pdf["filename"]).read_bytes())
        pdf_sha = hashlib.sha256(pdf_src.read_bytes()).hexdigest()
        dialogs.open_pdf_path = pdf_src
        pdf_open = bridge.open_file("pdf")
        assert pdf_open["ok"] is True
        pdf_gen = pdf_open["generation"]
        service.wait_for_idle()
        pdf_rev = bridge.review(pdf_gen)["data"]
        assert pdf_rev["summary"]["page_count"] == exp_pdf["expected_page_count"]
        assert pdf_rev["summary"]["soft_join_count"] == exp_pdf["expected_soft_join_count"]
        assert pdf_rev["summary"]["finding_count"] == exp_pdf["expected_finding_count"]
        assert [f["classification"] for f in pdf_rev["findings"]] == exp_pdf[
            "expected_classifications"
        ]
        for untouched in exp_pdf["expected_untouched_substrings"]:
            assert untouched in pdf_rev["sanitized_preview_text"]

        assert bridge.confirm_review(pdf_gen, [])["ok"] is True
        pdf_out = tmp_path / "demo_pdf_sanitized.pdf"
        dialogs.save_pdf_path = pdf_out
        pdf_exp = bridge.export(pdf_gen, "pdf")
        assert pdf_exp["ok"] is True
        assert pdf_exp["data"]["state"] == "BUSY"
        service.wait_for_idle()
        assert bridge.operation_status(pdf_gen)["data"]["receipt"]["status"] == ExportStatus.VERIFIED.value
        assert hashlib.sha256(pdf_src.read_bytes()).hexdigest() == pdf_sha
        re_pdf_text = "\n".join((p.extract_text() or "") for p in PdfReader(str(pdf_out)).pages)
        for forbidden in exp_pdf["forbidden_substrings"]:
            assert forbidden not in re_pdf_text
        assert service.engine.count_actionable_hits(re_pdf_text) == 0
        assert strip_unicode_whitespace(re_pdf_text) == strip_unicode_whitespace(
            pdf_rev["sanitized_preview_text"]
        )

        # --- 4. Ineligible scanned PDF rejection (no OCR) ---
        exp_rej = expectations["03_ineligible_scanned_image_only"]
        rej_pdf = DEMO_DIR / exp_rej["filename"]
        dialogs.open_pdf_path = rej_pdf
        rej_open = bridge.open_file("pdf")
        assert rej_open["ok"] is True
        rej_gen = rej_open["generation"]
        service.wait_for_idle()
        rej_st = bridge.operation_status(rej_gen)["data"]
        assert rej_st["state"] == OperationState.FAILED.value
        assert rej_st["error"]["code"] == exp_rej["expected_error_code"]
        assert str(rej_pdf) not in rej_st["error"]["message"]

        # --- 5. Ordinary DOCX workflow (split runs + ADJACENT_TABLE_LABEL + raw-XML zero-leak) ---
        exp_docx = expectations["04_ordinary_split_runs_and_table"]
        docx_src = tmp_path / exp_docx["filename"]
        docx_src.write_bytes((DEMO_DIR / exp_docx["filename"]).read_bytes())
        docx_sha = hashlib.sha256(docx_src.read_bytes()).hexdigest()
        dialogs.open_docx_path = docx_src
        docx_open = bridge.open_file("docx")
        assert docx_open["ok"] is True
        docx_gen = docx_open["generation"]
        service.wait_for_idle()
        docx_rev = bridge.review(docx_gen)["data"]
        assert docx_rev["summary"]["unit_count"] == exp_docx["expected_unit_count"]
        assert docx_rev["summary"]["table_cell_count"] == exp_docx["expected_table_cell_count"]
        assert docx_rev["summary"]["relationship_count"] == exp_docx["expected_relationship_count"]
        assert docx_rev["summary"]["finding_count"] == exp_docx["expected_finding_count"]
        assert [f["classification"] for f in docx_rev["findings"]] == exp_docx[
            "expected_classifications"
        ]

        assert bridge.confirm_review(docx_gen, [])["ok"] is True
        docx_out = tmp_path / "demo_docx_sanitized.docx"
        dialogs.save_docx_path = docx_out
        docx_exp = bridge.export(docx_gen, "docx")
        assert docx_exp["ok"] is True
        assert docx_exp["data"]["state"] == "BUSY"
        service.wait_for_idle()
        assert bridge.operation_status(docx_gen)["data"]["receipt"]["status"] == ExportStatus.VERIFIED.value
        assert hashlib.sha256(docx_src.read_bytes()).hexdigest() == docx_sha

        # Inspect every XML part of exported DOCX + roundtrip re-scan
        with zipfile.ZipFile(docx_out, "r") as zf:
            for member in zf.namelist():
                raw_part = zf.read(member)
                etree.fromstring(raw_part, parser=_SAFE_XML_PARSER)
                decoded = raw_part.decode("utf-8")
                for forbidden in exp_docx["forbidden_substrings"]:
                    assert forbidden not in decoded
        re_docx = import_docx_file(docx_out)
        assert service.engine.analyze_document(re_docx).findings == ()

        # Also verify DOCX -> PDF export succeeds with Noto Sans
        docx_out_pdf = tmp_path / "demo_docx_to_pdf.pdf"
        dialogs.save_pdf_path = docx_out_pdf
        assert bridge.export(docx_gen, "pdf")["data"]["state"] == "BUSY"
        service.wait_for_idle()
        assert bridge.operation_status(docx_gen)["data"]["receipt"]["status"] == ExportStatus.VERIFIED.value

        # --- 6. Realistic 3-page FOI memorandum PDF workflow ---
        exp_foi = expectations["05_foi_memorandum_sample"]
        foi_src = tmp_path / exp_foi["filename"]
        foi_src.write_bytes((DEMO_DIR / exp_foi["filename"]).read_bytes())
        foi_sha = hashlib.sha256(foi_src.read_bytes()).hexdigest()
        dialogs.open_pdf_path = foi_src
        foi_open = bridge.open_file("pdf")
        assert foi_open["ok"] is True
        foi_gen = foi_open["generation"]
        service.wait_for_idle()
        foi_rev = bridge.review(foi_gen)["data"]
        assert foi_rev["warnings"] == []
        assert foi_rev["summary"]["page_count"] == exp_foi["expected_page_count"]
        assert foi_rev["summary"]["unit_count"] == exp_foi["expected_unit_count"]
        assert foi_rev["summary"]["soft_join_count"] == exp_foi["expected_soft_join_count"]
        assert foi_rev["summary"]["finding_count"] == exp_foi["expected_finding_count"]
        assert [f["classification"] for f in foi_rev["findings"]] == exp_foi[
            "expected_classifications"
        ]
        for untouched in exp_foi["expected_untouched_substrings"]:
            assert untouched in foi_rev["sanitized_preview_text"]
        for forbidden in exp_foi["forbidden_substrings"]:
            assert forbidden not in foi_rev["sanitized_preview_text"]

        assert bridge.docx_preview(foi_gen, True)["data"]["state"] == "BUSY"
        service.wait_for_idle()
        foi_prev = bridge.docx_preview(foi_gen)["data"]
        assert foi_prev["state"] == "READY"
        assert foi_prev["page_count"] == exp_foi["expected_page_count"]
        assert foi_prev["mapped_count"] == exp_foi["expected_finding_count"]
        assert foi_prev["unmapped_count"] == 0

        assert bridge.confirm_review(foi_gen, [])["ok"] is True

        foi_out_pdf = tmp_path / "demo_foi_sanitized.pdf"
        dialogs.save_pdf_path = foi_out_pdf
        assert bridge.export(foi_gen, "pdf")["data"]["state"] == "BUSY"
        service.wait_for_idle()
        assert bridge.operation_status(foi_gen)["data"]["receipt"]["status"] == ExportStatus.VERIFIED.value
        re_foi_pdf_text = "\n".join(
            (p.extract_text() or "") for p in PdfReader(str(foi_out_pdf)).pages
        )
        for forbidden in exp_foi["forbidden_substrings"]:
            assert forbidden not in re_foi_pdf_text
        assert service.engine.count_actionable_hits(re_foi_pdf_text) == 0

        foi_out_txt = tmp_path / "demo_foi_sanitized.txt"
        dialogs.save_txt_path = foi_out_txt
        assert bridge.export(foi_gen, "txt")["data"]["state"] == "BUSY"
        service.wait_for_idle()
        assert bridge.operation_status(foi_gen)["data"]["receipt"]["status"] == ExportStatus.VERIFIED.value
        assert service.engine.count_actionable_hits(foi_out_txt.read_text(encoding="utf-8")) == 0

        foi_out_docx = tmp_path / "demo_foi_sanitized.docx"
        dialogs.save_docx_path = foi_out_docx
        assert bridge.export(foi_gen, "docx")["data"]["state"] == "BUSY"
        service.wait_for_idle()
        assert bridge.operation_status(foi_gen)["data"]["receipt"]["status"] == ExportStatus.VERIFIED.value
        assert service.engine.analyze_document(import_docx_file(foi_out_docx)).findings == ()
        assert hashlib.sha256(foi_src.read_bytes()).hexdigest() == foi_sha

        # Verify zero raw PII leaked into logs
        for forbidden in (
            exp_txt["forbidden_substrings"]
            + exp_docx["forbidden_substrings"]
            + exp_foi["forbidden_substrings"]
        ):
            assert forbidden not in caplog.text
    finally:
        service.shutdown()
