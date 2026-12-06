"""Alphabet partition refinement into canonical symbol classes."""

from __future__ import annotations

from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Iterable

from privataph.automata.ast_nodes import ASCII_DIGITS


_FALLBACK_OTHER_CHARS = "_!@#xyzXYZ?~"


def _format_charset_label(chars: frozenset[str]) -> str:
    """Format a non-empty character set into a deterministic human-readable label."""
    if chars == ASCII_DIGITS:
        return "[0-9]"
    ordered = sorted(chars)
    if len(ordered) == 1:
        return repr(ordered[0])

    ranges: list[str] = []
    start = ordered[0]
    prev = ordered[0]
    for ch in ordered[1:]:
        if ord(ch) == ord(prev) + 1:
            prev = ch
            continue
        ranges.append(start if start == prev else f"{start}-{prev}")
        start = ch
        prev = ch
    ranges.append(start if start == prev else f"{start}-{prev}")
    return "[" + ",".join(ranges) + "]"


@dataclass(frozen=True)
class SymbolClass:
    """A single disjoint character equivalence class in a compiled alphabet."""

    id: int
    label: str
    chars: frozenset[str]
    is_other: bool


@dataclass(frozen=True)
class CompiledAlphabet:
    """Finite partition of Unicode characters into disjoint symbol classes plus OTHER."""

    classes: tuple[SymbolClass, ...]
    other_class_id: int
    _char_to_class: MappingProxyType[str, int] = field(repr=False, compare=False)

    @classmethod
    def from_char_sets(cls, char_sets: Iterable[frozenset[str]]) -> CompiledAlphabet:
        """Build a canonical partition refinement from referenced character sets."""
        unique_sets = sorted(
            (cs for cs in set(char_sets) if cs),
            key=lambda cs: (len(cs), tuple(sorted(cs))),
        )
        active_chars: set[str] = set()
        for cs in unique_sets:
            active_chars.update(cs)

        buckets: dict[tuple[bool, ...], set[str]] = {}
        for ch in sorted(active_chars):
            signature = tuple(ch in cs for cs in unique_sets)
            buckets.setdefault(signature, set()).add(ch)

        frozen_groups = sorted(
            (frozenset(group) for group in buckets.values()),
            key=lambda group: (min(group), tuple(sorted(group))),
        )

        classes_list: list[SymbolClass] = []
        char_map: dict[str, int] = {}
        for class_id, group in enumerate(frozen_groups):
            classes_list.append(
                SymbolClass(
                    id=class_id,
                    label=_format_charset_label(group),
                    chars=group,
                    is_other=False,
                )
            )
            for ch in group:
                char_map[ch] = class_id

        other_id = len(classes_list)
        classes_list.append(
            SymbolClass(
                id=other_id,
                label="OTHER",
                chars=frozenset(),
                is_other=True,
            )
        )
        return cls(
            classes=tuple(classes_list),
            other_class_id=other_id,
            _char_to_class=MappingProxyType(char_map),
        )

    @property
    def num_classes(self) -> int:
        return len(self.classes)

    def classify(self, ch: str) -> int:
        """Map one character to its disjoint symbol class ID."""
        if len(ch) != 1:
            raise ValueError(f"Expected a single character, got {ch!r}.")
        return self._char_to_class.get(ch, self.other_class_id)

    def classes_for_charset(self, chars: frozenset[str]) -> tuple[int, ...]:
        """Return sorted symbol class IDs forming an exact partition of `chars`."""
        matched = [
            sym_class.id
            for sym_class in self.classes
            if not sym_class.is_other and sym_class.chars.issubset(chars)
        ]
        covered = set()
        for cid in matched:
            covered.update(self.classes[cid].chars)
        if covered != chars:
            raise ValueError(
                "Character set is not represented in this CompiledAlphabet."
            )
        return tuple(matched)

    def representative_char(self, class_id: int) -> str:
        """Return a deterministic single character belonging to `class_id`."""
        sym_class = self.classes[class_id]
        if not sym_class.is_other:
            return min(sym_class.chars)
        for candidate in _FALLBACK_OTHER_CHARS:
            if candidate not in self._char_to_class:
                return candidate
        code = 0x0021
        while chr(code) in self._char_to_class:
            code += 1
        return chr(code)
