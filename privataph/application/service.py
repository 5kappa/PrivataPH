"""Application orchestration service managing session, worker, review, and export."""

from __future__ import annotations

from concurrent.futures import Future, ThreadPoolExecutor, TimeoutError
import os
from pathlib import Path
import threading
import time
from typing import Callable, Sequence

from privataph import __version__ as APP_VERSION
from privataph.application.limits import ApplicationLimits
from privataph.application.models import (
    APPROVED_PRIVACY_NOTICE,
    APPROVED_PRIVACY_SUPPORTING_SENTENCE,
    OperationStage,
    OperationState,
    OperationStatus,
    SafeError,
    ServiceError,
)
from privataph.automata import (
    CompiledCatalog,
    VALID_STAGES,
    compile_catalog,
    export_automaton_view,
    export_pipeline_summary,
)
from privataph.catalog import load_catalog
from privataph.documents import (
    DocumentImportCancelledError,
    DocumentImportError,
    DocumentFormat,
    NormalizedDocument,
    UnitKind,
    import_paste_text,
    import_txt_file,
)
from privataph.documents.docx_adapter import import_docx_bytes, read_docx_file_bytes
from privataph.documents.pdf_adapter import import_pdf_bytes, read_pdf_file_bytes
from privataph.engine import (
    AnalysisResult,
    EngineCancelledError,
    EngineLimitExceededError,
    RedactionEngine,
)
from privataph.engine.models import SanitizedDocument
from privataph.previews.docx_preview import DocxPreview, PreviewError, convert_docx_preview, prepare_pdf_preview, render_docx_page
from privataph.exporters import (
    ExportError,
    ExportReceipt,
    export_docx,
    export_pdf,
    export_txt,
    serialize_sanitized_txt,
)


def _normalized_real_path(path: Path) -> str:
    return os.path.normcase(os.path.realpath(str(path)))


class PrivataPHService:
    """Single-document ephemeral session orchestrator for PrivataPH."""

    def __init__(
        self,
        *,
        compiled_catalog: CompiledCatalog | None = None,
        limits: ApplicationLimits | None = None,
    ) -> None:
        if compiled_catalog is None:
            catalog = load_catalog()
            compiled_catalog = compile_catalog(catalog)
        self.compiled_catalog = compiled_catalog
        self.catalog = compiled_catalog.catalog
        self.limits = limits or ApplicationLimits()
        self.engine = RedactionEngine(compiled_catalog)

        self._lock = threading.Lock()
        self._executor = ThreadPoolExecutor(
            max_workers=1,
            thread_name_prefix="privataph-worker",
        )
        self._closed = False
        self._generation = 0
        self._state = OperationState.IDLE
        self._stage = OperationStage.IDLE
        self._error: SafeError | None = None
        self._active_doc: NormalizedDocument | None = None
        self._active_result: AnalysisResult | None = None
        self._active_source_path: Path | None = None
        self._active_docx_bytes: bytes | None = None
        self._active_pdf_bytes: bytes | None = None
        self._docx_preview: DocxPreview | None = None
        self._preview_state = "IDLE"
        self._preview_error: SafeError | None = None
        # An unresolved cleanup failure belongs to the service, not a document generation.
        self._preview_cleanup_error: SafeError | None = None
        self._preview_cancel: threading.Event | None = None
        self._preview_future: Future[None] | None = None
        self._review_fetched = False
        self._review_confirmed = False
        self._acknowledged_warnings: frozenset[str] = frozenset()
        self._last_receipt: ExportReceipt | None = None
        self._cancel_event: threading.Event | None = None
        self._active_future: Future[None] | None = None

    def _clear_session_locked(self) -> None:
        self._cancel_preview_locked()
        self._docx_preview = None
        self._preview_state = "IDLE"
        self._preview_error = None
        self._active_doc = None
        self._active_result = None
        self._active_source_path = None
        self._active_docx_bytes = None
        self._active_pdf_bytes = None
        self._review_fetched = False
        self._review_confirmed = False
        self._acknowledged_warnings = frozenset()
        self._last_receipt = None

    def _cancel_preview_locked(self) -> None:
        if self._preview_cancel is not None:
            self._preview_cancel.set()
            self._preview_cancel = None
            self._preview_state = "READY" if self._docx_preview is not None else "IDLE"
            self._preview_error = None

    def _require_not_busy_locked(self) -> None:
        if self._closed:
            raise ServiceError("SERVICE_CLOSED", "Application session is closing.")
        if self._state is OperationState.CANCELLING or (self._active_future is not None and not self._active_future.done()):
            raise ServiceError(
                "OPERATION_IN_PROGRESS",
                "Another operation is still running. Wait or cancel before starting a new document.",
            )

    def _require_generation_locked(self, generation: object) -> int:
        if type(generation) is not int or generation <= 0:
            raise ServiceError("INVALID_GENERATION", "Invalid document session generation.")
        if generation != self._generation:
            raise ServiceError(
                "STALE_GENERATION",
                "This document session is no longer active.",
            )
        return generation

    def _status_locked(self) -> OperationStatus:
        unit_count = len(self._active_doc.units) if self._active_doc is not None else 0
        finding_count = (
            len(self._active_result.findings) if self._active_result is not None else 0
        )
        warning_count = (
            len(self._active_doc.warnings) if self._active_doc is not None else 0
        )
        cancelling = (
            self._cancel_event is not None and self._cancel_event.is_set()
        ) or self._state is OperationState.CANCELLING
        return OperationStatus(
            generation=self._generation,
            state=self._state,
            stage=self._stage,
            unit_count=unit_count,
            finding_count=finding_count,
            warning_count=warning_count,
            cancelling=cancelling,
            error=self._error,
            receipt=self._last_receipt,
            preview_cleanup_error=self._preview_cleanup_error,
        )

    def catalog_summary(self) -> dict[str, object]:
        """Return safe catalog metadata, patterns, and privacy statements."""
        return {
            "app_version": APP_VERSION,
            "schema_version": self.catalog.schema_version,
            "catalog_version": self.catalog.catalog_version,
            "catalog_hash": self.catalog.catalog_hash,
            "compiler_version": self.compiled_catalog.compiler_version,
            "limits": {
                "is_measured": self.limits.is_measured,
                "max_source_bytes": self.limits.max_source_bytes,
                "max_paste_chars": self.limits.max_paste_chars,
                "max_extracted_chars": self.limits.max_extracted_chars,
                "max_units": self.limits.max_units,
                "max_pdf_pages": self.limits.max_pdf_pages,
                "max_pdf_objects": self.limits.max_pdf_objects,
                "max_docx_zip_members": self.limits.max_docx_zip_members,
                "max_docx_expanded_bytes": self.limits.max_docx_expanded_bytes,
                "max_findings": self.limits.max_findings,
                "max_processing_seconds": self.limits.max_processing_seconds,
                "max_diagram_states": self.limits.max_diagram_states,
                "max_diagram_edges": self.limits.max_diagram_edges,
                "max_table_rows": self.limits.max_table_rows,
                "max_trace_events": self.limits.max_trace_events,
            },
            "privacy_notice": APPROVED_PRIVACY_NOTICE,
            "privacy_supporting_sentence": APPROVED_PRIVACY_SUPPORTING_SENTENCE,
            "patterns": [
                {
                    "id": p.id,
                    "priority": p.priority,
                    "boundary_policy": p.boundary_policy.value,
                    "normalizer": p.normalizer.value,
                    "mask_policy": p.mask_policy.value,
                    "redaction_requirement": p.redaction_requirement.value,
                    "max_display_length": p.max_display_length,
                    "context_labels": list(p.context_labels),
                    "variants": [
                        {
                            "id": v.id,
                            "expression": v.expression,
                            "classification_requirement": v.classification_requirement.value,
                            "max_display_length": v.max_display_length,
                        }
                        for v in p.variants
                    ],
                }
                for p in self.catalog.patterns
            ],
            "valid_stages": list(VALID_STAGES),
        }

    def automaton_view(self, pattern_id: str, stage: str) -> dict[str, object]:
        """Return a bounded educational view of a catalog pattern or combined pipeline."""
        if not isinstance(pattern_id, str) or not isinstance(stage, str):
            raise ServiceError("INVALID_ARGUMENT", "Pattern ID and stage must be strings.")
        if stage not in VALID_STAGES:
            raise ServiceError(
                "INVALID_STAGE",
                f"Stage must be one of: {', '.join(VALID_STAGES)}.",
            )

        if pattern_id in ("COMBINED", "catalog:combined"):
            pipeline = self.compiled_catalog.combined
            variants_meta: list[dict[str, object]] = [
                {
                    "id": f"{p.id}:{v.id}",
                    "expression": v.expression,
                    "classification_requirement": v.classification_requirement.value,
                    "max_display_length": v.max_display_length,
                }
                for p in self.catalog.patterns
                for v in p.variants
            ]
            context_labels: list[str] = []
            sources: list[dict[str, str]] = []
            display_pattern_id = "COMBINED"
        else:
            try:
                pipeline = self.compiled_catalog.get_pattern_pipeline(pattern_id)
                pattern = self.catalog.get_pattern(pattern_id)
            except KeyError as exc:
                raise ServiceError(
                    "UNKNOWN_PATTERN",
                    f"Unknown catalog pattern {pattern_id!r}.",
                ) from exc
            variants_meta = [
                {
                    "id": v.id,
                    "expression": v.expression,
                    "classification_requirement": v.classification_requirement.value,
                    "max_display_length": v.max_display_length,
                }
                for v in pattern.variants
            ]
            context_labels = list(pattern.context_labels)
            sources = [{"title": s.title, "url": s.url} for s in pattern.sources]
            display_pattern_id = pattern.id

        view = export_automaton_view(
            pipeline,
            stage,
            max_diagram_states=self.limits.max_diagram_states,
            max_diagram_edges=self.limits.max_diagram_edges,
            max_table_rows=self.limits.max_table_rows,
        )
        summary = export_pipeline_summary(pipeline)
        return {
            "pattern_id": display_pattern_id,
            "machine_id": pipeline.machine_id,
            "stage": stage,
            "variants": variants_meta,
            "context_labels": context_labels,
            "sources": sources,
            "pipeline_summary": summary.to_dict(),
            "view": view.to_dict(),
        }

    def submit_text(self, text: str) -> OperationStatus:
        """Validate pasted text preflight limits and start background analysis."""
        if not isinstance(text, str):
            raise ServiceError("INVALID_INPUT_TYPE", "Submitted text must be a string.")
        if len(text) > self.limits.max_paste_chars:
            raise ServiceError(
                "INPUT_TOO_LARGE",
                f"Pasted text exceeds the maximum admitted limit ({self.limits.max_paste_chars:,} characters).",
            )

        with self._lock:
            self._require_not_busy_locked()
            self._generation += 1
            gen = self._generation
            self._clear_session_locked()
            self._error = None
            self._state = OperationState.BUSY
            self._stage = OperationStage.IMPORTING
            cancel_event = threading.Event()
            self._cancel_event = cancel_event
            self._active_future = self._executor.submit(
                self._run_analysis_job,
                gen,
                cancel_event,
                lambda deadline_monotonic: (
                    import_paste_text(
                        text,
                        generation=gen,
                        max_chars=self.limits.max_extracted_chars,
                        max_units=self.limits.max_units,
                        cancel_check=cancel_event.is_set,
                        deadline_monotonic=deadline_monotonic,
                    ),
                    None,
                ),
                None,
            )
            return self._status_locked()

    def open_file_path(self, path: Path) -> OperationStatus:
        """Validate selected file preflight rules and start background analysis."""
        if not isinstance(path, Path):
            path = Path(path)

        suffix = path.suffix.lower()
        if suffix in (".doc", ".docm"):
            raise ServiceError(
                "UNSUPPORTED_FORMAT",
                "Legacy .doc and macro-enabled .docm files are not supported. Supported formats are UTF-8 .txt, machine-readable .pdf, and ordinary .docx.",
            )
        if suffix not in (".txt", ".pdf", ".docx"):
            raise ServiceError(
                "UNSUPPORTED_FORMAT",
                "Only UTF-8 .txt, machine-readable .pdf, and ordinary .docx files are supported.",
            )

        try:
            stat = path.stat()
        except OSError as exc:
            raise ServiceError(
                "FILE_READ_ERROR",
                "Unable to inspect the selected file.",
            ) from exc

        if not path.is_file():
            raise ServiceError(
                "FILE_NOT_FOUND",
                "The selected file does not exist.",
            )
        if stat.st_size > self.limits.max_source_bytes:
            raise ServiceError(
                "FILE_TOO_LARGE",
                f"Selected file exceeds the maximum admitted limit ({self.limits.max_source_bytes:,} bytes).",
            )

        with self._lock:
            self._require_not_busy_locked()
            self._generation += 1
            gen = self._generation
            self._clear_session_locked()
            self._active_source_path = path
            self._error = None
            self._state = OperationState.BUSY
            self._stage = OperationStage.IMPORTING
            cancel_event = threading.Event()
            self._cancel_event = cancel_event

            if suffix == ".pdf":
                def _import_fn(deadline_monotonic: float) -> tuple[NormalizedDocument, bytes | None]:
                    snapshot = read_pdf_file_bytes(path, max_bytes=self.limits.max_source_bytes)
                    return import_pdf_bytes(
                        snapshot,
                        generation=gen,
                        max_bytes=self.limits.max_source_bytes,
                        max_pages=self.limits.max_pdf_pages,
                        max_objects=self.limits.max_pdf_objects,
                        max_chars=self.limits.max_extracted_chars,
                        max_units=self.limits.max_units,
                        cancel_check=cancel_event.is_set,
                        deadline_monotonic=deadline_monotonic,
                    ), snapshot
            elif suffix == ".docx":
                def _import_fn(deadline_monotonic: float) -> tuple[NormalizedDocument, bytes | None]:
                    snapshot = read_docx_file_bytes(
                        path,
                        max_bytes=self.limits.max_source_bytes,
                        cancel_check=cancel_event.is_set,
                        deadline_monotonic=deadline_monotonic,
                    )
                    return import_docx_bytes(
                        snapshot,
                        generation=gen,
                        max_bytes=self.limits.max_source_bytes,
                        max_zip_members=self.limits.max_docx_zip_members,
                        max_expanded_bytes=self.limits.max_docx_expanded_bytes,
                        max_chars=self.limits.max_extracted_chars,
                        max_units=self.limits.max_units,
                        cancel_check=cancel_event.is_set,
                        deadline_monotonic=deadline_monotonic,
                    ), snapshot
            else:
                def _import_fn(deadline_monotonic: float) -> tuple[NormalizedDocument, bytes | None]:
                    return import_txt_file(
                        path,
                        generation=gen,
                        max_bytes=self.limits.max_source_bytes,
                        max_chars=self.limits.max_extracted_chars,
                        max_units=self.limits.max_units,
                        cancel_check=cancel_event.is_set,
                        deadline_monotonic=deadline_monotonic,
                    ), None

            self._active_future = self._executor.submit(
                self._run_analysis_job,
                gen,
                cancel_event,
                _import_fn,
                path,
            )
            return self._status_locked()

    def _run_analysis_job(
        self,
        gen: int,
        cancel_event: threading.Event,
        import_fn: Callable[[float], tuple[NormalizedDocument, bytes | None]],
        source_path: Path | None,
    ) -> None:
        deadline = time.monotonic() + self.limits.max_processing_seconds
        try:
            if cancel_event.is_set():
                raise EngineCancelledError("Operation cancelled.")

            doc, source_bytes = import_fn(deadline)
            if cancel_event.is_set():
                raise EngineCancelledError("Operation cancelled.")
            if doc.total_code_points > self.limits.max_extracted_chars:
                raise EngineLimitExceededError(
                    f"Document exceeds maximum extracted character limit ({self.limits.max_extracted_chars:,})."
                )

            with self._lock:
                if self._generation != gen or cancel_event.is_set():
                    raise EngineCancelledError("Operation superseded.")
                self._stage = OperationStage.SCANNING

            result = self.engine.analyze_document(
                doc,
                max_trace_events=self.limits.max_trace_events,
                max_findings=self.limits.max_findings,
                cancel_check=cancel_event.is_set,
                deadline_monotonic=deadline,
            )

            with self._lock:
                if self._generation != gen or cancel_event.is_set() or self._closed:
                    return
                self._active_doc = doc
                self._active_result = result
                self._active_source_path = source_path
                self._active_docx_bytes = source_bytes if doc.source_format is DocumentFormat.DOCX else None
                self._active_pdf_bytes = source_bytes if doc.source_format is DocumentFormat.PDF else None
                self._state = OperationState.READY
                self._stage = OperationStage.READY_FOR_REVIEW
                self._error = None
        except (EngineCancelledError, DocumentImportCancelledError):
            with self._lock:
                if self._generation == gen:
                    self._clear_session_locked()
                    self._state = OperationState.IDLE
                    self._stage = OperationStage.CANCELLED
                    self._error = None
        except DocumentImportError as exc:
            with self._lock:
                if self._generation == gen:
                    self._clear_session_locked()
                    self._state = OperationState.FAILED
                    self._stage = OperationStage.FAILED
                    self._error = SafeError(exc.code, exc.safe_message)
        except EngineLimitExceededError as exc:
            with self._lock:
                if self._generation == gen:
                    self._clear_session_locked()
                    self._state = OperationState.FAILED
                    self._stage = OperationStage.FAILED
                    self._error = SafeError("LIMIT_EXCEEDED", str(exc))
        except Exception:
            with self._lock:
                if self._generation == gen:
                    self._clear_session_locked()
                    self._state = OperationState.FAILED
                    self._stage = OperationStage.FAILED
                    self._error = SafeError(
                        "INTERNAL_ERROR",
                        "Document processing failed safely.",
                    )
        finally:
            with self._lock:
                if self._cancel_event is cancel_event:
                    self._cancel_event = None
                    if self._state is OperationState.CANCELLING and not self._closed:
                        self._state = OperationState.IDLE
                        self._stage = OperationStage.CANCELLED
                        self._error = None

    def operation_status(self, generation: int) -> OperationStatus:
        """Return bounded progress and state metadata for the active generation."""
        with self._lock:
            self._require_generation_locked(generation)
            return self._status_locked()

    def get_review(self, generation: int) -> dict[str, object]:
        """Return complete admitted review content, findings, and warnings."""
        with self._lock:
            self._require_generation_locked(generation)
            if (
                self._state is not OperationState.READY
                or self._active_doc is None
                or self._active_result is None
            ):
                raise ServiceError(
                    "DOCUMENT_NOT_READY",
                    "Document analysis is not ready for review.",
                )
            doc = self._active_doc
            result = self._active_result
            self._review_fetched = True

            unit_map = {u.unit_id: u for u in doc.units}
            sanitized_map = {u.unit_id: u for u in result.sanitized.units}

            units_payload = [
                {
                    "unit_id": u.unit_id,
                    "kind": u.kind.value,
                    "text": u.text,
                    "redacted_text": sanitized_map[u.unit_id].redacted_text,
                    "anchors": [a.to_dict() for a in u.anchors],
                    "soft_joins": [j.to_dict() for j in u.soft_joins],
                    "table_row_id": u.table_row_id,
                    "table_col_index": u.table_col_index,
                }
                for u in doc.units
            ]
            findings_payload = [
                f.to_dict(unit_text=unit_map[f.unit_id].text)
                for f in result.findings
            ]
            warnings_payload = [w.to_dict() for w in doc.warnings]

            page_count = len(
                {
                    a.page_index
                    for u in doc.units
                    for a in u.anchors
                    if a.page_index is not None
                }
            )
            soft_join_count = sum(len(u.soft_joins) for u in doc.units)
            table_cell_count = sum(1 for u in doc.units if u.kind is UnitKind.TABLE_CELL)
            relationship_count = len(doc.relationships)

            specific_count = sum(
                1 for f in result.findings if f.is_specific_classification
            )
            overlapping_count = sum(
                1 for f in result.findings if f.classification == "OVERLAPPING_FORMATS"
            )
            context_required_count = sum(
                1 for f in result.findings if f.classification == "CONTEXT_REQUIRED"
            )

            return {
                "generation": generation,
                "source_format": doc.source_format.value,
                "adapter_name": doc.adapter_name,
                "adapter_version": doc.adapter_version,
                "has_blocking_warnings": doc.has_blocking_warnings,
                "acknowledgeable_warning_codes": list(doc.acknowledgeable_warning_codes),
                "review_confirmed": self._review_confirmed,
                "acknowledged_warning_codes": sorted(self._acknowledged_warnings),
                "units": units_payload,
                "findings": findings_payload,
                "warnings": warnings_payload,
                "sanitized_preview_text": serialize_sanitized_txt(result.sanitized),
                "summary": {
                    "unit_count": len(doc.units),
                    "page_count": page_count,
                    "soft_join_count": soft_join_count,
                    "table_cell_count": table_cell_count,
                    "relationship_count": relationship_count,
                    "total_code_points": doc.total_code_points,
                    "finding_count": len(result.findings),
                    "specific_count": specific_count,
                    "overlapping_count": overlapping_count,
                    "context_required_count": context_required_count,
                    "warning_count": len(doc.warnings),
                },
            }

    def docx_preview(self, generation: int, start: bool = False) -> dict[str, object]:
        """Request/poll DOCX or PDF pages; retain the existing bridge method name."""
        if type(start) is not bool:
            raise ServiceError("INVALID_ARGUMENT", "Invalid preview request.")
        with self._lock:
            self._require_generation_locked(generation)
            if self._active_doc is None or self._active_doc.source_format not in (DocumentFormat.DOCX, DocumentFormat.PDF):
                raise ServiceError("PREVIEW_UNAVAILABLE", "Original-page preview is available for DOCX and PDF documents.")
            snapshot = self._active_pdf_bytes if self._active_doc.source_format is DocumentFormat.PDF else self._active_docx_bytes
            if start and self._preview_state not in ("BUSY", "READY"):
                if self._state is not OperationState.READY or self._active_result is None or snapshot is None:
                    raise ServiceError("DOCUMENT_NOT_READY", "Wait for document processing before loading original pages.")
                event = threading.Event()
                self._preview_cancel = event
                self._preview_state = "BUSY"
                self._preview_error = None
                self._preview_future = self._executor.submit(
                    self._run_docx_preview, generation, event, snapshot,
                    self._active_doc, self._active_result.findings,
                )
            preview = self._docx_preview
            return {
                "source_format": self._active_doc.source_format.value,
                "state": self._preview_state,
                "page_count": preview.page_count if preview else 0,
                "mapped_count": len(preview.mapped_ids) if preview else 0,
                "unmapped_count": len(preview.unmapped_ids) if preview else 0,
                "finding_pages": dict(preview.finding_pages) if preview else {},
                "error": self._preview_error.to_dict() if self._preview_error else None,
            }

    def _run_docx_preview(self, generation, event, snapshot, document, findings) -> None:
        preview, error = None, None
        try:
            if event.is_set():
                return
            try:
                if document.source_format is DocumentFormat.PDF:
                    preview = prepare_pdf_preview(
                        snapshot, findings, document=document, max_pages=self.limits.max_pdf_pages,
                        cancel_check=event.is_set, timeout_seconds=min(30, self.limits.max_processing_seconds),
                    )
                else:
                    preview = convert_docx_preview(
                        snapshot, document, findings, cancel_check=event.is_set,
                        timeout_seconds=min(30, self.limits.max_processing_seconds),
                        max_source_bytes=self.limits.max_source_bytes, max_pages=self.limits.max_pdf_pages,
                    )
            except PreviewError as exc:
                error = SafeError(exc.code, str(exc))
            except Exception:
                error = SafeError("PREVIEW_FAILED", "Original pages are unavailable; extracted text remains available.")
            with self._lock:
                if self._closed or self._generation != generation or self._preview_cancel is not event or event.is_set():
                    return
                self._preview_cancel = None
                self._docx_preview = preview
                self._preview_error = error
                self._preview_state = "READY" if preview else "FAILED"
        finally:
            with self._lock:
                cleanup_failed = error is not None and error.code == "PREVIEW_CLEANUP_FAILED"
                if not self._closed and cleanup_failed:
                    self._preview_cleanup_error = error
                if not self._closed and event.is_set() and self._state is OperationState.CANCELLING and self._cancel_event is None:
                    self._state = OperationState.FAILED if cleanup_failed else OperationState.IDLE
                    self._stage = OperationStage.FAILED if cleanup_failed else OperationStage.CANCELLED
                    self._error = error if cleanup_failed else None

    def docx_preview_page(self, generation: int, page_index: int) -> dict[str, object]:
        with self._lock:
            self._require_generation_locked(generation)
            preview = self._docx_preview
            if preview is None:
                raise ServiceError("PREVIEW_NOT_READY", "Original pages are not ready.")
            if type(page_index) is not int or not 0 <= page_index < preview.page_count:
                raise ServiceError("INVALID_PAGE", "Invalid preview page.")
            future = self._executor.submit(self._render_docx_page, generation, preview, page_index)
        try:
            return future.result(timeout=self.limits.max_processing_seconds)
        except TimeoutError:
            future.cancel()
            raise ServiceError("PREVIEW_TIMEOUT", "Page rendering exceeded its time limit.") from None

    def _render_docx_page(self, generation, preview, page_index) -> dict[str, object]:
        with self._lock:
            self._require_generation_locked(generation)
            if self._docx_preview is not preview:
                raise ServiceError("PREVIEW_NOT_READY", "Original pages are no longer available.")
        try:
            image = render_docx_page(preview, page_index)
        except PreviewError as exc:
            raise ServiceError(exc.code, str(exc)) from None
        with self._lock:
            self._require_generation_locked(generation)
            if self._docx_preview is not preview:
                raise ServiceError("PREVIEW_NOT_READY", "Original pages are no longer available.")
        return {"page_index": page_index, "page_count": preview.page_count, "image": image}

    def get_trace(
        self,
        generation: int,
        finding_id: str | None = None,
    ) -> dict[str, object]:
        """Return a bounded, privacy-safe trace for the document or one finding."""
        with self._lock:
            self._require_generation_locked(generation)
            if self._state is not OperationState.READY or self._active_result is None:
                raise ServiceError(
                    "DOCUMENT_NOT_READY",
                    "Document analysis is not ready for trace inspection.",
                )
            if finding_id is None or finding_id == "":
                return self._active_result.document_trace.to_dict()
            if not isinstance(finding_id, str):
                raise ServiceError("INVALID_ARGUMENT", "finding_id must be a string.")
            try:
                trace = self._active_result.get_finding_trace(finding_id)
            except KeyError as exc:
                raise ServiceError(
                    "UNKNOWN_FINDING",
                    f"Unknown finding {finding_id!r}.",
                ) from exc
            return trace.to_dict()

    def confirm_review(
        self,
        generation: int,
        acknowledged_warning_codes: Sequence[str],
    ) -> dict[str, object]:
        """Verify review display and required warning acknowledgements before export."""
        if isinstance(acknowledged_warning_codes, (str, bytes)) or not isinstance(
            acknowledged_warning_codes, Sequence
        ):
            raise ServiceError(
                "INVALID_ARGUMENT",
                "acknowledged_warning_codes must be a list of warning code strings.",
            )
        ack_set = frozenset(str(code) for code in acknowledged_warning_codes)

        with self._lock:
            self._require_generation_locked(generation)
            if self._state is not OperationState.READY or self._active_doc is None:
                raise ServiceError(
                    "DOCUMENT_NOT_READY",
                    "Document analysis is not ready for review confirmation.",
                )
            if not self._review_fetched:
                raise ServiceError(
                    "REVIEW_NOT_VIEWED",
                    "Review findings and warnings must be displayed before confirming.",
                )
            if self._active_doc.has_blocking_warnings:
                raise ServiceError(
                    "BLOCKING_WARNINGS_PRESENT",
                    "Export is prohibited while blocking warnings are present.",
                )

            required = frozenset(self._active_doc.acknowledgeable_warning_codes)
            missing = sorted(required - ack_set)
            if missing:
                raise ServiceError(
                    "UNACKNOWLEDGED_WARNINGS",
                    f"Acknowledge all warnings before confirming: {', '.join(missing)}.",
                )

            self._acknowledged_warnings = required
            self._review_confirmed = True
            return {
                "confirmed": True,
                "generation": generation,
                "acknowledged_warning_codes": sorted(required),
                "export_allowed": True,
            }

    def _verify_export_gates_locked(
        self, generation: int, fmt: str, *, expected_state: OperationState = OperationState.READY
    ) -> None:
        self._require_generation_locked(generation)
        if fmt not in ("txt", "pdf", "docx"):
            raise ServiceError(
                "UNSUPPORTED_EXPORT_FORMAT",
                "Only sanitized TXT, PDF, and DOCX exports are supported.",
            )
        if (
            self._state is not expected_state
            or self._active_doc is None
            or self._active_result is None
        ):
            raise ServiceError(
                "DOCUMENT_NOT_READY",
                "Document analysis is not ready for export.",
            )
        if not self._review_fetched or not self._review_confirmed:
            raise ServiceError(
                "REVIEW_NOT_CONFIRMED",
                "Explicit review confirmation is required before export.",
            )
        if self._active_doc.has_blocking_warnings:
            raise ServiceError(
                "BLOCKING_WARNINGS_PRESENT",
                "Export is prohibited while blocking warnings are present.",
            )
        required = frozenset(self._active_doc.acknowledgeable_warning_codes)
        if not required.issubset(self._acknowledged_warnings):
            raise ServiceError(
                "UNACKNOWLEDGED_WARNINGS",
                "Acknowledge all warnings before export.",
            )

    def check_export_preconditions(self, generation: int, fmt: str = "txt") -> None:
        """Verify review and warning gates before presenting the destination dialog."""
        with self._lock:
            self._require_not_busy_locked()
            self._verify_export_gates_locked(generation, fmt)

    def check_destination_path(
        self, generation: int, destination: Path
    ) -> tuple[bool, bool]:
        """Return `(is_source_collision, exists_on_disk)` for a chosen destination."""
        if not isinstance(destination, Path):
            destination = Path(destination)
        with self._lock:
            self._require_generation_locked(generation)
            is_source = (
                self._active_source_path is not None
                and _normalized_real_path(destination)
                == _normalized_real_path(self._active_source_path)
            )
        return is_source, destination.exists()

    def export_document(
        self,
        generation: int,
        fmt: str,
        destination: Path,
        *,
        allow_overwrite: bool = False,
    ) -> OperationStatus:
        """Start verified sanitized export on the single operation worker."""
        with self._lock:
            self._require_not_busy_locked()
            self._verify_export_gates_locked(generation, fmt)
            assert self._active_result is not None
            self._cancel_preview_locked()
            cancel_event = threading.Event()
            self._cancel_event = cancel_event
            self._last_receipt = None
            self._error = None
            self._state = OperationState.BUSY
            self._stage = OperationStage.EXPORTING
            self._active_future = self._executor.submit(
                self._run_export_job,
                generation,
                cancel_event,
                fmt,
                destination,
                allow_overwrite,
                self._active_result.sanitized,
                self._active_source_path,
            )
            return self._status_locked()

    def _run_export_job(
        self,
        generation: int,
        cancel_event: threading.Event,
        fmt: str,
        destination: Path,
        allow_overwrite: bool,
        sanitized: SanitizedDocument,
        source_guard: Path | None,
    ) -> None:
        def check_active_locked() -> None:
            if self._closed or cancel_event.is_set() or self._generation != generation:
                raise EngineCancelledError("Export cancelled.")

        def pre_publish_check() -> None:
            with self._lock:
                check_active_locked()
                self._verify_export_gates_locked(
                    generation, fmt, expected_state=OperationState.BUSY
                )

        def rescan(text: str) -> int:
            with self._lock:
                check_active_locked()
                self._stage = OperationStage.VERIFYING
            return self.engine.count_actionable_hits(text)

        if fmt == "pdf":
            exporter_fn = export_pdf
        elif fmt == "docx":
            exporter_fn = export_docx
        else:
            exporter_fn = export_txt
        try:
            pre_publish_check()
            receipt = exporter_fn(
                sanitized,
                destination,
                rescan_fn=rescan,
                source_path_guard=source_guard,
                allow_overwrite=allow_overwrite,
                pre_publish_check=pre_publish_check,
            )
            with self._lock:
                check_active_locked()
                self._last_receipt = receipt
                self._state = OperationState.READY
                self._stage = OperationStage.EXPORTED
        except EngineCancelledError:
            pass
        except Exception as exc:
            with self._lock:
                if self._generation == generation and not cancel_event.is_set() and not self._closed:
                    # Retain review so a format-specific failure still permits TXT fallback.
                    self._state = OperationState.READY
                    self._stage = OperationStage.FAILED
                    self._error = (
                        SafeError(exc.code, exc.safe_message)
                        if isinstance(exc, (ExportError, ServiceError))
                        else SafeError("INTERNAL_ERROR", "Export failed safely.")
                    )
        finally:
            with self._lock:
                if self._cancel_event is cancel_event:
                    self._cancel_event = None
                    if self._state is OperationState.CANCELLING and not self._closed:
                        self._state = OperationState.IDLE
                        self._stage = OperationStage.CANCELLED
                        self._error = None

    def cancel(self, generation: int) -> OperationStatus:
        """Cooperatively cancel an active operation and invalidate the generation."""
        with self._lock:
            self._require_generation_locked(generation)
            if self._cancel_event is not None:
                self._cancel_event.set()
            # Cleanup clears this event under the lock before the future completes.
            cleanup_pending = self._cancel_event is not None or self._preview_cancel is not None
            self._generation += 1
            self._clear_session_locked()
            self._error = None
            if cleanup_pending:
                self._state = OperationState.CANCELLING
                self._stage = OperationStage.CANCELLED
            else:
                self._cancel_event = None
                self._state = OperationState.IDLE
                self._stage = OperationStage.CANCELLED
            return self._status_locked()

    def close_document(self, generation: int) -> OperationStatus:
        """Close the active document, invalidate its generation, and clear session state."""
        with self._lock:
            self._require_generation_locked(generation)
            if self._cancel_event is not None:
                self._cancel_event.set()
            cleanup_pending = self._cancel_event is not None or self._preview_cancel is not None
            self._generation += 1
            self._clear_session_locked()
            self._error = None
            self._state = OperationState.CANCELLING if cleanup_pending else OperationState.IDLE
            self._stage = OperationStage.CANCELLED if cleanup_pending else OperationStage.IDLE
            return self._status_locked()

    def wait_for_idle(self, timeout: float = 10.0) -> None:
        """Wait for any active background worker future to finish (used in tests/shutdown)."""
        with self._lock:
            futures = (self._active_future, self._preview_future)
        deadline = time.monotonic() + timeout
        for future in futures:
            if future is not None:
                future.result(timeout=max(0, deadline - time.monotonic()))

    def shutdown(self) -> None:
        """Cancel any active worker, clear all session data, and stop the executor."""
        with self._lock:
            self._closed = True
            if self._cancel_event is not None:
                self._cancel_event.set()
            self._generation += 1
            self._clear_session_locked()
            self._state = OperationState.IDLE
            self._stage = OperationStage.IDLE
            self._error = None
        self._executor.shutdown(wait=True)
