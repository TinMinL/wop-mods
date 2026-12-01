param(
    [ValidateSet('InstallOnly', 'InstallAndLaunch', 'Cleanup')]
    [string]$Action = 'InstallAndLaunch'
)
$ErrorActionPreference = 'Stop'

$WopRoot = 'D:\WarThunderOffline\WarThunderOffline'
$Py = Join-Path $WopRoot 'runtime\python\python.exe'
$WopMod = 'D:\WarThunderOffline\wop模组制作通用接口兼管理器-v1.6\wopmod.py'
$ZipPath = Join-Path $WopRoot 'work\su47-soviet\su47_s37-1.0.8.zip'
$ProfileDir = Join-Path $WopRoot 'work\su47-soviet\test-profile'

$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isAdmin) {
    throw 'Please run this script from an Administrator PowerShell window (required by aces.vromfs.bin ACL and NetworkGuard).'
}

if (Get-Process aces -ErrorAction SilentlyContinue) {
    throw 'aces.exe is still running. Please close the game completely first.'
}

$statePath = Join-Path $WopRoot 'work\mod-manager\state.json'

if ($Action -eq 'Cleanup') {
    if ((Test-Path $statePath) -and ((Get-Content -LiteralPath $statePath -Raw) -match '"su47_s37"')) {
        Write-Output '=== Disabling and removing su47_s37 ==='
        & $Py -X utf8 $WopMod --root $WopRoot disable su47_s37
        if ($LASTEXITCODE -ne 0) { throw "wopmod disable failed ($LASTEXITCODE)" }
        & $Py -X utf8 $WopMod --root $WopRoot remove su47_s37
        if ($LASTEXITCODE -ne 0) { throw "wopmod remove failed ($LASTEXITCODE)" }
    }
    & $Py -X utf8 $WopMod --root $WopRoot verify
    if ($LASTEXITCODE -ne 0) { throw "wopmod verify failed ($LASTEXITCODE)" }
    Write-Output '=== Cleanup complete. ==='
    exit 0
}

Write-Output '=== Validating su47_s37-1.0.8.zip ==='
& $Py -X utf8 $WopMod --root $WopRoot validate $ZipPath
if ($LASTEXITCODE -ne 0) { throw "wopmod validate failed ($LASTEXITCODE)" }

# Disable su47_ace (keep in library untouched!) and su47orig_b if enabled to prevent su_47 resource name collision
if (Test-Path $statePath) {
    $stateObj = Get-Content -LiteralPath $statePath -Raw | ConvertFrom-Json
    foreach ($conflictId in @('su47_ace', 'su47orig_b')) {
        $pkg = $stateObj.packages.$conflictId
        if ($null -ne $pkg -and $pkg.enabled) {
            Write-Output "=== Disabling conflicting mod '$conflictId' (library preserved) ==="
            & $Py -X utf8 $WopMod --root $WopRoot disable $conflictId
            if ($LASTEXITCODE -ne 0) { throw "wopmod disable $conflictId failed ($LASTEXITCODE)" }
        }
    }
    if ($null -ne $stateObj.packages.su47_s37) {
        Write-Output '=== Replacing existing su47_s37 installation ==='
        if ($stateObj.packages.su47_s37.enabled) {
            & $Py -X utf8 $WopMod --root $WopRoot disable su47_s37
            if ($LASTEXITCODE -ne 0) { throw "wopmod disable failed ($LASTEXITCODE)" }
        }
        & $Py -X utf8 $WopMod --root $WopRoot remove su47_s37
        if ($LASTEXITCODE -ne 0) { throw "wopmod remove failed ($LASTEXITCODE)" }
    }
}

Write-Output '=== Installing and enabling su47_s37 (1.0.8 Soviet S-37 + Gold Premium Ace 10x) ==='
& $Py -X utf8 $WopMod --root $WopRoot install $ZipPath --enable
if ($LASTEXITCODE -ne 0) { throw "wopmod install failed ($LASTEXITCODE)" }

Write-Output '=== Verifying deployment ==='
& $Py -X utf8 $WopMod --root $WopRoot verify
if ($LASTEXITCODE -ne 0) { throw "wopmod verify failed ($LASTEXITCODE)" }

if ($Action -eq 'InstallAndLaunch') {
    New-Item -ItemType Directory -Force $ProfileDir | Out-Null
    Write-Output "=== Launching WOP 0.9.5 with isolated profile: $ProfileDir ==="
    Write-Output 'Expected in USSR -> Aviation -> Rank VIII [BR 13.7]:'
    Write-Output '  - "Su-47 Berkut (S-37 苏联原型机)" [0 SL]'
    Write-Output '  - "Su-47 Berkut (金币·皇牌空战 10x 版)" [10160 GE Gold Premium base su_30mk2v_venezuela]'
    Write-Output 'Checklist (v1.0.8):'
    Write-Output '  1. 100% wpcost parity on BOTH units: Grom-1 (su_30sm2_grom_2 / su_30mk2v_venezuela_kh_59m) saves directly with zero buy bug'
    Write-Output '  2. True Gold Premium card background & SL/RP multipliers on Ace 10x edition'
    Write-Output '  3. Unlimited 180-deg off-boresight seekers across all AAM/ATGM missiles + drop-then-ignite (-12 m/s ejection, 0.50-0.75s fireDelay)'
    & (Join-Path $WopRoot 'Start-Offline.ps1') -DataDir $ProfileDir
}
