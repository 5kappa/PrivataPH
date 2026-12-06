"""Exact formal equivalence, minimality, tag-preservation, and determinism tests."""

from __future__ import annotations

from dataclasses import replace

from privataph.automata import (
    AcceptTag,
    check_dfa_equivalence,
    check_nfa_dfa_equivalence,
    compile_catalog,
    compile_expressions,
    parse_expression,
)
from privataph.catalog import load_catalog


def test_exact_equivalence_for_all_individual_patterns_and_combined_catalog() -> None:
    catalog = load_catalog()
    compiled = compile_catalog(catalog)

    pipelines = [pipeline for _pid, pipeline in compiled.pattern_pipelines]
    pipelines.append(compiled.combined)

    for pipeline in pipelines:
        nfa_vs_dfa = check_nfa_dfa_equivalence(pipeline.nfa, pipeline.dfa)
        assert nfa_vs_dfa.equivalent is True, (
            f"{pipeline.machine_id} NFA vs DFA failed: {nfa_vs_dfa.counterexample}"
        )
        assert nfa_vs_dfa.visited_pairs > 0

        nfa_vs_completed = check_nfa_dfa_equivalence(
            pipeline.nfa, pipeline.completed_dfa
        )
        assert nfa_vs_completed.equivalent is True, (
            f"{pipeline.machine_id} NFA vs Completed DFA failed: {nfa_vs_completed.counterexample}"
        )

        completed_vs_min = check_dfa_equivalence(
            pipeline.completed_dfa, pipeline.minimized_dfa
        )
        assert completed_vs_min.equivalent is True, (
            f"{pipeline.machine_id} Completed vs Minimized DFA failed: {completed_vs_min.counterexample}"
        )
        assert pipeline.minimized_dfa.num_states <= pipeline.completed_dfa.num_states


def test_minimization_preserves_distinct_tags_on_identical_shapes() -> None:
    """Identical shapes with distinct pattern/variant tags must not merge accepting tags."""
    expr_a = parse_expression("D{4}")
    expr_b = parse_expression("D{4}")
    expr_c = parse_expression('D{2}"-"D{2}')

    p_same_shape = compile_expressions(
        "synthetic:overlap",
        [
            (AcceptTag("FAM_A", "var_1"), expr_a),
            (AcceptTag("FAM_B", "var_1"), expr_b),
            (AcceptTag("FAM_A", "var_2"), expr_c),
        ],
    )
    assert check_nfa_dfa_equivalence(p_same_shape.nfa, p_same_shape.dfa).equivalent
    assert check_dfa_equivalence(
        p_same_shape.completed_dfa, p_same_shape.minimized_dfa
    ).equivalent

    assert p_same_shape.minimized_dfa.evaluate("1234") == frozenset(
        {AcceptTag("FAM_A", "var_1"), AcceptTag("FAM_B", "var_1")}
    )
    assert p_same_shape.minimized_dfa.evaluate("12-34") == frozenset(
        {AcceptTag("FAM_A", "var_2")}
    )

    # Now test two states with identical shape but different accepting tags:
    # "0"D{2} (TAG_A) vs "1"D{2} (TAG_B) — their states after "0" vs "1" have identical
    # future suffixes D{2} leading to different tag sets, so they MUST NOT merge!
    p_distinct_prefix_tags = compile_expressions(
        "synthetic:distinct_tags",
        [
            (AcceptTag("FAM_A", "v1"), parse_expression('"0"D{2}')),
            (AcceptTag("FAM_B", "v1"), parse_expression('"1"D{2}')),
        ],
    )
    assert check_dfa_equivalence(
        p_distinct_prefix_tags.completed_dfa,
        p_distinct_prefix_tags.minimized_dfa,
    ).equivalent
    assert p_distinct_prefix_tags.minimized_dfa.evaluate("012") == frozenset(
        {AcceptTag("FAM_A", "v1")}
    )
    assert p_distinct_prefix_tags.minimized_dfa.evaluate("112") == frozenset(
        {AcceptTag("FAM_B", "v1")}
    )
    # States reached after '0' and '1' must remain separate in minimized DFA
    cid_0 = p_distinct_prefix_tags.alphabet.classify("0")
    cid_1 = p_distinct_prefix_tags.alphabet.classify("1")
    s_after_0 = p_distinct_prefix_tags.minimized_dfa.step(0, cid_0)
    s_after_1 = p_distinct_prefix_tags.minimized_dfa.step(0, cid_1)
    assert s_after_0 != s_after_1


def test_minimization_merges_equivalent_states_when_tags_match() -> None:
    """Equivalent states with identical accepting tags and transitions merge cleanly."""
    pipeline = compile_expressions(
        "synthetic:mergeable",
        [
            (AcceptTag("SYN", "a"), parse_expression('"0"D{3}')),
            (AcceptTag("SYN", "a"), parse_expression('"1"D{3}')),
        ],
    )
    assert pipeline.minimized_dfa.num_states < pipeline.completed_dfa.num_states
    assert check_dfa_equivalence(
        pipeline.completed_dfa, pipeline.minimized_dfa
    ).equivalent
    # Both '0' and '1' branches must merge into a single minimized state
    cid_0 = pipeline.alphabet.classify("0")
    cid_1 = pipeline.alphabet.classify("1")
    assert pipeline.minimized_dfa.step(0, cid_0) == pipeline.minimized_dfa.step(0, cid_1)


def test_equivalence_checker_produces_shortest_counterexample_on_mismatch() -> None:
    pipeline = compile_expressions(
        "synthetic:counterexample",
        [(AcceptTag("SYN", "v1"), parse_expression('"09"D{2}'))],
    )
    # Corrupt one accepting state on a copy of completed_dfa
    corrupted_tags = list(pipeline.completed_dfa.accepting_tags)
    for idx, tags in enumerate(corrupted_tags):
        if tags:
            corrupted_tags[idx] = frozenset()
            break
    corrupted_dfa = replace(
        pipeline.completed_dfa,
        accepting_tags=tuple(corrupted_tags),
    )

    nfa_res = check_nfa_dfa_equivalence(pipeline.nfa, corrupted_dfa)
    assert nfa_res.equivalent is False
    assert nfa_res.counterexample is not None
    witness = nfa_res.counterexample.representative_string
    assert len(witness) == 4
    assert pipeline.nfa.evaluate(witness) != corrupted_dfa.evaluate(witness)

    dfa_res = check_dfa_equivalence(corrupted_dfa, pipeline.minimized_dfa)
    assert dfa_res.equivalent is False
    assert dfa_res.counterexample is not None
    dfa_witness = dfa_res.counterexample.representative_string
    assert corrupted_dfa.evaluate(dfa_witness) != pipeline.minimized_dfa.evaluate(
        dfa_witness
    )


def test_compilation_is_strictly_deterministic() -> None:
    catalog_a = load_catalog()
    catalog_b = load_catalog()
    assert catalog_a.catalog_hash == catalog_b.catalog_hash

    comp_a = compile_catalog(catalog_a)
    comp_b = compile_catalog(catalog_b)
    assert comp_a.combined == comp_b.combined
    assert comp_a.pattern_pipelines == comp_b.pattern_pipelines
