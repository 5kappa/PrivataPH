"""The original-page preview must describe the same bytes that were analyzed."""
import json
from pathlib import Path
import threading

import pytest

from privataph.application import ApplicationLimits, OperationState, PrivataPHService
from privataph.application import service as service_module


FIXTURE = Path(__file__).parent / "fixtures/phase5_docx/ordinary_split_runs_and_tables.docx"


@pytest.fixture
def session(tmp_path):
    source = tmp_path / "synthetic.docx"
    source.write_bytes(FIXTURE.read_bytes())
    service = PrivataPHService()
    try:
        yield service, source
    finally:
        service.shutdown()


def test_detection_and_retained_snapshot_survive_source_replacement(session, monkeypatch):
    service, source = session
    expected = source.read_bytes()
    parse = service_module.import_docx_bytes
    captured = []
    reads = []
    original_open = Path.open

    def track_open(path, mode="r", *args, **kwargs):
        if path == source and mode == "rb":
            reads.append(path)
        return original_open(path, mode, *args, **kwargs)

    def replace_after_read(snapshot, **kwargs):
        captured.append(snapshot)
        source.write_bytes(b"Synthetic source was replaced after capture.")
        return parse(snapshot, **kwargs)

    monkeypatch.setattr(Path, "open", track_open)
    monkeypatch.setattr(service_module, "import_docx_bytes", replace_after_read)
    gen = service.open_file_path(source).generation
    service.wait_for_idle()
    assert service.operation_status(gen).state is OperationState.READY
    assert reads == [source]
    assert service._active_docx_bytes == expected
    assert service._active_docx_bytes is captured[0]
    review = service.get_review(gen)
    assert review["summary"]["finding_count"] == 9
    assert review["units"][0]["text"] == "TIN: 000-111-222"
    # Raw ZIP bytes must not accidentally enter a bridge review response.
    json.dumps(review)


@pytest.mark.parametrize("action", ["paste", "txt", "close", "cancel", "shutdown", "failed_docx"])
def test_snapshot_released_on_session_terminal_paths(session, tmp_path, action):
    service, source = session
    gen = service.open_file_path(source).generation
    service.wait_for_idle()
    assert service._active_docx_bytes is not None
    if action == "paste":
        service.submit_text("Synthetic replacement")
    elif action == "txt":
        replacement = tmp_path / "replacement.txt"
        replacement.write_text("Synthetic replacement", encoding="utf-8")
        service.open_file_path(replacement)
    elif action == "failed_docx":
        source.write_bytes(b"Malformed synthetic DOCX")
        service.open_file_path(source)
    elif action == "close":
        service.close_document(gen)
    elif action == "cancel":
        service.cancel(gen)
    else:
        service.shutdown()
    service.wait_for_idle()
    assert service._active_docx_bytes is None


@pytest.mark.parametrize("action", ["cancel", "close_document"])
def test_invalidated_import_cannot_publish_snapshot(session, monkeypatch, action):
    service, source = session
    parsed, release = threading.Event(), threading.Event()
    parse = service_module.import_docx_bytes

    def pause_before_publish(*args, **kwargs):
        doc = parse(*args, **kwargs)
        parsed.set()
        assert release.wait(5)
        return doc

    monkeypatch.setattr(service_module, "import_docx_bytes", pause_before_publish)
    gen = service.open_file_path(source).generation
    try:
        assert parsed.wait(5)
        getattr(service, action)(gen)
    finally:
        release.set()
    service.wait_for_idle()
    assert service._active_docx_bytes is None
    assert service._active_doc is None


def test_growth_between_stat_and_read_cannot_retain_over_limit_snapshot(session, monkeypatch):
    service, source = session
    limit = source.stat().st_size
    service.limits = ApplicationLimits(max_source_bytes=limit)
    original_open = Path.open

    def grow_before_read(path, mode="r", *args, **kwargs):
        if path == source and mode == "rb":
            source.write_bytes(b"X" * (limit + 1))
        return original_open(path, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", grow_before_read)
    gen = service.open_file_path(source).generation
    service.wait_for_idle()
    status = service.operation_status(gen)
    assert status.state is OperationState.FAILED
    assert status.error.code == "FILE_TOO_LARGE"
    assert service._active_docx_bytes is None
