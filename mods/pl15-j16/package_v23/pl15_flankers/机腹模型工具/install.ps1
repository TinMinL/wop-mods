param([string]$GameRoot = '')
# PL-15 / J-16 机腹双联模型：安装（可选）
# 把本工具文件夹放在 WarThunderOffline 根目录，然后右键“以管理员身份运行”或用 cmd。
$ErrorActionPreference = 'Stop'
$tool = Split-Path -Parent $MyInvocation.MyCommand.Path
if ($GameRoot -eq '') {
  $parent = Split-Path -Parent $tool
  if (Test-Path -LiteralPath (Join-Path $parent 'data\client-build.json')) { $GameRoot = $parent }
  elseif (Test-Path -LiteralPath (Join-Path $tool 'data\client-build.json')) { $GameRoot = $tool }
  else { throw '找不到游戏根目录：请把“机腹模型工具”文件夹放在 WarThunderOffline 根目录后再运行。' }
}
$GameRoot = (Resolve-Path -LiteralPath $GameRoot).Path

$offset = 34809600
$size = 134800
$beforeSha = '2efd29f8fe517fb01696ec0617b03f644495df94e11e01d2c71605ecdd822ed0'
$afterSha = '3a6640f17f7ab67a3c7992c4100da549fc8ec600110101348d5ee54bf54fc4b8'

if (Get-Process aces -ErrorAction SilentlyContinue) { throw '游戏仍在运行：请完全退出游戏（aces.exe）后再安装。' }

$air = Join-Path $GameRoot 'client\content\base\res\aircrafts\air.grp'
if (-not (Test-Path -LiteralPath $air)) { throw ('找不到 air.grp：' + $air) }
$afterPath = Join-Path $tool 'after.bin'
$beforePath = Join-Path $tool 'before.bin'
foreach ($p in $afterPath, $beforePath) { if (-not (Test-Path -LiteralPath $p)) { throw ('工具文件缺失：' + $p) } }

$afterBytes = [IO.File]::ReadAllBytes($afterPath)
if ($afterBytes.Length -ne $size) { throw 'after.bin 长度不正确，工具包可能损坏。' }

$fs = [IO.File]::Open($air, 'Open', 'ReadWrite', 'None')
try {
  $stream = $fs
  $buffer = New-Object byte[] $size
  $stream.Seek($offset, 'Begin') | Out-Null
  $read = 0
  while ($read -lt $size) {
    $n = $stream.Read($buffer, $read, $size - $read)
    if ($n -le 0) { throw '读取 air.grp 失败。' }
    $read += $n
  }
  $sha = [Security.Cryptography.SHA256]::Create()
  $current = -join ($sha.ComputeHash($buffer) | ForEach-Object { $_.ToString('x2') })
  if ($current -eq $afterSha) { Write-Output '机腹模型已经安装过，无需重复操作。'; exit 0 }
  if ($current -ne $beforeSha) {
    throw ("air.grp 的 J-16 片段哈希不符：" + $current + "。已拒绝修改，请确认客户端版本为 2.61.0.11 且没有其他模型补丁。")
  }

  $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
  $backupDir = Join-Path $GameRoot ('work\backups\j16-belly-model\' + $stamp)
  New-Item -ItemType Directory -Path $backupDir -Force | Out-Null
  [IO.File]::WriteAllBytes((Join-Path $backupDir 'before.bin'), $buffer)
  $state = [ordered]@{
    installedUTC = (Get-Date).ToUniversalTime().ToString('o')
    offset = $offset
    size = $size
    beforeSha256 = $beforeSha
    afterSha256 = $afterSha
    airGrp = 'client/content/base/res/aircrafts/air.grp'
    backup = ($backupDir.Substring($GameRoot.Length + 1))
  }
  $state | ConvertTo-Json -Depth 3 | Set-Content -LiteralPath (Join-Path $backupDir 'state.json') -Encoding UTF8

  $stream.Seek($offset, 'Begin') | Out-Null
  $stream.Write($afterBytes, 0, $size)
  $stream.Flush($true)

  $verify = New-Object byte[] $size
  $stream.Seek($offset, 'Begin') | Out-Null
  $read = 0
  while ($read -lt $size) { $read += $stream.Read($verify, $read, $size - $read) }
  $now = -join ($sha.ComputeHash($verify) | ForEach-Object { $_.ToString('x2') })
  if ($now -ne $afterSha) { throw '写入后校验失败，请用“复原机腹模型”恢复。' }
  Write-Output '机腹模型安装完成。'
  Write-Output ('备份：' + $backupDir)
  Write-Output '现在可以正常启动游戏，J-16 的机腹 16+2 / 18 发预设才会真正出现在机腹位置。'
} finally {
  $fs.Dispose()
}
