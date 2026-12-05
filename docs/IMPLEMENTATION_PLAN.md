# PrivataPH Implementation Plan

- **Updated:** 2026-12-06
- **Status:** Documentation baseline prepared; implementation not started.

## Start here next time

The project contains requirements and design documents, historical material, and
local generated research artifacts. There is no application source, dependency
manifest/lock, test suite, or verified setup command.
Do not run a README command that assumes those files already exist.

### Next task: establish a reproducible candidate environment

**Question:** Can the inherited runtime/toolchain and package candidates be
obtained and resolved for Windows 11 x64 without changing the accepted design?

**Prerequisites:** Read the [README](../README.md), [PRD](PRD.md), and
[architecture runtime candidates](ARCHITECTURE.md#3-runtime-and-dependency-versions).
Use Windows 11 x64 for supported-platform evidence. Another development machine
cannot establish that platform claim. No document fixtures should contain real PII.

**Work:**

1. Verify candidate Python/tool availability and current publisher support before
   installation. Record exact versions; inherited links/pins are not validation.
2. Create a minimal Python project declaration and resolve a candidate environment
   with uv. Keep test/build tools separate from runtime dependencies.
3. If a candidate is unavailable or incompatible, record the smallest supported
   replacement and its reason. Do not build a custom interpreter or redesign the app.
4. Record the environment, resolution outcome, and exact repeatable commands.
   Treat any generated lock as provisional until the compatibility gate passes.

**Done when:** A fresh environment can reproduce the resolution using the recorded
inputs, or an explicit blocker and its evidence identify the next decision.
No source-format support, demonstration readiness, or package compatibility is
claimed merely because dependency resolution succeeds. Keep this first task small;
the next task is the small desktop UI feasibility check below.

## Ordered implementation phases

These phases preserve Decision 022's functional milestones while Decision 026
replaces the packaging gates with demonstration checks. The UI check establishes
that the selected interface and bridge work; it does not require an executable
bundle or completion of every display feature before formal-core development.

| Phase | Deliverable | Completion evidence |
| --- | --- | --- |
| 0. Environment preparation | Minimal project declaration, candidate resolution, version record. | The next-task criteria above; all unvalidated compatibility claims stay explicit. |
| 1. Desktop UI feasibility | Minimal direct-HTML pywebview window using installed Evergreen WebView2, one representative synthetic graph/trace, and one allowlisted Python bridge call. | Launch from the documented Python environment on the prepared Windows 11 x64 machine; check graph readability, bridge behavior, and temporary-profile cleanup. No packaging or full interface is required. Synthetic data demonstrates UI feasibility, not an implemented formal core. |
| 2. Adapter/dependency feasibility | Compact PDF/DOCX extraction checks against independently specified synthetic expectations. | Resolve incompatibilities, record import/UI/fixture compatibility outcomes, and promote the passing environment to a committed lock. Do not expand format scope. |
| 3. First vertical milestone | Catalog, full automata compiler, scanner, resolver, review, bounded educational views, paste/TXT input, TXT export. | Exact tagged equivalence, reference-controller checks, catalog cases, review/export gates, and a complete TXT workflow. |
| 4. PDF milestone | Ordinary justified-order PDF ingestion, anchors/warnings, regenerated PDF output. | Supported/rejected fixture profile, text comparison/rescan, readable output, and measured PDF admission/geometry rules. |
| 5. DOCX milestone | Body paragraphs and ordinary non-nested tables, including adjacent label/value context. | Normalized-document contract and coverage fixtures, full review/export through the same core. |
| 6. Demonstration rehearsal | Working app on the prepared machine, documented setup/launch, locked dependencies, local assets/licenses, and synthetic demonstration fixtures. | One complete workflow per accepted format, selected cancellation/failure/replacement flows, measured admission limits, privacy and destination checks, and offline document processing. |

The first formal implementation milestone is paste/TXT; PDF and DOCX remain
required final formats. Feasibility checks happen early to reveal library and
UI and adapter problems before the formal core is tied to them. Portable packaging
is optional future work and does not gate any phase above.

## Demonstration evidence still to establish

- Passing dependency lock and tested Python/toolchain versions.
- Installed WebView2 version, actual demonstration machine configuration,
  verified setup/launch instructions, and local third-party asset/license versions.
- Fixture-backed PDF reading-order and visual-wrap rules.
- Admission limits and memory/responsiveness evidence on recorded hardware.
- Demonstration offline/privacy/workflow results under [TESTING.md](TESTING.md).

Limits and detailed format acceptance measurements are final demonstration gates, not reasons
to postpone every formal-core task. Apply conservative development bounds without
presenting them as measured supported capacities.

## Team handoff

Use one bounded issue or task per deliverable. Record its requirement/decision
references, expected evidence, and remaining blocker. Update the current status
and executable setup instructions when implementation actually changes them.
Keep assignments and daily progress in issues; this file owns delivery order.
