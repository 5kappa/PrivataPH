"""Export shares the operation worker and cannot publish an invalidated session."""

from pathlib import Path
import threading
from unittest.mock import Mock

import pytest

from privataph.application import OperationStage, OperationState, PrivataPHService, ServiceError
from privataph.bridge import PrivataPHBridge
import privataph.application.service as service_module


def _reviewed_service(source: Path) -> tuple[PrivataPHService, int]:
    source.write_text("TIN: 000-111-222", encoding="utf-8")
    service = PrivataPHService()
    generation = service.open_file_path(source).generation
    service.wait_for_idle()
    service.get_review(generation)
    service.confirm_review(generation, [])
    return service, generation


@pytest.mark.parametrize("fmt", ["txt", "pdf", "docx"])
def test_export_occupies_single_worker_and_reports_completion(tmp_path, monkeypatch, fmt):
    source = tmp_path / "source.txt"
    service, gen = _reviewed_service(source)
    entered, release = threading.Event(), threading.Event()
    exporter = getattr(service_module, f"export_{fmt}")
    worker_threads = []

    def paused_exporter(*args, **kwargs):
        worker_threads.append(threading.current_thread())
        entered.set()
        assert release.wait(10)
        return exporter(*args, **kwargs)

    monkeypatch.setattr(service_module, f"export_{fmt}", paused_exporter)
    destination = tmp_path / f"out.{fmt}"
    dialogs = Mock()
    getattr(dialogs, f"save_{fmt}_file").return_value = destination
    bridge = PrivataPHBridge(service, dialogs)
    try:
        accepted = bridge.export(gen, fmt)
        assert accepted["ok"] is True
        assert accepted["data"]["state"] == "BUSY"
        assert accepted["data"]["stage"] == "EXPORTING"
        assert accepted["data"]["receipt"] is None
        assert entered.wait(5)
        assert worker_threads[0] is not threading.current_thread()
        assert not destination.exists()

        second_export = bridge.export(gen, fmt)
        assert second_export["error"]["code"] == "OPERATION_IN_PROGRESS"
        getattr(dialogs, f"save_{fmt}_file").assert_called_once()
        for request in (
            lambda: service.export_document(gen, fmt, destination),
            lambda: service.submit_text("replacement"),
            lambda: service.open_file_path(source),
        ):
            with pytest.raises(ServiceError) as blocked:
                request()
            assert blocked.value.code == "OPERATION_IN_PROGRESS"

        release.set()
        service.wait_for_idle()
        completed = bridge.operation_status(gen)["data"]
        assert completed["state"] == "READY"
        assert completed["stage"] == "EXPORTED"
        assert completed["error"] is None
        assert completed["receipt"]["status"] == "VERIFIED"
        assert completed["receipt"]["output_format"] == fmt
        assert completed["receipt"]["redaction_count"] == 1
        assert completed["receipt"]["output_size_bytes"] == destination.stat().st_size
        assert source.read_text(encoding="utf-8") == "TIN: 000-111-222"
        assert not list(tmp_path.glob(".privataph-tmp-*"))
    finally:
        release.set()
        service.shutdown()


@pytest.mark.parametrize("fmt", ["txt", "pdf", "docx"])
@pytest.mark.parametrize("action", ["cancel", "close_document"])
@pytest.mark.parametrize("existing_destination", [False, True])
def test_invalidated_export_cleans_candidate_before_releasing_worker(
    tmp_path, monkeypatch, fmt, action, existing_destination
):
    source = tmp_path / "source.txt"
    service, gen = _reviewed_service(source)
    entered, release = threading.Event(), threading.Event()
    rescan = service.engine.count_actionable_hits

    def paused_rescan(text):
        entered.set()
        assert release.wait(10)
        return rescan(text)

    monkeypatch.setattr(service.engine, "count_actionable_hits", paused_rescan)
    destination = tmp_path / f"out.{fmt}"
    if existing_destination:
        destination.write_bytes(b"Existing synthetic destination")
    try:
        service.export_document(gen, fmt, destination, allow_overwrite=existing_destination)
        assert entered.wait(5)
        status = service.operation_status(gen)
        assert status.state is OperationState.BUSY
        assert status.stage is OperationStage.VERIFYING
        assert status.receipt is None
        assert list(tmp_path.glob(".privataph-tmp-*"))

        invalidated = getattr(service, action)(gen)
        assert invalidated.generation > gen
        assert invalidated.state is OperationState.CANCELLING
        assert invalidated.receipt is None
        with pytest.raises(ServiceError) as busy:
            service.submit_text("replacement")
        assert busy.value.code == "OPERATION_IN_PROGRESS"
        with pytest.raises(ServiceError) as stale:
            service.operation_status(gen)
        assert stale.value.code == "STALE_GENERATION"

        release.set()
        service.wait_for_idle()
        cleaned = service.operation_status(invalidated.generation)
        assert cleaned.state is OperationState.IDLE
        assert cleaned.stage is OperationStage.CANCELLED
        assert cleaned.receipt is None
        assert cleaned.error is None
        assert not list(tmp_path.glob(".privataph-tmp-*"))
        if existing_destination:
            assert destination.read_bytes() == b"Existing synthetic destination"
        else:
            assert not destination.exists()
        assert source.read_text(encoding="utf-8") == "TIN: 000-111-222"
        replacement = service.submit_text("Fresh synthetic document")
        service.wait_for_idle()
        assert service.operation_status(replacement.generation).state is OperationState.READY
    finally:
        release.set()
        service.shutdown()


def test_export_failure_is_safe_clears_previous_receipt_and_allows_retry(tmp_path, monkeypatch):
    service, gen = _reviewed_service(tmp_path / "source.txt")
    exporter = service_module.export_txt
    try:
        service.export_document(gen, "txt", tmp_path / "first.txt")
        service.wait_for_idle()
        assert service.operation_status(gen).receipt is not None

        def broken_exporter(*args, **kwargs):
            raise RuntimeError("synthetic-private-value")

        monkeypatch.setattr(service_module, "export_txt", broken_exporter)
        accepted = service.export_document(gen, "txt", tmp_path / "failed.txt")
        assert accepted.receipt is None
        service.wait_for_idle()
        failed = service.operation_status(gen)
        assert failed.state is OperationState.READY
        assert failed.stage is OperationStage.FAILED
        assert failed.error.code == "INTERNAL_ERROR"
        assert "synthetic-private-value" not in str(failed.to_dict())
        assert failed.receipt is None
        assert not (tmp_path / "failed.txt").exists()
        assert service.get_review(gen)["review_confirmed"] is True

        monkeypatch.setattr(service_module, "export_txt", exporter)
        retry = service.export_document(gen, "txt", tmp_path / "retry.txt")
        assert retry.error is None
        service.wait_for_idle()
        assert service.operation_status(gen).receipt is not None
    finally:
        service.shutdown()


@pytest.mark.parametrize("job", ["analysis", "export"])
@pytest.mark.parametrize("action", ["cancel", "close_document"])
def test_invalidation_after_cleanup_does_not_wait_for_future_completion(
    tmp_path, monkeypatch, job, action
):
    if job == "export":
        service, gen = _reviewed_service(tmp_path / "source.txt")
    else:
        service = PrivataPHService()
    cleaned_up, release = threading.Event(), threading.Event()
    method = "_run_export_job" if job == "export" else "_run_analysis_job"
    run_job = getattr(service, method)

    def pause_after_cleanup(*args):
        run_job(*args)
        cleaned_up.set()
        assert release.wait(10)

    monkeypatch.setattr(service, method, pause_after_cleanup)
    try:
        if job == "export":
            service.export_document(gen, "txt", tmp_path / "out.txt")
        else:
            gen = service.submit_text("Synthetic document").generation
        assert cleaned_up.wait(5)
        with service._lock:
            assert service._cancel_event is None
            assert not service._active_future.done()

        invalidated = getattr(service, action)(gen)
        assert invalidated.state is OperationState.IDLE
        assert invalidated.cancelling is False
        assert invalidated.receipt is None
        expected_stage = OperationStage.CANCELLED if action == "cancel" else OperationStage.IDLE
        assert invalidated.stage is expected_stage
        with pytest.raises(ServiceError) as busy:
            service.submit_text("Replacement document")
        assert busy.value.code == "OPERATION_IN_PROGRESS"

        release.set()
        service.wait_for_idle()
        completed = service.operation_status(invalidated.generation)
        assert completed.state is OperationState.IDLE
        assert completed.cancelling is False
        replacement = service.submit_text("Replacement document")
        service.wait_for_idle()
        assert service.operation_status(replacement.generation).state is OperationState.READY
    finally:
        release.set()
        service.shutdown()
