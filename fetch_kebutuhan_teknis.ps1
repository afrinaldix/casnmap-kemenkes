<#
.SYNOPSIS
    Mengambil data tabel #tblformasi dari https://casn.kemkes.go.id/KebutuhanTeknis.rpd dan mengekspornya ke CSV.
.EXAMPLE
    .\fetch_kebutuhan_teknis.ps1 -StartRow 1 -EndRow 100 -OutputPath .\output\kebutuhan_teknis_1_100.csv
.EXAMPLE
    .\fetch_kebutuhan_teknis.ps1 -All -OutputPath .\output\kebutuhan_teknis_all.csv
#>

param(
    [string]$Url = "https://casn.kemkes.go.id/KebutuhanTeknis.rpd",
    [string]$InputHtmlPath = "",
    [string]$TableId = "tblformasi",
    [int]$StartRow = 1,
    [int]$EndRow = 100,
    [switch]$All,
    [switch]$NoSort,
    [string]$OutputPath = ".\output\kebutuhan_teknis_1_100.csv"
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

Add-Type -AssemblyName System.Web

function Clean-HtmlText {
    param([string]$HtmlFragment)
    $noTags = [regex]::Replace($HtmlFragment, "<[^>]+>", " ")
    $decoded = [System.Web.HttpUtility]::HtmlDecode($noTags)
    return ([regex]::Replace($decoded, "\s+", " ")).Trim()
}

if ($InputHtmlPath -ne "") {
    $html = Get-Content -Path $InputHtmlPath -Raw -Encoding UTF8
} else {
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    $response = Invoke-WebRequest -Uri $Url -UseBasicParsing -Headers @{
        "User-Agent" = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    }
    $html = $response.Content
}

$tablePattern = "(?is)<table\b[^>]*\bid\s*=\s*[`"']$([regex]::Escape($TableId))[`"'][^>]*>(.*?)</table>"
$tableMatch = [regex]::Match($html, $tablePattern)
if (-not $tableMatch.Success) {
    throw "Tabel dengan id='$TableId' tidak ditemukan pada halaman."
}
$tableInner = $tableMatch.Groups[1].Value

$theadMatch = [regex]::Match($tableInner, "(?is)<thead\b[^>]*>(.*?)</thead>")
if (-not $theadMatch.Success) {
    throw "Tag <thead> tidak ditemukan pada tabel '$TableId'."
}

$headers = @()
foreach ($th in [regex]::Matches($theadMatch.Groups[1].Value, "(?is)<th\b[^>]*>(.*?)</th>")) {
    $headers += (Clean-HtmlText $th.Groups[1].Value)
}
if ($headers.Count -eq 0) {
    throw "Header tabel kosong."
}

$tbodyMatch = [regex]::Match($tableInner, "(?is)<tbody\b[^>]*>(.*?)</tbody>")
$bodyHtml = if ($tbodyMatch.Success) { $tbodyMatch.Groups[1].Value } else { $tableInner }

$records = New-Object System.Collections.Generic.List[object]
foreach ($tr in [regex]::Matches($bodyHtml, "(?is)<tr\b[^>]*>(.*?)</tr>")) {
    $tdMatches = [regex]::Matches($tr.Groups[1].Value, "(?is)<td\b[^>]*>(.*?)</td>")
    if ($tdMatches.Count -eq 0) { continue }

    $rowHash = [ordered]@{}
    for ($i = 0; $i -lt $headers.Count; $i++) {
        $val = if ($i -lt $tdMatches.Count) { Clean-HtmlText $tdMatches[$i].Groups[1].Value } else { "" }
        $rowHash[$headers[$i]] = $val
    }
    $records.Add([pscustomobject]$rowHash)
}

$allRows = $records.ToArray()
if (-not $NoSort -and $headers.Count -gt 0) {
    $firstCol = $headers[0]
    $allRows = $allRows | Sort-Object -Property $firstCol
}

$total = $allRows.Count
if ($All) {
    $selected = $allRows
    $rangeLabel = "1-$total"
} else {
    $startIdx = [Math]::Max(0, $StartRow - 1)
    $endIdx = [Math]::Min($total - 1, $EndRow - 1)
    $selected = if ($startIdx -le $endIdx) { $allRows[$startIdx..$endIdx] } else { @() }
    $rangeLabel = "$($startIdx + 1)-$($endIdx + 1)"
}

$outDir = Split-Path -Path $OutputPath -Parent
if ($outDir -and -not (Test-Path -Path $outDir)) {
    New-Item -ItemType Directory -Path $outDir -Force | Out-Null
}

$selected | Export-Csv -Path $OutputPath -NoTypeInformation -Encoding UTF8
Write-Host "Berhasil menyimpan $($selected.Count) baris ($rangeLabel dari total $total) ke $OutputPath"
