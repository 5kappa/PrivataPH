# PrivataPH Prototype Fix List

- **Created:** 2026-12-06
- **Updated:** 2026-12-08
- **Status:** Items 1–4 resolved and verified. F2 and F3's approved diagram QoL controls are implemented and functionally accepted by the user; separate manual keyboard walkthroughs remain unrecorded. The other 9 UI findings remain open; overlapping F3 work does not automatically complete them.

This list records problems and proposed next steps. The [PRD](PRD.md) and
[architecture](ARCHITECTURE.md) remain authoritative until a change is accepted.
Work in the following priority order. Correctness bugs come before dependency
cleanup, scope reconciliation, and interface redesign. Items 1–4 are complete.

| Order | Priority | Work | Reason |
| --- | --- | --- | --- |
| 1 | High | Uninspected images and export coverage — complete | Unexamined embedded images now block export under the existing PRD policy. |
| 2 | High | Export worker coordination — complete | Export now uses the single worker, status polling, and cancellation cleanup. |
| 3 | Medium | Engine dependency separation — complete | Core imports and recognition no longer load PDF/DOCX adapters or their libraries. |
| 4 | Medium | DOCX export scope reconciliation — complete | Decision 027 accepts regenerated DOCX output and aligns the current documentation. |
| 5 | In progress | UI improvements: ordered findings 5.1–5.11 | F2 is functionally accepted and F3's approved controls are implemented; finish their outstanding acceptance checks before proceeding to export feedback, accessibility, and clarity. |

Implement and verify one item at a time. Items requiring a product-scope decision
must distinguish the current accepted behavior from an unapproved alternative.

## 1. Uninspected images and export coverage

- [x] Apply the existing PRD image-coverage policy with regression tests.

**Previous behavior:** PDF and DOCX files containing extractable text plus embedded
images receive an `ACKNOWLEDGEABLE` warning. Users can acknowledge it and export.
The Review interface shows extracted text, findings, and warnings, but does not
display embedded images for inspection. The application neither recognizes nor
redacts text inside those images.

**Problem:** Acknowledgement does not establish that the unexamined content is
safe. The current PRD requires non-empty unsupported or unexamined structures
that could contain relevant text to produce a `BLOCKING` warning.

**Implemented (2026-12-06):** `PDF_EMBEDDED_IMAGES_NOT_INSPECTED` and
`DOCX_EMBEDDED_IMAGES_NOT_INSPECTED` are now `BLOCKING`, applying the existing PRD
without a policy change. Adapter and application regressions verify that neither
empty acknowledgement nor acknowledging the image warning enables confirmation,
and subsequent TXT/PDF/DOCX export attempts create no output. The existing service
gates enforce this policy; OCR and an image editor were not added.

**Verification:** The strengthened regressions failed against the previous
severities, then passed after the fix. Both PDF/DOCX pipeline files pass
(`11 passed`), and `.\.venv\Scripts\python.exe -m pytest -q` passes the full suite
(`201 passed`, 28.81 s). Environment: Windows, CPython 3.13.18, pytest 9.2.0,
uv 0.13.13, existing `.venv`, and unchanged `pyproject.toml` / `uv.lock`.
No interactive desktop walkthrough was run for this warning-severity correction.

**Discussion still open:** Whether the Review redesign should provide image
previews or a different explicitly defined coverage workflow. Displaying an image
alone would not implement image redaction or prove complete coverage. Any policy
that permits export needs an accepted requirements change and corresponding tests.

**Relevant files:**

- [PDF adapter](../privataph/documents/pdf_adapter.py)
- [DOCX adapter](../privataph/documents/docx_adapter.py)
- [PDF pipeline tests](../tests/test_phase4_pdf_pipeline.py)
- [DOCX pipeline tests](../tests/test_phase5_docx_pipeline.py)
- [Document scope and warning rules](PRD.md#5-document-scope)

**Done when:** The agreed policy is reflected consistently in the PRD, adapters,
review/export gates, and tests. Under the current policy, unexamined embedded
images prevent export even after acknowledgement.

## 2. Coordinate exports through the single-operation worker

- [x] Run exports through the existing background worker and operation-state model.
- [x] Update bridge/UI handling for export progress, completion, and cancellation.
- [x] Add regression tests for overlapping requests and cancellation or session closure during export.

**Previous behavior:** Imports and analysis use one background worker, but
`export_document` calls the exporter directly while the service remains `READY`.
Two export calls for the same reviewed generation can enter exporters concurrently.
This was reproduced using the actual service methods with a blocked fake exporter.

**Problem:** Export is outside the app's busy-state and worker coordination.
The app can accept another operation while an export is running, and that export
is not tracked by the normal progress, cancellation, and worker-cleanup mechanism.
This conflicts with the architecture's one-active-operation contract.

**Implemented (2026-12-06):** Export generation and verification run on the existing
single worker. The bridge returns accepted `BUSY` / `EXPORTING` status after the
native dialogs; the interface polls for verification and completion, then displays
the receipt. Other operations are rejected until worker cleanup finishes. Cancel
and Close invalidate the generation and report `CANCELLING` until cleanup completes.
Review/warning gates, source protection, overwrite confirmation, verified output,
and the final generation/cancellation check before publication remain in place.
Export failures retain the reviewed content for retry or TXT fallback and expose
only a safe error; previous receipts are cleared on each attempt.

**Verification:** `tests/test_export_worker.py` passes 16 event-controlled
regressions covering TXT/PDF/DOCX overlap, cancellation/closure, new and existing
destinations, temporary cleanup, receipts, safe errors, and retry. The full suite
passes (`217 passed`, 28.54 s) via `.\.venv\Scripts\python.exe -m pytest -q`,
including the live WebView2 self-test using the actual Review/Export TXT buttons
and polling receipt display. JavaScript syntax passes `node --check`.
Environment: existing Windows CPython 3.13.18 / pytest 9.2.0 environment and
unchanged dependency declarations/lock. The benchmark caller now awaits completed
exports; hardware capacity/timing measurements were not repeated. Cancellation
remains cooperative during third-party calls.

**Relevant files:**

- [Application service](../privataph/application/service.py)
- [Operation models](../privataph/application/models.py)
- [Bridge API](../privataph/bridge/api.py)
- [UI behavior](../privataph/ui/assets/app.js)
- [Integration tests](../tests/test_phase3b_txt_pipeline_and_integration.py)
- [Hardening tests](../tests/test_phase6_hardening_and_demo.py)
- [Export worker regressions](../tests/test_export_worker.py)
- [Bridge operation contract](ARCHITECTURE.md#7-bridge-operations)

**Done when:** Export uses the same single-operation coordination as import and
analysis. A blocked-export regression test proves a second operation cannot run
alongside it; cancellation or session invalidation before publication prevents
output publication and cleans up temporary output. Progress and completion are
reported accurately, and export safety checks still pass.

## 3. Separate engine imports from concrete document adapters

- [x] Remove eager concrete-adapter imports from the engine's import path.
- [x] Verify core-only imports and tests without PDF/DOCX libraries.
- [x] Verify application imports and supported document workflows still work.

**Previous behavior:** Importing `RedactionEngine` imports document record types
from `privataph.documents.models`. Python first executes `documents/__init__.py`,
which eagerly imports the PDF and DOCX adapters and their external libraries.
An engine import was reproduced failing because `docx2python` was unavailable.

**Problem:** Plain-text recognition and core-only testing require document-parser
dependencies even though the engine only needs the shared record definitions.
This weakens the architecture's separation between the core and concrete adapters.
The fully installed application may still run normally.

**Implemented (2026-12-06):** The document package exports shared records and
Paste/TXT helpers. PDF/DOCX importers, constants, and configuration types remain
in their concrete adapter modules and are no longer re-exported from the package
root. Application, integration-test, and benchmark callers import those adapters
explicitly. No engine algorithms, extraction behavior, or dependencies changed.

**Verification:** A fresh-process regression rejects PDF/DOCX parser, PDF
generation, and UI library imports while exercising core recognition,
classification, masking, and sanitized rescan. It failed at `docx2python` before
the fix and passes afterward. All five Phase 3a test files plus controller
differential and resolver/context tests pass with the same import blocker
(`165 passed`, 1.58 s), with no blocked imports attempted or loaded. The full
installed suite passes (`222 passed`, 29.68 s), including PDF/DOCX workflows and
the live desktop self-test. Environment: existing Windows CPython 3.13.18,
pytest 9.2.0, uv 0.13.13, unchanged `pyproject.toml` / `uv.lock`. Missing libraries
are simulated through import rejection; none were uninstalled. Hardware
benchmarks were not rerun.

**Relevant files:**

- [Document package exports](../privataph/documents/__init__.py)
- [Shared document records](../privataph/documents/models.py)
- [Engine context](../privataph/engine/context.py)
- [Engine controller](../privataph/engine/controller.py)
- [Application service](../privataph/application/service.py)
- [Module boundaries](ARCHITECTURE.md#8-system-structure-and-formal-core)
- [Fresh-process import regression](../tests/test_engine_import_boundary.py)

**Done when:** In a fresh Python process, importing the engine and exercising
synthetic core recognition succeeds without installing or importing PDF/DOCX
libraries. A regression check enforces that boundary, and adapter/application
integration tests still pass with the full dependencies installed.

## 4. Resolve the regenerated DOCX export scope mismatch

- [x] Decide whether regenerated DOCX is an accepted output format for this prototype.
- [x] Align the accepted output contract, documentation, interface, and tests.

**Previous mismatch:** The bridge and interface expose regenerated DOCX export,
and README describes it as supported. The PRD and Decision 004 still specify
redacted TXT and newly generated sanitized PDF as outputs. No accepted decision
records the added DOCX output format.

**Problem:** Teammates have conflicting descriptions of the supported output
contract. Regenerating a fresh DOCX is not the same as editing and returning the
original source container, so the addition is not inherently incompatible with
the sanitization design; it is an unrecorded scope change.

**Resolved (2026-12-06):** The user explicitly accepted regenerated DOCX output
alongside TXT and PDF. Decision 027 records that choice and supersedes only the
older output-scope wording in Decisions 004, 014, and 016; their bodies remain
historical. The PRD, architecture, testing strategy, implementation status, and
README now describe the fresh sanitized-only DOCX contract and verification gates.
The existing interface and tests already implement it; no code or dependency
changes were needed. Stale current-status claims were reconciled with recorded
verification, while historical phase evidence is identified as historical.

**Verification:** DOCX pipeline, export-worker, and hardening/demo files pass
(`29 passed`, 8.20 s). The earlier full suite remains `222 passed`; full-suite and
hardware measurements were not repeated for this documentation-only correction.

**Relevant files:**

- [Product requirements](PRD.md#5-document-scope)
- [Decision log](DECISIONS.md#decision-004-multi-format-ingestion-with-safe-regenerated-output)
- [README](../README.md)
- [Bridge API](../privataph/bridge/api.py)
- [DOCX exporter](../privataph/exporters/docx_exporter.py)
- [UI behavior](../privataph/ui/assets/app.js)
- [DOCX pipeline tests](../tests/test_phase5_docx_pipeline.py)

**Done when:** An explicit accepted decision defines whether regenerated DOCX
export is in scope, and requirements, user-visible options, status claims, and
verification agree. Preserve Decision 004 as history and record supersession if
the output contract changes.

## 5. Rework the overall UI, including Review

- [x] Critique the current interface and record specific findings and evidence limits.
- [ ] Resolve the discussion points marked below before implementing the affected changes.
- [ ] Implement and verify findings 5.1–5.11 using synthetic demonstration files.

**Assessment (2026-12-06):** The Impeccable critique recorded 11 findings:
two P1 (major) and nine P2 (minor), with no P0 or P3 findings. Its qualitative
design score was 25/40. Finding IDs below preserve the critique's IDs; execution
order is separate from those IDs. The critique is evidence, not an accepted
replacement design. No framework change or graph presentation has been selected.

**Evidence limits:** The running Automata view was inspected at 1920×1030.
Review/export interactions were assessed from source and still need rendered
validation. UI interaction stopped when user input was detected; the active
document was preserved. Runtime detector attachment failed with socket access
denied at `127.0.0.1:9222`. Raw-template/assembled-HTML detector warnings were
assessed as false positives or likely structural false positives and are not
additional fixes. Do not treat the detector result as proof of visual quality.

**Preview prerequisite agreed before F2 (2026-12-06):**

- [x] Improve DOCX previews using the lowest-effort structural approach: readable
  paragraphs and ordinary tables in both original and redacted previews, using
  existing units and preserving highlights. No source-style extraction, bridge,
  recognition, exporter, or dependency changes. The new live UI regression and
  full suite pass (`223 passed`); rendered views were checked at normal/minimum
  desktop sizes. See [verification evidence](TESTING.md#adapter-and-export-evidence).
- [x] Implement and verify the PDF original-page preview, including supported
  single-line/wrapped highlights and extracted-text fallback. See
  [PDF integration evidence](TESTING.md#pdf-highlighting-slice-4-integration-and-regression--2026-12-07).
- [x] Integrate DOCX original-page previews through desktop Word and repair
  table-cell mappings when Word merges adjacent tables. See
  [table repair evidence](TESTING.md#docx-table-original-preview-fix-slice-2--2026-12-07).

The original structural-preview change alone did not resolve F2. The later
finding-navigation implementation and its acceptance are recorded in 5.1 below;
the other 10 critique findings are not resolved by preview work.

**Approved main-page top-section cleanup (2026-12-07):** The user selected this
small slice before export-gate guidance. Preserve the existing visual identity
and keep the Automata workspace, findings, warning/review/export gates, source
protection, and session cleanup intact. This does not close the critique findings.

- Slice 1 implemented, awaiting user visual verification: compact application
  bar with Review/Automata tabs and sliding selection indicator; keyboard tab
  navigation; approved introduction and scope/local
  processing support text; TXT/DOCX/PDF format choices and TXT file/paste modes.
  Follow-up: Cancel and Close Document sit to the right of the document format
  selector (wrapping on narrow widths); Session details has been removed.
  Follow-up: the four Review section headings are larger and unnumbered, and
  the redundant findings subtitle is removed. Privacy notices now sit in an
  unboxed page footer with a top divider; notice content is preserved.
  Existing native file buttons remain functional and start analysis immediately,
  explicitly disclosed in the input area. No working drop target is claimed.
- Slice 2 pending: validated desktop drag-and-drop, selected-file summary with
  replace/remove, and a separate Analyze action for files. Automatically select
  the matching format when another supported format is dropped. Reveal review
  results only for ready analysis and clear stale results on input replacement.
- Screenshot-free verification for slice 1: JavaScript syntax and diff checks;
  assert-based Node checks of all six format/method combinations and workspace
  keyboard navigation; retained existing unique element IDs; targeted export,
  TXT integration, and import-boundary regressions (`25 passed`). No application
  visual inspection, screenshots, full-suite run, or visual acceptance claimed.

**Warm-red palette implementation (2026-12-07):** Applied the eight color roles
from [DESIGN.md](DESIGN.md) to the shared Review/Automata stylesheet: white panels
and previews, warm canvas/charcoal text, red primary actions, blush selection,
red links/focus/native slider accents, stronger neutral interactive outlines,
and explicit disabled colors without whole-button opacity. Existing semantic
information, warning, success, finding-highlight and graph direction/trace colors
are preserved; local errors reuse the existing dark-crimson text. Layout, control
behavior, core algorithms and session/export safety are unchanged. Atkinson fonts
remain documented but are not installed or applied by this color-only pass.

Verification: all eight palette tokens match DESIGN.md. Measured sRGB contrast is
5.36:1 white-on-accent, 7.24:1 white-on-hover, 4.66:1 accent-on-selection,
5.60:1 secondary-on-canvas, and 3.82:1 control-outline-on-white. Seven targeted
files pass (`39 passed`, 38.15 s): graph controls, original-page viewer,
structural DOCX previews, export worker, and TXT/PDF/DOCX pipelines. The graph
regression additionally checks computed colors for both workspaces, neutral
disabled buttons, outlines, slider accents and preserved info/error treatment;
it was rerun after the final textarea-color adjustment. Existing graph identity,
trace, finding navigation, review/export gates and cleanup cases remain intact.
No screenshots or autonomous application visual inspection. User visual acceptance,
full-suite and screen-reader verification remain pending.

**Atkinson typography implementation (2026-12-07):** Applied Atkinson Hyperlegible
Next at actual variable weight 700 to headings and existing semantic emphasis;
body/control text uses original Atkinson Hyperlegible Regular at weight 400,
without synthesized semibold. Technical monospace and Noto Sans document-export
fonts, type sizes, layout, colors, diagram behavior and safety gates are retained.
Fonts and both licenses are bundled locally with pinned provenance/checksums;
the direct-HTML builder embeds their bytes without a font server or runtime
external font requests. Both files cover the Latin checks but lack epsilon and
right-arrow; the documented system fallback remains, with Segoe UI coverage
verified on the development Windows installation.

Verification: `41 passed` (38.46 s) across UI-font embedding/license/coverage,
graph controls, original-page viewer, structural DOCX previews, export worker and
TXT/PDF/DOCX pipelines. WebView2 assertions wait for both actual font faces to
load and check heading/body/control family/weight plus retained monospace text.
The type detector reports four existing Consolas references outside its structured
font tokens; these are explained by DESIGN.md's explicit technical-font retention,
not replacements to make during this pass. No new dependency or font-package
installation, no screenshots, no autonomous application visual inspection.
Full-suite, user visual acceptance and assistive-technology checks remain pending.

**Spacing/alignment refinement (2026-12-08):** Applied the shared spacing roles
recorded in [DESIGN.md](DESIGN.md): 8px controls, 16px related groups and 24px
sections, retaining 24px panel insets and existing page gutters. Removed stacked
card margins, aligned Review's unboxed confirmation/export content and selector
rows, matched Automata selector widths, and put Appearance sliders on a responsive
grid. Diagram/trace align at the top without forcing the trace panel to fill the
diagram's height. Preserve graph height, all controls and readings, document
content, findings, core behavior, gates and session cleanup.

Verification: screenshot-free checks across UI fonts, graph controls, original-page
viewer, structural DOCX previews, export worker, and TXT/PDF/DOCX pipelines pass
(`41 passed`, 37.47 s). New geometry assertions at 1120x740 and 880x600 check
section/grid gaps, equal selector widths, panel insets, unboxed confirmation
alignment, export-action alignment, and no page-level horizontal overflow.
Impeccable's layout detector reports no findings. No screenshots, autonomous
application visual inspection, full-suite run or screen-reader acceptance claimed.
User visual verification remains pending; this does not close unrelated findings.

**Native TXT chooser fix (2026-12-08):** The Choose TXT file action reached the
bridge, but pywebview 6.2.1 rejected the hyphenated native filter description
`UTF-8 Text Files (*.txt)` before opening a dialog. Changed the three shared
TXT filter labels (TXT-only open, all-supported open and TXT save) to
`UTF8 Text Files (*.txt)`. File extensions, UTF-8 validation, native dialog flow,
review/export gates and source safety are unchanged.

A regression using pywebview's real filter parser reproduced four failures before
the change (TXT open, all-supported open, TXT save and TXT cancellation), with
PDF/DOCX filter cases already passing. After the fix, parser, bridge, TXT pipeline
and export-worker checks pass: `36 passed, 3 deselected` (5.90 s). The static offline
HTML check now allows the approved explicit repository-navigation anchor and the
two embedded font data URLs while still rejecting external resource references.
The built-in self-test and interactive-launch tests were excluded from this final
run. An earlier mistakenly selected self-test performed an in-memory render
capture, contrary to the session constraint; no further capture-based checks were
run. User verification of the actual native chooser remains pending. Full suite
was not run.

**Pre-commit verification (2026-12-08):** The final UI state passes the ten
targeted test files for native filters, bundled fonts, graph controls, original-page
viewer, structural DOCX previews, export worker, bridge/static offline HTML, and
TXT/PDF/DOCX pipelines: `53 passed, 3 deselected` (41.56 s). The selection excludes
`live_app_self_test`, `interactive_launch` and `interactive_sigint`; no new
screenshot capture was performed. JavaScript syntax and authored-file whitespace
checks pass; two upstream license-line trailing spaces are preserved verbatim.
Full-suite, screen-reader and separate manual keyboard acceptance remain
unrecorded. Drag-and-drop and separate file selection/Analyze are still follow-up
work; the native file picker continues to start analysis immediately.

**Matched text and consumed-character display (2026-12-08):** User approved
showing the exact extracted matched text above location/offsets in the existing
findings column, and a right-hand Consumed column in live runtime-trace rows.
Both are derived from existing active review units, using UTF-16 finding spans
and code-point trace positions respectively. Preserve all patterns/evidence and
navigation actions. Whitespace gets readable labels; controller-only events show
a dash, including mask emission even when an event has a failed DFA edge.
Reprocessing may legitimately display the same character again. This extends the
session-only UI review surface; the serialized finding/trace schema, bridge API,
core events, logs and sanitized exporters are unchanged. Older-generation trace
responses are ignored so they cannot repopulate a closed/replaced session.

Screenshot-free graph/viewer, resolver/context privacy and TXT integration checks
pass (`20 passed`, 30.76 s). Regressions cover exact repeated matches after a
non-BMP character, code-point trace lookup, spaces/tabs/NBSP, controller and EOI
events, safe text insertion, unchanged serialized trace/review data, and cleanup
including a delayed old trace response. Existing graph selection/trace identity,
finding actions, review/export gate and navigation checks remain intact. Syntax
and whitespace checks pass. No screenshots or desktop mouse control; full-suite,
user visual and screen-reader acceptance remain pending.

**Full-suite verification corrections (2026-12-08):** The user's full-suite run
reported `330 passed, 11 skipped, 2 failed` (69.39 s). The static Phase 6 audit
still rejected the approved repository footer link; it now exempts only that
exact user-activated anchor, retaining the runtime network/resource prohibitions.
The capture-based self-test reported four colors on a sparse 16x16 sample despite
successful analysis, export and cleanup checks. Render-color sampling now uses a
bounded grid of at most 128x128 reads to reduce missed thin text on flat surfaces;
the existing minimum PNG-size and five-color thresholds are unchanged.

Screenshot-free regression uses synthetic pixel access (no application image or
capture), reproduces sparse-content misses, verifies blank-frame rejection and
bounds the sampling work. Render-sampling, Phase 6, bridge/static offline and
font checks pass (`13 passed, 3 deselected`, 3.37 s). Capture/interactive launch
tests were deliberately excluded. The capture-based failure is not yet verified
against a real frame; the user must rerun that test or the full suite. No new
screenshots or autonomous visual inspection were performed.

**Recommended next work:** Finish the remaining F2/F3 manual keyboard checks and
review the implemented diagram QoL changes, then proceed to the next UI finding.
Continue with export guidance and recovery, accessibility, and remaining clarity/navigation fixes. The graph
approach chosen in 5.2 informs 5.9–5.11. If a discussion is unresolved, continue
with independent items rather than treating the whole list as blocked.

| Order | Critique ID | Priority | Fix | Discussion before implementation |
| --- | --- | --- | --- | --- |
| 5.1 | F2 | P1 | Finding navigation implemented; user functional acceptance recorded | **Chosen:** Jump to page for PDF/DOCX original previews; Show in text for exact passages. Separate keyboard walkthrough remains unrecorded. |
| 5.2 | F3 | P1 | Make the combined automaton readable | Approved QoL controls and direct incoming/outgoing exploration implemented and user-verified; separate manual keyboard walkthrough remains unrecorded. |
| 5.3 | F6 | P2 | Explain unmet export prerequisites | No separate product decision; preserve existing gates. |
| 5.4 | F11 | P2 | Show export errors beside the action and provide recovery | No separate product decision; preserve retry/TXT fallback rules. |
| 5.5 | F5 | P2 | Announce meaningful progress and completion | No separate product decision; verify announcement frequency. |
| 5.6 | F8 | P2 | Implement expected keyboard behaviour for tabs | No separate product decision; follow the standard tabs pattern. |
| 5.7 | F7 | P2 | Make direct trace-step selection keyboard accessible | No separate product decision; preserve pointer/keyboard parity. |
| 5.8 | F1 | P2 | Use plain primary language in Review | **Required:** agree on user-facing terms and where exact formal evidence remains available. |
| 5.9 | F9 | P2 | Explain automata notation and the current recognition step | **Required:** agree on teaching depth and default disclosure; coordinate with 5.2 and 5.8. |
| 5.10 | F4 | P2 | Provide visible graph navigation and reset controls | Coordinate with the graph approach accepted in 5.2. |
| 5.11 | F10 | P2 | Make the Start-state legend match the diagram | Coordinate the marker with 5.2; no recognition-policy change. |

### 5.1. Finding-to-passage navigation — F2, P1

- [x] Add Show in text to reveal, scroll to, and focus the exact extracted passage.
- [x] Add Jump to page for PDF and converted-DOCX original previews, with a
  disabled action and visible reason when a reliable page target is unavailable.
- [x] Keep one active finding identifiable in the table, text preview, and status.
- [x] Repair original-page DOCX table highlights/page targets using temporary
  source-paragraph bookmarks, preserving exact text/range validation.
- [x] Record the user's functional verification of navigation and repaired tables.
- [ ] Record a direct keyboard walkthrough using Tab and Enter/Space, including
  focus, scrolling, view switching, and unavailable page targets.

**Original problem:** Findings showed locations and an Inspect Trace action, but no way to
jump to the corresponding text. Long documents and independently scrolling
previews forced reviewers to translate offsets manually.

**Accepted interaction:** Jump to page opens and focuses the containing original
preview page for PDF/DOCX. Show in text switches to extracted input and focuses
the exact existing finding mark for every input format. The row shows Active,
the extracted passage has an outline, and preview status identifies the finding.
Sanitized scrolling stays independent. Selection does not change detection,
classification, masking, warning acknowledgements, review confirmation, or
export gates. Replacement/closure clears selection and stale actions are rejected.

**Evidence and remaining scope:** Commit `064960f` on `codex/finding-navigation`
contains the implementation and table repair. The user confirmed the functionality
and repaired original-page table behavior. Automated viewer cases cover repeated
values, long input, non-BMP offsets, exact focus/scroll targets, loading races,
stale actions and cleanup. Latest broad run: `315 passed, 11 skipped, 6 deselected`;
two viewer tests and all eleven distinct real-Word cases passed separately. The
unfiltered full suite was not rerun. Native buttons and programmatic focus were
checked automatically; a separate manual keyboard walkthrough was not recorded,
so full keyboard acceptance is not marked complete. See
[current acceptance and retained limits](TESTING.md#current-preview-acceptance-and-retained-limits).

**Done when:** A reviewer can reveal and identify the correct passage from any
finding using pointer or keyboard, including a long synthetic document and
non-BMP text, without changing findings or sanitized output.

### 5.2. Readable combined automaton — F3, P1

- [ ] Complete the approved diagram QoL slices and verify readability.

**Implemented and functionally accepted (2026-12-07):** All four approved QoL
slices and the trace-visibility follow-up are implemented and user-verified.
The combined minimized DFA is selected at startup. State IDs sit inside the
nodes, with full accepting tags and start/dead designations available through
hover, click and a native selector. Appearance and navigation controls preserve
actual machine identities and trace correspondence. The original top-to-bottom
breadth-first arrangement remains; long chains can still be tall and fully
fitted views do not guarantee readable labels or collision-free arrows.
See [functional acceptance](TESTING.md#diagram-qol-functional-acceptance--2026-12-07)
and the preceding slice-specific verification records. A separate manual
keyboard walkthrough remains unrecorded, so the full F3 acceptance checklist
remains open.

**Problem:** In the rendered maximized app, the 127-state combined machine had
tiny labels and heavily overlapping edges. The graph uses a fixed 410px area
with 9px node and 8px edge labels before fitting. Fitting the complete machine
does not make a recognition path readable.

The full-DFA overview also needs to be presentable in its own right: state
nodes can overlap labels and obscure their words, while dense arrows obscure
the overall structure. A readable detail view alone does not resolve this.

**Approved QoL plan (2026-12-07):** Keep the full-machine diagram and implement
four slices, with user visual review after each:

1. Independent arrow and arrow-label opacity sliders, both initially 0%, with
   numeric values and hidden-content disclosure. Implemented; automated checks
   pass; the user verified this control slice and the added gap slider before
   authorizing slice 2. This replaces Show transitions.
   An additional user-requested Vertical state gap slider is implemented before
   slice 2: 8–96 model pixels, initially 24. It changes row separation without
   changing column positions, applies on release and preserves the viewport.
   It is not a minimum-length guarantee for every arrow or self-loop.
2. State selection reveals direct incoming/outgoing transitions and their full
   labels, overriding slider opacity for those edges. Distinguish direction and
   self-loops, preserve amber trace priority, and support clearing and keyboard
   selection. This is one-hop exploration, not all paths from the start.
   Implemented: incoming blue/solid, outgoing purple/dashed, and self-loops
   teal/dotted. Selected incident edges and their labels override opacity;
   unrelated edges follow the sliders. Status counts disclose loops counted
   in both directions. Clear with empty-space click, selector or Escape in
   the graph card. Automated checks and user functional verification pass.
   User review exposed transparent-arrowhead cutouts masking selected arrows.
   Zero-opacity arrows now have no arrowhead shape; selected transitions draw
   above faded unrelated edges. Opacity remains true transparency, with labels
   controlled independently. Automated checks pass; the user verified the
   masking correction before authorizing slice 3.
3. Add state spacing, state size, state-name size and transition-label size
   controls in a collapsible Appearance section. Preserve viewport and session
   preferences; pause playback before applying a new layout on slider release.
   Implemented: spacing 100–200%, state diameter 28–64px, requested state-name
   size 8–20px and transition-label size 8–20px. All seven sliders, including
   vertical gap, are grouped in native collapsible Appearance controls.
   Effective name size is limited to fit IDs, with an explicit explanation.
   Automated checks and user functional verification pass; a separate manual
   keyboard walkthrough remains unrecorded.
4. Add lower-right zoom buttons and integrate Fit view, disabled controls,
   selection lifecycle and accessibility verification.
   Implemented: +/− zoom around the viewport centre by factors of 1.25,
   with limits of 0.01–4 and disabled buttons at those limits or for suppressed
   graphs. Fit view remains independent of appearance and trace reset. Closing
   a document now clears graph selection, details and revealed-edge classes
   alongside trace state. Automated checks and user functional verification
   pass; a separate manual keyboard walkthrough remains unrecorded.

All four approved slices are implemented. Dedicated selected-path and separate
overview/detail views are outside this approved QoL scope. Slider opacity must
not change machine contents, trace identity or analysis completeness.

**Trace visibility follow-up:** At the user's request, each active recorded
DFA transition now reveals its arrow and full grouped label at full opacity
above selected-state edges, even with both sliders at 0%. Stepping restores
the prior edge to the selected-state/slider policy. Machine/stage matching is
still required, and controller-only events reveal no invented edge. Automated
checks pass; the user verified this follow-up works before requesting commit
and push. Functional diagram QoL acceptance is recorded in TESTING.md; the
separate manual keyboard walkthrough remains unrecorded.

**Constraints:** Preserve actual machine/state identities and trace
correspondence. Explicitly disclose omitted or limited content. A display
subset must not change the compiled machine, recognition, or redaction.

**Done when:** Using the combined machine and representative selected patterns,
a student can read state/transition labels and follow a selected recognition
path at supported desktop sizes without losing the overall context. Verify
trace correspondence, view-limit disclosures, and navigation/reset behaviour.
Also verify that the full-DFA overview is presentable at supported desktop
sizes, with no state nodes obscuring label text. If arrow visibility controls
are chosen, verify their disclosure and that users can restore transitions.

### 5.3. Explain the export gate — F6, P2

- [ ] Show the current unmet prerequisite beside confirmation/export controls.

**Problem:** Disabled controls do not identify whether review confirmation,
warning acknowledgement, a blocking warning, or pending work prevents export.
Source-supported; rendered interaction validation remains open.

**Fix and verification:** Derive a concise explanation from the existing gate
state, link to outstanding warnings where applicable, and update the explanation
as conditions change. Verify each gate state with synthetic inputs. Explanations
must not weaken mandatory review or make blocking warnings overridable.

**Approved review/export layout (2026-12-07):** Implemented two steps (side by side on wider screens, stacked below 760px):
Confirm your review (full-width review statement and checkbox, then confirmation
button with current prerequisite guidance) and Export a redacted copy (TXT/PDF/DOCX
selector and one Export action). Blocking warnings remain non-overridable;
outstanding warnings have a focusable Review warnings link. Confirmation status
and local errors remain beside their controls. The section sits directly on the
page background, without a card border or white panel. Successful confirmation locks the
checkbox and confirmation action; export still uses the existing service gates.

Screenshot-free verification: eight assert-based Node gate scenarios cover no
review, blocking warnings, missing acknowledgements, unchecked/ready confirmation,
confirmed review and pending export. JavaScript syntax/diff checks and the viewer,
structural preview, export-worker, TXT/PDF/DOCX pipeline files pass (`38 passed`,
33.96 s). Viewer cases exercise all three format choices through the single export
button with synthetic cancellation/error responses, retained review and retry,
and feedback clearing on replacement. Existing pipeline regressions verify real
sanitized exports, source safety, warnings and cleanup. The built-in self-test
caller was updated for the single action but was not run because it captures an
application screenshot. Full-suite and user visual/assistive-technology acceptance
remain unverified; F6 is not marked complete.

### 5.4. Local export errors and recovery — F11, P2

- [ ] Present actionable export errors where the export action is visible.

**Problem:** The error banner is above the main content, while export controls
are near the bottom. The error helper neither focuses nor scrolls to it, so
recovery information can be outside the viewport. Source-supported; export
interaction validation remains open.

**Fix and verification:** Place export feedback beside the export action/receipt
or provide a clearly linked, focused error summary that preserves context.
Offer retry or TXT fallback only when supported by the existing failure state.
Verify a failed export while scrolled to the controls, keyboard discovery of the
message, retained reviewed content, and a successful recovery.

**Review/export layout follow-up (2026-12-07):** Export errors, cancellation
feedback and the receipt now appear beside the export action. Failed attempts
retain the confirmed review and format selection, allowing retry or manually
choosing TXT through the same gated operation. Review-confirmation errors are
also local. New error elements use alert semantics, while status/receipt elements
use status semantics. The targeted verification in 5.3 covers format routing and
local error/cancel/retry behavior; user visual and screen-reader checks remain
pending, so F11 is not marked complete.

### 5.5. Accessible status announcements — F5, P2

- [ ] Announce processing phases, readiness, and export completion meaningfully.

**Problem:** Progress, trace position, readiness, and receipts are dynamically
updated plain elements; only separate info/error banners have status/alert roles.
Screen-reader users may miss important changes. Source-supported; assistive
technology behaviour remains unverified.

**Fix and verification:** Add appropriate live-status semantics for meaningful
phase/completion changes. Do not announce every polling update or overwhelm
trace playback. Verify announcements during analysis, export, failure, and
cancellation using a screen reader, including receipt discovery.

### 5.6. Standard keyboard tabs — F8, P2

- [ ] Implement arrow-key navigation and the selected-tab focus model.

**Problem:** The workspace controls declare ARIA tab roles but use click handlers
without arrow-key navigation or roving tab stops. Source-supported; keyboard
interaction validation remains open.

**Done when:** Keyboard focus, active panel, selected state, and tab stops agree
with the standard tabs interaction; both workspaces remain operable by pointer
and keyboard with visible focus.

### 5.7. Keyboard-accessible trace selection — F7, P2

- [ ] Provide keyboard access to direct trace-step selection.

**Problem:** Trace entries are clickable list items without focusability, button
semantics, or keyboard handlers. Pointer users can jump directly while keyboard
users must use Previous/Next repeatedly. The rendered trace and source support
the finding; keyboard behaviour still needs direct validation.

**Fix and verification:** Use accessible selectable step controls or provide a
Go to step action with clear current-step semantics and sensible focus handling.
Verify direct access in a long bounded trace, playback/reset behaviour, and
agreement between the selected event, details, and graph highlight.

### 5.8. Plain Review terminology — F1, P2

- [ ] Agree on and apply plain primary labels while retaining formal evidence.

**Problem:** Labels such as Normalized Input (Highlighted Spans), Sanitized
Logical Preview, and All Accepting Formats Preserved, plus raw classification
and evidence codes, require technical translation during practical review.
Source-supported; rendered Review validation remains open.

**Discussion required:** Agree on labels such as Original text, Redacted text,
and Possible identifier formats, and decide where exact tags/codes belong.
Clarify normalization and ambiguity without implying that every match proves
issuance or that a reviewer can suppress mandatory masking.

**Findings layout discussion (2026-12-07):** A responsive list with all technical
details visible was tried and then reverted at the user's request because it
used too much vertical space. The original seven-column table is restored.
Continue with a compact table approach; all details should remain visible.
Earlier list-specific verification does not establish acceptance of a replacement.

**Compact-table follow-up (2026-12-07):** User approved retaining the table,
removing the constant Mask column (the shared `[REDACTED]` policy remains stated
above it), and moving each finding's actions into a labeled three-dot menu.
Implemented with native top-layer popovers to escape the table's scroll clipping.
The same page/text/trace handlers and page-jump disabled reasons remain in use.
Menus support arrow keys, Home/End, Escape/Tab dismissal, focus restoration,
and native outside-click dismissal; document clearing, re-render, workspace
changes, scrolling outside the menu, and resize close the active menu.

Screenshot-free verification: JavaScript syntax and diff checks pass. Viewer,
export-worker and TXT integration checks pass (`26 passed`, 21.88 s) using
`tests/test_docx_pdf_preview_ui.py`, `tests/test_export_worker.py`, and
`tests/test_phase3b_txt_pipeline_and_integration.py`. Viewer assertions cover
six-column rows, action labeling, keyboard focus/navigation/dismissal, viewport
placement at 1120×740 and 880×600, disabled jump explanations, action execution,
and retained finding navigation/cleanup. No screenshots or human visual acceptance
claimed; user visual review remains pending. The full suite was not rerun.

**Done when:** A first-time reviewer can explain what was matched, what was
masked, and what remains uncertain, while all accepting formats and supported
classification evidence remain available.

**Finding-menu light-dismiss correction (2026-12-08):** Review identified that a
trusted second click on an open menu's unassociated trigger could light-dismiss
it on pointer-up, then reopen it in the click handler. Associate each trigger
with its menu using `popovertarget`, and prevent the native default click toggle
because the existing custom handler owns toggling, positioning and focus.
Outside-click light dismissal remains enabled.

A screenshot-free regression uses WebView2's browser input protocol for trusted
pointer events (`isTrusted` asserted), not synthetic DOM `.click()`. It fails
before the fix and passes afterward, covering repeated open/close clicks, focus
and expanded state, outside-click dismissal, existing keyboard navigation,
action execution and cleanup at both tested desktop sizes. Viewer, export-worker
and TXT integration files pass (`26 passed`, 24.18 s); JavaScript syntax and
whitespace checks pass. No screenshots or desktop mouse control were used;
full-suite and separate human keyboard/screen-reader checks remain unrun.

### 5.9. Explain formal notation in context — F9, P2

- [ ] Agree on teaching depth and explain the selected stage and trace action.

**Problem:** The rendered walkthrough presents raw variant expressions, subset
construction, controller states, priorities, and actions such as `FLUSH_LITERAL`
without explaining how to read them. The legend only explains styling; a dense
expression paragraph competes with the graph and trace.

**Discussion required:** Choose what a student should learn at each stage,
which explanation is visible by default, and which exact values/expressions
appear on demand. Coordinate the terminology with 5.8 and the visible machine
context with 5.2. Trace teaching depth remains open; the approved explorer-header
slice below covers stage explanations and reference disclosure only.

**Approved explorer-header slice (2026-12-07):** Implemented an Automata explorer
heading and purpose statement, Identifier family and Construction stage selectors,
and one plain explanation of the selected stage. Combined minimized DFA remains
the default; its family option reads All supported identifiers. Pattern definitions
and Construction statistics are native expandable references, both initially
collapsed. Definitions retain every variant ID/expression, maximum match length,
and per-family context labels; the combined view directs users to select a family
for context labels. Statistics retain every stage's state/transition counts and
minimization results, with the selected stage marked in text. Disclosure state
persists while changing the displayed reference. Existing machine identities,
diagram controls, trace correspondence, suppression limits and transition table
remain in place. No broader trace tutorial has been implemented.

Verification: `node --check privataph/ui/assets/app.js`, `git diff --check`, and
`.\.venv\Scripts\python.exe -m pytest tests/test_graph_controls.py -q` pass
(`1 passed`, 8.58 s). The screenshot-free WebView2 regression compares definitions,
context labels, length/count values and selected statistics for all seven family
views across all four stages, checks initial collapsed/retained open state, and
retains the existing diagram-control, trace-identity, sizing, selection, suppressed
view and cleanup checks. No application screenshots or autonomous visual review;
user visual verification remains pending. Full-suite and screen-reader checks
were not run. This slice does not close F9's remaining trace-explanation work.

**Done when:** A student can explain one selected recognition step and stage
transformation using contextual guidance, then inspect the exact formal values.
Explanations must agree with the actual machine, trace, and catalog.

### 5.10. Visible graph navigation — F4, P2

- [ ] Add named zoom and Fit/reset controls plus concise navigation instructions.

**Problem:** The graph permits pointer zoom/pan but offers no visible controls
or reset instructions. Users must discover navigation and recovery themselves.
The absence of controls was observed and is supported by source.

**Done when:** Pointer and keyboard users can zoom, navigate, and recover a
useful view without leaving the workspace. Coordinate Fit/reset semantics with
the presentation chosen in 5.2, including selected-path or limited views.

### 5.11. Correct Start-state legend — F10, P2

- [ ] Make the Start marker and its legend unambiguous and consistent.

**Problem:** The legend says Blue border: Start, but ordinary internal nodes
also have blue borders. Start currently differs through shape and border width.
The contradiction was observed and is supported by source.

**Done when:** The legend describes a uniquely identifiable Start marker and
matches actual rendering alongside accepting, dead, and active-trace states.
Coordinate the marker with 5.2 and verify it across representative stages.

**Connection to item 1:** Make the distinction between reviewed text and unexamined
image content clear. Decide explicitly whether image inspection belongs in this
workflow rather than silently adding it to the redesign scope.

**Constraints:** Until changed through an accepted decision, preserve complete
admitted findings, all possible matching types, supported classification evidence,
mandatory review confirmation, warning gates, source safety, and session cleanup.
Do not simplify the interface by silently omitting findings or coverage limitations.

**Relevant files:**

- [Review markup](../privataph/ui/assets/index.html)
- [UI behavior](../privataph/ui/assets/app.js)
- [UI styles](../privataph/ui/assets/styles.css)
- [Application service](../privataph/application/service.py)

**Done when:** The agreed interaction problems are addressed, the complete synthetic
review-to-export workflow has been exercised, and applicable review, warning,
classification, accessibility, and lifecycle checks still pass. Update each
finding's status only after its own acceptance checks are satisfied; do not
mark source-supported risks as visually verified without checking the app.
