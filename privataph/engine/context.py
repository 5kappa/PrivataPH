"""Bounded context automata and label-evidence collection (zero `re` / `regex`).

Implements Decision 011 and Decision 012: approved catalog labels are compiled
through PrivataPH's own expression parser and automata pipeline into a separate
minimized tagged DFA, independent of the identifier recognizer.
"""

from __future__ import annotations

from dataclasses import dataclass
import json

from privataph.automata.compiler import CompiledPipeline, compile_expressions
from privataph.automata.nfa import AcceptTag
from privataph.automata.parser import parse_expression
from privataph.catalog.models import PatternCatalog, is_ascii_digit, normalize_context_label
from privataph.documents.models import NormalizedDocument, RelationshipKind, TextUnit

INLINE_WINDOW_MAX_CHARS = 16
INLINE_GAP_CHARS = frozenset((" ", "\t", ":", "-", "=", "#"))
_CHAIN_PUNCTUATION = frozenset((" ", "\t", ":", "-", "=", "#", "/", ",", "&"))
_CHAIN_CONJUNCTIONS = frozenset(("", ":", "-", "=", "#", "/", ",", "&", "or", "and", ", or", ", and"))


def _is_ascii_alpha(ch: str) -> bool:
    return ("a" <= ch <= "z") or ("A" <= ch <= "Z")


def _is_ascii_alnum(ch: str) -> bool:
    return is_ascii_digit(ch) or _is_ascii_alpha(ch)


def _ascii_lower(ch: str) -> str:
    return chr(ord(ch) + 32) if "A" <= ch <= "Z" else ch


@dataclass(frozen=True)
class LabelOccurrence:
    """One recognized approved context label occurrence in original unit coordinates."""

    start: int
    end: int
    pattern_ids: tuple[str, ...]


@dataclass(frozen=True)
class CompiledContextAutomaton:
    """Compiled minimized tagged DFA for catalog context labels."""

    pipeline: CompiledPipeline
    max_label_length: int


def compile_context_automaton(catalog: PatternCatalog) -> CompiledContextAutomaton:
    """Compile every catalog pattern's approved context labels into one tagged DFA."""
    items = []
    max_len = 0
    for pattern in catalog.patterns:
        for idx, raw_label in enumerate(pattern.context_labels):
            norm_label = normalize_context_label(raw_label)
            if len(norm_label) > max_len:
                max_len = len(norm_label)
            expr = json.dumps(norm_label, ensure_ascii=False)
            parsed = parse_expression(
                expr,
                pattern_id=f"CTX_{pattern.id}",
                variant_id=f"label_{idx}",
            )
            items.append((AcceptTag(pattern_id=pattern.id, variant_id=f"label_{idx}"), parsed))

    pipeline = compile_expressions(
        machine_id="catalog:context_labels",
        items=items,
        catalog_version=catalog.catalog_version,
        catalog_hash=catalog.catalog_hash,
        pattern_ids=tuple(pattern.id for pattern in catalog.patterns),
    )
    return CompiledContextAutomaton(pipeline=pipeline, max_label_length=max_len)


def _project_for_label_scan(text: str) -> tuple[str, list[int], list[int]]:
    """ASCII-lowercase `text` and collapse consecutive horizontal spaces with exact span maps."""
    norm_chars: list[str] = []
    slot_starts: list[int] = []
    slot_ends: list[int] = []

    idx = 0
    n = len(text)
    while idx < n:
        ch = text[idx]
        if ch in (" ", "\t"):
            run_start = idx
            while idx < n and text[idx] in (" ", "\t"):
                idx += 1
            norm_chars.append(" ")
            slot_starts.append(run_start)
            slot_ends.append(idx)
        else:
            norm_chars.append(_ascii_lower(ch))
            slot_starts.append(idx)
            slot_ends.append(idx + 1)
            idx += 1

    return "".join(norm_chars), slot_starts, slot_ends


def find_label_occurrences(
    unit_text: str,
    ctx_automaton: CompiledContextAutomaton,
) -> tuple[LabelOccurrence, ...]:
    """Locate all boundary-valid approved context label occurrences using the context DFA."""
    if not unit_text:
        return ()

    norm_text, slot_starts, slot_ends = _project_for_label_scan(unit_text)
    dfa = ctx_automaton.pipeline.minimized_dfa
    alphabet = dfa.alphabet
    n = len(norm_text)
    occurrences: list[LabelOccurrence] = []

    pos = 0
    while pos < n:
        if pos > 0 and _is_ascii_alnum(norm_text[pos - 1]):
            pos += 1
            continue

        state = dfa.start_state
        best_end: int | None = None
        best_tags: frozenset[AcceptTag] = frozenset()

        cur = pos
        while cur < n:
            cid = alphabet.classify(norm_text[cur])
            nxt = dfa.step(state, cid)
            if nxt == dfa.dead_state:
                break
            state = nxt
            cur += 1
            tags = dfa.accepting_tags[state]
            if tags:
                right_ok = (cur == n) or (not _is_ascii_alnum(norm_text[cur]))
                if right_ok:
                    best_end = cur
                    best_tags = tags

        if best_end is not None:
            pattern_ids = tuple(dict.fromkeys(tag.pattern_id for tag in sorted(best_tags)))
            occurrences.append(
                LabelOccurrence(
                    start=slot_starts[pos],
                    end=slot_ends[best_end - 1],
                    pattern_ids=pattern_ids,
                )
            )
            pos = best_end
        else:
            pos += 1

    return tuple(occurrences)


def _is_chain_separator(gap: str) -> bool:
    """Return True if `gap` between two labels is a bounded conjunction/separator."""
    if len(gap) > INLINE_WINDOW_MAX_CHARS:
        return False
    if all(ch in _CHAIN_PUNCTUATION for ch in gap):
        return True
    normalized = normalize_context_label(gap)
    if normalized not in _CHAIN_CONJUNCTIONS:
        return False
    # If alphabetic conjunction words ("or", "and") appear, require whitespace separation.
    if normalized.endswith(("or", "and")):
        has_left_space = bool(gap) and gap[0] in (" ", "\t", ",", "/")
        has_right_space = bool(gap) and gap[-1] in (" ", "\t")
        return has_left_space and has_right_space
    return True


def _collect_inline_labels(
    unit_text: str,
    match_start: int,
    occurrences: tuple[LabelOccurrence, ...],
) -> tuple[str, ...]:
    """Collect approved labels within the 16-char preceding inline window, including chained labels."""
    candidates = [occ for occ in occurrences if occ.end <= match_start]
    if not candidates:
        return ()

    last = candidates[-1]
    gap_len = match_start - last.end
    if gap_len > INLINE_WINDOW_MAX_CHARS:
        return ()

    gap = unit_text[last.end:match_start]
    if not all(ch in INLINE_GAP_CHARS for ch in gap):
        return ()
    if gap_len == 0 and last.end > 0 and _is_ascii_alnum(unit_text[last.end - 1]):
        return ()

    collected_occurrences = [last]
    cur_start = last.start
    for prev in reversed(candidates[:-1]):
        between = unit_text[prev.end:cur_start]
        if _is_chain_separator(between):
            collected_occurrences.append(prev)
            cur_start = prev.start
        else:
            break

    pattern_ids: list[str] = []
    for occ in reversed(collected_occurrences):
        for pid in occ.pattern_ids:
            if pid not in pattern_ids:
                pattern_ids.append(pid)
    return tuple(pattern_ids)


def _cell_covers_labels(cell_text: str, occurrences: tuple[LabelOccurrence, ...]) -> tuple[str, ...]:
    """Verify that recognized label(s) account for an adjacent table label cell."""
    if not occurrences:
        return ()

    trimmed_start = 0
    while trimmed_start < len(cell_text) and cell_text[trimmed_start] in (" ", "\t"):
        trimmed_start += 1
    trimmed_end = len(cell_text)
    while trimmed_end > trimmed_start and cell_text[trimmed_end - 1] in (" ", "\t", ":", "-", "=", "#"):
        trimmed_end -= 1

    if occurrences[0].start > trimmed_start or occurrences[-1].end < trimmed_end:
        return ()

    for idx in range(len(occurrences) - 1):
        between = cell_text[occurrences[idx].end : occurrences[idx + 1].start]
        if not _is_chain_separator(between):
            return ()

    pattern_ids: list[str] = []
    for occ in occurrences:
        for pid in occ.pattern_ids:
            if pid not in pattern_ids:
                pattern_ids.append(pid)
    return tuple(pattern_ids)


def collect_context_evidence(
    doc: NormalizedDocument,
    unit: TextUnit,
    match_start: int,
    inline_occurrences: tuple[LabelOccurrence, ...],
    ctx_automaton: CompiledContextAutomaton,
    *,
    unit_label_cache: dict[str, tuple[str, ...]] | None = None,
) -> tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...]]:
    """Collect inline and ADJACENT_TABLE_LABEL pattern IDs from original normalized text."""
    inline_patterns = _collect_inline_labels(unit.text, match_start, inline_occurrences)

    structured_patterns: list[str] = []
    rel_unit_ids: list[str] = []
    for rel in doc.relationships:
        if (
            rel.kind is RelationshipKind.ADJACENT_TABLE_LABEL
            and rel.target_unit_id == unit.unit_id
        ):
            rel_unit_ids.append(rel.source_unit_id)
            if unit_label_cache is not None and rel.source_unit_id in unit_label_cache:
                cell_patterns = unit_label_cache[rel.source_unit_id]
            else:
                src_unit = doc.get_unit(rel.source_unit_id)
                cell_occs = find_label_occurrences(src_unit.text, ctx_automaton)
                cell_patterns = _cell_covers_labels(src_unit.text, cell_occs)
                if unit_label_cache is not None:
                    unit_label_cache[rel.source_unit_id] = cell_patterns
            for pid in cell_patterns:
                if pid not in structured_patterns:
                    structured_patterns.append(pid)

    return inline_patterns, tuple(structured_patterns), tuple(rel_unit_ids)
