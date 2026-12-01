param([string]$GameRoot = '')
# PL-15 / J-16 机腹双联模型：复原（撤销模型改动）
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

if (Get-Process aces -ErrorAction SilentlyContinue) { throw '游戏仍在运行：请完全退出游戏（aces.exe）后再复原。' }
$air = Join-Path $GameRoot 'client\content\base\res\aircrafts\air.grp'
if (-not (Test-Path -LiteralPath $air)) { throw ('找不到 air.grp：' + $air) }
$beforePath = Join-Path $tool 'before.bin'
if (-not (Test-Path -LiteralPath $beforePath)) { throw ('工具文件缺失：' + $beforePath) }
$beforeBytes = [IO.File]::ReadAllBytes($beforePath)
if ($beforeBytes.Length -ne $size) { throw 'before.bin 长度不正确，工具包可能损坏。' }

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
  if ($current -eq $beforeSha) { Write-Output '机腹模型本来就是原版状态，无需复原。'; exit 0 }
  if ($current -ne $afterSha) {
    throw ("air.grp 片段哈希既不是原版也不是本工具的修改版：" + $current + "。已拒绝写入，请人工确认。")
  }
  $stream.Seek($offset, 'Begin') | Out-Null
  $stream.Write($beforeBytes, 0, $size)
  $stream.Flush($true)
  $verify = New-Object byte[] $size
  $stream.Seek($offset, 'Begin') | Out-Null
  $read = 0
  while ($read -lt $size) { $read += $stream.Read($verify, $read, $size - $read) }
  $now = -join ($sha.ComputeHash($verify) | ForEach-Object { $_.ToString('x2') })
  if ($now -ne $beforeSha) { throw '复原后校验失败，请从 work\backups\j16-belly-model 手动恢复。' }
  Write-Output '机腹模型已复原为原版。'
  Write-Output '注意：复原后机腹 16+2 / 18 发预设仍可选，但双联架会回到翼下位置，建议改用 10 / 14 / 16 发。'
} finally {
  $fs.Dispose()
}
