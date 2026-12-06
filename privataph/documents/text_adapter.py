"""Paste and strict UTF-8 TXT adapters producing NormalizedDocument records.

Zero dependency on Python's `re` or `regex` modules.
"""

from __future__ import annotations

from pathlib import Path
import time
from typing import Callable

from privataph.documents.models import (
    AnchorPrecision,
    BoundaryKind,
    DocumentFormat,
    DocumentImportCancelledError,
    DocumentImportError,
    DocumentWarning,
    NormalizedDocument,
    SourceAnchor,
    StructuralBoundary,
    TextUnit,
    UnitKind,
    WarningSeverity,
)

TEXT_ADAPTER_VERSION = "0.1.0"
DEFAULT_MAX_SOURCE_BYTES = 5 * 1024 * 1024
DEFAULT_MAX_PASTE_CHARS = 500_000
DEFAULT_MAX_UNITS = 10_000

_UTF8_BOM = b"\xef\xbb\xbf"


def normalize_line_endings(raw_text: str) -> str:
    """Normalize CRLF and CR to LF without altering other characters or Unicode forms."""
    return raw_text.replace("\r\n", "\n").replace("\r", "\n")


def _check_text_budget(
    cancel_check: Callable[[], bool] | None,
    deadline_monotonic: float | None,
) -> None:
    if cancel_check is not None and cancel_check():
        raise DocumentImportCancelledError("Operation cancelled.")
    if deadline_monotonic is not None and time.monotonic() > deadline_monotonic:
        raise DocumentImportError(
            "PROCESSING_TIMEOUT",
            "Text processing exceeded the configured time budget.",
        )


def _build_text_document(
    raw_text: str,
    *,
    generation: int,
    source_format: DocumentFormat,
    adapter_name: str,
    max_chars: int,
    max_units: int,
    cancel_check: Callable[[], bool] | None = None,
    deadline_monotonic: float | None = None,
    extra_warnings: tuple[DocumentWarning, ...] = (),
) -> NormalizedDocument:
    _check_text_budget(cancel_check, deadline_monotonic)
    normalized = normalize_line_endings(raw_text)
    if len(normalized) > max_chars:
        raise DocumentImportError(
            "INPUT_TOO_LARGE",
            f"Input exceeds the maximum admitted character limit ({max_chars:,} characters).",
        )

    lines = normalized.split("\n")
    if len(lines) > max_units:
        raise DocumentImportError(
            "TOO_MANY_UNITS",
            f"Input exceeds the maximum admitted logical line limit ({max_units:,} lines).",
        )

    units: list[TextUnit] = []
    boundaries: list[StructuralBoundary] = []
    for idx, line in enumerate(lines):
        if (idx & 0x3FF) == 0:
            _check_text_budget(cancel_check, deadline_monotonic)
        unit_id = f"u{idx}"
        anchor = SourceAnchor(
            precision=AnchorPrecision.EXACT,
            line_index=idx,
            start_offset=0,
            end_offset=len(line),
        )
        units.append(
            TextUnit(
                unit_id=unit_id,
                kind=UnitKind.LINE,
                text=line,
                anchors=(anchor,),
            )
        )
        if idx + 1 < len(lines):
            boundaries.append(
                StructuralBoundary(
                    after_unit_id=unit_id,
                    before_unit_id=f"u{idx + 1}",
                    kind=BoundaryKind.LINE_BREAK,
                )
            )

    warnings = list(extra_warnings)
    if normalized == "":
        warnings.append(
            DocumentWarning(
                code="EMPTY_DOCUMENT",
                severity=WarningSeverity.BLOCKING,
                message="Input document is empty and cannot be exported.",
            )
        )

    return NormalizedDocument(
        generation=generation,
        source_format=source_format,
        adapter_name=adapter_name,
        adapter_version=TEXT_ADAPTER_VERSION,
        units=tuple(units),
        boundaries=tuple(boundaries),
        relationships=(),
        warnings=tuple(warnings),
    )


def import_paste_text(
    text: str,
    *,
    generation: int = 1,
    max_chars: int = DEFAULT_MAX_PASTE_CHARS,
    max_units: int = DEFAULT_MAX_UNITS,
    cancel_check: Callable[[], bool] | None = None,
    deadline_monotonic: float | None = None,
    extra_warnings: tuple[DocumentWarning, ...] = (),
) -> NormalizedDocument:
    """Normalize pasted plain text into an immutable NormalizedDocument."""
    if not isinstance(text, str):
        raise DocumentImportError(
            "INVALID_INPUT_TYPE",
            "Pasted input must be plain text.",
        )
    if len(text) > max_chars:
        raise DocumentImportError(
            "INPUT_TOO_LARGE",
            f"Pasted text exceeds the maximum admitted limit ({max_chars:,} characters).",
        )
    return _build_text_document(
        text,
        generation=generation,
        source_format=DocumentFormat.PASTE,
        adapter_name="paste_text_adapter",
        max_chars=max_chars,
        max_units=max_units,
        cancel_check=cancel_check,
        deadline_monotonic=deadline_monotonic,
        extra_warnings=extra_warnings,
    )


def import_txt_bytes(
    raw_bytes: bytes,
    *,
    generation: int = 1,
    max_bytes: int = DEFAULT_MAX_SOURCE_BYTES,
    max_chars: int = DEFAULT_MAX_PASTE_CHARS,
    max_units: int = DEFAULT_MAX_UNITS,
    cancel_check: Callable[[], bool] | None = None,
    deadline_monotonic: float | None = None,
    extra_warnings: tuple[DocumentWarning, ...] = (),
) -> NormalizedDocument:
    """Decode strict UTF-8 TXT bytes (stripping optional leading BOM) into NormalizedDocument."""
    if not isinstance(raw_bytes, (bytes, bytearray)):
        raise DocumentImportError(
            "INVALID_INPUT_TYPE",
            "TXT adapter requires raw byte input.",
        )
    _check_text_budget(cancel_check, deadline_monotonic)
    data = bytes(raw_bytes)
    if len(data) > max_bytes:
        raise DocumentImportError(
            "FILE_TOO_LARGE",
            f"TXT file exceeds the maximum admitted byte limit ({max_bytes:,} bytes).",
        )
    if data.startswith(_UTF8_BOM):
        data = data[len(_UTF8_BOM) :]
    try:
        decoded = data.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise DocumentImportError(
            "INVALID_UTF8",
            "The selected TXT file is not valid UTF-8 and cannot be imported.",
        ) from exc

    return _build_text_document(
        decoded,
        generation=generation,
        source_format=DocumentFormat.TXT,
        adapter_name="utf8_txt_adapter",
        max_chars=max_chars,
        max_units=max_units,
        cancel_check=cancel_check,
        deadline_monotonic=deadline_monotonic,
        extra_warnings=extra_warnings,
    )


def import_txt_file(
    path: Path,
    *,
    generation: int = 1,
    max_bytes: int = DEFAULT_MAX_SOURCE_BYTES,
    max_chars: int = DEFAULT_MAX_PASTE_CHARS,
    max_units: int = DEFAULT_MAX_UNITS,
    cancel_check: Callable[[], bool] | None = None,
    deadline_monotonic: float | None = None,
    extra_warnings: tuple[DocumentWarning, ...] = (),
) -> NormalizedDocument:
    """Read a user-selected UTF-8 TXT file read-only without modifying it."""
    if not isinstance(path, Path):
        path = Path(path)

    try:
        stat = path.stat()
    except OSError as exc:
        raise DocumentImportError(
            "FILE_READ_ERROR",
            "Unable to inspect the selected TXT file.",
        ) from exc

    if not path.is_file():
        raise DocumentImportError(
            "FILE_NOT_FOUND",
            "The selected TXT file could not be opened.",
        )

    if stat.st_size > max_bytes:
        raise DocumentImportError(
            "FILE_TOO_LARGE",
            f"TXT file exceeds the maximum admitted byte limit ({max_bytes:,} bytes).",
        )

    try:
        with path.open("rb") as handle:
            raw_bytes = handle.read(max_bytes + 1)
    except OSError as exc:
        raise DocumentImportError(
            "FILE_READ_ERROR",
            "Unable to read the selected TXT file.",
        ) from exc

    if len(raw_bytes) > max_bytes:
        raise DocumentImportError(
            "FILE_TOO_LARGE",
            f"TXT file exceeds the maximum admitted byte limit ({max_bytes:,} bytes).",
        )

    return import_txt_bytes(
        raw_bytes,
        generation=generation,
        max_bytes=max_bytes,
        max_chars=max_chars,
        max_units=max_units,
        cancel_check=cancel_check,
        deadline_monotonic=deadline_monotonic,
        extra_warnings=extra_warnings,
    )
