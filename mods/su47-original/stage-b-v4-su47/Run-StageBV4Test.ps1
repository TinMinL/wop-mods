param(
    [ValidateSet('InstallOnly', 'InstallAndLaunch', 'Cleanup')]
    [string]$Action = 'InstallAndLaunch'
)
$ErrorActionPreference = 'Stop'

$WopRoot = 'D:\WarThunderOffline\WarThunderOffline'
$Py = Join-Path $WopRoot 'runtime\python\python.exe'
$WopMod = 'D:\WarThunderOffline\wop模组制作通用接口兼管理器-v1.6\wopmod.py'
$ZipPath = Join-Path $WopRoot 'work\su47-original\stage-b-v4-su47\su47orig_b-0.4.0.zip'
$ProfileDir = Join-Path $WopRoot 'work\su47-original\stage-b-profile'

$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isAdmin) {
    throw 'Please run this script from an Administrator PowerShell window (required by aces.vromfs.bin ACL and NetworkGuard).'
}

if (Get-Process aces -ErrorAction SilentlyContinue) {
    throw 'aces.exe is still running. Please close the game completely first.'
}

$statePath = Join-Path $WopRoot 'work\mod-manager\state.json'

if ($Action -eq 'Cleanup') {
    if ((Test-Path $statePath) -and ((Get-Content -LiteralPath $statePath -Raw) -match '"su47orig_b"')) {
        Write-Output '=== Disabling and removing su47orig_b ==='
        & $Py -X utf8 $WopMod --root $WopRoot disable su47orig_b
        if ($LASTEXITCODE -ne 0) { throw "wopmod disable failed ($LASTEXITCODE)" }
        & $Py -X utf8 $WopMod --root $WopRoot remove su47orig_b
        if ($LASTEXITCODE -ne 0) { throw "wopmod remove failed ($LASTEXITCODE)" }
    }
    & $Py -X utf8 $WopMod --root $WopRoot verify
    if ($LASTEXITCODE -ne 0) { throw "wopmod verify failed ($LASTEXITCODE)" }
    Write-Output '=== Cleanup complete. ==='
    exit 0
}

Write-Output '=== Validating su47orig_b-0.4.0.zip ==='
& $Py -X utf8 $WopMod --root $WopRoot validate $ZipPath
if ($LASTEXITCODE -ne 0) { throw "wopmod validate failed ($LASTEXITCODE)" }

if ((Test-Path $statePath) -and ((Get-Content -LiteralPath $statePath -Raw) -match '"su47orig_b"')) {
    Write-Output '=== Replacing existing su47orig_b installation ==='
    & $Py -X utf8 $WopMod --root $WopRoot disable su47orig_b
    if ($LASTEXITCODE -ne 0) { throw "wopmod disable failed ($LASTEXITCODE)" }
    & $Py -X utf8 $WopMod --root $WopRoot remove su47orig_b
    if ($LASTEXITCODE -ne 0) { throw "wopmod remove failed ($LASTEXITCODE)" }
}

Write-Output '=== Installing and enabling su47orig_b (0.4.0 True S-37 + Fixed Skeleton/Anim + Cockpit) ==='
& $Py -X utf8 $WopMod --root $WopRoot install $ZipPath --enable
if ($LASTEXITCODE -ne 0) { throw "wopmod install failed ($LASTEXITCODE)" }

Write-Output '=== Verifying deployment ==='
& $Py -X utf8 $WopMod --root $WopRoot verify
if ($LASTEXITCODE -ne 0) { throw "wopmod verify failed ($LASTEXITCODE)" }

if ($Action -eq 'InstallAndLaunch') {
    New-Item -ItemType Directory -Force $ProfileDir | Out-Null
    Write-Output "=== Launching WOP 0.9.5 with isolated profile: $ProfileDir ==="
    Write-Output 'Expected: USSR -> Aviation -> Rank VIII -> "Su-47 Berkut (原创精模 v0.4)"'
    Write-Output 'Checklist:'
    Write-Output '  1. True S-37 silhouette: swan-neck drooped nose, wide BWB strake, exposed twin titanium engine nacelles & 16-petal nozzles, 17-deg swept fins'
    Write-Output '  2. Flush canopy dome with zero sill gap + seated animated ikPilot + K-36 seat + dash/3 MFDs/green HUD'
    Write-Output '  3. First-person cockpit view (F2/V): articulated sidestick/throttle, 3 tactical MFDs, backup dials, green HUD & OLS-27'
    Write-Output '  4. Hangar & runway spawn: main & nose wheels sitting flush on tarmac with active oleo suspension sink'
    Write-Output '  5. Taxi/flight: rotating tires (wheel_c/l/r) + deflecting ailerons/flaps/canards/tailerons/rudders'
    & (Join-Path $WopRoot 'Start-Offline.ps1') -DataDir $ProfileDir
}
