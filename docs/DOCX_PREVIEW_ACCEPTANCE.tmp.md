# Temporary DOCX preview acceptance checklist

- **Prepared:** 2026-12-06
- **Status:** Gate 1 accepted with the documented retention inspection gap; Gate 2 passed for its 12-case synthetic proof. Recorded 2026-12-07. Gate 3 slices 1–3 are implemented. Final automated verification passed: full suite `304 passed, 4 skipped`, plus four opt-in real-Word checks passed outside the sandbox; see [verification evidence](TESTING.md#pdf-highlighting-slice-4-integration-and-regression--2026-12-07). Separate final DOCX release acceptance remains with the user.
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
| C5 | Preview-generated recent destinations have a supported, exact-path cleanup method. | **Expanded feasibility checked:** corrected COM fallback reads every entry in the inspected lists. Two fresh trials removed all tested Word/Explorer live entries and shared-file path matches; later registry inspection found no trial paths. Three owned standalone shortcuts were removed; unrelated live-list/shortcut hashes stayed unchanged. | Approve D1's proposed boundary and retain exact-path cleanup in integration. Preserve user pins; do not wipe shared history or claim forensic erasure. Earlier unreadable-entry observations below are historical inspector limitations, now corrected. |
| C6 | No retained raw preview/source content is found in the inspected, relevant Word recovery/cache locations after handled exit. | **Short and timer-spanning observations completed:** normal/failure/timeout checks plus a 640-second synthetic unsaved session using the unchanged ten-minute AutoRecover setting. No configured recovery/UnsavedFiles/OfficeFileCache changes; source/session unchanged and Word exited normally. | No recovery artifact was created, so deletion of a real AutoRecover file was not exercised. Seven changed Temp files were unreadable or above the scan bound; six remained after closure. Marker absence is not established for those files. Review this gap and scope; no zero-cache or forensic claim. |
| C7 | Conversion works with networking disconnected. | **Passed on this workstation:** user ran the portable 12-case probe and confirmed Wi-Fi was disabled throughout. All automated checks passed in 9.388s; source hashes unchanged and owned Word exited. | Manual confirmation, not independent network monitoring. No claim about other workstations. |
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

Gates 1 and 2 are accepted for their demonstrated feasibility scope. The user
agreed to defer further investigation of the generic Temp candidates. Gate 1
retains that documented inspection gap; Gate 2 retains its synthetic-fixture and
mapping limitations. The next stage is the proposed application implementation,
followed by its lifecycle, UI, fallback and regression checks. These gate results
do not mark the integrated feature complete or verify every possible cache.

## Non-offline Gate 1 checks — 2026-12-06

- [x] C2 feasibility: automatic removal of owned work artifacts on all three tested paths.
- [x] C3 feasibility: a separate unsaved synthetic Word session survives all three paths unchanged.
- [x] C4 handled exits: verify restoration of both tested options.
- [x] Perform a bounded C6 before/after inspection of relevant recovery/cache locations.
- [x] C5 technical follow-up: all inspected recent/frequent entries readable; exact-target cleanup and unrelated-history preservation verified. D1's bounded cleanup acceptance is recorded below.
- [x] C6 timer-spanning observation: completed without changing Word settings; limitations below remain explicit.
- [x] C6 evidence accepted for feasibility with the unexercised recovery-deletion path and unread/oversized Temp observations explicitly retained as limits; further generic Temp investigation deferred.
- [x] C7: disconnected-network conversion passed on this workstation; user confirmed Wi-Fi was disabled throughout the successful 9.388s run.
- [x] D1: accept bounded cleanup and the existing no-forensic-erasure boundary for proceeding; retained raw-content recovery copies remain prohibited.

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

## Offline confirmation — 2026-12-06

The user ran the branch-portable probe in ordinary PowerShell and confirmed
Wi-Fi was disabled for the entire run. Local evidence is
`local-data/docx-gate2-20261206/run-93ignl3j/evidence.json`: helper exit 0,
no timeout/error, 12 automated PDF cases passed, sources unchanged, and Word
no longer running under the recorded ownership identity. Elapsed helper time
was 9.388s. Probe hashes match the previously verified scripts/expectations.

The original machine-generated `offline_proven: false` field is preserved:
the script cannot monitor connectivity. A separate `offline-confirmation.json`
records the subsequent user attestation and the evidence hash. C7 is passed
for this workstation. C5/C6/D1 and review of Gate 2 evidence/scope remain
separate. This does not mark Gate 1 fully passed.

## History follow-up and proposed acceptance boundary — 2026-12-06

The 24 unreadable Word entries were caused by the inspector catching only
`COMException` when shell-item access needed a shell-link fallback. Expanding
that fallback handling made all inspected entries readable; no Windows history
permission change was needed. The old observations are retained as history,
not a current unresolved access restriction.

A controlled A/B experiment changed only SaveAs's `AddToRecentFiles` argument:
its default versus explicit false. Both exported successfully and both still
created one Word recent destination and one Explorer folder destination.
Therefore that flag alone is not a demonstrated prevention mechanism on this
Word build. The branch's already-proven export call is unchanged.

For both trials, exact-item cleanup removed the live destinations and all trial
prefix matches in the two inspected shared history files. A later Word registry
string-value inspection found zero trial-path matches. Three trial-owned
standalone `.lnk` files remained; exact-target removal cleared them, with the
aggregate digest of all unrelated shortcuts unchanged. All recent/frequent
entries were readable and their unrelated-entry digests were unchanged across
cleanup. Input sources were unchanged and both owned Word instances exited.
Evidence is in
`local-data/docx-retention-followup-20261206/history-ab-cvmjndtw/`.

**D1 recommendation, pending user review:** retain Decision 017's existing
boundary. Remove owned working copies and active preview state on handled exits;
remove only preview-owned active recent/history entries and shortcuts. Use
random operation folders and generic filenames. Preserve unrelated history and
user pins. Do not promise secure deletion or absence of inert OS storage bytes,
swap, or crash-dump traces. This does not permit retained original-content
recovery files, application caches, logs, or active recent-file entries.

The single-item Windows API preserves user-pinned items by contract; inspecting
or erasing a user's whole pinned list is not proposed. Any deliberately pinned
preview-owned item that prevents required cleanup must be reported as a limit,
not silently removed. No privacy exception or new accepted decision is recorded
by this recommendation. Recovery-timer evidence remains separate.

## Timer-spanning recovery result and readiness — 2026-12-06

The synthetic unsaved session remained open for a scheduled 640 seconds (last
periodic sample at 639.5s), spanning Word's unchanged ten-minute AutoRecover
setting. All 8 configured recovery files, zero UnsavedFiles and 3,238
OfficeFileCache files remained unchanged in the sampled metadata. No synthetic
marker was found in the data actually read. The document stayed unsaved and
unchanged in content/formatting; its original saved bytes were unchanged. Word
exited normally. The final live-history inspection read every entry, found no
remaining owned destinations after exact cleanup, and preserved unrelated-list
hashes. Three owned standalone shortcuts were also removed.

**Inspection gap:** nine top-level Temp files changed during the observation.
Only two could be read (both empty); seven were unreadable or above the 4MiB
bound, and six observations still existed after Word exited. Their ownership
and contents are not established by this probe. The concurrent synthetic A/B
conversion is a confounder for attributing generic Temp changes; its documents
used different marker content. No new recovery artifact appeared in the named
Word recovery locations, so this is an observation across a timer window, not
proof that an AutoRecover event ran or that an actual recovery file was removed.
Do not substitute forensic-erasure wording for this specific inspection gap.

Evidence and the unmodified-settings helper are in
`local-data/docx-retention-followup-20261206/recovery-d2hmc3ox/`. Source/helper
hashes and safe metadata are retained. No unrelated cache file was deleted.

The feasibility work now has a concrete [implementation proposal](DOCX_PREVIEW_PLAN.tmp.md#concrete-gate-3-scope-for-review--2026-12-06).
**Acceptance is still pending:** review D1's cleanup boundary, this C6 gap, and
Gate 2's fixture-scoped mapping evidence before starting Gate 3. No application
code or accepted product requirement was changed during these checks.

## Gate acceptance — 2026-12-07

The user accepted moving forward with the Temp investigation gap documented.
Gate 1 is therefore accepted with limits; Gate 2 passed its fixture-scoped
highlighting proof. Earlier pending-acceptance statements are historical.

Further generic Temp investigation is deferred, not silently recorded as a
successful content inspection. A discovered raw recovery copy remains a defect
to address. Application-owned cleanup, preservation of unrelated Word sessions,
unchanged recognition/export gates and the integrated lifecycle still require
implementation and verification in Gate 3.
