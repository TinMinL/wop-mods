param(
    [switch]$CopyToWorkspaceRoot = $true,
    [string]$PublishRoot = (Split-Path -Parent (Split-Path -Parent $PSScriptRoot))
)
$ErrorActionPreference = 'Stop'

$root = $PSScriptRoot
$objDir = Join-Path $root 'obj'
$distDir = Join-Path $root 'dist'
$engineDir = Join-Path $root 'engine'
$shellDir = Join-Path $root 'shell'

New-Item -ItemType Directory -Force -Path $objDir | Out-Null
New-Item -ItemType Directory -Force -Path $distDir | Out-Null

# 1. Package clean engine/*.py into obj/engine.zip (excluding __pycache__)
$stageDir = Join-Path $objDir 'engine-stage'
if (Test-Path $stageDir) { Remove-Item -Recurse -Force $stageDir }
New-Item -ItemType Directory -Force -Path $stageDir | Out-Null
Get-ChildItem -Path $engineDir -Filter '*.py' -File | ForEach-Object {
    Copy-Item -LiteralPath $_.FullName -Destination (Join-Path $stageDir $_.Name) -Force
}

$engineZip = Join-Path $objDir 'engine.zip'
if (Test-Path $engineZip) { Remove-Item -Force $engineZip }
Add-Type -AssemblyName System.IO.Compression.FileSystem
[System.IO.Compression.ZipFile]::CreateFromDirectory($stageDir, $engineZip, [System.IO.Compression.CompressionLevel]::Optimal, $false)

# 2. Locate .NET Framework 4.x csc.exe + WPF assemblies
$fxDir = 'C:\Windows\Microsoft.NET\Framework64\v4.0.30319'
$csc = Join-Path $fxDir 'csc.exe'
$wpfDir = Join-Path $fxDir 'WPF'
if (-not (Test-Path $csc)) { throw "未找到 csc.exe: $csc" }

$outExe = Join-Path $distDir 'WOPModWorkshop.exe'
if (Test-Path $outExe) { Remove-Item -Force $outExe }

$refs = @(
    'System.dll',
    'System.Core.dll',
    'System.Web.Extensions.dll',
    'System.IO.Compression.dll',
    'System.IO.Compression.FileSystem.dll',
    'System.Windows.Forms.dll',
    (Join-Path $wpfDir 'WindowsBase.dll'),
    (Join-Path $wpfDir 'PresentationCore.dll'),
    (Join-Path $wpfDir 'PresentationFramework.dll'),
    'System.Xaml.dll'
)

$cscArgs = @(
    '/nologo',
    '/target:winexe',
    '/optimize+',
    '/utf8output',
    ('/out:' + $outExe),
    ('/win32manifest:' + (Join-Path $shellDir 'app.manifest')),
    ('/resource:' + (Join-Path $shellDir 'MainWindow.xaml') + ',MainWindow.xaml'),
    ('/resource:' + $engineZip + ',engine.zip')
)
foreach ($r in $refs) { $cscArgs += ('/reference:' + $r) }
$cscArgs += (Join-Path $shellDir 'Program.cs')
$cscArgs += (Join-Path $shellDir 'ScriptSettingsWindow.cs')

& $csc @cscArgs
if ($LASTEXITCODE -ne 0) { throw "csc.exe 编译失败 (exit=$LASTEXITCODE)" }

if ($CopyToWorkspaceRoot) {
    $wsExe = Join-Path $PublishRoot 'WOPModWorkshop.exe'
    $id = [guid]::NewGuid().ToString('N')
    $stagedExe = Join-Path $objDir ("workshop-release-$id.tmp")
    $previousExe = Join-Path $objDir ("workshop-running-$id.previous")
    [IO.File]::Copy($outExe, $stagedExe)
    try {
        if ([IO.File]::Exists($wsExe)) {
            # An open WPF window can retain the previous executable image.
            # Replace its directory entry so the next launch loads this build.
            [IO.File]::Replace($stagedExe, $wsExe, $previousExe)
        } else {
            [IO.File]::Move($stagedExe, $wsExe)
        }
        if ((Get-FileHash -LiteralPath $outExe).Hash -ne (Get-FileHash -LiteralPath $wsExe).Hash) {
            throw "根目录工坊 EXE 与构建产物校验值不同"
        }
    } finally {
        if ([IO.File]::Exists($stagedExe)) { [IO.File]::Delete($stagedExe) }
        if ([IO.File]::Exists($previousExe)) {
            try { [IO.File]::Delete($previousExe) }
            catch [IO.IOException] { Write-Host "旧窗口仍使用上一版映像：$previousExe" }
            catch [UnauthorizedAccessException] { Write-Host "旧窗口仍使用上一版映像：$previousExe" }
        }
    }
    Write-Host "Published to workspace: $wsExe"
}

$info = Get-Item $outExe
Write-Host ("Built OK: {0} ({1:N1} KB)" -f $info.FullName, ($info.Length / 1KB))
