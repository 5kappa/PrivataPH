"""Behavioral differential tests comparing RedactionEngine against the two-pass oracle."""

from __future__ import annotations

from hypothesis import given, settings, strategies as st
import pytest

from privataph.automata import compile_catalog
from privataph.catalog import load_catalog
from privataph.engine import RedactionEngine
from tests.reference_redactor import reference_scan_and_redact

COMPILED_CATALOG = compile_catalog(load_catalog())
ENGINE = RedactionEngine(COMPILED_CATALOG)


def _assert_parity(text: str) -> tuple[tuple, str]:
    ref_spans, ref_redacted = reference_scan_and_redact(text, COMPILED_CATALOG)
    eng_matches, eng_redacted = ENGINE.scan_text(text)

    assert eng_redacted == ref_redacted, f"Redacted output mismatch for {text!r}"
    assert len(eng_matches) == len(ref_spans), f"Match count mismatch for {text!r}"
    for m, r in zip(eng_matches, ref_spans):
        assert (m.start, m.end) == (r.start, r.end)
        assert m.accepting_tags == r.accepting_tags
        assert m.priority_winner == r.priority_winner
    return eng_matches, eng_redacted


@pytest.mark.parametrize(
    "sample,expected_redacted,expected_winners",
    [
        ("", "", []),
        ("Plain prose with no numbers.", "Plain prose with no numbers.", []),
        # All 6 families
        ("0000111122223333", "[REDACTED]", ["PHILSYS_PCN:compact_16"]),
        ("0000-1111-2222-3333", "[REDACTED]", ["PHILSYS_PCN:grouped_4_4_4_4"]),
        ("000111222", "[REDACTED]", ["BIR_TIN:base_compact"]),
        ("000-111-222", "[REDACTED]", ["BIR_TIN:base_grouped"]),
        ("000-111-222-000", "[REDACTED]", ["BIR_TIN:branch_grouped"]),
        ("000-111-222-0001", "[REDACTED]", ["BIR_TIN:branch_grouped"]),
        ("000-111-222-00001", "[REDACTED]", ["BIR_TIN:branch_grouped"]),
        ("0001112220001", "[REDACTED]", ["BIR_TIN:branch_compact"]),
        ("00011122200001", "[REDACTED]", ["BIR_TIN:branch_compact"]),
        ("0001112223", "[REDACTED]", ["SSS_NUMBER:compact_10"]),
        ("00-111111111-2", "[REDACTED]", ["PHILHEALTH_PIN:grouped_2_9_1"]),
        ("0000-1111-2222", "[REDACTED]", ["PAGIBIG_MID:grouped_4_4_4"]),
        ("09001112222", "[REDACTED]", ["PH_MOBILE:local_compact"]),
        ("0900 111 2222", "[REDACTED]", ["PH_MOBILE:local_spaced"]),
        ("0900-111-2222", "[REDACTED]", ["PH_MOBILE:local_hyphenated"]),
        ("+639001112222", "[REDACTED]", ["PH_MOBILE:intl_compact"]),
        ("+63 900 111 2222", "[REDACTED]", ["PH_MOBILE:intl_spaced"]),
        ("+63-900-111-2222", "[REDACTED]", ["PH_MOBILE:intl_hyphenated"]),
        # Overlapping 12-digit equal-length priority tie-break (BIR_TIN < PHILHEALTH_PIN < PAGIBIG_MID)
        ("000011112222", "[REDACTED]", ["BIR_TIN:branch_compact"]),
        # Longest-prefix wins over shorter prefix
        ("090011122229", "[REDACTED]", ["BIR_TIN:branch_compact"]),
        ("0900111222233333", "[REDACTED]", ["PHILSYS_PCN:compact_16"]),
        # Boundary enforcement (17 digits rejected, Unicode lookalike rejected, letters adjacent allowed)
        ("00001111222233334", "00001111222233334", []),
        ("０００-１１１-２２２", "０００-１１１-２２２", []),
        ("ID000-111-222X", "ID[REDACTED]X", ["BIR_TIN:base_grouped"]),
        # Remembered shorter acceptance when longer branch fails right NUM_BOUNDARY
        ("123-456-789-123456", "[REDACTED]-123456", ["BIR_TIN:base_grouped"]),
        # Suffix reprocessing after rejected candidate and after remembered acceptance
        ("99-123-456-789", "99-[REDACTED]", ["BIR_TIN:base_grouped"]),
        ("0917-123-456-789", "0917-[REDACTED]", ["BIR_TIN:base_grouped"]),
        ("123-456-789-12", "[REDACTED]-12", ["BIR_TIN:base_grouped"]),
        ("123-456-789-09171234567", "[REDACTED]-[REDACTED]", ["BIR_TIN:base_grouped", "PH_MOBILE:local_compact"]),
        # Original-text left boundary after mask: '7' before '+' blocks intl PH_MOBILE, then 12-digit matches after '+'
        ("09171234567+639171234567", "[REDACTED]+[REDACTED]", ["PH_MOBILE:local_compact", "BIR_TIN:branch_compact"]),
        # Right NUM_BOUNDARY blocks 123-456-789 followed by '0', then suffix reprocessing matches 14-digit BIR_TIN
        ("123-456-78909171234567", "123-456-[REDACTED]", ["BIR_TIN:branch_compact"]),
        ("09171234567 +639171234567", "[REDACTED] [REDACTED]", ["PH_MOBILE:local_compact", "PH_MOBILE:intl_compact"]),
        # End-of-input in Q1 (rejected prefix + valid suffix) and Q2
        ("12345678", "12345678", []),
        ("990917123456789", "990917123456789", []),
        ("9-09171234567", "9-[REDACTED]", ["PH_MOBILE:local_compact"]),
        # Non-BMP emoji offset preservation
        ("📄000-111-222 and 📄+63 917 123 4567", "📄[REDACTED] and 📄[REDACTED]", ["BIR_TIN:base_grouped", "PH_MOBILE:intl_spaced"]),
    ],
)
def test_controller_differential_curated_cases(
    sample: str,
    expected_redacted: str,
    expected_winners: list[str],
) -> None:
    matches, redacted = _assert_parity(sample)
    assert redacted == expected_redacted
    assert [m.priority_winner.label for m in matches] == expected_winners


def test_overlapping_12_digit_preserves_all_accepting_tags() -> None:
    matches, redacted = _assert_parity("000011112222")
    assert redacted == "[REDACTED]"
    assert len(matches) == 1
    assert [t.label for t in matches[0].accepting_tags] == [
        "BIR_TIN:branch_compact",
        "PHILHEALTH_PIN:compact_12",
        "PAGIBIG_MID:compact_12",
    ]


_SYNTHETIC_CHUNK = st.sampled_from(
    [
        "0",
        "1",
        "9",
        "-",
        " ",
        "+",
        "63",
        "09",
        "123",
        "0000",
        "1111",
        "2222",
        "000-111-222",
        "09171234567",
        "+63-917-123-4567",
        "📄",
        "A",
        "TIN:",
    ]
)


@settings(max_examples=100, derandomize=True, database=None, deadline=None)
@given(chunks=st.lists(_SYNTHETIC_CHUNK, min_size=0, max_size=12))
def test_controller_hypothesis_differential_parity(chunks: list[str]) -> None:
    text = "".join(chunks)
    _assert_parity(text)
