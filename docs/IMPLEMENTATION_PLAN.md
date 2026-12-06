# PrivataPH Implementation Plan

- **Updated:** 2026-12-06
- **Status:** Phase 0 complete (provisional candidate environment resolved on Windows 11 x64); application implementation not started.

## Start here next time

Phase 0 (reproducible candidate environment) is complete with a provisional lock
on Windows 11 x64. There is still no application source, test suite, or runnable
demonstration. Do not claim UI, WebView2, PDF, or DOCX compatibility from Phase 0
resolution alone.

### Next task: Phase 1 — Desktop UI feasibility

**Question:** Does a minimal direct-HTML `pywebview` window (`gui='edgechromium'`,
`http_server=False`, `private_mode=True`) launch cleanly with the installed
Evergreen WebView2 runtime on Windows 11 x64, render a representative synthetic
graph/trace with bundled Cytoscape.js, handle an allowlisted Python bridge call,
and clean up its operation-owned temporary profile?

**Prerequisites:** Read [ARCHITECTURE.md](ARCHITECTURE.md#2-desktop-and-educational-interface)
and sync the provisional environment from the repository root (`uv sync --locked`).

### Phase 0 verification record (2026-12-06)

- **Platform:** Windows 11 Home 64-bit (`Version 10.0.26300`, `AMD64`).
- **Toolchain & Python:**
  - `uv`: `0.13.9 (6b2d39dcc 2026-11-17 x86_64-pc-windows-msvc)` (invoked via `uvx --from uv==0.13.9 uv` during verification because an existing global `uv 0.12.15` / `uvx.exe` binary was locked in use by unrelated running processes).
  - `Python`: `CPython 3.13.18` (`3.13.18 (main, Nov 11 2026, 00:19:14) [MSC v.1944 64 bit (AMD64)]`, `('64bit', 'WindowsPE')`, `AMD64`, `Py_GIL_DISABLED=0`), installed via `uv` managed build `cpython-3.13.18-windows-x86_64-none`.
  - **Support status note:** Python `3.13` (PEP 719) is in `security` status (EOL `2029-10`); `3.13.18` is source-only on `python.org`, so Windows x64 binaries are obtained via `uv`'s managed Python distribution as specified in [ARCHITECTURE.md](ARCHITECTURE.md#3-runtime-and-dependency-versions).
- **Declared dependencies (`pyproject.toml`, `.python-version`):**
  - Runtime (`[project].dependencies`): `pywebview==6.2.1`, `pdfplumber==0.11.11`, `pypdf==7.1.1`, `docx2python==3.7.2`, `lxml==6.1.3`, `reportlab==5.1.0`, `PyYAML==6.0.4`.
  - Dev/test (`[dependency-groups].dev`): `pytest==9.2.0`, `hypothesis==6.170.17`.
- **Resolved provisional lock (`uv.lock`, 29 locked entries, 28 packages installed in Windows x64 `.venv`):**
  - `bottle==0.13.5`, `cffi==2.1.1`, `charset-normalizer==3.5.3`, `clr-loader==0.3.1`, `colorama==0.4.6`, `cryptography==51.0.1`, `docx2python==3.7.2`, `hypothesis==6.170.17`, `iniconfig==2.3.1`, `lxml==6.1.3`, `packaging==26.4`, `paragraphs==1.1.0`, `pdfminer-six==20260107`, `pdfplumber==0.11.11`, `pillow==13.0.0`, `pluggy==1.7.0`, `proxy-tools==0.1.0`, `pycparser==3.12`, `pygments==2.21.0`, `pypdf==7.1.1`, `pypdfium2==5.15.2`, `pytest==9.2.0`, `pythonnet==3.2.1`, `pywebview==6.2.1`, `pyyaml==6.0.4`, `reportlab==5.1.0`, `sortedcontainers==2.4.0`, `typing-extensions==4.16.0`.
- **Repeatable commands & checks verified:**
  - `uv python install cpython-3.13.18-windows-x86_64-none` -> installed cleanly.
  - `uv lock` and `uv sync --locked` -> resolved and installed 28 packages into `.venv`.
  - Non-UI import smoke check (`webview`, `pdfplumber`, `pypdf`, `docx2python`, `lxml`, `lxml.etree`, `reportlab`, `yaml`, `pytest`, `hypothesis`) and `pytest --version` (`pytest 9.2.0`) -> all succeeded on Windows 11 x64.
  - Fresh-environment reproduction in an isolated temporary directory with only `pyproject.toml`, `.python-version`, and `uv.lock`: `uv lock --check` exited `0`, `uv sync --locked` produced an exact 28-package match with unchanged `uv.lock` hash on `Python 3.13.18`, and `uv sync --locked --no-dev` installed only the 20 runtime/transitive packages (omitting `pytest`, `hypothesis`, and dev-only transitives).
- **Provisional caveat:** `uv.lock` remains **provisional** until Phase 1 and Phase 2 compatibility checks pass. No WebView2 UI behavior, PDF/DOCX extraction accuracy, or font rendering is claimed yet.

## Ordered implementation phases

These phases preserve Decision 022's functional milestones while Decision 026
replaces the packaging gates with demonstration checks. The UI check establishes
that the selected interface and bridge work; it does not require an executable
bundle or completion of every display feature before formal-core development.

| Phase | Deliverable | Completion evidence |
| --- | --- | --- |
| 0. Environment preparation | Minimal project declaration, candidate resolution, version record. | **Done (2026-12-06, provisional):** `pyproject.toml`, `.python-version`, and provisional `uv.lock` verified on Windows 11 x64 (`uv 0.13.9`, `CPython 3.13.18`); fresh `--locked` and `--locked --no-dev` syncs and basic imports passed. `uv.lock` remains provisional until Phase 2 passes; no UI or format compatibility is claimed yet. |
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
