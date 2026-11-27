# OpenUA G-ART P4: install a DOS hack package (root replacement files) into an Unlimited Adventures folder.
#
# This file is copied into a package as install.ps1 by tools/gfx_pack_dos.py. It reads MANIFEST.json next to itself.
#
#   powershell -NoProfile -ExecutionPolicy Bypass -File install.ps1 -Target "<game folder>" [-Check]
#
# -Target is REQUIRED and has no default: it is the game folder that contains DISK2\ (never guessed).
# -Check verifies everything and writes nothing.
#
# What it does, in order (any failure stops before the game files are touched, or rolls back):
#   1. checks the package: every file listed in MANIFEST.json exists and hashes to pack_sha256; so do the scripts.
#   2. checks the target: DISK2\ exists; no state.json from an earlier install is present.
#   3. checks the stock files: every listed file hashes to stock_sha256. Refuses otherwise (a different game build,
#      or a pack is already in place).
#   4. backs up each stock file to <target>\OPENUA-GFX-P4\backup\<path> and checks the copy's hash.
#   5. writes <target>\OPENUA-GFX-P4\state.json (status installing), copies the pack files over the stock files,
#      checks each one's hash, and sets status installed. A failed copy restores the backups first.
# restore.ps1 undoes it exactly (byte for byte, checked by sha256).

param(
	[Parameter(Mandatory = $true)][string]$Target,
	[switch]$Check
)

$ErrorActionPreference = 'Stop'
$Pkg = $PSScriptRoot
$StateName = 'OPENUA-GFX-P4'

function Get-Sha256Lower([string]$Path) {
	return (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
}

function Stop-Install([string]$Message) {
	Write-Host ("REFUSED: " + $Message) -ForegroundColor Red
	exit 2
}

function Write-StateFile([string]$Path, $Object) {
	$json = $Object | ConvertTo-Json -Depth 6
	[System.IO.File]::WriteAllText($Path, $json + "`n", (New-Object System.Text.UTF8Encoding($false)))
}

# ---- 1. package -----------------------------------------------------------------------------------------
$manifestPath = Join-Path $Pkg 'MANIFEST.json'
if (-not (Test-Path -LiteralPath $manifestPath -PathType Leaf)) { Stop-Install "MANIFEST.json is not next to install.ps1" }
$man = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
if ($man.schema -ne 'openua.gfx-p4-manifest' -or $man.schema_version -ne 1) { Stop-Install "unknown manifest schema" }

$pkgProblems = @()
foreach ($f in $man.files) {
	$p = Join-Path $Pkg $f.path
	if (-not (Test-Path -LiteralPath $p -PathType Leaf)) { $pkgProblems += "package file missing: $($f.path)"; continue }
	if ((Get-Sha256Lower $p) -ne $f.pack_sha256) { $pkgProblems += "package file hash differs: $($f.path)" }
}
foreach ($prop in $man.scripts.PSObject.Properties) {
	$p = Join-Path $Pkg $prop.Name
	if (-not (Test-Path -LiteralPath $p -PathType Leaf) -or (Get-Sha256Lower $p) -ne $prop.Value) {
		$pkgProblems += "script differs from the manifest: $($prop.Name)"
	}
}
if ($pkgProblems.Count -gt 0) { Stop-Install ("the package is damaged: " + ($pkgProblems -join '; ')) }

# ---- 2. target ------------------------------------------------------------------------------------------
if (-not (Test-Path -LiteralPath $Target -PathType Container)) { Stop-Install "target folder does not exist: $Target" }
$Target = (Resolve-Path -LiteralPath $Target).Path
if ($Target -eq (Resolve-Path -LiteralPath $Pkg).Path) { Stop-Install "the target is the package folder" }
if (-not (Test-Path -LiteralPath (Join-Path $Target 'DISK2') -PathType Container)) {
	Stop-Install "no DISK2 folder in the target: $Target"
}
$StateDir = Join-Path $Target $StateName
$StateFile = Join-Path $StateDir 'state.json'
if (Test-Path -LiteralPath $StateFile) {
	Stop-Install "a pack is already installed here ($StateFile). Run restore.ps1 first."
}

# ---- 3. stock files -------------------------------------------------------------------------------------
$stockProblems = @()
foreach ($f in $man.files) {
	$t = Join-Path $Target $f.path
	if (-not (Test-Path -LiteralPath $t -PathType Leaf)) { $stockProblems += "missing: $($f.path)"; continue }
	$h = Get-Sha256Lower $t
	if ($h -eq $f.stock_sha256) { continue }
	if ($h -eq $f.pack_sha256) { $stockProblems += "$($f.path) is already the pack file (not the stock one)" }
	else { $stockProblems += "$($f.path) differs from the stock file this pack was built against" }
}
if ($stockProblems.Count -gt 0) { Stop-Install ("the target is not the stock install: " + ($stockProblems -join '; ')) }

if ($Check) {
	Write-Host ("CHECK OK: " + $man.files.Count + " stock files match; the package " + $man.pack_id + " is intact. Nothing written.") -ForegroundColor Green
	exit 0
}

# ---- 4. backups -----------------------------------------------------------------------------------------
$BackupDir = Join-Path $StateDir 'backup'
New-Item -ItemType Directory -Force -Path $BackupDir | Out-Null
foreach ($f in $man.files) {
	$t = Join-Path $Target $f.path
	$b = Join-Path $BackupDir $f.path
	New-Item -ItemType Directory -Force -Path (Split-Path -Parent $b) | Out-Null
	if (Test-Path -LiteralPath $b -PathType Leaf) {
		if ((Get-Sha256Lower $b) -ne $f.stock_sha256) { Stop-Install "an old backup differs from the stock file: $b" }
	} else {
		Copy-Item -LiteralPath $t -Destination $b
		if ((Get-Sha256Lower $b) -ne $f.stock_sha256) { Stop-Install "backup copy failed the hash check: $($f.path)" }
	}
}

# ---- 5. copy and check ----------------------------------------------------------------------------------
$state = [ordered]@{
	schema = 'openua.gfx-p4-state'; schema_version = 1; pack_id = $man.pack_id; status = 'installing'
	started = (Get-Date).ToString('o'); target = $Target
	files = @($man.files | ForEach-Object { [ordered]@{ path = $_.path; stock_sha256 = $_.stock_sha256; pack_sha256 = $_.pack_sha256 } })
}
Write-StateFile $StateFile $state

function Undo-Install {
	foreach ($f in $man.files) {
		$t = Join-Path $Target $f.path
		$b = Join-Path (Join-Path $BackupDir $f.path)
		if (Test-Path -LiteralPath $b -PathType Leaf) { Copy-Item -LiteralPath $b -Destination $t -Force }
	}
}

try {
	foreach ($f in $man.files) {
		$src = Join-Path $Pkg $f.path
		$t = Join-Path $Target $f.path
		Copy-Item -LiteralPath $src -Destination $t -Force
		if ((Get-Sha256Lower $t) -ne $f.pack_sha256) { throw "copy did not verify: $($f.path)" }
	}
} catch {
	Undo-Install
	foreach ($f in $man.files) {
		if ((Get-Sha256Lower (Join-Path $Target $f.path)) -ne $f.stock_sha256) {
			Write-Host ("ROLLBACK FAILED for " + $f.path + ": restore.ps1 with the backups is needed") -ForegroundColor Red
		}
	}
	Stop-Install ("install failed and was rolled back: " + $_.Exception.Message)
}

$state.status = 'installed'
Write-StateFile $StateFile $state
Write-Host ("INSTALLED " + $man.pack_id + ": " + $man.files.Count + " files replaced; backups in " + $BackupDir) -ForegroundColor Green
foreach ($f in $man.files) { Write-Host ("  " + $f.path + "  " + $f.pack_sha256.Substring(0, 12)) }
exit 0
