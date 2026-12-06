"""Positive, negative, near-miss, overlap, and boundary tests against PATTERN_CATALOG.md."""

from __future__ import annotations

import pytest

from privataph.automata import AcceptTag, compile_catalog
from privataph.catalog import BoundaryPolicy, load_catalog, satisfies_boundary

CATALOG = load_catalog()
COMPILED = compile_catalog(CATALOG)


def _eval_all_stages(text: str) -> frozenset[AcceptTag]:
    """Evaluate `text` across NFA, DFA, Completed DFA, and Minimized DFA and require exact agreement."""
    combined = COMPILED.combined
    nfa_tags = combined.nfa.evaluate(text)
    dfa_tags = combined.dfa.evaluate(text)
    comp_tags = combined.completed_dfa.evaluate(text)
    min_tags = combined.minimized_dfa.evaluate(text)
    assert nfa_tags == dfa_tags == comp_tags == min_tags
    return min_tags


@pytest.mark.parametrize(
    ("sample", "expected_tags"),
    [
        # 1. PHILSYS_PCN (synthetic values only)
        ("0000000000000001", frozenset({AcceptTag("PHILSYS_PCN", "compact_16")})),
        ("0000-1111-2222-3333", frozenset({AcceptTag("PHILSYS_PCN", "grouped_4_4_4_4")})),
        # 2. BIR_TIN
        ("000111222", frozenset({AcceptTag("BIR_TIN", "base_compact")})),
        ("000-111-222", frozenset({AcceptTag("BIR_TIN", "base_grouped")})),
        # 12 digits overlaps BIR_TIN, PHILHEALTH_PIN, PAGIBIG_MID
        (
            "000111222333",
            frozenset(
                {
                    AcceptTag("BIR_TIN", "branch_compact"),
                    AcceptTag("PHILHEALTH_PIN", "compact_12"),
                    AcceptTag("PAGIBIG_MID", "compact_12"),
                }
            ),
        ),
        ("0001112223334", frozenset({AcceptTag("BIR_TIN", "branch_compact")})),
        ("00011122233344", frozenset({AcceptTag("BIR_TIN", "branch_compact")})),
        ("000-111-222-000", frozenset({AcceptTag("BIR_TIN", "branch_grouped")})),
        ("000-111-222-0000", frozenset({AcceptTag("BIR_TIN", "branch_grouped")})),
        ("000-111-222-00000", frozenset({AcceptTag("BIR_TIN", "branch_grouped")})),
        # 3. SSS_NUMBER (10 digits; 09-prefix 10 digits is SSS_NUMBER only, not 11-digit PH_MOBILE)
        ("0123456789", frozenset({AcceptTag("SSS_NUMBER", "compact_10")})),
        ("0900123456", frozenset({AcceptTag("SSS_NUMBER", "compact_10")})),
        # 4. PHILHEALTH_PIN
        ("00-111222333-4", frozenset({AcceptTag("PHILHEALTH_PIN", "grouped_2_9_1")})),
        # 5. PAGIBIG_MID
        ("0000-1111-2222", frozenset({AcceptTag("PAGIBIG_MID", "grouped_4_4_4")})),
        # 6. PH_MOBILE (all 6 variants)
        ("09001234567", frozenset({AcceptTag("PH_MOBILE", "local_compact")})),
        ("0900 123 4567", frozenset({AcceptTag("PH_MOBILE", "local_spaced")})),
        ("0900-123-4567", frozenset({AcceptTag("PH_MOBILE", "local_hyphenated")})),
        ("+639001234567", frozenset({AcceptTag("PH_MOBILE", "intl_compact")})),
        ("+63 900 123 4567", frozenset({AcceptTag("PH_MOBILE", "intl_spaced")})),
        ("+63-900-123-4567", frozenset({AcceptTag("PH_MOBILE", "intl_hyphenated")})),
    ],
)
def test_positive_and_overlapping_catalog_matches(
    sample: str, expected_tags: frozenset[AcceptTag]
) -> None:
    actual = _eval_all_stages(sample)
    assert actual == expected_tags

    # Verify operational priority tie-breaker never erases any tag
    if len(actual) > 1:
        winner = min(actual, key=lambda tag: CATALOG.priority_of(tag.pattern_id))
        assert winner.pattern_id == "BIR_TIN"
        assert len(actual) == 3


@pytest.mark.parametrize(
    "sample",
    [
        "",
        "12345678",            # 8 digits (1 short of BIR_TIN base)
        "12345678901",         # 11 digits not starting with 09
        "08001234567",         # 11 digits starting with 08
        "639001234567",        # 12 digits starting with 639 -> wait: 12 digits! Test below separately
        "000111222333444",     # 15 digits (between 14 and 16)
        "00011122233344455",   # 17 digits
        "00-1112223-4",        # SSS 2-7-1 hyphenated form (explicitly inactive in catalog)
        "000-111-222-00",      # BIR TIN 2-digit branch code
        "000-111-222-000000",  # BIR TIN 6-digit branch code
        "000 111 222",         # Spaces instead of hyphens in TIN
        "0000 1111 2222",      # Spaces instead of hyphens in Pag-IBIG
        "0000 1111 2222 3333", # Spaces instead of hyphens in PCN
        "0900-123 4567",       # Mixed separators in PH_MOBILE
        "+63-900 123-4567",    # Mixed separators in PH_MOBILE intl
        "+638001234567",       # Wrong mobile prefix after +63
        "+63900123456",        # Short intl mobile
        "+6390012345678",      # Long intl mobile
        "٠٩٠٠١٢٣٤٥٦٧",         # Arabic-Indic lookalike digits
        "０９００１２３４５６７",   # Fullwidth lookalike digits
        "0900\u2011123\u20114567",  # Non-breaking hyphen lookalike
        "0900\u00a0123\u00a04567",  # Non-breaking space lookalike
    ],
)
def test_negative_and_near_miss_cases(sample: str) -> None:
    if sample == "639001234567":
        # 12 ASCII digits is legitimately a 12-digit numeric match, NOT PH_MOBILE without '+'
        tags = _eval_all_stages(sample)
        assert all(tag.pattern_id != "PH_MOBILE" for tag in tags)
        return
    assert _eval_all_stages(sample) == frozenset()


def test_individual_pattern_machines_agree_with_combined_on_single_family() -> None:
    """Each single-pattern pipeline accepts the exact same variants for its own pattern."""
    samples_by_pattern = {
        "PHILSYS_PCN": ["0000000000000001", "0000-1111-2222-3333"],
        "BIR_TIN": [
            "000111222",
            "000-111-222",
            "000111222333",
            "0001112223334",
            "00011122233344",
            "000-111-222-000",
            "000-111-222-0000",
            "000-111-222-00000",
        ],
        "SSS_NUMBER": ["0123456789"],
        "PHILHEALTH_PIN": ["000111222333", "00-111222333-4"],
        "PAGIBIG_MID": ["000111222333", "0000-1111-2222"],
        "PH_MOBILE": [
            "09001234567",
            "0900 123 4567",
            "0900-123-4567",
            "+639001234567",
            "+63 900 123 4567",
            "+63-900-123-4567",
        ],
    }
    for pattern_id, samples in samples_by_pattern.items():
        pipeline = COMPILED.get_pattern_pipeline(pattern_id)
        for sample in samples:
            expected_for_pat = frozenset(
                tag for tag in _eval_all_stages(sample) if tag.pattern_id == pattern_id
            )
            assert pipeline.nfa.evaluate(sample) == expected_for_pat
            assert pipeline.minimized_dfa.evaluate(sample) == expected_for_pat


@pytest.mark.parametrize(
    ("text", "start", "end", "expected"),
    [
        ("09001234567", 0, 11, True),          # start and end of input
        ("Tel: 09001234567.", 5, 16, True),    # space left, period right
        ("ID09001234567X", 2, 13, True),       # ASCII letters satisfy NUM_BOUNDARY
        ("Tel:+639001234567", 4, 17, True),    # ':' before '+' satisfies NUM_BOUNDARY
        ("5+639001234567", 1, 14, False),      # left of '+' is '5' (ASCII digit) -> fails
        ("109001234567", 1, 12, False),        # ASCII digit on left fails
        ("090012345678", 0, 11, False),        # ASCII digit on right fails
        ("٠09001234567٠", 1, 12, True),        # Unicode non-ASCII digits satisfy NUM_BOUNDARY
    ],
)
def test_num_boundary_policy_cases(
    text: str, start: int, end: int, expected: bool
) -> None:
    assert satisfies_boundary(BoundaryPolicy.NUM_BOUNDARY, text, start, end) is expected
