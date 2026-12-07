# PrivataPH

PrivataPH is an academic, local-first desktop document-redaction application for
selected Philippine identifier formats. Its educational core constructs and
explains regular-expression syntax trees, tagged finite automata, and deterministic
redaction rather than delegating recognition to a platform regex engine.

**Status:** Phases 0–6 complete and offline-demonstration ready on Windows 11 x64 (`uv 0.13.13` in the latest setup verification, managed `CPython 3.13.18 x64`, Evergreen WebView2 `158.0.4370.61`). Finding navigation and repaired DOCX table previews are implemented with user functional acceptance recorded in [current preview acceptance and retained limits](docs/TESTING.md#current-preview-acceptance-and-retained-limits). Latest scoped regressions: `315 passed, 11 skipped, 6 deselected`, plus two viewer tests and all eleven distinct opt-in real-Word cases passed separately. The last unfiltered full-suite result remains the historical `312 passed, 4 skipped`; see [verification evidence](docs/TESTING.md#docx-table-original-preview-fix-slice-2--2026-12-07) for commands and exclusions. `uv.lock` is verified and Cytoscape.js `3.35.0` and static Noto Sans `2.015` assets are vendored under [assets/vendor/](assets/vendor/ASSETS.md). Optional PyInstaller portable packaging remains deferred future work under [Decision 026](docs/DECISIONS.md#decision-026-demonstration-first-delivery).

## Begin development

Start with [the implementation plan](docs/IMPLEMENTATION_PLAN.md#start-here-next-time):
Phases 0–6 (environment lock, UI feasibility, adapter feasibility, formal automata core & Paste/TXT pipeline, production PDF ingestion/export, production DOCX ingestion/export, and Phase 6 hardening, measured limits, and offline demonstration rehearsal) are complete on Windows 11 x64.
The delivery target is a working app on a prepared demonstration machine;
portable packaging and installation-free deployment remain optional future work per Decision 026.
The selected target is Windows 11 x64. Verified setup, launch, benchmark, and test commands are listed below.

### Tested development environment (Phases 0–6 verified)

- **Target platform verified:** Windows 11 x64 (`10.0.26300`, `AMD64`), Evergreen WebView2 `158.0.4370.61`
- **Tooling and runtime:** `uv 0.13.9` and uv-managed standard (non-freethreaded) `CPython 3.13.18 x64`
  - Note: Python `3.13` (PEP 719) is in security-fix status (end-of-life `2029-10`), and `3.13.18` is published as source-only on `python.org`, so Windows x64 binaries are obtained through `uv`'s managed Python distribution.
- **Reproducible setup commands (Windows PowerShell):**
  ```powershell
  uv python install cpython-3.13.18-windows-x86_64-none
  uv lock --check
  uv sync --locked
  ```
  - Runtime-only sync (excluding dev/test dependencies): `uv sync --locked --no-dev`
  - If an older global `uv` installation cannot be updated in place (e.g., locked by running `uv`/`uvx` processes), run `uvx --from uv==0.13.9 uv <command>` with the same arguments.
- **Launch the desktop application (Windows PowerShell):**
  ```powershell
  .\.venv\Scripts\python.exe -m privataph
  ```
- **Verified checks (Windows PowerShell):**
  ```powershell
  .\.venv\Scripts\python.exe -m privataph --self-test
  .\.venv\Scripts\pytest.exe -v
  .\.venv\Scripts\python.exe spikes/benchmark_phase6_limits.py
  ```
- **Supported scope & measured limits:** Supports Paste plain text, strict UTF-8 `.txt`, ordinary upright single-column machine-readable `.pdf`, and narrowed `.docx` (body paragraphs and ordinary non-nested tables), exporting non-destructive verified sanitized `.txt`, regenerated `.pdf`, and regenerated `.docx`. Measured Windows 11 x64 admission limits (`ApplicationLimits`, `is_measured=True`): `5 MiB` max source bytes, `500,000` pasted/extracted characters, `10,000` logical units, `50` PDF pages / `25,000` PDF xref objects, `500` DOCX ZIP members / `15 MiB` expanded XML, `5,000` findings, and `30.0 s` cooperative processing budget (see [TESTING.md](docs/TESTING.md#measurement-record)).
- **Original-page preview and finding navigation:** PDF inputs display their original pages directly, without Word conversion, with yellow highlights for verified findings, including supported line wraps. For DOCX, desktop Microsoft Word prepares original pages in the background; source-cell bookmarks preserve table highlights even when Word merges adjacent tables. Use a finding's **Jump to page** action to open its original-preview page, or **Show in text** to reveal and focus its exact extracted passage. The active finding stays marked in the table and text preview. Unavailable page targets disable only the page action, with a reason shown. Previous/Next and Extracted text remain available; missing Word or a preview failure keeps the text fallback. Original pages contain unredacted content, do not remove coverage warnings, and are separate from sanitized exports.
- **Export operation:** Generation and verification run on the same single worker as import/analysis. The interface polls progress and displays the receipt after completion. Cancel or Close invalidates an active export and waits for temporary-output cleanup; cancellation is cooperative. A failed export keeps the reviewed content available for retry or TXT fallback.
- **Explicit non-goals & demo kit:** No OCR or scanned-image text extraction, no free-form named-entity recognition (NER), no `.doc`/`.docm` support, and no PyInstaller portable bundle required under Decision 026. Ready-to-run synthetic offline demo fixtures live in [demo_kit/](demo_kit/README.md).

## Documentation and reading order

| Document | Authoritative subject |
| --- | --- |
| [PRD](docs/PRD.md) | Product purpose, scope, required behavior, requirement IDs, and acceptance criteria. |
| [Pattern catalog](docs/PATTERN_CATALOG.md) | Exact identifier languages, boundaries, priorities, classification policies, and sources. |
| [Architecture](docs/ARCHITECTURE.md) | Current design, module/data contracts, runtime, UI bridge, adapters, export, and recorded dependency versions. |
| [Testing](docs/TESTING.md) | Verification methods, requirement coverage, synthetic fixtures, measurement records, and demonstration checks. |
| [Implementation plan](docs/IMPLEMENTATION_PLAN.md) | Immediate next task, ordered delivery, and completion evidence. |
| [Decisions](docs/DECISIONS.md) | Accepted decisions 001–027, rationale, and explicit supersession guidance. |
| [Agent instructions](AGENTS.md) | Repository-specific instructions for coding agents. |

Each rule has one current home. Decision history can repeat earlier context, but
later, more specific accepted decisions control superseded wording. Architecture
selections cannot expand product scope or weaken catalog/privacy requirements.
If documents conflict, reconcile the conflict explicitly before implementation.

## Contributing

1. Choose a bounded task from the implementation plan and coordinate ownership
   with the team. Link the relevant requirement IDs and decisions in its issue
   or task description.
2. Work on a short-lived branch from the agreed shared branch. Use a descriptive
   name such as `docs/contributor-guide` or `feat/catalog-parser`.
3. Keep changes small. Preserve module boundaries and use synthetic fixtures.
   A new dependency or design change needs a concrete reason tied to the task.
4. Run the checks appropriate to the change. Documentation changes require link
   and consistency checks; implementation checks follow TESTING.md. Report what
   ran, what passed, and anything still unverified.
5. Open a pull request with the problem, resulting behavior, requirement/issue
   references, verification evidence, and documentation impact. Obtain a teammate
   review before merging; no PR template is required.
6. Make focused commits describing the change. Update the authoritative document
   when behavior or design changes; record new accepted design decisions with the
   next unused ID. Do not rewrite historical IDs or treat a proposal as accepted.

These are the initial team conventions. Select the repository host, shared-branch
name, and any enforced review settings when the shared repository is established.

### Data and repository hygiene

Never commit real personal data, participant documents, source/output samples from
users, secrets, document-derived traces, or raw-value diagnostics. Use synthetic
examples with independently specified expectations. Keep private local inputs in
the ignored `local-data/` directory; an ignore rule is not permission to use real
data in shared fixtures. Inspect the intended file list before staging.

Track the active documentation and repository context files. The root `archive/`
and generated `graphify-out/` folders are local-only and excluded from Git; teammates
should not need them to understand or develop the project. Historical material
is not a second active specification. Retain it locally rather than deleting
sources incidentally. Generated graphs must be rebuilt against the current docs
before being used and are never authoritative.

Repository ownership and licensing have not been settled by these documents.
Agree on reuse terms before public distribution. Third-party bundled assets must
retain their licenses and exact version records when added.

## Project boundaries

The initial catalog contains PhilSys PCN, BIR TIN, SSS number, PhilHealth PIN,
Pag-IBIG MID, and Philippine mobile numbers. Supported final inputs are paste,
UTF-8 TXT, ordinary machine-readable PDF, and narrowed DOCX; outputs are redacted
TXT, newly generated sanitized PDF, and newly generated sanitized DOCX. DOCX output is accepted under [Decision 027](docs/DECISIONS.md#decision-027-regenerated-sanitized-docx-output): a fresh package of sanitized paragraphs and ordinary tables, with package/XML checks, reopened-text comparison, and a zero-hit rescan before publication. Original-container editing and exact source formatting remain excluded. Exact scope is in the PRD and catalog.

Every selected format-and-boundary match is masked, even without a label. A match
is not proof of issuance. PrivataPH supports privacy-preserving preparation; it
does not establish legal compliance, certification, or universal anonymization.
