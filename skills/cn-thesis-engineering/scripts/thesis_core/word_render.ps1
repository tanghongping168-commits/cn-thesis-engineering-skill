param([Parameter(Mandatory=$true)][string]$JobPath)
$ErrorActionPreference = 'Stop'
$job = Get-Content -LiteralPath $JobPath -Raw -Encoding UTF8 | ConvertFrom-Json
$word = $null
$document = $null
$result = @{ status = 'fail'; engine = 'Microsoft Word COM'; fields_updated = $false }
try {
    $word = New-Object -ComObject Word.Application
    $word.Visible = $false
    $word.DisplayAlerts = 0
    $word.AutomationSecurity = 3
    $document = $word.Documents.Open([string]$job.docx, $false, $false, $false)
    $document.Repaginate()
    foreach ($story in $document.StoryRanges) {
        $current = $story
        while ($null -ne $current) {
            [void]$current.Fields.Update()
            $current = $current.NextStoryRange
        }
    }
    # A forward REF may have run before its SEQ target on the first pass.
    foreach ($field in $document.Fields) {
        if ($field.Type -eq 3) { [void]$field.Update() }
    }
    foreach ($toc in $document.TablesOfContents) { $toc.Update() }
    $document.Repaginate()
    foreach ($toc in $document.TablesOfContents) { $toc.UpdatePageNumbers() }
    $document.Save()
    $document.ExportAsFixedFormat([string]$job.pdf, 17)
    $result = @{ status = 'pass'; engine = 'Microsoft Word COM'; version = $word.Version;
        fields_updated = $true; pages = $document.ComputeStatistics(2); toc_count = $document.TablesOfContents.Count }
} catch {
    $result.error = $_.Exception.Message
} finally {
    if ($null -ne $document) { $document.Close(0); [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($document) }
    if ($null -ne $word) { $word.Quit(); [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($word) }
    $result | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath ([string]$job.report) -Encoding UTF8
}
if ($result.status -ne 'pass') { exit 3 }
