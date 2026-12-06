"""End-to-end integration tests for NormalizedDocument, TXT adapters, gates, export, and privacy."""

from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path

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
    DocumentImportError,
    DocumentWarning,
    WarningSeverity,
    import_paste_text,
    import_txt_file,
)
from privataph.engine import codepoint_to_utf16_offset
from privataph.exporters import ExportStatus

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures" / "phase2_probes"


class _FakeDialogProvider:
    def __init__(
        self,
        *,
        open_path: Path | None = None,
        save_path: Path | None = None,
        overwrite_ok: bool = False,
    ) -> None:
        self.open_path = open_path
        self.save_path = save_path
        self.overwrite_ok = overwrite_ok
        self.overwrite_prompted = False

    def open_txt_file(self) -> Path | None:
        return self.open_path

    def save_txt_file(self, suggested_name: str) -> Path | None:
        return self.save_path

    def confirm_overwrite(self, filename: str) -> bool:
        self.overwrite_prompted = True
        return self.overwrite_ok


def test_txt_adapter_matches_phase2_expectations() -> None:
    expectations = json.loads((FIXTURES_DIR / "expectations.json").read_text(encoding="utf-8"))
    txt_exp = expectations["txt"]["sample_utf8_bom_crlf"]
    sample_path = FIXTURES_DIR / txt_exp["filename"]

    doc = import_txt_file(sample_path, generation=7)
    assert doc.generation == 7
    assert doc.source_format is DocumentFormat.TXT
    assert [u.text for u in doc.units] == txt_exp["expected_logical_lines"]
    assert all(u.anchors[0].precision is AnchorPrecision.EXACT for u in doc.units)
    assert len(doc.boundaries) == len(doc.units) - 1
    assert all(b.kind is BoundaryKind.LINE_BREAK for b in doc.boundaries)

    # Non-BMP emoji offset verification on line 1 ("Label: 📄000-111-222")
    line1 = doc.units[1].text
    assert line1 == "Label: 📄000-111-222"
    cp_start = line1.index("000-111-222")
    cp_end = cp_start + len("000-111-222")
    assert cp_start == 8
    assert codepoint_to_utf16_offset(line1, cp_start) == 9
    assert codepoint_to_utf16_offset(line1, cp_end) == 20

    with pytest.raises(DocumentImportError) as exc_info:
        import_txt_file(FIXTURES_DIR / "invalid_utf8.txt")
    assert exc_info.value.code == "INVALID_UTF8"


def test_end_to_end_txt_workflow_immutability_rescan_and_gates(tmp_path: Path) -> None:
    source_path = tmp_path / "synthetic_source.txt"
    raw_content = (
        "\ufeffSYNTHETIC RECORD\r\n"
        "TIN: 000-111-222\r\n"
        "Ambiguous: 📄000011112222\r\n"
        "Mobile: +63 900 111 2222\r\n"
    )
    source_bytes = raw_content.encode("utf-8")
    source_path.write_bytes(source_bytes)
    source_sha_before = hashlib.sha256(source_path.read_bytes()).hexdigest()

    dest_path = tmp_path / "sanitized_output.txt"
    dialogs = _FakeDialogProvider(open_path=source_path, save_path=dest_path)
    service = PrivataPHService()
    bridge = PrivataPHBridge(service, dialogs)

    try:
        open_resp = bridge.open_file()
        assert open_resp["ok"] is True
        gen = open_resp["generation"]
        service.wait_for_idle()

        status_resp = bridge.operation_status(gen)
        assert status_resp["ok"] is True
        assert status_resp["data"]["state"] == OperationState.READY.value
        assert status_resp["data"]["finding_count"] == 3

        # Cannot confirm or export before viewing review
        with pytest.raises(ServiceError) as pre_confirm_err:
            service.confirm_review(gen, [])
        assert pre_confirm_err.value.code == "REVIEW_NOT_VIEWED"

        export_before_review = bridge.export(gen, "txt")
        assert export_before_review["ok"] is False
        assert export_before_review["error"]["code"] == "REVIEW_NOT_CONFIRMED"

        review_resp = bridge.review(gen)
        assert review_resp["ok"] is True
        findings = review_resp["data"]["findings"]
        assert len(findings) == 3
        assert findings[1]["utf16_start"] == findings[1]["start"] + 1  # non-BMP emoji offset
        assert findings[1]["classification"] == "OVERLAPPING_FORMATS"
        assert findings[1]["possible_pattern_ids"] == ["BIR_TIN", "PHILHEALTH_PIN", "PAGIBIG_MID"]

        # Confirm review
        confirm_resp = bridge.confirm_review(gen, [])
        assert confirm_resp["ok"] is True
        assert confirm_resp["data"]["confirmed"] is True

        # Source path cannot be used as export destination
        dialogs.save_path = source_path
        src_export_resp = bridge.export(gen, "txt")
        assert src_export_resp["ok"] is False
        assert src_export_resp["error"]["code"] == "SOURCE_PATH_FORBIDDEN"

        # Export to new non-source destination
        dialogs.save_path = dest_path
        export_resp = bridge.export(gen, "txt")
        assert export_resp["ok"] is True
        assert export_resp["data"]["state"] == "BUSY"
        service.wait_for_idle()
        receipt = bridge.operation_status(gen)["data"]["receipt"]
        assert receipt["status"] == ExportStatus.VERIFIED.value
        assert receipt["redaction_count"] == 3
        assert receipt["output_format"] == "txt"

        # Verify source file byte-for-byte immutability
        assert hashlib.sha256(source_path.read_bytes()).hexdigest() == source_sha_before

        # Verify output encoding: UTF-8 without BOM, LF only, exact trailing empty line preserved
        out_bytes = dest_path.read_bytes()
        assert not out_bytes.startswith(b"\xef\xbb\xbf")
        assert b"\r" not in out_bytes
        out_text = out_bytes.decode("utf-8")
        assert out_text == (
            "SYNTHETIC RECORD\n"
            "TIN: [REDACTED]\n"
            "Ambiguous: 📄[REDACTED]\n"
            "Mobile: [REDACTED]\n"
        )

        # Rescan exported TXT -> zero actionable hits
        assert service.engine.count_actionable_hits(out_text) == 0

        # Zero leftover temp files in destination directory
        assert [p.name for p in tmp_path.glob(".privataph-tmp-*")] == []

        # Existing destination refusal unless user confirms overwrite
        dialogs.overwrite_ok = False
        refuse_overwrite = bridge.export(gen, "txt")
        assert refuse_overwrite["ok"] is True
        assert refuse_overwrite["data"]["cancelled"] is True
        assert dialogs.overwrite_prompted is True

        dialogs.overwrite_ok = True
        allow_overwrite_resp = bridge.export(gen, "txt")
        assert allow_overwrite_resp["ok"] is True
        assert allow_overwrite_resp["data"]["state"] == "BUSY"
        service.wait_for_idle()
        assert bridge.operation_status(gen)["data"]["receipt"]["status"] == ExportStatus.VERIFIED.value

        # Closing document invalidates old generation
        close_resp = bridge.close_document(gen)
        assert close_resp["ok"] is True
        stale_review = bridge.review(gen)
        assert stale_review["ok"] is False
        assert stale_review["error"]["code"] == "STALE_GENERATION"
    finally:
        service.shutdown()


def test_blocking_and_acknowledgeable_warning_gates(tmp_path: Path) -> None:
    service = PrivataPHService()
    try:
        # Empty pasted text emits BLOCKING warning -> confirm/export prohibited
        st_empty = service.submit_text("")
        service.wait_for_idle()
        rev_empty = service.get_review(st_empty.generation)
        assert rev_empty["has_blocking_warnings"] is True
        with pytest.raises(ServiceError) as blk_err:
            service.confirm_review(st_empty.generation, [])
        assert blk_err.value.code == "BLOCKING_WARNINGS_PRESENT"

        # Acknowledgeable warning gate -> requires explicit code acknowledgement
        doc_ack = import_paste_text(
            "TIN: 000-111-222",
            generation=st_empty.generation + 1,
            extra_warnings=(
                DocumentWarning(
                    code="COARSE_ANCHOR_ONLY",
                    severity=WarningSeverity.ACKNOWLEDGEABLE,
                    message="Synthetic acknowledgeable warning.",
                ),
            ),
        )
        # Inject via helper paste flow with monkeypatched import or direct service verification
        with service._lock:
            service._generation += 1
            gen = service._generation
            service._clear_session_locked()
            service._active_doc = doc_ack
            service._active_result = service.engine.analyze_document(doc_ack)
            service._state = OperationState.READY

        service.get_review(gen)
        with pytest.raises(ServiceError) as unack_err:
            service.confirm_review(gen, [])
        assert unack_err.value.code == "UNACKNOWLEDGED_WARNINGS"

        confirmed = service.confirm_review(gen, ["COARSE_ANCHOR_ONLY"])
        assert confirmed["confirmed"] is True

        out_path = tmp_path / "ack_out.txt"
        service.export_document(gen, "txt", out_path)
        service.wait_for_idle()
        receipt = service.operation_status(gen).receipt
        assert receipt is not None
        assert receipt.status is ExportStatus.EXPORTED_WITH_WARNINGS
        assert receipt.warning_codes == ("COARSE_ANCHOR_ONLY",)
    finally:
        service.shutdown()


def test_zero_raw_pii_leakage_in_logs_traces_receipts_and_repr(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    secret_pcn = "1234-5678-9012-3456"
    secret_tin = "321-654-987"
    secret_mob = "09187654321"
    raw_doc_text = f"PCN: {secret_pcn}\nTIN: {secret_tin}\nMobile: {secret_mob}"

    limits = ApplicationLimits(max_paste_chars=10_000)
    service = PrivataPHService(limits=limits)
    try:
        status = service.submit_text(raw_doc_text)
        service.wait_for_idle()
        gen = status.generation
        service.get_review(gen)
        service.confirm_review(gen, [])

        doc_trace = json.dumps(service.get_trace(gen, None))
        f0_trace = json.dumps(service.get_trace(gen, "f0"))
        service.export_document(gen, "txt", tmp_path / "safe_out.txt")
        service.wait_for_idle()
        receipt = service.operation_status(gen).receipt
        assert receipt is not None
        receipt_json = json.dumps(receipt.to_dict())

        with service._lock:
            doc_repr = repr(service._active_doc)
            result_repr = repr(service._active_result)

        # Also trigger an error path and verify SafeError has no raw PII
        err_msg = ""
        try:
            service.submit_text("x" * 20_000)
        except ServiceError as exc:
            err_msg = str(exc)

        for secret in (secret_pcn, secret_tin, secret_mob):
            assert secret not in caplog.text
            assert secret not in doc_trace
            assert secret not in f0_trace
            assert secret not in receipt_json
            assert secret not in doc_repr
            assert secret not in result_repr
            assert secret not in err_msg
    finally:
        service.shutdown()
