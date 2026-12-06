"""Thompson construction and immutable tagged epsilon-NFA IR."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Iterable, Sequence

from privataph.automata.alphabet import CompiledAlphabet
from privataph.automata.ast_nodes import (
    ASCII_DIGITS,
    AlternationNode,
    ConcatNode,
    DigitClassNode,
    LiteralNode,
    ParsedExpression,
    RegexNode,
    RepeatNode,
)
from privataph.automata.errors import AutomatonValidationError


@dataclass(frozen=True, order=True)
class AcceptTag:
    """Identifies one catalog pattern and variant on an accepting state."""

    pattern_id: str
    variant_id: str

    @property
    def label(self) -> str:
        return f"{self.pattern_id}:{self.variant_id}"


@dataclass(frozen=True)
class TaggedNFA:
    """Immutable, canonically ordered tagged epsilon-NFA."""

    alphabet: CompiledAlphabet
    start_state: int
    num_states: int
    epsilon_transitions: tuple[tuple[int, ...], ...]
    symbol_transitions: tuple[tuple[tuple[int, tuple[int, ...]], ...], ...]
    accepting_tags: tuple[frozenset[AcceptTag], ...]
    state_provenance: tuple[tuple[AcceptTag, ...], ...]

    def epsilon_closure(self, states: Iterable[int]) -> frozenset[int]:
        """Compute the epsilon-closure of a set of NFA state IDs."""
        closure: set[int] = set(states)
        stack: list[int] = sorted(closure)
        while stack:
            state = stack.pop()
            for nxt in self.epsilon_transitions[state]:
                if nxt not in closure:
                    closure.add(nxt)
                    stack.append(nxt)
        return frozenset(closure)

    def move(self, states: Iterable[int], symbol_class_id: int) -> frozenset[int]:
        """Return all states reachable in one step on `symbol_class_id`."""
        reached: set[int] = set()
        for state in states:
            for cid, targets in self.symbol_transitions[state]:
                if cid == symbol_class_id:
                    reached.update(targets)
                    break
        return frozenset(reached)

    def evaluate(self, text: str) -> frozenset[AcceptTag]:
        """Simulate the tagged epsilon-NFA on a complete input string."""
        current = self.epsilon_closure((self.start_state,))
        for ch in text:
            if not current:
                break
            cid = self.alphabet.classify(ch)
            current = self.epsilon_closure(self.move(current, cid))
        if not current:
            return frozenset()
        tags: set[AcceptTag] = set()
        for state in current:
            tags.update(self.accepting_tags[state])
        return frozenset(tags)

    def accepts(self, text: str) -> bool:
        """Return True iff at least one tag accepts `text`."""
        return bool(self.evaluate(text))

    def transition_count(self) -> int:
        """Total count of epsilon edges plus symbol-target edges."""
        eps_count = sum(len(targets) for targets in self.epsilon_transitions)
        sym_count = sum(
            len(targets)
            for row in self.symbol_transitions
            for _cid, targets in row
        )
        return eps_count + sym_count


def validate_nfa(nfa: TaggedNFA) -> None:
    """Validate structural invariants and canonical ordering of a TaggedNFA."""
    n = nfa.num_states
    if n <= 0:
        raise AutomatonValidationError("TaggedNFA must have at least one state.")
    if not (0 <= nfa.start_state < n):
        raise AutomatonValidationError(
            f"TaggedNFA start_state {nfa.start_state} out of range [0, {n})."
        )
    if (
        len(nfa.epsilon_transitions) != n
        or len(nfa.symbol_transitions) != n
        or len(nfa.accepting_tags) != n
        or len(nfa.state_provenance) != n
    ):
        raise AutomatonValidationError(
            "TaggedNFA per-state tuple lengths do not match num_states."
        )

    num_classes = nfa.alphabet.num_classes
    for state in range(n):
        eps = nfa.epsilon_transitions[state]
        if list(eps) != sorted(set(eps)):
            raise AutomatonValidationError(
                f"TaggedNFA epsilon transitions for state {state} are not strictly sorted and unique."
            )
        for target in eps:
            if not (0 <= target < n):
                raise AutomatonValidationError(
                    f"TaggedNFA epsilon target {target} out of range [0, {n})."
                )

        sym_row = nfa.symbol_transitions[state]
        prev_cid = -1
        for cid, targets in sym_row:
            if not (0 <= cid < num_classes) or cid <= prev_cid:
                raise AutomatonValidationError(
                    f"TaggedNFA symbol class IDs on state {state} are invalid or unsorted."
                )
            prev_cid = cid
            if not targets or list(targets) != sorted(set(targets)):
                raise AutomatonValidationError(
                    f"TaggedNFA symbol targets on state {state}, class {cid} must be non-empty, sorted, and unique."
                )
            for target in targets:
                if not (0 <= target < n):
                    raise AutomatonValidationError(
                        f"TaggedNFA symbol target {target} out of range [0, {n})."
                    )

    # Verify all states are reachable from start_state
    seen: set[int] = {nfa.start_state}
    queue: deque[int] = deque((nfa.start_state,))
    while queue:
        state = queue.popleft()
        for target in nfa.epsilon_transitions[state]:
            if target not in seen:
                seen.add(target)
                queue.append(target)
        for _cid, targets in nfa.symbol_transitions[state]:
            for target in targets:
                if target not in seen:
                    seen.add(target)
                    queue.append(target)
    if len(seen) != n:
        raise AutomatonValidationError(
            f"TaggedNFA contains unreachable states ({len(seen)} reachable of {n})."
        )


class _ThompsonBuilder:
    """Mutable builder producing a canonically renumbered immutable TaggedNFA."""

    def __init__(self, alphabet: CompiledAlphabet) -> None:
        self.alphabet = alphabet
        self.eps: list[set[int]] = []
        self.sym: list[dict[int, set[int]]] = []
        self.tags: list[set[AcceptTag]] = []
        self.provenance: list[set[AcceptTag]] = []
        self._digit_classes = alphabet.classes_for_charset(ASCII_DIGITS)

    def _new_state(self, tag: AcceptTag | None = None) -> int:
        sid = len(self.eps)
        self.eps.append(set())
        self.sym.append({})
        self.tags.append(set())
        self.provenance.append({tag} if tag is not None else set())
        return sid

    def _add_eps(self, src: int, dst: int) -> None:
        self.eps[src].add(dst)

    def _add_sym(self, src: int, class_id: int, dst: int) -> None:
        self.sym[src].setdefault(class_id, set()).add(dst)

    def build_node(self, node: RegexNode, tag: AcceptTag) -> tuple[int, int]:
        if isinstance(node, DigitClassNode):
            start = self._new_state(tag)
            accept = self._new_state(tag)
            for cid in self._digit_classes:
                self._add_sym(start, cid, accept)
            return start, accept

        if isinstance(node, LiteralNode):
            start = self._new_state(tag)
            prev = start
            for ch in node.value:
                nxt = self._new_state(tag)
                cid = self.alphabet.classify(ch)
                self._add_sym(prev, cid, nxt)
                prev = nxt
            return start, prev

        if isinstance(node, ConcatNode):
            first_s, prev_a = self.build_node(node.items[0], tag)
            for item in node.items[1:]:
                cur_s, cur_a = self.build_node(item, tag)
                self._add_eps(prev_a, cur_s)
                prev_a = cur_a
            return first_s, prev_a

        if isinstance(node, AlternationNode):
            start = self._new_state(tag)
            accept = self._new_state(tag)
            for branch in node.branches:
                b_start, b_accept = self.build_node(branch, tag)
                self._add_eps(start, b_start)
                self._add_eps(b_accept, accept)
            return start, accept

        if isinstance(node, RepeatNode):
            parts: list[tuple[int, int]] = []
            for _ in range(node.min_times):
                parts.append(self.build_node(node.child, tag))
            for _ in range(node.max_times - node.min_times):
                opt_s = self._new_state(tag)
                opt_a = self._new_state(tag)
                sub_s, sub_a = self.build_node(node.child, tag)
                self._add_eps(opt_s, sub_s)
                self._add_eps(opt_s, opt_a)
                self._add_eps(sub_a, opt_a)
                parts.append((opt_s, opt_a))
            if not parts:
                raise AutomatonValidationError(
                    "RepeatNode produced zero Thompson fragments."
                )
            start, prev_a = parts[0]
            for seg_s, seg_a in parts[1:]:
                self._add_eps(prev_a, seg_s)
                prev_a = seg_a
            return start, prev_a

        raise AutomatonValidationError(f"Unsupported AST node type: {type(node).__name__}")

    def finalize(self, raw_start: int) -> TaggedNFA:
        """Renumber states via canonical BFS from `raw_start` and freeze into TaggedNFA."""
        old_to_new: dict[int, int] = {raw_start: 0}
        order: list[int] = [raw_start]
        queue: deque[int] = deque((raw_start,))

        while queue:
            u = queue.popleft()
            for v in sorted(self.eps[u]):
                if v not in old_to_new:
                    old_to_new[v] = len(order)
                    order.append(v)
                    queue.append(v)
            for cid in sorted(self.sym[u]):
                for v in sorted(self.sym[u][cid]):
                    if v not in old_to_new:
                        old_to_new[v] = len(order)
                        order.append(v)
                        queue.append(v)

        eps_tuple = tuple(
            tuple(sorted(old_to_new[v] for v in self.eps[old_id]))
            for old_id in order
        )
        sym_tuple = tuple(
            tuple(
                (cid, tuple(sorted(old_to_new[v] for v in self.sym[old_id][cid])))
                for cid in sorted(self.sym[old_id])
            )
            for old_id in order
        )
        tags_tuple = tuple(frozenset(self.tags[old_id]) for old_id in order)
        prov_tuple = tuple(
            tuple(sorted(self.provenance[old_id])) for old_id in order
        )

        nfa = TaggedNFA(
            alphabet=self.alphabet,
            start_state=0,
            num_states=len(order),
            epsilon_transitions=eps_tuple,
            symbol_transitions=sym_tuple,
            accepting_tags=tags_tuple,
            state_provenance=prov_tuple,
        )
        validate_nfa(nfa)
        return nfa


def build_thompson_nfa(
    items: Sequence[tuple[AcceptTag, ParsedExpression]],
    alphabet: CompiledAlphabet | None = None,
) -> TaggedNFA:
    """Construct a combined tagged Thompson epsilon-NFA from parsed expressions."""
    if not items:
        raise ValueError("build_thompson_nfa requires at least one tagged expression.")

    if alphabet is None:
        all_sets: list[frozenset[str]] = [ASCII_DIGITS]
        for _tag, parsed in items:
            all_sets.extend(parsed.referenced_char_sets)
        alphabet = CompiledAlphabet.from_char_sets(all_sets)

    builder = _ThompsonBuilder(alphabet)
    if len(items) == 1:
        tag, parsed = items[0]
        raw_start, raw_accept = builder.build_node(parsed.root, tag)
        builder.tags[raw_accept].add(tag)
        return builder.finalize(raw_start)

    global_start = builder._new_state(tag=None)
    for tag, parsed in items:
        frag_start, frag_accept = builder.build_node(parsed.root, tag)
        builder.tags[frag_accept].add(tag)
        builder._add_eps(global_start, frag_start)
    return builder.finalize(global_start)
