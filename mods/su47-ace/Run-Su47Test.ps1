# Launch the 0.9.5 client with a specific probe mission (needs elevation because
# the client archives carry a deny-read ACL that only the elevated game bypasses).
param([string]$Mission = 'ac_free_flighth_su_47_water', [string]$DataDir = 'D:\WarThunderOffline\WarThunderOffline\work\su47-probe\profile')
$ErrorActionPreference = 'Stop'
$root = 'D:\WarThunderOffline\WarThunderOffline'
$log = Join-Path $root 'work\avariv-su47\launch.log'
New-Item -ItemType Directory -Force (Split-Path $log) | Out-Null
"=== LAUNCH $(Get-Date -Format o) mission=$Mission ===" | Set-Content -LiteralPath $log -Encoding UTF8

$exe = Join-Path $root 'client\win64\aces.exe'
if (!(Test-Path $exe)) { throw 'aces.exe missing' }

$argument = @('-forcestart', ('-offlineDataDir:' + $DataDir.Replace('\', '/')),
              ('-offlineProjectDir:' + $root.Replace('\', '/')),
              ('-offlineProbeMission:' + $Mission))
"A $($exe) $($argument -join ' ')" | Add-Content -LiteralPath $log -Encoding UTF8
$game = Start-Process -FilePath $exe -WorkingDirectory (Join-Path $root 'client') -ArgumentList $argument -PassThru
"pid=$($game.Id)" | Add-Content -LiteralPath $log -Encoding UTF8
