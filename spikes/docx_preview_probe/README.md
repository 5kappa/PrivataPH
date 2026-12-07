# DOCX preview feasibility probe

This is a synthetic-only experiment, **not an application feature**. It generates
12 small DOCX fixtures, runs PrivataPH's existing adapter/detector, applies verified
Word-range background highlights to temporary copies, and compares paired PDFs.
No new dependency or application integration is introduced.

The initial [recorded result](result-20261206.json) passed all 12 cases. It is
fixture-scoped evidence, not an accepted privacy or offline guarantee.

From the repository root on Windows, with the project's locked `.venv` and a
working desktop Microsoft Word installation:

```powershell
.\.venv\Scripts\python.exe .\spikes\docx_preview_probe\run.py --prepare-only
.\.venv\Scripts\python.exe .\spikes\docx_preview_probe\run.py
```

The first command checks fixtures and expected detector results without Word.
The second has a 60-second Word-helper limit. It creates a fresh directory under
ignored `local-data/docx-gate2-20261206/` and prints its path. Do not supply real
documents; the runner deliberately accepts no document path. Run from ordinary
PowerShell if the sandbox disallows Windows PowerShell script execution. Respect
your workstation's execution policy rather than changing it for this probe.

To repeat the offline check on another workstation, disconnect networking before the second
command, reconnect afterward, and report the run result and its `evidence.json`.
The runner cannot certify that networking was disconnected: `offline_proven`
stays false until the manual evidence is reviewed. A different workstation also
tests that machine's Word/fonts/environment; it does not prove this machine's
offline behavior or resolve retention acceptance.

Inspect every baseline/highlighted PDF pair and the contact sheet. Expected:
15 original findings, 14 exact highlights, one deliberate mismatch rejected, and
no highlights in the two zero-hit controls. H07 must wrap naturally across lines.
H12 mutates only the preview copy after analysis; its first occurrence must stay
unhighlighted. Word text, PDF extractable text/fonts, line positions, page sizes
and counts must match within each pair. Horizontal glyph-coordinate differences
up to 0.1pt are allowed: the initial run measured a maximum of 0.05424pt after
highlighting split PDF text runs. This is not a claim of pixel-identical output.

The checks also inspect every visible Word character and PDF highlight bounds.
Word may report a uniform cell highlight on invisible end markers; clearing that
marker clears the cell's text highlight too. The probe records this separately
and checks that PDF color stays within the identifier's painted bounds.

Review artifacts are intentionally retained, and failed runs can retain an owned
input copy. This runner is **not proof of product lifecycle cleanup**. Word/Windows
may retain recent-file or recovery state; the accepted retention-inspection limits
are recorded in the permanent testing documentation linked below.
Never erase shared history or terminate all Word processes. The supervisor may
end only its recorded Word PID with a matching creation time. Macro/link options
are restored on handled exit; forced termination has separate limitations.

See [current preview acceptance and retained limits](../../docs/TESTING.md#current-preview-acceptance-and-retained-limits)
for the accepted feasibility scope, offline confirmation and remaining retention
limits, and [the current architecture](../../docs/ARCHITECTURE.md#9-session-export-transaction-and-demonstration-setup)
for the application implementation. The temporary planning/checklist documents
have been retired to the ignored local archive; they are not required to use
this probe or understand the product. Product integration and finding navigation
are implemented; separate broad DOCX release sign-off retains its documented status.
