# PrivataPH Architecture

- **Document version:** 1.2.0
- **Updated:** 2026-12-06; Phases 0–6 implemented and verified under Decision 026
- **Status:** Implemented and verified on Windows 11 x64 (`uv.lock` verified, measured `ApplicationLimits` active)
- **Purpose:** Describe the implemented architecture, module/bridge contracts, runtime stack, and measured operational limits.

The [PRD](PRD.md) owns product requirements and privacy obligations, and the [pattern catalog](PATTERN_CATALOG.md) owns identifier languages and policies. This document presents the current technical design; the [decision log](DECISIONS.md) preserves rationale and supersession history. It does not expand document coverage or change Decision 025: mask every selected format-and-boundary match, preserve all matching types, and use labels only to refine classification.

Implementation choices, dependency versions (`uv.lock`), and measured admission limits recorded in [TESTING.md](TESTING.md#measurement-record) are verified on Windows 11 x64 (`CPython 3.13.18`, Evergreen WebView2 `158.0.4370.61`).

## 1. Selection summary

| # | Previously unspecified area | Selected option | Reason |
| --- | --- | --- | --- |
| 1 | Desktop shell and bridge | **pywebview**, with a small explicit Python API exposed through `js_api` | Supplies a desktop window and the bridge without a separate application server. |
| 2 | Browser engine and platform | **Windows 11 x64**, explicit `edgechromium`, using an installed **Evergreen WebView2 runtime** | Supports the embedded desktop interface on a prepared demonstration machine without runtime bundling. |
| 3 | Frontend approach | **Plain HTML, CSS, and JavaScript**, with bundled scripts and a handwritten stylesheet | Meets the limited screen and interaction requirements without a frontend framework or Node build pipeline. |
| 4 | Python runtime | **Standard CPython 3.13.18 x64** | Verified on the prepared Windows 11 demonstration machine; use the ordinary build rather than the free-threaded variant. |
| 5 | Dependency versions | The **verified pins in section 3** and tested `uv.lock` | Records the environment used by the synthetic verification suites; compatibility claims remain limited to that environment. |
| 6 | Resource and display limits | **Measured admission limits before the final demonstration**, with explicit display caps in section 4 | Keeps numeric safety claims grounded in fixtures rather than guesses. |
| 7 | Automata rendering | **Cytoscape.js**, initially its built-in `breadthfirst` layout with stable input order | Provides graph drawing, automatic placement, arrows, labels, and state styling with one bundled library. |
| 8 | Interface workflow | One window with **Review** and **Automata** tabs; input and export controls stay visible | Keeps the practical workflow and required academic explanation easy to reach. |
| 9 | Background operations | Standard-library **`ThreadPoolExecutor(max_workers=1)`**, cooperative cancellation with **`threading.Event`**, and a session-generation token | Implements one active operation without introducing another core process or async framework. |
| 10 | Preprocessing | Format-specific adapters producing the specified **`NormalizedDocument`**, using the conservative rules in section 6 | Reuses one recognition and masking core across every supported format. |
| 11 | YAML loading and validation | **PyYAML `SafeLoader`**, duplicate-key rejection, and explicit Python validation | Meets the small fixed catalog contract without another schema framework. |
| 12 | Internal records and bridge API | **Frozen dataclasses**, immutable collections, explicit JSON-compatible view records, and the operations in section 7 | Keeps compiler stages typed while limiting serialization to the actual UI boundary. |
| 13 | TXT conventions | Strict UTF-8 input with an optional leading BOM; **UTF-8 output without BOM and LF newlines** | Gives deterministic output and simple cross-platform fixtures. |
| 14 | PDF presentation | **ReportLab Platypus**, **A4 portrait**, **20 mm margins**, bundled static **Noto Sans Regular and Bold**, **11 pt body text with 15 pt leading** | Produces a readable document without reconstructing the original layout. |
| 15 | Export comparison | Exact TXT comparison; reopened PDF/DOCX comparison allowing only **whitespace differences**, followed by rescanning | Checks generated text sequence; DOCX also requires expected package parts and well-formed XML. |
| 16 | Testing and fixtures | **pytest**, **Hypothesis** for selected controller properties, checked-in synthetic fixtures, and a small manual demonstration smoke checklist | Gives strong evidence for the formal core with limited UI automation. |

## 2. Desktop and educational interface

### Local assets and runtime

Use `create_window(html=..., js_api=...)`. Assemble the HTML from trusted bundled interface assets, including the local Cytoscape distribution, with CSS and scripts inlined. Keep document content out of that HTML assembly; supply it later as structured data and render it using text nodes or `textContent`.

Start pywebview with `gui='edgechromium'`, `http_server=False`, and `private_mode=True`. Do not use a relative-path URL: pywebview automatically starts an HTTP server for that loading mode. Direct HTML loading and the bridge are documented in the [pywebview usage guide](https://pywebview.flowrl.com/guide/usage.html).

Use the installed Evergreen WebView2 runtime on the prepared demonstration machine. `edgechromium` is pywebview's renderer name for WebView2; it does not mean opening the Edge browser. Do not bundle a Fixed Version runtime or require `WEBVIEW2_RUNTIME_PATH` for the demonstration. If WebView2 is unavailable, report the missing prerequisite rather than falling back to an older renderer. Install prerequisites during preparation, then verify that the document workflow runs offline. See [Microsoft's runtime distribution options](https://learn.microsoft.com/en-us/microsoft-edge/webview2/concepts/evergreen-vs-fixed-version).

The initial supported platform is Windows 11 x64. Treat Windows 10 as untested rather than promising it. Record the installed runtime version for each demonstration rehearsal; the shared runtime is not an application-pinned bundle. Use an operation-owned temporary browser profile, clear document UI state on session termination, and clean the profile after the browser closes on handled exit. Private mode is not a forensic-erasure guarantee. Verify the no-document-persistence contract in the running app.

### Screens and playback

- **Review:** paste or select a file, run analysis, inspect warnings and findings, and compare input with sanitized logical text. DOCX imports automatically request an original-page preview through desktop Word; PDF imports use their analyzed source snapshot directly. The shared viewer displays one in-memory PDF page image at a time, fit to width, with Previous/Next and mapped/unmapped counts. PDF PNGs include translucent yellow highlights for verified findings, including supported line wraps; uncertain findings remain unmapped. Extracted text retains exact logical highlights and paragraph/table structure as an accessible fallback; the sanitized logical preview remains separate. Missing Word, unsupported content or preview failure leaves text available without changing review/export gates. Paste/TXT retain their text previews. F2 text/page navigation is implemented as described below; user functional acceptance is recorded in TESTING.md.
- **Automata:** the combined minimized DFA is selected at startup. Select a catalog pattern and view its expression, epsilon-NFA, DFA, minimized DFA, transformation summaries, transition table, and bounded execution trace.
- **Trace controls:** Previous, Next, Play/Pause, and Reset. Replay the Python engine's recorded events locally in JavaScript. Keep graph positions fixed during playback and highlight the current state and transition. For a matching machine/stage, the current recorded DFA edge and its full grouped label are revealed at full opacity above selected-state edges, regardless of visibility sliders. Previous edges return to the selected-state/slider policy; controller events without an edge do not invent a transition. An initially unchecked checkbox in the trace panel dims states outside the current step to 8% opacity, preserving both recorded endpoints at full opacity and the destination's gold highlight. This affects node bodies and labels; arrows retain their existing visibility policy.
- **Diagram controls (F3):** State IDs appear inside nodes; hover and an accessible state selector expose full accepting tags and start/dead details. Selecting a state reveals its direct incoming/outgoing transitions and self-loops, with trace color taking priority. Native collapsible Appearance controls adjust arrow/text opacity independently, overall spacing, vertical gap, node diameter and label sizes. Position changes pause playback without resetting its step, and preserve the viewport. Grabbing a state pauses playback; temporary dragging preserves state selection, and release immediately restores its position from the start of the grab, including spacing adjustments. Settings remain in memory across machine changes; state selection clears on machine/stage change or document close. Lower-right +/− buttons zoom about the viewport centre; Fit view frames the graph separately. These controls affect presentation only, preserve actual machine/trace identities and the existing suppression policy, and are disabled when no diagram is available. Automated evidence and remaining visual/manual keyboard acceptance are recorded in TESTING.md.
- **Finding navigation (F2):** Show in text switches to extracted input, scrolls to the existing exact finding mark, and focuses it. PDF/DOCX rows also offer Jump to page, which opens the original-page preview at the finding's first physical page and focuses the viewer. Page actions are disabled with a visible reason during loading, on preview failure, or without a reliable page target; text navigation remains available. The active passage has an outline, its table row has an Active label, and a preview status identifies the finding without claiming an individually selected PNG highlight. Selection is session-only, clears with document UI state, and rejects stale-generation actions. It does not change detection, masking, confirmation, warning acknowledgements, or export gates. The user verified navigation and the repaired DOCX table behavior on 2026-12-07; a separate manual keyboard walkthrough was not recorded. See [current acceptance](TESTING.md#current-preview-acceptance-and-retained-limits).
- **Finding labels:** show every accepting type as a possible format match and show any specific supported classification separately. Findings are read-only; the initial review screen does not introduce a control for unmasking accepted matches.
- **Export:** show the review view, require explicit confirmation and required warning acknowledgements, then let Python present the destination dialog. A blocking warning keeps export disabled.

The runtime trace panel presents scope and playback controls, the dimming option,
a Step/Input/Action list, then a separate selected-step detail grid. The list owns
step numbers, consumed input and actions; the details own DFA/symbol/controller
transitions, buffer length, accepting tags and source location. Native row buttons
support keyboard selection, and playback keeps the active row visible by scrolling
only the list. No explanatory paragraph separates the list from the details.

Use visible text labels, keyboard-operable controls, and symbols or text in addition to color. Display progress by stage and available counts; do not invent completion percentages for opaque parser calls.

Cytoscape renders graph data produced by Python. It does not construct the academic automata or perform recognition. Bind each trace to its actual machine and state IDs; never relabel combined-machine states as if they belonged to an independently compiled selected-pattern graph. When a combined graph is too large, show its bounded table/summary. [Cytoscape.js documentation](https://js.cytoscape.org/)

## 3. Runtime and dependency versions

Use the selected `pyproject.toml` / `uv.lock` approach. Phase 0 created minimal `pyproject.toml`, `.python-version`, and an initially provisional `uv.lock`, subsequently promoted after compatibility checks, on Windows 11 x64 using **uv 0.13.9** and uv-managed **CPython 3.13.18 x64** (standard non-freethreaded build). Python `3.13` (PEP 719) is in `security` status (end-of-life `2029-10`), and `3.13.18` is source-only on the official [release index](https://www.python.org/downloads/source/), so Windows x64 binaries are obtained through uv's managed Python distribution. See the [version-status page](https://devguide.python.org/versions/) and [Phase 0 verification record](IMPLEMENTATION_PLAN.md#phase-0-verification-record-2026-12-06) for exact resolved versions.

The following pins were resolved in Phase 0 and verified across Phases 0–6 on Windows 11 x64 (Evergreen WebView2 `158.0.4370.61`, `CPython 3.13.18 x64`, `uv.lock` SHA-256 `3c4eddf81d20cf796fc71906ded0c734d9bb9b2d5a98ad9b8dc7623f17366688`). Vendored `Cytoscape.js 3.35.0` and static `Noto Sans 2.015` Regular/Bold TTF files (with licenses) are stored under `assets/vendor/`.

| Package or asset | Verified version in the recorded Phase 0–6 environment | Role / source |
| --- | --- | --- |
| pywebview | 6.2.1 | [Desktop window and bridge](https://pypi.org/project/pywebview/6.2.1/) |
| pdfplumber | 0.11.11 | [PDF extraction](https://pypi.org/project/pdfplumber/0.11.11/) |
| pypdf | 7.1.1 | [PDF eligibility checks and output inspection](https://pypi.org/project/pypdf/7.1.1/) |
| docx2python | 3.7.2 | [DOCX reading](https://pypi.org/project/docx2python/3.7.2/) |
| lxml | 6.1.3 | [Narrow OOXML coverage checks and regenerated DOCX construction/validation](https://pypi.org/project/lxml/6.1.3/) |
| ReportLab | 5.1.0 | [Sanitized PDF generation](https://pypi.org/project/reportlab/5.1.0/) |
| PyYAML | 6.0.4 | [Catalog loading](https://pypi.org/project/PyYAML/6.0.4/) |
| pytest | 9.2.0 | [Development/test only](https://pypi.org/project/pytest/9.2.0/) |
| Hypothesis | 6.170.17 | [Development/test only](https://pypi.org/project/hypothesis/6.170.17/) |
| uv | 0.13.9 | [Development/build only](https://pypi.org/project/uv/0.13.9/) |
| Cytoscape.js | 3.35.0 | [Bundled JavaScript distribution](https://github.com/cytoscape/cytoscape.js/releases/tag/v3.35.0) |
| Noto Sans | 2.015 | [Bundled static Regular/Bold TTF files and license](https://github.com/notofonts/latin-greek-cyrillic/releases/tag/NotoSans-v2.015) |

The checked-in lock includes resolved transitive dependencies, including Python.NET, and passed import, UI, and fixture checks. For future updates, let uv resolve transitive dependencies and validate the resulting lock with the relevant checks before committing it. Packaging checks are not a prerequisite; do not hand-pin transitive packages independently. Use `uv sync --locked` for repeatable development and demonstration setup. [uv locking documentation](https://docs.astral.sh/uv/concepts/projects/sync/)

Vendor the released Cytoscape script and font files with their license notices and source versions. Use the released JavaScript directly; a Node package manager is unnecessary for this frontend. The tested lock and recorded installed WebView2 version define the demonstration evidence; the table records those versions, not compatibility with every environment. PyInstaller and its build configuration are optional future packaging work, not demonstration dependencies.

The interface uses a locally embedded [Allo 1.2.4 font](../assets/vendor/allo/README.md)
with roundness fixed at 0, variable weights 400/700 and automatic optical size.
The WOFF2 derivative keeps direct HTML within WebView2's navigation-size limit.
Technical monospace styles and Noto Sans document-export fonts are unchanged.

## 4. Limits and responsiveness

### Display policy

Choose the following initial presentation caps. They affect educational views, not the completeness of document analysis:

| View | Initial cap | Behavior above the cap |
| --- | --- | --- |
| Automaton diagram | 150 states and 450 grouped edges | Show counts and a bounded transition-table view instead of a misleading partial graph. |
| Transition table | 500 rows | Show a deterministic slice with explicit truncation metadata. |
| Selected runtime trace | 1,000 events | Stop recording additional display events, report truncation, and continue complete analysis. |

Always return `shown_count`, `truncated`, and `total_count` when cheaply available. These are initial UI choices requiring readability checks, not measured performance ceilings. If full document review cannot fit the measured review-display limit, reject the operation visibly; do not silently omit findings from a purportedly complete review.

### Processing limits

Preflight admission checks and cooperative runtime checkpoints are configured in `ApplicationLimits` (`privataph/application/limits.py`, `is_measured=True`) and benchmarked in [TESTING.md](TESTING.md#measurement-record) on Windows 11 x64 (`CPython 3.13.18`, `15.29 GiB` RAM, Ryzen AI 7 350):

| Limit field | Measured bound | Enforcement point & measured peak |
| --- | --- | --- |
| `max_source_bytes` / `max_paste_chars` | `5 MiB` (`5,242,880 B`) / `500,000` chars | Preflight before parsing/submitting (`0.12–0.13 ms` rejection; `500k` TXT `897.8 ms`, `80.33 MiB` peak RSS). |
| `max_docx_zip_members` / `max_docx_expanded_bytes` | `500` members / `15 MiB` (`15,728,640 B`) | Preflight ZIP header & bounded streaming read (`13.82–15.12 ms` rejection). |
| `max_pdf_pages` / `max_pdf_objects` | `50` pages / `25,000` xref objects | `pypdf` eligibility inspection (`50`p PDF `1,630.8 ms`, `192.93 MiB` peak RSS with `page.flush_cache()`). |
| `max_extracted_chars` / `max_units` / `max_findings` | `500,000` chars / `10,000` units / `5,000` findings | Adapter & engine loops; exceeding any cap rejects visibly without partial results (`10k`-unit DOCX `1,432.1 ms`, `119.79 MiB` peak RSS). |
| `max_processing_seconds` | `30.0 s` | Monotonic deadline checks at adapter checkpoints and every 1,024 DFA steps. |

Note: An in-process thread cannot interrupt a single third-party library call mid-execution, so cancellation and timeouts remain cooperative at page, unit, and 1,024-step checkpoints (`25.8 ms` measured cancel-to-`IDLE` turnaround on a 50-page PDF).

Use one executor worker and one active operation. Poll bounded operation status every 250 ms while busy. Cancel sets an event and invalidates the session generation; late results are discarded. Permit another operation only after the old worker has finished cleanup. Recheck cancellation, review state, and session identity immediately before publishing output. The standard library supplies the [executor](https://docs.python.org/3/library/concurrent.futures.html#threadpoolexecutor); cancellation of a running call remains cooperative.

## 5. Catalog and data contracts

Use a small subclass of PyYAML's `SafeLoader` to reject duplicate keys. Reject YAML aliases, merge keys, unknown fields, duplicate IDs, invalid enum values, and invalid references. Use explicit checks and frozen dataclasses for this fixed schema; do not add a general validation framework. [PyYAML documentation](https://pyyaml.org/wiki/PyYAMLDocumentation)

The catalog root contains `schema_version`, `catalog_version`, and `patterns`. Each pattern contains `id`, `priority`, `boundary_policy`, `normalizer`, `mask_policy`, `redaction_requirement`, `context_labels`, `sources`, `review_date`, and `variants`. Each variant contains `id`, `expression`, `classification_requirement`, and `max_display_length`. Keeping classification on the variant supports the catalog's grouped-versus-compact rules without an override system. Compute maximum length from the parsed expression and reject a mismatched declared length. Require initial redaction requirements to be `FORMAT_SUFFICIENT`.

Keep the documented expression language and implement it with a small hand-written recursive-descent parser. Use JSON-style escapes inside quoted literals, precedence of repetition before concatenation before alternation, and canonical state traversal. Do not delegate recognition to a platform regex engine. Apply named identifier normalization only after lexical acceptance; preprocessing must not strip separators or rewrite digits to manufacture a match.

Use `@dataclass(frozen=True)` records, tuples, and frozensets internally. Preserve the distinct compiler stages required by Decision 012. Frozen dataclasses alone do not freeze nested lists or dictionaries; construction must copy and freeze their contents. Emit explicit dictionaries/lists only at the bridge boundary. [Python dataclasses](https://docs.python.org/3/library/dataclasses.html)

Minimum shared records are:

| Record | Required content |
| --- | --- |
| NormalizedDocument | Session generation, format and adapter identity, ordered units, structural boundaries, optional relationships, and warnings. |
| TextUnit | Stable unit ID, kind, text, source anchors, and soft-join records. |
| Finding | Finding/unit IDs, `[start, end)`, complete pattern/variant tags, classification, evidence codes, and mask. |
| Warning | Stable code, severity, safe message, and affected unit/anchor references when available. |
| SanitizedDocument | Redacted units and safe output structure; no original parser object or source bytes. |
| OperationStatus | Generation, state, stage, available counts, cancellation state, and safe errors. |
| AutomatonView / TraceView | Machine identity, stable state/transition IDs, safe event metadata, and explicit truncation counts. |

Offsets are zero-based Unicode code-point offsets within a logical unit. JavaScript converts them explicitly when interacting with APIs using UTF-16 indices. Test a non-BMP character before an identifier so highlight positions cannot silently drift. Document-derived trace records use symbol classes, positions, state IDs, tag sets, and action names rather than raw matched characters. Raw text belongs only in session-scoped UI review surfaces. The findings table derives matched text from each unit's existing text and UTF-16 span offsets. The live runtime-trace consumed-character column derives characters from the active review units and code-point event positions, without adding raw values to trace records or bridge/export payloads. It shows no new character for controller-only events (acceptance, mask emission, suffix reprocessing and buffered literal flushing); only HOLD and q0 literal-consumption events display a character. Clear these UI values with the session and reject trace responses from older generations. Use synthetic inputs for demonstrations that show actual candidate values.

## 6. Preprocessing and output rules

### Common input contract

- **Paste/TXT:** normalize CRLF and CR to LF. Decode TXT strictly as UTF-8, accepting an optional leading UTF-8 BOM. Preserve other characters, spaces, punctuation, and explicit line boundaries. Do not apply compatibility normalization to turn Unicode lookalikes into supported ASCII digits.
- **DOCX:** concatenate formatting runs within each supported body paragraph or ordinary table cell, retain document order, and create hard boundaries between units. Use `docx2python` records for extraction and narrow `lxml`/ZIP inspection for coverage. Configure custom XML inspection without entity resolution or network access. Emit only the approved adjacent label-cell relationship; do not flatten neighboring cells into one identifier.
- **PDF:** use `pdfplumber` character/word positions for upright, ordinary single-column text. Start with its documented 3-point x/y text tolerances and fixture-test them. Retain page anchors. Use `pypdf` for eligibility checks. Reject encrypted, form-bearing, materially rotated, image-only, and uncertain reading-order inputs under the accepted coverage rules.
- **Visual wraps:** reconstruct continuation only within a supported logical block using an explicit fixture-backed geometry rule. Do not delete every extracted newline. If a potentially relevant split or unexamined region cannot be interpreted reliably, issue `BLOCKING`; a coarse navigation anchor alone may be `ACKNOWLEDGEABLE`.

PDF coordinates and extension names are not proof of trustworthy reading order. The selected method is conservative admission against a tested document profile, not a claim that every problematic PDF can be detected automatically. Numeric geometry thresholds beyond the initial library tolerances must be established by fixtures. [pdfplumber extraction controls](https://github.com/jsvine/pdfplumber#extracting-text)

### Export

Generate TXT as UTF-8 without BOM, use LF between logical text lines, tabs between cells in a table row, and a blank line between paragraphs or page-separated blocks. Preserve meaningful in-unit whitespace and the presence of a final empty logical line; do not add or remove a final newline merely as a save convention. Test the exact serialization from known units.

Generate PDF with the summary's A4/font settings. Flow paragraphs and ordinary tables into new pages. Escape source text before passing it to ReportLab's markup-aware paragraph API. Disable discretionary hyphenation and automatic ligature substitution where they would change extractable text. Wrap long tokens visually without inserting or deleting non-whitespace characters. If the layout engine cannot preserve the logical content, fail PDF export and allow TXT export after the same review preconditions.

Bundle the static Noto Sans Regular/Bold files and their OFL notice. Check font coverage for every non-whitespace character before generation. A missing glyph or unsupported script-rendering requirement must block PDF export with an explanation; never replace text silently with a box or question mark. TXT remains available. A Unicode-capable font does not imply support for every script.

Generate DOCX from validated `SanitizedDocument` only (`privataph/exporters/docx_exporter.py`), building a fresh minimal OOXML package with sanitized paragraphs and ordinary tables. Copy no source metadata, annotations, revisions, headers, footers, comments, embedded images, or attachments; fixed application-generated metadata is permitted. Verify expected package parts and well-formed XML, then use `docx2python` to compare reopened text with sanitized logical content after line-ending normalization and Unicode-whitespace removal only. Require zero actionable rescan hits before atomic publication. Invalid XML characters or failed verification block that export; TXT fallback remains available. This regenerated output is accepted by [Decision 027](DECISIONS.md#decision-027-regenerated-sanitized-docx-output); editing the original container and exact source-layout preservation remain excluded.

For verification, compare TXT exactly with expected serialized sanitized text. For PDF, extract text with `pypdf`, normalize line endings, remove Unicode whitespace from both expected and extracted text, and require the resulting code-point sequences to be identical. Do not case-fold, strip punctuation, normalize digits, or discard arbitrary control characters. Then rescan the extracted text with the same generated recognizer and require no actionable identifiers. Whitespace-insensitive comparison verifies content sequence only; fixture checks separately verify readable paragraphs, tables, and pagination. Keep temporary output, human review, destination safety, and atomic publication from Decision 016.

## 7. Bridge operations

Expose only these application operations through one dedicated API object. Other Python helpers and filesystem access stay private. Every document-scoped request carries the current generation; validate arguments and reject stale generations on the Python side.

| Operation | Purpose |
| --- | --- |
| `catalog_summary()` | Return available pattern IDs and safe display metadata. |
| `open_file()` | Ask Python to display the native file dialog, then start import/analysis. |
| `submit_text(text)` | Start the same workflow for pasted input. |
| `operation_status(generation)` | Return bounded progress/state/error records for the active operation, including an independent service-level `preview_cleanup_error`. |
| `review(generation)` | Return complete admitted review content, findings, and warnings. |
| `docx_preview(generation, start=False)` | Request or poll optional DOCX/PDF page preparation; return safe source-format/state/count/error metadata and finding-ID/page-index targets. Existing name retained for both formats. |
| `docx_preview_page(generation, page_index)` | Return one bounded in-memory PNG data URL for the active preview; reject invalid pages and stale sessions. |
| `automaton_view(pattern_id, stage)` | Return a bounded view of a catalog-generated machine. |
| `trace(generation, finding_id)` | Return a bounded privacy-safe trace for a selected finding. |
| `confirm_review(generation, acknowledged_warning_codes)` | Record explicit user confirmation and verify every required acknowledgement. |
| `export(generation, format)` | Ask Python to select the destination, then accept verified export on the single worker after its preconditions pass. |
| `cancel(generation)` / `close_document(generation)` | Invalidate the session, cancel cooperatively where necessary, and clear its state on handled completion. |

Mutating operation requests return an accepted generation/state promptly; long work runs on the single worker. Use simple result envelopes containing `ok`, `generation` where applicable, `data`, and a safe `error` code/message on failure. UI code does not receive source paths, original file bytes, parser objects, arbitrary Python evaluation, or unrestricted filesystem methods. Apply the existing safe-diagnostic policy to caught bridge errors rather than exposing raw exception strings.

After the native destination/overwrite dialogs, export returns `BUSY` with stage
`EXPORTING`; it does not return a completed receipt. Poll `operation_status` for
`VERIFYING` during the output rescan, then `READY` / `EXPORTED` with a safe
`receipt`. Each export attempt clears the previous receipt and error. Export
failure returns `READY` / `FAILED` with a safe error and no receipt, retaining the
reviewed content and confirmation so another format, including TXT fallback,
remains available. Dialog cancellation returns `cancelled: true` without starting
a worker. Other import/analysis/export requests are rejected while the worker is
active, including cancellation cleanup. Cancel or close invalidates the generation,
clears session state, and reports `CANCELLING` until the worker cleans up; no receipt
from the invalidated generation is returned. Cancellation remains cooperative at
worker, rescan, and pre-publication checkpoints; a third-party call already running
finishes before its next checkpoint.


## 8. System structure and formal core

The application is a layered modular monolith: one Python application process
with a bundled web interface. Dependencies point toward a UI-independent core.
The logical package boundaries below are implemented under `privataph/`.

| Module | Responsibility | Dependency boundary |
| --- | --- | --- |
| `catalog` | Safe loading, schema, policies, version and identity. | No document, UI, bridge, or application-service imports. |
| `automata` | Expression parsing, finite-length analysis, immutable stages, compilation and equivalence. | No document libraries or UI dependencies. |
| `engine` | Scanning, context, classification, masking, safe traces. | Consumes normalized contracts and compiled catalog, never parser or UI objects. |
| `documents` | Normalized units, anchors, relationships, warnings, concrete importers. | Adapters own parsing libraries; no identifier recognition inside adapters. |
| `exporters` | TXT and regenerated PDF/DOCX generation and verification. | Accept only `SanitizedDocument`; no original parser object or source container. |
| `application` | Orchestration, worker, session, cancellation, safe failures, review and publication. | Coordinates public module contracts. |
| `bridge` | Allowlisted request/result projections for the interface. | No arbitrary evaluation, Python objects, or unrestricted filesystem access. |

The `documents` package exports shared records and Paste/TXT helpers without
loading PDF/DOCX libraries. Application consumers import concrete PDF/DOCX adapters
from `privataph.documents.pdf_adapter` and `privataph.documents.docx_adapter`;
their importer functions, constants, and configuration types are not re-exported
from the package root. Importing the engine and exercising core recognition must
not load either adapter or its parser libraries.

```text
Bundled UI -> allowlisted bridge -> application services
                                       |
       catalog -> automata             |
                     |                 |
Source -> documents -> engine -> SanitizedDocument -> exporters -> verified output
                        |
                 review / safe views
```

Python owns file dialogs, paths, and I/O. Only the review content and explicit
safe view records needed by the UI cross the bridge. External exceptions are
translated at adapter boundaries; raw exception strings do not reach users.
Avoid a general miscellaneous models/utilities package. The contract details and
rationale are preserved in [Decision 013](DECISIONS.md#decision-013-layered-modular-monolith-with-explicit-contracts).

### Formal pipeline

The executable recognizer is generated through one inspectable compiler-style pipeline:

```text
Versioned pattern specifications
        ↓ parse
Regular-expression syntax trees
        ↓ Thompson construction
Tagged ε-NFA
        ↓ subset construction
Tagged DFA
        ↓ dead-state completion
Minimized tagged DFA
        ↓ bounded output controller
Deterministic whole-input redaction transducer
```

The application must expose a compact educational walkthrough for one selected pattern: its regular expression, Thompson ε-NFA, determinized DFA, minimized DFA, representative transition data, a summary of subset construction and minimization, and a bounded step-by-step runtime trace. Full combined-catalog graphs, complete subset inventories, full table-filling matrices, and interactive provenance overlays are not required in the initial interface. Recognition must still use the generated automata rather than a platform regular-expression engine.

### Whole-input runtime

The runtime is a deterministic subsequential transducer implemented as a compact Mealy-style controller over the minimized tagged DFA. The initial API receives one complete normalized document in memory and processes it from start to end, delaying output in a bounded candidate buffer until the machine can determine whether characters form an identifier.

The scanner uses longest accepted prefix, then an explicit priority rule for equal-length lexical matches. A boundary or end-of-input finalizes a candidate. Every selected span satisfying a supported identifier format and its boundary rules emits `[REDACTED]`, regardless of whether a label is present or classification is resolved. Rejected candidates are flushed unchanged and any suffix is reconsidered. The resolver preserves every accepting tag and uses available context only to refine the reported classification. A resumable chunked-input API and chunk-independence guarantee are deferred; this does not change the generated automata or the deterministic whole-input result.

Only patterns with bounded maximum length may enter the initial catalog. Raw candidate text and matched values must not be written to ordinary logs or exported trace metadata.

### Stage and boundary contracts

Every compiler stage is immutable, validated, and canonically ordered. Preserve
separate expression, tagged NFA, determinized DFA, completed DFA, minimized DFA,
and scanner-controller representations. Observable equivalence compares the
complete accepting pattern/variant tag set, not just acceptance or the priority
winner. Preserve explanatory provenance without preventing valid semantic merges.
Context automata remain separate from identifier-DFA state equivalence.

`NUM_BOUNDARY` observes adjacent ASCII digits, start/end, or structural events;
boundary characters are not masked. Hard authored line/paragraph, page, cell,
and row boundaries must not manufacture a cross-boundary identifier. A justified
visual-wrap continuation is different from a hard break. Normalize named
identifier values only after lexical acceptance.

An inline approved label must precede the value in the same logical unit, ending
no more than 16 normalized character positions before the value. Only horizontal
whitespace and `:`, `-`, `=`, `#` may intervene. Conflicting labels cannot be resolved
by proximity alone. Structured context is limited to `ADJACENT_TABLE_LABEL`.
The [catalog](PATTERN_CATALOG.md) owns lexical forms and classification policies;
[Decisions 009–014](DECISIONS.md#decision-009-versioned-yaml-catalog-with-a-restricted-regular-language-syntax)
preserve the detailed language, context, and normalized-model contracts.

## 9. Session, export transaction, and demonstration setup

Keep one generation-scoped, memory-first document session and no browser storage
of document-derived content. A close, replacement, cancellation, or handled failure
invalidates old results and clears state after worker cleanup. No reversal maps,
document-derived caches, raw-content telemetry, or ordinary raw-value diagnostics
are permitted. Library-required temporary state is operation-owned and cleaned
on handled exits. Cleanup after abnormal process termination and forensic erasure
are not guaranteed; see [Decision 017](DECISIONS.md#decision-017-ephemeral-memory-first-privacy-lifecycle).

DOCX import captures one bounded read-only byte snapshot and normalizes those
same bytes. After successful analysis, the service retains the snapshot privately
for original-page conversion; it is not included in bridge
review/status records or sanitized exporters. Session invalidation clears it,
and canceled/closed imports cannot publish it. `import_docx_file` retains its
existing caller contract through the shared bounded reader.

The original-content adapter in `privataph/previews/docx_preview.py`
uses `word_preview.ps1` for bounded conversion and range verification. It returns
PDF bytes and mapped/unmapped finding IDs after owned-file and history cleanup;
it is separate from sanitized exporters. The service schedules it on the existing
worker with its own cancellation event and keeps only active-session PDF bytes.
Preview preparation does not change document readiness or review confirmation;
export interrupts a pending preview before using the same worker. Close/cancel
reports CANCELLING until preview cleanup completes, and reports cleanup failure.
`PREVIEW_CLEANUP_FAILED` is also retained independently of document generation
and operation state. The preview worker records this safe error even when its
content result is stale after export or replacement. `operation_status` exposes
it through `preview_cleanup_error` without replacing an operation error or export
receipt. A separate persistent alert survives document replacement/closure and
ordinary error clearing. It remains for the service lifetime; successful work on
another document cannot prove the earlier cleanup succeeded. No stale document
content or preview is restored, and review/export gates are unchanged.
Page rasterization uses the same worker with bounded dimensions (1000px width,
4096px height and approximately four million pixels), no multi-page cache, and
generation checks before and after rendering. The UI retains only the current
image and clears its source on replacement/closure. Late results cannot restore
a closed preview.
The supervisor stops only its own helper and PID/start-time-verified Word instance.
Source byte/page/output limits, cancellation and safe diagnostic errors are enforced.
For table findings, Python checks the captured OOXML table shapes against the
analyzed structure and adds collision-free bookmarks around the affected source
cell paragraphs in an operation-owned conversion copy. Existing ZIP parts and
paragraph content are preserved; the admitted source snapshot and input file are
unchanged. The copy stays within the existing source/member/expanded-size bounds.
Word resolves these bookmarks instead of table indices, so adjacent source tables
can merge without losing cell identity. Exact paragraph text, hard-break handling
and UTF-16 finding-range verification still precede highlighting and page lookup.
Missing bookmarks or mismatched text leave the finding unmapped rather than
searching for an identical value elsewhere. Conversion-copy files use the existing
cleanup path and never feed sanitized exporters. DOCX blocking-coverage documents
use the existing fallback.

The session preview also retains immutable finding-ID/physical-page pairs.
PDF targets reuse consistent in-range finding page anchors independently of
exact highlight geometry. The Word helper duplicates each verified DOCX finding
range, collapses it to its start, and reads `wdActiveEndPageNumber` (zero-based
after conversion), ignoring adjusted page-number labels. A failed page lookup
omits only that target. The supervisor validates target IDs against mapped IDs
and checks integer page bounds. Existing `docx_preview` metadata exposes only
the finding-ID-to-page-index map as `finding_pages`, alongside counts/status;
no geometry or raw content is added to that response. Page navigation reuses
the existing image loader, generation/version guards, cancellation and cleanup.
Switching to text while an image loads does not restore the page view or focus.

PDF import likewise captures one bounded read-only snapshot through
`read_pdf_file_bytes`, normalizes it with `import_pdf_bytes`, and retains it only
after successful analysis. `prepare_pdf_preview` uses these admitted bytes
unchanged, counts all pages (including pages without extracted units), and skips
Word entirely. It reuses the existing preview record, bridge methods, worker,
renderer and UI lifecycle. PDF anchors remain line-level `REGION` boxes; the
preview derives verified finding geometry separately. Every finding remains
highlighted in Extracted text. Rendering unexamined images or annotations does not
extend detection coverage or clear warnings/export gates. Preparation or render
failure preserves the text fallback and review state.

PDF highlight mapping retains verified line rectangles privately
in the session preview. `previews/pdf_highlights.py` reuses the locked
pdfplumber text-to-glyph map and the adapter's extraction rules, requires exact
unit text and rounded line geometry agreement, and maps code-point finding
offsets to finite, ordered glyph boxes. Inserted spaces have no glyph; an
expanded glyph cannot be partly selected. The mapper rebuilds page units with
the importer's grouping rules and requires full unit text, anchor and soft-join
agreement. Supported visual wraps contribute one logical space without a printed
glyph; hyphen continuations preserve the printed hyphen without adding a space.
Finding offsets are intersected with each visual line, producing separate
rectangles across wraps and a single mapped count per finding. Any uncertain or
cropped-away required segment leaves the entire finding unmapped, without partial
highlights. Ambiguous geometry remains unmapped. Mapping runs within the preview cancellation/time budget
and retains only finding IDs, page indices and rectangles. No importer contract
or recognizer changes are required. Slice 2 draws these rectangles onto the PNG
with pdfplumber's existing page-image coordinate projection and translucent
yellow fill (alpha 80/255), without an outline. Page cropping/origin and actual
render scale are handled by that projection; findings not fully inside the
visible crop remain unmapped. Only the current page's rectangles are drawn.
Both page-image buffers are closed after encoding. The bridge reports mapped
and unmapped counts, but does not receive geometry or source PDF bytes. DOCX
continues to use its Word-generated highlights; its image receives no overlays.
The accepted retention inspection limits remain; this is not forensic erasure.

The application checks review confirmation, warning acknowledgement, generation,
and cancellation before export and again before publication. Reject the resolved
source path as a destination; require confirmation to replace another existing file.
Write a candidate to an operation-owned temporary file in the destination directory,
verify it, then publish atomically. Failure or cancellation removes the candidate
and preserves the source and existing destination. Return only safe receipt/status
metadata; use `EXPORTED_WITH_WARNINGS` when acknowledged warnings remain.
See [Decision 016](DECISIONS.md#decision-016-verified-irreversible-regenerated-output).

Run the application from a documented Python environment on the prepared
Windows 11 x64 demonstration machine. Supply `pyproject.toml`, a generated
`uv.lock`, tested Python/tool versions, and verified setup and launch instructions.
Keep interface scripts, static fonts, and their license notices in the project
so document processing does not depend on remote assets. Python, dependencies,
and Evergreen WebView2 may be installed before the demonstration.

Check the actual demonstration machine with representative synthetic workflows.
A portable ZIP, PyInstaller specification, runtime bundle, clean-machine test,
and installation-free launch are not required. Revisit packaging only if a
course deliverable or later distribution need requires it. This supersedes
the delivery constraints described in the older decisions under
[Decision 026](DECISIONS.md#decision-026-demonstration-first-delivery).
The demonstration checks are in [TESTING.md](TESTING.md), and phase completion evidence is recorded in
[IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md). Setup and launch instructions (`.\.venv\Scripts\python.exe -m privataph`) are verified on Windows 11 x64.
