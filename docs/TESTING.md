# PrivataPH Testing Strategy

- **Updated:** 2026-12-06
- **Status:** Phases 1–5 verified on Windows 11 x64 (`.\.venv\Scripts\pytest.exe -v`, `.\.venv\Scripts\python.exe -m privataph --self-test`, `uvx --from uv==0.13.9 uv lock --check`); Phase 6 (measured hardware admission/memory limits & offline demonstration rehearsal) remains pending.

The [PRD](PRD.md) owns requirements, the [catalog](PATTERN_CATALOG.md) owns
identifier policies, and the [architecture](ARCHITECTURE.md) owns contracts.
This document owns how evidence will be collected. Verified test and launch
commands in the locked `.venv` are: `.\.venv\Scripts\pytest.exe -v`,
`.\.venv\Scripts\python.exe -m privataph --self-test`, and
`uvx --from uv==0.13.9 uv lock --check`.

## Requirement coverage

| Requirements | Verification | Expected evidence |
| --- | --- | --- |
| REQ-001 | Exact tagged NFA/DFA and completed/minimized-DFA equivalence; parser and stage validation; repeatability. | Passing reachable-product checks, deterministic stage/view records, synthetic counterexamples on failure. |
| REQ-002 | Selected-pattern pipeline and capped-view checks; manual demonstration readability checks. | Actual machine IDs, stable views, disclosed truncation, readable graph and trace. |
| REQ-003, REQ-004 | Independent reference redactor, catalog examples, context and overlap regressions. | Exact spans, masks, full tag sets, and policy-supported classifications. |
| REQ-005, REQ-006 | Synthetic adapter-contract fixtures with independently specified expected text, boundaries, anchors, and warnings. | Supported extraction matches expectations; relevant unsupported content blocks export. |
| REQ-007, REQ-009 | Application-service tests with fake adapters/exporters; representative demonstration flows. | Review and acknowledgement gates, stale-result rejection, source/destination preservation on failure. |
| REQ-008 | Exact TXT comparison; reopened PDF comparison and rescan; sanitized-only exporter boundary. | Correct text sequence and masks, no actionable matches after export, no source-container reuse. |
| REQ-010 | Direct lifecycle/log/storage checks and offline smoke run. | No prohibited content persistence or document-processing network dependency. |
| REQ-011 | Boundary fixtures and measured limits; cancellation and view-cap checks. | Rejection above admitted limits, complete review or visible rejection, honest cooperative cancellation. |
| REQ-012 | Rehearsal on the prepared Windows 11 x64 demonstration machine. | Launch with documented Python/dependency setup and installed Evergreen WebView2; recorded environment and successful offline document workflows. |
| REQ-013 | UI/copy review against PRD limitations and warning cases. | Uncertainty and limitations remain visible, with no unsupported certification claims. |

## Formal and behavioral obligations

- Compare each pattern's tagged ε-NFA and determinized DFA exactly for language and complete accepting-tag equivalence over their reachable finite state spaces.
- Compare the original and minimized tagged DFAs exactly for language and observable-tag equivalence.
- Compare the bounded whole-input controller against a deliberately simple reference redactor over compact synthetic cases; incremental chunk-partition equivalence is deferred with the chunked-input API.
- Test accepted, rejected, overlapping, boundary, separator, and end-of-input cases for every catalog pattern.
- For the same accepted span, test absent, approved, conflicting, and format-incompatible labels. Masking and the complete lexical tag set must remain unchanged; only supported classification evidence and the reported classification may differ.
- Test document adapters with a compact synthetic fixture corpus covering the explicitly supported contract and representative unsupported structures, verifying that omissions cause warnings.
- Reopen representative generated PDFs, compare their extractable logical text with the expected sanitized content, and rescan that text. Enforce the absence of copied source metadata, annotations, attachments, and other source structures primarily through the exporter boundary, which accepts only a `SanitizedDocument`, rather than through exhaustive inspection of every PDF object class.
- Test the export, ephemeral-lifecycle, and no-network privacy invariants directly; keep full application end-to-end workflows few and representative.

### Exact checks and independent references

For NFA/DFA equivalence, traverse reachable pairs of epsilon-closed NFA-state
sets and DFA states, comparing complete tags and symbol transitions. For
completed/minimized-DFA equivalence, traverse the reachable product and compare
observable signatures. Report a shortest synthetic counterexample when practical.
Property samples supplement these exact checks; they do not prove equivalence.

Keep the deliberately simple two-pass reference independent of the production
buffered controller. Do not reuse production scanning helpers to calculate
expected findings. Test compilation repeatability, invalid catalog rejection,
ASCII versus Unicode lookalikes, structural boundaries, suffix reprocessing,
end-of-input, and identical shapes with distinct variant tags.

## Tools and synthetic fixtures

Use pytest for exact equivalence, unit, adapter-contract, and export tests. Use Hypothesis only for selected controller properties against the independent two-pass reference. Start with `max_examples=100`, `derandomize=True`, `database=None`, and `deadline=None`; the locked Python/Hypothesis versions and test revision define reproducibility. Preserve useful minimized synthetic failures as explicit regression fixtures. [Hypothesis settings](https://hypothesis.readthedocs.io/en/latest/reference/api.html#settings)

Keep a checked-in synthetic corpus covering every catalog variant and the documented rejection, overlap, boundary, label, and end-of-input cases. Add equivalent simple TXT/PDF/DOCX content, formatting-split DOCX paragraphs, ordinary table labels, PDF wraps/page boundaries, representative unsupported containers, Unicode, and export failures. Store manually specified expected normalized text and findings alongside fixtures; expectations must not be regenerated by the extractor being tested. Byte-identical source fixtures and the dependency lock identify each run. No real identifiers or participant documents belong in the test corpus.

Include a non-BMP character before an identifier to test Python code-point spans
against JavaScript UTF-16 indexes. Test font coverage failures, exact TXT trailing
line handling, PDF whitespace-only comparison, markup escaping, source-path
rejection, existing destinations, and late generation results. Keep the core
testable without importing document libraries or launching a window.

## Adapter and export evidence

Test normalized units, hard breaks, justified soft joins, precision labels, and
the adjacent DOCX label-cell relationship separately from recognition. Include
PDF wraps and page breaks, DOCX formatting-split paragraphs and ordinary tables,
and representative rejected or unexamined structures.

Phase 4 verified the PDF adapter contract and geometry thresholds (`PdfGeometryConfig`
in `privataph/documents/pdf_adapter.py`) against checked-in synthetic fixtures in
`tests/fixtures/phase2_probes/` and `tests/fixtures/phase4_pdf/` (`tests/test_phase4_pdf_pipeline.py`):
- Extraction tolerances: `x_tolerance_pt = 3.0`, `y_tolerance_pt = 3.0`.
- Visual-wrap continuity: `max_font_height_diff_ratio = 0.15`, `min_wrap_vertical_gap_ratio = -0.25`, `max_wrap_vertical_gap_ratio = 0.65`, `max_wrap_line_step_ratio = 1.65`, `max_left_margin_delta_pt = 6.0`, `max_first_line_indent_pt = 36.0`, `min_prose_span_page_ratio = 0.55`, `min_wrap_line_fill_ratio = 0.65`, `wrap_overflow_tolerance_pt = 14.0`.
- Multi-column rejection: `multi_col_min_gutter_pt = 36.0`, `multi_col_min_gutter_font_ratio = 3.0`, `multi_col_min_side_width_pt = 40.0`, `multi_col_min_aligned_rows = 2`.

Phase 5 verified the DOCX adapter, coverage gate, and sanitized DOCX exporter
contracts (`privataph/documents/docx_adapter.py`, `privataph/exporters/docx_exporter.py`)
against checked-in synthetic fixtures in `tests/fixtures/phase2_probes/` and
`tests/fixtures/phase5_docx/` (`tests/test_phase5_docx_pipeline.py`):
- Bounded ZIP preflight and streaming expansion checks (`max_docx_zip_members = 500`,
  `max_docx_expanded_bytes = 25 MiB` provisional bounds), OLE2/ZIP encryption and
  macro/legacy-`.doc` rejections, and entity-safe `lxml` (`resolve_entities=False`,
  `no_network=True`, `huge_tree=False`) coverage warnings (`BLOCKING` for headers,
  footers, footnotes, endnotes, comments, nested tables, textboxes, tracked changes,
  OLE embeddings, form fields, and content controls; `ACKNOWLEDGEABLE` for embedded
  images alongside extracted text).
- Split `<w:r>` run reconstruction (`SoftJoin(offset, "xml_run_merge")`), `<w:br/>`
  hard `LINE_BREAK` boundaries, `ADJACENT_TABLE_LABEL` context resolution on ordinary
  tables, raw-XML zero-leak inspection across every exported `.docx` ZIP member, and
  roundtrip PrivataPH re-scan parity (`findings == ()`).

Provisional admission limits (`ApplicationLimits.is_measured = False`) remain in
development bounds until Phase 6 hardware benchmarks record measured capacities.

Apply the exact export comparison contract in
[ARCHITECTURE.md](ARCHITECTURE.md#export). PDF whitespace-insensitive equality
checks content sequence only; separately inspect readable layout and pagination.
Use the sanitized-only exporter boundary to prevent copied source structures;
exhaustive enumeration of every possible PDF object is outside the initial scope.

## Measurement record

Before selecting numeric admission limits, ask which limits keep the supported
profile responsive within the evaluator machine's memory budget. Record OS,
CPU/RAM, Python and tool versions, source revision, lock revision, fixture identity,
source/expanded sizes, elapsed time, and peak resident memory. Change one meaningful
variable at a time and test at and just beyond each limit. Document producers,
compression ratios, and extraction complexity can confound conclusions. Report
inconclusive outcomes rather than turning an assumption into a supported limit.

## Demonstration smoke checklist

- Prepare the Windows 11 x64 machine with Python, locked dependencies, and Evergreen WebView2; verify setup and launch instructions and record actual versions.
- Launch from that environment and run the document workflow offline. Prerequisite installation may require network access before the demonstration.
- Exercise the direct-HTML bridge, representative graph, trace playback, and profile cleanup.
- Complete review and TXT/PDF export for each supported final input format.
- Reject unsupported input and demonstrate blocking/acknowledgeable warning behavior.
- Exercise cancellation, handled failure, and document replacement; discard stale results.
- Verify source immutability, destination safety, verified publication, and cleanup.
- Check offline operation and no prohibited document-derived storage or diagnostics.

Only a few representative workflows run end to end. Do not add a dedicated
network-test harness, exhaustive lifecycle permutations, or chunk-partition tests
for the initial prototype. Preserve the safeguards while keeping their evidence
proportionate to [Decisions 018–023](DECISIONS.md#decision-018-lean-layered-verification-architecture),
with delivery requirements superseded by
[Decision 026](DECISIONS.md#decision-026-demonstration-first-delivery).
Portable packaging, runtime bundling, and a clean-machine launch without Python
are optional future distribution checks, not demonstration acceptance criteria.

## Execution and demonstration status

Phases 1–5 unit, equivalence, property, UI/bridge, TXT, PDF, and DOCX suites pass
on Windows 11 x64 (`tests/test_phase1_ui_feasibility.py` through
`tests/test_phase5_docx_pipeline.py`). Phase 6 (measured hardware admission/memory
benchmarks and offline demonstration rehearsal) remains pending. Its execution order
is in [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md). Store safe results with the
change or demonstration evidence, including configuration and limits. A candidate pin
table, a strategy document, or a successful development launch alone is not a
passing lock, a supported document profile, or a rehearsed working demonstration.
