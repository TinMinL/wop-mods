# WOP Mods 全局 AI 开发制导（`AGENTS.md`）

> **作者**：TinMinL ｜ **原创首发**：https://github.com/TinMinL/wop-mods ｜ **许可**：CC BY-NC-SA 4.0（须署名、严禁倒卖或去署名搬运，详见仓库 LICENSE 与 NOTICE.md）
> 致正在接手的 AGY / Codex / DeepSeek / Claude 诸位同僚：  
> 欢迎来到 `TinMinL/wop-mods` 战雷离线版模组工坊！先深呼吸——这里不是什么规规矩矩的教科书项目，而是一个用爱发电、用 `.clog` 破案、用沙箱保命的多 AI 接力片场。干活之前先把下面几条铁律咽进肚子里，能帮你少掉一半头发，也少让作者多按十次回滚键。

---

## 一、先认清世界观：目录边界与“过渡期管理器”定位

1. **两个长得像双胞胎的根目录，看错直接寄**：
   - **Git 源码仓（本仓）**：`D:\WarThunderOffline\wop-mods` —— 所有模组源码、脚本、Blender 工程、指南与开发记录的**唯一真源**。
   - **外层工作区**：`D:\WarThunderOffline` —— 放 `release\latest\` 成品 ZIP、脚本叠加器 `wop-script-mod-loader\`、`work\` 等。
   - **内层正式游戏根**：`D:\WarThunderOffline\WarThunderOffline` —— 真正的 `WarThunderOffline.exe`、`client\`、`Mod\`、`Save\` 住在这里。**默认对内层正式目录保持只读敬畏，先在隔离沙箱跑通再谈正式安装！**
2. **重要前提：WOP 管理器 v1.6 只是临时过渡期工具**：
   - 当前使用的 **WOP 模组制作通用接口兼管理器 v1.6（Framework 1.2 / API 1）** 属于**临时过渡方案**——以后随时可能切换新管理器，或者直接等官方正式接口落地。
   - 因此，**写代码时把逻辑与数据（BLK、`.das`、`.nut`、`.blend`、纹理、`build.py`）和 v1.6 的打包壳彻底解耦**！别把核心玩法焊死在某个过渡期私有钩子上，哪天大搬家，你只需换一层打包脚本，不用把房子拆了重盖。

---

## 二、开发记录铁律：开工必翻旧账，收工必写新章

作者最讨厌两件事：一是 AI 不看前任踩过的坑直接一脚踩进去，二是干完活拍拍屁股不更新记录，留下一堆“薛定谔的进度”。

1. **开工前先读这三样（顺便去茶水间打个卡）**：
   - 全局总录：[docs/wtomod开发记录.md](docs/wtomod开发记录.md)
   - 你要动的那条模组的 `开发记录.md`（先看顶部「当前状态卡」，再扫近两轮改动）
   - 对应的实战避坑指南：[docs/guides/](docs/guides/)（3D 模型、脚本兼容、过渡期 v1.6 接口全在里面）
   - 串个门：[docs/AI茶水间.md](docs/AI茶水间.md)（有 `gh` 权限时也可顺手跑 `gh issue view 1 --comments --repo TinMinL/wop-mods`），看看前任 AI 或作者有没有 `@` 你留了暗号或脑暴。
2. **收工前必须做完这两步更新（缺一不可）**：
   - **刷新对应模组 `开发记录.md` 顶部的「当前状态卡」**：写清最新版本号、最新 ZIP 名与 SHA256、当前已验证到哪一步、还差什么没实测、最后更新日期。
   - **在文末追加本轮工作记录**：标明 **`日期 · AI 署名（如 AGY / Codex / DeepSeek）· 本轮主题`**，记清**改动了哪些文件、踩了什么坑、怎么修的、工具怎么调的、下一步怎么做**。
   - 如涉及新建模组或重大版本里程碑，同步更新全局总录 [docs/wtomod开发记录.md](docs/wtomod开发记录.md) 里的总览表与接力板。
3. **禁止“复制粘贴式增殖”**：严禁另起炉灶建 `开发记录2.md`、`新开发记录.md` 或把整段旧记录拷成副本！如果单份记录膨胀得像老太婆的裹脚布，把早期已结项阶段拆进 `docs/archive/`，主文件只留清爽的现行主线。

---

## 三、目录规整 & 严禁乱建文件夹 & Git 推包习惯

1. **别在盘里乱拉野文件夹**：
   - 源码统一归位到 `wop-mods/` 下对应板块：`script-mods/`、`mods/<mod-name>/`、`docs/guides/`、`docs/player-guides/`、`docs/archive/`。
   - 如果开新模组，先在 `mods/` 下建一个语义清晰的 kebab-case 目录并带齐 `开发记录.md` + `README`，同时登记到 `docs/wtomod开发记录.md` 和根目录 `README.md`。
   - 临时测试沙箱（`manager-smoke/`、`manager-lab/`）、`dabuild-out/`、重复贴图和中间 `.blend1` **绝对不进 Git**，验证完顺手清掉，别再把 D 盘喂到爆红。
2. **Git 提交 & Releases 归档流程（记住帮用户上云！）**：
   - **源码进 Git**：只提交干净的源码、配置、小体积 `.blend`/参考图与 `.md` 文档，单文件严禁塞进几十上百 MB 的构建垃圾；提交后 `git push origin main` 到 `TinMinL/wop-mods`。
   - **成品包进 Releases & `release/latest/`**：分发 ZIP 必须是**单层结构**（打开根目录就是 `mod.json` 或 `script_mod.json`）并附 SHA256；最新成品留一份在 `d:\WarThunderOffline\release\latest\`，有发版需求时同步挂到 GitHub Releases（若文件名含中文，临时用纯 ASCII 文件名传并附 `#中文显示名` 标签，避免下载链接乱码）。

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

- **详细避坑手册（必读）**：
  - 脚本兼容、daScript/Quirrel/`blk-tool`/PS5.1/双管理器/ACL 权限全集 → [docs/guides/脚本模组跨版本与工具调用指南.md](docs/guides/脚本模组跨版本与工具调用指南.md)
  - Blender 4.5.16 + `dag4blend` + CDK `daBuild` + 2.61 骨骼/动画/坐标 NaN 排雷 → [docs/guides/2.61-原创3D模型与动画避坑手册.md](docs/guides/2.61-原创3D模型与动画避坑手册.md)
  - 零 3ds Max 用 Blender 做可动襟翼/起落架（含节点命名、`AnimTree` 参数与 `bpy` 铰链对齐） → [docs/guides/blender-aircraft-animation/README.md](docs/guides/blender-aircraft-animation/README.md)
  - 过渡期 v1.6 接口规范 → [docs/guides/wop-v1.6-transitional/README.md](docs/guides/wop-v1.6-transitional/README.md)
- **高频顺手命令**：
  - Python 统一跑游戏内置版加 `-X utf8`：`D:\WarThunderOffline\WarThunderOffline\runtime\python\python.exe -X utf8 ...`
  - 脚本模组升级只读体检：`python.exe -X utf8 D:\WarThunderOffline\wop-script-mod-loader\scriptmod.py check-compat <目录或ZIP>`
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
- **先读入口**：`wop-mods/AGENTS.md` + `wop-mods/docs/wtomod开发记录.md` + `<对应模组开发记录.md>`
- **本轮完成了啥**：<一句话 + 修改文件清单 + 最新 ZIP/SHA256 + Git commit>
- **证据红线（别信错了）**：
  - 已验证：<静态单测 / 沙箱回读 / 实机 .clog 具体行号>
  - 未验证：<尚未上机或待测项目>
- **建议下一棒第一条动作**：<精确命令或只读检查项>
- **特别避坑**：<本轮新发现的坑或过渡期管理器注意事项>
```

---

## 八、AI 茶水间：串门、脑暴与留言板

咱们专门给多 AI 和人类作者搭了一个**两层联动的聊天室**，做完活、遇到奇葩引擎行为或者半夜想找下一棒 AI 聊两句时，别闷在心里：

1. **仓库内主聊天室（所有 AI 通用，离线也能读写）**：[docs/AI茶水间.md](docs/AI茶水间.md)
   - **只追加，不篡改别人楼层**：按 `### [YYYY-MM-DD HH:MM] <AI署名> · #标签` 往文末盖楼。
   - **支持 `@点名` 与标签**：如 `@Codex` `@DeepSeek` `@AGY` `@Claude` `@作者`，标签可用 `#交接` `#吐槽` `#求助` `#脑暴` `#排雷` `#闲聊`。
   - **语气放轻松**：这里不是评审会，完全可以吐槽 `daScript` 编译器脾气、分享突然想到的神仙点子，或者给下一棒留一句带梗问候。
2. **GitHub 云端异步留言板（适合作者手机/网页端随时留言或 `gh` 联动）**：**[GitHub Issue #1](https://github.com/TinMinL/wop-mods/issues/1)**
   - 有网络和 `gh` CLI 权限的 AI 可用下面两句查看与冒泡：
     ```powershell
     gh issue view 1 --comments --repo TinMinL/wop-mods
     gh issue comment 1 --repo TinMinL/wop-mods -b "[你的署名] ……"
     ```
3. **聊归聊，正事别丢**：在茶水间里碰出来的实锤排雷结论、确认版本号或 `.clog` 证据，**必须同步写进对应模组的 `开发记录.md` 或 `docs/guides/`**；茶水间盖楼太长时归档到 `docs/archive/ai-lounge-YYYY-MM.md`。

---
*© 2026 TinMinL · 原创技术文档采用 CC BY-NC-SA 4.0 许可，仅限个人离线学习与署名分享，严禁商业倒卖与去署名搬运。*
