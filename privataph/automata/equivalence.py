"""Exact finite-state language and accepting-tag-set equivalence verification."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

from privataph.automata.dfa import CompletedTaggedDFA, TaggedDFA
from privataph.automata.minimize import MinimizedTaggedDFA
from privataph.automata.nfa import AcceptTag, TaggedNFA


@dataclass(frozen=True)
class Counterexample:
    """Shortest synthetic input witness distinguishing two automata."""

    symbol_class_ids: tuple[int, ...]
    representative_string: str
    left_tags: frozenset[AcceptTag]
    right_tags: frozenset[AcceptTag]
    reason: str


@dataclass(frozen=True)
class EquivalenceResult:
    """Result of an exact reachable-product equivalence check."""

    equivalent: bool
    visited_pairs: int
    counterexample: Counterexample | None = None


def _reconstruct_path(
    parents: dict[object, tuple[object, int] | None],
    end_key: object,
) -> tuple[int, ...]:
    path: list[int] = []
    cur = end_key
    while True:
        parent = parents[cur]
        if parent is None:
            break
        prev_key, cid = parent
        path.append(cid)
        cur = prev_key
    path.reverse()
    return tuple(path)


def check_nfa_dfa_equivalence(
    nfa: TaggedNFA,
    dfa: TaggedDFA | CompletedTaggedDFA,
) -> EquivalenceResult:
    """Verify exact language and accepting-tag-set equivalence between NFA and DFA."""
    if nfa.alphabet != dfa.alphabet:
        return EquivalenceResult(
            equivalent=False,
            visited_pairs=0,
            counterexample=Counterexample(
                symbol_class_ids=(),
                representative_string="",
                left_tags=frozenset(),
                right_tags=frozenset(),
                reason="Automata do not share the same CompiledAlphabet.",
            ),
        )

    num_classes = nfa.alphabet.num_classes
    start_nfa = tuple(sorted(nfa.epsilon_closure((nfa.start_state,))))
    start_pair: tuple[tuple[int, ...], int | None] = (start_nfa, dfa.start_state)

    parents: dict[object, tuple[object, int] | None] = {start_pair: None}
    queue: deque[tuple[tuple[int, ...], int | None]] = deque((start_pair,))
    visited_pairs = 0

    while queue:
        nfa_subset, dfa_state = queue.popleft()
        visited_pairs += 1

        nfa_tags: set[AcceptTag] = set()
        for q in nfa_subset:
            nfa_tags.update(nfa.accepting_tags[q])
        left_tags = frozenset(nfa_tags)

        right_tags = (
            dfa.accepting_tags[dfa_state] if dfa_state is not None else frozenset()
        )
        if left_tags != right_tags:
            path = _reconstruct_path(parents, (nfa_subset, dfa_state))
            rep = "".join(nfa.alphabet.representative_char(cid) for cid in path)
            return EquivalenceResult(
                equivalent=False,
                visited_pairs=visited_pairs,
                counterexample=Counterexample(
                    symbol_class_ids=path,
                    representative_string=rep,
                    left_tags=left_tags,
                    right_tags=right_tags,
                    reason=(
                        f"Accepting-tag mismatch at NFA subset {nfa_subset} vs DFA state {dfa_state}."
                    ),
                ),
            )

        for cid in range(num_classes):
            moved = nfa.move(nfa_subset, cid)
            nxt_nfa = tuple(sorted(nfa.epsilon_closure(moved))) if moved else ()
            nxt_dfa = dfa.step(dfa_state, cid) if dfa_state is not None else None
            nxt_pair = (nxt_nfa, nxt_dfa)
            if nxt_pair not in parents:
                parents[nxt_pair] = ((nfa_subset, dfa_state), cid)
                queue.append(nxt_pair)

    return EquivalenceResult(equivalent=True, visited_pairs=visited_pairs)


def check_dfa_equivalence(
    left: CompletedTaggedDFA | MinimizedTaggedDFA,
    right: CompletedTaggedDFA | MinimizedTaggedDFA,
) -> EquivalenceResult:
    """Verify exact language and accepting-tag-set equivalence between two total DFAs."""
    if left.alphabet != right.alphabet:
        return EquivalenceResult(
            equivalent=False,
            visited_pairs=0,
            counterexample=Counterexample(
                symbol_class_ids=(),
                representative_string="",
                left_tags=frozenset(),
                right_tags=frozenset(),
                reason="DFAs do not share the same CompiledAlphabet.",
            ),
        )

    num_classes = left.alphabet.num_classes
    start_pair = (left.start_state, right.start_state)
    parents: dict[object, tuple[object, int] | None] = {start_pair: None}
    queue: deque[tuple[int, int]] = deque((start_pair,))
    visited_pairs = 0

    while queue:
        s1, s2 = queue.popleft()
        visited_pairs += 1

        left_tags = left.accepting_tags[s1]
        right_tags = right.accepting_tags[s2]
        if left_tags != right_tags:
            path = _reconstruct_path(parents, (s1, s2))
            rep = "".join(left.alphabet.representative_char(cid) for cid in path)
            return EquivalenceResult(
                equivalent=False,
                visited_pairs=visited_pairs,
                counterexample=Counterexample(
                    symbol_class_ids=path,
                    representative_string=rep,
                    left_tags=left_tags,
                    right_tags=right_tags,
                    reason=f"Accepting-tag mismatch at product state ({s1}, {s2}).",
                ),
            )

        for cid in range(num_classes):
            nxt_pair = (left.step(s1, cid), right.step(s2, cid))
            if nxt_pair not in parents:
                parents[nxt_pair] = ((s1, s2), cid)
                queue.append(nxt_pair)

    return EquivalenceResult(equivalent=True, visited_pairs=visited_pairs)
