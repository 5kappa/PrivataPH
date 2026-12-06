"""Immutable pattern catalog data models, policies, and boundary helpers.

Zero dependency on Python's `re` or `regex` modules.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from privataph.automata.ast_nodes import ParsedExpression


class BoundaryPolicy(str, Enum):
    """Supported lexical boundary policies declared in the pattern catalog."""

    NUM_BOUNDARY = "NUM_BOUNDARY"


class NormalizerKind(str, Enum):
    """Allowlisted post-acceptance identifier normalization operations."""

    DIGITS_ONLY_16 = "DIGITS_ONLY_16"
    BIR_TIN_SPLIT = "BIR_TIN_SPLIT"
    DIGITS_ONLY_10 = "DIGITS_ONLY_10"
    DIGITS_ONLY_12 = "DIGITS_ONLY_12"
    PH_MOBILE_E164 = "PH_MOBILE_E164"


class MaskPolicy(str, Enum):
    """Allowlisted redaction replacement masks."""

    GENERIC_REDACTED = "GENERIC_REDACTED"

    @property
    def mask_text(self) -> str:
        return "[REDACTED]"


class ClassificationRequirement(str, Enum):
    """Evidence required to report a specific identifier type."""

    FORMAT_SUFFICIENT = "FORMAT_SUFFICIENT"
    CONTEXT_REQUIRED = "CONTEXT_REQUIRED"


class RedactionRequirement(str, Enum):
    """Evidence required to mask a boundary-valid lexical match."""

    FORMAT_SUFFICIENT = "FORMAT_SUFFICIENT"


class CatalogValidationError(ValueError):
    """Raised when pattern catalog YAML loading or schema validation fails."""

    def __init__(
        self,
        reason: str,
        *,
        hint: str,
        pattern_id: str | None = None,
        variant_id: str | None = None,
        field: str | None = None,
        line: int | None = None,
        column: int | None = None,
    ) -> None:
        self.reason = reason
        self.hint = hint
        self.pattern_id = pattern_id
        self.variant_id = variant_id
        self.field = field
        self.line = line
        self.column = column

        parts: list[str] = []
        if pattern_id is not None:
            parts.append(f"pattern={pattern_id}")
        if variant_id is not None:
            parts.append(f"variant={variant_id}")
        if field is not None:
            parts.append(f"field={field}")
        if line is not None and column is not None:
            parts.append(f"line={line}, column={column}")
        elif line is not None:
            parts.append(f"line={line}")
        context = f" ({', '.join(parts)})" if parts else ""
        super().__init__(f"Catalog validation error{context}: {reason}. Hint: {hint}")


@dataclass(frozen=True)
class SourceRef:
    """Authoritative agency or regulatory source reference for a catalog pattern."""

    title: str
    url: str


@dataclass(frozen=True)
class VariantSpec:
    """One active lexical variant belonging to an identifier family."""

    id: str
    expression: str
    classification_requirement: ClassificationRequirement
    max_display_length: int
    parsed: ParsedExpression


@dataclass(frozen=True)
class PatternSpec:
    """One Philippine identifier family specification in the pattern catalog."""

    id: str
    priority: int
    boundary_policy: BoundaryPolicy
    normalizer: NormalizerKind
    mask_policy: MaskPolicy
    redaction_requirement: RedactionRequirement
    context_labels: tuple[str, ...]
    sources: tuple[SourceRef, ...]
    review_date: str
    variants: tuple[VariantSpec, ...]

    @property
    def max_display_length(self) -> int:
        return max(variant.max_display_length for variant in self.variants)


@dataclass(frozen=True)
class PatternCatalog:
    """Validated, immutable, versioned PrivataPH pattern catalog."""

    schema_version: str
    catalog_version: str
    patterns: tuple[PatternSpec, ...]
    catalog_hash: str

    def get_pattern(self, pattern_id: str) -> PatternSpec:
        for pattern in self.patterns:
            if pattern.id == pattern_id:
                return pattern
        raise KeyError(f"Unknown pattern_id: {pattern_id!r}")

    def get_variant(self, pattern_id: str, variant_id: str) -> VariantSpec:
        pattern = self.get_pattern(pattern_id)
        for variant in pattern.variants:
            if variant.id == variant_id:
                return variant
        raise KeyError(f"Unknown variant_id {variant_id!r} for pattern {pattern_id!r}")

    def priority_of(self, pattern_id: str) -> int:
        return self.get_pattern(pattern_id).priority

    @property
    def max_display_length(self) -> int:
        return max(pattern.max_display_length for pattern in self.patterns)


def is_ascii_digit(ch: str) -> bool:
    """Return True iff `ch` is an ASCII digit in ['0'..'9']."""
    return len(ch) == 1 and "0" <= ch <= "9"


def satisfies_boundary(
    policy: BoundaryPolicy,
    text: str,
    start: int,
    end: int,
) -> bool:
    """Evaluate a catalog boundary policy at span [start, end) without consuming boundary chars."""
    if start < 0 or end < start or end > len(text):
        raise ValueError(f"Invalid span [{start}, {end}) for text of length {len(text)}.")
    if policy is BoundaryPolicy.NUM_BOUNDARY:
        if start > 0 and is_ascii_digit(text[start - 1]):
            return False
        if end < len(text) and is_ascii_digit(text[end]):
            return False
        return True
    raise ValueError(f"Unsupported boundary policy: {policy!r}")


def normalize_context_label(label: str) -> str:
    """ASCII case-fold and collapse consecutive horizontal whitespace to one space."""
    collapsed_chars: list[str] = []
    in_space = True  # strips leading horizontal whitespace
    for ch in label:
        if ch in (" ", "\t"):
            if not in_space:
                collapsed_chars.append(" ")
                in_space = True
        else:
            collapsed_chars.append(ch.lower() if "A" <= ch <= "Z" else ch)
            in_space = False
    if collapsed_chars and collapsed_chars[-1] == " ":
        collapsed_chars.pop()
    return "".join(collapsed_chars)
