"""Build shareable internal-test release ZIP for su47_s37 v1.0.8 with install, test, and full rollback support."""
import hashlib
import shutil
import zipfile
from pathlib import Path

WOP_ROOT = Path(r"D:\WarThunderOffline\WarThunderOffline")
WORK_DIR = WOP_ROOT / "work/su47-soviet"
SRC_PKG = WORK_DIR / "mod-pkg"
STAGE_DIR = WORK_DIR / "release-stage-v1.0.8"
RELEASE_DIR = Path(r"D:\WarThunderOffline\release")
OUT_ZIP = RELEASE_DIR / "su47_s37_苏联原型机_内测版_v1.0.8.zip"
OUT_SHA = RELEASE_DIR / "su47_s37_苏联原型机_内测版_v1.0.8.sha256.txt"

README_TXT = """========================================================================
  Su-47 Berkut（S-37 苏联原型机 + 真金币皇牌空战 10x 无限制版 · v1.0.8）
  适用：WOP 0.9.5 / 游戏客户端 2.61.0.11 / WOP 模组管理器 v1.6
========================================================================

【使用范围声明】
- 本版本为**本地试飞 / 小圈子内测专用包**（含从自购解密版 AC7 su47 提取重制的
  4K 原厂炭黑底漆与 PBR 法线/金属/粗糙度贴图），**请勿公开发布或二传分发**。

【一、包内容与 v1.0.8 四大核心升级】
- 模组 ID   ：su47_s37（版本 1.0.8）
- 收录战机（共用 4K 涂装模型，位于 **苏联 -> 空军 -> VIII 级 -> 分房 13.7**）：
  1. `mod_su47_s37_berkut` —— **Su-47 Berkut (S-37 苏联原型机)**（继承 `su_30sm2`，`0` 银狮 / `0` 研发）
  2. `mod_su47_s37_berkut_ace` —— **Su-47 Berkut (金币·皇牌空战 10x 版)**（继承金币载具 `su_30mk2v_venezuela`，**金色载具卡底板 + 真金币收益倍率 + `10160` 金鹰**）
- v1.0.8 更新清单：
  1. **彻底修复 `Grom-1` 挂载“显示要购买”的小 Bug（`wpcost` 全槽对齐）**：
     - 查明战雷离线端 `weaponAvailable()` 强依赖母机 `wpcost` 已注册的预设与挂槽名；
     - 取消野生未注册名，直接将 **120 km 火箭动力 Grom-1（雷鸣-1）** 绑定到母机已注册的合法槽位：
       - 标准版预设 `su_30sm2_grom_2` -> 直接满挂 **3 发 Grom-1**（4/7/9 槽）；`su_30sm2_kh_59m` -> 挂 2 发 Grom-2；`su_30sm2_kh_58` -> 挂 2 发 R-27ET；
       - 金币版预设 `su_30mk2v_venezuela_kh_59m` -> 挂 4/9 槽 **共 20 发 Grom-1**（10×2）；`su_30mk2v_venezuela_kh_31a` -> 挂 **40 发 Kh-38MT**（10×4）；
       - 全系预设与自定义挂载 100% 通过 `wpcost` 一致性检验，直接点击选用/保存不再弹购买！
  2. **皇牌空战版真正变成“金色底板金币机”**：
     - `base` 切换为真金币机 `su_30mk2v_venezuela`（`costGold=10160`、`rewardMulHistorical=6.43`、`expMul=2.62`、`trainCost=10000`、全改装满配），研发树展示**金色底板 + 金币属性**，且保留全空空/空地导弹 **10 倍弹量（`bullets:i=10`，24 处挂弹 ×10 = 240 发总量池）** 与高推重强化起落架 FM。
  3. **全导弹离轴无限制（`±180°` 全向引导头锁定与离轴发射）**：
     - 全系 9 款自研修改导弹（`su47_r77_1` / `su47_r73` / `su47_r27er` / `su47_r27et` / `su47_kh38mt` / `su47_kh38ml` / `su47_kh29l` / `su47_kh29te` / `su47_grom_1`）解锁 `lockAngleMax=180°`、`angleMax=180°`、`launchAngleMax=(180,180)`，雷达弹 `angleHalfSens=90°`、追踪角速度 `180°/s`，配 `N035/N012-360` 雷达可实现大离轴越肩锁定发射！
  4. **先下抛出弹再点火机制（隐身弹舱弹射点火）**：
     - 全挂架弹射速度设为垂直向下 **`pylonEjectionVel = (0, -12.0, 0)` m/s**（对地重弹 `-10.0 m/s`）；
     - 所有导弹发动机点火延迟设为 **`fireDelay = 0.50 ~ 0.75 s`**（R-73 `0.50s`、R-77-1/R-27 `0.55s`、Kh-38/Kh-29 `0.60s`、Grom-1 `0.75s`）：按发射后导弹会先被弹射杆干净向下抛离机腹弹舱、短暂下沉离开机身半秒再轰然点火喷焰升空，彻底避免弹舱内点火烧穿机腹！
  5. **完整保留纯 6 槽隐身弹舱与先前所有精校**：零翼下穿模、零浮空炸弹、内置热成像机鼻光电（免挂 T-220）、半隐身 RCS（0.18/0.35/0.50）、52°×40° 宽锥对称热诱弹、鸭翼外缘涡流、0.745 默认眼位与干净垂尾。

【二、重要前置提醒（必看）】
1. 本模组与老版皇牌空战模组 `su47_ace` 共用 `su_47` 模型资源名，**不可同时启用**！
   安装前请先停用 `su47_ace`（不需要删除它，卸载本测试版后可随时重新启用回原版）。
2. 操作前请务必**完全关闭游戏（aces.exe）**与 43173 本地服务。
3. **保护主存档建议**：测试时建议使用独立存档参数（例如 `Start-Offline.ps1 -DataDir <测试存档目录>`），
   或在卸载本模组前先将 `Su-47 Berkut` 两台模组机从成员组编组中撤下，避免主存档残留已删除载具槽位。

【三、安装方法（二选一）】

>>> 方法 A：WOP 模组管理器 v1.6 图形界面（最简单，直接选本 ZIP，不用解压！）<<<
1. 完全退出游戏。
2. 以管理员身份打开 WOP 模组管理器 v1.6（`WOPModManager-Admin.cmd`），选定你的 `WarThunderOffline` 游戏目录。
   （若左下状态栏显示“框架：未安装”，先点一次「框架补丁」。）
3. 如果模组列表里有 `su47_ace` 且处于“启用：是”，选中它点击「停用」。
4. 点击「安装 ZIP」，直接选择本压缩包 `su47_s37_苏联原型机_内测版_v1.0.8.zip`，并勾选启用。
5. 点击「应用」等待资源重建与校验全部通过，即可进游戏测试！

>>> 方法 B：便携命令行脚本（先解压再运行）<<<
1. 将本压缩包解压，进入 `辅助脚本\\` 文件夹。
2. 右键以管理员身份运行 `双击安装或卸载复原.cmd`（或管理员 PowerShell 运行 `安装与卸载复原.ps1`）。
3. 按提示确认/输入你的 `WarThunderOffline` 游戏根目录与 `wopmod.py` 路径，选 `[1] 安装并启用测试版`。
   脚本会自动备份当前 `su47_ace` 启用状态并停用它，再安装校验 `su47_s37`。

【四、完整卸载与复原方法（三选一，保证无残留回滚）】

>>> 方式 1：管理器图形界面复原（推荐）<<<
1. 完全退出游戏。
2. 打开 `WOPModManager-Admin.cmd` → 选中 `su47_s37` → 点击「停用」→ 再点击「删除」。
3. 若你之前启用过 `su47_ace`，再选中 `su47_ace` 点击「启用」。
4. 点击「应用」并等待完成，最后点「校验」，确认输出无报错即已逐字节还原 `aces / grp_hdr / char`。

>>> 方式 2：管理器命令行（CLI）复原<<<
在管理员 PowerShell 中运行（把路径换成你本机的实际路径）：
  <游戏目录>\\runtime\\python\\python.exe -X utf8 "<管理器目录>\\wopmod.py" --root "<游戏目录>" disable su47_s37
  <游戏目录>\\runtime\\python\\python.exe -X utf8 "<管理器目录>\\wopmod.py" --root "<游戏目录>" remove su47_s37
  <游戏目录>\\runtime\\python\\python.exe -X utf8 "<管理器目录>\\wopmod.py" --root "<游戏目录>" verify

>>> 方式 3：便携辅助脚本一键复原<<<
右键管理员运行 `辅助脚本\\双击安装或卸载复原.cmd`，菜单选择 `[2] 卸载并完全复原游戏`：
脚本会自动停用并删除 `su47_s37`、按记录恢复你原先停用的 `su47_ace`（若有）、清理状态记录并执行 `verify` 校验。

【五、已知界面与壳体物理限制说明】
- **金币 10x 版连射提示**：由于单挂架内塞入 `bullets:i=10` 发弹体，开火发射后同挂点模型会在第 10 发耗尽前保留视觉弹体，方便爽快连射测试；
- **30mm GSh-30-1 机炮（`flare1`）炮口物理位置**：战雷引擎对 `trigger:t="cannon"` 仅支持按模型骨架 `flare1` 发射，忽略 BLK 中的平移与俯仰参数；在不重编译 `su_47.grp` 3D 骨架的前提下无法单独上移机炮实骨位置，本版通过下调座舱默认眼位（0.745）配合近距准星校准；
- HUD 框内的前后双层玻璃框架为苏霍伊 ILS-31 实体 3D 模型自带结构（非重影贴图）；
- 座舱内双手 IK 目标骨位置烘焙在原壳体 `su_47.grp` 侧后方，在不修改原 3D 骨架文件的前提下仅能通过手肘折叠方向最大限度缓解别扭感。
"""

PS1_HELPER = r"""$ErrorActionPreference = 'Stop'

$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isAdmin) {
    Write-Host '[错误] 请右键本脚本/CMD，“以管理员身份运行”（aces.vromfs.bin 与 NetworkGuard 需要管理员权限）。' -ForegroundColor Red
    Read-Host '按回车键退出'
    exit 1
}

if (Get-Process aces -ErrorAction SilentlyContinue) {
    Write-Host '[错误] 检测到 aces.exe 正在运行，请先彻底关闭游戏再试。' -ForegroundColor Red
    Read-Host '按回车键退出'
    exit 1
}

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$PkgRoot = Split-Path -Parent $ScriptDir
$ModId = 'su47_s37'

function Resolve-WopRoot {
    $candidates = @(
        (Split-Path -Parent $PkgRoot),
        (Split-Path -Parent (Split-Path -Parent $PkgRoot)),
        (Get-Location).Path
    )
    foreach ($c in $candidates) {
        if ($c -and (Test-Path (Join-Path $c 'runtime\python\python.exe')) -and (Test-Path (Join-Path $c 'data\client-build.json'))) {
            return (Resolve-Path $c).Path
        }
    }
    while ($true) {
        $inp = Read-Host '请输入 WarThunderOffline 游戏根目录路径（包含 runtime\ 与 data\ 的目录）'
        $inp = $inp.Trim().Trim('"')
        if ($inp -and (Test-Path (Join-Path $inp 'runtime\python\python.exe')) -and (Test-Path (Join-Path $inp 'data\client-build.json'))) {
            return (Resolve-Path $inp).Path
        }
        Write-Host '[提示] 该目录下未找到 runtime\python\python.exe 或 data\client-build.json，请重新确认。' -ForegroundColor Yellow
    }
}

function Resolve-WopMod([string]$WopRoot) {
    $parent = Split-Path -Parent $WopRoot
    $dirs = @($WopRoot, $parent, $PkgRoot, (Split-Path -Parent $PkgRoot)) | Select-Object -Unique
    foreach ($d in $dirs) {
        if (Test-Path $d) {
            $hit = Get-ChildItem -Path $d -Filter 'wopmod.py' -Recurse -Depth 2 -ErrorAction SilentlyContinue | Select-Object -First 1
            if ($null -ne $hit) { return $hit.FullName }
        }
    }
    while ($true) {
        $inp = Read-Host '请输入 wopmod.py 完整路径（在 WOP 模组管理器 v1.6 目录内）'
        $inp = $inp.Trim().Trim('"')
        if ($inp -and (Test-Path $inp) -and ((Split-Path -Leaf $inp) -eq 'wopmod.py')) {
            return (Resolve-Path $inp).Path
        }
        Write-Host '[提示] 找不到 wopmod.py，请重新输入完整路径。' -ForegroundColor Yellow
    }
}

$WopRoot = Resolve-WopRoot
$Py = Join-Path $WopRoot 'runtime\python\python.exe'
$WopMod = Resolve-WopMod $WopRoot
$StatePath = Join-Path $WopRoot 'work\mod-manager\state.json'
$MarkerPath = Join-Path $WopRoot 'work\mod-manager\su47_s37_rollback.json'

Write-Host ''
Write-Host "游戏目录 : $WopRoot" -ForegroundColor Cyan
Write-Host "管理器   : $WopMod" -ForegroundColor Cyan
Write-Host "测试包目录: $PkgRoot" -ForegroundColor Cyan
Write-Host ''
Write-Host '请选择操作：'
Write-Host '  [1] 安装并启用 su47_s37（自动记录并暂时停用冲突的 su47_ace）'
Write-Host '  [2] 卸载并完全复原游戏（移除 su47_s37，如原启用过 su47_ace 则自动恢复）'
Write-Host '  [3] 仅校验当前游戏资源完整性（wopmod verify）'
Write-Host '  [0] 退出'
$choice = Read-Host '输入编号'

function Invoke-WopMod([string[]]$ArgList) {
    & $Py -X utf8 $WopMod --root $WopRoot @ArgList
    if ($LASTEXITCODE -ne 0) {
        throw "wopmod 执行失败（退出码 $LASTEXITCODE）：$($ArgList -join ' ')"
    }
}

try {
    if ($choice -eq '1') {
        if (-not (Test-Path (Join-Path $PkgRoot 'mod.json'))) {
            throw "未在 $PkgRoot 找到 mod.json，请先将整个压缩包解压后再运行此辅助脚本。"
        }
        Write-Host '=== 1. 校验测试包 ===' -ForegroundColor Green
        Invoke-WopMod @('validate', $PkgRoot)

        $disabledConflicts = @()
        if (Test-Path $StatePath) {
            $stateObj = Get-Content -LiteralPath $StatePath -Raw -Encoding UTF8 | ConvertFrom-Json
            foreach ($cid in @('su47_ace', 'su47orig_b')) {
                $pkg = $stateObj.packages.$cid
                if ($null -ne $pkg -and $pkg.enabled) {
                    Write-Host "=== 2. 暂先停用冲突模组 $cid（保留库内原档不删） ===" -ForegroundColor Yellow
                    Invoke-WopMod @('disable', $cid)
                    $disabledConflicts += $cid
                }
            }
            if ($null -ne $stateObj.packages.$ModId) {
                Write-Host '=== 替换已安装的旧版本 su47_s37 ===' -ForegroundColor Yellow
                if ($stateObj.packages.$ModId.enabled) { Invoke-WopMod @('disable', $ModId) }
                Invoke-WopMod @('remove', $ModId)
            }
        }

        New-Item -ItemType Directory -Force (Split-Path -Parent $MarkerPath) | Out-Null
        @{ restoreEnabled = $disabledConflicts } | ConvertTo-Json | Set-Content -LiteralPath $MarkerPath -Encoding UTF8

        Write-Host '=== 3. 安装并启用 su47_s37 ===' -ForegroundColor Green
        Invoke-WopMod @('install', $PkgRoot, '--enable')

        Write-Host '=== 4. 验证资源部署完整性 ===' -ForegroundColor Green
        Invoke-WopMod @('verify')

        Write-Host ''
        Write-Host '[完成] su47_s37 测试版已就绪！' -ForegroundColor Green
        Write-Host '  位置：苏联 -> 空军 -> VIII 级 -> Su-47 Berkut (S-37 苏联原型机) [BR 13.7]'
        Write-Host '  提示：如想在隔离存档试飞，可在游戏目录用 Start-Offline.ps1 -DataDir <临时目录> 启动。'
    }
    elseif ($choice -eq '2') {
        if (Test-Path $StatePath) {
            $stateObj = Get-Content -LiteralPath $StatePath -Raw -Encoding UTF8 | ConvertFrom-Json
            if ($null -ne $stateObj.packages.$ModId) {
                Write-Host '=== 1. 停用并彻底移除 su47_s37 ===' -ForegroundColor Green
                if ($stateObj.packages.$ModId.enabled) { Invoke-WopMod @('disable', $ModId) }
                Invoke-WopMod @('remove', $ModId)
            } else {
                Write-Host '[提示] 当前未检测到已安装的 su47_s37。' -ForegroundColor Yellow
            }
        }
        if (Test-Path $MarkerPath) {
            $marker = Get-Content -LiteralPath $MarkerPath -Raw -Encoding UTF8 | ConvertFrom-Json
            foreach ($rid in @($marker.restoreEnabled)) {
                if ($rid) {
                    Write-Host "=== 2. 恢复安装前启用的模组: $rid ===" -ForegroundColor Yellow
                    Invoke-WopMod @('enable', $rid)
                }
            }
            Remove-Item -LiteralPath $MarkerPath -Force -ErrorAction SilentlyContinue
        }
        Write-Host '=== 3. 校验资源已完整回滚 ===' -ForegroundColor Green
        Invoke-WopMod @('verify')
        Write-Host ''
        Write-Host '[完成] 已彻底卸载 su47_s37 并复原游戏资源！' -ForegroundColor Green
    }
    elseif ($choice -eq '3') {
        Invoke-WopMod @('verify')
    }
}
catch {
    Write-Host "[失败] $_" -ForegroundColor Red
}

Write-Host ''
Read-Host '按回车键关闭窗口'
"""

CMD_LAUNCHER = """@echo off
chcp 65001 >nul
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0安装与卸载复原.ps1"
"""


def write_utf8_bom_crlf(path: Path, text: str):
    norm = text.replace("\r\n", "\n").replace("\n", "\r\n")
    path.write_bytes(b"\xef\xbb\xbf" + norm.encode("utf-8"))


def main():
    if not (SRC_PKG / "mod.json").is_file():
        raise SystemExit(f"Missing verified v1.0.8 mod-pkg at {SRC_PKG}")

    if STAGE_DIR.exists():
        shutil.rmtree(STAGE_DIR)
    STAGE_DIR.mkdir(parents=True)

    # Copy verified v1.0.8 mod files verbatim
    for rel in ("mod.json", "vehicles.json"):
        shutil.copy2(SRC_PKG / rel, STAGE_DIR / rel)
    shutil.copytree(SRC_PKG / "assets", STAGE_DIR / "assets")
    shutil.copytree(SRC_PKG / "native", STAGE_DIR / "native")

    # Add human documentation & portable rollback/install helpers
    write_utf8_bom_crlf(STAGE_DIR / "说明-先看这个.txt", README_TXT)
    (STAGE_DIR / "README.md").write_text(README_TXT, encoding="utf-8", newline="\n")

    helper_dir = STAGE_DIR / "辅助脚本"
    helper_dir.mkdir(parents=True)
    write_utf8_bom_crlf(helper_dir / "安装与卸载复原.ps1", PS1_HELPER)
    # .cmd batch files MUST NOT carry a UTF-8 BOM (cmd.exe rejects BOM before @echo)
    (helper_dir / "双击安装或卸载复原.cmd").write_text(
        CMD_LAUNCHER.replace("\r\n", "\n").replace("\n", "\r\n"),
        encoding="utf-8",
    )

    RELEASE_DIR.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(OUT_ZIP, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for p in sorted(STAGE_DIR.rglob("*")):
            if p.is_file():
                zf.write(p, p.relative_to(STAGE_DIR).as_posix())

    sha = hashlib.sha256(OUT_ZIP.read_bytes()).hexdigest()
    OUT_SHA.write_text(f"{sha}  {OUT_ZIP.name}\n", encoding="utf-8", newline="\n")
    print(f"RELEASE_ZIP: {OUT_ZIP} ({OUT_ZIP.stat().st_size:,} B)")
    print(f"SHA256:      {sha}")
    with zipfile.ZipFile(OUT_ZIP) as zf:
        print(f"File count:  {len(zf.namelist())}")
        for name in zf.namelist():
            print(" ", name)


if __name__ == "__main__":
    main()
