# WOP 脚本与 AI 模组管理器（WinForms GUI）
# 依赖：Windows PowerShell 5.1（-STA）、游戏自带 runtime\python\python.exe、同目录 scriptmod.py
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
[Windows.Forms.Application]::EnableVisualStyles()
[Windows.Forms.Application]::SetUnhandledExceptionMode([Windows.Forms.UnhandledExceptionMode]::CatchException)

$script:selfPath = $MyInvocation.MyCommand.Path
$script:loaderDir = Split-Path -Parent $script:selfPath
$script:scriptPy = Join-Path $script:loaderDir 'scriptmod.py'
$script:configPath = Join-Path $script:loaderDir 'scriptmod.config.json'
$script:projectsDir = Join-Path $script:loaderDir 'projects'
$script:python = $null
$script:root = $null
$script:busy = $false
$script:lastInventory = $null
$script:actionButtons = New-Object System.Collections.Generic.List[Windows.Forms.Button]

$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = New-Object Security.Principal.WindowsPrincipal($identity)
$script:isAdmin = $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)

function Get-PropValue([object]$obj, [string]$name, $defaultValue = $null) {
    if ($null -eq $obj) { return $defaultValue }
    $prop = $obj.PSObject.Properties[$name]
    if ($null -eq $prop) { return $defaultValue }
    return $prop.Value
}

function Write-Log([string]$text) {
    $line = '[{0}] {1}' -f (Get-Date -Format 'HH:mm:ss'), $text
    $log.AppendText($line + [Environment]::NewLine)
    $log.SelectionStart = $log.TextLength
    $log.ScrollToCaret()
}

$script:threadException = [System.Threading.ThreadExceptionEventHandler]{
    param($sender, $eventArgs)
    $message = $eventArgs.Exception.Message
    if (-not $message) { $message = '未知界面异常' }
    Write-Log ('[异常] ' + $message)
    [Windows.Forms.MessageBox]::Show($message, 'WOP 脚本模组管理器错误', 'OK', 'Error') | Out-Null
}
[Windows.Forms.Application]::add_ThreadException($script:threadException)

function Quote-Arg([string]$value) {
    if ($value -match '[\s"]') {
        $escaped = $value -replace '(\\*)"', '$1$1\"'
        $escaped = $escaped -replace '(\\+)$', '$1$1'
        return '"' + $escaped + '"'
    }
    return $value
}

function Invoke-ScriptMod([string[]]$smArgs, [string]$StatusText = '') {
    if (-not $script:python -or -not $script:root) {
        throw '请先选择有效的 WarThunderOffline 游戏根目录。'
    }
    if (-not (Test-Path -LiteralPath $script:scriptPy)) {
        throw ("未找到核心管理器脚本：" + $script:scriptPy)
    }

    $all = @('-B', '-X', 'utf8', $script:scriptPy, '--root', $script:root) + $smArgs
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $script:python
    $psi.Arguments = ($all | ForEach-Object { Quote-Arg $_ }) -join ' '
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.StandardOutputEncoding = [Text.UTF8Encoding]::new($false)
    $psi.StandardErrorEncoding = [Text.UTF8Encoding]::new($false)
    $psi.EnvironmentVariables['PYTHONUTF8'] = '1'
    $psi.EnvironmentVariables['SCRIPTMOD_PROGRESS'] = '1'
    $psi.WorkingDirectory = $script:loaderDir

    $process = New-Object System.Diagnostics.Process
    $process.StartInfo = $psi
    [void]$process.Start()

    $outTask = $process.StandardOutput.ReadToEndAsync()
    $errLineTask = $process.StandardError.ReadLineAsync()
    $errLines = New-Object System.Collections.Generic.List[string]
    $sw = [Diagnostics.Stopwatch]::StartNew()
    $lastStatusUpdateMs = -1000L

    while ((-not $process.HasExited) -or (-not $errLineTask.IsCompleted)) {
        while ($errLineTask.IsCompleted) {
            $line = $errLineTask.GetAwaiter().GetResult()
            if ($null -eq $line) {
                break
            }
            if ($line.StartsWith('[progress] ')) {
                Write-Log ('  -> ' + $line.Substring(11))
            } else {
                [void]$errLines.Add($line)
            }
            $errLineTask = $process.StandardError.ReadLineAsync()
        }
        if ($StatusText -and (($sw.ElapsedMilliseconds - $lastStatusUpdateMs) -ge 250)) {
            $lastStatusUpdateMs = $sw.ElapsedMilliseconds
            $statusLabel.Text = ('正在执行：{0}（已耗时 {1}，窗口保持可响应，请勿强关）' -f $StatusText, $sw.Elapsed.ToString('mm\:ss'))
            $statusLabel.ForeColor = [Drawing.Color]::DarkBlue
        }
        [Windows.Forms.Application]::DoEvents()
        if ($process.HasExited -and $errLineTask.IsCompleted -and ($null -eq $errLineTask.GetAwaiter().GetResult())) {
            break
        }
        Start-Sleep -Milliseconds 40
    }

    $process.WaitForExit()
    while ($errLineTask.IsCompleted) {
        $tailLine = $errLineTask.GetAwaiter().GetResult()
        if ($null -eq $tailLine) { break }
        if ($tailLine.StartsWith('[progress] ')) {
            Write-Log ('  -> ' + $tailLine.Substring(11))
        } else {
            [void]$errLines.Add($tailLine)
        }
        $errLineTask = $process.StandardError.ReadLineAsync()
    }
    $stdout = $outTask.GetAwaiter().GetResult()
    $stderr = ($errLines -join "`n")

    if ($process.ExitCode -ne 0) {
        $errMsg = $null
        if ($stderr -and $stderr.Trim()) {
            try {
                $errObj = $stderr.Trim() | ConvertFrom-Json
                $parsedErr = Get-PropValue $errObj 'error' $null
                if ($parsedErr) { $errMsg = [string]$parsedErr }
            } catch {
                $errMsg = $stderr.Trim()
            }
        }
        if (-not $errMsg) {
            if ($stdout -and $stdout.Trim()) {
                $errMsg = $stdout.Trim()
            } else {
                $errMsg = "scriptmod.py 执行失败（exit=$($process.ExitCode)）"
            }
        }
        throw $errMsg
    }

    $trimmed = if ($stdout) { $stdout.Trim() } else { '' }
    if (-not $trimmed) {
        throw 'scriptmod.py 未返回 JSON 输出。'
    }
    return ($trimmed | ConvertFrom-Json)
}

function Test-GameRoot([string]$candidate) {
    if (-not $candidate) { return $false }
    return (Test-Path -LiteralPath (Join-Path $candidate 'data\client-build.json')) -and
           (Test-Path -LiteralPath (Join-Path $candidate 'runtime\python\python.exe')) -and
           (Test-Path -LiteralPath (Join-Path $candidate 'client\game.vromfs.bin'))
}

function Find-Root {
    $candidates = New-Object System.Collections.Generic.List[string]
    if (Test-Path -LiteralPath $script:configPath) {
        try {
            $cfg = [IO.File]::ReadAllText($script:configPath, [Text.UTF8Encoding]::new($false)) | ConvertFrom-Json
            $savedRoot = Get-PropValue $cfg 'root' $null
            if ($savedRoot) { [void]$candidates.Add([string]$savedRoot) }
        } catch { }
    }
    if ($env:WOP_GAME_ROOT) {
        [void]$candidates.Add([string]$env:WOP_GAME_ROOT)
    }
    $parentDir = Split-Path -Parent $script:loaderDir
    if ($parentDir) {
        [void]$candidates.Add((Join-Path $parentDir 'WarThunderOffline'))
    }
    [void]$candidates.Add('D:\WarThunderOffline\WarThunderOffline')

    foreach ($candidate in $candidates) {
        if (Test-GameRoot $candidate) {
            return [IO.Path]::GetFullPath($candidate)
        }
    }
    return $null
}

function Save-Root([string]$path) {
    $json = @{ root = $path } | ConvertTo-Json -Compress
    [IO.File]::WriteAllText($script:configPath, $json + [Environment]::NewLine, [Text.UTF8Encoding]::new($false))
}

function Set-Root([string]$path) {
    $full = [IO.Path]::GetFullPath($path)
    if (-not (Test-GameRoot $full)) {
        throw '该目录缺少 data\client-build.json、client\game.vromfs.bin 或 runtime\python\python.exe，不是有效的 WarThunderOffline 根目录。'
    }
    $script:root = $full
    $script:python = Join-Path $full 'runtime\python\python.exe'
    $rootBox.Text = $full
    Save-Root $full
}

function Set-UiBusy([bool]$isBusy) {
    $script:busy = $isBusy
    $form.Cursor = if ($isBusy) { [Windows.Forms.Cursors]::WaitCursor } else { [Windows.Forms.Cursors]::Default }
    $browse.Enabled = -not $isBusy
    $elevateBtn.Enabled = (-not $isBusy) -and (-not $script:isAdmin)
    foreach ($btn in $script:actionButtons) {
        $btn.Enabled = -not $isBusy
    }
}

function Get-SelectedMods {
    if ($list.SelectedItems.Count -eq 0) {
        throw '请先在列表中选择至少一个模组。'
    }
    $selected = New-Object System.Collections.Generic.List[object]
    foreach ($item in $list.SelectedItems) {
        [void]$selected.Add($item.Tag)
    }
    return $selected.ToArray()
}

function Get-SelectedMod {
    $mods = @(Get-SelectedMods)
    if ($mods.Count -gt 1) {
        throw '此操作一次只能选择一个模组。'
    }
    return $mods[0]
}

function Confirm-MutateReady([string]$actionName) {
    if ($script:lastInventory -and [bool](Get-PropValue $script:lastInventory 'running' $false)) {
        [Windows.Forms.MessageBox]::Show(
            "检测到游戏客户端 (aces.exe) 正在运行。`r`n请先完全关闭游戏再执行「$actionName」。",
            '客户端运行中',
            'OK',
            'Warning'
        ) | Out-Null
        return $false
    }
    if (-not $script:isAdmin) {
        $msg = "当前未以管理员身份运行。`r`n" +
               "执行「$actionName」需要写入 client\aces.vromfs.bin（通常受管理员 ACL 保护）并可能触发 v1.6 重建。`r`n`r`n" +
               "建议点击右上角「以管理员重启」。是否仍要尝试继续？"
        $ans = [Windows.Forms.MessageBox]::Show($msg, '权限提醒', 'YesNo', 'Warning')
        return ($ans -eq 'Yes')
    }
    return $true
}

function Refresh-List {
    if ($script:busy) { return }
    $selectedIds = @($list.SelectedItems | ForEach-Object { [string]$_.Tag.id })
    try {
        Set-UiBusy $true
        [Windows.Forms.Application]::DoEvents()
        $inv = Invoke-ScriptMod @('inventory') '读取模组状态'
        $script:lastInventory = $inv

        $mods = @($inv.mods)
        $list.BeginUpdate()
        $list.Items.Clear()
        foreach ($m in $mods) {
            $statusText = [string](Get-PropValue $m 'statusText' '未知')
            $row = New-Object Windows.Forms.ListViewItem($statusText)
            [void]$row.SubItems.Add([string]$m.id)
            [void]$row.SubItems.Add([string]$m.name)
            $verDisplay = [string]$m.version
            if ([bool](Get-PropValue $m 'hasLocalUpdate' $false)) {
                $verDisplay = ('{0} -> {1}' -f $m.installedVersion, $m.localVersion)
            }
            [void]$row.SubItems.Add($verDisplay)
            $compatText = [string](Get-PropValue $m 'clientVersion' '')
            if (-not [bool](Get-PropValue $m 'versionCompatible' $true)) {
                $compatText = $compatText + ' (不匹配)'
            }
            [void]$row.SubItems.Add($compatText)
            [void]$row.SubItems.Add([string](Get-PropValue $m 'priority' 100))

            $cfgText = if (-not [bool](Get-PropValue $m 'hasRuntimeConfig' $false)) {
                '无'
            } elseif ([bool](Get-PropValue $m 'runtimeConfigExists' $false)) {
                '可编辑'
            } else {
                '默认预览'
            }
            [void]$row.SubItems.Add($cfgText)

            $srcText = if ($m.localSourcePath) {
                [string]$m.localSourcePath
            } elseif ($m.installedPath) {
                [string]$m.installedPath
            } else {
                ''
            }
            [void]$row.SubItems.Add($srcText)
            $row.Tag = $m

            if (-not [bool](Get-PropValue $m 'versionCompatible' $true)) {
                $row.ForeColor = [Drawing.Color]::Firebrick
            } elseif ([bool](Get-PropValue $m 'enabled' $false)) {
                $row.ForeColor = [Drawing.Color]::DarkGreen
            } elseif ([bool](Get-PropValue $m 'installed' $false)) {
                $row.ForeColor = [Drawing.Color]::DarkBlue
            } else {
                $row.ForeColor = [Drawing.Color]::DimGray
            }

            [void]$list.Items.Add($row)
            if ($selectedIds -contains [string]$m.id) {
                $row.Selected = $true
            }
        }
        $list.EndUpdate()

        $runningText = if ([bool]$inv.running) { '运行中（请先关闭游戏再修改）' } else { '未运行' }
        $baseText = if ([bool]$inv.baselineInitialized) { '已初始化' } else { '未初始化（首次启用将自动创建）' }
        $statusLabel.Text = ('客户端版本：{0}    游戏进程：{1}    基线快照：{2}    已启用：{3} / 已安装：{4} / 总条目：{5}' -f
            $inv.clientVersion, $runningText, $baseText, $inv.enabledCount, $inv.installedCount, $mods.Count)
        $statusLabel.ForeColor = if ([bool]$inv.running) { [Drawing.Color]::Firebrick } else { [Drawing.Color]::FromArgb(40, 60, 80) }

        foreach ($warn in @($inv.discoveryWarnings)) {
            if ($warn) { Write-Log ('[扫描警告] ' + [string]$warn) }
        }
        Write-Log ('已刷新列表：版本={0}，基线={1}，已启用={2}' -f $inv.clientVersion, $baseText, $inv.enabledCount)
    } catch {
        Write-Log ('刷新失败：' + $_.Exception.Message)
        [Windows.Forms.MessageBox]::Show($_.Exception.Message, '刷新失败', 'OK', 'Warning') | Out-Null
    } finally {
        Set-UiBusy $false
    }
}

function Run-Action([string]$label, [scriptblock]$action, [switch]$SkipRefresh) {
    if ($script:busy) { return }
    try {
        Set-UiBusy $true
        $form.Refresh()
        Write-Log ('开始：' + $label)
        [Windows.Forms.Application]::DoEvents()
        & $action
        Write-Log ('完成：' + $label)
        Set-UiBusy $false
        if (-not $SkipRefresh) {
            Refresh-List
        }
    } catch {
        Write-Log ('失败：' + $_.Exception.Message)
        [Windows.Forms.MessageBox]::Show($_.Exception.Message, $label + ' 失败', 'OK', 'Error') | Out-Null
    } finally {
        Set-UiBusy $false
    }
}

function Show-ConfigEditor([object]$mod) {
    if (-not [bool](Get-PropValue $mod 'hasRuntimeConfig' $false)) {
        [Windows.Forms.MessageBox]::Show('所选模组未声明 runtimeConfig 热配置文件。', '提示', 'OK', 'Information') | Out-Null
        return
    }
    $rcExists = [bool](Get-PropValue $mod 'runtimeConfigExists' $false)
    $rcPath = [string](Get-PropValue $mod 'runtimeConfigPath' '')
    $defPath = [string](Get-PropValue $mod 'defaultConfigPath' '')

    $canEdit = $rcExists -and $rcPath -and (Test-Path -LiteralPath $rcPath)
    $targetFile = if ($canEdit) { $rcPath } else { $defPath }
    if (-not $targetFile -or -not (Test-Path -LiteralPath $targetFile)) {
        [Windows.Forms.MessageBox]::Show('找不到热配置文件与默认配置模板。', '无法打开配置', 'OK', 'Warning') | Out-Null
        return
    }

    $rawText = [IO.File]::ReadAllText($targetFile, [Text.UTF8Encoding]::new($false))

    $dlg = New-Object Windows.Forms.Form
    $dlg.Text = ('热配置编辑器 - {0} ({1})' -f $mod.name, $mod.id)
    $dlg.ClientSize = New-Object Drawing.Size(760, 540)
    $dlg.MinimumSize = New-Object Drawing.Size(580, 400)
    $dlg.StartPosition = 'CenterParent'
    $dlg.Font = New-Object Drawing.Font('Microsoft YaHei UI', 9)

    $banner = New-Object Windows.Forms.Label
    $banner.Dock = 'Top'
    $banner.Height = 40
    $banner.Padding = New-Object Windows.Forms.Padding(10, 10, 10, 4)
    if ($canEdit) {
        $banner.Text = '实时热配置（保存前自动校验 JSON 语法）：' + $targetFile
        $banner.ForeColor = [Drawing.Color]::DarkGreen
    } else {
        $banner.Text = '只读预览（模组尚未启用；启用后将在 work\mod-runtime\script-mods\ 生成可编辑文件）：' + $targetFile
        $banner.ForeColor = [Drawing.Color]::DarkBlue
    }

    $editor = New-Object Windows.Forms.TextBox
    $editor.Dock = 'Fill'
    $editor.Multiline = $true
    $editor.ScrollBars = 'Both'
    $editor.WordWrap = $false
    $editor.AcceptsTab = $true
    $editor.AcceptsReturn = $true
    $editor.Font = New-Object Drawing.Font('Consolas', 10)
    $editor.ReadOnly = -not $canEdit
    $editor.BackColor = if ($canEdit) { [Drawing.Color]::White } else { [Drawing.Color]::WhiteSmoke }
    $editor.Text = $rawText

    $footer = New-Object Windows.Forms.FlowLayoutPanel
    $footer.Dock = 'Bottom'
    $footer.Height = 46
    $footer.FlowDirection = 'RightToLeft'
    $footer.Padding = New-Object Windows.Forms.Padding(8, 7, 8, 7)

    $btnClose = New-Object Windows.Forms.Button
    $btnClose.Text = '关闭'
    $btnClose.Width = 88
    $btnClose.Height = 30
    $btnClose.Add_Click({ $dlg.Close() })
    [void]$footer.Controls.Add($btnClose)

    $btnNotepad = New-Object Windows.Forms.Button
    $btnNotepad.Text = '记事本打开'
    $btnNotepad.Width = 104
    $btnNotepad.Height = 30
    $btnNotepad.Add_Click({ Start-Process notepad.exe $targetFile })
    [void]$footer.Controls.Add($btnNotepad)

    if ($canEdit) {
        if ($defPath -and (Test-Path -LiteralPath $defPath)) {
            $btnDefault = New-Object Windows.Forms.Button
            $btnDefault.Text = '恢复默认模板'
            $btnDefault.Width = 116
            $btnDefault.Height = 30
            $btnDefault.Add_Click({
                if ([Windows.Forms.MessageBox]::Show('确定将编辑器内容恢复为 defaults.json 默认模板？（仍需点击「保存」才会写入磁盘）', '恢复默认', 'YesNo', 'Question') -eq 'Yes') {
                    $editor.Text = [IO.File]::ReadAllText($defPath, [Text.UTF8Encoding]::new($false))
                }
            })
            [void]$footer.Controls.Add($btnDefault)
        }

        $btnSave = New-Object Windows.Forms.Button
        $btnSave.Text = '保存并校验 JSON'
        $btnSave.Width = 136
        $btnSave.Height = 30
        $btnSave.Add_Click({
            try {
                $null = $editor.Text | ConvertFrom-Json
            } catch {
                [Windows.Forms.MessageBox]::Show(('JSON 语法无效，未写入文件：`r`n' + $_.Exception.Message), 'JSON 校验失败', 'OK', 'Error') | Out-Null
                return
            }
            [IO.File]::WriteAllText($targetFile, $editor.Text, [Text.UTF8Encoding]::new($false))
            Write-Log ('已保存热配置：' + $targetFile)
            [Windows.Forms.MessageBox]::Show('JSON 校验通过并已保存！', '保存成功', 'OK', 'Information') | Out-Null
        })
        [void]$footer.Controls.Add($btnSave)
    }

    $dlg.Controls.Add($editor)
    $dlg.Controls.Add($footer)
    $dlg.Controls.Add($banner)
    [void]$dlg.ShowDialog($form)
}

function Invoke-CompatReport([string]$sourcePath, [string]$displayLabel) {
    $res = Invoke-ScriptMod @('check-compat', $sourcePath) ("跨版本体检：$displayLabel")
    $adds = @($res.addFiles)
    $patches = @($res.textPatches)
    $blks = @($res.blkAppendBlocks)
    $addOkCount = @($adds | Where-Object { $_.ok }).Count
    $patchOkCount = @($patches | Where-Object { $_.ok }).Count
    $blkOkCount = @($blks | Where-Object { $_.ok }).Count

    Write-Log ('体检结果 [{0}]：compatible={1}，versionMatch={2}，addFiles={3}/{4}，textPatches={5}/{6}，blkAppendBlocks={7}/{8}' -f
        $displayLabel, $res.compatible, $res.versionCompatible,
        $addOkCount, $adds.Count, $patchOkCount, $patches.Count, $blkOkCount, $blks.Count)

    $fallbackNotes = New-Object System.Collections.Generic.List[string]
    foreach ($p in $patches) {
        $statusVal = [string](Get-PropValue $p 'status' '')
        if (-not [bool]$p.ok) {
            $errText = [string](Get-PropValue $p 'error' $statusVal)
            Write-Log ('  [补丁失败] {0}:{1} -> {2}' -f $p.archive, $p.target, $errText)
        } elseif ($statusVal -eq 'skipped_optional') {
            [void]$fallbackNotes.Add(('可选补丁跳过：{0}:{1}' -f $p.archive, $p.target))
        } elseif ($null -ne (Get-PropValue $p 'matchedAnchorIndex' $null)) {
            $idx = [int]$p.matchedAnchorIndex
            if ($idx -gt 0) {
                [void]$fallbackNotes.Add(('锚点回退 #{0}：{1}:{2}' -f $idx, $p.archive, $p.target))
            }
        }
    }
    foreach ($a in $adds) {
        if (-not [bool]$a.ok) {
            Write-Log ('  [新增文件已存在于基线] {0}:{1}' -f $a.archive, $a.target)
        }
    }
    foreach ($b in $blks) {
        if (-not [bool]$b.ok) {
            Write-Log ('  [BLK 块冲突/错误] {0}:{1} -> {2}' -f $b.archive, $b.target, (Get-PropValue $b 'error' (($b.conflicts) -join ',')))
        }
    }

    $verTag = if ([bool]$res.versionCompatible) { '通过' } else { '不匹配' }
    $summary = "模组：$($res.id) ($displayLabel)`r`n" +
               "总体结论：" + $(if ([bool]$res.compatible) { '兼容通过（可安全安装/叠加）' } else { '存在不兼容项（请查看底部日志详情）' }) + "`r`n" +
               "版本校验：$($res.modClientVersion) vs 当前 $($res.actualClientVersion) -> $verTag`r`n" +
               "addFiles：$addOkCount / $($adds.Count) 无冲突`r`n" +
               "textPatches：$patchOkCount / $($patches.Count) 命中`r`n" +
               "blkAppendBlocks：$blkOkCount / $($blks.Count) 无冲突"
    if ($fallbackNotes.Count -gt 0) {
        $summary += "`r`n备注：" + ($fallbackNotes -join '; ')
    }
    $icon = if ([bool]$res.compatible) { 'Information' } else { 'Warning' }
    [Windows.Forms.MessageBox]::Show($summary, '跨版本只读体检结果', 'OK', $icon) | Out-Null
}

function Invoke-InstallSource([string]$sourcePath, [string]$label) {
    if (-not (Confirm-MutateReady '安装模组')) { return }
    $ans = [Windows.Forms.MessageBox]::Show("已选择：$sourcePath`r`n`r`n安装后是否立即启用？", $label, 'YesNoCancel', 'Question')
    if ($ans -eq 'Cancel') { return }
    if ($ans -eq 'Yes') {
        $res = Invoke-ScriptMod @('install', $sourcePath, '--enable') '安装并启用模组'
        Write-Log ('已安装并启用：{0} {1}；已启用集合=[{2}]' -f $res.installed.id, $res.installed.version, ($res.applied.enabled -join ', '))
    } else {
        $res = Invoke-ScriptMod @('install', $sourcePath) '安装模组'
        Write-Log ('已安装（未启用）：{0} {1}' -f $res.installed.id, $res.installed.version)
    }
}

function Invoke-ButtonSpec($sender) {
    $spec = $sender.Tag
    if ($null -eq $spec) { return }
    if ([string]$spec[0] -eq '刷新列表') {
        Refresh-List
        return
    }
    $skipRefresh = ($spec.Count -ge 3 -and [bool]$spec[2])
    Run-Action ([string]$spec[0]) $spec[1] -SkipRefresh:$skipRefresh
}

# ---------------------------------------------------------------------------
# Form layout
# ---------------------------------------------------------------------------
$form = New-Object Windows.Forms.Form
$form.Text = 'WOP 可逆脚本与 AI 模组管理器 (wop-script-mod-loader)'
$form.ClientSize = New-Object Drawing.Size(1120, 720)
$form.MinimumSize = New-Object Drawing.Size(920, 580)
$form.StartPosition = 'CenterScreen'
$form.Font = New-Object Drawing.Font('Microsoft YaHei UI', 9)

$top = New-Object Windows.Forms.Panel
$top.Dock = 'Top'
$top.Height = 104

$rootLabel = New-Object Windows.Forms.Label
$rootLabel.Text = '游戏目录'
$rootLabel.Left = 12; $rootLabel.Top = 15; $rootLabel.Width = 70

$rootBox = New-Object Windows.Forms.TextBox
$rootBox.Left = 86; $rootBox.Top = 11; $rootBox.Width = 790
$rootBox.Anchor = 'Left,Top,Right'
$rootBox.ReadOnly = $true

$browse = New-Object Windows.Forms.Button
$browse.Text = '浏览…'; $browse.Left = 886; $browse.Top = 9; $browse.Width = 84
$browse.Anchor = 'Top,Right'

$elevateBtn = New-Object Windows.Forms.Button
$elevateBtn.Text = '以管理员重启'; $elevateBtn.Left = 978; $elevateBtn.Top = 9; $elevateBtn.Width = 126
$elevateBtn.Anchor = 'Top,Right'
$elevateBtn.Enabled = -not $script:isAdmin
$elevateBtn.Add_Click({
    Start-Process powershell.exe -Verb RunAs -ArgumentList @('-NoProfile', '-STA', '-ExecutionPolicy', 'Bypass', '-File', $script:selfPath)
    $form.Close()
})

$statusLabel = New-Object Windows.Forms.Label
$statusLabel.Left = 86; $statusLabel.Top = 44; $statusLabel.Width = 1018; $statusLabel.Height = 22
$statusLabel.Anchor = 'Left,Top,Right'
$statusLabel.ForeColor = [Drawing.Color]::DimGray
$statusLabel.Text = '等待加载游戏目录状态…'

$adminLabel = New-Object Windows.Forms.Label
$adminLabel.Left = 86; $adminLabel.Top = 68; $adminLabel.Width = 1018; $adminLabel.Height = 22
$adminLabel.Anchor = 'Left,Top,Right'
if ($script:isAdmin) {
    $adminLabel.Text = '当前权限：管理员（可按住 Ctrl 多选空战与海战模组，点「启用所选」一次合体叠加，仅触发一次 v1.6 重建）'
    $adminLabel.ForeColor = [Drawing.Color]::DarkGreen
} else {
    $adminLabel.Text = '当前权限：标准用户（建议点右上角「以管理员重启」后再启停；标准权限适合只读体检与配置预览）'
    $adminLabel.ForeColor = [Drawing.Color]::DarkRed
}

$top.Controls.AddRange(@($rootLabel, $rootBox, $browse, $elevateBtn, $statusLabel, $adminLabel))

$actions = New-Object Windows.Forms.Panel
$actions.Dock = 'Top'
$actions.Height = 88
$row1 = New-Object Windows.Forms.FlowLayoutPanel
$row1.Left = 8; $row1.Top = 4; $row1.Width = 1100; $row1.Height = 38
$row1.Anchor = 'Left,Top,Right'
$row2 = New-Object Windows.Forms.FlowLayoutPanel
$row2.Left = 8; $row2.Top = 44; $row2.Width = 1100; $row2.Height = 38
$row2.Anchor = 'Left,Top,Right'

$buttonSpecs = @(
    @('刷新列表', { Refresh-List }, $true),
    @('启用所选', {
        $mods = @(Get-SelectedMods)
        if (-not (Confirm-MutateReady '启用模组')) { return }
        $idsToEnable = New-Object System.Collections.Generic.List[string]
        $anyInstalledOrUpdated = $false
        $anyNewlyEnabled = $false

        foreach ($mod in $mods) {
            if (-not [bool](Get-PropValue $mod 'versionCompatible' $true)) {
                $warnAns = [Windows.Forms.MessageBox]::Show(
                    "模组 $($mod.id) 声明兼容 $($mod.clientVersion)，与当前客户端不匹配，是否仍要继续？",
                    '版本兼容性警告', 'YesNo', 'Warning'
                )
                if ($warnAns -ne 'Yes') { return }
            }
            if (-not [bool]$mod.installed) {
                $src = [string](Get-PropValue $mod 'localSourcePath' '')
                if (-not $src) { throw "找不到 $($mod.id) 的本地项目源目录。" }
                Write-Log ('安装本地包：' + $mod.id)
                $instRes = Invoke-ScriptMod @('install', $src) ("安装 $($mod.id)")
                Write-Log ('  已安装 {0} {1}' -f $instRes.installed.id, $instRes.installed.version)
                $anyInstalledOrUpdated = $true
            } elseif ([bool](Get-PropValue $mod 'hasLocalUpdate' $false) -and $mod.localSourcePath) {
                $updAns = [Windows.Forms.MessageBox]::Show(
                    "检测到本地项目 $($mod.id) 版本 ($($mod.localVersion)) 与已安装版本 ($($mod.installedVersion)) 不同。`r`n`r`n点击「是」同步更新后启用；点击「否」保持已安装版本；「取消」中止。",
                    '同步本地更新', 'YesNoCancel', 'Question'
                )
                if ($updAns -eq 'Cancel') { return }
                if ($updAns -eq 'Yes') {
                    $instRes = Invoke-ScriptMod @('install', [string]$mod.localSourcePath) ("更新 $($mod.id)")
                    Write-Log ('  已同步更新 {0} {1}' -f $instRes.installed.id, $instRes.installed.version)
                    $anyInstalledOrUpdated = $true
                }
            }
            if (-not [bool]$mod.enabled) { $anyNewlyEnabled = $true }
            [void]$idsToEnable.Add([string]$mod.id)
        }

        if ($anyInstalledOrUpdated -or $anyNewlyEnabled) {
            $enArgs = @('enable') + @($idsToEnable)
            $res = Invoke-ScriptMod $enArgs ('启用并叠加：' + ($idsToEnable -join ', '))
            Write-Log ('已完成启用与叠加：enabled=[{0}]' -f (@($res.enabled) -join ', '))
        } else {
            Write-Log ('所选模组 [{0}] 均已处于最新启用状态。' -f ($idsToEnable -join ', '))
        }
    }, $false),
    @('停用所选', {
        $mods = @(Get-SelectedMods)
        $enabledIds = @($mods | Where-Object { [bool]$_.installed -and [bool]$_.enabled } | ForEach-Object { [string]$_.id })
        if ($enabledIds.Count -eq 0) {
            [Windows.Forms.MessageBox]::Show('所选模组当前均未启用。', '提示', 'OK', 'Information') | Out-Null
            return
        }
        if (-not (Confirm-MutateReady '停用模组')) { return }
        $disArgs = @('disable') + $enabledIds
        $res = Invoke-ScriptMod $disArgs ('停用：' + ($enabledIds -join ', '))
        Write-Log ('已停用 [{0}]；剩余已启用=[{1}]' -f ($enabledIds -join ', '), (@($res.enabled) -join ', '))
    }, $false),
    @('安装 ZIP…', {
        $dialog = New-Object Windows.Forms.OpenFileDialog
        $dialog.Filter = '脚本模组 ZIP (*.zip)|*.zip|所有文件 (*.*)|*.*'
        if (Test-Path -LiteralPath $script:projectsDir) { $dialog.InitialDirectory = $script:projectsDir }
        if ($dialog.ShowDialog() -ne 'OK') { return }
        Invoke-InstallSource $dialog.FileName '安装脚本模组 ZIP'
    }, $false),
    @('安装目录…', {
        $dialog = New-Object Windows.Forms.FolderBrowserDialog
        $dialog.Description = '选择包含 script_mod.json 的模组目录'
        if (Test-Path -LiteralPath $script:projectsDir) { $dialog.SelectedPath = $script:projectsDir }
        if ($dialog.ShowDialog() -ne 'OK') { return }
        Invoke-InstallSource $dialog.SelectedPath '安装脚本模组目录'
    }, $false),
    @('卸载所选', {
        $mod = Get-SelectedMod
        if (-not [bool]$mod.installed) {
            [Windows.Forms.MessageBox]::Show('该条目是本地未安装项目，无需卸载。', '提示', 'OK', 'Information') | Out-Null
            return
        }
        if (-not (Confirm-MutateReady '卸载模组')) { return }
        $id = [string]$mod.id
        if ([bool]$mod.enabled) {
            $ans = [Windows.Forms.MessageBox]::Show("模组 $id 当前正在启用中，是否强制停用并卸载？", '确认卸载', 'YesNo', 'Warning')
            if ($ans -ne 'Yes') { return }
            $res = Invoke-ScriptMod @('remove', $id, '--force') ("卸载并停用：$id")
        } else {
            $ans = [Windows.Forms.MessageBox]::Show("确定卸载已安装模组 $id？", '确认卸载', 'YesNo', 'Warning')
            if ($ans -ne 'Yes') { return }
            $res = Invoke-ScriptMod @('remove', $id) ("卸载：$id")
        }
        Write-Log ('已卸载模组：' + [string]$res.removed)
    }, $false),
    @('跨版本体检', {
        $mod = Get-SelectedMod
        $src = [string](Get-PropValue $mod 'checkSourcePath' '')
        if (-not $src) {
            throw '所选模组没有可用的源码或已安装目录路径。'
        }
        Invoke-CompatReport $src ([string]$mod.id)
    }, $true),
    @('完整性校验', {
        $res = Invoke-ScriptMod @('verify') '完整性校验'
        $msg = "客户端版本：$($res.clientVersion)`r`n" +
               "基线快照一致：$($res.baselineOk)`r`n" +
               "当前已启用模组：" + $(if (@($res.enabled).Count -gt 0) { @($res.enabled) -join ', ' } else { '无（原版基线）' }) + "`r`n" +
               "gameSHA256：$($res.gameSHA256)`r`n" +
               "guiSHA256：$($res.guiSHA256)"
        if ([bool](Get-PropValue $res 'acesVerified' $false)) {
            Write-Log ('verify 通过：clientVersion={0}，baselineOk={1}' -f $res.clientVersion, $res.baselineOk)
            [Windows.Forms.MessageBox]::Show($msg, '完整性与免费声明校验通过', 'OK', 'Information') | Out-Null
        } else {
            $detail = [string](Get-PropValue $res 'acesWarning' '未能校验 client/aces.vromfs.bin')
            Write-Log ("部分校验完成。$detail")
            [Windows.Forms.MessageBox]::Show(($msg + [Environment]::NewLine + $detail), '部分校验完成', 'OK', 'Warning') | Out-Null
        }
    }, $true),
    @('编辑热配置', {
        $mod = Get-SelectedMod
        Show-ConfigEditor $mod
    }, $true),
    @('全量无损复原', {
        if (-not (Confirm-MutateReady '全量无损复原')) { return }
        $ans = [Windows.Forms.MessageBox]::Show(
            "确定停用全部脚本模组并将 game / gui / base-aces 无损复原回初始基线？`r`n（已安装模组包会保留在 work\script-mod-runtime\packages，随时可再启用）",
            '确认全量无损复原', 'YesNo', 'Warning'
        )
        if ($ans -ne 'Yes') { return }
        $res = Invoke-ScriptMod @('restore-all') '全量无损复原基线'
        Write-Log ('已全量复原：enabled=[{0}]' -f ($res.enabled -join ', '))
        [Windows.Forms.MessageBox]::Show('已停用全部脚本模组并无损复原基线。', '复原完成', 'OK', 'Information') | Out-Null
    }, $false),
    @('打开项目目录', {
        $dir = if (Test-Path -LiteralPath $script:projectsDir) { $script:projectsDir } else { $script:loaderDir }
        Start-Process explorer.exe $dir
    }, $true),
    @('打开热配置目录', {
        if (-not $script:root) { throw '请先选择游戏目录。' }
        $cfgDir = Join-Path $script:root 'work\mod-runtime\script-mods'
        if (Test-Path -LiteralPath $cfgDir) {
            Start-Process explorer.exe $cfgDir
        } else {
            [Windows.Forms.MessageBox]::Show('当前尚未生成热配置目录（启用带 runtimeConfig 的模组后会自动创建）。', '目录尚未创建', 'OK', 'Information') | Out-Null
        }
    }, $true)
)

$buttonIndex = 0
foreach ($spec in $buttonSpecs) {
    $button = New-Object Windows.Forms.Button
    $button.Text = $spec[0]
    $button.Width = if ($spec[0].Length -ge 6) { 120 } elseif ($spec[0].Length -eq 5) { 108 } else { 96 }
    $button.Height = 30
    $button.Margin = New-Object Windows.Forms.Padding(3)
    $button.Tag = $spec
    $button.Add_Click({ param($sender, $eventArgs) Invoke-ButtonSpec $sender })
    [void]$script:actionButtons.Add($button)
    if ($buttonIndex -lt 6) {
        [void]$row1.Controls.Add($button)
    } else {
        [void]$row2.Controls.Add($button)
    }
    $buttonIndex++
}
$actions.Controls.Add($row1)
$actions.Controls.Add($row2)

$list = New-Object Windows.Forms.ListView
$list.Dock = 'Top'
$list.Height = 270
$list.View = 'Details'
$list.FullRowSelect = $true
$list.GridLines = $true
$list.MultiSelect = $true
$list.HideSelection = $false
[void]$list.Columns.Add('状态', 115)
[void]$list.Columns.Add('ID', 165)
[void]$list.Columns.Add('名称', 230)
[void]$list.Columns.Add('版本', 115)
[void]$list.Columns.Add('兼容范围', 135)
[void]$list.Columns.Add('优先级', 60)
[void]$list.Columns.Add('热配置', 80)
[void]$list.Columns.Add('来源/路径', 280)

$list.Add_SelectedIndexChanged({
    if ($list.SelectedItems.Count -gt 0) {
        $m = $list.SelectedItems[0].Tag
        $desc = [string](Get-PropValue $m 'description' '')
        if ($desc) {
            Write-Log ('[简介] {0}：{1}' -f $m.id, $desc)
        }
    }
})

$log = New-Object Windows.Forms.TextBox
$log.Dock = 'Fill'
$log.Multiline = $true
$log.ReadOnly = $true
$log.ScrollBars = 'Vertical'
$log.Font = New-Object Drawing.Font('Consolas', 9)
$log.BackColor = [Drawing.Color]::White

$form.Controls.Add($log)
$form.Controls.Add($list)
$form.Controls.Add($actions)
$form.Controls.Add($top)

$browse.Add_Click({
    $dialog = New-Object Windows.Forms.FolderBrowserDialog
    $dialog.Description = '选择 WarThunderOffline 根目录（含 data、client、runtime）'
    if ($dialog.ShowDialog() -eq 'OK') {
        try {
            Set-Root $dialog.SelectedPath
            Refresh-List
        } catch {
            [Windows.Forms.MessageBox]::Show($_.Exception.Message, '目录无效', 'OK', 'Error') | Out-Null
        }
    }
})

$form.Add_Shown({
    $detected = Find-Root
    if ($detected) {
        try { Set-Root $detected } catch { }
    }
    if (-not $script:root) {
        Write-Log '未自动找到 WarThunderOffline 根目录，请点击「浏览…」。'
        [Windows.Forms.MessageBox]::Show('请选择 WarThunderOffline 游戏根目录。', '选择游戏目录', 'OK', 'Information') | Out-Null
        $browse.PerformClick()
    } else {
        Refresh-List
    }
})

$form.Add_FormClosing({
    param($sender, $eventArgs)
    if ($script:busy) {
        $eventArgs.Cancel = $true
        [Windows.Forms.MessageBox]::Show('后台正在执行模组重打包或原子提交，请等待当前步骤完成后再关闭窗口。', '操作进行中', 'OK', 'Warning') | Out-Null
    }
})

[void]$form.ShowDialog()
