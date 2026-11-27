# OpenUA G-ART P4: restore the stock DOS root files that install.ps1 replaced. Byte for byte.
#
# This file is copied into a package as restore.ps1 by tools/gfx_pack_dos.py. It needs no package: it works from
# <target>\OPENUA-GFX-P4\state.json and the backups in <target>\OPENUA-GFX-P4\backup\.
#
#   powershell -NoProfile -ExecutionPolicy Bypass -File restore.ps1 -Target "<game folder>" [-Check]
#
# -Target is REQUIRED and has no default. -Check verifies and writes nothing.
# It refuses (and changes nothing) when:
#   * there is no state.json (nothing was installed by install.ps1 in that folder);
#   * a backup does not hash to the stock hash recorded in state.json;
#   * a game file is neither the stock file nor the pack file (someone else changed it since install).
# After a successful restore, state.json is renamed to restored-<time>.json (kept as the record) and the backups stay.

param(
	[Parameter(Mandatory = $true)][string]$Target,
	[switch]$Check
)

$ErrorActionPreference = 'Stop'
$StateName = 'OPENUA-GFX-P4'

function Get-Sha256Lower([string]$Path) {
	return (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
}

function Stop-Restore([string]$Message) {
	Write-Host ("REFUSED: " + $Message) -ForegroundColor Red
	exit 2
}

if (-not (Test-Path -LiteralPath $Target -PathType Container)) { Stop-Restore "target folder does not exist: $Target" }
$Target = (Resolve-Path -LiteralPath $Target).Path
$StateDir = Join-Path $Target $StateName
$StateFile = Join-Path $StateDir 'state.json'
if (-not (Test-Path -LiteralPath $StateFile -PathType Leaf)) {
	Stop-Restore "no state.json in ${StateDir}: nothing to restore"
}
$st = Get-Content -LiteralPath $StateFile -Raw | ConvertFrom-Json
if ($st.schema -ne 'openua.gfx-p4-state' -or $st.schema_version -ne 1) { Stop-Restore "unknown state schema" }
if ($st.status -ne 'installed' -and $st.status -ne 'installing') { Stop-Restore "state status is '$($st.status)'" }

$BackupDir = Join-Path $StateDir 'backup'
$problems = @()
foreach ($f in $st.files) {
	$b = Join-Path $BackupDir $f.path
	$t = Join-Path $Target $f.path
	if (-not (Test-Path -LiteralPath $b -PathType Leaf)) { $problems += "backup missing: $($f.path)"; continue }
	if ((Get-Sha256Lower $b) -ne $f.stock_sha256) { $problems += "backup is not the stock file: $($f.path)"; continue }
	if (-not (Test-Path -LiteralPath $t -PathType Leaf)) { $problems += "game file missing: $($f.path)"; continue }
	$h = Get-Sha256Lower $t
	if ($h -ne $f.stock_sha256 -and $h -ne $f.pack_sha256) {
		$problems += "game file changed since install (neither stock nor pack): $($f.path)"
	}
}
if ($problems.Count -gt 0) { Stop-Restore ("nothing was changed. " + ($problems -join '; ')) }

if ($Check) {
	Write-Host ("CHECK OK: " + $st.files.Count + " backups are the stock files; restore would copy them back. Nothing written.") -ForegroundColor Green
	exit 0
}

foreach ($f in $st.files) {
	$b = Join-Path $BackupDir $f.path
	$t = Join-Path $Target $f.path
	Copy-Item -LiteralPath $b -Destination $t -Force
	if ((Get-Sha256Lower $t) -ne $f.stock_sha256) { Stop-Restore "restored file does not match the stock hash: $($f.path)" }
}

$stamp = (Get-Date).ToString('yyyyMMdd-HHmmss')
Rename-Item -LiteralPath $StateFile -NewName ("restored-" + $stamp + ".json")
Write-Host ("RESTORED " + $st.pack_id + ": " + $st.files.Count + " stock files copied back and checked by sha256.") -ForegroundColor Green
exit 0
