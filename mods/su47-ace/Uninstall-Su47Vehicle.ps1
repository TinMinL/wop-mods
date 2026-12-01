# Remove the Su-47 Berkut gold vehicle and rebuild aces without it.
$ErrorActionPreference = 'Stop'
$root = 'D:\WarThunderOffline\WarThunderOffline'
$log = Join-Path $root 'work\avariv-su47\vehicle-uninstall.log'
New-Item -ItemType Directory -Force (Split-Path $log) | Out-Null
Start-Transcript -LiteralPath $log -Append | Out-Null
try {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $admin = (New-Object Security.Principal.WindowsPrincipal $identity).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
    "elevated=$admin" | Out-Host
    if (-not $admin) { throw 'Run as administrator.' }
    if (Get-Process aces -ErrorAction SilentlyContinue) { throw 'Close the game first.' }

    $modDir = Join-Path $root 'Mod\su47_ace'
    if (Test-Path $modDir) { Remove-Item $modDir -Recurse -Force; "removed $modDir" | Out-Host }

    & (Join-Path $root 'runtime\python\python.exe') -B -X utf8 (Join-Path $root 'tools\rebuild_mod_resources.py')
    if ($LASTEXITCODE -ne 0) { throw 'rebuild_mod_resources failed' }
    'aces rebuilt without the mod' | Out-Host
}
finally {
    Stop-Transcript | Out-Null
}
