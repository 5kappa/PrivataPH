"""Non-destructive, verified UTF-8 (no BOM, LF) sanitized TXT exporter.

Zero dependency on Python's `re` or `regex` modules.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import os
from pathlib import Path
import tempfile
from typing import Callable

from privataph import __version__ as APP_VERSION
from privataph.documents.models import BoundaryKind
from privataph.engine.models import SanitizedDocument

_UTF8_BOM = b"\xef\xbb\xbf"


class ExportStatus(str, Enum):
    """Outcome states for verified sanitized export."""

    VERIFIED = "VERIFIED"
    EXPORTED_WITH_WARNINGS = "EXPORTED_WITH_WARNINGS"
    FAILED = "FAILED"


class ExportError(ValueError):
    """Controlled, privacy-safe export rejection or verification failure."""

    def __init__(self, code: str, safe_message: str) -> None:
        self.code = code
        self.safe_message = safe_message
        super().__init__(f"{code}: {safe_message}")


@dataclass(frozen=True)
class ExportReceipt:
    """Privacy-safe receipt returned after verified sanitized export publication."""

    status: ExportStatus
    output_format: str
    output_size_bytes: int
    redaction_count: int
    warning_codes: tuple[str, ...]
    catalog_version: str
    catalog_hash: str
    compiler_version: str
    app_version: str = APP_VERSION

    def to_dict(self) -> dict[str, object]:
        return {
            "status": self.status.value,
            "output_format": self.output_format,
            "output_size_bytes": self.output_size_bytes,
            "redaction_count": self.redaction_count,
            "warning_codes": list(self.warning_codes),
            "catalog_version": self.catalog_version,
            "catalog_hash": self.catalog_hash,
            "compiler_version": self.compiler_version,
            "app_version": self.app_version,
        }


def _normalized_real_path(path: Path) -> str:
    return os.path.normcase(os.path.realpath(str(path)))


def serialize_sanitized_txt(sanitized: SanitizedDocument) -> str:
    """Serialize sanitized units and structural boundaries into exact LF text."""
    if not isinstance(sanitized, SanitizedDocument):
        raise TypeError(
            "serialize_sanitized_txt accepts only a validated SanitizedDocument."
        )
    if not sanitized.units:
        return ""

    boundary_map = {
        boundary.after_unit_id: boundary.kind for boundary in sanitized.boundaries
    }
    parts: list[str] = []
    total = len(sanitized.units)
    for idx, unit in enumerate(sanitized.units):
        parts.append(unit.redacted_text)
        if idx + 1 >= total:
            continue
        bkind = boundary_map.get(unit.unit_id, BoundaryKind.LINE_BREAK)
        if bkind is BoundaryKind.CELL_BREAK:
            parts.append("\t")
        elif bkind in (BoundaryKind.PARAGRAPH_BREAK, BoundaryKind.PAGE_BREAK):
            parts.append("\n\n")
        else:
            parts.append("\n")
    return "".join(parts)


def export_txt(
    sanitized: SanitizedDocument,
    destination: Path,
    *,
    rescan_fn: Callable[[str], int],
    source_path_guard: Path | None = None,
    allow_overwrite: bool = False,
    pre_publish_check: Callable[[], None] | None = None,
) -> ExportReceipt:
    """Write, reopen, verify, rescan, and atomically publish a sanitized UTF-8 TXT file."""
    if not isinstance(sanitized, SanitizedDocument):
        raise TypeError("export_txt accepts only a validated SanitizedDocument.")
    if not isinstance(destination, Path):
        destination = Path(destination)

    if source_path_guard is not None:
        if _normalized_real_path(destination) == _normalized_real_path(source_path_guard):
            raise ExportError(
                "SOURCE_PATH_FORBIDDEN",
                "Export destination cannot overwrite the selected source file.",
            )

    if destination.exists():
        if destination.is_dir():
            raise ExportError(
                "INVALID_DESTINATION",
                "Export destination must be a file path, not a directory.",
            )
        if not allow_overwrite:
            raise ExportError(
                "DESTINATION_EXISTS",
                "Destination file already exists. Explicit confirmation is required to replace it.",
            )

    parent_dir = destination.parent
    if not parent_dir.is_dir():
        raise ExportError(
            "INVALID_DESTINATION",
            "The selected export folder does not exist.",
        )

    expected_text = serialize_sanitized_txt(sanitized)
    encoded = expected_text.encode("utf-8")
    if len(encoded) == 0:
        raise ExportError(
            "EMPTY_OUTPUT",
            "Cannot export an empty sanitized document.",
        )

    tmp_path: Path | None = None
    try:
        fd, raw_tmp = tempfile.mkstemp(
            prefix=".privataph-tmp-",
            suffix=".txt",
            dir=str(parent_dir),
        )
        tmp_path = Path(raw_tmp)
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(encoded)
                handle.flush()
                os.fsync(handle.fileno())
        except Exception:
            raise

        # Reopen temporary artifact and verify decoding, exact equality, and rescan parity.
        reopened_bytes = tmp_path.read_bytes()
        if reopened_bytes.startswith(_UTF8_BOM):
            raise ExportError(
                "EXPORT_VERIFICATION_FAILED",
                "Generated TXT verification failed: unexpected UTF-8 BOM.",
            )
        try:
            reopened_text = reopened_bytes.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise ExportError(
                "EXPORT_VERIFICATION_FAILED",
                "Generated TXT verification failed: invalid UTF-8 encoding.",
            ) from exc

        if "\r" in reopened_text or reopened_text != expected_text:
            raise ExportError(
                "EXPORT_VERIFICATION_FAILED",
                "Generated TXT verification failed: content mismatch.",
            )

        remaining_hits = rescan_fn(reopened_text)
        if remaining_hits != 0:
            raise ExportError(
                "RESCAN_LEAK_DETECTED",
                "Export verification failed: actionable identifier pattern remained after sanitization.",
            )

        if pre_publish_check is not None:
            pre_publish_check()

        try:
            if allow_overwrite:
                os.replace(str(tmp_path), str(destination))
            else:
                if destination.exists():
                    raise ExportError(
                        "DESTINATION_EXISTS",
                        "Destination file already exists. Explicit confirmation is required to replace it.",
                    )
                os.rename(str(tmp_path), str(destination))
            tmp_path = None
        except ExportError:
            raise
        except FileExistsError as exc:
            raise ExportError(
                "DESTINATION_EXISTS",
                "Destination file already exists. Explicit confirmation is required to replace it.",
            ) from exc
        except OSError as exc:
            raise ExportError(
                "PUBLICATION_FAILED",
                "Unable to publish the verified TXT file to the selected destination.",
            ) from exc

        status = (
            ExportStatus.EXPORTED_WITH_WARNINGS
            if sanitized.warning_codes
            else ExportStatus.VERIFIED
        )
        return ExportReceipt(
            status=status,
            output_format="txt",
            output_size_bytes=len(reopened_bytes),
            redaction_count=sanitized.redaction_count,
            warning_codes=sanitized.warning_codes,
            catalog_version=sanitized.catalog_version,
            catalog_hash=sanitized.catalog_hash,
            compiler_version=sanitized.compiler_version,
        )
    finally:
        if tmp_path is not None and tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
