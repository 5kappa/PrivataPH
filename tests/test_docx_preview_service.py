import base64
import io
import json
from pathlib import Path
import threading
import time

from PIL import Image
import pytest
from reportlab.pdfgen import canvas

from privataph.application import OperationState, PrivataPHService, ServiceError
from privataph.application import service as service_module
from privataph.bridge import PrivataPHBridge
from privataph.previews.docx_preview import DocxPreview, PreviewError


SOURCE = Path(__file__).parent / "fixtures/phase5_docx/ordinary_split_runs_and_tables.docx"


def synthetic_pdf():
    stream = io.BytesIO()
    pdf = canvas.Canvas(stream, pagesize=(612, 792))
    for number in (1, 2):
        pdf.drawString(72, 720, f"Synthetic original page {number}")
        pdf.showPage()
    pdf.save()
    return stream.getvalue()


@pytest.fixture
def session(tmp_path, monkeypatch):
    source = tmp_path / "synthetic.docx"
    source.write_bytes(SOURCE.read_bytes())
    service = PrivataPHService()
    gen = service.open_file_path(source).generation
    service.wait_for_idle()
    service.get_review(gen)
    service.confirm_review(gen, [])

    def convert(snapshot, document, findings, **kwargs):
        return DocxPreview(synthetic_pdf(), 2, tuple(f.finding_id for f in findings), ())

    monkeypatch.setattr(service_module, "convert_docx_preview", convert)
    try:
        yield service, gen, source
    finally:
        service.shutdown()


@pytest.mark.parametrize("failure", [False, True])
def test_preview_preserves_review_and_export_gates(session, monkeypatch, failure):
    service, gen, source = session
    before = service.get_review(gen)
    snapshot = source.read_bytes()
    source.write_bytes(b"Synthetic source changed after analysis")

    def convert(data, doc, findings, **kwargs):
        assert data == snapshot
        if failure:
            raise PreviewError("WORD_UNAVAILABLE", "Word is unavailable.")
        return DocxPreview(synthetic_pdf(), 2, (findings[0].finding_id,), tuple(f.finding_id for f in findings[1:]))

    monkeypatch.setattr(service_module, "convert_docx_preview", convert)
    bridge = PrivataPHBridge(service, object())
    assert bridge.docx_preview(gen, True)["data"]["state"] == "BUSY"
    service.wait_for_idle()
    status = bridge.docx_preview(gen)["data"]
    assert status["state"] == ("FAILED" if failure else "READY")
    assert service.get_review(gen) == before
    service.check_export_preconditions(gen, "txt")
    assert service.operation_status(gen).state is OperationState.READY
    assert "synthetic.docx" not in json.dumps(status) and "pdf_bytes" not in status


def test_renderer_and_page_bridge_return_only_bounded_image(session):
    service, gen, _ = session
    service.docx_preview(gen, True)
    service.wait_for_idle()
    bridge = PrivataPHBridge(service, object())
    for index in (0, 1):
        data = bridge.docx_preview_page(gen, index)["data"]
        assert data["page_index"] == index and data["page_count"] == 2
        assert data["image"].startswith("data:image/png;base64,")
        with Image.open(io.BytesIO(base64.b64decode(data["image"].split(",", 1)[1]))) as image:
            assert image.width <= 1001 and image.height <= 4097 and image.width * image.height < 4_010_000
    for index in (True, -1, 2, "0"):
        response = bridge.docx_preview_page(gen, index)
        assert not response["ok"] and response["error"]["code"] == "INVALID_PAGE"
    service.close_document(gen)
    assert service._docx_preview is None
    assert not bridge.docx_preview_page(gen, 0)["ok"]


def test_replacement_discards_late_conversion(session, monkeypatch):
    service, gen, _ = session
    started, release = threading.Event(), threading.Event()

    def convert(*args, **kwargs):
        started.set()
        assert release.wait(5)
        return DocxPreview(synthetic_pdf(), 2, (), ())

    monkeypatch.setattr(service_module, "convert_docx_preview", convert)
    service.docx_preview(gen, True)
    try:
        assert started.wait(5)
        next_gen = service.submit_text("Synthetic replacement").generation
    finally:
        release.set()
    service.wait_for_idle()
    assert service._docx_preview is None and service._active_docx_bytes is None
    assert service.get_review(next_gen)["source_format"] == "paste"
    with pytest.raises(ServiceError):
        service.docx_preview(gen)


def test_export_cancels_only_pending_preview(session, monkeypatch, tmp_path):
    service, gen, _ = session
    started, cancelled = threading.Event(), threading.Event()

    def convert(*args, cancel_check, **kwargs):
        started.set()
        deadline = time.monotonic() + 5
        while not cancel_check() and time.monotonic() < deadline:
            time.sleep(0.005)
        assert cancel_check()
        cancelled.set()
        raise PreviewError("PREVIEW_CANCELLED", "Preview cancelled.")

    monkeypatch.setattr(service_module, "convert_docx_preview", convert)
    service.docx_preview(gen, True)
    assert started.wait(5)
    service.export_document(gen, "txt", tmp_path / "sanitized.txt")
    service.wait_for_idle()
    assert cancelled.is_set()
    assert service.get_review(gen)["review_confirmed"]
    assert service.operation_status(gen).receipt is not None
    assert service._docx_preview is None


def test_late_page_image_is_rejected_after_close(session, monkeypatch):
    service, gen, _ = session
    service.docx_preview(gen, True)
    service.wait_for_idle()
    started, release = threading.Event(), threading.Event()
    responses = []

    def render(*args):
        started.set()
        assert release.wait(5)
        return "data:image/png;base64,synthetic-stale-content"

    monkeypatch.setattr(service_module, "render_docx_page", render)
    thread = threading.Thread(target=lambda: responses.append(PrivataPHBridge(service, object()).docx_preview_page(gen, 0)))
    thread.start()
    try:
        assert started.wait(5)
        service.close_document(gen)
    finally:
        release.set()
        thread.join(5)
    assert not thread.is_alive()
    assert len(responses) == 1 and not responses[0]["ok"] and responses[0]["data"] is None
    assert service._docx_preview is None


def test_corrupt_pdf_render_fails_without_changing_confirmation(session, monkeypatch):
    service, gen, _ = session
    service.docx_preview(gen, True)
    service.wait_for_idle()
    service._docx_preview = DocxPreview(b"%PDF-synthetic-corrupt", 1, (), ())
    response = PrivataPHBridge(service, object()).docx_preview_page(gen, 0)
    assert not response["ok"] and response["error"]["code"] == "PREVIEW_CONVERSION_FAILED"
    assert service.get_review(gen)["review_confirmed"]


@pytest.mark.parametrize("action,cleanup_failure", [("close_document", False), ("cancel", False), ("close_document", True)])
def test_pending_preview_cleanup_is_visible_after_invalidation(session, monkeypatch, action, cleanup_failure):
    service, gen, _ = session
    started, release = threading.Event(), threading.Event()

    def convert(*args, cancel_check, **kwargs):
        started.set()
        assert release.wait(5)
        assert cancel_check()
        code = "PREVIEW_CLEANUP_FAILED" if cleanup_failure else "PREVIEW_CANCELLED"
        raise PreviewError(code, "Synthetic preview cleanup result.")

    monkeypatch.setattr(service_module, "convert_docx_preview", convert)
    service.docx_preview(gen, True)
    try:
        assert started.wait(5)
        status = getattr(service, action)(gen)
        assert status.state is OperationState.CANCELLING
        with pytest.raises(ServiceError):
            service.submit_text("Wait for cleanup")
    finally:
        release.set()
    service.wait_for_idle()
    final = service.operation_status(status.generation)
    assert final.state is (OperationState.FAILED if cleanup_failure else OperationState.IDLE)
    if cleanup_failure:
        assert final.error.code == "PREVIEW_CLEANUP_FAILED"
