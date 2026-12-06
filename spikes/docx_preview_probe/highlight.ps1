param([Parameter(Mandatory=$true)][string]$Root)
$ErrorActionPreference = 'Stop'
$Root = [IO.Path]::GetFullPath($Root)
Add-Type @'
using System;
using System.Runtime.InteropServices;
public class ProbeWindowProcess {
  [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint p);
}
'@
$before = @(Get-Process WINWORD -ErrorAction SilentlyContinue | ForEach-Object Id)
$app = $null
$doc = $null
$owned = $false
$oldSecurity = $null
$oldLinks = $null
$results = @()
function Phase([string]$Name) {
    @{phase=$Name; timeUtc=[DateTime]::UtcNow.ToString('o')} | ConvertTo-Json |
        Set-Content -LiteralPath (Join-Path $Root 'phase.json') -Encoding UTF8
}
function Export-Pdf($Document, [string]$Path) {
    [void]$Document.GetType().InvokeMember('SaveAs', [Reflection.BindingFlags]::InvokeMethod,
        $null, $Document, [object[]]@($Path, [int]17))
}
function Get-ParagraphRange($Document, [string]$UnitId) {
    $baseId = ($UnitId -split '_l')[0]
    if ($baseId -match '^p(\d+)$') {
        $index = [int]$Matches[1]
        $bodyParas = @($Document.Paragraphs | Where-Object { -not $_.Range.Information(12) })
        return $bodyParas[$index].Range.Duplicate
    }
    if ($baseId -match '^t(\d+)_r(\d+)_c(\d+)_p(\d+)$') {
        $table = $Document.Tables.Item(([int]$Matches[1] + 1))
        $cell = $table.Cell(([int]$Matches[2] + 1), ([int]$Matches[3] + 1))
        return $cell.Range.Paragraphs.Item(([int]$Matches[4] + 1)).Range.Duplicate
    }
    throw 'Unsupported synthetic unit identity.'
}
function Get-UnitRange($Document, [string]$UnitId) {
    $range = Get-ParagraphRange $Document $UnitId
    $text = $range.Text.TrimEnd([char[]]@([char]13, [char]7))
    $line = 0
    if ($UnitId -match '_l(\d+)$') { $line = [int]$Matches[1] }
    $parts = $text.Split([char]11)
    if ($line -ge $parts.Length) { throw 'Missing synthetic hard-break line.' }
    $offset = 0
    for ($i=0; $i -lt $line; $i++) { $offset += $parts[$i].Length + 1 }
    $start = $range.Start + $offset
    $range.SetRange($start, ($start + $parts[$line].Length))
    return $range
}
try {
    Phase 'creating-word'
    $app = New-Object -ComObject Word.Application
    $guard = $app.Documents.Add()
    [uint32]$wordPid = 0
    [void][ProbeWindowProcess]::GetWindowThreadProcessId([IntPtr]$guard.ActiveWindow.Hwnd, [ref]$wordPid)
    $process = Get-Process -Id $wordPid
    $owned = $wordPid -notin $before
    if (-not $owned) { throw 'Word ownership not established.' }
    @{pid=$wordPid; startTime=$process.StartTime.ToUniversalTime().ToString('o'); version=$app.Version; build=$app.Build} |
        ConvertTo-Json | Set-Content -LiteralPath (Join-Path $Root 'owner.json') -Encoding UTF8
    $app.Visible = $false
    $app.DisplayAlerts = 0
    $oldSecurity = $app.AutomationSecurity
    $oldLinks = $app.Options.UpdateLinksAtOpen
    $app.AutomationSecurity = 3
    $app.Options.UpdateLinksAtOpen = $false
    $guard.Close(0)
    [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($guard)
    $cases = Get-Content -LiteralPath (Join-Path $Root 'inputs.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    foreach ($case in $cases) {
        $cid = [string]$case.id
        if ($cid -notmatch '^H(0[1-9]|1[0-2])$') { throw 'Unexpected fixture ID.' }
        Phase "opening-$cid"
        $source = Join-Path $Root "$cid.docx"
        $copy = Join-Path $Root "$cid-copy.docx"
        Copy-Item -LiteralPath $source -Destination $copy
        $doc = $app.Documents.Open($copy, $false, $false, $false)
        $doc.ActiveWindow.View.Type = 3
        if ($case.preview_mutation_after_analysis) {
            $mutation = $case.preview_mutation_after_analysis
            $range = Get-UnitRange $doc $mutation.unit_id
            $range.Text = [string]$mutation.replacement_text
        }
        $originalText = $doc.Content.Text
        $doc.Repaginate()
        $pagesBefore = $doc.ComputeStatistics(2)
        Phase "baseline-$cid"
        Export-Pdf $doc (Join-Path $Root "$cid-baseline.pdf")
        $mapped = @()
        $unmapped = @()
        foreach ($finding in @($case.actual_findings)) {
            $unitRange = Get-UnitRange $doc $finding.unit_id
            if ($unitRange.Text -cne [string]$finding.unit_text) {
                $unmapped += [string]$finding.unit_id
                continue
            }
            $start = $unitRange.Start + [int]$finding.start
            $end = $unitRange.Start + [int]$finding.end
            $range = $unitRange.Duplicate
            $range.SetRange($start, $end)
            if ($range.Text -cne [string]$finding.text) { throw 'Candidate range text mismatch.' }
            $range.HighlightColorIndex = 7
            $mapped += @{unit_id=$finding.unit_id; start=$start; end=$end; acceptingTagCount=$finding.accepting_tag_count}
        }
        if ($mapped.Count -ne $case.expected_exact_highlights) { throw 'Exact highlight count mismatch.' }
        if (($unmapped -join ',') -cne (@($case.expected_unmapped | ForEach-Object unit_id) -join ',')) {
            throw 'Unmapped identities differ from the independent oracle.'
        }
        # Verify every Word position, including labels, breaks, cell markers and Unicode.
        # Expected positions come from the separate hand-specified oracle, not mapper output.
        $expectedPositions = [Collections.Generic.HashSet[int]]::new()
        foreach ($expected in @($case.expected_findings)) {
            if ($expected.unit_id -in $unmapped) { continue }
            $unit = Get-UnitRange $doc $expected.unit_id
            for ($pos=($unit.Start + [int]$expected.utf16_span[0]); $pos -lt ($unit.Start + [int]$expected.utf16_span[1]); $pos++) {
                [void]$expectedPositions.Add($pos)
            }
        }
        $inheritedMarkers = 0
        for ($pos=$doc.Content.Start; $pos -lt $doc.Content.End; $pos++) {
            $one = $doc.Range($pos, ($pos + 1))
            # A cell end-marker reports the whole cell's uniform color. Clearing it
            # clears the text too. Record this API limit; validate painted PDF bounds.
            if ($one.Text -match '^[\r\a]+$' -and $one.HighlightColorIndex -eq 7 -and -not $expectedPositions.Contains($pos)) {
                $inheritedMarkers++
                continue
            }
            if (($one.HighlightColorIndex -eq 7) -ne $expectedPositions.Contains($pos)) {
                @{id=$cid; position=$pos; actualStart=$one.Start; actualEnd=$one.End;
                  expectedYellow=$expectedPositions.Contains($pos); actualColor=$one.HighlightColorIndex;
                  terminatorOnly=($one.Text -match '^[\r\a]+$')} | ConvertTo-Json |
                    Set-Content -LiteralPath (Join-Path $Root 'character-mismatch.json') -Encoding UTF8
                throw 'Unexpected or missing highlighted character.'
            }
        }
        if ($doc.Content.Text -cne $originalText) { throw 'Highlighting changed document text.' }
        $doc.Repaginate()
        if ($doc.ComputeStatistics(2) -ne $pagesBefore) { throw 'Highlighting changed pagination.' }
        Phase "highlighted-$cid"
        Export-Pdf $doc (Join-Path $Root "$cid-highlighted.pdf")
        $results += @{id=$cid; mapped=$mapped; unmapped=$unmapped; textUnchanged=$true;
                      paginationUnchanged=$true; everyVisibleCharacterChecked=$true;
                      inheritedEndMarkers=$inheritedMarkers; pages=$pagesBefore}
        $doc.Close(0)
        [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($doc)
        $doc = $null
        # Only the exact operation-owned input copy is removed; PDFs are review evidence.
        if ([IO.Path]::GetFullPath($copy) -ne (Join-Path $Root "$cid-copy.docx")) { throw 'Unsafe cleanup target.' }
        Remove-Item -LiteralPath $copy
    }
    $results | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $Root 'mapping-results.json') -Encoding UTF8
} catch {
    @{errorType=$_.Exception.GetType().FullName; hresult=$_.Exception.HResult;
      line=$_.InvocationInfo.ScriptLineNumber; errorId=$_.FullyQualifiedErrorId} |
        ConvertTo-Json | Set-Content -LiteralPath (Join-Path $Root 'failure.json') -Encoding UTF8
    throw
} finally {
    Phase 'cleanup'
    if ($doc -ne $null -and $owned) { try { $doc.Close(0) } catch {} }
    if ($app -ne $null -and $owned) {
        try {
            if ($oldSecurity -ne $null) { $app.AutomationSecurity = $oldSecurity }
            if ($oldLinks -ne $null) { $app.Options.UpdateLinksAtOpen = $oldLinks }
            $securityRestored = $app.AutomationSecurity -eq $oldSecurity
            $linksRestored = $app.Options.UpdateLinksAtOpen -eq $oldLinks
            [void]$app.GetType().InvokeMember('Quit', [Reflection.BindingFlags]::InvokeMethod, $null, $app, [object[]]@(0))
            @{quitCallSucceeded=$true; automationSecurityRestored=$securityRestored; updateLinksRestored=$linksRestored} |
                ConvertTo-Json | Set-Content -LiteralPath (Join-Path $Root 'cleanup.json') -Encoding UTF8
        } finally { [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($app) }
    }
    [GC]::Collect()
    [GC]::WaitForPendingFinalizers()
}
