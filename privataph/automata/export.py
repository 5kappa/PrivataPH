"""One-way bounded JSON-serializable projections for educational inspection."""

from __future__ import annotations

from dataclasses import dataclass

from privataph.automata.compiler import CompiledPipeline
from privataph.automata.dfa import CompletedTaggedDFA, TaggedDFA
from privataph.automata.minimize import MinimizedTaggedDFA
from privataph.automata.nfa import AcceptTag, TaggedNFA

DEFAULT_MAX_DIAGRAM_STATES = 150
DEFAULT_MAX_DIAGRAM_EDGES = 450
DEFAULT_MAX_TABLE_ROWS = 500

STAGE_EPSILON_NFA = "epsilon_nfa"
STAGE_DFA = "dfa"
STAGE_COMPLETED_DFA = "completed_dfa"
STAGE_MINIMIZED_DFA = "minimized_dfa"
VALID_STAGES = (
    STAGE_EPSILON_NFA,
    STAGE_DFA,
    STAGE_COMPLETED_DFA,
    STAGE_MINIMIZED_DFA,
)


def _format_tags(tags: frozenset[AcceptTag]) -> tuple[str, ...]:
    return tuple(tag.label for tag in sorted(tags))


def _collect_distinct_tag_sets(
    accepting_tags: tuple[frozenset[AcceptTag], ...],
) -> tuple[tuple[str, ...], ...]:
    distinct = sorted(
        {tuple(tag.label for tag in sorted(tag_set)) for tag_set in accepting_tags if tag_set}
    )
    return tuple(distinct)


@dataclass(frozen=True)
class StageSummary:
    """Compact statistics for one automata compilation stage."""

    stage: str
    state_count: int
    transition_count: int
    accepting_state_count: int
    symbol_class_count: int
    dead_state_id: int | None
    accepting_tag_sets: tuple[tuple[str, ...], ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "stage": self.stage,
            "state_count": self.state_count,
            "transition_count": self.transition_count,
            "accepting_state_count": self.accepting_state_count,
            "symbol_class_count": self.symbol_class_count,
            "dead_state_id": self.dead_state_id,
            "accepting_tag_sets": [list(t) for t in self.accepting_tag_sets],
        }


@dataclass(frozen=True)
class PipelineSummary:
    """High-level summary across all stages of a compiled pipeline."""

    machine_id: str
    catalog_version: str
    catalog_hash: str
    compiler_version: str
    pattern_ids: tuple[str, ...]
    max_display_length: int
    alphabet_classes: tuple[dict[str, object], ...]
    stages: tuple[StageSummary, ...]
    minimization_reduction: dict[str, object]

    def to_dict(self) -> dict[str, object]:
        return {
            "machine_id": self.machine_id,
            "catalog_version": self.catalog_version,
            "catalog_hash": self.catalog_hash,
            "compiler_version": self.compiler_version,
            "pattern_ids": list(self.pattern_ids),
            "max_display_length": self.max_display_length,
            "alphabet_classes": [dict(c) for c in self.alphabet_classes],
            "stages": [stage.to_dict() for stage in self.stages],
            "minimization_reduction": dict(self.minimization_reduction),
        }


@dataclass(frozen=True)
class DiagramNode:
    """Graph node projection for Cytoscape educational rendering."""

    id: str
    state_id: int
    is_start: bool
    is_accepting: bool
    is_dead: bool
    accepting_tags: tuple[str, ...]
    detail_label: str

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "state_id": self.state_id,
            "is_start": self.is_start,
            "is_accepting": self.is_accepting,
            "is_dead": self.is_dead,
            "accepting_tags": list(self.accepting_tags),
            "detail_label": self.detail_label,
        }


@dataclass(frozen=True)
class DiagramEdge:
    """Grouped directed graph edge between two automaton states."""

    id: str
    source: str
    target: str
    labels: tuple[str, ...]
    label: str
    is_epsilon: bool

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "source": self.source,
            "target": self.target,
            "labels": list(self.labels),
            "label": self.label,
            "is_epsilon": self.is_epsilon,
        }


@dataclass(frozen=True)
class TransitionTableRow:
    """Single canonical transition row for bounded tabular display."""

    source_state: int
    symbol_label: str
    target_state: int
    is_epsilon: bool
    target_accepting_tags: tuple[str, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "source_state": self.source_state,
            "symbol_label": self.symbol_label,
            "target_state": self.target_state,
            "is_epsilon": self.is_epsilon,
            "target_accepting_tags": list(self.target_accepting_tags),
        }


@dataclass(frozen=True)
class TransitionTableView:
    """Bounded deterministic transition-table projection with truncation counts."""

    rows: tuple[TransitionTableRow, ...]
    shown_count: int
    total_count: int
    truncated: bool

    def to_dict(self) -> dict[str, object]:
        return {
            "rows": [row.to_dict() for row in self.rows],
            "shown_count": self.shown_count,
            "total_count": self.total_count,
            "truncated": self.truncated,
        }


@dataclass(frozen=True)
class AutomatonView:
    """Bounded, privacy-safe projection of one automaton compilation stage."""

    machine_id: str
    stage: str
    catalog_version: str
    catalog_hash: str
    start_state: int
    dead_state: int | None
    state_count: int
    edge_count: int
    diagram_suppressed: bool
    diagram_truncated: bool
    shown_node_count: int
    total_node_count: int
    shown_edge_count: int
    total_edge_count: int
    nodes: tuple[DiagramNode, ...]
    edges: tuple[DiagramEdge, ...]
    transition_table: TransitionTableView
    summary: StageSummary

    def to_dict(self) -> dict[str, object]:
        return {
            "machine_id": self.machine_id,
            "stage": self.stage,
            "catalog_version": self.catalog_version,
            "catalog_hash": self.catalog_hash,
            "start_state": self.start_state,
            "dead_state": self.dead_state,
            "state_count": self.state_count,
            "edge_count": self.edge_count,
            "diagram_suppressed": self.diagram_suppressed,
            "diagram_truncated": self.diagram_truncated,
            "shown_node_count": self.shown_node_count,
            "total_node_count": self.total_node_count,
            "shown_edge_count": self.shown_edge_count,
            "total_edge_count": self.total_edge_count,
            "nodes": [node.to_dict() for node in self.nodes],
            "edges": [edge.to_dict() for edge in self.edges],
            "transition_table": self.transition_table.to_dict(),
            "summary": self.summary.to_dict(),
        }


def export_stage_summary(
    stage: str,
    machine: TaggedNFA | TaggedDFA | CompletedTaggedDFA | MinimizedTaggedDFA,
) -> StageSummary:
    """Compute a StageSummary for any compiled automaton stage."""
    dead_state_id: int | None = getattr(machine, "dead_state", None)
    accepting_count = sum(1 for tags in machine.accepting_tags if tags)
    return StageSummary(
        stage=stage,
        state_count=machine.num_states,
        transition_count=machine.transition_count(),
        accepting_state_count=accepting_count,
        symbol_class_count=machine.alphabet.num_classes,
        dead_state_id=dead_state_id,
        accepting_tag_sets=_collect_distinct_tag_sets(machine.accepting_tags),
    )


def export_pipeline_summary(pipeline: CompiledPipeline) -> PipelineSummary:
    """Export stage counts, alphabet classes, and minimization reduction summary."""
    stages = (
        export_stage_summary(STAGE_EPSILON_NFA, pipeline.nfa),
        export_stage_summary(STAGE_DFA, pipeline.dfa),
        export_stage_summary(STAGE_COMPLETED_DFA, pipeline.completed_dfa),
        export_stage_summary(STAGE_MINIMIZED_DFA, pipeline.minimized_dfa),
    )
    alphabet_classes = tuple(
        {
            "id": sym_cls.id,
            "label": sym_cls.label,
            "is_other": sym_cls.is_other,
            "char_count": len(sym_cls.chars),
        }
        for sym_cls in pipeline.alphabet.classes
    )
    merged_classes = sum(
        1 for eq in pipeline.minimized_dfa.equivalence_classes if len(eq) > 1
    )
    reduction = {
        "completed_states": pipeline.completed_dfa.num_states,
        "minimized_states": pipeline.minimized_dfa.num_states,
        "states_removed": (
            pipeline.completed_dfa.num_states - pipeline.minimized_dfa.num_states
        ),
        "merged_equivalence_classes": merged_classes,
        "refinement_passes": pipeline.minimized_dfa.refinement_passes,
    }
    return PipelineSummary(
        machine_id=pipeline.machine_id,
        catalog_version=pipeline.catalog_version,
        catalog_hash=pipeline.catalog_hash,
        compiler_version=pipeline.compiler_version,
        pattern_ids=pipeline.pattern_ids,
        max_display_length=pipeline.max_display_length,
        alphabet_classes=alphabet_classes,
        stages=stages,
        minimization_reduction=reduction,
    )


def _extract_graph_and_rows(
    pipeline: CompiledPipeline,
    stage: str,
) -> tuple[
    StageSummary,
    int,
    int | None,
    list[DiagramNode],
    list[DiagramEdge],
    list[TransitionTableRow],
]:
    if stage == STAGE_EPSILON_NFA:
        machine = pipeline.nfa
        summary = export_stage_summary(stage, machine)
        nodes = [
            DiagramNode(
                id=f"s{s}",
                state_id=s,
                is_start=(s == machine.start_state),
                is_accepting=bool(machine.accepting_tags[s]),
                is_dead=False,
                accepting_tags=_format_tags(machine.accepting_tags[s]),
                detail_label=",".join(t.label for t in machine.state_provenance[s]),
            )
            for s in range(machine.num_states)
        ]
        grouped: dict[tuple[int, int], list[str]] = {}
        rows: list[TransitionTableRow] = []
        for s in range(machine.num_states):
            for t in machine.epsilon_transitions[s]:
                grouped.setdefault((s, t), []).append("ε")
                rows.append(
                    TransitionTableRow(
                        source_state=s,
                        symbol_label="ε",
                        target_state=t,
                        is_epsilon=True,
                        target_accepting_tags=_format_tags(machine.accepting_tags[t]),
                    )
                )
            for cid, targets in machine.symbol_transitions[s]:
                sym_label = machine.alphabet.classes[cid].label
                for t in targets:
                    grouped.setdefault((s, t), []).append(sym_label)
                    rows.append(
                        TransitionTableRow(
                            source_state=s,
                            symbol_label=sym_label,
                            target_state=t,
                            is_epsilon=False,
                            target_accepting_tags=_format_tags(
                                machine.accepting_tags[t]
                            ),
                        )
                    )
        edges = [
            DiagramEdge(
                id=f"e_{src}_{dst}",
                source=f"s{src}",
                target=f"s{dst}",
                labels=tuple(labels),
                label=", ".join(labels),
                is_epsilon=("ε" in labels and len(labels) == 1),
            )
            for (src, dst), labels in sorted(grouped.items())
        ]
        return summary, machine.start_state, None, nodes, edges, rows

    if stage == STAGE_DFA:
        dfa = pipeline.dfa
        summary = export_stage_summary(stage, dfa)
        nodes = [
            DiagramNode(
                id=f"s{s}",
                state_id=s,
                is_start=(s == dfa.start_state),
                is_accepting=bool(dfa.accepting_tags[s]),
                is_dead=False,
                accepting_tags=_format_tags(dfa.accepting_tags[s]),
                detail_label="nfa=" + ",".join(str(q) for q in dfa.nfa_subsets[s]),
            )
            for s in range(dfa.num_states)
        ]
        grouped = {}
        rows = []
        for s in range(dfa.num_states):
            for cid, t in dfa.transitions[s]:
                sym_label = dfa.alphabet.classes[cid].label
                grouped.setdefault((s, t), []).append(sym_label)
                rows.append(
                    TransitionTableRow(
                        source_state=s,
                        symbol_label=sym_label,
                        target_state=t,
                        is_epsilon=False,
                        target_accepting_tags=_format_tags(dfa.accepting_tags[t]),
                    )
                )
        edges = [
            DiagramEdge(
                id=f"e_{src}_{dst}",
                source=f"s{src}",
                target=f"s{dst}",
                labels=tuple(labels),
                label=", ".join(labels),
                is_epsilon=False,
            )
            for (src, dst), labels in sorted(grouped.items())
        ]
        return summary, dfa.start_state, None, nodes, edges, rows

    if stage == STAGE_COMPLETED_DFA:
        comp = pipeline.completed_dfa
        summary = export_stage_summary(stage, comp)
        nodes = [
            DiagramNode(
                id=f"s{s}",
                state_id=s,
                is_start=(s == comp.start_state),
                is_accepting=bool(comp.accepting_tags[s]),
                is_dead=(s == comp.dead_state),
                accepting_tags=_format_tags(comp.accepting_tags[s]),
                detail_label=(
                    "DEAD"
                    if s == comp.dead_state
                    else "nfa=" + ",".join(str(q) for q in comp.nfa_subsets[s])
                ),
            )
            for s in range(comp.num_states)
        ]
        grouped = {}
        rows = []
        for s in range(comp.num_states):
            for cid, t in enumerate(comp.transitions[s]):
                sym_label = comp.alphabet.classes[cid].label
                grouped.setdefault((s, t), []).append(sym_label)
                rows.append(
                    TransitionTableRow(
                        source_state=s,
                        symbol_label=sym_label,
                        target_state=t,
                        is_epsilon=False,
                        target_accepting_tags=_format_tags(comp.accepting_tags[t]),
                    )
                )
        edges = [
            DiagramEdge(
                id=f"e_{src}_{dst}",
                source=f"s{src}",
                target=f"s{dst}",
                labels=tuple(labels),
                label=", ".join(labels),
                is_epsilon=False,
            )
            for (src, dst), labels in sorted(grouped.items())
        ]
        return summary, comp.start_state, comp.dead_state, nodes, edges, rows

    if stage == STAGE_MINIMIZED_DFA:
        mini = pipeline.minimized_dfa
        summary = export_stage_summary(stage, mini)
        nodes = [
            DiagramNode(
                id=f"s{s}",
                state_id=s,
                is_start=(s == mini.start_state),
                is_accepting=bool(mini.accepting_tags[s]),
                is_dead=(s == mini.dead_state),
                accepting_tags=_format_tags(mini.accepting_tags[s]),
                detail_label=(
                    "DEAD"
                    if s == mini.dead_state
                    else "eq=" + ",".join(str(q) for q in mini.equivalence_classes[s])
                ),
            )
            for s in range(mini.num_states)
        ]
        grouped = {}
        rows = []
        for s in range(mini.num_states):
            for cid, t in enumerate(mini.transitions[s]):
                sym_label = mini.alphabet.classes[cid].label
                grouped.setdefault((s, t), []).append(sym_label)
                rows.append(
                    TransitionTableRow(
                        source_state=s,
                        symbol_label=sym_label,
                        target_state=t,
                        is_epsilon=False,
                        target_accepting_tags=_format_tags(mini.accepting_tags[t]),
                    )
                )
        edges = [
            DiagramEdge(
                id=f"e_{src}_{dst}",
                source=f"s{src}",
                target=f"s{dst}",
                labels=tuple(labels),
                label=", ".join(labels),
                is_epsilon=False,
            )
            for (src, dst), labels in sorted(grouped.items())
        ]
        return summary, mini.start_state, mini.dead_state, nodes, edges, rows

    raise ValueError(
        f"Unknown automaton stage {stage!r}. Expected one of {VALID_STAGES}."
    )


def export_automaton_view(
    pipeline: CompiledPipeline,
    stage: str,
    *,
    max_diagram_states: int = DEFAULT_MAX_DIAGRAM_STATES,
    max_diagram_edges: int = DEFAULT_MAX_DIAGRAM_EDGES,
    max_table_rows: int = DEFAULT_MAX_TABLE_ROWS,
) -> AutomatonView:
    """Export a bounded educational view of one compilation stage."""
    summary, start_state, dead_state, nodes, edges, rows = _extract_graph_and_rows(
        pipeline, stage
    )

    total_nodes = len(nodes)
    total_edges = len(edges)
    diagram_suppressed = (
        total_nodes > max_diagram_states or total_edges > max_diagram_edges
    )

    if diagram_suppressed:
        exported_nodes: tuple[DiagramNode, ...] = ()
        exported_edges: tuple[DiagramEdge, ...] = ()
    else:
        exported_nodes = tuple(nodes)
        exported_edges = tuple(edges)

    total_rows = len(rows)
    table_truncated = total_rows > max_table_rows
    exported_rows = tuple(rows[:max_table_rows])
    table_view = TransitionTableView(
        rows=exported_rows,
        shown_count=len(exported_rows),
        total_count=total_rows,
        truncated=table_truncated,
    )

    return AutomatonView(
        machine_id=pipeline.machine_id,
        stage=stage,
        catalog_version=pipeline.catalog_version,
        catalog_hash=pipeline.catalog_hash,
        start_state=start_state,
        dead_state=dead_state,
        state_count=total_nodes,
        edge_count=total_edges,
        diagram_suppressed=diagram_suppressed,
        diagram_truncated=diagram_suppressed,
        shown_node_count=len(exported_nodes),
        total_node_count=total_nodes,
        shown_edge_count=len(exported_edges),
        total_edge_count=total_edges,
        nodes=exported_nodes,
        edges=exported_edges,
        transition_table=table_view,
        summary=summary,
    )
