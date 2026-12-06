param([Parameter(Mandatory=$true)][string]$Root, [switch]$CleanupOnly)
$ErrorActionPreference='Stop'
$Root=[IO.Path]::GetFullPath($Root)
function Write-Result([string]$Name,$Value) {
    $json=$Value | ConvertTo-Json -Depth 5 -Compress
    [IO.File]::WriteAllText((Join-Path $Root ($Name+'.tmp')),$json,[Text.Encoding]::UTF8)
    [IO.File]::Move((Join-Path $Root ($Name+'.tmp')),(Join-Path $Root $Name))
}
Add-Type @'
using System;
using System.Runtime.InteropServices;
[ComImport,Guid("12337d35-94c6-48a0-bce7-6a9c69d4d600"),InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
public interface PreviewDestinations {
 void SetAppID([MarshalAs(UnmanagedType.LPWStr)] string appId);
 void RemoveDestination([MarshalAs(UnmanagedType.IUnknown)] object item);
 void RemoveAllDestinations(); // Vtable slot only; never called.
}
public class PreviewNative {
 [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h,out uint p);
 [DllImport("shell32.dll",CharSet=CharSet.Unicode,PreserveSig=true)]
 public static extern int SHCreateItemFromParsingName(string path,IntPtr context,ref Guid iid,
   [MarshalAs(UnmanagedType.Interface)] out object item);
 public static int RemoveOne(string appId,string path) {
  object item=null,instance=null;
  try {
   Guid iid=new Guid("43826d1e-e718-42ee-bc55-a1e261c37bfe");
   Marshal.ThrowExceptionForHR(SHCreateItemFromParsingName(path,IntPtr.Zero,ref iid,out item));
   instance=Activator.CreateInstance(Type.GetTypeFromCLSID(new Guid("86c14003-4d6b-4ef3-a7b4-0506663b2e68")));
   var destinations=(PreviewDestinations)instance;
   destinations.SetAppID(appId);destinations.RemoveDestination(item);return 0;
  }catch(Exception error){return error.HResult;}
  finally {
   if(item!=null)Marshal.FinalReleaseComObject(item);
   if(instance!=null)Marshal.FinalReleaseComObject(instance);
  }
 }
 public static bool References(byte[] data,string root) {
  foreach(var needle in new byte[][] {System.Text.Encoding.Unicode.GetBytes(root),System.Text.Encoding.UTF8.GetBytes(root)}) {
   for(int i=0;i<=data.Length-needle.Length;i++) {
    int j=0;while(j<needle.Length && data[i+j]==needle[j])j++;
    if(j==needle.Length)return true;
   }
  }
  return false;
 }
}
'@
if ($CleanupOnly) {
    $ok=$true
    try {
        $owner=Get-Content -LiteralPath (Join-Path $Root 'owner.json') -Raw -Encoding UTF8 | ConvertFrom-Json
        $wordId=[int]$owner.pid
        $start=[long]$owner.start_filetime
        if ($wordId -le 0 -or $start -le 0) { throw 'Invalid ownership handshake.' }
        $process=Get-Process -Id $wordId -ErrorAction SilentlyContinue
        if ($process -and $process.ProcessName -eq 'WINWORD' -and $process.StartTime.ToUniversalTime().ToFileTimeUtc() -eq $start) {
            Stop-Process -Id $wordId -Force
            if (-not $process.WaitForExit(2000)) { throw 'Owned Word did not exit.' }
        }
        $targets=@(Get-ChildItem -LiteralPath $Root -File | ForEach-Object FullName)+@($Root)
        foreach ($target in $targets) {
            if ([IO.Path]::GetFullPath($target) -ne $Root -and [IO.Path]::GetDirectoryName([IO.Path]::GetFullPath($target)) -ne $Root) {
                throw 'Unsafe history target.'
            }
            foreach ($appId in @('Microsoft.Office.WINWORD.EXE.15','Microsoft.Windows.Explorer')) {
                $hr=[PreviewNative]::RemoveOne($appId,$target)
                if ($hr -ne 0 -and $hr -ne -2147023728) { $ok=$false }
            }
        }
        foreach ($relative in @('Microsoft\Office\Recent','Microsoft\Windows\Recent')) {
            $recent=Join-Path $env:APPDATA $relative
            if (-not (Test-Path -LiteralPath $recent)) { continue }
            foreach ($link in Get-ChildItem -LiteralPath $recent -Filter '*.lnk' -File) {
                if ([PreviewNative]::References([IO.File]::ReadAllBytes($link.FullName),$Root)) {
                    if ([IO.Path]::GetDirectoryName([IO.Path]::GetFullPath($link.FullName)) -ne $recent) { throw 'Unsafe shortcut target.' }
                    Remove-Item -LiteralPath $link.FullName
                }
            }
        }
    } catch { $ok=$false }
    Write-Result 'cleanup.json' @{ok=$ok}
    if (-not $ok) { exit 1 }
    exit 0
}
function Get-ParagraphRange($Document,[string]$UnitId) {
    $baseId=($UnitId -split '_l')[0]
    if ($baseId -match '^p(\d+)$') {
        return $script:bodyParagraphs[[int]$Matches[1]].Range.Duplicate
    }
    if ($baseId -match '^t(\d+)_r(\d+)_c(\d+)_p(\d+)$') {
        # shortcut: adjacent tables may lack a stable Word container; report
        # unmapped, and add structural alignment only if that coverage is needed.
        if (-not $script:validTables.ContainsKey([int]$Matches[1])) { throw 'Table structure differs.' }
        $table=$Document.Tables.Item(([int]$Matches[1]+1))
        $cell=$table.Rows.Item(([int]$Matches[2]+1)).Cells.Item(([int]$Matches[3]+1))
        return $cell.Range.Paragraphs.Item(([int]$Matches[4]+1)).Range.Duplicate
    }
    throw 'Unsupported unit identity.'
}
function Get-UnitRange($Document,[string]$UnitId) {
    $range=Get-ParagraphRange $Document $UnitId
    $text=$range.Text.TrimEnd([char[]]@([char]13,[char]7))
    $line=0
    if ($UnitId -match '_l(\d+)$') { $line=[int]$Matches[1] }
    $parts=$text.Split([char]11)
    if ($line -ge $parts.Length) { throw 'Missing hard-break line.' }
    $offset=0
    for ($i=0;$i -lt $line;$i++) { $offset+=$parts[$i].Length+1 }
    $start=$range.Start+$offset
    $range.SetRange($start,($start+$parts[$line].Length))
    return $range
}
$before=@(Get-Process WINWORD -ErrorAction SilentlyContinue | ForEach-Object Id)
$app=$null
$doc=$null
$guard=$null
$owned=$false
$security=$null
$links=$null
$reply=@{ok=$false;code='WORD_UNAVAILABLE'}
try {
    $app=New-Object -ComObject Word.Application
    $reply.code='PREVIEW_CONVERSION_FAILED'
    $guard=$app.Documents.Add()
    [uint32]$wordId=0
    [void][PreviewNative]::GetWindowThreadProcessId([IntPtr]$guard.ActiveWindow.Hwnd,[ref]$wordId)
    $process=Get-Process -Id $wordId
    $owned=$wordId -notin $before
    if (-not $owned) { throw 'Ownership unproven.' }
    Write-Result 'owner.json' @{pid=$wordId;start_filetime=$process.StartTime.ToUniversalTime().ToFileTimeUtc()}
    $app.Visible=$false
    $app.DisplayAlerts=0
    $security=$app.AutomationSecurity
    $links=$app.Options.UpdateLinksAtOpen
    $app.AutomationSecurity=3
    $app.Options.UpdateLinksAtOpen=$false
    $guard.Close(0)
    [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($guard)
    $guard=$null
    $request=Get-Content -LiteralPath (Join-Path $Root 'request.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    $doc=$app.Documents.Open((Join-Path $Root 'source.docx'),$false,$false,$false)
    $doc.ActiveWindow.View.Type=3
    $script:bodyParagraphs=@($doc.Paragraphs | Where-Object { -not $_.Range.Information(12) })
    $script:validTables=@{}
    # Do not redirect a later table after Word changes the table collection.
    if ($doc.Tables.Count -eq $request.table_shapes.Count) {
        for ($ti=0;$ti -lt $request.table_shapes.Count;$ti++) {
            try {
                $table=$doc.Tables.Item($ti+1)
                $expectedRows=@($request.table_shapes[$ti])
                $valid=$table.Rows.Count -eq $expectedRows.Count
                for ($ri=0;$ri -lt $expectedRows.Count;$ri++) {
                    if ($table.Rows.Item($ri+1).Cells.Count -ne [int]$expectedRows[$ri]) { $valid=$false }
                }
                if ($valid) { $script:validTables[$ti]=$true }
            } catch {}
        }
    }
    $original=$doc.Content.Text
    $doc.Repaginate()
    $pages=$doc.ComputeStatistics(2)
    if ($pages -lt 1 -or $pages -gt [int]$request.max_pages) {
        $reply.code='PREVIEW_UNSUPPORTED'
        throw 'Page limit.'
    }
    $mapped=@()
    $unmapped=@()
    foreach ($finding in @($request.findings)) {
        $range=$null
        try {
            $range=Get-UnitRange $doc ([string]$finding.unit_id)
            $expected=[string]$request.units.PSObject.Properties[[string]$finding.unit_id].Value
            if ($range.Text -cne $expected -or [int]$finding.start -lt 0 -or [int]$finding.end -gt $expected.Length -or [int]$finding.end -le [int]$finding.start) {
                $range=$null
            } else {
                $start=$range.Start+[int]$finding.start
                $range.SetRange($start,($range.Start+[int]$finding.end))
                if ($range.Text -cne [string]$finding.text) { $range=$null }
            }
        } catch { $range=$null }
        if ($null -eq $range) { $unmapped+=[string]$finding.id;continue }
        $range.HighlightColorIndex=7
        $mapped+=[string]$finding.id
    }
    $doc.Repaginate()
    if ($doc.Content.Text -cne $original -or $doc.ComputeStatistics(2) -ne $pages) { throw 'Layout or text changed.' }
    $pdf=Join-Path $Root 'preview.pdf'
    [void]$doc.GetType().InvokeMember('SaveAs',[Reflection.BindingFlags]::InvokeMethod,$null,$doc,[object[]]@([string]$pdf,[int]17))
    $reply=@{ok=$true;pages=[int]$pages;mapped_ids=@($mapped);unmapped_ids=@($unmapped);settings_restored=$false}
} catch { $reply.ok=$false }
finally {
    if ($guard -ne $null) { try { $guard.Close(0) } catch {} }
    if ($owned -and $app -ne $null) {
        if ($doc -ne $null) { try { $doc.Close(0) } catch { $reply.ok=$false } }
        try { if ($security -ne $null) { $app.AutomationSecurity=$security } } catch { $reply.ok=$false }
        try { if ($links -ne $null) { $app.Options.UpdateLinksAtOpen=$links } } catch { $reply.ok=$false }
        $reply.settings_restored=$false
        try { $reply.settings_restored=($app.AutomationSecurity -eq $security -and $app.Options.UpdateLinksAtOpen -eq $links) } catch { $reply.ok=$false }
        try { [void]$app.GetType().InvokeMember('Quit',[Reflection.BindingFlags]::InvokeMethod,$null,$app,[object[]]@(0)) } catch { $reply.ok=$false }
        [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($app)
    }
    [GC]::Collect()
    [GC]::WaitForPendingFinalizers()
    Write-Result 'result.json' $reply
}
