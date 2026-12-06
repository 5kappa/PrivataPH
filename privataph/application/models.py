"""Application status models, privacy notices, and safe service exceptions."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from privataph.exporters import ExportReceipt

APPROVED_PRIVACY_NOTICE = (
    "PrivataPH is an academic, local-first redaction tool that uses formally "
    "constructed and minimized finite automata to detect and mask selected Philippine "
    "identifier formats in extracted document text. It is intended to assist "
    "privacy-preserving document preparation. It is not an NPC certification, a "
    "legal-compliance determination, or a substitute for human review, a privacy impact "
    "assessment, or the organizational, physical, and technical safeguards required of "
    "entities that process personal data."
)

APPROVED_PRIVACY_SUPPORTING_SENTENCE = (
    "The design draws from data-minimization, privacy-by-design/default, and "
    "reasonable-security principles under Republic Act No. 10173, its Implementing Rules "
    "and Regulations, and relevant National Privacy Commission guidance; use of the tool "
    "does not by itself establish compliance."
)


class OperationState(str, Enum):
    """High-level single-document lifecycle state."""

    IDLE = "IDLE"
    BUSY = "BUSY"
    READY = "READY"
    CANCELLING = "CANCELLING"
    FAILED = "FAILED"


class OperationStage(str, Enum):
    """Granular processing stage shown during background operations."""

    IDLE = "IDLE"
    IMPORTING = "IMPORTING"
    SCANNING = "SCANNING"
    RESOLVING = "RESOLVING"
    EXPORTING = "EXPORTING"
    VERIFYING = "VERIFYING"
    EXPORTED = "EXPORTED"
    READY_FOR_REVIEW = "READY_FOR_REVIEW"
    CANCELLED = "CANCELLED"
    FAILED = "FAILED"


class ServiceError(RuntimeError):
    """Controlled, privacy-safe application-layer error."""

    def __init__(self, code: str, safe_message: str) -> None:
        self.code = code
        self.safe_message = safe_message
        super().__init__(f"{code}: {safe_message}")


@dataclass(frozen=True)
class SafeError:
    """Privacy-safe error payload free of raw PII, paths, or stack traces."""

    code: str
    message: str

    def to_dict(self) -> dict[str, str]:
        return {"code": self.code, "message": self.message}


@dataclass(frozen=True)
class OperationStatus:
    """Bounded status snapshot for the active generation."""

    generation: int
    state: OperationState
    stage: OperationStage
    unit_count: int
    finding_count: int
    warning_count: int
    cancelling: bool
    error: SafeError | None = None
    receipt: ExportReceipt | None = None
    preview_cleanup_error: SafeError | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "generation": self.generation,
            "state": self.state.value,
            "stage": self.stage.value,
            "unit_count": self.unit_count,
            "finding_count": self.finding_count,
            "warning_count": self.warning_count,
            "cancelling": self.cancelling,
            "error": self.error.to_dict() if self.error is not None else None,
            "receipt": self.receipt.to_dict() if self.receipt is not None else None,
            "preview_cleanup_error": self.preview_cleanup_error.to_dict() if self.preview_cleanup_error is not None else None,
        }
