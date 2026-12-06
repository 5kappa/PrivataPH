"""Deterministic bounded Mealy-style redaction controller over the minimized tagged DFA.

Zero dependency on Python's `re` or `regex` modules.
"""

from __future__ import annotations

import time
from typing import Callable

from privataph.automata.compiler import CompiledCatalog
from privataph.automata.export import STAGE_MINIMIZED_DFA
from privataph.automata.nfa import AcceptTag
from privataph.catalog.models import PatternCatalog, satisfies_boundary
from privataph.documents.models import NormalizedDocument
from privataph.engine.context import (
    CompiledContextAutomaton,
    collect_context_evidence,
    compile_context_automaton,
    find_label_occurrences,
)
from privataph.engine.models import (
    AnalysisResult,
    ContextEvidence,
    ControllerAction,
    ControllerState,
    Finding,
    LexicalMatch,
    SanitizedDocument,
    SanitizedUnit,
    TraceEvent,
    TraceView,
)
from privataph.engine.resolver import resolve_finding

DEFAULT_MAX_TRACE_EVENTS = 1_000
DEFAULT_MAX_FINDINGS = 50_000


class EngineCancelledError(RuntimeError):
    """Raised when cooperative cancellation is signaled during engine execution."""


class EngineLimitExceededError(RuntimeError):
    """Raised when an operation exceeds configured finding or time limits."""


class RedactionEngine:
    """Deterministic whole-input recognizer, bounded Mealy controller, and resolver."""

    def __init__(self, compiled_catalog: CompiledCatalog) -> None:
        self.compiled_catalog = compiled_catalog
        self.catalog: PatternCatalog = compiled_catalog.catalog
        self.combined = compiled_catalog.combined
        self.dfa = self.combined.minimized_dfa
        self.context_automaton: CompiledContextAutomaton = compile_context_automaton(
            self.catalog
        )
        self._pattern_policies = {
            pattern.id: (pattern.priority, pattern.boundary_policy, pattern.mask_policy.mask_text)
            for pattern in self.catalog.patterns
        }

    def _sort_tags(self, tags: frozenset[AcceptTag]) -> tuple[AcceptTag, ...]:
        return tuple(
            sorted(
                tags,
                key=lambda tag: (
                    self._pattern_policies[tag.pattern_id][0],
                    tag.pattern_id,
                    tag.variant_id,
                ),
            )
        )

    def _left_boundary_ok(self, policy_pattern_id: str, prev_char: str | None) -> bool:
        boundary_policy = self._pattern_policies[policy_pattern_id][1]
        if prev_char is None:
            return True
        return satisfies_boundary(boundary_policy, prev_char, 1, 1)

    def _any_policy_allows_left(self, prev_char: str | None) -> bool:
        if prev_char is None:
            return True
        for pattern in self.catalog.patterns:
            if satisfies_boundary(pattern.boundary_policy, prev_char, 1, 1):
                return True
        return False

    def _valid_tags_at(
        self,
        raw_tags: frozenset[AcceptTag],
        text: str,
        start: int,
        end: int,
    ) -> frozenset[AcceptTag]:
        if not raw_tags:
            return frozenset()
        valid: list[AcceptTag] = []
        for tag in raw_tags:
            boundary_policy = self._pattern_policies[tag.pattern_id][1]
            if satisfies_boundary(boundary_policy, text, start, end):
                valid.append(tag)
        return frozenset(valid)

    def _scan_unit(
        self,
        unit_id: str,
        text: str,
        *,
        finding_id_start: int = 0,
        doc_events_out: list[TraceEvent] | None = None,
        doc_trace_state: dict[str, int] | None = None,
        max_doc_trace_events: int = DEFAULT_MAX_TRACE_EVENTS,
        max_finding_trace_events: int = DEFAULT_MAX_TRACE_EVENTS,
        record_traces: bool = True,
        cancel_check: Callable[[], bool] | None = None,
        deadline_monotonic: float | None = None,
    ) -> tuple[tuple[LexicalMatch, ...], str, tuple[tuple[str, TraceView], ...]]:
        dfa = self.dfa
        alphabet = dfa.alphabet
        n = len(text)

        ctrl_state = ControllerState.Q0_SCAN
        dfa_state = dfa.start_state
        cand_start = 0
        buf_len = 0
        remembered_len: int | None = None
        remembered_tags: frozenset[AcceptTag] = frozenset()

        pos = 0
        steps = 0
        out_parts: list[str] = []
        matches: list[LexicalMatch] = []
        finding_traces: list[tuple[str, TraceView]] = []

        cand_events: list[TraceEvent] = []
        cand_total_events = 0

        def emit_event(
            *,
            position: int,
            ctrl_before: ControllerState,
            ctrl_after: ControllerState,
            from_state: int,
            to_state: int,
            edge_id: str | None,
            symbol_class_id: int | None,
            symbol_class_label: str,
            buffer_length: int,
            action: ControllerAction,
            accepting_tags: frozenset[AcceptTag] | tuple[AcceptTag, ...] = (),
            finding_id: str | None = None,
            include_in_candidate: bool = False,
        ) -> None:
            nonlocal cand_total_events
            if not record_traces:
                return
            sorted_tag_labels = tuple(
                tag.label
                for tag in sorted(
                    accepting_tags,
                    key=lambda t: (
                        self._pattern_policies[t.pattern_id][0],
                        t.pattern_id,
                        t.variant_id,
                    ),
                )
            )
            if doc_events_out is not None and doc_trace_state is not None:
                step_idx = doc_trace_state["total"]
                doc_trace_state["total"] = step_idx + 1
                if len(doc_events_out) < max_doc_trace_events:
                    doc_events_out.append(
                        TraceEvent(
                            step_index=step_idx,
                            unit_id=unit_id,
                            position=position,
                            controller_state_before=ctrl_before.value,
                            controller_state_after=ctrl_after.value,
                            from_state=from_state,
                            to_state=to_state,
                            edge_id=edge_id,
                            symbol_class_id=symbol_class_id,
                            symbol_class_label=symbol_class_label,
                            buffer_length=buffer_length,
                            action=action.value,
                            accepting_tags=sorted_tag_labels,
                            finding_id=finding_id,
                        )
                    )
            if include_in_candidate:
                cand_step = cand_total_events
                cand_total_events += 1
                if len(cand_events) < max_finding_trace_events:
                    cand_events.append(
                        TraceEvent(
                            step_index=cand_step,
                            unit_id=unit_id,
                            position=position,
                            controller_state_before=ctrl_before.value,
                            controller_state_after=ctrl_after.value,
                            from_state=from_state,
                            to_state=to_state,
                            edge_id=edge_id,
                            symbol_class_id=symbol_class_id,
                            symbol_class_label=symbol_class_label,
                            buffer_length=buffer_length,
                            action=action.value,
                            accepting_tags=sorted_tag_labels,
                            finding_id=finding_id,
                        )
                    )

        def reset_candidate() -> None:
            nonlocal ctrl_state, dfa_state, buf_len, remembered_len, remembered_tags
            nonlocal cand_events, cand_total_events
            ctrl_state = ControllerState.Q0_SCAN
            dfa_state = dfa.start_state
            buf_len = 0
            remembered_len = None
            remembered_tags = frozenset()
            cand_events = []
            cand_total_events = 0

        while pos <= n:
            steps += 1
            if (steps & 0x3FF) == 0:
                if cancel_check is not None and cancel_check():
                    raise EngineCancelledError("Operation cancelled.")
                if deadline_monotonic is not None and time.monotonic() > deadline_monotonic:
                    raise EngineLimitExceededError("Processing time budget exceeded.")

            if pos == n:
                if ctrl_state is ControllerState.Q0_SCAN:
                    break

                # Explicit end-of-input event while buffering a candidate.
                raw_tags = dfa.accepting_tags[dfa_state]
                valid_tags = self._valid_tags_at(
                    raw_tags, text, cand_start, cand_start + buf_len
                )
                if valid_tags:
                    prev_ctrl = ctrl_state
                    ctrl_state = ControllerState.Q2_BUFFERING_ACCEPTED
                    remembered_len = buf_len
                    remembered_tags = valid_tags
                    emit_event(
                        position=pos,
                        ctrl_before=prev_ctrl,
                        ctrl_after=ctrl_state,
                        from_state=dfa_state,
                        to_state=dfa_state,
                        edge_id=None,
                        symbol_class_id=None,
                        symbol_class_label="EOI",
                        buffer_length=buf_len,
                        action=ControllerAction.REMEMBER_ACCEPT,
                        accepting_tags=valid_tags,
                        include_in_candidate=True,
                    )

                if ctrl_state is ControllerState.Q2_BUFFERING_ACCEPTED:
                    assert remembered_len is not None
                    ordered_tags = self._sort_tags(remembered_tags)
                    winner = ordered_tags[0]
                    fid = f"f{finding_id_start + len(matches)}"
                    matches.append(
                        LexicalMatch(
                            unit_id=unit_id,
                            start=cand_start,
                            end=cand_start + remembered_len,
                            accepting_tags=ordered_tags,
                            priority_winner=winner,
                        )
                    )
                    mask = self._pattern_policies[winner.pattern_id][2]
                    out_parts.append(mask)
                    emit_event(
                        position=pos,
                        ctrl_before=ControllerState.Q2_BUFFERING_ACCEPTED,
                        ctrl_after=ControllerState.Q0_SCAN,
                        from_state=dfa_state,
                        to_state=dfa.start_state,
                        edge_id=None,
                        symbol_class_id=None,
                        symbol_class_label="EOI",
                        buffer_length=remembered_len,
                        action=ControllerAction.EMIT_MASK,
                        accepting_tags=ordered_tags,
                        finding_id=fid,
                        include_in_candidate=True,
                    )
                    resume_pos = cand_start + remembered_len
                    if record_traces:
                        finding_traces.append(
                            (
                                fid,
                                TraceView(
                                    machine_id=self.combined.machine_id,
                                    stage=STAGE_MINIMIZED_DFA,
                                    finding_id=fid,
                                    events=tuple(cand_events),
                                    shown_count=len(cand_events),
                                    total_count=cand_total_events,
                                    truncated=cand_total_events > len(cand_events),
                                ),
                            )
                        )
                    reset_candidate()
                    if resume_pos < n:
                        emit_event(
                            position=resume_pos,
                            ctrl_before=ControllerState.Q0_SCAN,
                            ctrl_after=ControllerState.Q0_SCAN,
                            from_state=dfa.start_state,
                            to_state=dfa.start_state,
                            edge_id=None,
                            symbol_class_id=None,
                            symbol_class_label="SUFFIX",
                            buffer_length=0,
                            action=ControllerAction.REPROCESS_SUFFIX,
                        )
                        pos = resume_pos
                        continue
                    break

                # Q1 at EOI: candidate failed -> flush first char and reprocess suffix.
                out_parts.append(text[cand_start])
                emit_event(
                    position=cand_start,
                    ctrl_before=ControllerState.Q1_BUFFERING_NO_ACCEPT,
                    ctrl_after=ControllerState.Q0_SCAN,
                    from_state=dfa_state,
                    to_state=dfa.start_state,
                    edge_id=None,
                    symbol_class_id=None,
                    symbol_class_label="EOI",
                    buffer_length=buf_len,
                    action=ControllerAction.FLUSH_LITERAL,
                    include_in_candidate=True,
                )
                resume_pos = cand_start + 1
                had_suffix = buf_len > 1
                reset_candidate()
                if had_suffix:
                    emit_event(
                        position=resume_pos,
                        ctrl_before=ControllerState.Q0_SCAN,
                        ctrl_after=ControllerState.Q0_SCAN,
                        from_state=dfa.start_state,
                        to_state=dfa.start_state,
                        edge_id=None,
                        symbol_class_id=None,
                        symbol_class_label="SUFFIX",
                        buffer_length=0,
                        action=ControllerAction.REPROCESS_SUFFIX,
                    )
                pos = resume_pos
                if pos == n:
                    break
                continue

            # Regular character at `pos < n`.
            ch = text[pos]
            cid = alphabet.classify(ch)
            sym_label = alphabet.classes[cid].label

            if ctrl_state is ControllerState.Q0_SCAN:
                prev_ch = text[pos - 1] if pos > 0 else None
                if not self._any_policy_allows_left(prev_ch):
                    out_parts.append(ch)
                    emit_event(
                        position=pos,
                        ctrl_before=ControllerState.Q0_SCAN,
                        ctrl_after=ControllerState.Q0_SCAN,
                        from_state=dfa.start_state,
                        to_state=dfa.start_state,
                        edge_id=None,
                        symbol_class_id=cid,
                        symbol_class_label=sym_label,
                        buffer_length=0,
                        action=ControllerAction.FLUSH_LITERAL,
                    )
                    pos += 1
                    continue

                nxt = dfa.step(dfa.start_state, cid)
                if nxt == dfa.dead_state:
                    out_parts.append(ch)
                    emit_event(
                        position=pos,
                        ctrl_before=ControllerState.Q0_SCAN,
                        ctrl_after=ControllerState.Q0_SCAN,
                        from_state=dfa.start_state,
                        to_state=dfa.dead_state,
                        edge_id=f"e_{dfa.start_state}_{dfa.dead_state}",
                        symbol_class_id=cid,
                        symbol_class_label=sym_label,
                        buffer_length=0,
                        action=ControllerAction.FLUSH_LITERAL,
                    )
                    pos += 1
                    continue

                cand_start = pos
                buf_len = 1
                dfa_state = nxt
                ctrl_state = ControllerState.Q1_BUFFERING_NO_ACCEPT
                remembered_len = None
                remembered_tags = frozenset()
                cand_events = []
                cand_total_events = 0
                emit_event(
                    position=pos,
                    ctrl_before=ControllerState.Q0_SCAN,
                    ctrl_after=ControllerState.Q1_BUFFERING_NO_ACCEPT,
                    from_state=dfa.start_state,
                    to_state=nxt,
                    edge_id=f"e_{dfa.start_state}_{nxt}",
                    symbol_class_id=cid,
                    symbol_class_label=sym_label,
                    buffer_length=1,
                    action=ControllerAction.HOLD,
                    accepting_tags=dfa.accepting_tags[nxt],
                    include_in_candidate=True,
                )
                pos += 1
                continue

            # Buffering (Q1 or Q2): first check boundary-validated acceptance before consuming `ch`.
            raw_tags = dfa.accepting_tags[dfa_state]
            valid_tags = self._valid_tags_at(
                raw_tags, text, cand_start, cand_start + buf_len
            )
            if valid_tags:
                prev_ctrl = ctrl_state
                ctrl_state = ControllerState.Q2_BUFFERING_ACCEPTED
                remembered_len = buf_len
                remembered_tags = valid_tags
                emit_event(
                    position=pos,
                    ctrl_before=prev_ctrl,
                    ctrl_after=ctrl_state,
                    from_state=dfa_state,
                    to_state=dfa_state,
                    edge_id=None,
                    symbol_class_id=None,
                    symbol_class_label="NUM_BOUNDARY",
                    buffer_length=buf_len,
                    action=ControllerAction.REMEMBER_ACCEPT,
                    accepting_tags=valid_tags,
                    include_in_candidate=True,
                )

            nxt = dfa.step(dfa_state, cid)
            if nxt != dfa.dead_state:
                prev_state = dfa_state
                dfa_state = nxt
                buf_len += 1
                emit_event(
                    position=pos,
                    ctrl_before=ctrl_state,
                    ctrl_after=ctrl_state,
                    from_state=prev_state,
                    to_state=nxt,
                    edge_id=f"e_{prev_state}_{nxt}",
                    symbol_class_id=cid,
                    symbol_class_label=sym_label,
                    buffer_length=buf_len,
                    action=ControllerAction.HOLD,
                    accepting_tags=dfa.accepting_tags[nxt],
                    include_in_candidate=True,
                )
                pos += 1
                continue

            # Transition hit dead_state -> finalize candidate!
            if ctrl_state is ControllerState.Q2_BUFFERING_ACCEPTED:
                assert remembered_len is not None
                ordered_tags = self._sort_tags(remembered_tags)
                winner = ordered_tags[0]
                fid = f"f{finding_id_start + len(matches)}"
                matches.append(
                    LexicalMatch(
                        unit_id=unit_id,
                        start=cand_start,
                        end=cand_start + remembered_len,
                        accepting_tags=ordered_tags,
                        priority_winner=winner,
                    )
                )
                mask = self._pattern_policies[winner.pattern_id][2]
                out_parts.append(mask)
                emit_event(
                    position=pos,
                    ctrl_before=ControllerState.Q2_BUFFERING_ACCEPTED,
                    ctrl_after=ControllerState.Q0_SCAN,
                    from_state=dfa_state,
                    to_state=dfa.dead_state,
                    edge_id=f"e_{dfa_state}_{dfa.dead_state}",
                    symbol_class_id=cid,
                    symbol_class_label=sym_label,
                    buffer_length=remembered_len,
                    action=ControllerAction.EMIT_MASK,
                    accepting_tags=ordered_tags,
                    finding_id=fid,
                    include_in_candidate=True,
                )
                resume_pos = cand_start + remembered_len
                had_suffix = remembered_len < buf_len
                if record_traces:
                    finding_traces.append(
                        (
                            fid,
                            TraceView(
                                machine_id=self.combined.machine_id,
                                stage=STAGE_MINIMIZED_DFA,
                                finding_id=fid,
                                events=tuple(cand_events),
                                shown_count=len(cand_events),
                                total_count=cand_total_events,
                                truncated=cand_total_events > len(cand_events),
                            ),
                        )
                    )
                reset_candidate()
                if had_suffix:
                    emit_event(
                        position=resume_pos,
                        ctrl_before=ControllerState.Q0_SCAN,
                        ctrl_after=ControllerState.Q0_SCAN,
                        from_state=dfa.start_state,
                        to_state=dfa.start_state,
                        edge_id=None,
                        symbol_class_id=None,
                        symbol_class_label="SUFFIX",
                        buffer_length=0,
                        action=ControllerAction.REPROCESS_SUFFIX,
                    )
                pos = resume_pos
                continue

            # Q1_BUFFERING_NO_ACCEPT -> flush first char and reprocess suffix.
            out_parts.append(text[cand_start])
            emit_event(
                position=cand_start,
                ctrl_before=ControllerState.Q1_BUFFERING_NO_ACCEPT,
                ctrl_after=ControllerState.Q0_SCAN,
                from_state=dfa_state,
                to_state=dfa.dead_state,
                edge_id=f"e_{dfa_state}_{dfa.dead_state}",
                symbol_class_id=cid,
                symbol_class_label=sym_label,
                buffer_length=buf_len,
                action=ControllerAction.FLUSH_LITERAL,
                include_in_candidate=True,
            )
            resume_pos = cand_start + 1
            had_suffix = buf_len > 1
            reset_candidate()
            if had_suffix:
                emit_event(
                    position=resume_pos,
                    ctrl_before=ControllerState.Q0_SCAN,
                    ctrl_after=ControllerState.Q0_SCAN,
                    from_state=dfa.start_state,
                    to_state=dfa.start_state,
                    edge_id=None,
                    symbol_class_id=None,
                    symbol_class_label="SUFFIX",
                    buffer_length=0,
                    action=ControllerAction.REPROCESS_SUFFIX,
                )
            pos = resume_pos

        return tuple(matches), "".join(out_parts), tuple(finding_traces)

    def scan_text(self, text: str) -> tuple[tuple[LexicalMatch, ...], str]:
        """Scan a single logical text string and return matches + redacted text."""
        matches, redacted, _traces = self._scan_unit(
            "u0",
            text,
            record_traces=False,
        )
        return matches, redacted

    def count_actionable_hits(self, text: str) -> int:
        """Rescan exported text line-by-line with the generated DFA controller."""
        total = 0
        for idx, line in enumerate(text.split("\n")):
            matches, _redacted, _traces = self._scan_unit(
                f"rescan_{idx}",
                line,
                record_traces=False,
            )
            total += len(matches)
        return total

    def analyze_document(
        self,
        doc: NormalizedDocument,
        *,
        max_trace_events: int = DEFAULT_MAX_TRACE_EVENTS,
        max_findings: int = DEFAULT_MAX_FINDINGS,
        cancel_check: Callable[[], bool] | None = None,
        deadline_monotonic: float | None = None,
    ) -> AnalysisResult:
        """Scan, collect context, resolve classifications, and sanitize a NormalizedDocument."""
        doc_events: list[TraceEvent] = []
        doc_trace_state = {"total": 0}
        all_findings: list[Finding] = []
        all_finding_traces: list[tuple[str, TraceView]] = []
        sanitized_units: list[SanitizedUnit] = []
        unit_label_cache: dict[str, tuple[str, ...]] = {}

        for unit in doc.units:
            if cancel_check is not None and cancel_check():
                raise EngineCancelledError("Operation cancelled.")
            if deadline_monotonic is not None and time.monotonic() > deadline_monotonic:
                raise EngineLimitExceededError("Processing time budget exceeded.")

            matches, redacted_text, unit_finding_traces = self._scan_unit(
                unit.unit_id,
                unit.text,
                finding_id_start=len(all_findings),
                doc_events_out=doc_events,
                doc_trace_state=doc_trace_state,
                max_doc_trace_events=max_trace_events,
                max_finding_trace_events=max_trace_events,
                record_traces=True,
                cancel_check=cancel_check,
                deadline_monotonic=deadline_monotonic,
            )

            if len(all_findings) + len(matches) > max_findings:
                raise EngineLimitExceededError(
                    f"Document exceeds maximum admitted finding limit ({max_findings:,})."
                )

            if matches:
                inline_occurrences = find_label_occurrences(
                    unit.text, self.context_automaton
                )
                for idx, match in enumerate(matches):
                    fid = f"f{len(all_findings)}"
                    inline_pids, structured_pids, rel_uids = collect_context_evidence(
                        doc,
                        unit,
                        match.start,
                        inline_occurrences,
                        self.context_automaton,
                        unit_label_cache=unit_label_cache,
                    )
                    evidence = ContextEvidence(
                        inline_label_patterns=inline_pids,
                        structured_label_patterns=structured_pids,
                        source_relationship_unit_ids=rel_uids,
                    )
                    all_findings.append(
                        resolve_finding(
                            fid,
                            match,
                            evidence,
                            self.catalog,
                            anchors=unit.anchors,
                        )
                    )
                all_finding_traces.extend(unit_finding_traces)

            sanitized_units.append(
                SanitizedUnit(
                    unit_id=unit.unit_id,
                    kind=unit.kind,
                    redacted_text=redacted_text,
                    table_row_id=unit.table_row_id,
                    table_col_index=unit.table_col_index,
                )
            )

        doc_total = doc_trace_state["total"]
        document_trace = TraceView(
            machine_id=self.combined.machine_id,
            stage=STAGE_MINIMIZED_DFA,
            finding_id=None,
            events=tuple(doc_events),
            shown_count=len(doc_events),
            total_count=doc_total,
            truncated=doc_total > len(doc_events),
        )
        sanitized_doc = SanitizedDocument(
            generation=doc.generation,
            source_format=doc.source_format,
            units=tuple(sanitized_units),
            boundaries=doc.boundaries,
            redaction_count=len(all_findings),
            warning_codes=tuple(dict.fromkeys(w.code for w in doc.warnings)),
            catalog_version=self.catalog.catalog_version,
            catalog_hash=self.catalog.catalog_hash,
            compiler_version=self.compiled_catalog.compiler_version,
        )
        return AnalysisResult(
            generation=doc.generation,
            findings=tuple(all_findings),
            sanitized=sanitized_doc,
            document_trace=document_trace,
            finding_traces=tuple(all_finding_traces),
            catalog_version=self.catalog.catalog_version,
            catalog_hash=self.catalog.catalog_hash,
            compiler_version=self.compiled_catalog.compiler_version,
        )
