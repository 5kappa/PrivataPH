# PrivataPH Testing Strategy

- **Updated:** 2026-12-07
- **Status:** Phases 1–6 and follow-up fixes verified on Windows 11 x64; latest full suite: `312 passed, 4 skipped`, including automated desktop/WebView2 checks and the cleanup-failure follow-up below. The four opt-in real-Word preview checks separately passed outside the sandbox during [slice 4](#pdf-highlighting-slice-4-integration-and-regression--2026-12-07). Phase-specific test counts and lock checks below retain their original environment and timing records.

The [PRD](PRD.md) owns requirements, the [catalog](PATTERN_CATALOG.md) owns
identifier policies, and the [architecture](ARCHITECTURE.md) owns contracts.
This document owns how evidence is collected. Verified test and launch
commands in the locked `.venv` are: `.\.venv\Scripts\python.exe -m privataph`,
`.\.venv\Scripts\pytest.exe -v`, `.\.venv\Scripts\python.exe -m privataph --self-test`,
`.\.venv\Scripts\python.exe spikes/benchmark_phase6_limits.py`, and
`uvx --from uv==0.13.9 uv lock --check`.

## Requirement coverage

| Requirements | Verification | Expected evidence |
| --- | --- | --- |
| REQ-001 | Exact tagged NFA/DFA and completed/minimized-DFA equivalence; parser and stage validation; repeatability. | Passing reachable-product checks, deterministic stage/view records, synthetic counterexamples on failure. |
| REQ-002 | Selected-pattern pipeline and capped-view checks; manual demonstration readability checks. | Actual machine IDs, stable views, disclosed truncation, readable graph and trace. |
| REQ-003, REQ-004 | Independent reference redactor, catalog examples, context and overlap regressions. | Exact spans, masks, full tag sets, and policy-supported classifications. |
| REQ-005, REQ-006 | Synthetic adapter-contract fixtures with independently specified expected text, boundaries, anchors, and warnings. | Supported extraction matches expectations; relevant unsupported content blocks export. |
| REQ-007, REQ-009 | Application-service tests with fake adapters/exporters; representative demonstration flows. | Review and acknowledgement gates, stale-result rejection, source/destination preservation on failure. |
| REQ-008 | Exact TXT comparison; reopened PDF/DOCX comparison and rescan; expected DOCX parts/XML; sanitized-only exporter boundary. | Correct text sequence and masks, no actionable matches after export, no source-container reuse. |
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
- For regenerated DOCX under [Decision 027](DECISIONS.md#decision-027-regenerated-sanitized-docx-output), verify expected ZIP parts and well-formed XML, compare `docx2python` extractable text with expected sanitized content allowing only Unicode-whitespace differences, and rescan for zero actionable matches. Check paragraph/table roundtrips, every output ZIP member for synthetic identifier leakage, fixed application metadata, invalid XML-character rejection, and source/destination preservation. Exact source formatting is outside scope.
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

`tests/test_engine_import_boundary.py` enforces this in a fresh isolated Python
process with a meta-path finder that rejects PDF/DOCX parser, PDF generation, and
UI library imports (`pdfplumber`, `pdfminer`, `pypdf`, `docx2python`, `lxml`,
`reportlab`, `webview`). It imports the engine and shared records, compiles the
catalog, and checks synthetic recognition, overlapping classification, masking,
and sanitized rescan. It also asserts that no blocked imports were attempted and
neither concrete adapter was loaded. The test failed at `docx2python` before the
package import separation. This simulates unavailable libraries in the installed
environment; no dependencies are uninstalled or changed.

On 2026-12-06, the same import blocker was applied to all five `test_phase3a_*.py`
files plus `test_phase3b_controller_differential.py` and
`test_phase3b_resolver_and_context.py`: `165 passed` in 1.58 s, with no blocked
imports attempted or loaded. Environment: existing Windows CPython 3.13.18,
pytest 9.2.0, uv 0.13.13, and unchanged `pyproject.toml` / `uv.lock`.
The full installed suite then passes via `.\.venv\Scripts\python.exe -m pytest -q`
(`222 passed`, 29.68 s), including PDF/DOCX integration and the live desktop
self-test. Hardware capacity benchmarks were not rerun.

## Adapter and export evidence

Structured DOCX previews (2026-12-06):
`tests/test_docx_previews.py` exercises the actual offline WebView2 UI using a
temporary synthetic DOCX based on the existing Phase 5 fixture. It checks
adjacent tables, multiple paragraphs per cell, an empty cell, hard line breaks,
original unit order, exact redacted unit text, non-BMP highlight offsets, escaped
markup, export still gated before confirmation, DOCX-to-paste switching, and
document closure/profile cleanup. It checks table structure and horizontal
overflow at 1120×740 and 880×600, and verifies the source bytes are unchanged.
Manual rendered inspection at both sizes confirms readable paragraphs/tables
and preserved highlights. Source formatting and pagination are not reconstructed.
The full suite passes (`223 passed`, 33.59 s) using
`.\.venv\Scripts\python.exe -m pytest -q` in the existing Windows CPython 3.13.18 /
pytest 9.2.0 environment, including the existing live desktop self-test and
export-worker regressions. `node --check privataph/ui/assets/app.js` passes.
Dependencies and the bridge contract are unchanged. Capacity benchmarks and a
screen-reader walkthrough were not rerun. The Impeccable source detector reports
its existing template-only `flat-type-hierarchy` false positive: it reads the
unexpanded CSS placeholder as default 16px text rather than the assembled styles.
No ignore rule was added.

Decision 027 documentation reconciliation (2026-12-06) changes accepted scope
wording, not application behavior. Verified the existing DOCX exporter and UI/test
contract against that wording; the DOCX pipeline, export-worker, and hardening/demo
files pass together (`29 passed`, 8.20 s) via
`.\.venv\Scripts\python.exe -m pytest tests/test_phase5_docx_pipeline.py tests/test_export_worker.py tests/test_phase6_hardening_and_demo.py -q`.
The recorded `222 passed` full-suite result remains the prior implementation
verification; the full suite and hardware benchmarks were not rerun for this
documentation-only change.

Export-worker regressions (`tests/test_export_worker.py`) pause actual TXT/PDF/DOCX
export workflows using events, without timing sleeps. They verify prompt accepted
status, execution off the caller thread, rejection of overlapping exports and
imports, `EXPORTING` / `VERIFYING` / `EXPORTED` status, safe receipts, safe failure
and retry, and cancellation or document closure before publication. Both new and
existing destinations are checked for preservation, temporary candidates are
removed before accepting a replacement operation, and invalidated sessions return
no receipt. Existing pipeline and demo tests await completion and read receipts or
errors through operation status. The live desktop self-test confirms Review and
Export TXT through the actual buttons, polling, and receipt display using a
synthetic document and a temporary destination instead of a native save dialog.
The benchmark runner likewise waits for completed export before recording time;
the earlier capacity measurements below have not been rerun for this correction.

Verified on 2026-12-06 with the existing Windows CPython 3.13.18 / pytest 9.2.0
environment and unchanged dependency declarations/lock:
`.\.venv\Scripts\python.exe -m pytest -q` reports `217 passed` in 28.54 s,
including all 16 export-worker regressions and the live desktop self-test.
`node --check privataph/ui/assets/app.js` also passes.

Cleanup-completion regression: four additional event-controlled cases pause an
analysis or export job after its cleanup returns but before its executor future
completes. Cancel and Close Document must return `IDLE` in this interval, while new
operations remain blocked until the future completes. All four cases reproduced
the permanent `CANCELLING` state before the fix. State invalidation now checks the
cancellation event under the cleanup lock; future completion still gates new work.
The full suite passes after this correction (`221 passed`, 29.98 s) using the same
Python/pytest environment and command above, including the live desktop self-test.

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
  OLE embeddings, form fields, content controls, and embedded images alongside
  extracted text).
- Split `<w:r>` run reconstruction (`SoftJoin(offset, "xml_run_merge")`), `<w:br/>`
  hard `LINE_BREAK` boundaries, `ADJACENT_TABLE_LABEL` context resolution on ordinary
  tables, raw-XML zero-leak inspection across every exported `.docx` ZIP member, and
  roundtrip PrivataPH re-scan parity (`findings == ()`).

Image-coverage correction verified on 2026-12-06: PDF and DOCX embedded-image
warnings are `BLOCKING` under the existing PRD. Synthetic adapter/service
regressions reject review confirmation with or without image-warning
acknowledgement and reject subsequent TXT/PDF/DOCX exports without creating output.
The strengthened tests failed before the severity correction. Both pipeline files
pass (`11 passed`); the full suite passes via
`.\.venv\Scripts\python.exe -m pytest -q` (`201 passed`, 28.81 s), using the existing
Windows CPython 3.13.18 environment, pytest 9.2.0, and uv 0.13.13 with unchanged
dependency declarations and lock. This run did not include an interactive desktop
walkthrough.

Phase 6 hardened and measured the admission limits (`ApplicationLimits.is_measured = True`
in `privataph/application/limits.py`), verified cooperative cancellation (`CANCELLING -> IDLE`),
added per-page `page.flush_cache()` memory release in `privataph/documents/pdf_adapter.py`,
ran an automated security/privacy audit (`test_security_privacy_and_core_invariant_audit`),
and rehearsed all formats end-to-end against `demo_kit/` (`tests/test_phase6_hardening_and_demo.py`).

Apply the exact export comparison contract in
[ARCHITECTURE.md](ARCHITECTURE.md#export). PDF whitespace-insensitive equality
checks content sequence only; separately inspect readable layout and pagination.
Use the sanitized-only exporter boundary to prevent copied source structures;
exhaustive enumeration of every possible PDF object is outside the initial scope.

## Measurement record

Hardware admission, latency, and peak resident memory (`PeakWorkingSetSize` via Win32
`K32GetProcessMemoryInfo`) were measured on 2026-12-06 using isolated per-case subprocesses
in `spikes/benchmark_phase6_limits.py` (with `tracemalloc` disabled during timing/RSS
measurement so interpreter tracing overhead did not inflate physical memory or wall time).

### Recorded environment

- **OS:** Windows 11 Home 64-bit (`10.0.26300`, `AMD64`)
- **CPU & RAM:** AMD Ryzen AI 7 350 w/ Radeon 860M (`8 cores / 16 logical`), `15.29 GiB` physical RAM
- **Python & tooling:** `CPython 3.13.18 x64` (uv-managed), `uv 0.13.9`, Evergreen WebView2 `158.0.4370.61`
- **Source & lock revision:** git short HEAD `dfefca6` (Phase 6 benchmark run), `uv.lock` SHA-256 `3c4eddf81d20cf796fc71906ded0c734d9bb9b2d5a98ad9b8dc7623f17366688`

### Measured capacities and boundary checks

| Benchmark case | Status / outcome | Scale / input size | Analyze / reject (ms) | Review + export (ms) | Peak RSS (MiB) |
| --- | --- | --- | ---: | ---: | ---: |
| `startup_compile` | Compiled catalog + automata | 6 patterns, 12 variants | `134.1` | — | `56.93` |
| `txt_at_500k_chars` | Admitted + TXT verified | `500,000 B`, `5,000` units, `2,000` findings | `897.8` | `15.8` + `391.1` | `80.33` |
| `txt_at_10k_units` | Admitted at unit ceiling | `309,999 B`, `10,000` units, `2,000` findings | `722.8` | — | `84.45` |
| `txt_at_5k_findings` | Admitted at finding ceiling | `124,999 B`, `2,500` units, `5,000` findings | `471.4` | — | `87.70` |
| `paste_over_500k_chars` | Rejected (`INPUT_TOO_LARGE`) | `500,001` pasted chars | `0.12` | — | `57.77` |
| `txt_over_10k_units` | Rejected (`TOO_MANY_UNITS`) | `10,001` lines | `11.94` | — | `62.35` |
| `txt_over_5k_findings` | Rejected (`LIMIT_EXCEEDED`) | `5,002` findings | `505.58` | — | `79.96` |
| `file_over_5mib` | Rejected (`FILE_TOO_LARGE`) | `5,242,881 B` (`5 MiB + 1`) | `0.13` | — | `62.52` |
| `pdf_25_pages` | Admitted + PDF verified | `25` pages, `34,807 B`, `625` units, `250` findings | `890.2` | `2.6` + `180.9` | `128.32` |
| `pdf_50_pages` | Admitted at page ceiling + PDF verified | `50` pages, `55,124 B`, `1,250` units, `500` findings | `1,630.8` | `5.5` + `365.5` | `192.93` |
| `pdf_over_50_pages` | Rejected (`PDF_TOO_MANY_PAGES`) | `51` pages | `20.96` | — | `64.64` |
| `pdf_over_objects_boundary` | Rejected (`PDF_TOO_MANY_OBJECTS`) | `29` xref objects (`max_objects=28`) | `0.93` | — | `59.51` |
| `docx_2000_paras` | Admitted + DOCX verified | `9,267 B` (`211,422 B` XML), `2,000` units, `800` findings | `449.5` | `6.8` + `334.5` | `76.46` |
| `docx_5000_paras` | Admitted + DOCX verified | `21,519 B` (`528,822 B` XML), `5,000` units, `2,000` findings | `1,025.9` | `15.6` + `766.8` | `102.38` |
| `docx_10000_units` | Admitted at unit ceiling + DOCX verified | `31,842 B` (`510,947 B` XML), `10,000` units, `2,300` findings | `1,432.1` | `24.2` + `1,109.4` | `119.79` |
| `docx_over_500_members` | Rejected (`DOCX_TOO_MANY_MEMBERS`) | `502` ZIP entries | `13.82` | — | `62.47` |
| `docx_over_15mib_expanded` | Rejected (`DOCX_EXPANDED_TOO_LARGE`) | `16,271 B` ZIP (`15,733,746 B` expanded) | `15.12` | — | `117.16` |
| `docx_over_10k_units` | Rejected (`TOO_MANY_UNITS`) | `10,001` paragraphs | `833.01` | — | `88.83` |
| `pdf_50_pages_cancel` | Cancelled (`CANCELLING -> IDLE`) | `50` pages cancelled mid-flight | `25.8` (cancel-to-IDLE) | — | `75.77` |

### Measured limitations and confounders

- Synthetic PDFs use single-column upright `Noto Sans 11 pt` text (`25` lines/page); real-world PDFs with dense vector paths, complex font subsets, or heavy embedded images can consume more time and RAM per page, which is why the measured admission cap was tightened from provisional `100` pages / `50,000` xref objects to `50` pages / `25,000` xref objects (`192.93 MiB` peak RSS at 50 pages with `page.flush_cache()`).
- Synthetic DOCX expansion ratios vary steeply with XML repetition (`16 KB` ZIP expanding to `15.7 MB`), which is caught preflight by `max_docx_expanded_bytes = 15 MiB` before `lxml`/`docx2python` parsing.
- Cooperative timeout (`max_processing_seconds = 30.0`) and cancellation take effect at adapter page/unit checkpoints and every 1,024 DFA steps; individual third-party C/Python calls (e.g., `page.chars` extraction on a single dense page) complete before the next checkpoint.

## Demonstration smoke checklist

- **Verified (2026-12-06):** Windows 11 x64 environment (`CPython 3.13.18`, `uv.lock`, Evergreen WebView2 `158.0.4370.61`) launches offline via `.\.venv\Scripts\python.exe -m privataph` and passes `--self-test` (`"ok": true`).
- **Verified (2026-12-06):** Direct-HTML bridge (`http_server_is_none == True`), Cytoscape `3.35.0` graph (`external_asset_count == 0`), `opaque_origin_blocked` storage, DOM wipe on close (`dom_wiped_after_close == True`), and temp WebView2 profile cleanup (`profile_dir_exists_after_exit == False`).
- **Verified (2026-12-06):** Complete Paste, UTF-8 TXT, ordinary PDF, and ordinary DOCX workflows with review/acknowledgement gates, non-destructive verified TXT/PDF/DOCX exports, and roundtrip zero-hit rescans (`tests/test_phase6_hardening_and_demo.py`, `demo_kit/`).
- **Verified (2026-12-06):** Ineligible input rejection (`PDF_IMAGE_ONLY`, `PDF_ENCRYPTED`, `DOCX_ENCRYPTED`, `DOCX_MACRO_UNSUPPORTED`, over-limit rejections), `BLOCKING` / `ACKNOWLEDGEABLE` warnings, cooperative cancellation (`CANCELLING -> IDLE`), stale generation rejection, and source/destination overwrite protection.

Only a few representative workflows run end to end. Do not add a dedicated
network-test harness, exhaustive lifecycle permutations, or chunk-partition tests
for the initial prototype. Preserve the safeguards while keeping their evidence
proportionate to [Decisions 018–023](DECISIONS.md#decision-018-lean-layered-verification-architecture),
with delivery requirements superseded by
[Decision 026](DECISIONS.md#decision-026-demonstration-first-delivery).
Portable packaging, runtime bundling, and a clean-machine launch without Python
are optional future distribution checks, not demonstration acceptance criteria.

## Execution and demonstration status

Phases 1–6 unit, equivalence, property, UI/bridge, TXT, PDF, DOCX, hardening,
security-audit, and offline demo-kit rehearsal suites pass on Windows 11 x64
(`tests/test_phase1_ui_feasibility.py` through `tests/test_phase6_hardening_and_demo.py`,
`312 passed, 4 skipped` in the latest full `pytest` suite; all four opt-in Word checks also passed separately outside the sandbox during slice 4). Phase 6 originally recorded `201 passed`. Verification commands, measured hardware numbers,
and synthetic demo fixtures are recorded above and in
[IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md). Optional PyInstaller packaging
remains deferred per [Decision 026](DECISIONS.md#decision-026-demonstration-first-delivery).

## Gate 3 DOCX preview slice 1 — 2026-12-07

Implemented the shared, bounded DOCX byte snapshot before Word integration.
`tests/test_docx_source_snapshot.py` adds 10 checks covering source replacement
after the single read, snapshot release on replacement/close/cancel/shutdown and
failed reimport, cancellation/closure before publication, and file growth between
stat and read. Existing `import_docx_file` callers retain their contract.

Command: `.\.venv\Scripts\pytest.exe -q tests/test_docx_source_snapshot.py tests/test_phase5_docx_pipeline.py tests/test_export_worker.py tests/test_phase6_hardening_and_demo.py`.
Result: **39 passed in 9.82s** in the locked project environment. This includes
DOCX ingestion/export, worker invalidation and measured-limit/privacy regressions.
The full suite and a new desktop walkthrough were not repeated for this backend
slice. Word conversion, page rendering and the original-page UI remain unimplemented.

## Gate 3 DOCX preview slice 2 — 2026-12-07

`tests/test_docx_preview_conversion.py` covers the standalone Word helper and
supervisor: nine default checks for memory-only return, operation-directory
cleanup, cancellation/timeout, missing owner handshake, failed cleanup, missing
launcher, blocking-coverage rejection before Word starts, output size, safe errors
and PDF exclusion from repr. Four opt-in
checks exercise desktop Word: body/split-run/Unicode plus conservative adjacent-table
fallback; changed-text rejection beside an identical unchanged passage; repeated
values in an ordinary single table; and an injected ten-second timeout with an
open document, verified owned-process termination and lock-file cleanup.

Run opt-in Word checks only with a working desktop Word installation and permitted
PowerShell script execution. In ordinary PowerShell:

```powershell
$env:PRIVATAPH_WORD_PREVIEW_TESTS='1'
.\.venv\Scripts\pytest.exe -q tests/test_docx_preview_conversion.py tests/test_docx_source_snapshot.py tests/test_phase5_docx_pipeline.py tests/test_export_worker.py tests/test_phase6_hardening_and_demo.py
```

Result: **51 passed in 42.35s**, including all four real-Word checks, in the locked
Windows 11 / Word 16.0 build 14334 environment. The first real run exposed one
unverified adjacent-table container; the production guard now invalidates table
indices whenever Word's table count or row/cell shape differs. No global search
or guessed relocation was added. PDF comparisons ignore emitted layout whitespace
while checking the exact non-whitespace highlighted values; candidate Word ranges
must still match the exact source text.

The blocking-coverage preflight test was added after that selected run; the
subsequent default helper run passed **9 tests in 1.01s**, with its four Word
cases skipped without opt-in. Together the focused runs cover 52 distinct passing
tests. No dependency changes. Full suite, service/page integration and desktop UI
walkthrough remain for subsequent slices.

## Gate 3 DOCX preview slice 3 — 2026-12-07

Implemented service/bridge/page UI integration. The two new bridge methods are
explicitly allowlisted in the existing bridge/privacy tests. Ten service checks
cover snapshot identity after source edits, confirmation/export preservation on
success/failure, bounded PNG-only page responses, invalid/stale pages, replacement,
preview-only cancellation for export, late image rejection, and visible cleanup
progress/failure on close/cancel. The live WebView2 test covers automatic pages,
Previous/Next, original/extracted switching without reconversion, unmapped counts,
review controls, missing-Word fallback, clear-on-close/format change and profile
cleanup at 1120×740 and 880×600.

Focused integration/regression run before the final close/cancel status correction:
**64 passed, 4 skipped in 43.67s** (the four desktop Word conversion cases are opt-in).
After that correction, the service/UI/bridge/export-worker/hardening selection
passed **43 tests in 43.39s**, including all ten service checks and both live DOCX
preview tests. `node --check privataph/ui/assets/app.js` passed.

A separate owned live app used the real Word converter and service against the
ordinary synthetic DOCX. The real page was visually inspected through native
window capture at both supported sizes. Its status correctly reported three
verified highlights and six unmapped findings in the adjacent-table fixture;
Extracted text retained all nine exact highlights. Closing removed the image,
PDF session state and isolated browser profile. Safe evidence is retained at
`local-data/docx-slice3-20261207/result.json`; no user document was used.

The full suite, final integrated release acceptance and any resulting fixes
remain slice 4 work. This slice does not close F2 or the deferred retention gap.

### Original-pages loading feedback — 2026-12-07

The Original pages button is disabled and dimmed while conversion/status requests
or page-image loading are pending. An inline spinner and aria-busy state persist
until the PNG load event; Extracted text remains usable. Preparation and the
first page render start automatically even if Extracted text is selected; the
indicator does not depend on clicking Original pages. Failure clears the
loading state and re-enables retry. Reduced-motion preference stops spinner
rotation. The live pytest now holds conversion and rendering independently to
verify both loading phases, disabled-click suppression, ready/failure recovery,
and the existing navigation and cleanup flow. Focused run: **1 passed in 5.98s**.
Visual verification of this refinement is left to the user as requested.

## PDF original-page preview slice 1 — 2026-12-07

PDF inputs now use one bounded in-memory source snapshot for normalization and
the existing original-page viewer, without Word conversion or new dependencies.
The same worker, bounded single-page renderer, loading indicator, generation
checks and clear-on-close/replacement lifecycle serve both PDF and DOCX. PDF
anchors currently describe whole line regions, so original PDF pages deliberately
have no finding overlays; exact logical highlights remain in Extracted text.
Coverage warnings and export gates remain unchanged even when unexamined image
pages are viewable. See [ARCHITECTURE.md](ARCHITECTURE.md#9-session-export-transaction-and-demonstration-setup).

Focused command in the existing locked `.venv` environment:

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_pdf_preview_service.py tests/test_docx_pdf_preview_ui.py tests/test_docx_preview_service.py tests/test_docx_source_snapshot.py tests/test_phase4_pdf_pipeline.py
```

Result: **39 passed in 22.14s**. Synthetic service checks cover single-read snapshot
identity after source replacement, bounded PNG pages, invalid page rejection,
review/export preservation, render failure, coverage gates, terminal-path cleanup,
late preparation after replacement and growth between stat/read. The parameterized
WebView2 pytest checks PDF and DOCX preparation/loading, extracted-text switching,
navigation, ready/failure recovery, width bounds and session/profile cleanup.
The PDF case uses the real source pages and asserts no Word conversion occurs.

Related bridge/export regression command:

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_phase3b_bridge_and_ui.py tests/test_phase5_docx_pipeline.py tests/test_docx_preview_conversion.py tests/test_export_worker.py tests/test_phase6_hardening_and_demo.py
```

Result: **45 passed, 4 skipped in 25.30s**. Skips are the existing opt-in real-Word
conversion cases. `pyproject.toml` and `uv.lock` are unchanged. These two selections
are scoped regression evidence, not a full-suite result. No screenshots or manual
native inspection were performed; visual verification remains with the user.
The previously pending broad DOCX release acceptance is not closed by this slice.

## PDF highlighting slice 1: verified single-line mapping — 2026-12-07

Implemented internal preview geometry, without drawing highlights or changing
visible mapped/unmapped counts. The mapper verifies the exact analyzed unit text
and anchored line geometry against the retained PDF snapshot, then uses
pdfplumber's code-point-to-glyph map. Only finding IDs, page indices and verified
rectangles survive preparation, inside the existing session preview. No importer
contracts, recognition behavior, dependencies, source bytes or exports changed.

`tests/test_pdf_highlight_mapping.py` covers repeated occurrences within/across
lines, accented Unicode, a controlled valid non-BMP extraction map, expanded
ligatures and rejection of partial-glyph spans, implicit spaces, mismatched
text/anchors/offsets, malformed/overlapping/reordered glyph maps, cancellation
and timeout. Wrapped units deliberately remain unmapped until slice 3. The
bundled font's emoji probe produces a zero-width NUL glyph; that actual generated
PDF is a rejection fixture, not evidence of rendered emoji support. The
non-BMP offset check uses an explicitly controlled extraction map instead.
The service regression verifies all eight ordinary synthetic PDF findings have
private geometry while bridge metadata, text fallback and visible counts remain
unchanged; existing close/replacement checks release the containing preview.

Command in the existing locked `.venv` environment (pytest 9.2.0):

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_pdf_highlight_mapping.py tests/test_pdf_preview_service.py tests/test_docx_preview_service.py tests/test_phase4_pdf_pipeline.py tests/test_docx_preview_conversion.py tests/test_export_worker.py tests/test_phase6_hardening_and_demo.py tests/test_phase3b_bridge_and_ui.py -k 'not live_app and not interactive'
```

Result: **88 passed, 4 skipped, 3 deselected in 14.47s**. The four existing real-Word
cases remain opt-in; the live-app and interactive tests were excluded. Verification
was limited to code/coordinate and regression tests. No application visual
inspection or screenshots were performed. Visible PNG highlighting is slice 2;
wrapped findings and the final full-suite/application acceptance remain pending.

## PDF highlighting slice 2: PNG highlights — 2026-12-07

Verified single-line PDF rectangles are now drawn onto the current page's PNG
with translucent yellow fill. The existing pdfplumber page-image projection
handles rendering scale and crop offsets. Findings outside or crossing the
visible crop remain unmapped. Geometry stays private; bridge counts and status
copy now describe mapped/unmapped findings, retaining the coverage warning and
Extracted text recovery. DOCX's Word-generated highlights and original PDF bytes
are unchanged. Wrapped units still remain unmapped until slice 3.

Added pixel tests at three page sizes (including square and height-limited pages)
and a page with an offset crop. They check exact changed-pixel bounds, the
translucent fill over white and black text, image dimensions/pixel limits,
correct-page-only drawing, unchanged pages without mapped findings, crop-aware
counts and source-byte preservation. Existing service tests now expect eight
mapped ordinary synthetic findings and continue checking review/export gates,
coverage warnings, failure fallback, stale-session rejection and cleanup.

Command in the existing locked `.venv` environment:

```powershell
.\.venv\Scripts\python.exe -m pytest -q -s --basetemp local-data/pdf-highlights-slice2-20261207 tests/test_pdf_highlight_mapping.py tests/test_pdf_preview_service.py tests/test_docx_preview_service.py tests/test_phase4_pdf_pipeline.py tests/test_docx_preview_conversion.py tests/test_export_worker.py tests/test_phase6_hardening_and_demo.py tests/test_phase3b_bridge_and_ui.py -k 'not live_app and not interactive'
```

The output directory was fresh for this run; use a different fresh directory to
preserve its artifacts on rerun. Result: **94 passed, 4 skipped, 3 deselected in
14.87s**, without warnings. Skips are the existing opt-in real-Word cases;
live-app and interactive tests were excluded. The existing live viewer pytest's
PDF status assertion was updated but not executed. A standalone synthetic PNG at
`local-data/pdf-highlights-slice2-20261207/test_highlights_are_drawn_only0/synthetic-highlighted-page.png`
was visually inspected: yellow covers the identifier and leaves the label/text
readable. No application inspection, screenshots or manual application actions
were performed. Application visual acceptance remains with the user; this is
scoped regression evidence, not a full-suite result.

## PDF highlighting slice 3: wrapped findings — 2026-12-07

The mapper now rebuilds logical units with the importer's existing grouping
rules and requires exact agreement with the analyzed unit, anchors and soft joins.
It maps findings onto each intersecting visual line, accounting for inserted
spaces and preserved hyphens. A finding with several rectangles is counted once.
If any required segment is uncertain or outside the visible crop, the entire
finding stays unmapped; no partial highlight is retained. Detection, warning
acknowledgements, source bytes and sanitized export behavior remain unchanged.

The existing wrapped fixture now verifies four findings and seven exact physical
segments: a finding after a wrapped label, a mobile number split at an inserted
space, and PCN/TIN findings split after preserved hyphens. Independent fixture
glyph checks specify each expected segment. Added tests cover a three-line PCN,
changed join offsets/reasons, missing/reordered/mismatched anchors, changed text,
and a partially cropped finding. Pixel checks require changes inside every
expected segment and none elsewhere. The service regression verifies four mapped
findings despite seven rectangles, unchanged review/source bytes and preserved
confirmation/export preconditions.

Command in the existing locked `.venv` environment:

```powershell
.\.venv\Scripts\python.exe -m pytest -q -s --basetemp local-data/pdf-highlights-slice3-20261207 tests/test_pdf_highlight_mapping.py tests/test_pdf_preview_service.py tests/test_docx_preview_service.py tests/test_phase4_pdf_pipeline.py tests/test_docx_preview_conversion.py tests/test_export_worker.py tests/test_phase6_hardening_and_demo.py tests/test_phase3b_bridge_and_ui.py -k 'not live_app and not interactive'
```

The artifact directory was fresh; use a different fresh path on rerun to preserve
these outputs. Result: **103 passed, 4 skipped, 3 deselected in 16.67s**, without
warnings. Skips are the existing opt-in real-Word checks; live-app/interactive
tests were excluded. The standalone synthetic wrapped PNG was visually inspected:
each identifier segment is yellow, including printed hyphens, without a rectangle
connecting separate lines. Evidence:
`local-data/pdf-highlights-slice3-20261207/test_wrapped_png_draws_each_se0/synthetic-wrapped-highlights.png`.
No application inspection or screenshots were performed. Application acceptance
remains with the user; final full-suite regression remains slice 4 work.

## PDF highlighting slice 4: integration and regression — 2026-12-07

Completed the full suite against the combined uncommitted DOCX/PDF preview and
PDF highlighting implementation. No code fixes were required. The user confirmed
application verification after slices 2 and 3. No application screenshots or
manual visual inspection were performed by the agent during this slice.
Environment: Windows, CPython 3.13.18, pytest 9.2.0, pdfplumber 0.11.11,
pypdf 7.1.1, Pillow 13.0.0 and pywebview 6.2.1 in the existing `.venv`.

### Full suite

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Result: **304 passed, 4 skipped in 67.41s**. This includes the automated WebView2
preview checks for both formats: automatic preparation, loading feedback through
the first image load, navigation, extracted-text switching, unmapped feedback,
failure fallback, review/export controls, session/profile cleanup and supported
window widths. Service/renderer checks cover snapshots, single-line and wrapped
geometry/pixels, source immutability, stale results, cancellation, warning gates,
sanitized exports and DOCX compatibility. The skipped checks require opt-in Word
automation and were exercised separately below. These are programmatic tests,
not agent visual inspection or a new manual application walkthrough.

### Real-Word preview regressions

Outside the restricted sandbox:

```powershell
$env:PRIVATAPH_WORD_PREVIEW_TESTS = '1'
.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_docx_preview_conversion.py -k real_word
```

Result: **4 passed, 9 deselected in 30.38s**. The four checks verify split runs,
Unicode/repeated values, conservative mismatch handling, ordinary-table mapping,
and owned-instance timeout/temporary-file cleanup. They do not include visual
inspection of Word or the application.

Two earlier sandboxed attempts failed early with `PREVIEW_CONVERSION_FAILED`,
both with the sandbox temporary directory and a fresh workspace test directory.
A read-only Windows PowerShell execution-policy query also reported denied
registry access there. Repeating the same four tests outside the sandbox passed;
the exact failing helper step inside the sandbox was not established. No product
changes or Windows policy changes were made to obtain the passing result.

PDF highlight slices 1–4 are complete, with the user's application verification
recorded above. F2 navigation and a dedicated PDF viewer remain separate work.
The DOCX feasibility/retention limits and separate final DOCX release acceptance
are retained in [current preview acceptance and retained limits](#current-preview-acceptance-and-retained-limits).
`pyproject.toml` and `uv.lock` are unchanged. No staging, commit or push occurred.

## Preview cleanup failure follow-up — 2026-12-07

Fixed a review finding in `_run_docx_preview`: its stale-result guard discarded
cleanup failures after export or replacement cancelled a preview. The close/cancel
`CANCELLING` path alone could report them. Cleanup failures now latch separately
at service level and serialize as `preview_cleanup_error` in operation status,
independent of generation, operation errors, export receipts and review state.
A separate persistent alert survives normal error clearing and document closure.
Only safe error metadata crosses this boundary; stale content stays discarded.

Eight deterministic service cases pause the old preview and following operation
to check the error while the successor is BUSY and after completion. They cover
export/replacement, successful cleanup versus `PREVIEW_CLEANUP_FAILED`, and
successful versus failed successor operations. They verify separate primary
errors/receipts, no old preview restoration, replacement text and persistence on
close. The automated WebView2 regression also replaces a running DOCX preview
with pasted text, injects cleanup failure, and checks the persistent alert and
absence of the old image after replacement and closure.

Focused service/export run: **50 passed in 12.76s**. Automated viewer run:
**2 passed in 16.38s**. Full command:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Full result: **312 passed, 4 skipped in 65.89s**, in the same locked environment
as slice 4. The skips are the opt-in real-Word converter cases; the converter and
Word helper were not changed or rerun for this service/status/UI fix. No manual
application inspection or screenshots were performed. Dependency declarations
and lock are unchanged.
After guarding the alert's text update against repeated polling announcements,
the automated viewer tests were rerun: **2 passed in 15.05s**.

## F2 slice 1: Show in text — 2026-12-07

Added UI-only finding navigation using existing finding IDs and UTF-16 highlights.
The automated WebView2 viewer cases cover DOCX/PDF switching during preview
preparation and after page navigation, retained focus through the first image
load, active row/passage identity, and unchanged review payloads. Both also run
a synthetic paste case with three identical values (two in one unit), a non-BMP
prefix, and 160 filler lines. Assertions check exact target text, passage/window
scroll bounds, focus, outline styling, single active selection, unchanged
confirmation/export gates before and after confirmation, stale-generation
button rejection, and selection clearing on replacement and closure.

```powershell
node --check privataph/ui/assets/app.js
.\.venv\Scripts\python.exe -m pytest -q tests/test_docx_pdf_preview_ui.py
.\.venv\Scripts\python.exe -m pytest -q tests/test_phase3b_bridge_and_ui.py tests/test_docx_preview_service.py tests/test_pdf_preview_service.py tests/test_export_worker.py -k 'not live_app and not interactive'
```

Initial viewer result: **2 passed in 21.36s**. Related bridge, preview-service,
and export regressions: **54 passed, 3 deselected in 11.57s**. The existing locked
environment was reused without dependency changes. No screenshots or agent
visual application inspection were performed. Tests activate native buttons
programmatically; direct keyboard and visual acceptance remain for the user.
The full suite and real-Word conversion checks were not rerun for this UI-only
slice. Jump to page and complete F2 acceptance remain pending.
After associating focused passages with the active-finding status for accessible
description, the final automated viewer rerun passed: **2 passed in 15.50s**.
The user subsequently verified Show in text in the application.

## F2 slice 2: Jump to page — 2026-12-07

Added Jump to page for PDF and converted-DOCX original previews, using PDF
finding page anchors and the physical start page of the existing verified Word
range. The preview status adds only `finding_pages` (finding IDs to zero-based
physical page indices). Exact highlight mapping remains separate: a cropped PDF
finding can still have a known page. Tests cover invalid helper metadata, missing
targets without losing highlights, bridge projection and unchanged review gates.

The two automated WebView2 cases cover disabled/loading/unmapped/failure states,
correct page selection and viewer focus, jumping to an already loaded page,
text navigation during an outstanding page request, stale buttons, closure
during page rendering, preserved spinner/cleanup behavior, and slice 1 regression.
No screenshots or agent visual application inspection were performed. Direct
keyboard and visual acceptance of this slice remain for the user.

```powershell
node --check privataph/ui/assets/app.js
.\.venv\Scripts\python.exe -m pytest -q tests/test_docx_preview_conversion.py tests/test_docx_preview_service.py tests/test_pdf_preview_service.py tests/test_pdf_highlight_mapping.py
.\.venv\Scripts\python.exe -m pytest -q tests/test_docx_pdf_preview_ui.py
.\.venv\Scripts\python.exe -m pytest -q -k 'not live_app and not interactive and not live_pywebview and not live_docx_pages'
```

Focused result: **84 passed, 5 skipped in 9.73s**. Initial viewer result:
**2 passed in 18.73s**. Broader regression result: **313 passed, 5 skipped,
6 deselected in 29.67s**. The six deselections comprise the two viewer cases
run separately and four legacy live/self-test/interactive application checks;
the complete unfiltered suite was not run. The existing locked environment
was reused; dependencies and lock are unchanged.

Outside the restricted sandbox, with synthetic documents only:

```powershell
$env:PRIVATAPH_WORD_PREVIEW_TESTS = '1'
.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_docx_preview_conversion.py -k real_word
```

Result: **5 passed, 16 deselected in 37.84s**. This includes the four existing
Word regressions and a new two-page fixture with repeated identifiers, a non-BMP
prefix, an explicit page break and numbering starting at 7. Assertions verify
targets 0/1 match the generated PDF's physical order, both pages contain the
expected synthetic identifier, and operation-owned temporary files are removed.
After guarding unchanged reason text against repeated DOM updates and associating
the page viewer with active-finding status, the final viewer rerun passed:
**2 passed in 15.91s**. JavaScript syntax and `git diff --check` passed.

## DOCX table original-preview diagnosis, slice 1 — 2026-12-07

Question: do original-page table mappings fail because Word changes the table
collection while detection and extracted-text highlighting still work?
Compared one two-row table, two adjacent one-row tables, and two one-row tables
separated by a plain paragraph. All contain the same two synthetic TIN values
in ordinary two-column cells. This controls the values and cell content while
varying the table layout; Word's interpretation of adjacent table boundaries is
the suspected cause. The separator control also introduces a paragraph, so this
is a focused reproduction rather than an exhaustive test of table structures.

The regression constructs its source XML in
`test_real_word_table_layout_keeps_every_finding_mapped`. A temporary copy of the
Word helper adds only expected/observed table counts and accepted table indices
to operation metadata; production code is unchanged. The test prints only these
safe structural diagnostics, finding IDs, counts and page targets, never document
text or paths. Temporary conversion files are verified removed before assertions.

| Layout | Importer tables | Word tables | Accepted table indices | Findings / highlights / page targets |
| --- | --- | --- | --- | --- |
| One two-row table | 1 | 1 | 0 | 2 / 2 / 2 |
| Two tables separated by a paragraph | 2 | 2 | 0, 1 | 2 / 2 / 2 |
| Two adjacent tables | 2 | 1 | none | 2 / 0 / 0 |

This confirms the exact rejection path for the adjacent synthetic case:
`word_preview.ps1` populates `validTables` only when the total Word and importer
table counts agree. Word exposes the two adjacent source tables as one, leaving
`validTables` empty. `Get-ParagraphRange` then rejects each table unit, and the
conversion loop marks each finding unmapped before applying a highlight or
looking up a page. It is not a second detector or a loss of extracted findings.
The user's actual document has not been inspected, so other table-mapping
failures remain possible.

Reproduction outside the restricted sandbox:

```powershell
$env:PRIVATAPH_WORD_PREVIEW_TESTS = '1'
.\.venv\Scripts\python.exe -m pytest -q -s -rx --tb=short tests/test_docx_preview_conversion.py -k table_layout_keeps
```

Result: **2 passed, 1 xfailed, 21 deselected in 19.18s**. The adjacent case is
a strict expected failure at the assertion that both detected findings must be
mapped. It must be unmarked when slice 2 fixes the mapper; an unexpected pass
fails the suite rather than silently accepting the old limitation. The test also
requires no unmapped IDs, page targets for both findings and both PDF highlights.

Environment: Windows 11 build 26200, CPython 3.13.18 x64, installed Word binary
16.0.14334.21048, pytest 9.2.0, docx2python 3.7.2, pdfplumber 0.11.11, lxml 6.1.3,
existing `uv.lock`, base commit `7e273b86b45a8f1c2c525c228a03de7b1344dee5`
with the uncommitted F2 slices and this test. No production changes, dependency
changes, application visual inspection or screenshots. No broad regression rerun
was needed for this test/documentation-only diagnosis. The mapper fix remains
slice 2; the existing permissive showcase test should be strengthened with it.

## DOCX table original-preview fix, slice 2 — 2026-12-07

Fixed the adjacent-table failure reproduced above. Python now checks the original
OOXML table shapes against the analyzed structure and places collision-free
bookmarks around affected cell paragraphs in the owned conversion copy. Word
looks up those bookmarks rather than requiring its table collection to match the
source table count. Exact paragraph/finding text and UTF-16 offset checks remain.
The same verified range supplies the highlight and physical page target; there
is no new detector, global value search, or UI/bridge contract change.

The admitted source bytes are retained unchanged. Unit checks compare every
other ZIP member exactly, remove only generated markers and compare canonical
source XML, require unchanged normalized units, and cover existing bookmark
name/ID collisions and changed table shapes. The conversion copy remains subject
to the existing source/member/expanded-size bounds and owned-file cleanup.

Removed the adjacent case's strict expected-failure marker and the temporary
diagnostic helper; all three layout controls now require two mapped findings,
two original-PDF highlights and both page targets. The existing nine-finding
showcase now requires every finding to map; its former allowance for skipped
table findings is removed. Additional real-Word cases verify:

- A changed cell cannot steal an identical value in the next adjacent table.
- An empty cell paragraph followed by hard-break units and non-BMP prefixes
  preserves exact finding offsets and highlights.
- Repeated values in tables on different physical pages receive targets 0/1.

Commands (same locked environment, Word 16.0.14334.21048 and base commit/working
checkout recorded in slice 1; dependencies and lock unchanged):

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_docx_preview_conversion.py tests/test_docx_source_snapshot.py tests/test_docx_preview_service.py tests/test_pdf_preview_service.py
.\.venv\Scripts\python.exe -m pytest -q -k 'not live_app and not interactive and not live_pywebview and not live_docx_pages'
.\.venv\Scripts\python.exe -m pytest -q tests/test_docx_pdf_preview_ui.py
```

Focused result: **58 passed, 10 skipped in 10.04s**, before adding the later-page
Word case. Final broader regression result: **315 passed, 11 skipped,
6 deselected in 34.28s**. The eleven skipped Word cases were verified separately
outside the restricted sandbox. The six deselections comprise the two viewer
cases run separately and four legacy live/self-test/interactive checks. The
complete unfiltered suite was not run, and no agent application visual inspection
or screenshots were performed.

Outside the sandbox, with synthetic inputs only:

```powershell
$env:PRIVATAPH_WORD_PREVIEW_TESTS = '1'
.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_docx_preview_conversion.py -k real_word
.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_docx_preview_conversion.py -k 'later_page or table_mismatch or hard_break_and_unicode'
```

The first run passed **10 tests, 18 deselected in 71.79s**, including all former
Word cases, the three layout controls, the changed-cell check, and the hard-break
case. After a type/collection cleanup and adding the later-page case, the second
run passed **3 tests, 26 deselected in 20.54s**, verifying that new case and
rerunning changed-cell and hard-break checks against the final implementation.
All eleven distinct Word cases have passed across these runs. Every real-Word
test requires owned temporary files to be removed. Application visual acceptance
of the repaired table preview remains for the user.
Final automated WebView2 regression: **2 passed in 17.12s**. `git diff --check`
passed; no staging or commits were performed.

## Current preview acceptance and retained limits

**Recorded 2026-12-07.** The user confirmed Show in text works, then confirmed
that original-page table highlighting and navigation work after the adjacent-table
repair. This records functional acceptance of those tested workflows. Automated
WebView2 assertions cover text/page navigation for PDF and converted DOCX; all
eleven distinct real-Word cases have passed across the runs above. A separate
manual keyboard walkthrough was not recorded. The earlier pending application
statements above describe their slices at the time; this record controls the
current functional acceptance status.

Separate broad final DOCX release acceptance was not explicitly given in these
confirmations. That sign-off and the retention limits below keep their separate
status; navigation acceptance does not imply universal DOCX fidelity or complete
cache inspection.

### Retained feasibility evidence and limits

The two temporary DOCX planning/checklist documents are retired to the ignored
local archive. These permanent records preserve their accepted conclusions and
limits; collaborators do not need the archived files.

- **Faithful viewing:** Desktop Word-to-PDF was demonstrated on Windows 11
  build 26200, Word 16.0 build 14334 and Python 3.13.18. Typed COM-reflection
  SaveAs/Quit superseded earlier unreliable automation attempts. Source preservation,
  bounded conversion, handled cleanup and protection of a separate unsaved Word
  session were demonstrated. The evidence is workstation/fixture-specific, with
  extracted text retained as fallback.
- **Highlight feasibility:** The [synthetic probe](../spikes/docx_preview_probe/README.md)
  and [recorded result](../spikes/docx_preview_probe/result-20261206.json) cover
  12 cases, 15 findings, 14 exact highlights and one deliberately changed passage
  rejected. Split runs, repeated values, Unicode, hard breaks, wraps and ordinary
  tables were checked. Maximum measured horizontal glyph-coordinate variation
  was 0.05424pt; this is not pixel-identical fidelity. The later table fix and
  its stricter acceptance tests are recorded above.
- **Offline confirmation:** The user confirmed Wi-Fi stayed disabled for the
  portable 12-case probe, which passed in 9.388s. This is manual confirmation,
  not independent network monitoring or evidence for every workstation. The
  probe's raw recorded output remains unchanged.
- **Recognition source:** Detection stays on the analyzed DOCX snapshot. An
  early converted-PDF comparison omitted a visible emoji from extracted text,
  so converted PDF text must not replace the recognition source. Temporary cell
  bookmarks are confined to the conversion copy; sanitized exporters remain separate.
- **Retention inspection:** Gates 1 and 2 were accepted with the documented gap.
  Seven changed Temp observations were unreadable or above the scan bound; six
  remained after closure. They were not proved clean or attributed to Word.
  A 640-second observation using the unchanged ten-minute AutoRecover setting
  produced no recovery artifact, so deletion of an actual AutoRecover file was
  not exercised. The user accepted deferring further investigation; any discovered
  raw-content recovery retention remains a defect.
- **Cleanup boundary:** Remove owned conversion files, preview state and exact
  owned recent/history entries on handled exits, preserving unrelated history,
  pins and Word sessions. Handled-exit option restoration was checked; arbitrary
  forced termination while options differ has a separate restoration limitation.
  Decision 017 does not promise forensic erasure, and full retention safety has
  not been proved. The original-content preview never relaxes coverage warnings
  or review/export gates. The old feasibility runner's 60-second limit does not
  replace the application's 30-second processing budget.

## F3 graph controls first slice — 2026-12-07

Environment: existing Windows CPython 3.13.18, pytest 9.2.0, pywebview 6.2.1,
and bundled Cytoscape.js 3.35.0; dependencies and lock unchanged.

`.\.venv\Scripts\python.exe -m pytest -q tests/test_graph_controls.py`
passed (`1 passed`, 5.79 s). The synthetic WebView2 check takes no screenshots.
At native window sizes 1120×740 and 880×600 it checks transition hiding/restoring,
unchanged state positions and identities, active trace preservation, viewport
preservation across tabs, Fit view without trace reset, toolbar overflow and
programmatic focus. It also checks stage mismatch, suppressed-diagram controls,
recovery to a selected-pattern graph, and temporary profile cleanup.

The export/bridge/UI companion checks passed separately (`8 passed, 2 deselected`,
alongside the initial graph-test fixture failure) using
`tests/test_phase3a_export.py tests/test_phase3b_bridge_and_ui.py -k 'not live_app and not foreground and not interactive_sigint'`.
The graph test was corrected to use the actual finding ID and to wait for
Cytoscape's deferred visibility update before asserting visibility.
`git diff --check` passed. No full-suite run or visual readability assessment was
performed for this slice. Label overlap, fitted text size and a complete manual
keyboard walkthrough still require user verification; F3 remains incomplete.

User visual review rejected the initial spacing: the PHILSYS_PCN graph became
a narrow vertical column. The follow-up wraps state labels at 140 model pixels
(without truncation), reduces spacingFactor from 1.4 to 1.05, and swaps layout
axes for horizontal progression. It avoids the built-in rightward rotation,
which produced non-finite positions for the initial hidden-tab graph in the
automated check. The regression now verifies finite initial state positions
and a fitted selected-pattern node/label bounding box wider than tall and
occupying at least 65% of the canvas width at both supported sizes.

After the correction,
`.\.venv\Scripts\python.exe -m pytest -q tests/test_graph_controls.py tests/test_phase3a_export.py`
passed (`4 passed`, 6.11 s), in the same environment. The existing combined-trace,
visibility, viewport, suppression and cleanup checks also pass. These geometric
assertions do not establish visual readability or eliminate edge-label overlap;
user visual verification remains pending. No screenshots were captured.

User review subsequently rejected the horizontal layout for underusing vertical
space and requested the original breadth-first arrangement with a small spacing
increase. The current layout restores top-to-bottom progression and unwrapped
state labels, excludes labels from layout spacing, and sets spacingFactor to
1.2 versus the original 1.05. Larger label fonts and graph controls remain.
The previous horizontal-width assertion is superseded; the initial graph is
checked for finite positions and nonzero fitted dimensions at both sizes.
The same focused command above passed (`4 passed`, 6.38 s). Visual acceptance
remains pending; fitting can offset the apparent benefit of increased spacing.

The user accepted working with the restored layout, then reported state labels
colliding with the next circle down. Labels now sit to the right of each node,
vertically centred with an 8px model-space horizontal margin. The existing
graph-control test passed (`1 passed`, 6.18 s); no screenshots or full-suite run.
This verifies controls/trace regressions, not label clearance across the graph;
visual acceptance of this small placement change remains pending.

The next user-requested slice centres IDs inside 32px nodes and shows the full
accepting tags and start/dead designations on demand. Hover sets the canvas's
native tooltip and a text-only detail panel; click or a native state selector
keeps details visible after pointer departure. Machine/stage changes clear
details, and suppressed graphs disable the selector. Node roles and trace tags
remain unchanged. Details use textContent rather than HTML.

The focused command with `tests/test_graph_controls.py tests/test_phase3a_export.py`
passed (`4 passed`, 6.75 s) in the same environment. Automated assertions cover
ID-only node labels, preservation of every accepting tag in the combined view,
hover/mouseout, click persistence, selector focus/change, unchanged graph and
trace selection, and suppressed-graph detail clearing. Native tooltip rendering
and manual keyboard navigation were not visually verified; no screenshots or
full-suite run. User visual acceptance remains pending.

At the user's request, Show transitions now starts unchecked. The graph-control
test verifies initial hidden edges and the visible disclosure before enabling
transitions and exercising the existing controls (`1 passed`, 6.56 s).

### Diagram QoL slice 1: independent opacity — 2026-12-07

The approved QoL plan replaces Show transitions with independent arrow and
arrow-label opacity sliders (0–100%, initially 0%). Line opacity affects both
lines and arrowheads; label opacity also scales its white background. Percentage
outputs and explicit disclosures distinguish hidden arrows from hidden labels.
The controls preserve viewport, layout and trace selection; values remain in
the current DOM across machine changes, without browser-storage persistence.
Suppressed diagrams disable both sliders.

In the environment recorded above,
`.\.venv\Scripts\python.exe -m pytest -q tests/test_graph_controls.py tests/test_phase3a_export.py`
passed (`4 passed`, 9.47 s). At both supported native window sizes the UI check
exercises 0/0, 25/0, 0/65, 35/70 and 100/100 percent combinations, verifies
effective line/text/background opacity and percentage outputs, and compares
state positions, state/edge IDs, active trace classes, trace index and viewport.
Existing hover details, Fit view, machine/stage mismatch, suppression/recovery
and profile cleanup checks also pass. No screenshots or full-suite run;
visual and manual keyboard acceptance remain pending. Later QoL slices were
not implemented in this change.

### Additional vertical state gap control — 2026-12-07

Before slice 2, the user requested more room for labels on short arrows.
Vertical state gap (8–96 model pixels, initially 24) adjusts row separation from
the original breadth-first positions. It accounts for the maximum node outer
height, keeps x coordinates unchanged, applies on release and pauses playback
without resetting its step. Zoom/pan are preserved and Fit view stays explicit.
The value persists across machine switches in the DOM. Same-row edges and
self-loops have no minimum-length guarantee; fitted on-screen gaps can shrink.

The same focused graph/export command passed (`4 passed`, 6.18 s). The added
assertions exercise 8, 48, 96 and 24px gaps, check minimum row clearance, unchanged
x coordinates, edge identities, active classes, trace index and viewport, and
verify that restoring 24px restores the exact original positions without drift.
Suppression disables the new control. No screenshots or full-suite run;
visual readability and manual keyboard verification remain pending.

### Diagram QoL slice 2: selected-state transitions — 2026-12-07

The user verified the opacity/gap controls and authorized slice 2. Clicking a
state or using the existing state selector reveals its direct incoming and
outgoing edges and complete grouped labels at full opacity. Other edges retain
slider opacity. Incoming edges are blue/solid, outgoing purple/dashed, and
self-loops teal/dotted. Amber trace color retains precedence. A status message
reports incoming/outgoing counts and explicitly counts loops in both directions.
Selection does not move states or change the trace step. Hover details remain.
Empty-space click, clearing the selector or Escape in the graph card restores
slider settings; the focusable diagram supports Escape after pointer selection.
Machine/stage changes clear selection, and suppressed graphs retain their fallback.

The focused command
`.\.venv\Scripts\python.exe -m pytest -q tests/test_graph_controls.py tests/test_phase3a_export.py`
passed (`4 passed`, 8.07 s) in the same environment. The UI test compares revealed
edge IDs and labels against the exported combined machine, checks incoming,
outgoing and self-loop classification/counts, effective opacity and trace-color
priority, slider updates during selection, replacement through the selector,
clearing by Escape and empty-space click without reapplying sliders, and stage
reset. State positions, edge identities, active trace classes and trace index
remain unchanged during selection. Existing window-size, viewport, gap,
hover-details, suppression and cleanup checks also pass. Test-side tap calls
return a boolean rather than serialize Cytoscape collections through the bridge.
No screenshots or full-suite run; user visual/manual keyboard review of slice 2
remains pending. Slices 3–4 were not implemented.

Slice 2 visual follow-up: the user reported an invisible/faded arrowhead masking
a purple selected arrowhead. Source inspection of the vendored renderer's
`drawArrowhead` found a `destination-out` clearing pass for translucent arrowheads,
including zero opacity. The application now sets target-arrow-shape to `none`
at zero arrow opacity, restores `triangle` above zero, and draws selected
incident edges at z-index 1 over unrelated edges at z-index 0. Selected edges
keep full opacity and triangle arrowheads. No vendor code or color substitution
was introduced; label transparency remains independent.

The focused graph/export checks passed (`4 passed`, 8.10 s), including assertions
for absent zero-opacity arrowheads, restored visible arrowheads, and selected
edge drawing priority at zero and partial baseline opacity. Existing trace,
selection, label and geometry assertions pass. This is source/style verification,
not a rendered visual assertion; user visual recheck remains pending. No
screenshots or full-suite run.

### Diagram QoL slice 3: size and spacing — 2026-12-07

The user verified the arrowhead-masking correction and authorized slice 3.
Native collapsible Appearance controls now contain all seven sliders: the
existing opacity/gap sliders, overall spacing (100–200%, initially 100%), state
diameter (28–64 model px, initially 32), requested state-name size (8–20px,
initially 12), and transition-label size (8–20px, initially 11). Fit view and
state selection remain outside the collapsible section. Font metrics limit
effective name size to fit the available circle width, with a visible applied
value and explanation; the requested value is retained across machine switches.

Size/font changes apply immediately. Overall spacing and vertical-gap changes
apply on release, and size release readjusts separation for the new diameter.
Position changes pause playback without resetting the step, preserve the
viewport and selection, and transform the original breadth-first positions
without accumulating drift. Overall spacing affects both axes, while vertical
gap remains a separate minimum row-clearance control. No automatic fit occurs.
All appearance inputs disable for suppressed diagrams; settings remain in
memory and are reapplied when rendering a different machine or stage.

The focused graph/export command passed (`4 passed`, 8.46 s) in the same
environment. New checks exercise smallest/largest state sizes and fonts at
both native window sizes, verify label-only bounding boxes fit inside nodes,
numeric outputs, expansion on both axes, unchanged edge identities/trace
selection/viewport, restoration without drift, selected-edge opacity, native
Appearance focus/overflow, deferred spacing, playback pause, suppression and
actual size/font reapplication across graph changes. Earlier graph-control and
export assertions still pass. No screenshots, full-suite run or manual keyboard
walkthrough. User visual review of slice 3 is pending; slice 4 is not implemented.

### Diagram QoL slice 4: zoom and final integration — 2026-12-07

After the user requested the final slice, +/− buttons were added inside the
diagram's lower-right corner, above the Cytoscape canvas. They change zoom by
1.25 and its reciprocal around the viewport centre, with native min/max zoom
0.01 and 4. Buttons disable at their respective limits and when the diagram is
suppressed, including after mouse-wheel zoom events. Fit view remains separate
and preserves appearance settings, state selection and the trace step. Closing
a document clears selected-state details, hover title and selected/active edge
classes together with trace state; static machine data and appearance controls
remain available without retaining document data in the graph.

In the same environment, the final focused command was:

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_graph_controls.py tests/test_phase3a_export.py tests/test_phase3b_bridge_and_ui.py -k 'not live_app and not interactive_launch and not interactive_sigint'
```

Result: `8 passed, 3 deselected`, 9.72 s. This includes all educational projection
checks, offline wrapper/vendor assertions, bridge allowlist and architecture
boundary checks, desktop-state inspection, and the screenshot-free WebView2
graph integration test. The three excluded launch/self-test cases were not run.
New assertions verify zoom-centre preservation, reciprocal zoom, min/max button
states, hit testing and lower-right positioning at both window sizes, programmatic
focus, whole-graph fitting, unchanged selection/trace/state positions, suppressed
graph recovery and document-close clearing. Earlier opacity, masking workaround,
direction/loop selection, size/font/spacing, persistence, stage mismatch and
profile-cleanup assertions still pass. `git diff --check` passed.

All four approved QoL slices are implemented. No screenshots, unfiltered full
suite or manual keyboard walkthrough were run. Final user visual and manual
keyboard acceptance remain pending; this does not establish collision-free
arrows or readability of every label in a fully fitted combined graph.

The user subsequently verified that all diagram QoL features work well, then
requested the combined machine as the startup selection. The frontend now
initializes COMBINED/minimized_dfa. The graph integration test verifies both
selectors and the rendered machine ID at startup (`1 passed`, 7.95 s); the
remaining graph-control assertions also pass. No screenshots or full-suite run.

### Trace-step arrow and label visibility — 2026-12-07

The user requested graph arrows and labels for bounded runtime trace steps,
including when opacity sliders are zero. Active recorded edges now override
baseline opacity, arrowhead shape and label opacity/background at z-index 2,
above selected-state edges at 1 and baseline edges at 0. Every step refreshes
visibility so previous edges return to the selected-state/slider policy. The
original grouped label and machine/stage guard remain; edge-less controller
events reveal no arrow. Hidden-content disclosures explain the trace exception.

The final focused graph/export/bridge command recorded for slice 4 passed
(`8 passed, 3 deselected`, 9.05 s) in the same environment. Added assertions
walk every event in the synthetic TIN finding trace with both opacity sliders
at zero, compare each active edge ID and full label with the actual engine
trace/projection, check opacity/shape/drawing priority, and ensure all other
edges return to zero while positions, zoom and pan remain unchanged. Edge-less
events have no active arrow. Updated selection and slider checks verify the
trace override alongside incoming/outgoing/loop selection; existing mismatch,
size/spacing, reset, zoom, startup selection and cleanup checks pass.
No screenshots or full-suite run. User visual acceptance of this follow-up
remains pending.

### Diagram QoL functional acceptance — 2026-12-07

The user reported that all diagram QoL features work well, and subsequently
verified the trace-step arrow/label reveal before requesting commit and push.
This is user functional/visual acceptance of the implemented controls, including
the additional visibility fixes and combined-machine startup default. Earlier
slice-specific pending-visual notes are superseded by this acceptance. A separate
manual keyboard/screen-reader walkthrough and the unfiltered full suite remain
unrecorded for this change. No agent screenshots were captured. Existing limits
remain: long chains are vertically oriented in breadth-first layout and full-fit
views do not guarantee readable labels or collision-free edges everywhere.

### Temporary state dragging slice 1 — 2026-12-08

States can be dragged temporarily. Each grab copies the current model position,
including applied spacing adjustments, into node-local scratch storage. Release
restores that position immediately and clears the temporary copy. Original
layout coordinates remain unchanged. No hint text, playback integration, or
selection changes were added in this slice.

Command: `.\.venv\Scripts\python.exe -m pytest -q tests/test_graph_controls.py tests/test_phase3a_export.py`.
Result: `4 passed`, 8.58 s, using Windows CPython 3.13.18, pytest 9.2.0,
pywebview 6.2.1 and vendored Cytoscape.js 3.35.0, with unchanged dependencies.
The WebView2 check invokes grab/drag/free events programmatically at both existing
window sizes and several node-size/spacing settings. Repeated drags move connected
edge midpoints and restore exact positions, base-layout coordinates, graph/trace
snapshots and viewport; temporary drag storage is cleared. Existing graph-control
and automaton-export checks also pass. Native mouse gestures, rendered arrow/label
clearance, release outside the graph and graph switching during a drag remain
unverified. No screenshots or full-suite run.

### Temporary state dragging slice 2 — 2026-12-08

The user verified that slice 1 works before authorizing slice 2. That acceptance
covers native dragging and return on release; it does not claim that all overlaps
are resolved. Grabbing a state now uses the existing playback-stop function,
leaving the trace step unchanged and playback paused after release. Selection
continues to use Cytoscape's tap event, which distinguishes clicks from drags;
no additional selection handler or hint text was needed.

Command: `.\.venv\Scripts\python.exe -m pytest -q tests/test_graph_controls.py tests/test_phase3a_export.py`.
Final result: `4 passed`, 8.73 s, in the same locked environment as slice 1.
New synthetic DOM mouse events target a canvas inside the WebView2 renderer and
exercise grab/move/release, exact restoration, preservation of selected-state
transitions, ordinary click selection and background panning. Existing zoom-button
and viewport checks also pass. A wait beyond the 350 ms playback interval confirms
the timer is cancelled and the trace step remains unchanged after release.
Initial test-input failures were corrected by targeting the canvas, refreshing
renderer bounds after scrolling, supplying the legacy left-button value and
sending two movement events to start background panning. These were test-fixture
changes; production code adds only the playback-stop call to the grab handler.
These inputs are synthetic, not OS-level mouse automation. No screenshots or
full-suite run; release outside the graph and graph switching during a drag
remain for slice 3.

### Temporary state dragging slice 3 — 2026-12-08

Added edge-case coverage without additional production code. Synthetic DOM mouse
input moves a state beyond the graph's left boundary and releases over the
surrounding page. The existing window-level listener restores the exact starting
position, clears grab/scratch state and preserves selected transitions and the
viewport. Existing repeated-drag checks still cover adjusted size/spacing values.

Mid-drag lifecycle checks exercise a stage-selector change, replacement of the
PHILSYS_PCN minimized graph with BIR_TIN, and explicit diagram suppression.
The old Cytoscape instance is destroyed; subsequent window-level move/release
events move neither its retired state nor the replacement graph, whose nodes
start without grab/drag scratch state. After suppression recovery, a fresh
renderer-driven drag restores normally. The test initially used the unsupported
pattern ID `TIN`; correcting the fixture to the catalog ID `BIR_TIN` resolved it.

Command: `.\.venv\Scripts\python.exe -m pytest -q tests/test_graph_controls.py tests/test_phase3a_export.py`.
Final result: `4 passed`, 9.45 s, in the same locked Windows/WebView2 environment
as slices 1–2. `git diff --check` passes. The tests send synthetic DOM events
through the renderer, not OS-level mouse input. Release outside the application
window, focus loss and touch input were not tested. No screenshots or full-suite
run; slice 1's user functional acceptance remains the recorded native-mouse
verification. No new dependency, UI text or production fallback was needed.

### Trace state dimming slice 1 — 2026-12-08

Added the initially unchecked "Dim states outside the current step" checkbox
below the trace playback buttons, reusing the existing native checkbox styling.
For the current matching trace step, a node-only Cytoscape class applies 8%
opacity to states other than the recorded source and destination. Both endpoints
remain at full opacity, and the destination keeps its existing gold highlight.
Unchecking removes the dimming immediately. The trace-step renderer refreshes
the class as it runs; a basic machine/stage guard avoids applying foreign state
IDs, and document clearing removes the class with trace decoration. Arrow/label
visibility policy and positions are unaffected. Broader lifecycle, playback and
interaction verification remain for slices 2–3.

Command: `.\.venv\Scripts\python.exe -m pytest -q tests/test_graph_controls.py tests/test_phase3a_export.py`.
Result: `4 passed`, 11.29 s, in the existing locked Windows CPython 3.13.18 /
pytest 9.2.0 / pywebview 6.2.1 / Cytoscape.js 3.35.0 environment. The added checks
toggle the checkbox on a synthetic BIR_TIN finding step at 1120×740 and 880×600,
verify endpoint/other-node opacity and gold destination, normal-opacity
restoration, panel placement, focus, label width, and unchanged edge styles,
positions, viewport and trace index. Existing graph/export tests also pass.

A local-only version of the same WebView2 check captured the synthetic UI at
both sizes using CoreWebView2 CapturePreviewAsync; it completed successfully
with temporary-profile cleanup. Rendered inspection confirms readable checkbox
placement at both sizes and the intended faint graph context at the larger,
two-column size. Captures are under ignored `local-data/trace-dimming-slice1/`;
no screenshot code or image is added to the tracked suite. No full-suite run.

### Trace state dimming slice 2 — 2026-12-08

The user verified slice 1 before authorizing this slice. Dimming follows the
shared trace-step renderer for Previous, Next, Reset, direct row selection and
Play/Pause. Machine/stage mismatches restore normal opacity; returning to the
matching graph reapplies the current step. The checkbox retains its checked
state across trace replacement, graph replacement/suppression, document close
and a subsequent document in the same UI session.

The remaining production gap was an empty trace replacing a nonempty trace:
renderTrace now removes old active-node/edge decoration, refreshes dimming and
updates edge visibility before disabling playback controls. Document clearing
already removes dimming; the test now closes a document while the matching
graph is actively dimmed, verifying full-opacity restoration without resetting
the checkbox preference.

Command: `.\.venv\Scripts\python.exe -m pytest -q tests/test_graph_controls.py tests/test_phase3a_export.py`.
Final result: `4 passed`, 10.52 s, in the same locked environment as slice 1.
New checks compare fully visible state IDs against the synthetic engine trace
for Next, Previous, final-row selection, Reset and an actual playback timer tick,
then pause playback and verify unchanged graph geometry/viewport. Empty-trace
and stage-mismatch fixtures verify opacity restoration with the checkbox still
checked; restoring the valid trace reapplies dimming. Existing graph-change,
suppression and close/reopen checks verify session preference and cleanup.
No new visual controls or styles were added, so slice 1's rendered inspection
remains applicable. No new screenshots or full-suite run. Detailed self-loop,
edge-less-event, dimmed-node interaction and arrow-control compatibility checks
remain for slice 3.

### Trace state dimming slice 3 — 2026-12-08

Completed compatibility coverage without additional production changes. With
dimming enabled, every event in the synthetic BIR_TIN finding trace is checked
against its recorded source/destination IDs; controller events without edge IDs
reveal no active arrow. A frontend-only single-event fixture references a real
self-loop from the projected combined graph, verifying one fully visible state
and the original loop edge/label at full opacity. This fixture verifies rendering,
not a newly observed engine execution.

The renderer mouse-input check explicitly targets a dimmed state and verifies
dragging, exact snap-back, preserved trace selection, outside-graph release and
ordinary click selection while the node remains at 8% opacity. A dimmed accepting
state still exposes hover details and works through the accessible state selector.
Existing selected-state transition checks, including a self-loop, and all five
arrow/label slider combinations at both window sizes now assert that the trace
endpoint dimming remains intact. Prior lifecycle and graph suppression/recovery
coverage continues to run with the checkbox enabled.

Command:
`.\.venv\Scripts\python.exe -m pytest -q tests/test_graph_controls.py tests/test_phase3a_export.py tests/test_phase3b_bridge_and_ui.py -k 'not live_app and not interactive_launch and not interactive_sigint'`.
Result: `8 passed, 3 deselected`, 12.70 s, in the same locked environment as
slices 1–2. `git diff --check` passes. The three excluded launch/self-test cases
and the full suite were not run. Mouse events are synthetic DOM input through
WebView2 rather than OS-level automation; no new screenshots were captured.

### Allo interface typography — 2026-12-08

Applied DESIGN.md's Allo selection: headings and existing semantic emphasis at
700, body/buttons/selectors at 400, and roundness fixed at `ROND=0`. Allo also
supplies canvas graph labels. Existing technical monospace roles and Noto Sans
export fonts remain. Allo covers the checked Latin characters and right arrow;
epsilon retains the documented system fallback.

The official Allo 1.2.4 archive is pinned by URL and checksum in
[asset provenance](../assets/vendor/allo/README.md). Its original TTF and full-axis
WOFF2 both caused NavigateToString to reject the embedded page. Using existing
authoring tools (Python 3.13.7, FontTools 4.63.0, Brotli 1.2.0) to fix only the
ROND axis at 0 produces a 299,156-byte WOFF2 retaining weight, optical size and
all glyphs. The documented recipe was rerun and produced byte-identical output.
The final direct HTML measures 970,684 UTF-8 bytes / 1,941,242 UTF-16LE bytes;
a regression check enforces the 2 MiB UTF-16 budget. No project dependency or
lock changes were made.

Allo's optical-size metrics exposed the previous linear state-label fitting
assumption: at the smallest node size, a label exceeded its intended margin by
one pixel. The fitter now measures at each candidate size. Existing minimum/
maximum node and font-size assertions verify the corrected fit. One interrupted
drag check failed transiently after the fit correction; added diagnostics, a
focused rerun, the rendered capture run and the final checks below all passed
without a drag behavior change.

Final command:
`.\.venv\Scripts\python.exe -m pytest -q tests/test_ui_fonts.py tests/test_graph_controls.py tests/test_phase3b_bridge_and_ui.py tests/test_phase3a_export.py -k 'not live_app and not interactive_launch and not interactive_sigint'`.
Result: `9 passed, 3 deselected`, 12.13 s, with the existing locked Windows
CPython 3.13.18 / pytest 9.2.0 / pywebview 6.2.1 environment. Checks verify the
embedded font bytes/license/checksum, no external runtime font resources, actual
font-face loading, 400/700 roles, roundness descriptors and computed DOM settings,
Allo graph labels, retained Consolas, graph controls and automaton export.

A local-only WebView2 capture run passed with profile cleanup. Rendered Review
and Automata views at 1120×740 and 880×600 confirm heading/body distinction,
readable controls and wrapping, and retained responsive layouts. Synthetic
captures are in ignored `local-data/allo-typeset/`. The final type detector reports
four existing Consolas warnings, explicitly explained by DESIGN.md's retained
technical monospace roles; no unexplained findings remain. No new screen-reader
walkthrough or full-suite run; the three launch/self-test cases above were
excluded. User visual acceptance of this font migration remains pending.

### Preview and diagram copy cleanup — 2026-12-08

Removed the source format/adapter/version prefix from Input Preview metadata,
the masking explanation beside Reviewable Findings and the internal machine/stage
badge in the trace header. Document counts remain. Graph counts now read
`127/127 nodes, 257/257 edges` for the current combined graph. Transition-table
counts read `Showing 500 of 1143 rows (maximum 500 displayed).` when capped;
complete tables use `Showing X of Y rows.` without a false maximum claim.
Backend adapter metadata, trace identity checks and display limits are unchanged.

Command:
`.\.venv\Scripts\python.exe -m pytest -q tests/test_graph_controls.py tests/test_docx_pdf_preview_ui.py tests/test_phase3b_bridge_and_ui.py -k 'not live_app and not interactive_launch and not interactive_sigint'`.
Result: `7 passed, 3 deselected`, 29.80 s, using the same locked environment as
the Allo migration. Existing live checks now verify capped/complete table wording,
graph count order, removed header notes and count-only Paste/PDF/DOCX metadata.
A local-only WebView2 capture run passed with profile cleanup; rendered graph
and table headers fit at 1120×740 and 880×600. Synthetic captures are under
ignored `local-data/ui-copy-cleanup/`. `git diff --check` passes. No full-suite
run; the three launch/self-test cases above were excluded.

### Runtime trace hierarchy — 2026-12-08

Reordered the trace panel to scope, playback controls, dimming, Trace steps and
Step details. The event count sits beside Trace steps. Native row buttons contain
one-based Step, Input and readable Action fields only; the detail grid contains
DFA transition, symbol class, controller transition, buffered characters,
accepting tags and source unit/offset. The selected row has aria-current="step";
its visibility is maintained by scrolling only the list beneath its sticky header.
The standalone character note was removed as requested. Dash values retain a
"No new input consumed" accessible label. Empty traces clear the detail values.
Engine action names, state IDs, raw-value privacy boundaries and bridge payloads
are unchanged; finding IDs remain alongside the relevant list action.

Command:
`.\.venv\Scripts\python.exe -m pytest -q tests/test_graph_controls.py tests/test_phase3b_bridge_and_ui.py tests/test_ui_fonts.py -k 'not live_app and not interactive_launch and not interactive_sigint'`.
Final result: `6 passed, 3 deselected`, 13.88 s, in the existing locked Windows
environment. Updated live checks compare selected-step details and list input/
action cells with synthetic engine events, including whitespace, non-BMP input,
controller-only events, self-loops and session clearing. Browser-dispatched Enter
selects a focused row and preserves page scroll. Checks at both window sizes cover
panel order, column labels, overflow bounds and active-row visibility. Existing
playback, graph selection/dragging, opacity, dimming and cleanup checks pass.
The initial keyboard harness was corrected to wait for the requested finding
trace and send Enter with its text payload. The layout detector reports no
findings; git diff --check passes.

The user requested that visual verification be left to them. Final visual
acceptance is pending their review, and no further captures or visual checks were
made after that request. Earlier local captures are in ignored
`local-data/trace-hierarchy/`; they are not evidence of final visual acceptance.
No full-suite run or assistive-technology walkthrough; three launch/self-test
cases remain excluded by the command above.
