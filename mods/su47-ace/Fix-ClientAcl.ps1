# One-time repair: let the normal (non-elevated) account read the client archives
# and write the mod-runtime tree, so later launches need no UAC.
$ErrorActionPreference = 'Stop'
$root = 'D:\WarThunderOffline\WarThunderOffline'
$log = Join-Path $root 'work\avariv-su47\acl-repair.log'
New-Item -ItemType Directory -Force (Split-Path $log) | Out-Null
$user = "$env:USERDOMAIN\$env:USERNAME"
"SID: $(([Security.Principal.WindowsIdentity]::GetCurrent()).User.Value)" | Set-Content -LiteralPath $log -Encoding UTF8
"USER: $user" | Add-Content -LiteralPath $log -Encoding UTF8

$targets = @(
    (Join-Path $root 'client\aces.vromfs.bin'),
    (Join-Path $root 'client\char.vromfs.bin'),
    (Join-Path $root 'client\gui.vromfs.bin'),
    (Join-Path $root 'client\game.vromfs.bin')
)
foreach ($t in $targets) {
    if (!(Test-Path -LiteralPath $t)) { "missing: $t" | Add-Content -LiteralPath $log; continue }
    "before: $((Get-Acl -LiteralPath $t).AccessToString -replace "`r?`n", ' | ')" | Add-Content -LiteralPath $log
    takeown /f $t /a | Out-Null
    icacls $t /grant "${user}:(F)" /c | Out-Null
    icacls $t /grant "*S-1-5-32-545:(RX)" /c | Out-Null
    "after : $((Get-Acl -LiteralPath $t).AccessToString -replace "`r?`n", ' | ')" | Add-Content -LiteralPath $log
}

# mod-runtime staging dirs created under an elevated token
$runtime = Join-Path $root 'work\mod-runtime'
if (Test-Path -LiteralPath $runtime) {
    takeown /f $runtime /r /d y 2>$null | Out-Null
    icacls $runtime /grant "${user}:(OI)(CI)(F)" /t /c | Out-Null
    "runtime granted: $runtime" | Add-Content -LiteralPath $log
}

# verify from this elevated context and report
foreach ($t in $targets) {
    if (Test-Path -LiteralPath $t) {
        try { $fs = [IO.File]::Open($t, 'Open', 'Read', 'Read'); "readable now: $t" | Add-Content -LiteralPath $log; $fs.Close() }
        catch { "STILL BLOCKED: $t : $($_.Exception.Message)" | Add-Content -LiteralPath $log }
    }
}
'done' | Add-Content -LiteralPath $log
