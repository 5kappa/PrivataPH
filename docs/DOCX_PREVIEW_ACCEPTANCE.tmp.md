# Temporary DOCX preview acceptance checklist

- **Prepared:** 2026-12-06
- **Status:** Gate 2's 12 synthetic highlighting cases demonstrated on 2026-12-06; Gate 1 offline/retention acceptance remains open. See the plan's latest evidence and scheduling section.
- **Scope:** Companion to the [gated plan](DOCX_PREVIEW_PLAN.tmp.md). This does not change accepted requirements or authorize integration.

## Cleanup boundary

Apply [REQ-006 through REQ-011](PRD.md#3-requirements-and-acceptance-criteria),
the [privacy and safety requirements](PRD.md#7-privacy-and-safety-requirements),
and the [handled-exit lifecycle](ARCHITECTURE.md#local-assets-and-runtime).
The existing architecture explicitly disclaims forensic erasure. Do not expand
this feasibility check into wiping free disk sectors or entire user profiles.
Conversely, that disclaimer does not excuse retaining source content in an
owned preview PDF, recovery file, log, or browser state after handled cleanup.

| ID | Acceptance check | Evidence now | Still needed |
| --- | --- | --- | --- |
| C1 | Original bytes stay unchanged; all conversion writes belong to the operation. | Source hashes remained unchanged in recorded probes. | Preserve this assertion in future integration tests. |
| C2 | Owned DOCX/PDF/image/lock files are removed after success, failure, and handled closure. | **Feasibility checked:** supervisor automatically emptied all three owned work directories after normal completion, controlled failure with real artifacts, and timeout with an open document/PDF. | Repeat in the integrated application on replacement/closure/shutdown; this proof does not implement that lifecycle. Synthetic fixture/evidence copies remain intentionally retained outside work directories. |
| C3 | Normal completion and controlled input failure close the conversion-owned Word instance; a timeout ends only the verified owned process. | **Feasibility checked:** all three paths preserved a separate synthetic Word session's unsaved text hash, bold formatting, document count, Saved flag and tested options; converter PID differed and exited/was ended by exact PID plus creation time. | Retain these ownership checks and test the integrated lifecycle. No real user document was opened or modified for verification. |
| C4 | Known conversion options are restored where the instance can exit normally; no blanket changes to the user's Word or Windows settings. | **Handled-exit check passed:** macro-security and link-update settings were both restored after normal completion and controlled failure. | The deliberate timeout restores options before stalling. It does not prove restoration after an arbitrary forced termination while options differ. Preserve this limitation. |
| C5 | Preview-generated recent destinations have a supported, exact-path cleanup method. | **Partial:** all readable experiment-owned Word/Explorer recent/frequent destinations were absent after targeted cleanup, including the sentinel document/folder. Readable unrelated-entry digests remained unchanged. | 24 Word entries per list were unreadable; pinned coverage is unverified. Raw path bytes remain in shared storage despite successful live-entry removal. Resolve coverage/D1 without deleting shared history. |
| C6 | No retained raw preview/source content is found in the inspected, relevant Word recovery/cache locations after handled exit. | **Bounded inspection completed:** before/after checks covered configured Word AutoRecover, Office UnsavedFiles, OfficeFileCache, and top-level Temp. Final run: one changed file scanned, zero marker hits, no skipped changed files. | Runs were shorter than the observed ten-minute AutoRecover interval. Opaque recovery formats and other caches are not proved clean; no exhaustive/forensic claim. See evidence and remaining limits below. |
| C7 | Conversion works with networking disconnected. | Deferred by user. | Run the corrected desktop launcher later and inspect its evidence. |
| C8 | Diagnostics expose safe metadata only; review outputs are clearly original-content previews. | Probe evidence uses synthetic inputs, hashes, versions, counts, phases, and timings. | Maintain safe errors; separate preview resources from sanitized exporters. |

**Decision flag D1 — residual metadata:** Generic temporary-folder history and
retained document contents are different observations. Confirm the acceptable
boundary for preview-introduced OS metadata if supported cleanup cannot clear it.
Use generic filenames without original basenames or identifiers, but do not
claim that renaming alone removes retained state. No exception to the existing
privacy contract is accepted by this checklist. If the chosen Word route cannot
meet the accepted boundary, revisit that route or seek an explicit requirements
decision before integration. This discussion can wait until the user is free.

## Highlighting cases prepared for Gate 2

The [machine-readable expectations](../spikes/docx_preview_probe/expectations.json)
are hand-specified using synthetic placeholders. They are a fixture specification,
not generated by the detector or mapping code. All cases below have now run in
the separate [synthetic probe](../spikes/docx_preview_probe/README.md), which
generates DOCX fixtures and verifies actual results against these expectations.
Offsets are zero-based and end-exclusive within normalized logical units.

| ID | Case | Expected findings | Exact highlights | Unmapped | Essential assertion |
| --- | --- | --- | --- | --- | --- |
| H01 | One body identifier | 1 | 1 | 0 | Highlight the identifier only, excluding its label. |
| H02 | Same value twice in one paragraph | 2 | 2 | 0 | Separate ranges at CP offsets `[5,16)` and `[25,36)`; do not reuse the first match. |
| H03 | Same value in different paragraphs | 2 | 2 | 0 | Use paragraph identity, even when text and offsets are identical. |
| H04 | Identifier across formatting runs | 1 | 1 | 0 | Preserve text/run formatting; cover the full identifier without inserting characters. |
| H05 | Emoji before an overlapping-format value | 1 | 1 | 0 | CP `[6,18)` is UTF-16 `[7,19)`; exclude the emoji and preserve all accepting tags. |
| H06 | Hard break before the value | 1 | 1 | 0 | Select the value's logical unit, excluding the Word break and label. |
| H07 | Automatic visual wrapping within an identifier | 1 | 1 | 0 | One finding can paint several line fragments; baseline must actually wrap without an explicit break. |
| H08 | Repeated values in separate table cells | 2 | 2 | 0 | Select each value cell independently; exclude labels and cell/paragraph terminators. |
| H09 | Two paragraphs in the same cell | 2 | 2 | 0 | Respect both paragraph position and cell identity. |
| H10 | No identifiers | 0 | 0 | 0 | Add no highlight formatting. |
| H11 | Hard boundary interrupts a candidate | 0 | 0 | 0 | Do not join the two logical units or invent a finding. |
| H12 | Preview copy differs after analysis | 2 | 1 | 1 | Reject the changed occurrence; never redirect it to an identical value in another paragraph. |
| **Total** | | **15** | **14** | **1** | Counts supplement exact occurrence checks; they do not replace them. |

For each eligible case, retain an unhighlighted Word-to-PDF baseline and a
highlighted result made from the same snapshot and conversion settings. Compare
Word document text before/after formatting, page count/dimensions, line and page
breaks, and every intended/unintended highlight. Record versions, source hashes,
mapping status, and safe diagnostics. Do not use the converted PDF as a new
recognition source; the known emoji extraction difference makes that especially
important. Do not derive expected locations from the mapper being tested.

H07 is invalid if the baseline does not actually wrap; fix the fixture setup
before judging the mapper. H12 deliberately changes only the temporary preview
copy after original analysis to test the mismatch guard; it must not silently
replace the analyzed snapshot or generate a new expected finding set.

## Later integration regressions

These belong to Gate 3, not additional requirements to implement during Gate 1:

- Reject stale preview results after document replacement/closure.
- Preserve findings, classifications, masks, and review/warning/export gates.
- Keep preview failures local and retain reviewed content and confirmation.
- Keep original-content previews outside sanitized-only exporter inputs.
- Exercise close/cancel during conversion without altering document-cancellation
  semantics or touching another user's Word process/documents.
- Preserve existing Paste/TXT/PDF and structured DOCX fallbacks, keyboard access,
  and supported desktop sizes.

## Readiness

Cleanup acceptance and all 12 highlighting case specifications are prepared.
Gate 1 remains open for offline evidence and unresolved retention checks/D1.
The user authorized running Gate 2 while those Gate 1 checks remain pending and
requested a separate branch for workstation testing. All 12 cases demonstrated
the expected result, with the Word end-marker and sub-point PDF-coordinate
limits recorded in the plan. This does not accept Gate 1 or complete the feature.
Gate 3 remains blocked until both proofs and the implementation scope are
reviewed and accepted. The user's branch/push request authorizes publishing the
scoped experiment artifacts; unrelated work stays outside that commit.

## Non-offline Gate 1 checks — 2026-12-06

- [x] C2 feasibility: automatic removal of owned work artifacts on all three tested paths.
- [x] C3 feasibility: a separate unsaved synthetic Word session survives all three paths unchanged.
- [x] C4 handled exits: verify restoration of both tested options.
- [x] Perform a bounded C6 before/after inspection of relevant recovery/cache locations.
- [ ] C5 full acceptance: resolve unreadable/pinned coverage and residual path metadata.
- [ ] C6 full acceptance: resolve the remaining recovery/timing/opaque-format limits.
- [ ] C7: disconnected-network evidence remains deferred.
- [ ] D1: residual-metadata boundary remains undecided.

These checkmarks are experiment results, not completed application integration.
Detailed safe evidence and reproducible local helpers are in
`local-data/docx-cleanup-20261206/`; the strengthened successful run is
`run-fdic4y8a/evidence.json`. Sources and synthetic evidence are intentionally
retained; its operation-owned `normal/work`, `invalid/work`, and `timeout/work`
directories are empty.

The normal run removed three artifacts (DOCX/PDF/PNG), the controlled failure
removed two real artifacts (DOCX/PDF), and the timeout removed three artifacts
(DOCX/PDF/Word lock file). Helper durations were 4.739s, 3.457s and 12.043s.
The controlled failure occurs after artifacts exist, then opening a missing
synthetic input fails as expected. The timeout occurs with a real document open,
an unsaved edit and a generated PDF; its owned Word process is forcibly ended.
Both source hashes and the sentinel's original saved bytes remain unchanged.
The sentinel was closed without saving after all checks.

The final recovery snapshot enumerated 8 configured AutoRecover files, zero
Office UnsavedFiles, 3,238 OfficeFileCache files and 343 top-level Temp files.
Only changed/new files were searched, including bounded ZIP member decoding;
the source XML was independently checked to contain the unique synthetic marker.
One changed Temp file was read and contained no marker; no changed files were
skipped in this final run. An earlier run skipped two changed Temp files and is
retained as limited evidence rather than overwritten. None of this triggers or
proves cleanup after Word's ten-minute AutoRecover timer, and arbitrary opaque
binary compression may conceal text. User settings were not changed to shorten
that timer.

For C5, the live-list check and exact-item cleanup are distinct from searching raw
shared-file bytes. The [Windows GetList API](https://learn.microsoft.com/en-us/windows/win32/api/shobjidl_core/nf-shobjidl_core-iapplicationdocumentlists-getlist)
provides recent/frequent destinations; [single-item removal](https://learn.microsoft.com/en-us/windows/win32/api/shobjidl_core/nf-shobjidl_core-iapplicationdestinations-removedestination)
does not erase user-pinned items. Both APIs were used only against synthetic
owned destinations; no shared history file or unrelated destination was deleted.
Readable unrelated-list digests stayed identical before/after final cleanup.
Word had 24 unreadable entries in each inspected list, so this is not complete
coverage of every stored object. Do not interpret remaining path bytes as proof
of retained raw document contents, nor zero live matches as forensic erasure.
