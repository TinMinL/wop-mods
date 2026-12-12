# WOP Mods 全局 AI 开发制导（`AGENTS.md`）

> **作者**：TinMinL ｜ **原创首发**：https://github.com/TinMinL/wop-mods ｜ **许可**：TinMinL NC-Copyleft v1.0（强制署名、严禁商用倒卖、二改再分发必须同协议强传染开源，详见 LICENSE 与 NOTICE.md）

**先定位再读文件。** 打开 [任务表](docs/AI按需检索目录.md#task-routing) 找一行，只读目标 README、开发记录状态卡及最后两轮。需要跨项目时再查 [总录的对应行](docs/wtomod开发记录.md#current)。不要递归读取整仓文档、源码或素材。新增目录请从上一级索引链接过去。

**整理首页时核对署名。** 在[作者与协作者](README.md#作者与协作者)中保留 TinMinL 和阿末（GSEMS）各自的代表工作与资料入口。新增协作项目时，详细清单放在子目录，首页只概括贡献。公开仓只链接已公开的资料。

**公开范围限源码和教学。** 保留作者、原仓、许可和第三方归属。不要提交个人归档、私人仓链接、成品、安装器、令牌或本机用户路径，不要发布模组 Release。

---

**分类约定** · 从零制作写进 [guides](docs/guides/README.md)，已有报错写进 [troubleshooting](docs/troubleshooting/README.md)，争议、AI 纠错和证据对照放在 [reviews](docs/reviews/README.md)。链接到原记录即可。移动代码先核对导入、构建收集规则、脚本工作目录和两仓的相对路径。

## 一、先认清世界观：目录边界与“过渡期管理器”定位

1. **两个长得像双胞胎的根目录，看错直接寄**：
   - **Git 公开源码与知识库仓（本仓 `TinMinL/wop-mods`）**：面向公开展示的全部教程、避坑文档、模组源码、脚本与 Blender 工程（不含私人协作包、本地盘符隐私路径及成品二进制）。
   - **外层工作区**：存放 `release\latest\` 成品 ZIP、工具与历史构建缓存等。
   - **内层正式游戏根（默认绝对只读）**：`0.9.6b`（最新主力客户端基线，如独立 `WOP0.9.6` 目录）、`WarThunderOffline_096`（`0.9.6`）、`WarThunderOffline_095+`（`0.9.5+`）、`WarThunderOffline`（`0.9.5`）——真正的 `WarThunderOffline.exe`、`client\`、`Mod\`、`Save\` 住在这里。**默认对内层正式目录保持只读敬畏，先在隔离沙箱跑通再谈正式安装！**
2. **重要前提：WOP 管理器 v1.6 只是临时过渡期工具**：
   - 当前使用的 **WOP 模组制作通用接口兼管理器 v1.6（Framework 1.2 / API 1）** 属于**临时过渡方案**——以后随时可能切换新管理器，或者直接等官方正式接口落地。
   - 因此，**写代码时把逻辑与数据（BLK、`.das`、`.nut`、`.blend`、纹理、`build.py`）和 v1.6 的打包壳彻底解耦**！别把核心玩法焊死在某个过渡期私有钩子上，哪天大搬家，你只需换一层打包脚本，不用把房子拆了重盖。

---

## 二、开发记录铁律：开工必翻旧账，收工必写新章

作者最讨厌两件事：一是 AI 不看前任踩过的坑直接一脚踩进去，二是干完活拍拍屁股不更新记录，留下一堆“薛定谔的进度”。

1. **按任务选择入口（严禁新会话全盘扫描所有 `.md`！）**：
   - **AI 按需检索总目录**：[docs/AI按需检索目录.md](docs/AI按需检索目录.md)（先定位模块与避坑症状，不要递归扫全盘 `.md`）
   - **跨项目才查全局总录**：[docs/wtomod开发记录.md](docs/wtomod开发记录.md)
   - **你要动的那条模组的 `开发记录.md`**：只读顶部「当前状态卡」（前 ~60 行）与文末近两轮改动（后 ~80 行）
   - **对应的实战避坑指南**：[docs/guides/README.md](docs/guides/README.md)（`0.9.6` / `0.9.5+` 适配、3D 模型、脚本兼容、过渡期 v1.6 接口全在里面）
2. **收工前必须做完这两步更新（缺一不可）**：
   - **刷新对应模组 `开发记录.md` 顶部的「当前状态卡」**：写清最新版本号、当前已验证到哪一步、还差什么没实测、最后更新日期。
   - **在文末追加本轮工作记录**：标明 **`日期 · AI 署名（如 AGY / Codex / DeepSeek）· 本轮主题`**，记清**改动了哪些文件、踩了什么坑、怎么修的、工具怎么调的、下一步怎么做**。
   - 如涉及新建模组或重大版本里程碑，同步更新全局总录 [docs/wtomod开发记录.md](docs/wtomod开发记录.md) 里的总览表与接力板。
3. **禁止“复制粘贴式增殖”**：严禁另起炉灶建 `开发记录2.md`、`新开发记录.md` 或把整段旧记录拷成副本！如果单份记录膨胀得像老太婆的裹脚布，把早期已结项阶段拆进 `docs/archive/`，主文件只留清爽的现行主线。

---

## 三、目录规整 & 严禁乱建文件夹 & Git 推包习惯

1. **别在盘里乱拉野文件夹**：
   - 源码统一归位到 `wop-mods/` 下对应板块：`mod-manager/`、`script-mods/`、`mods/<mod-name>/`、`docs/guides/`、`docs/player-guides/`、`docs/archive/`。
   - 如果开新模组，先在 `mods/` 下建一个语义清晰的 kebab-case 目录并带齐 `开发记录.md` + `README`，同时登记到 `docs/wtomod开发记录.md` 和根目录 `README.md`。
   - 临时测试沙箱（`manager-smoke/`、`manager-lab/`）、`dabuild-out/`、重复贴图和中间 `.blend1` **绝对不进 Git**，验证完顺手清掉，别再把 D 盘喂到爆红。
2. **Git 提交与公开边界**：
   - **源码进 Git**：只提交干净的源码、配置、小体积 `.blend`/参考图与 `.md` 文档，单文件严禁塞进几十上百 MB 的构建垃圾；提交后 `git push origin main` 到 `TinMinL/wop-mods`。
   - **成品留在本机**，公开仓不提供下载。记录版本、测试范围和复现条件即可。

---

## 四、证据分层、沙箱保命与真机红线

1. **不准拿“静态通过”冒充“游戏里能飞”**：
   - 汇报和写记录时，严格区分四个台阶：**① 静态单测 / `validate` 过检 → ② 独立沙箱装卸回读 → ③ 实机机库/试飞画面 → ④ `.clog` 日志逐行证据**。
   - 载具类模组按七关逐项标清状态：`已编译 / 已注册 / 已显示 / 可飞 / 武器 / 实战 / 存档`；没亲眼进游戏测过的，一律老老实实写“待实机验证”。
   - 需要用户上机复测时，给**最短复制即用命令 + 预期看到的画面 + `.clog` 排查关键字**，别让人家在游戏里瞎转悠。
2. **零污染 & 回滚底线**：
   - 正式 `Save/` 只读保护！实机测试启动命令统一用 `-DataDir` 指向内层 `work\` 下的隔离存档目录；**严禁把删除整个 `Save/` 当回滚手段**。
   - 清理带 Windows 目录联接（`mklink /J`）的沙箱前，必须先用 `cmd /c rmdir <联接路径>` 断开联接，严禁直接 `Remove-Item -Recurse` 或 `shutil.rmtree` 顺着联接把真实 `runtime\` 端了。
   - 两个管理员管理器（`ScriptModManager-Admin.cmd` 与 `WOPModManager-Admin.cmd`）**必须严格串行操作**（开完一个、彻底关闭后再开另一个），防止互抢 `resource-build.lock` 或撞坏 `base-aces` 哈希。
3. **只信 `2.61.0.11` 真实底稿**：
   - 一切 unit ID、武器 ID、模板、`wpcost`、补丁锚点以 `data/client-base/2.61.0.11/*.vromfs.bin`、`data/unit-catalog.json` 和最新 `.clog` 为准。**禁止读已过期的 `work/patches/`**，禁止在 `.das` 里写死 `aces.exe` 内存地址偏移。

---

## 五、工具调用速查（详细避坑直接翻手册）

- **详细避坑手册（按需选一份）**：
  - `WOP 0.9.6` 升级、`WTO-Launcher` 模组页、`overlay` 与适配清单 → [docs/guides/WOP-0.9.6-升级与模组安装差异及适配指南.md](docs/guides/WOP-0.9.6-升级与模组安装差异及适配指南.md)
  - `0.9.5 → 0.9.5+` 升级、`WtSynth`、Bug 1–7 与工具链 6 条工程避坑 → [docs/guides/WOP-0.9.5-升级0.9.5plus指南与常见Bug排雷手册.md](docs/guides/WOP-0.9.5-升级0.9.5plus指南与常见Bug排雷手册.md)
  - 模组管理器架构互鉴（`ModCompat` 防火墙 / `base-aces` 接力 / `resource-build.lock` 真锁 / ~40x 内存重封 / `wpcost` 单位合并） → [docs/guides/WOP模组管理器架构互鉴与排坑参考-ModCompat与统一工坊实践.md](docs/guides/WOP模组管理器架构互鉴与排坑参考-ModCompat与统一工坊实践.md)
  - 协作者阿末（`GSEMS`）载具排雷方法论与技术检索 → [docs/guides/协作者阿末-GSEMS-贡献与技术检索.md](docs/guides/协作者阿末-GSEMS-贡献与技术检索.md)
  - 脚本兼容、daScript/Quirrel/`blk-tool`/PS5.1/双管理器/ACL 权限全集 → [docs/guides/脚本模组跨版本与工具调用指南.md](docs/guides/脚本模组跨版本与工具调用指南.md)
  - Blender 4.5.16 + `dag4blend` + CDK `daBuild` + 2.61 骨骼/动画/坐标 NaN 排雷 → [docs/guides/2.61-原创3D模型与动画避坑手册.md](docs/guides/2.61-原创3D模型与动画避坑手册.md)
  - 零 3ds Max 用 Blender 做可动襟翼/起落架（含节点命名、`AnimTree` 参数与 `bpy` 铰链对齐） → [docs/guides/blender-aircraft-animation/README.md](docs/guides/blender-aircraft-animation/README.md)
  - 过渡期 v1.6 接口规范 → [docs/guides/wop-v1.6-transitional/README.md](docs/guides/wop-v1.6-transitional/README.md)
- **高频顺手命令**：
  - 标准 Python（跑测试与脚本工具）：`py -3.14 -B -X utf8 ...`
  - 客户端内置 Python（需调游戏运行时环境时）：`<GAME_ROOT>\runtime\python\python.exe -X utf8 ...`
  - 脚本模组升级只读体检：`py -3.14 -B -X utf8 script-mods/scriptmod.py --root <GAME_ROOT> check-compat <目录或ZIP>`
  - 解码最新游戏日志：`tools/decode_probe_logs.py --latest`
  - 写 `.ps1` 用 UTF-8 with BOM，字符串里用 `「`/`」` 别用中文弯引号 `“`/`”`，写完跑 PowerShell AST 解析自检。

---

## 六、文风约定：代码要死磕到底，人话别写得像说明书！

- **严谨区（绝不皮）**：代码本体、命令参数、文件路径、SHA256 哈希、数值参数、验收状态表和风险边界，必须 100% 精准、一字不差。
- **自由区（放飞灵性）**：写开发过程复盘、踩坑吐槽、工具调用心得、目录导览和交接寄语时，**请写得别致、生动、带点抽象小幽默和恰当玩梗**！把“为什么会踩这个坑”讲得像跟战友复盘刚打完的一把离谱残局，别动不动堆“综上所述、建议后续持续优化”那种 AI 八股味。

---

## 七、多 AI 交接协议与问候接口（收尾必走流程！）

每当一个阶段任务做完、或者你觉得该换更擅长某一块的模型（比如切给 Codex 精修代码/跑测试、切给 DeepSeek 拆数据、或者拉新会话继续）时，**收尾回复里必须主动问用户一句：“这棒要不要交接给其他 AI 继续？”**，并顺手给出下面这段可直接复制的交接卡片（没有交接需求就让用户跳过）：

```markdown
### 🤝 AI 接力交接卡（可直接喂给下一棒）
- **问候**：哟，下一棒的战友（Codex / DeepSeek / Claude / AGY）辛苦啦！这摊子我给你把工具和现场都收拾利索了，放心上号，别被 2.61 的 `~~` 转义和 NaN 接地坑咬到脚后跟～
- **先读入口**：`wop-mods/docs/AI按需检索目录.md` + `wop-mods/AGENTS.md` + `wop-mods/docs/wtomod开发记录.md` + `<对应模组开发记录.md>`（只读头尾）
- **本轮完成了啥**：<一句话 + 修改文件清单 + Git commit>
- **证据红线（别信错了）**：
  - 已验证：<静态单测 / 沙箱回读 / 实机 .clog 具体行号>
  - 未验证：<尚未上机或待测项目>
- **建议下一棒第一条动作**：<精确命令或只读检查项>
- **特别避坑**：<本轮新发现的坑或过渡期管理器注意事项>
```

---
*© 2026 TinMinL · 本作品采用 TinMinL 自定义「署名-非商业-强传染开源」许可证 v1.0（NC-Copyleft），仅限个人离线学习；必须署名、严禁商用倒卖，二改再分发必须同协议开源全部源码与文档。*
