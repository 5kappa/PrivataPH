"""Immutable source-mapped syntax tree nodes for the restricted regular language."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SourceSpan:
    """Zero-based half-open character offset span within a pattern expression."""

    start: int
    end: int

    def __post_init__(self) -> None:
        if self.start < 0 or self.end < self.start:
            raise ValueError(f"Invalid SourceSpan({self.start}, {self.end}).")


@dataclass(frozen=True)
class DigitClassNode:
    """Matches one ASCII digit in ['0'..'9']."""

    span: SourceSpan

    @property
    def min_length(self) -> int:
        return 1

    @property
    def max_length(self) -> int:
        return 1


@dataclass(frozen=True)
class LiteralNode:
    """Matches a non-empty exact literal string."""

    value: str
    span: SourceSpan

    def __post_init__(self) -> None:
        if not self.value:
            raise ValueError("LiteralNode value must be non-empty.")

    @property
    def min_length(self) -> int:
        return len(self.value)

    @property
    def max_length(self) -> int:
        return len(self.value)


@dataclass(frozen=True)
class ConcatNode:
    """Sequential concatenation of two or more sub-expressions."""

    items: tuple[RegexNode, ...]
    span: SourceSpan

    def __post_init__(self) -> None:
        if len(self.items) < 2:
            raise ValueError("ConcatNode requires at least two items.")

    @property
    def min_length(self) -> int:
        return sum(item.min_length for item in self.items)

    @property
    def max_length(self) -> int:
        return sum(item.max_length for item in self.items)


@dataclass(frozen=True)
class AlternationNode:
    """Alternation (union) of two or more branches."""

    branches: tuple[RegexNode, ...]
    span: SourceSpan

    def __post_init__(self) -> None:
        if len(self.branches) < 2:
            raise ValueError("AlternationNode requires at least two branches.")

    @property
    def min_length(self) -> int:
        return min(branch.min_length for branch in self.branches)

    @property
    def max_length(self) -> int:
        return max(branch.max_length for branch in self.branches)


@dataclass(frozen=True)
class RepeatNode:
    """Bounded repetition {n} or {m,n} of a sub-expression."""

    child: RegexNode
    min_times: int
    max_times: int
    span: SourceSpan

    def __post_init__(self) -> None:
        if self.min_times < 0 or self.max_times < 1 or self.min_times > self.max_times:
            raise ValueError(
                f"Invalid RepeatNode bounds ({self.min_times}, {self.max_times})."
            )

    @property
    def min_length(self) -> int:
        return self.child.min_length * self.min_times

    @property
    def max_length(self) -> int:
        return self.child.max_length * self.max_times


RegexNode = DigitClassNode | LiteralNode | ConcatNode | AlternationNode | RepeatNode


ASCII_DIGITS: frozenset[str] = frozenset("0123456789")


def collect_char_sets(node: RegexNode) -> tuple[frozenset[str], ...]:
    """Collect distinct character sets referenced by an AST in canonical traversal order."""
    seen: list[frozenset[str]] = []
    seen_set: set[frozenset[str]] = set()

    def _visit(current: RegexNode) -> None:
        if isinstance(current, DigitClassNode):
            if ASCII_DIGITS not in seen_set:
                seen_set.add(ASCII_DIGITS)
                seen.append(ASCII_DIGITS)
        elif isinstance(current, LiteralNode):
            for ch in current.value:
                singleton = frozenset((ch,))
                if singleton not in seen_set:
                    seen_set.add(singleton)
                    seen.append(singleton)
        elif isinstance(current, ConcatNode):
            for item in current.items:
                _visit(item)
        elif isinstance(current, AlternationNode):
            for branch in current.branches:
                _visit(branch)
        elif isinstance(current, RepeatNode):
            _visit(current.child)

    _visit(node)
    return tuple(seen)


@dataclass(frozen=True)
class ParsedExpression:
    """Validated restricted regular-language expression and its finite-length analysis."""

    expression: str
    root: RegexNode
    min_length: int
    max_length: int
    referenced_char_sets: tuple[frozenset[str], ...]
