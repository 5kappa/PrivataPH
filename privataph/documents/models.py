"""Immutable NormalizedDocument contracts, anchors, boundaries, and warnings.

Zero dependency on Python's `re` or `regex` modules.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class DocumentFormat(str, Enum):
    """Declared source input formats in the PrivataPH profile."""

    PASTE = "paste"
    TXT = "txt"
    PDF = "pdf"
    DOCX = "docx"


class UnitKind(str, Enum):
    """Logical text unit types produced by format adapters."""

    LINE = "line"
    PARAGRAPH = "paragraph"
    TABLE_CELL = "table_cell"


class BoundaryKind(str, Enum):
    """Hard structural boundaries that separate logical text units."""

    LINE_BREAK = "LINE_BREAK"
    PARAGRAPH_BREAK = "PARAGRAPH_BREAK"
    PAGE_BREAK = "PAGE_BREAK"
    CELL_BREAK = "CELL_BREAK"
    ROW_BREAK = "ROW_BREAK"


class AnchorPrecision(str, Enum):
    """Declared precision of a source-navigation anchor."""

    EXACT = "EXACT"
    REGION = "REGION"
    CONTAINER = "CONTAINER"


class WarningSeverity(str, Enum):
    """Export-gating severity for extraction and coverage warnings."""

    ACKNOWLEDGEABLE = "ACKNOWLEDGEABLE"
    BLOCKING = "BLOCKING"


class RelationshipKind(str, Enum):
    """Explicitly supported structural relationships between logical units."""

    ADJACENT_TABLE_LABEL = "ADJACENT_TABLE_LABEL"


class DocumentImportCancelledError(RuntimeError):
    """Raised when cooperative cancellation is signaled during document ingestion."""


class DocumentImportError(ValueError):
    """Controlled, privacy-safe failure raised when document ingestion is rejected."""

    def __init__(
        self,
        code: str,
        safe_message: str,
        *,
        severity: WarningSeverity = WarningSeverity.BLOCKING,
    ) -> None:
        self.code = code
        self.safe_message = safe_message
        self.severity = severity
        super().__init__(f"{code}: {safe_message}")


@dataclass(frozen=True)
class SourceAnchor:
    """Precision-labelled source navigation anchor without raw text copies."""

    precision: AnchorPrecision
    line_index: int | None = None
    start_offset: int | None = None
    end_offset: int | None = None
    page_index: int | None = None
    bbox: tuple[float, float, float, float] | None = None
    container_id: str | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "precision": self.precision.value,
            "line_index": self.line_index,
            "start_offset": self.start_offset,
            "end_offset": self.end_offset,
            "page_index": self.page_index,
            "bbox": list(self.bbox) if self.bbox is not None else None,
            "container_id": self.container_id,
        }


@dataclass(frozen=True)
class SoftJoin:
    """Zero-width explanatory record for reconstructed visual line continuations."""

    offset: int
    reason: str

    def to_dict(self) -> dict[str, object]:
        return {
            "offset": self.offset,
            "reason": self.reason,
        }


@dataclass(frozen=True)
class TextUnit:
    """One immutable logical text unit in normalized document order."""

    unit_id: str
    kind: UnitKind
    text: str = field(repr=False)
    anchors: tuple[SourceAnchor, ...] = ()
    soft_joins: tuple[SoftJoin, ...] = ()
    table_row_id: str | None = None
    table_col_index: int | None = None

    def __post_init__(self) -> None:
        if not self.unit_id:
            raise ValueError("TextUnit.unit_id must be non-empty.")
        if not isinstance(self.text, str):
            raise TypeError("TextUnit.text must be a str.")
        for join in self.soft_joins:
            if join.offset < 0 or join.offset > len(self.text):
                raise ValueError(
                    f"SoftJoin offset {join.offset} out of range for unit {self.unit_id!r}."
                )


@dataclass(frozen=True)
class StructuralBoundary:
    """Typed hard structural boundary separating logical units."""

    after_unit_id: str
    before_unit_id: str | None
    kind: BoundaryKind


@dataclass(frozen=True)
class UnitRelationship:
    """Typed structural relationship between two existing logical units."""

    kind: RelationshipKind
    source_unit_id: str
    target_unit_id: str


@dataclass(frozen=True)
class DocumentWarning:
    """Privacy-safe extraction, coverage, or anchor-precision warning."""

    code: str
    severity: WarningSeverity
    message: str
    unit_id: str | None = None
    anchor: SourceAnchor | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "code": self.code,
            "severity": self.severity.value,
            "message": self.message,
            "unit_id": self.unit_id,
            "anchor": self.anchor.to_dict() if self.anchor is not None else None,
        }


@dataclass(frozen=True)
class NormalizedDocument:
    """Immutable normalized logical document shared across all format adapters."""

    generation: int
    source_format: DocumentFormat
    adapter_name: str
    adapter_version: str
    units: tuple[TextUnit, ...]
    boundaries: tuple[StructuralBoundary, ...] = ()
    relationships: tuple[UnitRelationship, ...] = ()
    warnings: tuple[DocumentWarning, ...] = ()

    def __post_init__(self) -> None:
        if self.generation < 0:
            raise ValueError("NormalizedDocument.generation must be >= 0.")
        unit_ids: set[str] = set()
        for unit in self.units:
            if unit.unit_id in unit_ids:
                raise ValueError(f"Duplicate unit_id {unit.unit_id!r} in NormalizedDocument.")
            unit_ids.add(unit.unit_id)

        for boundary in self.boundaries:
            if boundary.after_unit_id not in unit_ids:
                raise ValueError(
                    f"StructuralBoundary after_unit_id {boundary.after_unit_id!r} does not exist."
                )
            if boundary.before_unit_id is not None and boundary.before_unit_id not in unit_ids:
                raise ValueError(
                    f"StructuralBoundary before_unit_id {boundary.before_unit_id!r} does not exist."
                )

        for rel in self.relationships:
            if rel.source_unit_id not in unit_ids or rel.target_unit_id not in unit_ids:
                raise ValueError(
                    f"UnitRelationship ({rel.source_unit_id!r} -> {rel.target_unit_id!r}) references missing unit."
                )

    @property
    def has_blocking_warnings(self) -> bool:
        return any(w.severity is WarningSeverity.BLOCKING for w in self.warnings)

    @property
    def acknowledgeable_warning_codes(self) -> tuple[str, ...]:
        return tuple(
            dict.fromkeys(
                w.code
                for w in self.warnings
                if w.severity is WarningSeverity.ACKNOWLEDGEABLE
            )
        )

    @property
    def total_code_points(self) -> int:
        return sum(len(unit.text) for unit in self.units)

    def get_unit(self, unit_id: str) -> TextUnit:
        for unit in self.units:
            if unit.unit_id == unit_id:
                return unit
        raise KeyError(f"Unknown unit_id: {unit_id!r}")
