"""Tag-preserving Myhill-Nerode table-filling minimization for completed tagged DFAs."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

from privataph.automata.alphabet import CompiledAlphabet
from privataph.automata.dfa import CompletedTaggedDFA
from privataph.automata.errors import AutomatonValidationError
from privataph.automata.nfa import AcceptTag


@dataclass(frozen=True)
class MinimizedTaggedDFA:
    """Minimized total tagged DFA preserving complete accepting-tag signatures."""

    alphabet: CompiledAlphabet
    start_state: int
    dead_state: int
    num_states: int
    transitions: tuple[tuple[int, ...], ...]
    accepting_tags: tuple[frozenset[AcceptTag], ...]
    equivalence_classes: tuple[tuple[int, ...], ...]
    state_mapping: tuple[int, ...]
    refinement_passes: int

    def step(self, state: int, symbol_class_id: int) -> int:
        """Return the deterministic next state in O(1)."""
        return self.transitions[state][symbol_class_id]

    def evaluate(self, text: str) -> frozenset[AcceptTag]:
        """Run the minimized DFA over `text` and return the accepting tag set."""
        state = self.start_state
        for ch in text:
            cid = self.alphabet.classify(ch)
            state = self.transitions[state][cid]
        return self.accepting_tags[state]

    def accepts(self, text: str) -> bool:
        return bool(self.evaluate(text))

    def transition_count(self) -> int:
        return self.num_states * self.alphabet.num_classes


def _compute_distinguishable_table(
    num_states: int,
    num_classes: int,
    transitions: tuple[tuple[int, ...], ...],
    accepting_tags: tuple[frozenset[AcceptTag], ...],
) -> tuple[list[list[bool]], int]:
    """Run textbook Myhill-Nerode table-filling over observable tag signatures."""
    distinguishable = [[False] * num_states for _ in range(num_states)]

    # Base pass: states with different complete accepting-tag sets are distinguishable.
    for i in range(num_states):
        tags_i = accepting_tags[i]
        for j in range(i + 1, num_states):
            if tags_i != accepting_tags[j]:
                distinguishable[i][j] = True
                distinguishable[j][i] = True

    passes = 0
    changed = True
    while changed:
        changed = False
        passes += 1
        for i in range(num_states):
            ti = transitions[i]
            for j in range(i + 1, num_states):
                if distinguishable[i][j]:
                    continue
                tj = transitions[j]
                for cid in range(num_classes):
                    ni = ti[cid]
                    nj = tj[cid]
                    if ni != nj and distinguishable[ni][nj]:
                        distinguishable[i][j] = True
                        distinguishable[j][i] = True
                        changed = True
                        break

    return distinguishable, passes


def validate_minimized_dfa(
    minimized: MinimizedTaggedDFA,
    *,
    completed: CompletedTaggedDFA | None = None,
) -> None:
    """Validate structural invariants and true minimality of a MinimizedTaggedDFA."""
    n = minimized.num_states
    k = minimized.alphabet.num_classes
    if n <= 0:
        raise AutomatonValidationError(
            "MinimizedTaggedDFA must have at least one state."
        )
    if not (0 <= minimized.start_state < n):
        raise AutomatonValidationError(
            f"MinimizedTaggedDFA start_state {minimized.start_state} out of range."
        )
    if not (0 <= minimized.dead_state < n):
        raise AutomatonValidationError(
            f"MinimizedTaggedDFA dead_state {minimized.dead_state} out of range."
        )
    if (
        len(minimized.transitions) != n
        or len(minimized.accepting_tags) != n
        or len(minimized.equivalence_classes) != n
    ):
        raise AutomatonValidationError(
            "MinimizedTaggedDFA per-state tuple lengths do not match num_states."
        )
    if minimized.accepting_tags[minimized.dead_state]:
        raise AutomatonValidationError(
            "MinimizedTaggedDFA dead_state must not carry accepting tags."
        )
    for state in range(n):
        row = minimized.transitions[state]
        if len(row) != k:
            raise AutomatonValidationError(
                f"MinimizedTaggedDFA transition row {state} length {len(row)} != {k}."
            )
        for target in row:
            if not (0 <= target < n):
                raise AutomatonValidationError(
                    f"MinimizedTaggedDFA target {target} out of range."
                )
            if state == minimized.dead_state and target != minimized.dead_state:
                raise AutomatonValidationError(
                    "MinimizedTaggedDFA dead_state must loop to itself on all symbol classes."
                )

    if completed is not None:
        if len(minimized.state_mapping) != completed.num_states:
            raise AutomatonValidationError(
                "MinimizedTaggedDFA state_mapping length must match completed DFA num_states."
            )
        seen_orig: list[int] = []
        for min_id, eq_class in enumerate(minimized.equivalence_classes):
            if not eq_class or list(eq_class) != sorted(set(eq_class)):
                raise AutomatonValidationError(
                    f"Equivalence class {min_id} must be non-empty, sorted, and unique."
                )
            for orig_id in eq_class:
                if minimized.state_mapping[orig_id] != min_id:
                    raise AutomatonValidationError(
                        f"state_mapping[{orig_id}] does not match equivalence_classes[{min_id}]."
                    )
                if completed.accepting_tags[orig_id] != minimized.accepting_tags[min_id]:
                    raise AutomatonValidationError(
                        f"Merged state {orig_id} has different accepting tags from minimized state {min_id}."
                    )
                seen_orig.append(orig_id)
        if sorted(seen_orig) != list(range(completed.num_states)):
            raise AutomatonValidationError(
                "equivalence_classes do not form an exact partition of completed DFA states."
            )

    # Verify true minimality: every pair of distinct states must be distinguishable.
    dist, _ = _compute_distinguishable_table(
        n, k, minimized.transitions, minimized.accepting_tags
    )
    for i in range(n):
        for j in range(i + 1, n):
            if not dist[i][j]:
                raise AutomatonValidationError(
                    f"MinimizedTaggedDFA is not minimal: states {i} and {j} are indistinguishable."
                )


def minimize_completed_dfa(completed: CompletedTaggedDFA) -> MinimizedTaggedDFA:
    """Minimize a CompletedTaggedDFA while preserving complete accepting-tag sets."""
    n = completed.num_states
    k = completed.alphabet.num_classes
    distinguishable, passes = _compute_distinguishable_table(
        n, k, completed.transitions, completed.accepting_tags
    )

    # Group indistinguishable states into equivalence classes.
    assigned = [-1] * n
    raw_classes: list[tuple[int, ...]] = []
    for i in range(n):
        if assigned[i] != -1:
            continue
        group = [i]
        assigned[i] = len(raw_classes)
        for j in range(i + 1, n):
            if not distinguishable[i][j]:
                group.append(j)
                assigned[j] = assigned[i]
        raw_classes.append(tuple(group))

    # Verify equivalence relation transitivity and transition congruence.
    for group in raw_classes:
        rep = group[0]
        for other in group[1:]:
            for cid in range(k):
                if (
                    assigned[completed.transitions[rep][cid]]
                    != assigned[completed.transitions[other][cid]]
                ):
                    raise AutomatonValidationError(
                        f"Myhill-Nerode transition congruence violated for states {rep}, {other}."
                    )

    # Canonical BFS ordering of reachable equivalence classes from start_state's class.
    raw_start_class = assigned[completed.start_state]
    raw_to_canon: dict[int, int] = {raw_start_class: 0}
    canon_order: list[int] = [raw_start_class]
    queue: deque[int] = deque((raw_start_class,))

    while queue:
        raw_cid = queue.popleft()
        rep_orig = raw_classes[raw_cid][0]
        for sym_cid in range(k):
            nxt_raw = assigned[completed.transitions[rep_orig][sym_cid]]
            if nxt_raw not in raw_to_canon:
                raw_to_canon[nxt_raw] = len(canon_order)
                canon_order.append(nxt_raw)
                queue.append(nxt_raw)

    # Append any unreachable raw classes deterministically if ever passed a non-trimmed DFA.
    for raw_cid in range(len(raw_classes)):
        if raw_cid not in raw_to_canon:
            raw_to_canon[raw_cid] = len(canon_order)
            canon_order.append(raw_cid)

    eq_classes = tuple(raw_classes[raw_cid] for raw_cid in canon_order)
    state_mapping = tuple(raw_to_canon[assigned[orig]] for orig in range(n))
    transitions = tuple(
        tuple(
            state_mapping[completed.transitions[eq_class[0]][sym_cid]]
            for sym_cid in range(k)
        )
        for eq_class in eq_classes
    )
    accepting_tags = tuple(
        completed.accepting_tags[eq_class[0]] for eq_class in eq_classes
    )
    dead_state = state_mapping[completed.dead_state]

    minimized = MinimizedTaggedDFA(
        alphabet=completed.alphabet,
        start_state=state_mapping[completed.start_state],
        dead_state=dead_state,
        num_states=len(eq_classes),
        transitions=transitions,
        accepting_tags=accepting_tags,
        equivalence_classes=eq_classes,
        state_mapping=state_mapping,
        refinement_passes=passes,
    )
    validate_minimized_dfa(minimized, completed=completed)
    return minimized
