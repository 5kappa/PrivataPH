# Temporary plan: faithful DOCX previews

- **Created:** 2026-12-06
- **Status:** Gate 2 synthetic highlighting proof demonstrated on 2026-12-06; details below. Gate 1 remains open for privacy/history retention and disconnected-network operation. No faithful-preview application integration has run.
- **Order:** The user authorized running Gate 2 while remaining Gate 1 checks are pending, and requested a separate branch for transfer to another workstation. This changes experiment scheduling, not acceptance requirements. Review both proofs before application implementation.

This is a temporary working plan, not an accepted architecture decision or an
authorization to begin application integration. The [PRD](PRD.md) and
[architecture](ARCHITECTURE.md) remain authoritative. Keep the existing structured
DOCX previews and working review/export workflow throughout the investigation.
The related navigation task, F2, remains open in the local working ledger
`docs/FIX_LIST.md`, which is preserved outside the experiment commit.

## Gate 1: Prove faithful viewing

**Question:** Can desktop Word convert an admitted synthetic DOCX into a PDF
whose visible pages closely match Word's print layout, with reliable cleanup?

**Smallest experiment:**

- Use a small, fixed set of synthetic DOCX fixtures covering paragraphs, tables,
  fonts, margins, multiple pages, and line/page breaks. Include a document with
  layout features that the current structural preview does not preserve.
- Create an operation-owned temporary copy from the same bytes used for analysis.
  Preserve the original file; verify its hash before and after the experiment.
- Open only that copy in a conversion-owned Word instance and export a temporary
  PDF. Do not attach to, close, or terminate the user's existing Word session.
- Render the PDF with the installed PDF stack and compare every page against
  Word's print layout: text, tables, fonts, spacing, margins, pagination, clipping,
  and any visible omissions. Record differences rather than assigning an
  unsupported accuracy percentage.
- Exercise conversion failure and a bounded timeout. Verify that the owned Word
  instance exits and temporary DOCX/PDF/images are removed. Do not terminate a
  Word process unless its ownership has been established.
- Configure conversion to avoid macro execution and link updates; verify local,
  offline operation and assess recent-file/recovery artifacts. Do not claim
  ephemeral behaviour merely because the main temporary directory was removed.

**Record:** Fixture names and hashes, Windows/Word/Python/rendering-library
versions, installed fonts relevant to the fixtures, conversion options, elapsed
time, visual differences, and cleanup results. Keep any diagnostic artifacts
synthetic and temporary. State the question and expected outcome before running;
do not add UI or a generic conversion framework to perform the experiment.

**Pass when:** The chosen fixtures have no unexplained content or layout changes,
conversion is bounded, sources are unchanged, and cleanup has been demonstrated.
Any unsupported case or residual artifact is recorded explicitly.

**Stop here if this fails.** Report the evidence and limits; do not begin
highlighting or compensate by redesigning the application.

## Gate 2: Prove highlight accuracy

The original sequence required Gate 1 acceptance first. The user's 2026-12-06
instruction permits this synthetic proof to run in parallel with remaining
Gate 1 checks. Gate 1 stays incomplete; this is not integration authorization.

**Question:** Can findings from the existing DOCX recognition pipeline be mapped
to the correct Word text ranges without altering text or pagination?

**Smallest experiment:**

- Reuse the existing detector results and paragraph/table-cell anchors. Detection
  continues to use the DOCX pipeline, not a rescan of the converted PDF.
- Locate a candidate Word range using the finding's container and position.
  Verify its text against the expected detected span before applying a highlight
  to the temporary document. Never use a global first-match search as proof.
- Test repeated identifiers in the same and different containers, table cells,
  split formatting runs, hard breaks, identifiers wrapped across lines, and
  non-BMP Unicode before a match. Specify expected occurrences independently.
- Apply only background highlighting, export the temporary PDF, and inspect
  every expected highlight. Compare with the unhighlighted baseline from Gate 1
  to verify unchanged text, layout, and pagination.
- Record exact mappings, ambiguous mappings, and failures. Do not silently guess
  a range or expand this into a general document-alignment framework.

**Pass when:** Every claimed exact highlight covers the intended occurrence,
including the edge cases above; no unrelated occurrence is highlighted; and
text/pagination remain unchanged. Any mapping failure is identified explicitly.

**Stop here if mapping is unreliable or disproportionately complex.** Present
the results for a decision. A faithful page preview alongside the existing exact
Extracted text highlights remains a possible reduced scope; it is not
automatically selected or implemented.

## Gate 3: Review evidence, then implement

Application integration may begin only after both proofs have passed and their
results, limitations, and proposed scope have been reviewed and accepted.

The implementation proposal should be based on those results, not speculative
infrastructure. Its expected minimum scope is:

- An original-page DOCX preview using the proven Word-to-PDF path, with a small
  single-page viewer, Previous/Next, page count, and fit-to-width display.
- Verified static highlights where the proof supports them; explicit notices for
  unsupported mappings if partial coverage is accepted during review.
- The existing structured/Extracted text preview as fallback and the redacted
  logical preview as a separate representation.
- One short-lived conversion helper with bounded execution, supervised through
  the existing worker. No persistent conversion service, additional executor,
  multi-page cache, configurable backend system, or general renderer framework.
- Generation checks, rejection of late results, source protection, and cleanup
  on document replacement, closure, failure, and application shutdown.
- Applicable regression tests, a rendered desktop walkthrough, and updates to
  the owning documentation and fix list.

Preserve recognition, all findings/classifications, review confirmation, warning
acknowledgements and blocking gates, sanitized-only exporters, source/destination
safety, offline operation, and handled-session cleanup. Preview actions or
failures must not confirm review or erase existing confirmation state. Do not
reuse document cancellation as a preview-only cancellation action.

The temporary preview PDF contains original identifiers and is not sanitized
output. Visible headers, images, or other material outside extraction coverage
must not be presented as analyzed or safe. Showing them does not remove existing
coverage restrictions. F2 selection/navigation, exact source-layout exports, and
an embedded Word editor are outside this plan's first implementation.

## Evidence and decision log

| Gate | Status | Evidence and decision |
| --- | --- | --- |
| 1. Faithful viewing | Incomplete; visual fidelity confirmed by user | COM-reflection SaveAs/Quit succeeded; user confirms the corrected two-page Word/PDF comparison matches. Shared history retention and offline trial remain open. |
| 2. Highlight accuracy | Blocked on Gate 1 review | Record results here after the experiment. |
| 3. Application integration | Blocked on both proofs and acceptance | Revise scope from evidence before implementation. |

No application change is authorized merely by updating a gate's status. Keep
this file temporary and do not stage, commit, or publish it without instruction.

## Gate 1 experiment record — 2026-12-06

**Hypothesis:** Word's PDF export will preserve the visible print layout of the
admitted synthetic fixtures. Font substitution and renderer differences are
possible confounders. This hypothesis remains untested visually: no PDF was
produced.

**Inputs:** A copy of the existing Phase 5 ordinary DOCX fixture and a generated
two-page fixture with Times New Roman/Arial, differing font sizes, margins,
paragraph spacing, ordinary tables with shading/column widths, hard line breaks,
and an explicit page break. Both contain only synthetic data. Source SHA-256:

- `gate1-ordinary.docx`: `e5eae122674ea86bb8c69a2983053799c97df13aff9a92f8f3df4e13e0f566f4`
- `gate1-styled-two-page.docx`: `52cf45dd0a8a0b0d407f4558c8a40b61be92928152e2c23581b85dc0dc2fba0f`

**Environment:** Observed Windows `10.0.26200`, project CPython `3.13.18`,
Word version `16.0`, build `16.0.14334`; Windows PowerShell COM automation in STA.
Fixture creation used bundled `python-docx 1.2.0`. The existing project PDF stack
was intended for rendering but was not reached. Requested fonts were Times New
Roman and Arial; font availability was not verified before the stall.

**Attempt 1:** Ownership detection incorrectly looked for a handle on the Word
application rather than its document window. The probe stopped before conversion;
sources were unchanged and no Word process remained. Corrected the probe to use
a blank guard document's window handle, verifying PID and process creation time
before any termination. This is an experiment-script correction, not product code.

**Attempt 2:** A separate Word instance was identified. With macros disabled,
automatic link updates disabled, alerts suppressed, and `AddToRecentFiles=false`,
opening the temporary copy of `gate1-ordinary.docx` did not complete before the
60-second watchdog expired (observed 60.037 s). No PDF/page images were produced.
The supervisor terminated only the verified owned Word process; subsequent
inspection confirmed that it was gone. The temporary work copy was removed and
both synthetic source hashes remain unchanged.

**Retention finding:** Five recent/history artifacts contained the experiment
path. Three standalone Office/Windows recent shortcuts were removed after
verifying their targets belonged to this experiment. Two shared Windows Jump
List files also contained experiment references and were left intact because
they can contain unrelated user history. The inspected Word MRU registry hashes
did not change. These checks cover known recent/recovery locations, not every
Office cache. Full ephemeral behaviour is not established; restoring Word
options after forced termination is also not verified.

**Not run:** Visual/page/text comparison, successful-conversion timing, normal
conversion cleanup, controlled missing-input case, separate injected-stall case,
font availability check, and a disconnected-network trial. The observed timeout
demonstrates watchdog/owned-process cleanup only; it does not prove conversion
fidelity or diagnose the reason Word stalled.

**Manual experiment requested:** Open the retained synthetic source copies in
desktop Word and report whether each opens normally or presents a repair,
activation, security, conversion, or other prompt. Do not save changes to the
copies. The second fixture helps distinguish a minimal-fixture compatibility
problem from a general automation/environment issue. Continue Gate 1 only after
this evidence is available; Gates 2 and 3 remain blocked.

Reproduction scripts, ownership metadata, and detailed synthetic-only evidence
are retained locally under `local-data/docx-gate1-20261206/` (ignored by Git).
No PrivataPH implementation files were changed by this experiment.

### Follow-up: manual opening and instrumented attempt 3

The user reports that both synthetic source documents open normally in desktop
Word. This establishes manual opening only, not PDF export or faithful rendering.

Added phase logging and repeated the same automated conversion with fresh
operation-owned copies under `local-data/docx-gate1-20261206/attempt3/`.
The log confirms that Word opened the ordinary sample, entered print layout,
repaginated it, and counted its pages. It then stalled specifically at
`ExportAsFixedFormat` until the 60-second watchdog expired (60.035 s observed).
No PDF was produced. Thus the earlier attribution to opening was too broad;
the instrumented run localizes the current failure to PDF export.

Only the PID/start-time-verified owned Word process was terminated. Source hashes
remain unchanged; the work copy and its standalone recent shortcuts were removed.
Shared history files were left intact. The recorded pre-probe Word settings were
automatic link updates enabled and automation security value 1; successful option
restoration after forced termination is not established.

**Next manual check:** Export the ordinary synthetic sample to a new PDF using
desktop Word's File > Export or Save As PDF, and report success or the exact
prompt/error. Do not overwrite the DOCX. This distinguishes a general Word PDF
export/environment problem from an automation-specific problem. No fidelity,
offline, or highlight claim is accepted yet.

### Final Gate 1 outcome: manual PDF inspected; automation not reliable

The user exported the ordinary synthetic sample manually and saved
`local-data/docx-gate1-20261206/manual-ordinary.pdf`. Inspection found one US Letter
page (612×792 points), readable content, and Word LTSC producer/creator metadata.
The PDF SHA-256 is
`cae78a66bf8689e05219e59ecdd4848b729b450d15d343d8b54e429661bdbce4`.
It was rendered with project `pdfplumber 0.11.11` / `pypdfium2 5.15.2` and visually
inspected. A later screenshot of the owned Word window showed matching visible
text and formatting, including the source's close table-cell spacing. This is
limited corroboration for one sample, not a complete every-page comparison of
both fixtures or a measured fidelity percentage.

Whitespace-insensitive text comparison found exactly one difference: U+1F4C4
(paper emoji) is visible in the PDF but absent from its extracted text. The other
243 non-whitespace code points agree. This does not establish a visual omission;
it demonstrates why preview-PDF extraction must not replace DOCX recognition.

Additional controlled trials retained the same first fixture and environment:

| Attempt | Change | Observed result |
| --- | --- | --- |
| 4 | Replaced fixed-format export with `SaveAs2(..., 17)` | Timed out at export after 60.027 s; no PDF. |
| 5 | Made the attempt-4 Word instance visible | Timed out at export after 60.029 s; no PDF. Native inspection showed the owned read-only document in print layout with no blocking dialog observed. |
| 6 | Used the minimal two-argument `ExportAsFixedFormat(pdf, 17)` call | Timed out at export after 60.037 s; no PDF. |

Each timed-out helper was bounded, and only its PID/start-time-verified owned
Word process was terminated. Work copies and standalone recent shortcuts verified
to reference each attempt's work directory were removed. Source hashes remain
unchanged. The generated manual-PDF inspection PNG was removed; the user-created
manual PDF, synthetic inputs, scripts, and metadata evidence were preserved.
Shared Windows history was not erased. Normal successful conversion cleanup,
full recovery-cache/setting restoration, disconnected-network operation, and
the styled fixture's fidelity remain unverified.

**Decision for this run:** Stop Gate 1 without claiming success. Do not proceed
to Gate 2 or application integration. Manual export establishes that Word can
produce a usable PDF interactively, but it does not validate the proposed
background conversion workflow. Further automation diagnosis or a different
rendering approach requires a separately reviewed next step. No additional
manual experiment is required to document this negative result.

### Reopened diagnostic: normal desktop execution

The user proposed testing whether the automation environment, including sandbox
or process/session restrictions, explains the export stall. This is a plausible
hypothesis, not an established cause. Interactive manual export and automation
are different tests; a normal desktop-terminal run of the same automation is the
next control.

Prepared `local-data/docx-gate1-20261206/run_from_desktop.py` for the user to run
with the existing project Python in a normal, non-administrator PowerShell.
It creates a fresh `desktop-run-*` directory, copies the same two synthetic
fixtures and the attempt-6 minimal-export helper, and runs only the normal
conversion case under the same 60-second watchdog. The source hashes, export
method, and Word-process ownership checks are preserved; the invoking environment
is the intended variable. Failure-injection cases are deferred. Outputs remain
for inspection and subsequent owned-artifact cleanup.

The launcher was syntax-checked but deliberately not executed by the agent,
because doing so would repeat the execution environment being investigated.
Gate 1 remains unpassed while this control is pending.

### Desktop control result and corrected COM invocation

The user ran `desktop-run-r1_gqigs` from a normal desktop PowerShell. It timed out
at the same export phase after 60.027 s, preserving source hashes. The sandbox is
therefore not sufficient to explain the failure. Opening the disposable copy
writable (attempt 7) also timed out after 60.035 s.

Attempt 8 tried legacy `SaveAs` with PowerShell by-reference arguments and
reported a concrete PowerShell `psobject` to `Object` binding error before export.
Attempt 9 instead invoked `SaveAs` through COM reflection with typed arguments:

```powershell
$arguments = [object[]]@([string]$pdf, [int]17)
$doc.GetType().InvokeMember('SaveAs', [Reflection.BindingFlags]::InvokeMethod, $null, $doc, $arguments)
```

Both synthetic fixtures converted successfully. The complete normal helper took
6.900 s, including startup, page-image capture, and cleanup calls; per-fixture
times were 1.643 s and 0.822 s, also including reference capture. These are small
fixture observations, not measured capacity limits. This establishes a working
automation route in the agent environment. The earlier conclusion that Word
automation itself was unreliable was premature; the exact cause of every earlier
method's hang is not established by this result.

Normal and missing-input shutdown initially required the supervisor to terminate
the owned Word process. Attempt 10 applied the same reflection approach to
`Quit`. Normal conversion (9.142 s helper elapsed) and controlled missing-input
failure (4.216 s) then exited without forced Word termination. An injected helper
stall timed out at 12.029 s and terminated only the verified owned process.
This is a controlled stall test, not a reproduction of every possible Word hang.
The normal cleanup record confirms the quit call succeeded and the prior macro
automation-security setting was restored. It does not prove that every Word
preference/cache is unaffected.

### Visual checks and corrected fixture revision

Inspected all three exported pages alongside Word's page-image references.
Page dimensions, text positions, wrapping, margins, and page breaks agree in the
comparison. Word enhanced-metafile replay differs visibly in font stroke and
emoji rendering from PDF rasterization, so these images are not suitable for
claiming pixel-identical fidelity or deriving a percentage accuracy score.

The first styled fixture had conflicting table-grid/cell widths and clipped at
the right page edge in both references and PDF. A separate revision under
`attempt11/sources/` sets each cell's width explicitly; the original fixtures
were preserved. Attempt 11 used the proven conversion/shutdown path and converted
both fixtures in 8.914 s total, with no forced Word termination. All three revised
PDF pages were rendered and inspected; the corrected table fits the page.
The PDFs expose expected Calibri, Arial, and Times New Roman font families and
regular/bold/italic variants. Times New Roman and Arial were available in Word.
Source hashes and detailed timing are recorded in `attempt11/evidence.json` and
`conversion-results.json`.

Two synthetic PDFs are intentionally retained for final visual review under
`local-data/docx-gate1-20261206/review/`. The matching corrected styled DOCX is
under `attempt11/sources/`. The user's manual PDF remains untouched. All owned
work copies, intermediate PDFs/images, and lock files from the completed trials
were removed after inspection, and source hashes were rechecked. Standalone
recent shortcuts pointing to work directories were removed; shared history files
were preserved and still prevent a full ephemeral-cleanup claim. A metadata-only
summary is in `local-data/docx-gate1-20261206/gate1-summary.json`.

The desktop launcher now uses the corrected reflection helper and the revised
fixtures; the earlier desktop run retains its original scripts for provenance.

**Current gate decision:** Conversion, bounded process handling, and encouraging
layout evidence are demonstrated. The user subsequently confirmed the corrected
two-page Word/PDF comparison: "checks out. it is identical." This is a human
assessment of these fixtures, not a universal fidelity guarantee. Gate 1 is not
yet fully passed: disconnected-network operation and the known Windows/Office
history-retention issue remain unresolved. Do not start highlighting or product
integration on the strength of successful conversion alone.

### Scoped history-cleanup probe

Windows documents a single-destination removal API, `IApplicationDestinations`.
Tested it only against the closed experiment's
`attempt11/work/gate1-ordinary.docx` identity, recreating that synthetic copy
temporarily so the shell could resolve it. No whole history file or unrelated
destination was removed. The copy was deleted again after the call.

Direct typed .NET COM binding succeeded for the observed Word AppUserModelID
`Microsoft.Office.WINWORD.EXE.15`. Before the call, the Word Jump List file
contained one UTF-16 occurrence of that exact work-file path; afterward it
contained zero and the file shrank from 516288 to 516096 bytes. This demonstrates
a narrow cleanup mechanism for that tested Word destination, not an exhaustive
proof that all Office/Windows traces are cleared.

The call for `Microsoft.Windows.Explorer` returned `0x80070490` (Element not
found). Its history file contained no occurrence of this exact DOCX path before
or after the call; other experiment-folder references remain outside this
single-item test. Do not erase shared history or assume the Word result covers
Explorer/recovery caches. Reproduction and before/after counts are in the local
`check_single_history_cleanup.ps1` and `single-history-*.json` artifacts.

The user initially agreed to run the corrected conversion probe while
disconnected from Wi-Fi/Ethernet, then deferred it because they are in a meeting.
No offline run is claimed. Offline success is pending their completed-run report
and saved evidence; no action is required from them during the meeting.

## Next steps while the offline run is deferred

**Preparation completed (2026-12-06):** The [acceptance checklist](DOCX_PREVIEW_ACCEPTANCE.tmp.md)
defines the cleanup boundary, the unresolved residual-metadata decision, and 12
hand-specified highlighting cases. A JSON expectation manifest is linked there.
These are prepared inputs/criteria only; no Word/highlighting experiment or
application integration was performed as part of this preparation.

| Check | Evidence/status | Remaining work |
| --- | --- | --- |
| Faithful viewing | User confirms the corrected two-page DOCX and PDF match; agent inspected all three PDF pages. | Retain fixture-scoped evidence; do not generalize to every DOCX. |
| Conversion and normal shutdown | Corrected COM-reflection SaveAs/Quit succeeded in repeated synthetic runs. | Reuse the proven route in any later proposal. |
| Failure/timeout handling | Missing-input failure exits normally; injected stall terminates only the verified owned process. | Preserve these checks during any later integration. |
| Source/work-file protection | Source hashes unchanged; owned work directories cleared. | Review PDFs are intentionally retained until review is complete. |
| Word destination cleanup | One exact experiment-owned Jump List destination removed using the Windows API. | Establish coverage for all owned preview destinations and record limitations. |
| Other retained history/recovery data | Shared Windows history still has experiment references; exhaustive Office cache cleanup is unproven. | Classify path-only history versus potentially retained document content, then propose the smallest supported cleanup approach. Preserve unrelated user history. Escalate any unmet product privacy requirement for an explicit decision. |
| Disconnected-network conversion | Deferred by user. | Later, disconnect networking, run the corrected desktop launcher, reconnect, and inspect evidence. |

Independent preparation can continue as document/test-case planning: define
expected repeated-value, split-run, Unicode, wrapping, and table cases for a later
highlight experiment, with independently specified expected occurrences. This
does not start Gate 2, change application code, or waive Gate 1 acceptance.

Gate 1 stays open. Do not mark it passed or begin highlight experiments merely
because the offline check has been deferred. Gate 2 requires the Gate 1 result
to be reviewed first; Gate 3 still requires both proofs and acceptance.

### Retention assessment that does not require another Word run

Read-only checks of the two already identified shared Jump List files still find
the experiment path prefix. Searches for a fixed set of synthetic fixture text
markers found none in either file. This supports the narrower observation of
retained path/history metadata; it does not prove that no document text exists
elsewhere or that the files contain no other derived values. Recovery caches
and all other Office state were not exhaustively inspected. Counts/booleans only
are recorded in `local-data/docx-gate1-20261206/retention-assessment.json`.

Before integration, distinguish these acceptance questions explicitly:

- Owned input copies, preview PDFs, images, and in-memory data must be cleared
  on handled closure; the deliberate synthetic review artifacts are an experiment
  exception, not the proposed product lifecycle.
- A supported single-item API can remove a tested Word history destination.
  Coverage for every owned destination still requires verification.
- Remaining OS folder-history metadata and potential Office recovery content
  have different risks. Do not describe path-only evidence as proof of retained
  raw identifiers, or absence of marker hits as proof of complete erasure.
- Use generic operation-owned filenames in any later proposal, without source
  basenames or document text. This reduces what a residual reference could reveal
  but does not itself satisfy a requirement of zero retained metadata.
- If the accepted privacy contract requires guarantees that this external Word
  workflow cannot demonstrate, discuss the requirement or rendering approach
  explicitly. Do not silently relax it or erase unrelated shared history.

This assessment changes no product requirements, Word settings, or application
code. The next manual task remains the deferred offline conversion check.

## Gate 2 evidence and revised scheduling — 2026-12-06

The user requested starting Gate 2 before the remaining Gate 1 checks, using a
separate branch so offline testing can happen on another workstation. This
supersedes the earlier scheduling restrictions in this document, including the
historical notes above that prohibited starting Gate 2. It does not mark Gate 1
passed, relax privacy requirements, or authorize Gate 3 automatically.

The reproducible [probe](../spikes/docx_preview_probe/README.md) and hand-written
expectations are branch-portable. Existing local Gate 1 artifacts remain ignored;
they are not implicitly included in a push. Work is on `codex/docx-pdf-preview`.

**Result:** All 12 generated synthetic fixtures matched the existing DOCX
adapter/detector's independently specified units and 15 findings. Word mapped
14 findings exactly; H12 rejected its deliberately changed first passage and
highlighted its unchanged second passage. H05 preserved all three accepting
tags and excluded the preceding non-BMP emoji. H07 wrapped naturally across
three identifier lines, all highlighted. Repeated values, split formatting,
hard breaks, separate cells and multiple paragraphs in a cell behaved as expected.

The Word checks inspected every visible character for missing/unexpected
highlighting and verified unchanged document text and page counts. Word reports
inherited color on invisible full-cell end markers; explicitly clearing it also
cleared the cell's text highlighting in a diagnostic trial. The final probe
records that API behavior and separately verifies the PDF's painted highlight
text and tight horizontal bounds. It does not claim marker color is absent.

All 12 paired PDF comparisons retained text, fonts, line positions, page sizes
and page counts. Maximum horizontal glyph-coordinate difference was 0.05424pt;
the checker allows 0.1pt. Highlighting splits exported text runs, which may
explain this small difference; exact pixel identity is not established. Rendered
highlighted pages were inspected in a 12-case contact sheet. Labels and the
deliberate mismatch were unhighlighted; the table cells did not receive broad
background fills. No application recognizer, exporter, bridge or UI was changed.

Measured environment: Windows 11 build 26200, Word 16.0 build 14334, Python
3.13.18. The successful local conversion/mapping run is under
`local-data/docx-gate2-20261206/run-pzjc2i8c/`; the paired PDF checker was revised
after this run to record the measured sub-point coordinate differences rather
than require exact decimal equality. Original synthetic source hashes remained
unchanged. Word exited normally and both macro-security and link-update options
were restored. These probes intentionally retain synthetic review artifacts;
they do not satisfy automatic product-cleanup acceptance.

**Still open:** Gate 1 offline evidence, recent-destination cleanup coverage,
bounded recovery/cache inspection and residual-metadata decision D1. The other
workstation can add environment/offline evidence, but cannot prove cleanup on
this workstation. Do not check off faithful DOCX preview or F2 until the relevant
implementation and acceptance work is complete. Gate 3 still requires review.

The final reproducibility run used the completed checker and recorded library
versions and probe-file hashes: 12/12 cases passed in 9.064 seconds on this
machine. Its safe [portable result](../spikes/docx_preview_probe/result-20261206.json)
is included for comparison; review PDFs and detailed local evidence remain
ignored under `local-data/docx-gate2-20261206/run-14l3l4ux/`. The final rendered
contact sheet was inspected too. This is agent verification, not user acceptance
of Gate 2 or of the open Gate 1 privacy boundary.

## Gate 1 non-offline follow-up — 2026-12-06

At the user's request, [acceptance checks C2–C6](DOCX_PREVIEW_ACCEPTANCE.tmp.md#non-offline-gate-1-checks--2026-12-06)
were exercised independently of offline conversion. C2 automatic work-file
cleanup, C3 separate unsaved Word-session protection, and C4 restoration on
handled exits passed the bounded synthetic normal/failure/timeout tests.
The controlled-failure test had real DOCX/PDF artifacts to remove; the timeout
had an open document, unsaved edit and generated PDF. No application code was
changed, and the integrated lifecycle remains Gate 3 work.

C5 improved from a single-path probe to live Word/Explorer recent/frequent-list
verification. All readable destinations inside the final experiment root were
absent after exact-target cleanup, and readable unrelated entries retained their
digests. Raw path bytes remained; 24 Word entries were unreadable, and pinned
coverage is not established. C5/D1 therefore remain open.

C6's bounded before/after inspection was completed with no marker hits and no
skipped changed files in the final run. The runs were shorter than the observed
ten-minute AutoRecover interval, and opaque recovery formats remain a limit.
Full C6 acceptance remains open. C7 offline conversion is unchanged/deferred.

Evidence is retained locally at
`local-data/docx-cleanup-20261206/run-fdic4y8a/evidence.json`, including ownership,
source hashes and helper hashes. Shared Windows/Office history was preserved.
The synthetic probes do not settle D1 or authorize application integration.
