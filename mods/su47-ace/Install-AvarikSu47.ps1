# Install Avarik's native Su-47 pack into the WOP 0.9.5 installation.
# Run only while the game is closed. Copies content + missions, then writes the
# resPacks list that makes the client load the mod's resource packs.
param([switch]$CheckOnly)
$ErrorActionPreference = 'Stop'
$src  = 'D:\WarThunderOffline\work\su47\refs\avariv\extracted'
$root = 'D:\WarThunderOffline\WarThunderOffline'
$client = Join-Path $root 'client'
$log = Join-Path $root 'work\avariv-su47\install.log'
New-Item -ItemType Directory -Force (Split-Path $log) | Out-Null

function Note([string]$m) { $m | Tee-Object -FilePath $log -Append }

if (!(Test-Path (Join-Path $src 'content\pkg_local'))) { throw 'Mod source missing' }
if (Get-Process aces -ErrorAction SilentlyContinue) { throw 'Close the game before installing.' }

$files = @(
  'content\pkg_local\res\pkg_local_\su_47.grp',
  'content\pkg_local\res\pkg_local_\su_47_logic.grp',
  'content\pkg_local\res\pkg_local_\su_47.dxp.bin'
)
foreach ($f in $files) {
    $p = Join-Path $src $f
    if (!(Test-Path $p)) { throw "Missing pack $f" }
    Note ("source ok: {0} {1:N0} bytes" -f $f, (Get-Item $p).Length)
}
if ($CheckOnly) { Note 'check only, nothing written'; return }

# 1) merge content and missions (never delete anything)
robocopy (Join-Path $src 'content\pkg_local') (Join-Path $client 'content\pkg_local') /E /NFL /NDL /NJH /NJS /NP | Out-Null
robocopy (Join-Path $src 'UserMissions') (Join-Path $client 'UserMissions') /E /NFL /NDL /NJH /NJS /NP | Out-Null
Note 'content + missions merged'

# 2) resource pack list so the client actually loads the Su-47 packs
$resDir = Join-Path $client 'content\pkg_local\res'
New-Item -ItemType Directory -Force $resDir | Out-Null
$resPacks = Join-Path $resDir 'resPacks.blk'
if (Test-Path $resPacks) { Copy-Item $resPacks ($resPacks + '.bak-avariv') -Force }
@'
gameResPacks { pack:t="pkg_local_/su_47.grp"; }
gameResPacks { pack:t="pkg_local_/su_47_logic.grp"; }
ddsxTexPacks { pack:t="pkg_local_/su_47.dxp.bin"; }
'@ | Set-Content $resPacks -Encoding utf8
Note 'resPacks.blk written'

# 3) report what the client will see
$missions = Get-ChildItem (Join-Path $client 'UserMissions\ac_su_47') -Filter '*.blk' -ErrorAction SilentlyContinue
Note ("missions installed: " + ($missions.Name -join ', '))
Note 'done'
