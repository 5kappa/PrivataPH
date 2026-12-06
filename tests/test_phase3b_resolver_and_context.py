"""Tests for decoupled classification, bounded context automata, normalizer, and trace caps."""

from __future__ import annotations

import json

import pytest

from privataph.automata import compile_catalog
from privataph.catalog import NormalizerKind, load_catalog
from privataph.documents import (
    BoundaryKind,
    DocumentFormat,
    NormalizedDocument,
    RelationshipKind,
    StructuralBoundary,
    TextUnit,
    UnitKind,
    UnitRelationship,
    import_paste_text,
)
from privataph.engine import (
    CLASSIFICATION_CONTEXT_REQUIRED,
    CLASSIFICATION_OVERLAPPING_FORMATS,
    RedactionEngine,
    normalize_identifier,
)

COMPILED_CATALOG = compile_catalog(load_catalog())
ENGINE = RedactionEngine(COMPILED_CATALOG)


@pytest.mark.parametrize(
    "label_prefix,expected_classification,expected_specific,expected_evidence",
    [
        # Same accepted 12-digit span across absent, approved, conflicting, and incompatible labels
        ("", CLASSIFICATION_OVERLAPPING_FORMATS, False, ("OVERLAPPING_FORMATS",)),
        ("TIN: ", "BIR_TIN", True, ("EXPLICIT_FIELD_LABEL",)),
        ("  tIn   = ", "BIR_TIN", True, ("EXPLICIT_FIELD_LABEL",)),
        ("PhilHealth   PIN # ", "PHILHEALTH_PIN", True, ("EXPLICIT_FIELD_LABEL",)),
        ("pag-ibig\tmid - ", "PAGIBIG_MID", True, ("EXPLICIT_FIELD_LABEL",)),
        ("TIN / PhilHealth PIN: ", CLASSIFICATION_OVERLAPPING_FORMATS, False, ("CONFLICTING_LABELS",)),
        ("PhilHealth PIN or Pag-IBIG MID: ", CLASSIFICATION_OVERLAPPING_FORMATS, False, ("CONFLICTING_LABELS",)),
        ("PCN: ", CLASSIFICATION_OVERLAPPING_FORMATS, False, ("INCOMPATIBLE_LABEL",)),
    ],
)
def test_decoupled_redaction_vs_classification_on_overlapping_12_digits(
    label_prefix: str,
    expected_classification: str,
    expected_specific: bool,
    expected_evidence: tuple[str, ...],
) -> None:
    doc = import_paste_text(f"{label_prefix}000011112222")
    result = ENGINE.analyze_document(doc)

    assert len(result.findings) == 1
    finding = result.findings[0]
    assert finding.mask == "[REDACTED]"
    assert result.sanitized.units[0].redacted_text == f"{label_prefix}[REDACTED]"
    assert [t.label for t in finding.accepting_tags] == [
        "BIR_TIN:branch_compact",
        "PHILHEALTH_PIN:compact_12",
        "PAGIBIG_MID:compact_12",
    ]
    assert finding.classification == expected_classification
    assert finding.is_specific_classification is expected_specific
    assert finding.evidence_codes == expected_evidence


def test_context_required_vs_format_sufficient_single_family() -> None:
    # Context-required single family without label -> still redacted, classification=CONTEXT_REQUIRED
    unlabeled_tin = ENGINE.analyze_document(import_paste_text("000-111-222"))
    assert len(unlabeled_tin.findings) == 1
    f_tin = unlabeled_tin.findings[0]
    assert f_tin.mask == "[REDACTED]"
    assert f_tin.possible_pattern_ids == ("BIR_TIN",)
    assert f_tin.classification == CLASSIFICATION_CONTEXT_REQUIRED
    assert f_tin.is_specific_classification is False
    assert f_tin.evidence_codes == ("NO_CONTEXT_LABEL",)

    # Grouped PhilHealth 2-9-1 is format-sufficient even without label, or with incompatible label
    unlabeled_pin = ENGINE.analyze_document(import_paste_text("00-111111111-2"))
    assert unlabeled_pin.findings[0].classification == "PHILHEALTH_PIN"
    assert unlabeled_pin.findings[0].is_specific_classification is True
    assert unlabeled_pin.findings[0].evidence_codes == ("UNIQUE_FORMAT",)

    incompat_pin = ENGINE.analyze_document(import_paste_text("TIN: 00-111111111-2"))
    assert incompat_pin.findings[0].mask == "[REDACTED]"
    assert incompat_pin.findings[0].classification == "PHILHEALTH_PIN"
    assert incompat_pin.findings[0].evidence_codes == ("UNIQUE_FORMAT", "INCOMPATIBLE_LABEL")


def test_inline_window_16_char_boundary_separators_and_negative_cases() -> None:
    # Exact 16-char gap allowed; 17-char gap rejected
    gap_16 = "TIN" + (" " * 16) + "000-111-222"
    res_16 = ENGINE.analyze_document(import_paste_text(gap_16))
    assert res_16.findings[0].classification == "BIR_TIN"

    gap_17 = "TIN" + (" " * 17) + "000-111-222"
    res_17 = ENGINE.analyze_document(import_paste_text(gap_17))
    assert res_17.findings[0].classification == CLASSIFICATION_CONTEXT_REQUIRED

    # Allowed separators vs disallowed separators
    for sep in (":", "-", "=", "#", " ", "\t"):
        res = ENGINE.analyze_document(import_paste_text(f"TIN{sep}000-111-222"))
        assert res.findings[0].classification == "BIR_TIN"

    for bad_sep in ("; ", ", "):
        res_bad = ENGINE.analyze_document(import_paste_text(f"TIN{bad_sep}000-111-222"))
        assert res_bad.findings[0].classification == CLASSIFICATION_CONTEXT_REQUIRED

    # Label word-boundary guard ("LATIN" must not match "TIN")
    res_latin = ENGINE.analyze_document(import_paste_text("LATIN: 000-111-222"))
    assert res_latin.findings[0].classification == CLASSIFICATION_CONTEXT_REQUIRED

    # Label after value does not classify
    res_after = ENGINE.analyze_document(import_paste_text("000-111-222 TIN"))
    assert res_after.findings[0].classification == CLASSIFICATION_CONTEXT_REQUIRED

    # Hard line-break boundary blocks inline context from preceding line
    res_newline = ENGINE.analyze_document(import_paste_text("TIN:\n000-111-222"))
    assert res_newline.findings[0].classification == CLASSIFICATION_CONTEXT_REQUIRED

    # Label paired with invalid numeric shape produces zero findings
    res_invalid = ENGINE.analyze_document(import_paste_text("TIN: 12345"))
    assert res_invalid.findings == ()
    assert res_invalid.sanitized.units[0].redacted_text == "TIN: 12345"


def test_structured_adjacent_table_label_and_conflict() -> None:
    doc = NormalizedDocument(
        generation=1,
        source_format=DocumentFormat.DOCX,
        adapter_name="synthetic_test",
        adapter_version="0.1.0",
        units=(
            TextUnit(unit_id="u0", kind=UnitKind.TABLE_CELL, text="PhilHealth PIN"),
            TextUnit(unit_id="u1", kind=UnitKind.TABLE_CELL, text="000011112222"),
        ),
        boundaries=(
            StructuralBoundary(
                after_unit_id="u0",
                before_unit_id="u1",
                kind=BoundaryKind.CELL_BREAK,
            ),
        ),
        relationships=(
            UnitRelationship(
                kind=RelationshipKind.ADJACENT_TABLE_LABEL,
                source_unit_id="u0",
                target_unit_id="u1",
            ),
        ),
    )
    res = ENGINE.analyze_document(doc)
    assert len(res.findings) == 1
    f = res.findings[0]
    assert f.classification == "PHILHEALTH_PIN"
    assert f.evidence_codes == ("EXPLICIT_FIELD_LABEL", "ADJACENT_TABLE_LABEL")


def test_post_acceptance_normalizer() -> None:
    assert normalize_identifier(NormalizerKind.DIGITS_ONLY_16, "0000-1111-2222-3333") == "0000111122223333"
    assert normalize_identifier(NormalizerKind.BIR_TIN_SPLIT, "000-111-222") == "000111222"
    assert normalize_identifier(NormalizerKind.BIR_TIN_SPLIT, "000-111-222-0001") == "000111222-0001"
    assert normalize_identifier(NormalizerKind.DIGITS_ONLY_10, "0001112223") == "0001112223"
    assert normalize_identifier(NormalizerKind.DIGITS_ONLY_12, "00-111111111-2") == "001111111112"
    assert normalize_identifier(NormalizerKind.PH_MOBILE_E164, "0900-111-2222") == "+639001112222"
    assert normalize_identifier(NormalizerKind.PH_MOBILE_E164, "+63 900 111 2222") == "+639001112222"


def test_trace_truncation_disclosure_and_zero_raw_pii() -> None:
    secret_tin = "987-654-321"
    secret_mobile = "09998887777"
    doc = import_paste_text(f"TIN: {secret_tin}\nMobile: {secret_mobile}")
    result = ENGINE.analyze_document(doc, max_trace_events=5)

    assert len(result.findings) == 2
    assert result.document_trace.truncated is True
    assert result.document_trace.shown_count == 5
    assert result.document_trace.total_count > 5

    trace_json = json.dumps(result.document_trace.to_dict())
    assert secret_tin not in trace_json
    assert secret_mobile not in trace_json
    for f in result.findings:
        f_trace_json = json.dumps(result.get_finding_trace(f.finding_id).to_dict())
        assert secret_tin not in f_trace_json
        assert secret_mobile not in f_trace_json
