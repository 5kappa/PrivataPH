# PrivataPH Implementation Plan

- **Updated:** 2026-12-07
- **Status:** Phases 0–6 complete and offline-demonstration ready on Windows 11 x64 (`uv.lock` verified, latest full pytest suite `312 passed, 4 skipped`; the four opt-in real-Word checks separately passed outside the sandbox); optional portable packaging remains deferred per Decision 026.

## Start here next time

Phases 0–6 (environment lock, desktop UI feasibility, adapter/dependency feasibility,
formal automata core & Paste/TXT vertical milestone, production PDF ingestion/export,
production DOCX ingestion/export, and Phase 6 hardening, measured limits, and offline
demonstration rehearsal) are complete and verified on Windows 11 x64.

### Current milestone status: Offline Demonstration Ready (Phases 0–6 Verified)

- **Launch offline desktop app:** `.\.venv\Scripts\python.exe -m privataph`
- **Verify automated live WebView2 check:** `.\.venv\Scripts\python.exe -m privataph --self-test`
- **Verify full test suite:** `.\.venv\Scripts\pytest.exe -v` (latest full suite: `312 passed, 4 skipped`; real-Word checks separately passed)
- **Synthetic offline demo fixtures:** [demo_kit/README.md](../demo_kit/README.md) (`01_paste_and_txt_showcase.txt`, `02_ordinary_text_document.pdf`, `03_ineligible_scanned_image_only.pdf`, `04_ordinary_split_runs_and_table.docx`)
- **Optional future work (not required by Decision 026):** PyInstaller one-folder packaging and installation-free clean-machine distribution.

### Current output scope and follow-up status

[Decision 027](DECISIONS.md#decision-027-regenerated-sanitized-docx-output) accepts
TXT, regenerated PDF, and regenerated DOCX output. DOCX is built only from
sanitized content; input coverage, review/warning gates, source protection,
verification, and publication checks remain required. The existing Phase 5
implementation and tests provide the DOCX output behavior; this decision records
its accepted scope rather than a new implementation milestone.

Post-phase fixes block unexamined images, coordinate exports through the single
worker (including the cleanup-completion race), and isolate core imports from
PDF/DOCX adapters. PDF original-page previews and verified single-line/wrapped
finding highlights are implemented; the user verified the PDF application output.
The latest full suite is `312 passed, 4 skipped`, with all four opt-in real-Word
checks separately passing outside the sandbox; detailed
commands, environments, and limitations are in [TESTING.md](TESTING.md).
UI/Review redesign and large-diagram readability remain deferred discussion work.

Finding navigation is implemented: Show in text reveals the exact extracted
passage, and Jump to page opens the original PDF or converted-DOCX preview page.
Source-cell bookmarks repair DOCX table mappings when Word merges adjacent tables.
The user confirmed the navigation and repaired table behavior; see
[current preview acceptance and retained limits](TESTING.md#current-preview-acceptance-and-retained-limits).
Latest scoped regressions passed `315` tests, with `11` opt-in Word checks skipped
and `6` application cases deselected; two viewer tests and all eleven distinct
Word cases passed separately. The full unfiltered suite was not rerun. Further
UI work and a dedicated PDF viewer remain separate tasks.

The phase records below preserve evidence at the time of each phase. Earlier
pending/provisional statements and the original `201 passed` count are historical;
the current status above and later verification records control.

### Phase 6 verification record (2026-12-06)

- **Measured hardware admission & memory limits (`privataph/application/limits.py`, `spikes/benchmark_phase6_limits.py`):**
  - Recorded on Windows 11 Home 64-bit (`10.0.26300`, AMD64), AMD Ryzen AI 7 350 (`8 cores / 16 logical`), `15.29 GiB` RAM, `CPython 3.13.18 x64`, `uv 0.13.9`, Evergreen WebView2 `158.0.4370.61`, `uv.lock` SHA-256 `3c4eddf81d20cf796fc71906ded0c734d9bb9b2d5a98ad9b8dc7623f17366688` (full table in [TESTING.md](TESTING.md#measurement-record)).
  - Added per-page `page.flush_cache()` cleanup in `privataph/documents/pdf_adapter.py`, cooperative cancellation & deadline checks in `_inspect_pypdf_eligibility` and `privataph/documents/text_adapter.py`, and fixed `PrivataPHService._run_analysis_job` `finally` cleanup so cancelled background jobs transition cleanly `CANCELLING -> IDLE` without getting stuck.
  - Promoted `ApplicationLimits.is_measured = True` with measured bounds: `max_source_bytes = 5 MiB`, `max_paste_chars = 500,000`, `max_extracted_chars = 500,000`, `max_units = 10,000`, `max_pdf_pages = 50`, `max_pdf_objects = 25,000`, `max_docx_zip_members = 500`, `max_docx_expanded_bytes = 15 MiB`, `max_findings = 5,000`, `max_processing_seconds = 30.0`.
  - At-limit isolated-process benchmarks stayed well under ceiling: `500,000`-char TXT analyzed in `897.8 ms` (`80.33 MiB` peak RSS); `50`-page A4 PDF analyzed in `1,630.8 ms`, exported/verified in `365.5 ms` (`192.93 MiB` peak RSS); `5,000`-paragraph DOCX analyzed in `1,025.9 ms`, exported/verified in `766.8 ms` (`102.38 MiB` peak RSS); `10,000`-unit DOCX analyzed in `1,432.1 ms` (`119.79 MiB` peak RSS); mid-flight `50`-page PDF cancellation reached `IDLE` in `25.8 ms`.
- **Security, privacy & core invariant audit (`tests/test_phase6_hardening_and_demo.py`, `tests/test_phase3b_bridge_and_ui.py`):**
  - Verified zero `re`/`regex` imports across every module in `privataph/`, zero external URLs or network fetch APIs in `privataph/ui/assets/`, `http_server_is_none == True`, exact 11 allowlisted `PrivataPHBridge` methods, `storage_status == "opaque_origin_blocked"`, DOM wipe on close/exit (`dom_wiped_after_close == True`), automatic WebView2 temp profile cleanup (`profile_dir_exists_after_exit == False`), and intact interactive window surfacing (`WM_CLOSE` & `SIGINT`).
- **Self-contained synthetic offline demo kit & rehearsal (`demo_kit/`, `spikes/generate_phase6_demo_kit.py`):**
  - Created strictly synthetic fixtures covering Paste/TXT (`01_paste_and_txt_showcase.txt` with overlapping 12-digit IDs, boundary edges, and non-BMP emoji), ordinary 2-page PDF (`02_ordinary_text_document.pdf`), ineligible scanned PDF (`03_ineligible_scanned_image_only.pdf` -> `PDF_IMAGE_ONLY`), and ordinary split-run/table DOCX (`04_ordinary_split_runs_and_table.docx`), verified end-to-end against `demo_kit/expectations.json`.
- **Verification gate results (2026-12-06):** `.\.venv\Scripts\pytest.exe -v` (`201 passed`), `.\.venv\Scripts\python.exe -m privataph --self-test` (`"ok": true`), `uvx --from uv==0.13.9 uv lock --check` (exit `0`).

### Phase 5 verification record (2026-12-06)

- **Production DOCX ingestion adapter (`privataph/documents/docx_adapter.py`, `docx2python==3.7.2`, `lxml==6.1.3`):**
  - Enforces bounded ZIP preflight and streaming expansion checks (`max_docx_zip_members = 500`, `max_docx_expanded_bytes = 25 MiB` provisional bounds in `ApplicationLimits`) without leaking file paths or raw text: rejects malformed/non-ZIP archives and invalid XML (`DOCX_MALFORMED`), OLE2/ZIP-encrypted files (`DOCX_ENCRYPTED`), legacy binary `.doc` (`DOCX_LEGACY_DOC_UNSUPPORTED`), macro-enabled/VBA packages (`DOCX_MACRO_UNSUPPORTED`), image-only DOCX with zero body/table text (`DOCX_IMAGE_ONLY`), text-empty DOCX (`DOCX_EMPTY_TEXT`), and excessive member/expanded limits (`DOCX_TOO_MANY_MEMBERS`, `DOCX_EXPANDED_TOO_LARGE`).
  - Runs entity-safe, network-free `lxml` inspection (`resolve_entities=False`, `no_network=True`, `dtd_validation=False`, `load_dtd=False`, `huge_tree=False`) to emit `BLOCKING` warnings for out-of-scope constructs: non-empty headers (`DOCX_UNSUPPORTED_HEADER`), footers (`DOCX_UNSUPPORTED_FOOTER`), user footnotes (`DOCX_UNSUPPORTED_FOOTNOTES`), user endnotes (`DOCX_UNSUPPORTED_ENDNOTES`), comments (`DOCX_UNSUPPORTED_COMMENTS`), nested tables (`DOCX_NESTED_TABLE`), text boxes/shape text (`DOCX_UNSUPPORTED_TEXTBOX`), tracked changes (`DOCX_TRACKED_CHANGES`), embedded OLE/attachments (`DOCX_UNSUPPORTED_EMBEDDINGS`), legacy form fields (`DOCX_UNSUPPORTED_FORM_FIELDS`), and non-empty content controls (`DOCX_UNSUPPORTED_CONTENT_CONTROLS`), plus `BLOCKING` `DOCX_EMBEDDED_IMAGES_NOT_INSPECTED` when embedded images accompany extracted body/table text.
  - Reconstructs logical text across split styled `<w:r>` runs with `SoftJoin(offset, reason="xml_run_merge")` metadata (while patching missing `xmlns:r` in-memory for `docx2python 3.7.2` resilience), separates explicit `<w:br/>`/`<w:cr/>` line breaks with `BoundaryKind.LINE_BREAK`, retains `UnitKind.PARAGRAPH` and `UnitKind.TABLE_CELL` units with `AnchorPrecision.CONTAINER` anchors and `PARAGRAPH_BREAK`/`CELL_BREAK`/`ROW_BREAK` boundaries, and emits `RelationshipKind.ADJACENT_TABLE_LABEL` strictly for directly adjacent left-to-right cells in ordinary non-nested table rows.
- **Sanitized-only DOCX exporter (`privataph/exporters/docx_exporter.py`):**
  - Accepts only validated `SanitizedDocument` (enforcing zero imports from `NormalizedDocument` or `docx_adapter`), constructs a fresh minimal OOXML `.docx` package (`[Content_Types].xml`, `_rels/.rels`, `word/_rels/document.xml.rels`, `docProps/core.xml`, `word/document.xml`) with zero source metadata, annotations, revisions, headers, or embedded attachments, validates XML character legality (`DOCX_INVALID_XML_CHAR`), writes to an operation-owned temp file in the destination directory, reopens to verify exact archive parts, well-formed XML, `docx2python` Unicode-whitespace-stripped parity, and `count_actionable_hits == 0` rescan parity, and publishes atomically without mutating the source file.
- **Desktop UI & allowlisted bridge integration (`privataph/application/service.py`, `privataph/bridge/api.py`, `privataph/ui/assets/`):**
  - Preserved the exact 11 allowlisted `PrivataPHBridge` methods (`open_file` accepts `"all" | "txt" | "pdf" | "docx"`, `export` accepts `"txt" | "pdf" | "docx"`, `.doc`/`.docm` rejected with `UNSUPPORTED_FORMAT`), wired `Open DOCX…` and `Export Sanitized DOCX…` behind the mandatory review and warning-acknowledgement gate, and displays `[split-runs]`/`table_cell` container anchors and adjacent-label summary counts cleanly with session-switch and `Close Document` state clearing.
- **Verified synthetic corpus & tests (`tests/fixtures/phase5_docx/`, `tests/test_phase5_docx_pipeline.py`):**
  - Verified split-run TIN/PCN/overlapping 12-digit IDs, non-BMP emoji UTF-16 offset mapping, `ADJACENT_TABLE_LABEL` disambiguation vs non-adjacent 3-column rejection, hard `<w:br/>` boundary preservation, all rejection/warning gates, raw-XML zero-leak checks across every exported `.docx` ZIP member, roundtrip re-scan (`findings == ()`), and cross-format TXT/PDF/DOCX exports.
- **Verified (Phases 0–6):** Measured hardware admission/memory limits (`ApplicationLimits.is_measured = True`) and offline end-to-end demonstration rehearsal completed in Phase 6; optional PyInstaller portable packaging remains deferred per Decision 026.

### Phase 4 verification record (2026-12-06)

- **Production PDF ingestion adapter (`privataph/documents/pdf_adapter.py`, `pdfplumber==0.11.11`, `pypdf==7.1.1`):**
  - Enforces preflight eligibility and structural checks cleanly without raw PII or path leakage: rejects malformed/non-PDF bytes (`PDF_MALFORMED`), encrypted/password-protected PDFs (`PDF_ENCRYPTED`), empty/zero-page PDFs (`PDF_EMPTY`), image-only/scanned PDFs (`PDF_IMAGE_ONLY`, zero OCR scope creep), text-empty PDFs (`PDF_EMPTY_TEXT`), page/character rotations (`PDF_ROTATED_UNSUPPORTED` via `/Rotate != 0` and glyph matrix/`upright` inspection), AcroForm/Widget fields (`PDF_FORM_UNSUPPORTED`), embedded file attachments (`PDF_ATTACHMENTS_UNSUPPORTED`), and multi-column/uncertain reading order (`PDF_UNCERTAIN_READING_ORDER`).
  - Emits `BLOCKING` warnings for mixed image-only pages (`PDF_IMAGE_ONLY_PAGE`), text-bearing annotations (`PDF_UNEXAMINED_ANNOTATIONS`), and borderline uncertain hyphenated line splits (`PDF_UNCERTAIN_LINE_SPLIT`), and `BLOCKING` warnings for embedded images on text-bearing pages (`PDF_EMBEDDED_IMAGES_NOT_INSPECTED`).
  - Retains `AnchorPrecision.REGION` page-and-bounding-box anchors (`page_index`, `bbox`, `container_id`) and `SoftJoin` records (`visual_line_wrap`, `hyphen_wrap_continuation`), while preserving `PARAGRAPH_BREAK` and `PAGE_BREAK` hard structural boundaries.
- **Measured / fixture-calibrated PDF visual-wrap & multi-column geometry (`PdfGeometryConfig`):**
  - Calibrated on A4 (`595.28 × 841.89 pt`) single-column and two-column fixtures using `Noto Sans 2.015` (`11 pt` body, `15 pt` leading) in `tests/fixtures/phase2_probes/ordinary_single_col.pdf` and `tests/fixtures/phase4_pdf/`:
    - Extraction tolerances: `x_tolerance_pt = 3.0`, `y_tolerance_pt = 3.0`.
    - Font & vertical continuity: `max_font_height_diff_ratio = 0.15`, `min_wrap_vertical_gap_ratio = -0.25`, `max_wrap_vertical_gap_ratio = 0.65`, `max_wrap_line_step_ratio = 1.65`.
    - Margin & indentation: `max_left_margin_delta_pt = 6.0`, `max_first_line_indent_pt = 36.0`, `min_prose_span_page_ratio = 0.55`.
    - Right-margin wrap & overflow proof: `min_wrap_line_fill_ratio = 0.65`, `wrap_overflow_tolerance_pt = 14.0` (verified to join visually wrapped labels, space-grouped mobile numbers, and hyphen-wrapped PCN/TIN tokens while keeping short standalone tight-spaced lines separated).
    - Multi-column gutter rejection: `multi_col_min_gutter_pt = 36.0`, `multi_col_min_gutter_font_ratio = 3.0`, `multi_col_min_side_width_pt = 40.0`, `multi_col_min_aligned_rows = 2`.
- **Sanitized-only PDF exporter (`privataph/exporters/pdf_exporter.py`, `reportlab==5.1.0` + `Noto Sans 2.015`):**
  - Accepts only validated `SanitizedDocument` (never `NormalizedDocument` or source containers), runs pre-generation font glyph coverage checks (`PDF_FONT_COVERAGE_UNSUPPORTED`, leaving TXT export available), renders fresh A4 portrait pages (`20 mm` margins, `11 pt` / `15 pt` leading, XML-escaped, `embeddedHyphenation=0`, `splitLongWords=1`), writes to an operation-owned temp file in the destination directory, reopens via `pypdf` to verify exact Unicode-whitespace-stripped code-point equality and `count_actionable_hits == 0` rescan parity, and publishes atomically without modifying source files.
- **Desktop UI & allowlisted bridge integration (`privataph/application/service.py`, `privataph/bridge/api.py`, `privataph/ui/assets/`):**
  - Preserved the exact 11 allowlisted `PrivataPHBridge` methods (`open_file` accepts `"all" | "txt" | "pdf"`, `export` accepts `"txt" | "pdf"`), wired `Open PDF…` and `Export Sanitized PDF…` behind the mandatory review/warning-acknowledgement gate, and displays page/unit/visual-wrap metadata and page-scoped warnings/anchors without browser persistence.
- **Still unverified (pending Phases 5–6):** Production DOCX adapter (`ADJACENT_TABLE_LABEL` and `lxml` coverage checks), measured hardware admission/memory limits (`ApplicationLimits.is_measured` remains `False` with provisional bounds), and offline end-to-end demonstration rehearsal.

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
- **Still unverified from Phases 1–2 (for Phases 5–6):** Production DOCX adapter (`docx2python`/`lxml` integration), measured hardware admission/memory limits, and offline end-to-end demonstration rehearsal.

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
| 3. First vertical milestone | Catalog, full automata compiler, scanner, resolver, review, bounded educational views, paste/TXT input, TXT export. | **Done (2026-12-06):** Verified bundled `patterns.yaml` v1.0.1, zero `re`/`regex` core imports, exact NFA/DFA & minimized-DFA equivalence, Hypothesis differential parity vs two-pass oracle, review/warning gates, TXT pipeline, and live WebView2 `--self-test` & WM_CLOSE/SIGINT cleanup. |
| 4. PDF milestone | Ordinary justified-order PDF ingestion, anchors/warnings, regenerated PDF output. | **Done (2026-12-06):** Verified `pdf_adapter.py` (`pypdf 7.1.1` + `pdfplumber 0.11.11`), calibrated `PdfGeometryConfig` visual-wrap/multi-column thresholds across `tests/fixtures/phase4_pdf/`, `pdf_exporter.py` (`reportlab 5.1.0` + `Noto Sans 2.015`) roundtrip & rescan verification, UI/bridge integration, and `test_phase4_pdf_pipeline.py`. |
| 5. DOCX milestone | Body paragraphs and ordinary non-nested tables, including adjacent label/value context. | **Done (2026-12-06):** Verified `docx_adapter.py` (`docx2python 3.7.2` + entity-safe `lxml 6.1.3`), split-run `SoftJoin` & `ADJACENT_TABLE_LABEL` extraction, `docx_exporter.py` raw-XML & roundtrip rescan verification, UI/bridge integration, and `test_phase5_docx_pipeline.py` across `tests/fixtures/phase5_docx/`. |
| 6. Demonstration rehearsal | Working app on the prepared machine, documented setup/launch, locked dependencies, local assets/licenses, and synthetic demonstration fixtures. | **Done (2026-12-06):** Measured admission limits (`is_measured=True`) via `spikes/benchmark_phase6_limits.py`, security/privacy invariant audit, synthetic `demo_kit/` offline rehearsal (`test_phase6_hardening_and_demo.py`), `201 passed` in `pytest`, `--self-test` `"ok": true`, and `uv lock --check` exit `0`. |

The first formal implementation milestone is paste/TXT; PDF and DOCX remain
required final formats. Feasibility checks happen early to reveal library and
UI and adapter problems before the formal core is tied to them. Portable packaging
is optional future work and does not gate any phase above.

## Demonstration evidence established (Phases 0–6)

- Passing dependency lock (`uv lock --check` exit `0`) and tested Python/toolchain versions (`uv 0.13.9`, `CPython 3.13.18 x64`).
- Installed Evergreen WebView2 `158.0.4370.61`, recorded Windows 11 x64 hardware profile, verified setup/launch instructions (`.\.venv\Scripts\python.exe -m privataph`), and vendored local assets/licenses (`Cytoscape.js 3.35.0`, `Noto Sans 2.015`).
- Measured admission limits and isolated-process latency/peak-RSS evidence on recorded hardware ([TESTING.md](TESTING.md#measurement-record)).
- Production Paste, TXT, PDF, and DOCX workflows and automated offline/privacy/cancellation/demo-kit rehearsal (`tests/test_phase6_hardening_and_demo.py`, `201 passed`).
- Optional future work (deferred under Decision 026): PyInstaller portable packaging and installation-free clean-machine bundle.

Limits and detailed format acceptance measurements are final demonstration gates, not reasons
to postpone every formal-core task. Apply conservative development bounds without
presenting them as measured supported capacities.

## Team handoff

Use one bounded issue or task per deliverable. Record its requirement/decision
references, expected evidence, and remaining blocker. Update the current status
and executable setup instructions when implementation actually changes them.
Keep assignments and daily progress in issues; this file owns delivery order.
