# Remove Avarik's Su-47 pack from the WOP 0.9.5 installation.
# Only deletes files this mod installed (pkg_local tree + ac_su_47 missions).
param([switch]$WhatIf)
$ErrorActionPreference = 'Stop'
$root = 'D:\WarThunderOffline\WarThunderOffline'
$client = Join-Path $root 'client'
$log = Join-Path $root 'work\avariv-su47\uninstall.log'
New-Item -ItemType Directory -Force (Split-Path $log) | Out-Null
function Note([string]$m) { $m | Tee-Object -FilePath $log -Append }

if (Get-Process aces -ErrorAction SilentlyContinue) { throw 'Close the game before uninstalling.' }

$pkgLocal = Join-Path $client 'content\pkg_local'
$missionsDir = Join-Path $client 'UserMissions\ac_su_47'
$loose = @(
    'ac_free_flight_su_47.blk',
    'ac_the_round_table_furball_su_47_easy.blk',
    'ac_the_round_table_furball_su_47_medium.blk',
    'ac_the_round_table_furball_su_47_hard.blk',
    'usr_ac_the_round_table_furball_su_47.csv'
)

if (Test-Path $pkgLocal) {
    $size = (Get-ChildItem $pkgLocal -Recurse -File | Measure-Object -Sum Length).Sum
    Note ("remove pkg_local: {0:N0} bytes" -f $size)
    if (-not $WhatIf) { Remove-Item $pkgLocal -Recurse -Force }
}
if (Test-Path $missionsDir) {
    Note 'remove UserMissions\ac_su_47'
    if (-not $WhatIf) { Remove-Item $missionsDir -Recurse -Force }
}
foreach ($name in $loose) {
    $p = Join-Path (Join-Path $client 'UserMissions') $name
    if (Test-Path $p) { Note "remove $name"; if (-not $WhatIf) { Remove-Item $p -Force } }
}
Note 'done'
