"""Deterministic automata compiler orchestrating all PrivataPH formal stages."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

from privataph.automata.alphabet import ASCII_DIGITS, CompiledAlphabet
from privataph.automata.ast_nodes import ParsedExpression
from privataph.automata.dfa import (
    CompletedTaggedDFA,
    TaggedDFA,
    complete_dfa,
    determinize_nfa,
)
from privataph.automata.minimize import MinimizedTaggedDFA, minimize_completed_dfa
from privataph.automata.nfa import AcceptTag, TaggedNFA, build_thompson_nfa
from privataph.catalog.models import PatternCatalog

COMPILER_VERSION = "0.1.0"


@dataclass(frozen=True)
class CompiledPipeline:
    """Complete immutable compiler output for one pattern or combined catalog."""

    machine_id: str
    catalog_version: str
    catalog_hash: str
    compiler_version: str
    pattern_ids: tuple[str, ...]
    variants: tuple[tuple[AcceptTag, ParsedExpression], ...]
    alphabet: CompiledAlphabet
    nfa: TaggedNFA
    dfa: TaggedDFA
    completed_dfa: CompletedTaggedDFA
    minimized_dfa: MinimizedTaggedDFA

    @property
    def max_display_length(self) -> int:
        return max(parsed.max_length for _tag, parsed in self.variants)


@dataclass(frozen=True)
class CompiledCatalog:
    """Compiled educational per-pattern pipelines plus the combined catalog machine."""

    catalog: PatternCatalog
    compiler_version: str
    pattern_pipelines: tuple[tuple[str, CompiledPipeline], ...]
    combined: CompiledPipeline

    def get_pattern_pipeline(self, pattern_id: str) -> CompiledPipeline:
        for pid, pipeline in self.pattern_pipelines:
            if pid == pattern_id:
                return pipeline
        raise KeyError(f"No compiled pipeline for pattern_id={pattern_id!r}")


def compile_expressions(
    machine_id: str,
    items: Sequence[tuple[AcceptTag, ParsedExpression]],
    *,
    catalog_version: str = "synthetic",
    catalog_hash: str = "synthetic",
    pattern_ids: Sequence[str] = (),
) -> CompiledPipeline:
    """Compile a sequence of tagged expressions through all four automata stages."""
    if not items:
        raise ValueError("compile_expressions requires at least one tagged expression.")

    char_sets: list[frozenset[str]] = [ASCII_DIGITS]
    for _tag, parsed in items:
        char_sets.extend(parsed.referenced_char_sets)
    alphabet = CompiledAlphabet.from_char_sets(char_sets)

    nfa = build_thompson_nfa(items, alphabet=alphabet)
    dfa = determinize_nfa(nfa)
    completed_dfa = complete_dfa(dfa)
    minimized_dfa = minimize_completed_dfa(completed_dfa)

    resolved_pattern_ids = (
        tuple(pattern_ids)
        if pattern_ids
        else tuple(dict.fromkeys(tag.pattern_id for tag, _parsed in items))
    )
    return CompiledPipeline(
        machine_id=machine_id,
        catalog_version=catalog_version,
        catalog_hash=catalog_hash,
        compiler_version=COMPILER_VERSION,
        pattern_ids=resolved_pattern_ids,
        variants=tuple(items),
        alphabet=alphabet,
        nfa=nfa,
        dfa=dfa,
        completed_dfa=completed_dfa,
        minimized_dfa=minimized_dfa,
    )


def compile_pattern(catalog: PatternCatalog, pattern_id: str) -> CompiledPipeline:
    """Compile one catalog pattern into its dedicated educational pipeline."""
    pattern = catalog.get_pattern(pattern_id)
    items = tuple(
        (AcceptTag(pattern_id=pattern.id, variant_id=variant.id), variant.parsed)
        for variant in pattern.variants
    )
    return compile_expressions(
        machine_id=f"pattern:{pattern.id}",
        items=items,
        catalog_version=catalog.catalog_version,
        catalog_hash=catalog.catalog_hash,
        pattern_ids=(pattern.id,),
    )


def compile_catalog(catalog: PatternCatalog) -> CompiledCatalog:
    """Compile every individual pattern pipeline and the combined catalog recognizer."""
    pattern_pipelines = tuple(
        (pattern.id, compile_pattern(catalog, pattern.id))
        for pattern in catalog.patterns
    )
    combined_items = tuple(
        (AcceptTag(pattern_id=pattern.id, variant_id=variant.id), variant.parsed)
        for pattern in catalog.patterns
        for variant in pattern.variants
    )
    combined = compile_expressions(
        machine_id="catalog:combined",
        items=combined_items,
        catalog_version=catalog.catalog_version,
        catalog_hash=catalog.catalog_hash,
        pattern_ids=tuple(pattern.id for pattern in catalog.patterns),
    )
    return CompiledCatalog(
        catalog=catalog,
        compiler_version=COMPILER_VERSION,
        pattern_pipelines=pattern_pipelines,
        combined=combined,
    )
