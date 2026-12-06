"""Tests for the hand-written restricted regular-language parser."""

from __future__ import annotations

import pytest

from privataph.automata import (
    AlternationNode,
    ConcatNode,
    DigitClassNode,
    ExpressionSyntaxError,
    LiteralNode,
    RepeatNode,
    parse_expression,
)


def test_parse_valid_constructs_and_precedence() -> None:
    # Repetition binds tighter than concatenation, which binds tighter than alternation.
    parsed = parse_expression('D{2} | "+63" D{3,4}')
    assert parsed.min_length == 2
    assert parsed.max_length == 7
    assert isinstance(parsed.root, AlternationNode)
    left, right = parsed.root.branches
    assert isinstance(left, RepeatNode)
    assert isinstance(left.child, DigitClassNode)
    assert (left.min_times, left.max_times) == (2, 2)

    assert isinstance(right, ConcatNode)
    lit, rep = right.items
    assert isinstance(lit, LiteralNode)
    assert lit.value == "+63"
    assert isinstance(rep, RepeatNode)
    assert (rep.min_times, rep.max_times) == (3, 4)


def test_whitespace_ignored_outside_literals_but_preserved_inside() -> None:
    parsed = parse_expression('  "09" \t D{2} \n " " D{3}  ')
    assert parsed.min_length == 8
    assert parsed.max_length == 8
    assert isinstance(parsed.root, ConcatNode)
    assert isinstance(parsed.root.items[2], LiteralNode)
    assert parsed.root.items[2].value == " "


def test_json_escapes_in_quoted_literals() -> None:
    parsed = parse_expression(r'"\"\\\u002D\t" D')
    assert parsed.min_length == 5
    assert parsed.max_length == 5
    assert isinstance(parsed.root, ConcatNode)
    lit = parsed.root.items[0]
    assert isinstance(lit, LiteralNode)
    assert lit.value == '"\\-\t'


@pytest.mark.parametrize(
    ("expr", "expected_pos"),
    [
        ("", 0),
        ("   \t\n ", 0),
        ("D*", 1),
        ("D+", 1),
        ("D?", 1),
        ("D{2,}", 1),
        ("D{,3}", 1),
        ("D{0}", 1),
        ("D{0,0}", 1),
        ("D{5,3}", 1),
        ("D{257}", 1),
        ('""', 0),
        ("()", 0),
        ("D|", 1),
        ("|D", 0),
        ("D||D", 1),
        ("D{2}{3}", 4),
        ("D{0,2}", 0),
        ('("a" | D{0,1})', 0),
        ("(?=D)", 0),
        ("[0-9]", 0),
        (".", 0),
        ("^D$", 0),
        ("\\1", 0),
        ('"09', 0),
        (r'"\q"', 1),
        ("X", 0),
        ("D}", 1),
        ("(D", 0),
        ("D)", 1),
    ],
)
def test_invalid_expressions_rejected_with_position_and_hint(
    expr: str, expected_pos: int
) -> None:
    with pytest.raises(ExpressionSyntaxError) as exc_info:
        parse_expression(expr, pattern_id="TEST_PAT", variant_id="test_var")
    err = exc_info.value
    assert err.position == expected_pos
    assert err.pattern_id == "TEST_PAT"
    assert err.variant_id == "test_var"
    assert err.reason
    assert err.hint
