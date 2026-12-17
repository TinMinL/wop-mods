# WOP 模组管理器架构互鉴与排坑参考（`ModCompat` 与统一工坊实践）

> **作者**：TinMinL ｜ **原创首发**：https://github.com/TinMinL/wop-mods ｜ **许可**：TinMinL NC-Copyleft v1.0（强制署名、严禁商业倒卖、二改再分发必须同协议强传染开源，详见 `LICENSE` 与 `NOTICE.md`）  
> **适用基线**：WOP `0.9.5` / `0.9.5+`（客户端 `2.61.0.11`）  
> **技术背景**：本手册整理自两手实战记录：一是旁路审查社区新管理器 **`ModCompat`（v0.1.3 / v0.1.4）** 源码与实测报告后整理的排坑参考，二是作者在打造 `0.9.5+` 统一模组工坊并跑通沙盒实测后，从 `ModCompat` 设计中反向吸收的四条高价值防御经验。  
> **本页重点**：拿社区 `ModCompat` 管理器与本仓统一工坊对照排雷，拆解 4 条可直接抄作业的工程防御规则（非阻塞文件锁探针、`base-aces` 接力、`VROMFS`（虚拟只读文件系统）内存打包与 `wpcost` 分块合并）。

---

## 一、核心卡点：Mod API 启动重建洗白 `client/aces.vromfs.bin`（无需改启动器、无需二次重启）

**把 `aces` 增量改动写进基准档案 `base-aces` 而非覆盖客户端成品，就能顺着官方重建接力一次合入所有载具与脚本且不触发二次洗白。**

### 1.1 为什么刚合并完的 `aces` 进游戏就没了？
官方 `tools/rebuild_mod_resources.py` 并不是拿着现有的 `client/aces.vromfs.bin` 做增量叠加，而是每次都会从 **`data/client-build.json` → `resourceBuild.baseAcesArchive`（即 `data/client-base/2.61.0.11/aces.vromfs.bin`）** 出发，把 `Mod/` 包重新编译到顶上，然后整份覆盖 `client/aces.vromfs.bin`。

如果管理器直接把归档成员合进 `client/aces.vromfs.bin`，只要当前启用了任意 Mod API 包（尤其是 `0.9.5+` 默认自带常驻的内置载具 `m1agds` 和 `zbd100`），一启动就会被重建过程洗回原样。

### 1.2 实测验证过的零改启动器解法：改 `base-aces`，让 Mod API 叠在上面
把需要打进 `aces` 的归档成员合并 / 文本补丁 / BLK 追加，**写到 `data/client-base/<clientVersion>/aces.vromfs.bin` 上，而不是硬写死 `client/aces.vromfs.bin`**：

1. **首次只读锁定原版底座**：先把纯净的 `data/client-base/<ver>/aces.vromfs.bin` 与原版 `client/aces.vromfs.bin`（连同它当时的 `modsFingerprint` 和 `baseAcesSHA256`）分别保存为只读基线，后续绝不覆盖最早原版；
2. **合并写入 `base-aces`**：从只读基线 `base-aces` 解包并合并成员，写入 `data/client-base/<ver>/aces.vromfs.bin`，同步更新 `data/client-build.json` 里的 `resourceBuild.baseAcesSHA256`；
3. **一次原子接力完成 `client/aces.vromfs.bin`**：
   - 将 `data/client-build.json` 的 `modsFingerprint` 临时置为脏标记（例如 `"pending"`），让 `prepare_mods.py` + `rebuild_mod_resources.py`（或内存等价实现）**从新的 `base-aces` 自动重编一次 `client/aces.vromfs.bin`**；
   - 启动器启动检查时看到 `modsFingerprint` 已经与 `work/mod-runtime/registry.json` 一致，就不会再次触发重建，既保住了归档合并内容，也保住了所有 Mod API 载具；
4. **回滚直接秒还原**：恢复只读锁定的 `base-aces` 与原版 `client/aces.vromfs.bin`（配合恢复 `baseAcesSHA256`、`acesSHA256`、`modsFingerprint`），无需重新解封大档案，也能和官方 `WtSynth` 增量升级校验保持逐字节一致。

---

## 二、彻底治好 `resource-build.lock` 误判、ACL 回滚与重打包慢病

**用非阻塞试锁取代猜时间、按 `*S-1-5-11` 放行回滚权限并改成纯内存重排 `VROMFS`，能同时去掉假死锁、权限报错和几分钟卡顿。**

### 2.1 `resource-build.lock` 假陈旧锁的真相（别按文件存在 / `mtime` 猜）
官方 `tools/rebuild_mod_resources.py` 用的是 Windows 非阻塞文件锁：

```python
msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
```

关键暗坑在于：**`msvcrt.locking` 解锁或进程退出时并不会删除 `work/mod-runtime/resource-build.lock` 这个 1 字节占位文件**。如果部署前守卫只检查 `lock_path.exists()`，就会把“正常遗留的空文件”当成陈旧锁误报拒绝。

**正确探针**：直接用非阻塞模式试锁 1 字节，能锁上立刻放掉就说明绝对没人在重建（比拍脑袋猜 `mtime > 10 分钟` 精准得多）：

```python
import msvcrt

def is_resource_build_busy(lock_path) -> bool:
    if not lock_path.is_file():
        return False
    with lock_path.open("r+b") as stream:
        stream.seek(0)
        try:
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            return True  # 真有另一个 rebuild 进程正在持锁写入
        msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
        return False
```

### 2.2 ACL 权限锁导致回滚 `PermissionError` / `EPERM`
官方 `backend/mod_loader.py` 在 `prepare()` 里其实给出了一条现成解法（对当前已登录用户组 `*S-1-5-11` 放行修改权限）：

```text
icacls "<路径>" /grant *S-1-5-11:(M) /C
```

对目录 `work/mod-runtime/assets` 则需要带上继承标志 `icacls "<目录>" /grant *S-1-5-11:(OI)(CI)M /T /C`。如果在未提权状态下捕获 `PermissionError`，可按此策略在 UAC 提权后一键修复并解锁残留的空 `resource-build.lock`。

### 2.3 纯内存 VROMFS 重打包（告别 26,080 个小文件磁盘假死，提速 ~40 倍）
官方 `rebuild_mod_resources.py` 会把 `aces.vromfs.bin` 里约 **2.6 万个 `.blk` 小文件** 全部解包落盘到临时目录，在 Windows NTFS + Defender 下单次打包动辄卡 **3～4 分钟**。

实际上 `vromfs.bin` 的二进制索引结构非常规整（`VromfsFile.pack_into(extended=False, packed=True)` 的纯内存等价拼装只需 **2 秒左右**，完成后照样用 `BinFile` + `VromfsFile.digests_table()` 做 100% SHA-1 往返校验）：

```python
def pack_vromfs_in_memory(members: dict[str, bytes]) -> bytes:
    ordered = sorted(
        members.keys(),
        key=lambda rel: b"\xff?nm" if rel == "nm" else rel.encode("utf-8"),
    )
    count = len(ordered)
    names_info_off = 0x20
    names_info_len = ((count * 8) + 15) & ~15
    names_data_off = names_info_off + names_info_len

    names_buf = bytearray()
    name_offsets = []
    for rel in ordered:
        name_offsets.append(names_data_off + len(names_buf))
        names_buf.extend(b"\xff?nm\x00" if rel == "nm" else (rel.encode("utf-8") + b"\x00"))
    names_buf.extend(b"\x00" * ((-len(names_buf)) & 15))

    data_info_off = names_data_off + len(names_buf)
    data_off = data_info_off + count * 16
    data_info_buf = bytearray(count * 16)
    data_chunks = []
    cur = data_off
    for idx, rel in enumerate(ordered):
        payload = members[rel]
        size = len(payload)
        struct.pack_into("<II", data_info_buf, idx * 16, cur, size)
        data_chunks.append(payload)
        pad = (-size) & 15
        if pad:
            data_chunks.append(b"\x00" * pad)
        cur += size + pad

    names_hdr = struct.pack("<II8x", names_info_off, count)
    data_hdr = struct.pack("<II8x", data_info_off, count)
    names_info_buf = bytearray(names_info_len)
    for idx, off in enumerate(name_offsets):
        struct.pack_into("<Q", names_info_buf, idx * 8, off)

    return b"".join([names_hdr, data_hdr, bytes(names_info_buf), bytes(names_buf), bytes(data_info_buf), *data_chunks])
```

打包后再调 `BinFile.pack_into(io.BytesIO(raw), out_stream, PlatformType.PC, version_tuple, True, True, len(raw))` 并在末尾追加基线原包的 256 字节尾签即可（注意 `lang.vromfs.bin` 用的是 `packed.meta.extra`）。实测跑 `aces`、`char`、`lang`、`game`、`gui` 五大档案均与磁盘拆解逐字节兼容。

---

## 三、突破 `char/wpcost.blk` 单 Owner 限制：按顶层载具块自动合并

**拆解到单个载具顶层块后再深拷贝合并并写出内嵌名表的 `FAT_ZST`，能让多个挂载或经济包共存且互不干扰。**

很多挂载/经济模组只是各自改了自己对应的几架飞机（例如 A 包只改 `f_14b`/`fa_18c_late`，B 包只改 `f_16c_block_50`，C 包只改 `j_16`），如果一刀切整表互斥就会把明明毫无关系的模组全拦死。调用游戏自带 `tools/` 里的编解码器即可实现**无损按载具单位块合并**：

1. **兼容读入不同 BLK 编码**：
   - 基线 `char/wpcost.blk` 常见为 `SLIM_ZST`（首字节 `0x04`/`0x05`，需传 `char` 归档的 `arc.nm` 与 `arc.dctx` 给 `compose_partial_slim_zst`）；
   - 社区模组产物常见为内嵌名表的 `FAT` / `FAT_ZST`（首字节 `0x01` 走 `compose_partial_fat`，`0x02` 走 `compose_partial_fat_zst`）。
2. **求差异载具键并按 `(wpcost_sha, base_char_sha)` 缓存**：
   - 逐一比对顶层键（约 3,472 个，首次解析约十余秒，缓存进 JSON 后扫描只要毫秒级），算出每个包的 `changedKeys` / `addedKeys` / `removedKeys`；
   - **冲突判据精准到单个载具**：两个包真正改动同一架飞机时才明确拦下报错；如果不重叠，就把各自改动的顶层块 `copy.deepcopy` 嫁接到基线 `DictSection` 上。
3. **写回 `FAT_ZST`（免碰外部 `nm` 名表）**：
   - 改用 `blk.binary.serialize_fat_zst(merged_section, ZstdCompressor(), out_stream)`（自带首字节 `0x02` 与内嵌名表，**不需要去动 `char.vromfs.bin` 的外部 `nm`**），写完再 `compose_partial_fat_zst` 回读校验合并块一致性。

---

## 四、适配 `WOP 0.9.5+`（内置 `m1agds`/`zbd100`/三时代步兵版）必踩三颗暗雷

**兼容 `0.9.5+` 要同时防住旧存档 `KeyError` 断登、飞机 BLK 路径错拼和有序块折叠这三颗隐形地雷。**

1. **暗雷 #1：卸载或停用过载具 Mod 的存档，回滚后登不进游戏**
   - 只要玩家存档 `ownedUnits` 里残留着曾买过的 Mod 载具 ID，`0.9.5+` 原版 `backend/service.py` 会在 `_is_owned`、`_sync_linked_units`、`_rank_available` 三处对 `self.catalog[name]` 做无保护下标访问，立刻抛 `KeyError` 炸断登录（详细代码见 [WOP-0.9.5-升级0.9.5plus指南与常见Bug排雷手册.md](WOP-0.9.5-升级0.9.5plus指南与常见Bug排雷手册.md#bug-1登录后提示本地登录服务响应失败请重试)）。
   - **设计建议**：将“停用全部模组（保留这 3 处容错以正常进游戏）”与“完全还原纯净原版（连带撤回这 3 处以通过 `WtSynth` 官方补丁校验）”拆为两档功能，且**绝对不要通过删 `Save/` 规避问题**。
2. **暗雷 #2：`backend/mod_loader.py` 原生自带一条飞机 BLK 路径上游 Bug**
   - `0.9.5` 与 `0.9.5+` 原版 `backend/mod_loader.py` 统一把单位 BLK 拼成 `gamedata/units/{family}/{name}.blk`，陆战 `tankmodels` 蒙混过关，飞机 `flightmodels` 却落到错误路径，导致游戏报 `BLK not found`。修复逻辑必须分流：
     ```python
     if family == "flightmodels":
         target = f"gamedata/flightmodels/{name}.blk"
         base_path = f"gamedata/flightmodels/{base}.blk"
     else:
         target = f"gamedata/units/{family}/{name}.blk"
         base_path = f"gamedata/units/{family}/{base}.blk"
     ```
3. **暗雷 #3：`ailist.blk` / `units.blk` 的有序追加与 `gui` 免费声明红线**
   - 修改 `gamedata/ai/ailist.blk` 等存在大量同名块的二进制 BLK 时，不能用 `DictSection`（会折叠重排同键名导致 AI 行为异常），必须用有序树结构做 `append` 合并；
   - 改动 `gui.vromfs.bin` 时记住两条死线：所有成员路径全小写，且每次打包前调用游戏自带 `tools/free_notice_policy.py` 校验，确保不破坏免费声明模板。

---

## 五、方言识别边界与客户端 GUI 打包可移植性建议

- **方言拦截边界（`detect_dialect` / `dialectBlock`）**：当前过渡期 `v1.6/v1.7`（`gold`/`fm`/`weaponPresets`/`loadouts`/`assets`/`localization`）与 `script_mod.json`（脚本叠加器规范）各有清晰结构；保留方言识别并在不支持路径明确拦截（而非静默无效果）是负责任的做法。若要做全量兼容，按「只增量修补必需点、绝不覆写 `0.9.5+` 步兵/通行证/动态 BR 核心模块」的边界接入即可平稳共存。
- **Windows 端打包可移植性**：避免在构建脚本中硬编码第三方软件目录下的 `WebView2*.dll`（换机器或对方升级就会失联）。推荐改用固定本地依赖包，或直接上系统自带的 **`.NET Framework 4.x` 原生 WPF**（直接调 `csc.exe` 编成 ~150 KB 单文件 EXE，零外置 DLL、免起本地 HTTP 服务端口）。

---

## 六、反向互鉴精华：从审查 `ModCompat` 学到的 4 条防御型机制

好的设计永远是双向互学的。检查 `ModCompat v0.1.3 / v0.1.4` 时，这四套防翻车思想非常值得任何 WOP 模组管理器抄进底座：

1. **按“是否触碰平台独占核心文件”做防火墙，而不只傻看版本号**
   - 社区野包经常整夹带私有修改的 `client/` 或 `data/` 一起打包。安装前扫描归档路径，直接对三档分级处理：
     - **硬拦截**：`backend/service.py`、`client/win64/aces.exe`、`client/win64/*.dll`、`gui/offline/free_notice.tpl`、`scripts/offline/settings.nut`、`data/match-maps/*`、`data/mode-worlds/*`、`data/great-war/*`（一旦被野包盖掉，对局、免费声明或个人档案必炸）；
     - **自动无害剥离**：如打包者误带上来的 `data/client-build.json`；
     - **显式软告警**：`backend/*.py`、`data/ai-*.json`，允许高阶排查但明确提醒风险。
2. **VROMFS 打包后结构自检（防嵌套归档 + 防 `nm` 重排）**
   - 封包完毕后不仅要比对 SHA-1 摘要，还要再加四道结构门禁：
     - 归档内不允许出现任何 `*.vromfs.bin`（彻底拦截错误打包导致的嵌套归档炸弹）；
     - 成员路径全部小写，且严格符合 VROMFS 排序规则（`nm` 必须排在末尾 `\xff?nm`）；
     - 若带外置 `nm` 表，**只允许 append-only 尾部追加新字符串，严禁重排或截断原有基线 `nm` 索引**（否则原版所有 `SLIM_ZST` 文件字符串编号集体错位）。
3. **跨模组合并时的 `SLIM_ZST`（`0x04`/`0x05`）`nm` 槽位无损重映射**
   - 如果多个载具/挂载模组各自用不同的局部 `nm` 追加顺序编译了自己的 `SLIM_ZST`（`0x04`/`0x05`）二进制 BLK，合并进同一个 `aces.vromfs.bin` 时不能直接硬塞字节流！
   - 必须把每个模组 `BlockCon` 里超出基线长度的 `param.name_id`、`block.name_id` 以及 `Str` 类型对应的 `TaggedOffset(tag=1)` 索引，精确重映射到合并后全局 `nm` 表的新槽位，并用 `compose_partial_slim_zst` 做一次往返解码校验。
4. **安全社区归档成员 diff 隔离叠加**
   - 对既不是 Mod API 包、也不是 `script_mod.json` 的普通社区散装包（例如带松散 `gamedata/`、`game/*.das`、`scripts/*.nut` 或合法增量 `aces`/`game`/`gui` VROMFS 的包），先过上面第 1、2 条防火墙，再作为“社区归档成员 diff 层”在 Mod API 重建前有序叠到 `base-aces` / `game` / `gui`，停用即一键复原基线，实现野包与规范模组共存。

<a id="naval-workshop"></a>

## 七、工坊显示已启用，海战仍只开出原版人数

**2026-12-03 · 6.2a极高 · 海战 0.4.1-mvp 联调记录**

1. **先核对玩家真正打开的 EXE。** 首次排查发现发布目录里的工坊已有第五项海战编制补丁，启动入口却仍指向旧版。两者当时分别是 202,240 和 199,168 字节。发布时先把新 EXE 写入暂存文件，再原子替换启动入口，最后逐字节或按 SHA-256 比对。文件长度相同也可能来自两次不同的构建。已经打开的旧窗口继续运行旧代码，验证时从平时使用的入口重新启动。
2. **补丁缺失也要点亮「应用更改」。** 仅比较模组开关，会把“名单没变、必要补丁缺失”的状态显示为就绪。工坊现在把扫描结果 `patches.allPatched=false` 也算作待应用，并显示「兼容补丁待补齐」。回归时把一个已启用的测试模组留在原位，只撤掉海战补丁，再用同一份启用清单执行应用，检查补丁是否补齐。
3. **从启动到回滚做一次完整对照。** 在两个版本的隔离副本中，重复应用应保留最早的原版备份。开一场普通海战，核对报名人数、一个新增 AI 的重生和结算，再完整回滚比对档案。根目录 EXE 的两次启动自检均退出 0，工坊回归共 8/8。游戏内计分板和新客户端日志仍待核对。[海战实测与复测步骤](../../script-mods/projects/naval-ai-overhaul-mod/开发记录-海战AI优化.md#fleet-review-041)

---
*© 2026 TinMinL · 本作品采用 TinMinL 自定义「署名-非商业-强传染开源」许可证 v1.0（NC-Copyleft），仅限个人离线学习；必须署名、严禁商用倒卖，二改再分发必须同协议开源全部源码与文档。*
