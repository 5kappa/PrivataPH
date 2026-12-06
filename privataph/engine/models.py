"""Immutable engine contracts: LexicalMatch, Finding, TraceView, SanitizedDocument.

Zero dependency on Python's `re` or `regex` modules.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from privataph.automata.nfa import AcceptTag
from privataph.documents.models import (
    DocumentFormat,
    SourceAnchor,
    StructuralBoundary,
    UnitKind,
)

CLASSIFICATION_OVERLAPPING_FORMATS = "OVERLAPPING_FORMATS"
CLASSIFICATION_CONTEXT_REQUIRED = "CONTEXT_REQUIRED"


class ControllerState(str, Enum):
    """Formal bounded Mealy-style controller states over the minimized DFA."""

    Q0_SCAN = "q0"
    Q1_BUFFERING_NO_ACCEPT = "q1"
    Q2_BUFFERING_ACCEPTED = "q2"


class ControllerAction(str, Enum):
    """Semantic actions emitted by the bounded output controller."""

    HOLD = "HOLD"
    REMEMBER_ACCEPT = "REMEMBER_ACCEPT"
    FLUSH_LITERAL = "FLUSH_LITERAL"
    EMIT_MASK = "EMIT_MASK"
    REPROCESS_SUFFIX = "REPROCESS_SUFFIX"


def codepoint_to_utf16_offset(text: str, cp_offset: int) -> int:
    """Convert a zero-based Unicode code-point offset to a UTF-16 code-unit index."""
    if cp_offset < 0 or cp_offset > len(text):
        raise ValueError(f"Code-point offset {cp_offset} out of range [0, {len(text)}].")
    total = 0
    for ch in text[:cp_offset]:
        total += 2 if ord(ch) > 0xFFFF else 1
    return total


@dataclass(frozen=True)
class LexicalMatch:
    """Boundary-validated lexical acceptance span with complete accepting tags."""

    unit_id: str
    start: int
    end: int
    accepting_tags: tuple[AcceptTag, ...]
    priority_winner: AcceptTag

    def __post_init__(self) -> None:
        if not self.unit_id:
            raise ValueError("LexicalMatch.unit_id must be non-empty.")
        if self.start < 0 or self.end <= self.start:
            raise ValueError(f"Invalid LexicalMatch span [{self.start}, {self.end}).")
        if not self.accepting_tags:
            raise ValueError("LexicalMatch must preserve at least one AcceptTag.")
        if self.priority_winner not in self.accepting_tags:
            raise ValueError("LexicalMatch.priority_winner must be in accepting_tags.")


@dataclass(frozen=True)
class ContextEvidence:
    """Bounded inline and structured context labels collected before replacement."""

    inline_label_patterns: tuple[str, ...] = ()
    structured_label_patterns: tuple[str, ...] = ()
    source_relationship_unit_ids: tuple[str, ...] = ()

    @property
    def all_label_patterns(self) -> tuple[str, ...]:
        return tuple(
            dict.fromkeys(
                (*self.inline_label_patterns, *self.structured_label_patterns)
            )
        )


@dataclass(frozen=True)
class Finding:
    """Actionable finding preserving all accepting tags and conservative classification."""

    finding_id: str
    unit_id: str
    start: int
    end: int
    priority_winner: AcceptTag
    accepting_tags: tuple[AcceptTag, ...]
    possible_pattern_ids: tuple[str, ...]
    classification: str
    is_specific_classification: bool
    evidence_codes: tuple[str, ...]
    mask: str
    anchors: tuple[SourceAnchor, ...] = ()

    def to_dict(self, unit_text: str | None = None) -> dict[str, object]:
        """Serialize safe finding metadata (never raw matched characters)."""
        utf16_start = (
            codepoint_to_utf16_offset(unit_text, self.start)
            if unit_text is not None
            else self.start
        )
        utf16_end = (
            codepoint_to_utf16_offset(unit_text, self.end)
            if unit_text is not None
            else self.end
        )
        return {
            "finding_id": self.finding_id,
            "unit_id": self.unit_id,
            "start": self.start,
            "end": self.end,
            "utf16_start": utf16_start,
            "utf16_end": utf16_end,
            "priority_winner": self.priority_winner.label,
            "accepting_tags": [tag.label for tag in self.accepting_tags],
            "possible_pattern_ids": list(self.possible_pattern_ids),
            "classification": self.classification,
            "is_specific_classification": self.is_specific_classification,
            "evidence_codes": list(self.evidence_codes),
            "mask": self.mask,
            "anchors": [anchor.to_dict() for anchor in self.anchors],
        }


@dataclass(frozen=True)
class TraceEvent:
    """One privacy-safe controller/DFA transition event (zero raw text)."""

    step_index: int
    unit_id: str
    position: int
    controller_state_before: str
    controller_state_after: str
    from_state: int
    to_state: int
    edge_id: str | None
    symbol_class_id: int | None
    symbol_class_label: str
    buffer_length: int
    action: str
    accepting_tags: tuple[str, ...]
    finding_id: str | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "step_index": self.step_index,
            "unit_id": self.unit_id,
            "position": self.position,
            "controller_state_before": self.controller_state_before,
            "controller_state_after": self.controller_state_after,
            "from_state": self.from_state,
            "to_state": self.to_state,
            "edge_id": self.edge_id,
            "symbol_class_id": self.symbol_class_id,
            "symbol_class_label": self.symbol_class_label,
            "buffer_length": self.buffer_length,
            "action": self.action,
            "accepting_tags": list(self.accepting_tags),
            "finding_id": self.finding_id,
        }


@dataclass(frozen=True)
class TraceView:
    """Bounded privacy-safe execution trace bound to a real machine and stage."""

    machine_id: str
    stage: str
    finding_id: str | None
    events: tuple[TraceEvent, ...]
    shown_count: int
    total_count: int
    truncated: bool

    def to_dict(self) -> dict[str, object]:
        return {
            "machine_id": self.machine_id,
            "stage": self.stage,
            "finding_id": self.finding_id,
            "events": [ev.to_dict() for ev in self.events],
            "shown_count": self.shown_count,
            "total_count": self.total_count,
            "truncated": self.truncated,
        }


@dataclass(frozen=True)
class SanitizedUnit:
    """One redacted logical unit passed to exporters (no raw PII or parser state)."""

    unit_id: str
    kind: UnitKind
    redacted_text: str = field(repr=False)
    table_row_id: str | None = None
    table_col_index: int | None = None


@dataclass(frozen=True)
class SanitizedDocument:
    """Sanitized-only document contract accepted by exporters."""

    generation: int
    source_format: DocumentFormat
    units: tuple[SanitizedUnit, ...]
    boundaries: tuple[StructuralBoundary, ...] = ()
    redaction_count: int = 0
    warning_codes: tuple[str, ...] = ()
    catalog_version: str = ""
    catalog_hash: str = ""
    compiler_version: str = ""

    def __post_init__(self) -> None:
        if self.generation < 0:
            raise ValueError("SanitizedDocument.generation must be >= 0.")
        unit_ids: set[str] = set()
        for unit in self.units:
            if unit.unit_id in unit_ids:
                raise ValueError(f"Duplicate sanitized unit_id {unit.unit_id!r}.")
            unit_ids.add(unit.unit_id)
        for boundary in self.boundaries:
            if boundary.after_unit_id not in unit_ids:
                raise ValueError(
                    f"SanitizedDocument boundary references unknown after_unit_id {boundary.after_unit_id!r}."
                )
            if boundary.before_unit_id is not None and boundary.before_unit_id not in unit_ids:
                raise ValueError(
                    f"SanitizedDocument boundary references unknown before_unit_id {boundary.before_unit_id!r}."
                )


@dataclass(frozen=True)
class AnalysisResult:
    """Complete deterministic scan, resolution, sanitization, and bounded traces."""

    generation: int
    findings: tuple[Finding, ...]
    sanitized: SanitizedDocument
    document_trace: TraceView
    finding_traces: tuple[tuple[str, TraceView], ...]
    catalog_version: str
    catalog_hash: str
    compiler_version: str

    def get_finding_trace(self, finding_id: str) -> TraceView:
        for fid, trace in self.finding_traces:
            if fid == finding_id:
                return trace
        raise KeyError(f"Unknown finding_id: {finding_id!r}")
