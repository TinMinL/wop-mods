# Su-47 建模与导入：工具链盘点与实施方案（规划稿）

日期：2026-11-16（Asia/Shanghai）。状态：**只做盘点和规划，未安装新软件、未改客户端、未启动游戏。**
上一轮接手记录：`work/su47/HANDOFF.md`（2026-11-14）。

---

## 0. 一句话结论

管线已经通了一半：**官方 CDK（2026-09）+ dag4blend 2.13.1 + daBuild 1.38 都在本机，原创 DAG 已被编译成 GRP2/DxP2 v2 并被当前客户端实际加载过**。
现在缺三样东西：**① Blender 本体，② Su-47 几何（含授权来源），③ “新动态模型能不能在原生客户端画出来”这个门槛的确认**。
另外有一个硬缺口：**Blender 侧没有 `.a2d` 动画导出器**，起落架/舵面动画要么首版不做，要么另写工具。

---

## 1. 已读材料与它们的结论

| 文件 | 关键结论 |
|---|---|
| `README.md` | 客户端 2.59.0.92，独立 client 约 90.9GB；Mod 系统是“变体 + 原生 BLK 覆盖”，明确写了**没有 3D 导入器** |
| `Mod/模组制作教程.md` | API 1 只支持：基型变体、原生单位/武器 BLK 覆盖、对局时长/收益、挂载扩展、J-16 受限骨骼移位。**“仅放入 FBX/OBJ/JSON 不会生成可驾驶模型”** |
| `Mod/README.md` | 模组只在启动时加载，不热更新；报告在 `work/mod-runtime/registry.json` |
| `work/su47/HANDOFF.md` | 阶段 1–2 已完成：CDK 解包、daBuild 跑通、原创楔形编译成功、原生任务已加载自定义 GRP/DXP；**显示未验证**，卡在 DX12 pipeline 编译队列 3445 |
| `work/su47/SOURCES.md` | 官方工具/文档 URL；两份 CC BY 4.0 的 Su-47 候选；排除了 Ace Combat 提取物（NC-ND） |
| `tools/build_su47_import_probe.py` | 不依赖 Blender，纯 Python 按 dag4blend 的 DAG 布局手写楔形；已验证可编译 |
| `tools/Start-Su47ImportProbe.ps1` | 管理员启动、独立 profile、临时 DX11 低画质、退出按哈希撤回 5 个文件 |

关键事实（有证据，不是推断）：

- `work/su47/evidence/probe-package.json`：编译产物含 `dynModel/skeleton/collision` 3 个资源，`GRP2` + `DxP2 v2`。
- `work/su47/evidence/native-first-test-excerpt.txt`：第 7801–7802 行自定义 GRP 被加载（2 个资源），第 8715 行任务开始，**第 9186 行起一直停在 “waiting for pipelines compilation (queue: 3445)”**。
- 该次测试启动时物理内存只剩 190MB，DX12 多次 pressure HIGH/PANIC。

---

## 2. 已经在本机的工具（不用再找）

| 工具 | 版本 / 证据 | 路径 | 用途 | 状态 |
|---|---|---|---|---|
| War Thunder CDK | 2026-09-17 安装包，1,335,451,056 B，签名 Valid | `work/su47/downloads/WarThunderCDK_2026_09_17.exe` | 官方工具全集 | 已解包，未运行安装程序 |
| daBuild | v1.38，rev `c8315eb7…`，2026-09-06 | `work/su47/tooling/cdk/app/dagor_cdk/windows-x86_64/daBuild-dev.exe` | `.dag`/贴图 → `.grp`/`.dxp.bin` | **实测可编译** |
| AssetViewer2 | `assetViewer2-dev.exe`（88MB，同目录） | 同上目录 | 不开游戏预览/导出模型（CDK 官方流程要求） | **未实测** |
| ddsxCvt2 | 同目录 | 同上 | TGA/TIF → DDSx | 随 daBuild 调用 |
| daEditor3x | 同目录 | 同上 | 任务编辑器 | 未用于本项目 |
| dag4blend | 2.13.1（2026-09-04），要求 **Blender 4.5.0** | `work/su47/tooling/dag4blend/dag4blend` | Blender 的 DAG 导入/导出插件 | 已解包，未挂进 Blender |
| innoextract | 1.9 | `work/su47/tooling/innoextract/` | 解 CDK 安装包 | 已用 |
| CDK 官方样例飞机 | `sample_i_185_m82`，LOD0–3 + `_anim.a2d` + `_dm.dag` + 3ds Max 源 + TIF 贴图 | `work/su47/tooling/cdk/app/develop/assets/gameres/aircrafts/sample_i_185/` | **最权威的“一架 WT 飞机要哪些文件”的模板** | 只读参考 |
| 项目自带解包/解析 | `tools/audit_su47_resources.py`、`tools/extract_resources.py`、`work/vromfs-tool/` | `tools/`、`work/` | 读 GRP2 名称表、解 VROMFS | 已用（3440 个 GRP、194845 个资源名） |
| Python | 内置运行时 | `runtime/python/python.exe` | 跑项目脚本 | 可用 |

**样例飞机的目录结构就是成品模型的目标结构**（4 个 LOD + 碰撞 + 动画 + 4 张 TIF），照抄它最省事。

---

## 3. 需要新增的软件 / 插件 / 素材

| 项目 | 版本 | 来源 | 大小 | 建议位置 | 授权 | 状态 |
|---|---|---|---|---|---|---|
| **Blender**（必需） | 4.5.16 LTS（2026-11-10） | `https://download.blender.org/release/Blender4.5/blender-4.5.16-windows-x64.zip` | ≈399MB | `work/su47/tooling/blender/`（便携解压，不装系统） | GPL | 未下载 |
| **dag4blend**（已有） | 2.13.1 | CDK 自带，已解包 | ≈1MB | 挂到 Blender 用户插件目录 | 随 CDK | 待挂载 |
| 贴图绘制软件 | — | 用户现有 | — | — | — | 需确认（GIMP/Krita/PS 任一即可） |
| 三视图/参考图 | — | Wikimedia、airwar.ru 等 | — | `work/su47/refs/` | 注意逐张授权 | 未收集 |
| （可选）Sketchfab 账号 / API token | — | sketchfab.com | — | — | 下载走账号授权 | 未取得 |
| （可选）3ds Max 2011 + DagorTools | — | CDK 内 DagorTools 仅配 3ds Max | 数 GB | — | 商业软件 | **不建议**，仅“必须做 a2d 动画”时考虑 |

不需要：额外的 Python、第三方 DAG 转换器、DDS 手工转换工具（`.folder.blk` 会自动把 `tga/tif` 转 DDSx）。D 盘剩余约 98GB，够用。

---

## 4. 模型素材：三条路，先说授权

| 路线 | 具体 | 优点 | 问题 |
|---|---|---|---|
| **A. Sketchfab CC BY 4.0** | ① Carlos.Maciel《Su-47 Berkut》4466 顶点 / 5989 面 ② S1Priv《Low poly SU-47》2248 顶点 | 授权干净（署名即可商用），外形可用 | **面数太低**（官方建议 LOD0 5–15 万三角），只够当比例参照/占位；下载需要 Sketchfab 登录 + API token，目前只有元数据 |
| **B. 自己建模**（推荐做成品） | Blender 里按三视图 + 照片建 LOD0–3 | 授权干净、可完全贴合 WT 命名/材质/LOD 规范、可拆舵面/起落架 | 工作量最大，是全流程的主要成本 |
| **C. 付费/委托** | TurboSquid、CGTrader、委托建模 | 质量可能最高 | 花钱；授权条款要逐条看（很多是 Editorial/禁再分发） |

**禁止**：从其他游戏（Ace Combat 等）提取模型再转格式 —— 已有候选因 NC-ND 被排除，这条路会让整个模组的发布基础不成立。

结论建议：**B 做成品，A 只作为比例/形面对照**。若用户能提供 Sketchfab 账号或自己买的模型，可以升级为 A/C 作为底模再改。

---

## 5. 官方对“WT 飞机模型”的硬要求（建模前必须遵守）

来源：<https://wiki.warthunder.com/cdk/232-3d-models-for-aircraft>、<https://wiki.warthunder.com/cdk/233-checking-3d-model-of-the-aircraft-in-game>

- **单位与朝向**：米制、比例 100%；机头朝 **+X**，+Z 向上，+Y 指向飞行方向左侧；重心放在世界原点 (0,0,0)，通常在平均气动弦 25% 处。
- **LOD 与面数**：LOD0 5–15 万三角（战斗机）、LOD1 1.5–2.3 万、LOD2 1500–2000、LOD3 ≤150；切换距离 70 / 200 / 550m。
- **对象必须拆开并命名**：`fuse`、`wing_l`、`wing_r`、`tail`、`rudder`、`elevator`、`elevon_l/r`、`slat_l/r`、`airbrake_l/r`、`gear_l/gear_r/gear_c`、`wheel_l/r/c`、`hatch#`、`engine#`、`pylon_bomb#`、`pylon_rocket#`、`jet_flame#`、`prop01_#`…；**命名错了毁伤/挂架会被自动隐藏或失效**。
- **7 个材质 ID**：1 null（接缝假面）、2 机身主贴图、3 玻璃、4/5 螺旋桨、6 `_inside` 内部结构、7 客舱、8 天线。
- **DM 层**：简化碰撞体（子弹/炮弹命中判定），另外需要碰撞点标记。
- **emitter 命名**：`emtr_break_wing_l_from/to`、`emtr_break_tail_from/to`、`emtr_engine#`、`emtr_exhaust#`、`emtr_fuel#`、`emtr_shellrejection#`、`emtr_chute` 等，只在 LOD0。
- **贴图**：漫反射 2048²（无 alpha）+ 法线图（高光存在法线 alpha）+ 受损版；内部 `_inside` 512–1024；文件命名 `xxx_c.tga`、`xxx_n.tga`、`xxx_dmg.tga`。
- **文件命名**：`su_47.lod00.dag … lod03.dag`、`su_47_dm.dag`、`su_47_anim.a2d`，由 `.folder.blk` 的 `virtual_res_blk` 规则映射成 `skeleton/dynModel/collision/tex` 资源（样例见 `.../aircrafts/.folder.blk`）。

Su-47 参考尺寸（Jane's，经 Wikipedia 转引）：长 22.6m、翼展 16.7m、高 6.4m、机翼面积 56m²、正常起飞 25,670kg、2×D-30F11（军推 93.1kN / 加力 153kN）。

---

## 6. 动画：唯一“没有现成工具”的一环

证据：

- `dag4blend/exporter/exporter.py` 只写几何、材质、节点、样条，**没有任何动画/`.a2d` 导出代码**；`constants.py` 里虽有 `DAG_NODE_ANIM = 6`，导出器未使用。
- 官方 wiki 2242 原文：该指南只覆盖 “**non-animated** models”，并写明 “may be updated … when animated assets support is implemented in Blender”。

三个方案：

1. **首版不做动画**（推荐）：起落架固定放下、舵面/襟翼不偏转。飞行性能、武器、毁伤都不依赖这套视觉动画；代价是机库和特技飞行时“机身很僵”。工作量最小，且不挡后续。
2. **自己写 `.a2d` 生成器**：以 `sample_i_185_m82_anim.a2d` 为样本逆推格式，把自己的关键帧烘焙进去。可行但属于逆向工程，要额外的引擎验证轮次。
3. **3ds Max 2011 + DagorTools**：官方老管线，能做 a2d，但要装商业软件、且 2011 版在 Win11 上不稳。不建议。

建议：**先按 1 交付，把 2 放到“模型能飞之后”的可选里程碑。**

---

## 7. 执行顺序（含门槛，未开始）

| 阶段 | 内容 | 产出 | 验收 |
|---|---|---|---|
| **M0 显示门槛**（必须先过） | 管理员运行 `tools/Start-Su47ImportProbe.ps1`，DX11/低画质/1280×720，看 M2A4 旁边有没有紫黄棋盘楔形 | 用户一句“看见/没看见” + 新日志 | 新动态模型能在原生客户端画出 |
| M1 环境 | 下载 Blender 4.5.16 便携包，校验 SHA256，挂 dag4blend | Blender 能打开、能看到 `File > Export > Dagor Engine (.dag)` | 插件加载无报错 |
| M2 参考 | 用现有 GRP/VROMFS 工具解一架 Su-27 的 `.dag`，Blender 导入，记录对象命名/材质槽/骨骼/UV | `work/su47/refs/su27-structure.md` | 能照着样例复刻命名 |
| M3 外形 | 按三视图建 LOD0 白模，坐标/原点/朝向按第 5 节 | `su_47.lod00.dag` | 三视图叠合误差可接受，重心在原点 |
| M4 成品网格 | LOD1–3、拆舵面/起落架、DM、材质 ID、UV、2048² 贴图 | 4 个 LOD + dm + 贴图 | AssetViewer2 里无报错 |
| M5 装配 | 照 `sample_i_185` 写 `.folder.blk`，daBuild 编译，放进 `content/pkg_local/res` + `resPacks.blk`，写 `gamedata/flightModels/su_47.blk` | `pkg_local_su_47.grp/.dxp.bin` | 任务里能刷出、能飞 |
| M6 接入 | 扩展 Mod API（新 unit + 独立 grp/dxp 注册），科技树/经济/武器/存档 | 可购买出战的模组包 | 机库、出战、重启保存 |

M0 不过，不要开始 M3 —— 这是上一轮已经定下的边界。

---

## 8. 风险清单

1. **DX12 pipeline 卡死**（最高优先级）：队列 3445 二十多分钟不动，不像“编译慢”，更像等待/死锁；同时只有 190MB 空闲物理内存。M0 就是专门验证这个的。
2. **新飞机没有“科技树入口”**：现有 Mod API 只接受“已存在载具的变体”，J-16 那条是有界骨骼补丁，不能冒充通用模型导入。M6 需要新接口（新 unit id + 独立 GRP/DXP 注册 + 冲突/回滚）。
3. **CDK 版本 vs 客户端版本**：CDK 是 2026-09，客户端 2.59.0.92；GRP2/DxP2 容器对了，不代表内部 shader/骨骼/动画数据全兼容 —— 只能靠 M0/M5 实测。
4. **资产合法性**：客户端里解出来的 Su-27 模型只能当参考，不能进成品；成品必须是自制或 CC BY 明确授权的原件。
5. **工作量**：LOD0 级别的 Su-47（前掠翼、鸭翼、双垂尾、双发、可动舵面）不是一两天的事；按白模→细节→贴图→LOD 拆分，保守估 1–2 周纯手工。

---

## 9. 需要你决定的 4 件事

1. **模型来源**：自建（推荐，授权干净）/ 用 Sketchfab CC BY 那两份当底模（需要你登录下载或给 API token）/ 买现成模型。
2. **首版能不能接受“没有起落架和舵面动画”**（方案 1）。能接受就先交付静态版，动画单列。
3. **现在要不要做 M0 原生显示复测**：需要你关掉游戏和启动器，用管理员 PowerShell 跑一条命令（脚本会自动装 5 个测试文件、切 DX11 低画质，退出后自动撤回）。
4. **Blender 装在哪**：建议 `work/su47/tooling/blender/`（便携解压，不动系统、不写注册表），约 1.5GB 解压后。

以上都不动手，等你点头。
