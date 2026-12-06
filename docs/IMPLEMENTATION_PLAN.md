# PrivataPH Implementation Plan

- **Updated:** 2026-12-06
- **Status:** Phases 0, 1, and 2 complete on Windows 11 x64 (`uv.lock` promoted from provisional to passing for Phases 0–2); formal core and application implementation starts at Phase 3.

## Start here next time

Phases 0, 1 (desktop UI feasibility), and 2 (adapter/dependency feasibility) have
passed on Windows 11 x64, and `uv.lock` is promoted from provisional to a
verified dependency lock for the tested feasibility profile. There is still no
formal automata core, catalog parser, production adapter/exporter, or full UI.

### Next task: Phase 3 — First vertical milestone

**Question:** Can the versioned YAML catalog, restricted expression parser,
Thompson ε-NFA, subset construction, dead-state completion, tagged minimization,
bounded whole-input transducer, classification resolver, review/acknowledgement
gates, bounded educational views, paste/TXT ingestion, and TXT export run end to
end with exact tagged equivalence and reference-controller checks?

**Prerequisites:** Read [PATTERN_CATALOG.md](PATTERN_CATALOG.md),
[ARCHITECTURE.md](ARCHITECTURE.md#5-catalog-and-data-contracts), and
[TESTING.md](TESTING.md), and sync the locked environment from the repository
root (`uv sync --locked`, or `uvx --from uv==0.13.9 uv sync --locked` if an older
global `uv` is active).

### Phases 1 and 2 verification record (2026-12-06)

- **Installed Evergreen WebView2 runtime:** `Microsoft Edge WebView2 Runtime` version `158.0.4370.61` (`HKLM\SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}`).
- **Vendored local assets (`assets/vendor/`):**
  - `Cytoscape.js 3.35.0` (`assets/vendor/cytoscape/cytoscape.min.js`, `442,752` bytes, `MIT` license in `assets/vendor/cytoscape/LICENSE`).
  - `Noto Sans 2.015` static hinted TTFs (`NotoSans-Regular.ttf` `621,572` bytes; `NotoSans-Bold.ttf` `631,484` bytes; `SIL OFL 1.1` in `assets/vendor/noto-sans/OFL.txt`).
- **Phase 1 UI bridge & cleanup (`spikes/phase1_ui_feasibility.py --self-test`, `tests/test_phase1_ui_feasibility.py`):**
  - Direct-HTML `pywebview==6.2.1` launch (`gui='edgechromium'`, `http_server=False`, `private_mode=True`) verified `webview.http.global_server is None`.
  - Allowlisted `FeasibilityBridge` exposed only `get_synthetic_demo` (`api_keys == ["get_synthetic_demo"]`).
  - Bundled Cytoscape `3.35.0` rendered `7` states and `7` edges (`bbox: 266x345`) with `external_asset_count == 0`, `storage_status == "opaque_origin_blocked"`, and verified trace step transitions (`0 -> 1 -> 0`).
  - Operation-owned temporary WebView2 profile (`privataph-wv2-*` via `storage_path`) was populated during execution and removed on exit (`cleaned_by_pywebview == True`, `profile_dir_exists_after_exit == False`).
  - **Implementation finding:** Calling `window.evaluate_js(...)` synchronously inside `winforms` `window.events.closing` deadlocks the WinForms UI message loop; DOM state clearing on window close is therefore triggered from JS `pagehide`/`beforeunload` handlers while `window.events.closing` resets Python-side state.
- **Phase 2 synthetic probes (`spikes/generate_phase2_probes.py`, `tests/test_phase2_adapter_feasibility.py`, `tests/fixtures/phase2_probes/expectations.json`):**
  - **TXT:** Strict UTF-8 decoding with optional BOM stripping, CRLF/CR to LF normalization, preserved trailing empty logical line, exact non-BMP (`📄`) code-point span `[49, 60)` vs UTF-16 span `[50, 61)`, and `UnicodeDecodeError` on invalid UTF-8 bytes.
  - **PDF (`pdfplumber==0.11.11`, `pypdf==7.1.1`):** Ordinary 2-page A4 probe extracted expected text on both pages with `x_tolerance=3, y_tolerance=3` and multi-line `top` coordinate records; rejected probes verified encryption (`is_encrypted == True`), page/character rotation (`/Rotate == 90`, `upright == False`), image-only (`0` chars, `>= 1` image), and `/AcroForm` field detection.
  - **DOCX (`docx2python==3.7.2`, `lxml==6.1.3`):** Ordinary probe concatenated formatting-split `<w:r>` runs into `"TIN: 000-111-222"`, preserved `"Applicant: Niño Santos"`, and extracted the 2x2 table as separate label/value cells; narrow entity-safe `lxml` XML inspection detected non-empty headers, footnotes, and nested tables (`<w:tc>//<w:tbl>`) on `unsupported_structures.docx`.
  - **Implementation findings:** `docx2python 3.7.2` raises `KeyError: 'r'` if `word/document.xml` omits `xmlns:r` on `<w:document>`, and flattens nested tables as separate top-level blocks while injecting `----footnoteN----` markers—confirming the need for `lxml` coverage checks and adapter error translation in Phase 5.
  - **Sanitized PDF (`reportlab==5.1.0` + static `Noto Sans 2.015`):** `TTFont` registration and `face.charWidths` glyph-coverage pre-check passed for Latin/accented text and flagged unsupported glyphs (`漢`, `📄`); multi-page A4 (20 mm margins, 11 pt/15 pt) output with XML-escaped markup, ligature-sensitive words, and a Platypus table reopened in `pypdf` with exact Unicode-whitespace-stripped code-point equality and zero leaked placeholder identifiers.
- **Suite & lock promotion:**
  - `.\.venv\Scripts\pytest.exe -v`: `10 passed in 2.71s`.
  - `uvx --from uv==0.13.9 uv lock --check` and `uvx --from uv==0.13.9 uv sync --locked`: exited `0` (29 locked entries, 28 packages checked; `uv.lock` SHA-256 `3C4EDDF81D20CF796FC71906DED0C734D9BB9B2D5A98AD9B8DC7623F17366688`).
- **Still unverified (pending Phases 3–6):** Full UI tabs/review screens, formal catalog YAML parser and automata compiler/scanner/resolver, production PDF/DOCX adapters and exporters, fixture-backed PDF visual-wrap numeric thresholds, measured admission/memory limits, and offline end-to-end demonstration rehearsal.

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
| 0. Environment preparation | Minimal project declaration, candidate resolution, version record. | **Done (2026-12-06):** `pyproject.toml`, `.python-version`, and `uv.lock` verified on Windows 11 x64 (`uv 0.13.9`, `CPython 3.13.18`); promoted from provisional after Phases 1–2 passed (`SHA-256: 3C4EDDF81D20CF796FC71906DED0C734D9BB9B2D5A98AD9B8DC7623F17366688`). |
| 1. Desktop UI feasibility | Minimal direct-HTML pywebview window using installed Evergreen WebView2, one representative synthetic graph/trace, and one allowlisted Python bridge call. | **Done (2026-12-06):** Verified `pywebview 6.2.1` + Evergreen WebView2 `158.0.4370.61` (`http_server=False`, `private_mode=True`), vendored Cytoscape.js `3.35.0` (0 external assets), single bridge method `get_synthetic_demo`, trace playback, and temp-profile cleanup via `spikes/phase1_ui_feasibility.py --self-test` and `tests/test_phase1_ui_feasibility.py`. |
| 2. Adapter/dependency feasibility | Compact PDF/DOCX extraction checks against independently specified synthetic expectations. | **Done (2026-12-06):** Verified synthetic TXT, PDF (`pdfplumber 0.11.11`, `pypdf 7.1.1`), DOCX (`docx2python 3.7.2`, `lxml 6.1.3`), and ReportLab `5.1.0` + Noto Sans `2.015` sanitized PDF round-trip via `tests/test_phase2_adapter_feasibility.py` (`10 passed`); no pin changes needed and `uv.lock` promoted. |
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
