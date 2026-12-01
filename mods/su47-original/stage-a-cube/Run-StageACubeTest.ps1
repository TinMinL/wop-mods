param(
    [ValidateSet('InstallOnly', 'InstallAndLaunch', 'Cleanup')]
    [string]$Action = 'InstallAndLaunch'
)
$ErrorActionPreference = 'Stop'

$WopRoot = 'D:\WarThunderOffline\WarThunderOffline'
$Py = Join-Path $WopRoot 'runtime\python\python.exe'
$WopMod = 'D:\WarThunderOffline\wop模组制作通用接口兼管理器-v1.6\wopmod.py'
$ZipPath = Join-Path $WopRoot 'work\su47-original\stage-a-cube\su47orig_cube-0.1.0.zip'
$ProfileDir = Join-Path $WopRoot 'work\su47-original\stage-a-profile'

$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isAdmin) {
    throw 'Please run this script from an Administrator PowerShell window (required by aces.vromfs.bin ACL and NetworkGuard).'
}

if (Get-Process aces -ErrorAction SilentlyContinue) {
    throw 'aces.exe is still running. Please close the game completely first.'
}

if ($Action -eq 'Cleanup') {
    Write-Output '=== Disabling and removing su47orig_cube ==='
    & $Py -X utf8 $WopMod --root $WopRoot disable su47orig_cube
    if ($LASTEXITCODE -ne 0) { throw "wopmod disable failed ($LASTEXITCODE)" }
    & $Py -X utf8 $WopMod --root $WopRoot remove su47orig_cube
    if ($LASTEXITCODE -ne 0) { throw "wopmod remove failed ($LASTEXITCODE)" }
    & $Py -X utf8 $WopMod --root $WopRoot verify
    if ($LASTEXITCODE -ne 0) { throw "wopmod verify failed ($LASTEXITCODE)" }
    Write-Output '=== Cleanup complete. Formal mods and archives verified. ==='
    exit 0
}

Write-Output '=== Validating su47orig_cube-0.1.0.zip ==='
& $Py -X utf8 $WopMod --root $WopRoot validate $ZipPath
if ($LASTEXITCODE -ne 0) { throw "wopmod validate failed ($LASTEXITCODE)" }

Write-Output '=== Installing and enabling su47orig_cube ==='
& $Py -X utf8 $WopMod --root $WopRoot install $ZipPath --enable
if ($LASTEXITCODE -ne 0) { throw "wopmod install failed ($LASTEXITCODE)" }

Write-Output '=== Verifying deployment ==='
& $Py -X utf8 $WopMod --root $WopRoot verify
if ($LASTEXITCODE -ne 0) { throw "wopmod verify failed ($LASTEXITCODE)" }

if ($Action -eq 'InstallAndLaunch') {
    New-Item -ItemType Directory -Force $ProfileDir | Out-Null
    Write-Output "=== Launching WOP 0.9.5 with isolated profile: $ProfileDir ==="
    Write-Output 'Expected: USSR -> Aviation -> Rank I -> "Su-47 Stage-A 棋盘格探针" (0 SL / 0 RP)'
    Write-Output 'Check: Preview / Test Flight shows purple-yellow checkerboard body + pointed +X nose + dorsal fin.'
    & (Join-Path $WopRoot 'Start-Offline.ps1') -DataDir $ProfileDir
}
