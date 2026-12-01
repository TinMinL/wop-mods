$ErrorActionPreference = 'Stop'

$Tooling = 'D:\WarThunderOffline\WarThunderOffline\work\su47-original\tooling'
$Downloads = Join-Path $Tooling 'downloads'
New-Item -ItemType Directory -Force $Tooling, $Downloads | Out-Null

function Download-File($Url, $OutPath) {
    Write-Output "=== Downloading $(Split-Path $OutPath -Leaf) ==="
    & curl.exe -C - -L --fail --retry 5 --retry-delay 3 --connect-timeout 20 -sS -o $OutPath $Url
    if ($LASTEXITCODE -ne 0) {
        throw "curl failed ($LASTEXITCODE) for $Url"
    }
    $len = (Get-Item -LiteralPath $OutPath).Length
    Write-Output "OK: $OutPath ($len bytes)"
}

# 1. innoextract 1.9
$innoZip = Join-Path $Downloads 'innoextract-1.9-windows.zip'
Download-File 'https://constexpr.org/innoextract/files/innoextract-1.9-windows.zip' $innoZip

$innoDir = Join-Path $Tooling 'innoextract'
if (-not (Test-Path (Join-Path $innoDir 'innoextract.exe'))) {
    New-Item -ItemType Directory -Force $innoDir | Out-Null
    & tar.exe -xf $innoZip -C $innoDir
    if ($LASTEXITCODE -ne 0) { throw "Failed to unpack innoextract" }
}
Write-Output "innoextract ready: $(Test-Path (Join-Path $innoDir 'innoextract.exe'))"

# 2. Blender 4.5.16 LTS + SHA256
$blenderZip = Join-Path $Downloads 'blender-4.5.16-windows-x64.zip'
$blenderSha = Join-Path $Downloads 'blender-4.5.16.sha256'
Download-File 'https://download.blender.org/release/Blender4.5/blender-4.5.16.sha256' $blenderSha
Download-File 'https://download.blender.org/release/Blender4.5/blender-4.5.16-windows-x64.zip' $blenderZip

$expectedLine = (Get-Content -LiteralPath $blenderSha | Select-String 'blender-4.5.16-windows-x64.zip').Line
$actualHash = (Get-FileHash -LiteralPath $blenderZip -Algorithm SHA256).Hash.ToLower()
Write-Output "Blender expected: $expectedLine"
Write-Output "Blender actual  : $actualHash"
if ($expectedLine -notmatch [regex]::Escape($actualHash)) {
    throw "Blender SHA256 mismatch!"
}
Write-Output "Blender SHA256 OK"

$blenderDir = Join-Path $Tooling 'blender'
if (-not (Test-Path (Join-Path $blenderDir 'blender.exe'))) {
    $tmp = Join-Path $Tooling '_blender_extract'
    if (Test-Path $tmp) { Remove-Item -Recurse -Force $tmp }
    New-Item -ItemType Directory -Force $tmp | Out-Null
    & tar.exe -xf $blenderZip -C $tmp
    if ($LASTEXITCODE -ne 0) { throw "Failed to unpack Blender" }
    Move-Item -LiteralPath (Join-Path $tmp 'blender-4.5.16-windows-x64') -Destination $blenderDir -Force
    Remove-Item -Recurse -Force $tmp
}
& (Join-Path $blenderDir 'blender.exe') --version

# 3. War Thunder CDK (2026-09-17)
$cdkExe = Join-Path $Downloads 'WarThunderCDK_2026_09_17.exe'
Download-File 'https://cdk.warthunder.com/WarThunderCDK_E9D365C45212_2026_09_17__14_06.exe' $cdkExe

$cdkDir = Join-Path $Tooling 'cdk'
$daBuild = Join-Path $cdkDir 'app\dagor_cdk\windows-x86_64\daBuild-dev.exe'
if (-not (Test-Path $daBuild)) {
    New-Item -ItemType Directory -Force $cdkDir | Out-Null
    Write-Output "=== Unpacking War Thunder CDK with innoextract ==="
    & (Join-Path $innoDir 'innoextract.exe') --silent -d $cdkDir $cdkExe
    if ($LASTEXITCODE -ne 0) { throw "innoextract failed ($LASTEXITCODE)" }
}
Write-Output "daBuild ready: $(Test-Path $daBuild)"

# 4. Install & patch dag4blend from CDK into portable blender-scripts
$dagPkg = Get-ChildItem -LiteralPath (Join-Path $cdkDir 'app') -Filter '*dag4blend*.zip' -Recurse -ErrorAction SilentlyContinue | Select-Object -First 1
$dagSrcDir = Get-ChildItem -LiteralPath (Join-Path $cdkDir 'app') -Directory -Filter 'dag4blend' -Recurse -ErrorAction SilentlyContinue | Select-Object -First 1

$blenderConfig = Join-Path $Tooling 'blender-config'
$blenderScripts = Join-Path $Tooling 'blender-scripts'
$addonsDir = Join-Path $blenderScripts 'addons'
New-Item -ItemType Directory -Force $blenderConfig, $addonsDir | Out-Null

$targetAddon = Join-Path $addonsDir 'dag4blend'
if (-not (Test-Path (Join-Path $targetAddon '__init__.py'))) {
    if ($dagPkg) {
        Write-Output "Unpacking dag4blend zip: $($dagPkg.FullName)"
        $tmpDag = Join-Path $Tooling '_dag4blend_extract'
        if (Test-Path $tmpDag) { Remove-Item -Recurse -Force $tmpDag }
        New-Item -ItemType Directory -Force $tmpDag | Out-Null
        & tar.exe -xf $dagPkg.FullName -C $tmpDag
        $inner = Get-ChildItem -LiteralPath $tmpDag -Directory -Filter 'dag4blend' -Recurse | Where-Object { Test-Path (Join-Path $_.FullName '__init__.py') } | Select-Object -First 1
        if (-not $inner) { throw "Could not find dag4blend/__init__.py in zip" }
        Copy-Item -LiteralPath $inner.FullName -Destination $targetAddon -Recurse -Force
        Remove-Item -Recurse -Force $tmpDag
    } elseif ($dagSrcDir) {
        Write-Output "Copying dag4blend dir: $($dagSrcDir.FullName)"
        Copy-Item -LiteralPath $dagSrcDir.FullName -Destination $targetAddon -Recurse -Force
    } else {
        throw "Could not find dag4blend inside unpacked CDK"
    }
}

# Patch empty texture slot bug in dag4blend/dagormat/build_node_tree.py
$bnt = Join-Path $targetAddon 'dagormat\build_node_tree.py'
if (Test-Path $bnt) {
    $txt = Get-Content -LiteralPath $bnt -Raw -Encoding utf8
    $old = "    i = 10 if tex.endswith('10') else int(tex[-1])"
    $new = "    i = 10 if tex.endswith('10') else (int(tex[-1]) if tex and tex[-1].isdigit() else 0)"
    if ($txt.Contains($old)) {
        Set-Content -LiteralPath $bnt -Value ($txt.Replace($old, $new)) -Encoding utf8
        Write-Output "Patched build_node_tree.py empty-slot guard"
    } elseif ($txt.Contains($new)) {
        Write-Output "build_node_tree.py already patched"
    } else {
        Write-Output "WARNING: build_node_tree.py pattern not matched; inspect manually"
    }
}

Write-Output "=== ALL TOOLING SETUP COMPLETE ==="
