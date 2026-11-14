# Open the generated master documentation in Word, update every field (captions, cross-references) and the
# tables of contents, figures and tables, save the .docx and export a PDF with heading bookmarks.
#   powershell -NoProfile -ExecutionPolicy Bypass -File _doc\build\finalize_master.ps1
param([string]$Name = "Data_Mining_Models_Solution_Documentation")
$ErrorActionPreference = "Stop"
$doc  = Join-Path $PSScriptRoot "..\$Name.docx" | Resolve-Path
$pdf  = [IO.Path]::ChangeExtension($doc, ".pdf")
$word = New-Object -ComObject Word.Application
$word.Visible = $false
$word.DisplayAlerts = 0
try {
    $d = $word.Documents.Open([string]$doc, $false, $false)
    $d.Fields.Update() | Out-Null
    foreach ($t in $d.TablesOfContents) { $t.Update() }
    foreach ($t in $d.TablesOfFigures) { $t.Update() }
    $d.Repaginate()
    $d.Fields.Update() | Out-Null          # page references after repagination
    foreach ($t in $d.TablesOfContents) { $t.UpdatePageNumbers() }
    foreach ($t in $d.TablesOfFigures) { $t.UpdatePageNumbers() }
    $d.Save()
    # ExportAsFixedFormat(path, wdExportFormatPDF=17, OpenAfter, OptimizeFor=0 print, Range=0 all, From, To, Item=0 content,
    #                     IncludeDocProps, KeepIRM, CreateBookmarks=1 headings, DocStructureTags, BitmapMissingFonts, UseISO19005_1)
    $d.ExportAsFixedFormat([string]$pdf, 17, $false, 0, 0, 1, 1, 0, $true, $true, 1, $true, $true, $false)
    $pages = $d.ComputeStatistics(2)
    $broken = ($d.Content.Text -split "`r" | Where-Object { $_ -match "Error! (Reference source not found|Bookmark not defined)" }).Count
    Write-Output "pages=$pages tocs=$($d.TablesOfContents.Count) tofs=$($d.TablesOfFigures.Count) broken_refs=$broken"
    $d.Close()
} finally {
    $word.Quit()
    [Runtime.InteropServices.Marshal]::ReleaseComObject($word) | Out-Null
}
Write-Output "saved $doc"
Write-Output "exported $pdf"
