"""Deliberately simple, independent two-pass reference redactor (test oracle only).

Does NOT import or reuse `privataph.engine.controller`, `context`, or `resolver`.
"""

from __future__ import annotations

from dataclasses import dataclass

from privataph.automata.compiler import CompiledCatalog
from privataph.automata.nfa import AcceptTag
from privataph.catalog.models import satisfies_boundary


@dataclass(frozen=True)
class ReferenceSpan:
    """One leftmost-longest boundary-valid lexical match from the two-pass oracle."""

    start: int
    end: int
    accepting_tags: tuple[AcceptTag, ...]
    priority_winner: AcceptTag
    mask: str = "[REDACTED]"


def reference_scan_and_redact(
    text: str,
    compiled_catalog: CompiledCatalog,
) -> tuple[tuple[ReferenceSpan, ...], str]:
    """Independent two-pass brute-force leftmost-longest recognizer and redactor.

    Pass 1: At each cursor position `i`, evaluate every slice `text[i:j]` from the
    longest bounded display length down to 1 directly on the minimized DFA and keep
    the longest slice with at least one boundary-valid accepting tag.
    Pass 2: Replace each collected span with `[REDACTED]`.
    """
    catalog = compiled_catalog.catalog
    dfa = compiled_catalog.combined.minimized_dfa
    max_len = compiled_catalog.combined.max_display_length
    priority_map = {p.id: p.priority for p in catalog.patterns}
    boundary_map = {p.id: p.boundary_policy for p in catalog.patterns}
    mask_map = {p.id: p.mask_policy.mask_text for p in catalog.patterns}

    # Pass 1: find all leftmost-longest boundary-valid matches.
    spans: list[ReferenceSpan] = []
    n = len(text)
    i = 0
    while i < n:
        matched: ReferenceSpan | None = None
        upper = min(n, i + max_len)
        for j in range(upper, i, -1):
            raw_tags = dfa.evaluate(text[i:j])
            if not raw_tags:
                continue
            valid_tags = tuple(
                sorted(
                    (
                        tag
                        for tag in raw_tags
                        if satisfies_boundary(boundary_map[tag.pattern_id], text, i, j)
                    ),
                    key=lambda tag: (
                        priority_map[tag.pattern_id],
                        tag.pattern_id,
                        tag.variant_id,
                    ),
                )
            )
            if valid_tags:
                winner = valid_tags[0]
                matched = ReferenceSpan(
                    start=i,
                    end=j,
                    accepting_tags=valid_tags,
                    priority_winner=winner,
                    mask=mask_map[winner.pattern_id],
                )
                break
        if matched is not None:
            spans.append(matched)
            i = matched.end
        else:
            i += 1

    # Pass 2: construct redacted text from original normalized string and spans.
    out: list[str] = []
    cursor = 0
    for span in spans:
        if span.start > cursor:
            out.append(text[cursor:span.start])
        out.append(span.mask)
        cursor = span.end
    if cursor < n:
        out.append(text[cursor:])

    return tuple(spans), "".join(out)
