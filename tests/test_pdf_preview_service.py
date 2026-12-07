"""Direct PDF pages share the analyzed snapshot and optional-preview lifecycle."""
import base64
import io
import json
from pathlib import Path
import threading

from PIL import Image
import pytest

from privataph.application import ApplicationLimits, OperationState, PrivataPHService, ServiceError
from privataph.application import service as service_module
from privataph.bridge import PrivataPHBridge
from privataph.documents import AnchorPrecision
from privataph.previews.docx_preview import PreviewError


FIXTURES = Path(__file__).parent / "fixtures/phase4_pdf"


@pytest.fixture
def session(tmp_path, monkeypatch):
    source = tmp_path / "synthetic.pdf"
    source.write_bytes((FIXTURES / "ordinary_identifiers.pdf").read_bytes())
    service = PrivataPHService()

    def no_word(*args, **kwargs):
        pytest.fail("PDF preview called Word")

    monkeypatch.setattr(service_module, "convert_docx_preview", no_word)
    try:
        yield service, source
    finally:
        service.shutdown()


def analyze(service, source):
    gen = service.open_file_path(source).generation
    service.wait_for_idle()
    assert service.operation_status(gen).state is OperationState.READY
    return gen


def test_same_snapshot_is_read_once_analyzed_and_rendered(session, monkeypatch, tmp_path):
    service, source = session
    snapshot = source.read_bytes()
    parse = service_module.import_pdf_bytes
    original_open = Path.open
    reads = []

    def track_open(path, mode="r", *args, **kwargs):
        if path == source and mode == "rb":
            reads.append(path)
        return original_open(path, mode, *args, **kwargs)

    def replace_after_capture(data, **kwargs):
        assert data == snapshot
        source.write_bytes(b"Synthetic replacement after capture")
        return parse(data, **kwargs)

    monkeypatch.setattr(Path, "open", track_open)
    monkeypatch.setattr(service_module, "import_pdf_bytes", replace_after_capture)
    gen = analyze(service, source)
    before = service.get_review(gen)
    assert before["summary"]["finding_count"] == 8
    assert all(a.precision is AnchorPrecision.REGION for u in service._active_doc.units for a in u.anchors)
    bridge = PrivataPHBridge(service, object())
    assert bridge.docx_preview(gen, True)["data"]["state"] == "BUSY"
    service.wait_for_idle()
    status = bridge.docx_preview(gen)["data"]
    assert status == {"source_format": "pdf", "state": "READY", "page_count": 2,
                      "mapped_count": 8, "unmapped_count": 0, "error": None,
                      "finding_pages": {"f0": 0, "f1": 0, "f2": 0, "f3": 0, "f4": 0,
                                        "f5": 0, "f6": 0, "f7": 1}}
    assert service._docx_preview.pdf_bytes is service._active_pdf_bytes
    assert len(service._docx_preview.pdf_mapping.rectangles) == 8
    assert service._docx_preview.pdf_mapping.unmapped_ids == ()
    assert service._active_pdf_bytes == snapshot and reads == [source]
    assert "pdf_bytes" not in json.dumps(status)
    assert "pdf_mapping" not in json.dumps(status) and "pdf_mapping" not in json.dumps(before)
    for index in (0, 1):
        data = bridge.docx_preview_page(gen, index)["data"]
        assert data["page_index"] == index and data["page_count"] == 2
        with Image.open(io.BytesIO(base64.b64decode(data["image"].split(",", 1)[1]))) as image:
            assert image.width <= 1001 and image.height <= 4097
            assert image.width * image.height < 4_010_000
    for index in (True, -1, 2, "0"):
        assert bridge.docx_preview_page(gen, index)["error"]["code"] == "INVALID_PAGE"
    assert service.get_review(gen) == before
    with pytest.raises(ServiceError, match="review confirmation"):
        service.check_export_preconditions(gen)
    service.confirm_review(gen, [])
    service.export_document(gen, "txt", tmp_path / "sanitized.txt")
    service.wait_for_idle()
    text = (tmp_path / "sanitized.txt").read_text(encoding="utf-8")
    assert "000-111-222" not in text
    assert source.read_bytes() == b"Synthetic replacement after capture"


def test_render_failure_preserves_confirmed_review(session, monkeypatch):
    service, source = session
    gen = analyze(service, source)
    service.get_review(gen)
    service.confirm_review(gen, [])
    before = service.get_review(gen)
    service.docx_preview(gen, True)
    service.wait_for_idle()

    def fail(*args):
        raise PreviewError("PREVIEW_FAILED", "Original page is unavailable.")

    monkeypatch.setattr(service_module, "render_docx_page", fail)
    response = PrivataPHBridge(service, object()).docx_preview_page(gen, 0)
    assert not response["ok"] and response["data"] is None
    assert service.get_review(gen) == before
    service.check_export_preconditions(gen)


def test_wrapped_preview_counts_findings_once_and_preserves_review(session):
    service, source = session
    snapshot = (FIXTURES / "wrapped_identifiers.pdf").read_bytes()
    source.write_bytes(snapshot)
    gen = analyze(service, source)
    before = service.get_review(gen)
    bridge = PrivataPHBridge(service, object())
    bridge.docx_preview(gen, True)
    service.wait_for_idle()
    status = bridge.docx_preview(gen)["data"]
    assert status["state"] == "READY" and status["mapped_count"] == 4 and status["unmapped_count"] == 0
    assert len(service._docx_preview.pdf_mapping.rectangles) == 7
    assert bridge.docx_preview_page(gen, 0)["ok"]
    assert service.get_review(gen) == before and source.read_bytes() == snapshot
    service.confirm_review(gen, before["acknowledgeable_warning_codes"])
    service.check_export_preconditions(gen)


@pytest.mark.parametrize("fixture,code", [
    ("mixed_text_and_image_page.pdf", "PDF_IMAGE_ONLY_PAGE"),
    ("text_with_embedded_logo.pdf", "PDF_EMBEDDED_IMAGES_NOT_INSPECTED"),
])
def test_page_view_does_not_remove_coverage_gates(session, fixture, code):
    service, source = session
    source.write_bytes((FIXTURES / fixture).read_bytes())
    gen = analyze(service, source)
    before = service.get_review(gen)
    assert code in [w["code"] for w in before["warnings"]]
    service.docx_preview(gen, True)
    service.wait_for_idle()
    assert service.docx_preview(gen)["state"] == "READY"
    # Includes an image-only page, even though that page has no extracted units.
    service.docx_preview_page(gen, service._docx_preview.page_count - 1)
    assert service.get_review(gen) == before
    with pytest.raises(ServiceError) as error:
        service.confirm_review(gen, [code])
    assert error.value.code == "BLOCKING_WARNINGS_PRESENT"


@pytest.mark.parametrize("action", ["submit_text", "close_document", "cancel", "shutdown", "failed_import"])
def test_pdf_snapshot_and_pages_released_on_terminal_paths(session, action):
    service, source = session
    gen = analyze(service, source)
    service.docx_preview(gen, True)
    service.wait_for_idle()
    if action == "submit_text":
        service.submit_text("Synthetic replacement")
    elif action == "shutdown":
        service.shutdown()
    elif action == "failed_import":
        source.write_bytes(b"Malformed synthetic PDF")
        service.open_file_path(source)
    else:
        getattr(service, action)(gen)
    service.wait_for_idle()
    assert service._active_pdf_bytes is None and service._docx_preview is None
    assert not PrivataPHBridge(service, object()).docx_preview_page(gen, 0)["ok"]


def test_replacement_rejects_late_pdf_preparation(session, monkeypatch):
    service, source = session
    gen = analyze(service, source)
    prepare = service_module.prepare_pdf_preview
    started, release = threading.Event(), threading.Event()

    def pause(*args, **kwargs):
        started.set()
        assert release.wait(5)
        return prepare(*args, **kwargs)

    monkeypatch.setattr(service_module, "prepare_pdf_preview", pause)
    service.docx_preview(gen, True)
    try:
        assert started.wait(5)
        next_gen = service.submit_text("Synthetic replacement").generation
    finally:
        release.set()
    service.wait_for_idle()
    assert service._active_pdf_bytes is None and service._docx_preview is None
    assert service.get_review(next_gen)["source_format"] == "paste"


def test_file_growth_between_stat_and_read_rejected(session, monkeypatch):
    service, source = session
    limit = source.stat().st_size
    service.limits = ApplicationLimits(max_source_bytes=limit)
    original_open = Path.open

    def grow(path, mode="r", *args, **kwargs):
        if path == source and mode == "rb":
            source.write_bytes(b"X" * (limit + 1))
        return original_open(path, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", grow)
    gen = service.open_file_path(source).generation
    service.wait_for_idle()
    assert service.operation_status(gen).error.code == "FILE_TOO_LARGE"
    assert service._active_pdf_bytes is None
