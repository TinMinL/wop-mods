param(
    [ValidateSet('InstallOnly', 'InstallAndLaunch', 'Cleanup')]
    [string]$Action = 'InstallAndLaunch',
    [switch]$RemoveStageACube
)
$ErrorActionPreference = 'Stop'

$WopRoot = 'D:\WarThunderOffline\WarThunderOffline'
$Py = Join-Path $WopRoot 'runtime\python\python.exe'
$WopMod = 'D:\WarThunderOffline\wop模组制作通用接口兼管理器-v1.6\wopmod.py'
$ZipPath = Join-Path $WopRoot 'work\su47-original\stage-b-blockout\su47orig_b-0.1.1.zip'
$ProfileDir = Join-Path $WopRoot 'work\su47-original\stage-b-profile'

$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isAdmin) {
    throw 'Please run this script from an Administrator PowerShell window (required by aces.vromfs.bin ACL and NetworkGuard).'
}

if (Get-Process aces -ErrorAction SilentlyContinue) {
    throw 'aces.exe is still running. Please close the game completely first.'
}

if ($RemoveStageACube) {
    $statePath = Join-Path $WopRoot 'work\mod-manager\state.json'
    if ((Test-Path $statePath) -and ((Get-Content -LiteralPath $statePath -Raw) -match '"su47orig_cube"')) {
        Write-Output '=== Removing Stage-A cube probe (su47orig_cube) ==='
        & $Py -X utf8 $WopMod --root $WopRoot disable su47orig_cube
        & $Py -X utf8 $WopMod --root $WopRoot remove su47orig_cube
    } else {
        Write-Output '=== Stage-A cube probe (su47orig_cube) already removed ==='
    }
}

if ($Action -eq 'Cleanup') {
    Write-Output '=== Disabling and removing su47orig_b ==='
    & $Py -X utf8 $WopMod --root $WopRoot disable su47orig_b
    if ($LASTEXITCODE -ne 0) { throw "wopmod disable failed ($LASTEXITCODE)" }
    & $Py -X utf8 $WopMod --root $WopRoot remove su47orig_b
    if ($LASTEXITCODE -ne 0) { throw "wopmod remove failed ($LASTEXITCODE)" }
    & $Py -X utf8 $WopMod --root $WopRoot verify
    if ($LASTEXITCODE -ne 0) { throw "wopmod verify failed ($LASTEXITCODE)" }
    Write-Output '=== Cleanup complete. ==='
    exit 0
}

Write-Output '=== Validating su47orig_b-0.1.1.zip ==='
& $Py -X utf8 $WopMod --root $WopRoot validate $ZipPath
if ($LASTEXITCODE -ne 0) { throw "wopmod validate failed ($LASTEXITCODE)" }

$statePath = Join-Path $WopRoot 'work\mod-manager\state.json'
if ((Test-Path $statePath) -and ((Get-Content -LiteralPath $statePath -Raw) -match '"su47orig_b"')) {
    Write-Output '=== Replacing existing su47orig_b installation ==='
    & $Py -X utf8 $WopMod --root $WopRoot disable su47orig_b
    if ($LASTEXITCODE -ne 0) { throw "wopmod disable failed ($LASTEXITCODE)" }
    & $Py -X utf8 $WopMod --root $WopRoot remove su47orig_b
    if ($LASTEXITCODE -ne 0) { throw "wopmod remove failed ($LASTEXITCODE)" }
}

Write-Output '=== Installing and enabling su47orig_b (0.1.1) ==='
& $Py -X utf8 $WopMod --root $WopRoot install $ZipPath --enable
if ($LASTEXITCODE -ne 0) { throw "wopmod install failed ($LASTEXITCODE)" }

Write-Output '=== Verifying deployment ==='
& $Py -X utf8 $WopMod --root $WopRoot verify
if ($LASTEXITCODE -ne 0) { throw "wopmod verify failed ($LASTEXITCODE)" }

if ($Action -eq 'InstallAndLaunch') {
    New-Item -ItemType Directory -Force $ProfileDir | Out-Null
    Write-Output "=== Launching WOP 0.9.5 with isolated profile: $ProfileDir ==="
    Write-Output 'Expected: USSR -> Aviation -> Rank VIII -> "Su-47 Berkut (原创白模)" (0 SL / 0 RP / 0 Gold)'
    Write-Output 'Check: Hangar 4-angle view, 3-wheel grounding posture, and basic Test Flight takeoff/pitch/roll/yaw control.'
    & (Join-Path $WopRoot 'Start-Offline.ps1') -DataDir $ProfileDir
}
