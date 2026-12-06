"""Subset construction (TaggedDFA) and dead-state completion (CompletedTaggedDFA)."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

from privataph.automata.alphabet import CompiledAlphabet
from privataph.automata.errors import AutomatonValidationError
from privataph.automata.nfa import AcceptTag, TaggedNFA


@dataclass(frozen=True)
class TaggedDFA:
    """Determinized partial tagged DFA produced by subset construction."""

    alphabet: CompiledAlphabet
    start_state: int
    num_states: int
    transitions: tuple[tuple[tuple[int, int], ...], ...]
    accepting_tags: tuple[frozenset[AcceptTag], ...]
    nfa_subsets: tuple[tuple[int, ...], ...]

    def step(self, state: int, symbol_class_id: int) -> int | None:
        """Return next DFA state for `symbol_class_id`, or None if undefined."""
        for cid, target in self.transitions[state]:
            if cid == symbol_class_id:
                return target
        return None

    def evaluate(self, text: str) -> frozenset[AcceptTag]:
        """Run the partial DFA over `text` and return the accepting tag set."""
        state: int | None = self.start_state
        for ch in text:
            if state is None:
                return frozenset()
            cid = self.alphabet.classify(ch)
            state = self.step(state, cid)
        if state is None:
            return frozenset()
        return self.accepting_tags[state]

    def accepts(self, text: str) -> bool:
        return bool(self.evaluate(text))

    def transition_count(self) -> int:
        return sum(len(row) for row in self.transitions)


@dataclass(frozen=True)
class CompletedTaggedDFA:
    """Total-transition tagged DFA with an explicit dead sink state."""

    alphabet: CompiledAlphabet
    start_state: int
    dead_state: int
    num_states: int
    transitions: tuple[tuple[int, ...], ...]
    accepting_tags: tuple[frozenset[AcceptTag], ...]
    nfa_subsets: tuple[tuple[int, ...], ...]

    def step(self, state: int, symbol_class_id: int) -> int:
        """Return the deterministic next state in O(1)."""
        return self.transitions[state][symbol_class_id]

    def evaluate(self, text: str) -> frozenset[AcceptTag]:
        """Run the completed DFA over `text` and return the accepting tag set."""
        state = self.start_state
        for ch in text:
            cid = self.alphabet.classify(ch)
            state = self.transitions[state][cid]
        return self.accepting_tags[state]

    def accepts(self, text: str) -> bool:
        return bool(self.evaluate(text))

    def transition_count(self) -> int:
        return self.num_states * self.alphabet.num_classes


def validate_tagged_dfa(dfa: TaggedDFA) -> None:
    """Validate structural invariants of a determinized partial TaggedDFA."""
    n = dfa.num_states
    if n <= 0:
        raise AutomatonValidationError("TaggedDFA must have at least one state.")
    if not (0 <= dfa.start_state < n):
        raise AutomatonValidationError(
            f"TaggedDFA start_state {dfa.start_state} out of range [0, {n})."
        )
    if (
        len(dfa.transitions) != n
        or len(dfa.accepting_tags) != n
        or len(dfa.nfa_subsets) != n
    ):
        raise AutomatonValidationError(
            "TaggedDFA per-state tuple lengths do not match num_states."
        )

    num_classes = dfa.alphabet.num_classes
    seen_subsets: set[tuple[int, ...]] = set()
    for state in range(n):
        subset = dfa.nfa_subsets[state]
        if not subset or list(subset) != sorted(set(subset)):
            raise AutomatonValidationError(
                f"TaggedDFA state {state} NFA subset must be non-empty, sorted, and unique."
            )
        if subset in seen_subsets:
            raise AutomatonValidationError(
                f"TaggedDFA contains duplicate NFA subset {subset}."
            )
        seen_subsets.add(subset)

        prev_cid = -1
        for cid, target in dfa.transitions[state]:
            if not (0 <= cid < num_classes) or cid <= prev_cid:
                raise AutomatonValidationError(
                    f"TaggedDFA transitions on state {state} have invalid or unsorted class IDs."
                )
            prev_cid = cid
            if not (0 <= target < n):
                raise AutomatonValidationError(
                    f"TaggedDFA transition target {target} out of range [0, {n})."
                )


def validate_completed_dfa(dfa: CompletedTaggedDFA) -> None:
    """Validate structural invariants of a CompletedTaggedDFA."""
    n = dfa.num_states
    k = dfa.alphabet.num_classes
    if n <= 0:
        raise AutomatonValidationError(
            "CompletedTaggedDFA must have at least one state."
        )
    if not (0 <= dfa.start_state < n):
        raise AutomatonValidationError(
            f"CompletedTaggedDFA start_state {dfa.start_state} out of range [0, {n})."
        )
    if not (0 <= dfa.dead_state < n):
        raise AutomatonValidationError(
            f"CompletedTaggedDFA dead_state {dfa.dead_state} out of range [0, {n})."
        )
    if (
        len(dfa.transitions) != n
        or len(dfa.accepting_tags) != n
        or len(dfa.nfa_subsets) != n
    ):
        raise AutomatonValidationError(
            "CompletedTaggedDFA per-state tuple lengths do not match num_states."
        )
    if dfa.accepting_tags[dfa.dead_state]:
        raise AutomatonValidationError(
            "CompletedTaggedDFA dead_state must not carry accepting tags."
        )
    for state in range(n):
        row = dfa.transitions[state]
        if len(row) != k:
            raise AutomatonValidationError(
                f"CompletedTaggedDFA transition row {state} length {len(row)} != {k}."
            )
        for target in row:
            if not (0 <= target < n):
                raise AutomatonValidationError(
                    f"CompletedTaggedDFA target {target} out of range [0, {n})."
                )
            if state == dfa.dead_state and target != dfa.dead_state:
                raise AutomatonValidationError(
                    "CompletedTaggedDFA dead_state must loop to itself on all symbol classes."
                )


def determinize_nfa(nfa: TaggedNFA) -> TaggedDFA:
    """Convert a TaggedNFA to a canonically ordered partial TaggedDFA via subset construction."""
    num_classes = nfa.alphabet.num_classes
    start_subset = tuple(sorted(nfa.epsilon_closure((nfa.start_state,))))

    subset_to_id: dict[tuple[int, ...], int] = {start_subset: 0}
    subsets: list[tuple[int, ...]] = [start_subset]
    transitions_list: list[tuple[tuple[int, int], ...]] = []
    accepting_list: list[frozenset[AcceptTag]] = []

    queue: deque[int] = deque((0,))
    while queue:
        sid = queue.popleft()
        subset = subsets[sid]

        merged_tags: set[AcceptTag] = set()
        for q in subset:
            merged_tags.update(nfa.accepting_tags[q])
        accepting_list.append(frozenset(merged_tags))

        row: list[tuple[int, int]] = []
        for cid in range(num_classes):
            moved = nfa.move(subset, cid)
            if not moved:
                continue
            target_subset = tuple(sorted(nfa.epsilon_closure(moved)))
            target_id = subset_to_id.get(target_subset)
            if target_id is None:
                target_id = len(subsets)
                subset_to_id[target_subset] = target_id
                subsets.append(target_subset)
                queue.append(target_id)
            row.append((cid, target_id))
        transitions_list.append(tuple(row))

    dfa = TaggedDFA(
        alphabet=nfa.alphabet,
        start_state=0,
        num_states=len(subsets),
        transitions=tuple(transitions_list),
        accepting_tags=tuple(accepting_list),
        nfa_subsets=tuple(subsets),
    )
    validate_tagged_dfa(dfa)
    return dfa


def complete_dfa(dfa: TaggedDFA) -> CompletedTaggedDFA:
    """Make a TaggedDFA total by adding an explicit dead sink state."""
    num_classes = dfa.alphabet.num_classes
    dead_state = dfa.num_states

    rows: list[tuple[int, ...]] = []
    for state in range(dfa.num_states):
        trans_map = dict(dfa.transitions[state])
        rows.append(
            tuple(trans_map.get(cid, dead_state) for cid in range(num_classes))
        )
    rows.append(tuple(dead_state for _ in range(num_classes)))

    completed = CompletedTaggedDFA(
        alphabet=dfa.alphabet,
        start_state=dfa.start_state,
        dead_state=dead_state,
        num_states=dfa.num_states + 1,
        transitions=tuple(rows),
        accepting_tags=dfa.accepting_tags + (frozenset(),),
        nfa_subsets=dfa.nfa_subsets + ((),),
    )
    validate_completed_dfa(completed)
    return completed
