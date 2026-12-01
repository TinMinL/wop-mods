# Su-47 开发交接（DeepSeek 原会话整理稿）

> 交接对象：Codex / 后续接手者
> 整理者：DeepSeek Harness（原工作会话执行者）
> 整理日期：2026-11-21
> 范围：① WOP 0.9.0（客户端 2.59.0.92）上自建 Su-47 白模；② WOP 0.9.5（客户端 2.61.0.11）上基于 Avarik WT Live 原生模型的独立金币载具。
> 本文只做整理：**未启动游戏、未装卸模组、未修改权限、未改动旧记录、未联网检索**。
> 证据优先级：原会话工具回执/用户原话 > 现盘文件与客户端日志 > 事后推断。
> 标注约定：`【会话】`=原会话工具输出或用户发言；`【文件】`=现盘可复核文件；`【日志】`=client/.game_logs；`【推断】`=分析结论，非实测。

---

## 0. 一页速览

### 0.1 当前状态（以现盘为准）

| 项 | 值 | 依据 |
|---|---|---|
| 当前安装 | WOP 0.9.5 / 客户端 2.61.0.11，内层目录 `D:\WarThunderOffline\WarThunderOffline` | `data/client-build.json` |
| 已启用 Su-47 版本 | **1.2.0**（enabled=true, managed=true） | `work/mod-manager/state.json`、`Mod/su47_ace/mod.json` |
| 独立载具 ID | `mod_su47_ace_su_47`，base `su_27sm`，金币 10160，VIII 级，BR 13.0 | `Mod/su47_ace/vehicles.json` |
| 已安装资产 | `mod_su47_ace_model.grp`（1.02 MB）、`mod_su47_ace_logic.grp`（0.22 MB）、`mod_su47_ace_texture.dxp.bin`（46.05 MB） | `client/content/base/res/` |
| 候选未启用 | **1.3.0**（仅 ZIP，未安装） | 根目录 4 个 ZIP；state.json 只有 1.2.0 |
| 已确认可玩 | 机库/科技树出现载具；模型显示；能起飞飞行（1.1.0 实测） | 用户反馈 + `34120` 日志 |
| 未定案 | 1.2.0 地面三点姿态；挂载/发射点；座舱视角；机炮；弹舱；购买与重启持久化 | 见第三部分验证矩阵 |

### 0.2 接手者最先要做的三件事

1. 读 `work/avariv-su47/Su47-接手审核-20261121.md`（另一轮审核，已纠正本文早期若干结论）。
2. 在同一地面、同一载荷、同一视角下，对照 **Avarik 原单位配置** 与 **当前 WOP 变体** 的三点着地侧视，先把“物理接地点”和“可见轮子”分开。
3. 在拿到 Avarik 书面许可前，不再扩大分发范围（见 2.1）。

### 0.3 三条不能忘的硬事实

- 旧客户端自建模型的**源工程（.blend/.dag/脚本）已在 2026-11-18 的清理中丢失**，现盘只剩下载来的第三方包；脚本内容只能按本文与原会话记录重建。
- 0.9.5 的 `client/aces.vromfs.bin` 对本账户 **读/写均被 ACL 拒绝**，因此“进游戏验证”只能由用户用管理员启动器完成；自动化侧只能做到构建、校验、读日志。
- Avarik 原帖明确禁止未授权把其资源用于其他模组/作品；当前本地成品已包含其四份文件（模型/逻辑/贴图/FM），**只可用于本地研究，不得分发**，除非取得许可。

---

# 第一部分 旧客户端（WOP 0.9.0 / 2.59.0.92）的自建 Su-47

## 1.1 环境与工具链

| 组件 | 版本/位置 | 作用 |
|---|---|---|
| 游戏 | WOP 0.9.0，客户端 **2.59.0.92** | Dagor 引擎，资源为 GRP2 + DxP2 |
| Blender | **4.5.16**，`work/su47/tooling/blender/blender.exe` | 程序化建模、材质、预览渲染 |
| dag4blend | **2.13.1**（Blender 插件，`work/su47/tooling/blender-scripts/addons/dag4blend`） | 把 Blender 场景导出为 Dagor `.dag`（含骨骼、节点、材质） |
| daBuild | `daBuild-dev.exe`（CDK 资源编译器） | 用 `.folder.blk` 把 DAG+贴图编译成 `pkg_local_su47.grp` + `.dxp.bin`（`writeGameResPackVer:i=2`、`writeDdsxTexPackVer:i=2`） |
| Python | 项目自带 `runtime\python\python.exe` | 跑 `tools/*.py`；注意该解释器不带 cwd 到 sys.path，脚本需经 `work/su47/run_tool.py` 包装 |
| 日志解码 | `work/clog-decrypter-reference.py` 提供 xor key；`tools/decode_probe_logs.py --latest` | 解出 `.clog` 文本 |

**三者职责必须分清**（当时踩过混用）：

- **Blender**：唯一的几何来源。所有部件、坐标、LOD 都由脚本在 Blender 里生成。
- **dag4blend**：只负责“Blender 对象 → DAG 字节”的序列化。它决定节点名、材质引用、LOD 文件。
- **daBuild**：只负责“DAG/贴图 → GRP2/DxP2 容器 + 资源索引”。它不理解模型语义。

> 反例（已证伪）：直接手写 DAG 字节时，GRP 能被加载、单位能创建，但画面里没有任何几何 —— 说明 dag4blend 写出的资源描述字段是必需的。

## 1.2 时间线：楔形 → 白模

### 1.2.1 楔形（wedge）

- 目的：用最小代价验证“自建 DAG 能否被引擎显示”。
- 做法：手写 DAG 字节（一个楔形），塞进 `pkg_local`，注册 `mod_su47probe_wedge`。
- 结果：GRP 加载成功、`templ:aircraft` 单位创建成功、**画面上什么都没有**；无致命错误。
- 结论：手写字节这条路放弃，改用 dag4blend 导出。换掉后立刻能看见模型。

### 1.2.2 白模（blockout）

程序化生成器 `tools/build_su47_blockout.py`，一次生成全部 LOD 与碰撞体：

- 机身：超椭圆截面（`ellipse_ring(..., exponent=3.0)`），14 个截面，x 从 −11.30 到 +11.30；截面表 `(x, 半宽, 中心 z, 半高)`。
- 机翼：`rect_ring` / 翼型截面，前掠布局按真机俯视图逐行量像素校准：翼根前缘在机身 52% 处（x≈−0.6），翼尖前缘 x≈2.45，根弦 5.6 m，尖弦 2.7 m，后掠≈23°。
- 部件命名（WT 约定，便于后续做动画/损伤）：
  - 机身 `fuse`；座舱+背脊 `blister1`
  - 主翼 `wing_l/r`；鸭翼 `canard_l/r`
  - 垂尾 `fin_l/r` + 方向舵 `rudder0/1`；平尾 `elevator0/1`
  - 操纵面 `aileron_l/r`、`flap_l/r`
  - 进气道 `intake_l/r`；喷口 `engine1/2`；尾撑 `boom_l/r`
  - 起落架 `gear_c/l/r`、`wheel_c/l/r`；空速管 `pitot`；天线 `antenna_l/r`
- 后续追加：`ventral_l/r`（腹鳍）、`pylon1-4`（挂架）、`pilot1`（驾驶员定位小网格）、`canopy_glass`（第二材质玻璃座舱）、`fillet_l/r`（翼根过渡）。

## 1.3 脚本与源工程清单（当时可用）

| 脚本 | 作用 | 现盘 |
|---|---|---|
| `tools/build_su47_blockout.py` | 程序化生成几何，导出 `su_47.lod00..lod03.dag` + `su_47_dm.dag`，保存 `work/su47/model/su_47_blockout.blend` | **已丢失**（可重建） |
| `tools/make_su47_texture.py` | 2048² TGA 机身贴图（深灰底 + 分块线 + 两枚红星）；后期加 512² 玻璃贴图 | 已丢失 |
| `tools/build_su47_model_package.py` | 生成 `.folder.blk`（4 档 LOD：0–70/70–200/200–550/550–3000 m，`all_animated:b=no`）+ `application.blk`，调 daBuild 出 GRP/DXP | 已丢失 |
| `tools/render_su47_preview.py` | 四视图 clay 渲染 + 带贴图四分之三渲染 | 已丢失 |
| `tools/inspect_dag.py` | 解析 DAG 分块，核对节点数与网格数（chunk total = size+4；节点名在 body_start+8） | 已丢失 |
| `tools/export_mod_unit.py` | 导出单位 BLK（曾按飞机路径修正） | 已丢失 |
| `work/su47/run_tool.py` | 给自带 Python 补 cwd/PYTHONPATH 的包装器 | 已丢失 |

当时三条命令（【会话】原样）：

```powershell
$env:BLENDER_USER_CONFIG='D:\WarThunderOffline\work\su47\tooling\blender-config'
$env:BLENDER_USER_SCRIPTS='D:\WarThunderOffline\work\su47\tooling\blender-scripts'
& .\work\su47\tooling\blender\blender.exe -b --python tools\build_su47_blockout.py

& .\runtime\python\python.exe -X utf8 tools\build_su47_model_package.py

Copy-Item work\su47\model\package\output\pkg_local\res\pkg_local_su47.* client\content\pkg_local\res\ -Force
```

预览：`& .\work\su47\tooling\blender\blender.exe -b --python tools\render_su47_preview.py`

dag4blend 无头导出当时需要两处补丁（否则 `KeyError 'dag4blend'` / `int('')` 崩溃）：
`settings.py` 里要有一条项目项并 `project_active='0'`；`dagormat/build_node_tree.py:141` 用 `isdigit()` 守卫。

## 1.4 模型规格（旧客户端，按会话记载）

| 项 | 初版 | 后期（细分/细节之后） |
|---|---|---|
| LOD0 三角面 | 2,124 | 6,612 → 6,700 → 6,712 |
| LOD1 | 932 | 2,948 → 3,492 |
| LOD2 | 146 | 486 → 570 |
| LOD3 | 72 | 82 → 84 |
| 节点数（每档一致） | 31 | 37 → 38（+ventral2、pylon4、pilot1） |
| 包围盒 | 24.03 × 16.69 × 5.17 m | 23.88 × 16.69 × 5.19 m（钝头后） |
| 碰撞体 | `su_47_dm.dag` 4 个盒子（≈2.6 KB）：`dm_fuse/dm_wing_l/dm_wing_r/dm_tail` | 43 个命名部件（≈26 KB），按单位配置 `DamageParts` 名字生成 |
| 贴图 | 2048² TGA，底色 RGB(108,111,118)，分块线，两枚红星（(1126,82)/(1126,1966)） | 追加 512² `su_47_glass.tga` |
| 资源名 | `su_47_skeleton` / `su_47` / `su_47_collision` | 同 |
| GRP 大小 | 43,168 B | 135,264 → 149,436 → 149,532 → 150,668 B |
| DXP 大小 | 9,464 B | 14,720 B |

坐标约定：机头 +X、+Y 向左、+Z 向上、原点为重心；米制，物体变换为单位矩阵。

## 1.5 打包、注册与安装（旧客户端）

```text
assets/            DAG + 贴图 + .folder.blk
package/output/    pkg_local_su47.grp + pkg_local_su47.dxp.bin
client/content/pkg_local/res/     安装位置（后加 resPacks.blk）
Mod/su47_probe/
  mod.json          id "su47probe"
  vehicles.json     id mod_su47probe_wedge / base i-15_1934 / displayName "Su-47 白模"
  native/wedge.blk  "model":t = "su_47"
```

- 占位基型：`i-15_1934`（双翼机）。选它的原因：飞机单位在该版本只报警告不崩溃；坦克基型（T-90A）会因约 90 个 `invalid dmPart` 直接 `0xC0000005`。
- 客户端加载：`client/content/pkg_local/res/resPacks.blk` 里登记 `pkg_local_/su_47.grp` / `su_47_logic.grp` / `su_47.dxp.bin`。
- 部署脚本：`tools/Deploy-ProbeResources.ps1 -Settings` + `tools/Sync-IndependentClient.ps1`。

## 1.6 显示问题排查（旧客户端）

| 现象 | 排查 | 处理 | 结果 |
|---|---|---|---|
| 单位创建成功但画面无几何 | 手写 DAG 字节，日志无致命错误 | 改用 dag4blend 导出 DAG | 立即可见 |
| 模型不可见（无报错） | 检查 `.folder.blk` 动画标记 | `all_animated:b=yes` → `b=no` | 恢复显示 |
| 模型可见但机身/翼面生硬 | 四视图渲染对比 | 一级 Catmull-Clark 细分（曲面件）；舵面不细分并前移 0.06 m 压进翼面 | 过渡变圆，舵面有可见缝隙 |

【日志】起飞验证会话 `2026_11_18_00_14_15__49924`：GRP 3 个资源加载、`templ:aircraft` 单位创建、DXP 加载，无崩溃；机库预览、跑道、尾部特写截图各一张（`evidence/flight-1/4/5.png`，现已随工作区清理丢失）。

## 1.7 俯仰问题排查（旧客户端）

**用户原话**（第 27 轮）：

> “起飞时有一直不可控的爬升，没有舵面。翼身有不小接缝……”

**对照实验**（【会话】）：

1. 同一载具、同一测试任务，把模型换回原版 `i_15_1934` → **俯仰正常**，能压杆。
2. 换回 `su_47` → 俯仰**完全没反应**，持续上拉。

**同批上线的两处修改**：

- (a) `su_47_dm.dag` 从 4 个盒子改为**按单位配置 `DamageParts` 名字生成 43 个命名部件**（`elevator0_dm`、`elevator1_dm`、`rudder_dm`、`flaperon_l/r_dm`、`stab1/2_dm`、`wing_l/r_dm`、`pilot_dm`…）；
- (b) `cockpit.headPos / headPosOnShooting / lightPos` 从 I-15 的 `(-1.534, 0.828, 0)` 改到 `(2.60, 1.15, 0)` / `(2.60, 1.10, 0)` / `(2.30, 1.05, 0)`。

**用户反馈**（第 29 轮）：**“有反应了可以操控”**。

**归因边界（重要）**：两处修改同批部署，**无法判定是 DM 缺失、头部基准错位、还是两者共同**导致俯仰失效。可确定的是：模型确实会导致俯仰失效（对照实验）；修复后恢复。不要把“缺 dmPart”写成唯一根因。

## 1.8 后续打磨（旧客户端最后一版）

- 钝头雷达罩：截面由 0.44→0.34→0.22→0.10 过渡，机身长度 23.88 m。
- 独立玻璃座舱：`canopy_glass` 对象 + 第二材质 + `su_47_glass.tga`。
- 翼根整流 `fillet_l/r`（效果有限，外观仍像贴片）。
- 收敛-扩张喷口：0.52→0.46→0.40→0.47。
- 腹鳍、四个挂架、`pilot1` 定位节点。

## 1.9 用户反馈时间线（旧客户端）

| 轮次 | 用户原话/要点 | 我方处理 |
|---|---|---|
| 27 | 起飞持续爬升、没有舵面、翼身接缝；可用插件/工具；尽量少要 UAC | 对照实验定位到模型；改 DM/头部基准 |
| 28 | “我是右键或者在预览载具中试驾的…至于试飞是完全没反应，你可以继续运行” | 继续排查，确认玩家控制（日志 `is now controlled by player pid:0`） |
| 29 | “有反应了可以操控，可以的话先完全完成 su47 的模型？” | 细分、舵面缝隙、腹鳍、挂架、玻璃座舱、钝头、喷口 |
| 30 | “1234”（四项全做：机头/座舱、翼身融合、尾部、涂装） | 完成 1/2/3 部分，涂装未做 |
| 31 | 工作区已升级到 0.9.5，旧工程丢失 | 转做 0.9.5 路线 |

## 1.10 仍然缺什么（旧客户端，明确未完成）

1. **动画**：Blender/dag4blend 不产出 `.a2d`；起落架固定放下、舵面静止。
2. **翼身接缝**：细分只缓解，没有真正的曲面融合。
3. **座舱内部**：无内饰、无仪表。
4. **弹舱**：无舱门、无内部挂架。
5. **武器**：挂架只是几何，没有发射点验证。

## 1.11 工程丢失与可恢复性

- 2026-11-18 的工作区重组/清理（内层有 `work/cleanup-test-copies-20261118` 记录）删除了 `tools/*.py` 与 `work/su47/model/`。
- 现盘只剩 `D:\WarThunderOffline\work\su47\refs\`（Avarik 包、J36 示例、X-02A 示例）与本文档引用的记录。
- 可恢复的部分：本文 1.3 节的脚本职责、1.4 节规格、1.2 节的几何构造参数；以及交接方整理的 `work/avariv-su47/DeepSeek原记录-Su47白模构建说明.md`（4,179 B，2026-11-21）。
- 不可恢复：`.blend` 工程、导出的 DAG、旧 GRP/DXP、预览图。

---

# 第二部分 0.9.5 迁移与 Avarik 原生模型载具

## 2.1 来源与许可

- 来源：WT Live 帖子 `https://live.warthunder.com/post/1128677/en/`，作者 **Avarik**，标题 “Model by Avarik”。
- 内容：Su-47 原生 WT 资源（模型/逻辑/贴图/FM/单位配置/两套任务），2025-01 首发，最新 v1.02（2025-12-29），下载 3,260 次、522.98 MB。
- 作者条款原文（页面可见）：

  > “Please do not re-upload any of this mod's files or use them in conjunction with your own mods or work without explicit permission.”

- 审核补充（`Su47-接手审核-20261121.md`）：作者在 Nexus 页面也列明复用条件；在审核材料中**未见针对本项目的许可**；原包是 Ace Combat 题材任务，**上游资料没有证实网格直接来自 AC7/AC8**。
- 结论：
  - 本地研究/自用：已安装并在本地验证；
  - **分发/合并进发布版：必须先取得作者书面许可**；
  - 不得把“Ace Combat 资产”当作已证实事实（无证据）。

## 2.2 0.9.5 环境

- 安装根：`D:\WarThunderOffline\WarThunderOffline`（外层 `D:\WarThunderOffline` 只是父目录）。
- 版本：WOP 0.9.5 / 客户端 **2.61.0.11**（`data/client-build.json`，`acesSHA256=56ee33c8…`，`modsFingerprint=4c8a11ce…`，`deliveryComplete=false`）。
- 模组接口：Mod API 1；管理器 v1.6（`wopmod.py`，`vehicle.asset` / `vehicle.native` / `char.*` 等能力）。
- 关键差异（对比旧客户端）：aces 内单位路径、资源索引（`grp_hdr.vromfs.bin` + `dynModelDesc.bin`）、启动器需管理员、客户端归档被 ACL 保护。

## 2.3 手工安装阶段（已废弃）

- 做法：把 Avarik 的 `content/pkg_local/*` 整个复制进客户端（172 个文件，586 MB），并写 `pkg_local/res/resPacks.blk`。
- 结果：**无法验证**——普通权限启动 `aces.exe` 直接 FATAL（见 2.7 ACL）；且与后来 ZIP 方案的 `su_47` 资源重名会冲突。
- 处置：删除手工安装（172 文件 / 586 MB），改走管理器 ZIP。

## 2.4 单 ZIP 管理器路线（现行）

设计目标：**只靠管理器安装一个 ZIP**，不依赖 `pkg_local`、不依赖自定义脚本。能力映射：

| 需要 | 管理器能力 | 落地位置 |
|---|---|---|
| 模型 `su_47.grp` | `vehicle.asset`（kind=model） | `client/content/base/res/mod_su47_ace_model.grp` |
| 碰撞 `su_47_logic.grp` | `vehicle.asset`（kind=model） | `client/content/base/res/mod_su47_ace_logic.grp` |
| 贴图 `su_47.dxp.bin` | `vehicle.asset`（kind=texture） | `client/content/base/res/mod_su47_ace_texture.dxp.bin` |
| 单位 BLK | `vehicles[].nativeFile` | `gamedata/flightmodels/mod_su47_ace_su_47.blk` |
| 飞控 | `vehicles[].fm` | `gamedata/flightmodels/fm/mod_su47_ace_fm.blk` |

构建脚本：`work/avariv-su47/build_su47_mod.py`（5,701 B）、`work/avariv-su47/hardpoints.py`（3,889 B）。
校验：`runtime\python\python.exe wopmod.py --root <安装根> validate <zip>`。

## 2.5 cache 文件规律（作者未提供）

管理器要求每个 `vehicle.asset` 提供 `.grpcache.bin` / `.dxp.bincache.bin`，Avarik 只发了 `.grp` / `.dxp.bin`。用 `grp_hdr.vromfs.bin` 里的原版 pack+cache 反推（样本已存 `work/avariv-su47/cache-samples/`）：

| 公式 | 样本（cache 字节 = 字段+16） |
|---|---|
| `GRP2: cache = pack[0 : u32@8 + 16]` | abandoned 69,526；coal_cart 362；factory 24,802；power_plant 1,066；ropeway 786；town 756 —— 6/6 命中 |
| `DxP2: cache = pack[0 : u32@12 + 16]` | abandoned 3,288；factory-hq 584；factory 1,112；ropeway 288；aces-hq 520 —— 5/5 命中 |
| `GRP3`（Avarik 模型） | 无原版样本可对照。按同族公式得 566 B（1.0.0 使用）；566 B 内确实含 `su_47`/`su_47_skeleton`/`su_47_animtree`。1.1.0 起改用 **4096 B** 覆盖整段表，实测可加载 |
| `GRP2`（logic 包） | u32@8=104 → 120 B |

> 结论边界：GRP2/DxP2 公式是**样本验证**；GRP3 的 566/4096 是**工程兜底**，不是已验证的格式结论。

## 2.6 版本逐版（1.0.0 → 1.3.0）

### 2.6.1 1.0.0（2026-11-20 20:42，46.81 MB）

- 内容：2 个资产（模型 + 贴图）；单位 BLK 取自**原版 Su-27SM 文本**，只把首行 `model:t="su_27sm"` 改成 `su_47`。
- 结果：管理器安装成功，启动 **FATAL**：

  ```text
  BLK not found: 'gamedata/flightModels/mod_su47_ace_su_47.blk'
  ```

- 根因（已修）：`backend/mod_loader.py` 把所有单位写到 `gamedata/units/<family>/`，飞机多了一层 `units/`；实际应为 `gamedata/flightmodels/<unit>.blk`（核验：`su_27sm → gamedata/flightmodels/su_27sm.blk`、`j_16 → gamedata/flightmodels/j_16.blk`、`ussr_bt_5 → gamedata/units/tankmodels/ussr_bt_5.blk`）。
- 修复方式：

  ```python
  if family == "flightmodels":
      target = f"gamedata/flightmodels/{name}.blk"
      base_path = f"gamedata/flightmodels/{base}.blk"
  else:
      target = f"gamedata/units/{family}/{name}.blk"
      base_path = f"gamedata/units/{family}/{base}.blk"
  ```

- 修复后的只读验证：`compile_packages` 输出 `gamedata/flightmodels/mod_su47_ace_su_47.blk`。

### 2.6.2 1.1.0（2026-11-20 21:11，46.93 MB）

- 新增：第三个资产 `su_47_logic.grp`（内含 `su_47_collision`）；模型 cache 由 566 放宽到 4096。
- 背景：修复路径后载具进树，但试飞报 `Cannot load 'su_47_collision'`、只见转圈无模型。名字表核对：模型包只有 `su_47 / su_47_char / su_47_skeleton / su_47_animtree / su_47_anim / su_47_cockpit*`；碰撞在 logic 包。
- 结果：**用户实测模型正常显示、能飞行**；并提出地面起飞后仰（后轮与机尾触底、前轮悬空）。

### 2.6.3 1.2.0（2026-11-20 21:26，46.94 MB）

- 变更：打包 Avarik 的飞控 `ac_fm/ac_su_47.blk`（45,487 B 文本、无外部引用）→ `native/mod_su47_ace_fm.blk`，走 `vehicles[].fm`；单位 BLK `fmFile` 改为 `fm/mod_su47_ace_fm.blk`；`gearSinkRangeLR=0.333`、`gearSinkRangeC=0.182`（原版 Su-27SM 为 0.38/0.22）。
- 状态：**当前已启用版本**（state.json enabled=true）；审核确认安装的单位 BLK SHA256 前 12 位 `18a8adf3b5ca` 与根目录 1.2.0 ZIP 相同；FM `702d67577efd` 与 Avarik 原件一致。
- 结果：**地面三点姿态未定案**（审核原文：“1.2.0 更换 FM 后的三轮着地姿态缺少定案”）。

### 2.6.4 1.3.0（2026-11-20 22:02，46.94 MB）—— 候选，未启用

- 变更：`hardpoints.py` 重映射挂点：保留预设名与武器 BLK，只改槽内 `node:t=` / `emitter:t=`；槽 0–3 → `pylon_rocketN`/`rocketN`，槽 4 以后 → `pylon_bombN`；跳过 `common`（机炮/干扰弹）槽。报告：10 槽、653 节点、174 发射器。
- 已知缺陷（审核指出，成立）：**按 4 循环取余造成地址复用** —— 槽 5 与 9 共用 `pylon_bomb1`，槽 6 与 10 共用 `pylon_bomb2`；槽 2 的多个显示节点被改写成重复的 `pylon_rocket2`。同槽多发射位置被压成一个点。
- 状态：ZIP 存在、validate 通过、**未安装**（state.json 仍 1.2.0）；实机未验证。

### 2.6.5 版本证据对照

| 版本 | 根目录 ZIP | 单位 BLK SHA256 前 12 | 安装状态 | 实测结论 |
|---|---|---|---|---|
| 1.0.0 | 46.81 MB | —（未记录） | 已覆盖 | FATAL BLK not found |
| 1.1.0 | 46.93 MB | —（未记录） | 已覆盖 | 模型显示、能飞；地面后仰 |
| 1.2.0 | 46.94 MB | `18a8adf3b5ca` | **enabled** | 姿态未定案 |
| 1.3.0 | 46.94 MB | `7a587aa4c7bb` | 候选 | 未测；挂点有复用缺陷 |

## 2.7 运行日志证据（34120）

来源：`client/.game_logs/2026_11_20_21_42_07__34120.clog`（4.66 MB），摘录见 `work/avariv-su47/审核-34120日志摘录.txt`。

| 行 | 内容 | 说明 |
|---|---|---|
| 12201 | `guihangar::load_model new 'mod_su47_ace_su_47'` | 机库切到该独立载具 |
| 12224 | `('su_47', skin:'', weap:'') -> 'su_47'` | 模型资源名解析成功 |
| 12273 | `texture[1] not set for shader 'collimator' … su_47_cockpit_sight_a*` | 准直瞄具缺第二个纹理输入 |
| 12307 | `missing texture 'ui/aircrafts/mod_su47_ace_su_47.avif'` | 资料卡图缺失 |
| 12368 | `loaded GRP … mod_su47_ace_model.grp` | 模型包加载成功 |
| 12369 | `center node "fuse" not found, Root is used instead` | 模型无 `fuse` 中心节点，引擎回退根节点 |
| 12373 | `loaded GRP … mod_su47_ace_logic.grp` | 碰撞/逻辑包加载成功 |
| 12419 | `Cannot find 'cannon1_dm' in damage model su_47` | 机炮损伤件缺失 |
| 12454/12468/12482 | bailout/hide 节点 `blister2/3/1` 缺失 | 跳伞/隐藏节点与 Su-27 定义混用 |
| 12489 | `completed unit ecs init templ:aircraft … mod_su47_ace_su_47` | 单位初始化完成 |
| 13807/39548 | `MISSION WTOFFLINE_TestFlight_mod_su47_ace_su_47 STARTED` | 试飞任务启动（realistic / arcade） |

另：`data/launcher.log` 最后一次正常启动为 `2026-11-20T21:42:02`，`Local mods loaded: 2; package errors: 0`，`Exit 0`。

## 2.8 说法核查表

| 说法 | 核查结果 | 依据 | 性质 |
|---|---|---|---|
| 模型“和原版一样” | 模型/逻辑/贴图/FM 与 Avarik 原包逐字节相等 | 审核：SHA256 前 12 位 `a6a301200bcf` / `910ae436fa76` / `cc2bf6104447` / `702d67577efd` | 已证实 |
| 机炮可用 | 模型名字表扫描**未发现** gun/cannon 网格节点；单位配置引用 `cannon1_dm`（日志缺失）；作者原单位把该绑定注释掉了 | 扫描 + 34120 日志 12419 | 未证实，且定义混用 |
| 地面“台阶/三点姿态” | 1.1.0 后仰为用户反馈；1.2.0 换 FM 后无定案 | 用户反馈 + 审核 | 未定案 |
| 座舱可用 | 模型含 `su_47_cockpit*` 资源；当前单位 `headPos=(7.8,1.08,-0.012)`、`mirror blister5/6/7`（Su-27 值）；作者单位 `headPos=(9.846,0.809,0)`、`mirror_c/l/r`；`collimator` 缺 texture[1] | 单位 BLK + 34120 日志 12273/12454 | 定义混用成立；视点/座舱盖未验证 |
| 动画可用 | 模型自带 `anim/animtree`；我方管线无 `.a2d` 生成器；弹舱/舵面动画未实测 | 文件 + 会话 | 未验证 |
| 发射点正确 | 1.3.0 做了重映射，但存在地址复用；未实机 | hardpoints.py + 审核 | 未验证 + 已知缺陷 |
| 独立载具 | 独立 ID `mod_su47_ace_su_47`，但 `base: su_27sm` 继承目录/经济/改装/挂载预设；模型/FM/单位 BLK 覆盖 | vehicles.json + 管理器文档 | 成立（独立登记 + 继承基型） |
| 描述文字“沿用 Su-27SM 飞控” | **过时**：1.2.0 起单位引用 `fm/mod_su47_ace_fm.blk`（Avarik FM） | 已装单位 BLK + ZIP 哈希 | 需更新 mod.json 描述 |

---

# 第三部分 证据索引、验证矩阵与自检

## 3.1 证据索引

### 3.1.1 本次 0.9.5 工作区（`work/avariv-su47/`）

| 文件 | 大小 | 用途 |
|---|---|---|
| `开发记录-Su47.md` | 20,900 B | 过程全记录（第 0–12 节 + 交接复盘） |
| `Su47-接手审核-20261121.md` | 4,813 B | 另一轮审核：版本状态、许可、挂点复用、座舱/损伤混用、卡图缺失 |
| `审核-34120日志摘录.txt` | 1,839 B | 34120 日志原始行号摘录 |
| `DeepSeek原记录-Su47白模构建说明.md` | 4,179 B | 旧客户端白模说明（路径/LOD/限制） |
| `build_su47_mod.py` | 5,701 B | ZIP 构建主脚本 |
| `hardpoints.py` | 3,889 B | 挂点重映射（含已知复用缺陷） |
| `build/assets/` | — | `su_47.grp` 1,067,180；`su_47_logic.grp` 235,001；`su_47.dxp.bin` 48,286,896；三个 cache（4096/120/1352） |
| `build/native/` | — | `su47.blk`（1.3.0：170,471 B）；`mod_su47_ace_fm.blk`（45,487 B） |
| `build/su47_ace-1.3.0.zip` | 49,220,713 B | 1.3.0 候选包 |
| `stock/su_27sm_unit.txt` | 175,131 B | 从 base aces 解出的原版 Su-27SM 单位文本 |
| `stock/su_27sm.blk.txt` | 44,331 B | 原版 FM 文本（同族） |
| `cache-samples/` | — | 4 个原版 cache 样本（abandoned/aircrafts） |
| `Install-AvarikSu47.ps1` 等 | 若干 | 手工安装/卸载脚本（已废弃，仅存档） |

### 3.1.2 安装与游戏侧

| 路径 | 值 |
|---|---|
| `data/client-build.json` | clientVersion 2.61.0.11；displayVersion WOP 0.9.5；acesSHA256 `56ee33c8…`；modsFingerprint `4c8a11ce…`；deliveryComplete false |
| `work/mod-manager/state.json` | `su47_ace` version **1.2.0**，enabled true，managed true |
| `Mod/su47_ace/vehicles.json` | id `mod_su47_ace_su_47`；base `su_27sm`；gold 10160；rank 8；BR 13.0；fm `native/mod_su47_ace_fm.blk` |
| `client/content/base/res/` | 三个 `mod_su47_ace_*` 资产 |
| `client/.game_logs/` | 34120（4.66 MB）、44960（10.92 MB）、41844（2.84 MB）、55012（1.45 MB）等 |
| 根目录 | `su47_ace-1.0.0/1.1.0/1.2.0/1.3.0.zip` |
| `backend/mod_loader.py` | 飞机单位路径修复（`gamedata/flightmodels/`） |

### 3.1.3 旧客户端残留

| 路径 | 内容 |
|---|---|
| `D:\WarThunderOffline\work\su47\refs\avariv\` | Avarik 原包（ZIP 548,382,411 B + 解包目录） |
| `D:\WarThunderOffline\work\su47\refs\j36-example\` | J36 可玩载具示例（参考结构） |
| `D:\WarThunderOffline\work\su47\refs\x02a-example\` | X-02A 示例（参考结构） |
| 其余旧工程 | 已丢失（见 1.11） |

## 3.2 实际验证矩阵

| 项目 | 状态 | 依据 | 验证者 |
|---|---|---|---|
| 自建白模资源能加载 | 已验证 | 旧会话日志 + 截图 | 会话 |
| 自建白模可见 | 已验证（修复后） | 截图 flight-1/4/5 | 会话/用户 |
| 自建白模俯仰可操控 | 已验证（用户确认） | 用户第 29 轮原话 | 用户 |
| 自建白模动画/座舱/弹舱/武器 | 未实现 | 1.10 | — |
| 0.9.5 载具进树（VIII 级、13.3、10160 金） | 已验证 | 用户截图 + 34120 日志 | 用户/日志 |
| 0.9.5 模型显示、能飞 | 已验证（1.1.0） | 用户反馈 + 34120 | 用户 |
| 单位路径修复 | 已验证（只读 compile_packages） | 输出 `gamedata/flightmodels/…` | 会话 |
| 碰撞包补齐 | 已验证（34120 日志加载 logic GRP） | 日志 12373 | 日志 |
| 地面三点姿态（1.2.0） | 未定案 | 审核结论 | — |
| 挂载点位（1.3.0） | 未验证 + 已知复用缺陷 | hardpoints.py + 审核 | — |
| 机炮外观/命中 | 未验证 | 日志 cannon1_dm 缺失 | — |
| 座舱视角/座舱盖 | 未验证（定义混用已确认） | 34120 + 单位 BLK 对比 | — |
| 弹舱/动画 | 未验证 | 未实测 | — |
| 购买/编组/改装/重启存档 | 未验证 | 材料不足 | — |
| 资料卡图 | 缺失 | 日志 12307 | 日志 |

## 3.3 我方错漏自检（交接给 Codex 时请优先看）

1. **归因不严谨**：旧客户端把“DM 43 件”和“头部基准”同批上线，却对外表述为“缺 dmPart 是根因”。正确说法：模型导致俯仰失效已证；具体是 DM、headPos 还是两者共同，**未分离验证**。
2. **GRP3 cache 结论反复**：先说 566 B “可用”，后改 4096 B 兜底；只有 GRP2/DxP2 公式经过样本验证。
3. **描述文字未更新**：1.2.0 起换成 Avarik FM，`mod.json` 的描述仍写“沿用原版 Su-27SM”，审核已指出。
4. **1.3.0 挂点循环复用**：`hardpoints.py` 用 `index % 4` 分配，导致槽 5/9、6/10 复用同一节点，槽 2 显示节点被压成重复项；应在允许组合层面重新设计，而不是按序号硬分配。
5. **早期装错目录**：曾把 Avarik 内容手工复制到外层旧壳 `D:\WarThunderOffline\client`（0.55 GB，无游戏），浪费一轮；未污染正式安装。
6. **`.cmd` 编码事故**：用 UTF-8（带 BOM）写安装 cmd，`cmd.exe` 解析错位（`set`→`et`、`-File`→`file`）；已删除这些入口，改单 ZIP。规则：cmd 只能 ANSI/GBK 无 BOM，或干脆不用。
7. **无法自测**：`aces.vromfs.bin` ACL 拒绝本账户读写，UAC 两次被系统取消；所有“能否飞/姿态”结论都来自用户反馈，自动化侧只能构建+读日志。
8. **许可提示不足**：在打包 1.0.0–1.3.0 时只做了口头提示，未先取得作者许可；分发前必须补。
9. **中心节点 `fuse` 缺失**被日志记录，但未处理（引擎回退根节点，暂不影响显示）；若后续动画/座舱依赖中心节点，需要补。
10. **资料卡图 `ui/aircrafts/mod_su47_ace_su_47.avif` 缺失**未处理，接口上 0.9.5 手册有以载具 ID 登记缩略图的例子。
11. **座舱/损伤定义混用**（作者用 `mirror_c/l/r` + `headPos 9.846`，我们用 `blister5/6/7` + `7.8`）未处理。
12. **未验证持久化**：购买、编组、改装、重启后选择是否保留，材料不足。

## 3.4 收工交接结语

- 现状可以概括为：**一条已经跑通、但只完成到“能显示、能飞、能进树”的管线**；玩法层（挂载、机炮、座舱、弹舱、购买流程）尚未验收。
- 若继续这条 Avarik 路线，建议顺序：
  1) 取得书面许可（否则只做本地研究）；
  2) 用**同一地面、同一载荷、同一视角**对照作者单位与当前 WOP 变体的三点着地，先分清物理接地点 vs 可见轮子；
  3) 修 1.3.0 挂点复用（按模型真实节点与父级、允许组合、预设槽号逐一绑定）；
  4) 按日志补 `cannon1_dm`、`blister` 跳伞节点、`mirror` 与 `collimator` 材质、资料卡图；
  5) 再验证购买/编组/改装/重启。
- 若改走“原创/可改编模型”路线：旧会话已证明程序化白模 + dag4blend + daBuild 的管线可行，脚本可按本文 1.3/1.4 重建；质量瓶颈是曲面建模与 `.a2d` 动画，而不是打包。
- 禁止事项（对后续接手者也适用）：不要在未授权情况下再分发 Avarik 文件；不要用普通权限强改 `client/aces.vromfs.bin`；不要在游戏运行时装卸；不要直接把 `pkg_local` 与 ZIP 资产混装同一资源名。

---

## 附录 A：术语与文件格式速查

| 术语 | 含义 |
|---|---|
| GRP2 / GRP3 / DxP2 | Dagor 资源容器格式；`DxP2` 为纹理包 |
| `.dag` | Dagor 模型/骨骼资源，由 dag4blend 导出 |
| `.grpcache.bin` / `.dxp.bincache.bin` | 资源包头缓存，内容为 pack 头部前缀 |
| `dynModelDesc.bin` | 模型名 → 描述表；管理器 `vehicle.asset` 可带增量 |
| `resPacks.blk` | 资源包清单（0.9.0 手工方案用；0.9.5 由管理器维护在 `grp_hdr` 内） |
| `nativeFile` | 单位 BLK 覆盖文件 |
| `fm` | 飞控 BLK 覆盖文件（需 `mod_<id>_` 命名） |
| `VehicleSlot / ShowNodes / emitter` | 挂架槽、显示节点、发射点 |

## 附录 B：旧会话可重建脚本的要点（按本文 1.3/1.4 重写）

1. `build_su47_blockout.py`：超椭圆机身 14 截面 + rect_ring 翼面 + 各部件；导出前对曲面件施加 1 级 Catmull-Clark；LOD 依次减面（2124/932/146/72 量级）；最后按单位配置 `DamageParts` 名字生成命名碰撞盒。
2. `make_su47_texture.py`：2048² TGA，底色 RGB(108,111,118)，分块线，两枚红星；(1126,82)/(1126,1966)。
3. `build_su47_model_package.py`：`.folder.blk` 四档 LOD（0–70/70–200/200–550/550–3000，`all_animated:b=no`）+ daBuild 参数 `writeGameResPackVer:i=2`、`writeDdsxTexPackVer:i=2`。
4. `inspect_dag.py`：DAG 分块校验（chunk total = size+4；节点名在 body_start+8）。
5. 单位 BLK：`model:t="su_47"`，其余沿用占位基型；碰撞命名必须覆盖单位配置里的每个 `*_dm`。

---

*本文为专用草稿，基于原会话工具回执、用户发言与现盘只读文件整理；未带入任何凭证，未做任何写操作（除创建本文件）。*
