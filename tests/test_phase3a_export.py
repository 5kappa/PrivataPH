"""Tests for bounded educational stage/pipeline export and truncation metadata."""

from __future__ import annotations

import json

from privataph.automata import (
    DEFAULT_MAX_DIAGRAM_EDGES,
    DEFAULT_MAX_DIAGRAM_STATES,
    DEFAULT_MAX_TABLE_ROWS,
    STAGE_COMPLETED_DFA,
    STAGE_DFA,
    STAGE_EPSILON_NFA,
    STAGE_MINIMIZED_DFA,
    VALID_STAGES,
    compile_catalog,
    export_automaton_view,
    export_pipeline_summary,
)
from privataph.catalog import load_catalog


def test_export_pipeline_summary_and_views_are_json_serializable_and_deterministic() -> None:
    catalog = load_catalog()
    compiled = compile_catalog(catalog)

    for _pid, pipeline in compiled.pattern_pipelines:
        summary = export_pipeline_summary(pipeline)
        payload = summary.to_dict()
        serialized_a = json.dumps(payload, sort_keys=True)
        serialized_b = json.dumps(export_pipeline_summary(pipeline).to_dict(), sort_keys=True)
        assert serialized_a == serialized_b
        assert payload["catalog_version"] == "1.0.1"
        assert payload["catalog_hash"] == catalog.catalog_hash
        assert [s["stage"] for s in payload["stages"]] == list(VALID_STAGES)

        for stage in VALID_STAGES:
            view = export_automaton_view(pipeline, stage)
            view_dict = view.to_dict()
            json.dumps(view_dict)
            assert view_dict["machine_id"] == pipeline.machine_id
            assert view_dict["stage"] == stage
            assert view_dict["shown_node_count"] <= DEFAULT_MAX_DIAGRAM_STATES
            assert view_dict["shown_edge_count"] <= DEFAULT_MAX_DIAGRAM_EDGES
            assert (
                view_dict["transition_table"]["shown_count"]
                <= DEFAULT_MAX_TABLE_ROWS
            )


def test_export_respects_view_caps_and_discloses_truncation() -> None:
    catalog = load_catalog()
    compiled = compile_catalog(catalog)
    combined = compiled.combined

    # Force suppression on diagram and truncation on transition table with tight caps
    view = export_automaton_view(
        combined,
        STAGE_MINIMIZED_DFA,
        max_diagram_states=5,
        max_diagram_edges=10,
        max_table_rows=12,
    )
    assert view.diagram_suppressed is True
    assert view.diagram_truncated is True
    assert view.nodes == ()
    assert view.edges == ()
    assert view.shown_node_count == 0
    assert view.total_node_count == combined.minimized_dfa.num_states
    assert view.shown_edge_count == 0
    assert view.total_edge_count > 10
    assert view.transition_table.truncated is True
    assert view.transition_table.shown_count == 12
    assert view.transition_table.total_count == combined.minimized_dfa.transition_count()


def test_combined_summary_reports_exact_stage_counts() -> None:
    catalog = load_catalog()
    compiled = compile_catalog(catalog)
    summary = export_pipeline_summary(compiled.combined)
    by_stage = {s.stage: s for s in summary.stages}

    assert by_stage[STAGE_EPSILON_NFA].state_count == compiled.combined.nfa.num_states
    assert by_stage[STAGE_DFA].state_count == compiled.combined.dfa.num_states
    assert (
        by_stage[STAGE_COMPLETED_DFA].state_count
        == compiled.combined.completed_dfa.num_states
    )
    assert (
        by_stage[STAGE_MINIMIZED_DFA].state_count
        == compiled.combined.minimized_dfa.num_states
    )
    assert (
        by_stage[STAGE_COMPLETED_DFA].dead_state_id
        == compiled.combined.completed_dfa.dead_state
    )
    assert (
        by_stage[STAGE_MINIMIZED_DFA].dead_state_id
        == compiled.combined.minimized_dfa.dead_state
    )
