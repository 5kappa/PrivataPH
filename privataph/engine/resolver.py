"""Decoupled deterministic redaction and classification resolver.

Implements Decisions 003, 011, 020, and 025:
- Every boundary-valid lexical match becomes an actionable finding masked as `[REDACTED]`.
- Every accepting pattern and variant tag is preserved on the finding.
- Missing, conflicting, or incompatible labels never suppress redaction.
- Approved context refines classification only among the span's accepted types.
"""

from __future__ import annotations

from privataph.catalog.models import ClassificationRequirement, PatternCatalog
from privataph.documents.models import SourceAnchor
from privataph.engine.models import (
    CLASSIFICATION_CONTEXT_REQUIRED,
    CLASSIFICATION_OVERLAPPING_FORMATS,
    ContextEvidence,
    Finding,
    LexicalMatch,
)


def resolve_finding(
    finding_id: str,
    match: LexicalMatch,
    evidence: ContextEvidence,
    catalog: PatternCatalog,
    anchors: tuple[SourceAnchor, ...] = (),
) -> Finding:
    """Resolve an actionable finding from a LexicalMatch and ContextEvidence."""
    possible_pattern_ids = tuple(
        dict.fromkeys(tag.pattern_id for tag in match.accepting_tags)
    )
    winner_pattern = catalog.get_pattern(match.priority_winner.pattern_id)
    mask = winner_pattern.mask_policy.mask_text

    all_labels = frozenset(evidence.all_label_patterns)
    compatible_labels = frozenset(
        pid for pid in all_labels if pid in possible_pattern_ids
    )
    structured_set = frozenset(evidence.structured_label_patterns)

    evidence_codes: list[str] = []

    if len(possible_pattern_ids) == 1:
        pid = possible_pattern_ids[0]
        any_format_sufficient = any(
            catalog.get_variant(tag.pattern_id, tag.variant_id).classification_requirement
            is ClassificationRequirement.FORMAT_SUFFICIENT
            for tag in match.accepting_tags
        )

        if any_format_sufficient:
            classification = pid
            is_specific = True
            evidence_codes.append("UNIQUE_FORMAT")
            if len(all_labels) == 1 and pid in compatible_labels:
                evidence_codes.append("EXPLICIT_FIELD_LABEL")
                if pid in structured_set:
                    evidence_codes.append("ADJACENT_TABLE_LABEL")
            elif len(all_labels) > 1:
                evidence_codes.append("CONFLICTING_LABELS")
            elif len(all_labels) == 1 and not compatible_labels:
                evidence_codes.append("INCOMPATIBLE_LABEL")
        else:
            if len(all_labels) == 1 and pid in compatible_labels:
                classification = pid
                is_specific = True
                evidence_codes.append("EXPLICIT_FIELD_LABEL")
                if pid in structured_set:
                    evidence_codes.append("ADJACENT_TABLE_LABEL")
            elif len(all_labels) > 1:
                classification = CLASSIFICATION_CONTEXT_REQUIRED
                is_specific = False
                evidence_codes.append("CONFLICTING_LABELS")
            elif len(all_labels) == 1:
                classification = CLASSIFICATION_CONTEXT_REQUIRED
                is_specific = False
                evidence_codes.append("INCOMPATIBLE_LABEL")
            else:
                classification = CLASSIFICATION_CONTEXT_REQUIRED
                is_specific = False
                evidence_codes.append("NO_CONTEXT_LABEL")
    else:
        if len(all_labels) == 1 and len(compatible_labels) == 1:
            pid = next(iter(compatible_labels))
            classification = pid
            is_specific = True
            evidence_codes.append("EXPLICIT_FIELD_LABEL")
            if pid in structured_set:
                evidence_codes.append("ADJACENT_TABLE_LABEL")
        elif len(all_labels) > 1:
            classification = CLASSIFICATION_OVERLAPPING_FORMATS
            is_specific = False
            evidence_codes.append("CONFLICTING_LABELS")
        elif len(all_labels) == 1:
            classification = CLASSIFICATION_OVERLAPPING_FORMATS
            is_specific = False
            evidence_codes.append("INCOMPATIBLE_LABEL")
        else:
            classification = CLASSIFICATION_OVERLAPPING_FORMATS
            is_specific = False
            evidence_codes.append("OVERLAPPING_FORMATS")

    return Finding(
        finding_id=finding_id,
        unit_id=match.unit_id,
        start=match.start,
        end=match.end,
        priority_winner=match.priority_winner,
        accepting_tags=match.accepting_tags,
        possible_pattern_ids=possible_pattern_ids,
        classification=classification,
        is_specific_classification=is_specific,
        evidence_codes=tuple(evidence_codes),
        mask=mask,
        anchors=anchors,
    )
