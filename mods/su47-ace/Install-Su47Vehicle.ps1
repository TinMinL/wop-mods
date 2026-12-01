# Install the Su-47 Berkut gold vehicle into WOP 0.9.5.
# Needs one elevation: the client archives and work/mod-runtime carry admin-only ACLs.
param([switch]$NoRebuild)
$ErrorActionPreference = 'Stop'
$root = 'D:\WarThunderOffline\WarThunderOffline'
$log = Join-Path $root 'work\avariv-su47\vehicle-install.log'
New-Item -ItemType Directory -Force (Split-Path $log) | Out-Null
Start-Transcript -LiteralPath $log -Append | Out-Null
try {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $admin = (New-Object Security.Principal.WindowsPrincipal $identity).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
    "elevated=$admin user=$($identity.Name)" | Out-Host
    if (-not $admin) { throw 'Right-click this package and run as administrator (or use 安装Su47载具.cmd).' }
    if (Get-Process aces -ErrorAction SilentlyContinue) { throw 'Close the game before installing.' }

    $user = "$env:USERDOMAIN\$env:USERNAME"

    # 1) make the build staging tree and client archives usable by the normal account
    foreach ($p in @((Join-Path $root 'work\mod-runtime'), (Join-Path $root 'client\aces.vromfs.bin'))) {
        if (Test-Path -LiteralPath $p) {
            takeown /f $p /r /d y 2>$null | Out-Null
            icacls $p /grant "${user}:(OI)(CI)(F)" /t /c 2>$null | Out-Null
            "acl: $p" | Out-Host
        }
    }

    # 2) model / flight model / weapon resources -> content/pkg_local
    $src = 'D:\WarThunderOffline\work\su47\refs\avariv\extracted\content\pkg_local'
    $dst = Join-Path $root 'client\content\pkg_local'
    if (!(Test-Path $src)) { throw "mod source missing: $src" }
    robocopy $src $dst /E /NFL /NDL /NJH /NJS /NP | Out-Null
    "resources merged -> $dst" | Out-Host

    # 3) mod package must be visible to the loader
    $modDir = Join-Path $root 'Mod\su47_ace'
    if (!(Test-Path (Join-Path $modDir 'mod.json'))) { throw 'Mod\su47_ace\mod.json missing' }
    "mod package: $modDir" | Out-Host

    if ($NoRebuild) { 'rebuild skipped (-NoRebuild)' | Out-Host; return }

    # 4) rebuild aces with the new vehicle
    & (Join-Path $root 'runtime\python\python.exe') -X utf8 (Join-Path $root 'tools\prepare_mods.py')
    if ($LASTEXITCODE -ne 0) { throw 'prepare_mods failed' }
    & (Join-Path $root 'runtime\python\python.exe') -B -X utf8 (Join-Path $root 'tools\rebuild_mod_resources.py')
    if ($LASTEXITCODE -ne 0) { throw 'rebuild_mod_resources failed' }
    'aces rebuilt' | Out-Host
}
finally {
    Stop-Transcript | Out-Null
}
