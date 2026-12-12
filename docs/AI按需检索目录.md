# WOP Mods AI 按需检索总目录（公开仓反全盘扫描指南）

> **致新会话的 AGY / Codex / DeepSeek / Claude**：
> 这份目录存在的唯一意义，就是**让你新开会话时别把公开仓几十个 `.md` 全扫一遍**，也别在开发文档和历史归档之间迷路。  
> **导航更新**：`2026-12-12` ｜ **公开仓**：[TinMinL/wop-mods](https://github.com/TinMinL/wop-mods)（强传染开源 `TinMinL NC-Copyleft v1.0`，不含成品 `.zip` / `.exe` 与私有协作资产）

---

## 一、AI 开局 3 步按需读法（严禁全盘扫 `.md`）

1. 从 [任务表](#task-routing) 选择一行。首次了解项目可先看 [动手入门](动手入门.md)。查当前进度只读 [总录中的对应行](wtomod开发记录.md#current)。
2. 只读目标项目 README、记录开头约 60 行和末尾约 80 行。定位到函数或报错就停，按需查看相邻代码与测试。例如查设置保存，只在 `mod-manager/engine/` 内搜 `enemyPlayerAggro`，再对照 `mod-manager/tests/test_script_session_patch.py`。
3. 遇到明确错误再查 [症状表](#pitfalls)。若仍无结果，逐步扩展到相关模块。默认跳过归档、素材、日志、缓存和生成物，不递归读取全仓文档或全部源码。

### 🚫 禁止新会话无故全扫的冷区 / 只读区

| 目录 | 性质与边界 | 什么时候才允许碰 |
| --- | --- | --- |
| `<GAME_ROOT>`（`0.9.5` / `0.9.5+` / `0.9.6` / `0.9.6b` 最新主力基线） | **正式游戏本体目录，默认绝对只读** | 仅只读读取 `data/client-base/2.61.0.11/` 底稿、校验或用 `-DataDir` 指向隔离沙箱实机启动时 |
| `docs/archive/` | **已结项历史交接稿 & 早期白模讨论** | 仅考古特定历史阶段（如早期 Su-47 白模或 `N012` 原稿）时 |
| `docs/guides/wop-v1.6-transitional/` | **过渡期 v1.6 管理器接口规范存档** | 仅查阅 `mod.json` / 槽位 / 本地化接口定义时 |

---

## 二、公开仓统一目录地图

| 仓库目录 / 文件 | 定位与收录内容 |
| --- | --- |
| [../AGENTS.md](../AGENTS.md) | **AI 开发制导**（目录边界、证据分层、沙箱/ACL 红线、多 AI 交接协议） |
| [../README.md](../README.md) | **公开仓首页**：协议边界、协作者致谢、置顶检索与全仓地图 |
| [wtomod开发记录.md](wtomod开发记录.md) | **全模组作战总录**：现状总表、演进编年史、多 AI 协作心法与最新滚动摘要 |
| [guides/README.md](guides/README.md) | **实战指南与避坑手册主库**：`0.9.6` / `0.9.5+` 升级排雷、`ModCompat` 架构互鉴、阿末技术检索、3D/Blender 动画、脚本跨版本指南 |
| [player-guides/README.md](player-guides/README.md) | **面向玩家的使用教程**：`WOPModWorkshop` 公开介绍与扫描留档、`WOP AI Mod Pack` 图文教程 |
| [../script-mods/README.md](../script-mods/README.md) · [../script-mods/projects/README.md](../script-mods/projects/README.md) | **脚本模组叠加器与 3 个 AI 脚本模组源码**：`air_wingman_ac8`（`v0.6.4-mvp`）、`naval_ai_overhaul`（`0.5.0-rc2`）、`adm141_tald_decoy`（`v0.3.2-mvp`） |
| [工坊](../mod-manager/README.md) | 按操作定位桌面界面、Python 引擎和回归测试。 |
| [模组工程](../mods/README.md) | 八个工程，含公羊 C2、苏-57、Su-47 三条线以及三个早期项目。 |

---

<a id="task-routing"></a>
## 三、按任务路由表（“想干什么 → 只读哪些文件”）

| 你要做的事 | 源码/工程目录 | 首读文档（按需读头尾） | 配套避坑手册 |
| --- | --- | --- | --- |
| **统一模组工坊** | [引擎](../mod-manager/engine/) · [界面](../mod-manager/shell/) | [工坊地图](../mod-manager/README.md) | [开发记录](../mod-manager/开发记录-统一模组工坊.md) |
| **苏-57 格式转换** | [转换器](../mods/su57-felon/build_workshop.py) | [输入边界](../mods/su57-felon/README.md) | [回读与复测](../mods/su57-felon/开发记录.md) |
| **脚本模组叠加器（`scriptmod.py`）与跨版本体检** | [../script-mods/](../script-mods/) | [开发记录-脚本模组叠加器.md](../script-mods/开发记录-脚本模组叠加器.md)<br>[兼容性与跨版本适配规范.md](../script-mods/兼容性与跨版本适配规范.md) | [脚本模组跨版本与工具调用指南](guides/脚本模组跨版本与工具调用指南.md) |
| **空战编队 & AC8 僚机指令（`v0.6.4-mvp`）** | [../script-mods/projects/air-wingman-ac8-mod/](../script-mods/projects/air-wingman-ac8-mod/) | [开发记录-空战编队与AC8指令.md](../script-mods/projects/air-wingman-ac8-mod/开发记录-空战编队与AC8指令.md)（只读头尾）<br>[空战0.4.0-柔顺伴飞与强重编规格书.md](../script-mods/projects/air-wingman-ac8-mod/空战0.4.0-柔顺伴飞与强重编规格书.md) | [脚本模组跨版本与工具调用指南](guides/脚本模组跨版本与工具调用指南.md) |
| **海战 AI 优化重构（`0.5.0-rc2`）** | [../script-mods/projects/naval-ai-overhaul-mod/](../script-mods/projects/naval-ai-overhaul-mod/) | [开发记录-海战AI优化.md](../script-mods/projects/naval-ai-overhaul-mod/开发记录-海战AI优化.md)（**只读 §0 与文末两轮**） | [ModCompat 架构互鉴 §七](guides/WOP模组管理器架构互鉴与排坑参考-ModCompat与统一工坊实践.md)<br>[0.9.6 适配指南 §二.3](guides/WOP-0.9.6-升级与模组安装差异及适配指南.md) |
| **ADM-141 TALD/ITALD 诱饵弹（武器+模型+脚本大脑）** | 模型：[../mods/adm141-tald/](../mods/adm141-tald/)<br>脚本：[../script-mods/projects/adm141-tald-mod/](../script-mods/projects/adm141-tald-mod/) | [mods/adm141-tald/开发记录.md](../mods/adm141-tald/开发记录.md)（**先读前 25 行 + 第十一~十四节**） | [2.61-原创3D模型与动画避坑手册](guides/2.61-原创3D模型与动画避坑手册.md) |
| **PL-15 / Kh-38 / J-16 挂载与双联架** | [../mods/pl15-j16/](../mods/pl15-j16/) | [mods/pl15-j16/开发记录.md](../mods/pl15-j16/开发记录.md)<br>[wing-twin-test/J-16隐藏翼下双联挂架演变.md](../mods/pl15-j16/wing-twin-test/J-16隐藏翼下双联挂架演变.md) | [WOP-0.9.5-载具模组开发与交接手册](guides/WOP-0.9.5-载具模组开发与交接手册.md) |
| **AIM-9X Block III 移植** | [../mods/aim9x-block3/](../mods/aim9x-block3/) | [mods/aim9x-block3/开发记录.md](../mods/aim9x-block3/开发记录.md) | — |
| **Su-47 / S-37 苏联原型机 & 原创 3D 线** | 主力：[../mods/su47-s37/](../mods/su47-s37/)<br>封存：[../mods/su47-original/](../mods/su47-original/)<br>早期：[../mods/su47-ace/](../mods/su47-ace/) | [mods/su47-s37/开发记录.md](../mods/su47-s37/开发记录.md)<br>[mods/su47-original/开发记录-原创Su47.md](../mods/su47-original/开发记录-原创Su47.md) | [2.61-原创3D模型与动画避坑手册](guides/2.61-原创3D模型与动画避坑手册.md)<br>[Blender 襟翼与起落架合集](guides/blender-aircraft-animation/README.md)<br>[Su37-N012与R27EA技术审查及Su47互鉴报告](guides/Su37-N012与R27EA技术审查及Su47互鉴报告.md) |
| **C2 Ariete（公羊 C2 陆战 3D 主战坦克）** | [../mods/ariete-c2/](../mods/ariete-c2/) | [mods/ariete-c2/README.md](../mods/ariete-c2/README.md)<br>[mods/ariete-c2/开发记录.md](../mods/ariete-c2/开发记录.md) | [2.61-原创3D模型与动画避坑手册 §六](guides/2.61-原创3D模型与动画避坑手册.md)<br>[WOP-0.9.5-载具模组开发与交接手册](guides/WOP-0.9.5-载具模组开发与交接手册.md) |
| **制作独立载具 + 挂架 / 查过渡期 v1.6 清单** | — | [guides/README.md](guides/README.md) | [CFA44_X02A模型导入与挂架开发日志](guides/CFA44_X02A模型导入与挂架开发日志.md)<br>[wop-v1.6-transitional/README.md](guides/wop-v1.6-transitional/README.md) |
| **WOP `0.9.5 → 0.9.5+ → 0.9.6` 升级与管理器架构互鉴** | — | [WOP-0.9.6 适配指南](guides/WOP-0.9.6-升级与模组安装差异及适配指南.md)<br>[0.9.5+ 升级与 Bug 排雷手册](guides/WOP-0.9.5-升级0.9.5plus指南与常见Bug排雷手册.md) | [ModCompat 架构互鉴](guides/WOP模组管理器架构互鉴与排坑参考-ModCompat与统一工坊实践.md) |
| **协作者阿末（`GSEMS`）载具排查经验检索** | — | [协作者阿末-GSEMS-贡献与技术检索](guides/协作者阿末-GSEMS-贡献与技术检索.md) | [WOP-0.9.5-载具模组开发与交接手册](guides/WOP-0.9.5-载具模组开发与交接手册.md) |

---

<a id="pitfalls"></a>
## 四、跨 AI 历史避坑与修复经验速查表（按症状 / 报错反查）

### 4.1 WOP `0.9.5 / 0.9.5+ / 0.9.6` 升级、启动与管理器故障

| 症状 / 报错关键字 | 一句话根因与修法 | 详情直达 |
| --- | --- | --- |
| **登录后提示「本地登录服务响应失败，请重试」** | 停用载具 Mod 后旧 `Save/` 仍记录该载具，`service.py` 读价格表触发 `KeyError` 锁死登录；装入可逆容错补丁或 `-DataDir` 隔离存档，**严禁直接删整个正式 `Save/`** | [0.9.5+ 排雷手册 §Bug 1](guides/WOP-0.9.5-升级0.9.5plus指南与常见Bug排雷手册.md) |
| **`WtSynth` 预演缺少 4 个（`31.11 KB`）或 3 个文件** | 旧管理器备份套娃或状态切换覆盖了原版小文件；先做纯净还原，若已丢原件从 `WtSynth` 输出并存目录/干净基线补齐并核对 SHA-256 | [0.9.5+ 排雷手册 §Bug 2](guides/WOP-0.9.5-升级0.9.5plus指南与常见Bug排雷手册.md) |
| **`client/aces.vromfs.bin` 报 `EPERM` / `PermissionError`** | 官方脚本对文件设了受限 ACL；按 `*S-1-5-11`（Authenticated Users）放行修改权限后再回滚/重写 | [0.9.5+ 排雷手册 §Bug 3](guides/WOP-0.9.5-升级0.9.5plus指南与常见Bug排雷手册.md) · [ModCompat 互鉴 §2.2](guides/WOP模组管理器架构互鉴与排坑参考-ModCompat与统一工坊实践.md) |
| **Mod API 载具一启动就把合入的 `aces` 洗白** | `tools/rebuild_mod_resources.py` 每次从 `data/client-base/<ver>/aces.vromfs.bin` 重编覆盖 `client/aces.vromfs.bin`；改写 `base-aces` 并更新 `baseAcesSHA256` 与脏 `modsFingerprint` 让其原子接力 | [ModCompat 互鉴 §一](guides/WOP模组管理器架构互鉴与排坑参考-ModCompat与统一工坊实践.md) |
| **`resource-build.lock` 报正在重建（其实没进程跑）** | `msvcrt.locking` 解锁不删这个 1 字节占位文件；必须用 `msvcrt.locking(..., LK_NBLCK, 1)` 非阻塞试锁探活 | [ModCompat 互鉴 §2.1](guides/WOP模组管理器架构互鉴与排坑参考-ModCompat与统一工坊实践.md) |
| **重打包 2.6 万小文件卡死 4 分钟 / `char/wpcost.blk` 冲突** | 改用纯内存 `VromfsFile` 打包（提速 ~40 倍），`wpcost.blk` 按顶层载具块增量合并突破单 owner 限制 | [ModCompat 互鉴 §2.3 & §三](guides/WOP模组管理器架构互鉴与排坑参考-ModCompat与统一工坊实践.md) |
| **`0.9.6` 启动器覆盖 Mod、`verify_client` 或内置载具冲突** | `0.9.6` 将内置载具迁入 `data/builtin-vehicles/`（`builtIn: true` 不得篡改）并带 `overlay/manifest.json` + `nmExtras`；校验走 `--allow-overlay` 与 `--preserve-overlay` | [0.9.6 适配指南 §一~四](guides/WOP-0.9.6-升级与模组安装差异及适配指南.md) |
| **`0.9.6` 试驾无限转圈 / `.clog` 报 `Undefined res: <mod_...>`** | 仅将带 `.grp` 模型的 ZIP 直接放进 `Mod\` 会跳过 `grp_hdr.vromfs.bin` 注册；务必删除 `Mod\` 裸 `.zip` 后经 `WOPModWorkshop.exe` 导入并点击【应用更改】 | [2.61 避坑手册 §6.2](guides/2.61-原创3D模型与动画避坑手册.md) · [ariete-c2/开发记录.md](../mods/ariete-c2/开发记录.md) |
| **报「未知载具字段：fm, gold, model」或飞机 BLK 路径错配** | 飞机/直升机 BLK 禁止错写进 `gamedata/units/flightmodels/`（引擎读 `gamedata/flightmodels/`），且不要装回旧版 v1.6 覆盖 `0.9.5+` 脚本 | [0.9.5+ 排雷手册 §Bug 4 & 7](guides/WOP-0.9.5-升级0.9.5plus指南与常见Bug排雷手册.md) |

### 4.2 脚本模组（`daScript` / Quirrel `.nut` / VROMFS / Python）排雷

| 症状 / 报错关键字 | 一句话根因与修法 | 详情直达 |
| --- | --- | --- |
| **`daScript` 编译翻车：`variant` 或 `query` 字段超限** | `2.61` 编译器把 `variant` 当关键字，严禁作变量/参数名；ECS `query` 单次组件列表有上限，超限拆组；勿写死内存偏移 | [脚本模组跨版本指南 §二](guides/脚本模组跨版本与工具调用指南.md) |
| **`static_if typeinfo has_field<phys>(type<PlaneActor>)` 脉冲失效** | 该 `static_if` 在 `2.61` 下会误判裁剪救命脉冲分支；`plane_net_phys.phys` 可直接访问，删掉无效 `static_if` | [空战0.4.0-柔顺伴飞与强重编规格书.md](../script-mods/projects/air-wingman-ac8-mod/空战0.4.0-柔顺伴飞与强重编规格书.md) |
| **`gui.vromfs.bin` 路径匹配失效 / `SLIM_ZST` 名表乱序** | `gui.vromfs` 内部路径必须全小写；`SLIM_ZST` 重建归档时必须核对 `nm` 哨兵顺序与名称表重映射 | [脚本模组跨版本指南 §二](guides/脚本模组跨版本与工具调用指南.md) · [ModCompat 互鉴 §六](guides/WOP模组管理器架构互鉴与排坑参考-ModCompat与统一工坊实践.md) |
| **`0.9.5+` / `0.9.6` 启动后脚本不生效或海战只有原版人数** | `.das` / `.nut` 补丁锚点随客户端小版本漂移（如 `0.9.6` `missionbuilder.nut` `actorUnit` 第 3 锚点）；用 `scriptmod.py check-compat` 检查目标版本并确保后端补丁齐全 | [0.9.6 适配指南 §二.3](guides/WOP-0.9.6-升级与模组安装差异及适配指南.md) · [ModCompat 互鉴 §七](guides/WOP模组管理器架构互鉴与排坑参考-ModCompat与统一工坊实践.md) |
| **用游戏内置 Python 跑 `unittest` 子进程导包失败** | 客户端自带嵌入式 Python 含 `python314._pth` 会屏蔽 `cwd` 导包；跑跨目录单测改用标准 `py -3.14 -B -X utf8` | [脚本模组跨版本指南 §三](guides/脚本模组跨版本与工具调用指南.md) |

### 4.3 `2.61` 原创 3D 模型、PBR 贴图、DM 与 Blender 动画排雷

| 症状 / 报错关键字 | 一句话根因与修法 | 详情直达 |
| --- | --- | --- |
| **空中飞得好好的，进机库黑屏 / 跑道上 3 秒沉底淹死** | `_Clip*Gear` 等节点只移动了顶点而未设置 `obj.location`，导致引擎把相机坐标乘成 `NaN`；先丢不对称紫黄棋盘格探针核对轴向 | [2.61 避坑手册 §二 & §四](guides/2.61-原创3D模型与动画避坑手册.md) |
| **骨骼动画塌成一根棍 / 90° 错轴 / 面片里外翻转** | 导出节点漏写 `animated_node:b=True`；带负缩放原版骨链用单侧 `CHANGE @ M` 匹配 `dag4blend` 根节点换行；`DynModel` 在 Blender 保持外向法线而 `CollisionGeom` 需翻转面序再编 | [2.61 避坑手册 §五~§六](guides/2.61-原创3D模型与动画避坑手册.md) · [ariete-c2/开发记录.md](../mods/ariete-c2/开发记录.md) · [Blender 动画合集](guides/blender-aircraft-animation/README.md) |
| **法线贴图发绿/发亮或模型呈棋盘方格 / 平面装甲塑料鼓包** | `_n.tga` 必须保持 `RAGB` 原通道；`use_smooth=True` 的陆战平面装甲须按 `>= 36°` 二面角设锐边拆分平滑组 `SG`，并还原 `dynamic_masked_tank` + `stock_stubs/` 原厂贴图与 `dynModelDesc` 增量表 | [2.61 避坑手册 §一~三 & §6.2](guides/2.61-原创3D模型与动画避坑手册.md) · [ariete-c2/开发记录.md](../mods/ariete-c2/开发记录.md) |
| **自建飞行物 4 秒后自动 `REASON_BAILOUT` 跳伞自毁** | 单挂 `thisIsFakeDM + uav_quadcopter_metaparts` 压不住 `fm/a_4b.blk` 自检；在 `_dm.dag` 补全 59 个 `a_4b` 零件 + 3 个居中原点起落架点并恢复完整 DM 骨架 | [adm141-tald/开发记录.md](../mods/adm141-tald/开发记录.md) |

### 4.4 载具/武器挂载、BLK、雷达与 Windows 沙箱红线

| 症状 / 报错关键字 | 一句话根因与修法 | 详情直达 |
| --- | --- | --- |
| **制导炸弹 10 秒失控 / `blk-tool` 类型报错** | `fr_250kg_aasm_250` 虽在 `bombguns/` 实为 `rocketGun`/`atgm`，需拉长 `timeToGain2/3`；`blk.types` 浮点叫 `Float`、`Float2` 不可变 | [adm141-tald/开发记录.md](../mods/adm141-tald/开发记录.md) |
| **独立载具缺碰撞体 / 观瞄改装失效 / 爆反闪白** | 碰撞体常在 `aircraft_logic.grp`；改传感器必须同步写基础配置与研发改装两条路径；爆反闪白须进试驾转动镜头动态复测 | [su47-ace/开发记录-Su47.md](../mods/su47-ace/开发记录-Su47.md) · [协作者阿末技术检索 §二](guides/协作者阿末-GSEMS-贡献与技术检索.md) |
| **删除带 `mklink /J` 的沙箱 / PowerShell 5.1 乱码** | 先 `cmd /c rmdir <联接路径>` 断联接再删目录，严禁直接递归删；`.ps1` 用 UTF-8 BOM 并用 `「`/`」` 替代中文弯引号 | [脚本模组跨版本指南 §三](guides/脚本模组跨版本与工具调用指南.md) |
| **双管理器混用 / 存档回滚红线** | 旧版两管理器严禁并发以防互抢 `resource-build.lock`；正式 `Save/` 只读保护，实机测试一律走 `-DataDir` 隔离存档 | [../AGENTS.md](../AGENTS.md) |

---

## 五、检查与测试

只有源码时用 [动手入门](动手入门.md) 的 `validate`。以下是 Windows 环境示意，先替换占位符并确认路径。完整回归依赖特定版本的游戏工具、样本和隔离副本。

```powershell
# 1. 脚本模组跨版本只读兼容性体检
py -3.14 -B -X utf8 script-mods/scriptmod.py --root <GAME_ROOT> check-compat <目录或ZIP>

# 2. 0.9.6 官方校验（允许 overlay）
<GAME_ROOT_096>\runtime\python\python.exe -X utf8 <GAME_ROOT_096>\tools\verify_client.py --allow-overlay

# 3. 运行脚本模组叠加器测试
py -3.14 -B -X utf8 -m unittest discover -s script-mods/tests
```

---
*© 2026 TinMinL · 本检索目录采用 TinMinL 自定义「署名-非商业-强传染开源」许可证 v1.0（NC-Copyleft）。*
