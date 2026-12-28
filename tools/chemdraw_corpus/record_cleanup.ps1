# Use the same -Stage as prepare_cleanup.py. Keep each recording in a new directory.
# Run from Windows PowerShell with ChemDraw 25.5 on the same desktop.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string] $Source,
    [Parameter(Mandatory)][string] $Destination,
    [string] $Filter = '*',
    [ValidateSet('paired', 'repeat', 'reproject', 'reclean', 'bare')][string] $Stage = 'paired'
)
$ErrorActionPreference = 'Stop'
$base = (Resolve-Path -LiteralPath $Source).ProviderPath
$branches = switch ($Stage) {
    'paired' { 'save'; 'native'; 'project' }
    'repeat' { 'native' }
    'reproject' { 'save' }
    'reclean' { 'save' }
    'bare' { 'save' }
}
$files = @(Get-ChildItem -LiteralPath (Join-Path $base 'input') -Filter '*.cdxml' -File |
    Where-Object { $_.BaseName -like $Filter } | Sort-Object Name)
if (!$files.Count) { throw 'No input files' }
if (Test-Path -LiteralPath $Destination) { throw 'Specify a new destination' }
$target = (New-Item -ItemType Directory -Path $Destination).FullName

if (-not ('CleanupWindow' -as [type])) {
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class CleanupWindow {
    [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint pid);
    [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr hWnd, int mode);
}
'@
}

function Find-ChemDrawCommand([int] $id) {
    foreach ($bar in $app.MenuBars) {
        foreach ($menu in $bar.Menus) {
            foreach ($entry in $menu.MenuItems) {
                if ($entry.CommandID -eq $id) { return $entry }
            }
        }
    }
    throw "Cannot find ChemDraw command $id"
}

function Open-ControlDocument([string] $path) {
    if ($null -ne $app.ActiveDocument) { throw 'Unexpected active document' }
    $doc = $app.Documents.Open($path)
    $doc.Activate()
    if ($doc.FullName -ne $path -or $app.ActiveDocument.FullName -ne $path) {
        throw 'Cannot confirm the active document'
    }
    return $doc
}

function Close-ControlDocument($doc) {
    $path = $doc.FullName
    if ($app.ActiveDocument.FullName -ne $path -or
        !($path.StartsWith($target + '\', [StringComparison]::OrdinalIgnoreCase) -or
          $path.StartsWith($base + '\', [StringComparison]::OrdinalIgnoreCase))) {
        throw 'Unexpected document'
    }
    # Only discard changes in the private copy opened by this script.
    $doc.Modified = $false
    $close = Find-ChemDrawCommand 17
    if (!$close.Enabled) { throw 'File > Close disabled' }
    $close.Execute()
    if ($null -ne $app.ActiveDocument) { Start-Sleep -Milliseconds 200 }
    if ($null -ne $app.ActiveDocument) { throw 'Could not close test file' }
}

function Invoke-CleanupCase($file) {
    $name = $file.BaseName
    $id = switch ($name.Substring(0,1)) {
        'S' { 356 }
        'R' { 368 }
        'B' { 2160 }
        default { throw "Unknown case $name" }
    }
    if ($Stage -eq 'paired') {
        $project = (Get-Item -LiteralPath (Join-Path $base ('project\' + $file.Name))).FullName
    }
    $existing = @(Get-Process -Name ChemDraw -ErrorAction SilentlyContinue |
        ForEach-Object { $_.Id })
    $app = New-Object -ComObject ChemDraw.Application
    $hwnd = [intptr][long]$app.MainWindow
    [uint32] $owner = 0
    $null = [CleanupWindow]::GetWindowThreadProcessId($hwnd, [ref] $owner)
    $process = Get-Process -Id $owner
    if ($owner -in $existing -or $process.ProcessName -ne 'ChemDraw' -or
        $app.Visible -or $app.Documents.Count -ne 0) {
        throw 'ChemDraw did not provide a new private instance'
    }
    try {
        if ($process.MainModule.FileVersionInfo.FileVersion -notlike '25.5.*') {
            throw 'These menu command IDs were tested on ChemDraw 25.5 only'
        }
        # SW_SHOWMINNOACTIVE. A fully hidden process has no active menu.
        $null = [CleanupWindow]::ShowWindow($hwnd, 7)
        $report = [ordered]@{ case=$name; version=$process.MainModule.FileVersionInfo.FileVersion }
        foreach ($mode in $branches) {
            $stem = Join-Path $target "$name-$mode"
            $path = if ($mode -eq 'project') { $project } else { $file.FullName }
            $doc = Open-ControlDocument $path
            try {
                if ($mode -eq 'native') {
                    $select = Find-ChemDrawCommand 54
                    if (!$select.Enabled) { throw "Cannot select $name" }
                    $select.Execute()
                    $item = Find-ChemDrawCommand $id
                    $report.command = $item.Caption
                    $report.commandID = $id
                    $report.selectedAtoms = $doc.Selection.Atoms.Count
                    $report.enabled = $item.Enabled
                    $report.executed = $false
                    if (!$item.Enabled -or !$report.selectedAtoms -or $item.Caption -notlike 'Clean Up *' -or
                        $app.ActiveDocument.FullName -ne $path) {
                        $report | ConvertTo-Json -Depth 4 |
                            Set-Content -LiteralPath (Join-Path $target "$name.json") -Encoding UTF8
                        throw "Cannot execute $($item.Caption) on $name"
                    }
                    $item.Execute()
                    $report.executed = $true
                    $report.modified = $doc.Modified
                    $doc.Objects.Unselect()
                }
                $doc.SaveAs("$stem.cdxml", 1299735619)
            } finally {
                if (!$process.HasExited) { Close-ControlDocument $doc }
            }
            $doc = Open-ControlDocument "$stem.cdxml"
            try {
                $report[$mode] = [ordered]@{
                    atoms=$doc.Atoms.Count; bonds=$doc.Bonds.Count
                    schemes=$doc.ReactionSchemes.Count
                }
                $doc.SaveAs("$stem-again.cdxml", 1299735619)
                $doc.SaveAs("$stem.png", 1715949136)
            } finally {
                if (!$process.HasExited) { Close-ControlDocument $doc }
            }
        }
        $report | ConvertTo-Json -Depth 4 |
            Set-Content -LiteralPath (Join-Path $target "$name.json") -Encoding UTF8
    } finally {
        # ChemDraw may hold an internal, invisible residue dictionary document.
        if (!$process.HasExited -and $null -eq $app.ActiveDocument) {
            $null = [CleanupWindow]::ShowWindow($hwnd, 0)
            $app.Quit()
        }
    }
}

foreach ($file in $files) {
    Write-Output ("Comparing " + $file.BaseName)
    Invoke-CleanupCase $file
    Write-Output ("Verified " + $file.BaseName)
}
