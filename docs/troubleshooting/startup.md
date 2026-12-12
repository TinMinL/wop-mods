# 排错 · 升级、启动与工坊

[按症状返回](README.md) · [工坊原理](../guides/workshop/README.md) · [0.9.6 版本差异](../guides/WOP-0.9.6-升级与模组安装差异及适配指南.md)

| 症状 / 报错关键字 | 一句话根因与修法 | 详情直达 |
| --- | --- | --- |
| **登录后提示「本地登录服务响应失败，请重试」** | 停用载具 Mod 后旧 `Save/` 仍记录该载具，`service.py` 读价格表触发 `KeyError` 锁死登录；装入可逆容错补丁或 `-DataDir` 隔离存档，**严禁直接删整个正式 `Save/`** | [0.9.5+ 排雷手册 §Bug 1](../guides/WOP-0.9.5-升级0.9.5plus指南与常见Bug排雷手册.md) |
| **`WtSynth` 预演缺少 4 个（`31.11 KB`）或 3 个文件** | 旧管理器备份套娃或状态切换覆盖了原版小文件；先做纯净还原，若已丢原件从 `WtSynth` 输出并存目录/干净基线补齐并核对 SHA-256 | [0.9.5+ 排雷手册 §Bug 2](../guides/WOP-0.9.5-升级0.9.5plus指南与常见Bug排雷手册.md) |
| **`client/aces.vromfs.bin` 报 `EPERM` / `PermissionError`** | 官方脚本对文件设了受限 ACL；按 `*S-1-5-11`（Authenticated Users）放行修改权限后再回滚/重写 | [0.9.5+ 排雷手册 §Bug 3](../guides/WOP-0.9.5-升级0.9.5plus指南与常见Bug排雷手册.md) · [ModCompat 互鉴 §2.2](../guides/WOP模组管理器架构互鉴与排坑参考-ModCompat与统一工坊实践.md) |
| **Mod API 载具一启动就把合入的 `aces` 洗白** | `tools/rebuild_mod_resources.py` 每次从 `data/client-base/<ver>/aces.vromfs.bin` 重编覆盖 `client/aces.vromfs.bin`；改写 `base-aces` 并更新 `baseAcesSHA256` 与脏 `modsFingerprint` 让其原子接力 | [ModCompat 互鉴 §一](../guides/WOP模组管理器架构互鉴与排坑参考-ModCompat与统一工坊实践.md) |
| **`resource-build.lock` 报正在重建（其实没进程跑）** | `msvcrt.locking` 解锁不删这个 1 字节占位文件；必须用 `msvcrt.locking(..., LK_NBLCK, 1)` 非阻塞试锁探活 | [ModCompat 互鉴 §2.1](../guides/WOP模组管理器架构互鉴与排坑参考-ModCompat与统一工坊实践.md) |
| **重打包 2.6 万小文件卡死 4 分钟 / `char/wpcost.blk` 冲突** | 改用纯内存 `VromfsFile` 打包（提速 ~40 倍），`wpcost.blk` 按顶层载具块增量合并突破单 owner 限制 | [ModCompat 互鉴 §2.3 & §三](../guides/WOP模组管理器架构互鉴与排坑参考-ModCompat与统一工坊实践.md) |
| **`0.9.6` 启动器覆盖 Mod、`verify_client` 或内置载具冲突** | `0.9.6` 将内置载具迁入 `data/builtin-vehicles/`（`builtIn: true` 不得篡改）并带 `overlay/manifest.json` + `nmExtras`；校验走 `--allow-overlay` 与 `--preserve-overlay` | [0.9.6 适配指南 §一~四](../guides/WOP-0.9.6-升级与模组安装差异及适配指南.md) |
| **`0.9.6` 试驾无限转圈 / `.clog` 报 `Undefined res: <mod_...>`** | 仅将带 `.grp` 模型的 ZIP 直接放进 `Mod\` 会跳过 `grp_hdr.vromfs.bin` 注册；先在隔离副本中把原 ZIP 移到备份目录，再用工坊导入并点击“应用更改” | [2.61 避坑手册 §6.2](../guides/2.61-原创3D模型与动画避坑手册.md) · [ariete-c2/开发记录.md](../../mods/ariete-c2/开发记录.md) |
| **工坊已更新但玩家跑的还是旧版 / 补丁漏装** | 先算实际启动 EXE 的 SHA-256（旧窗口占用时原映像仍在内存）；区分“模组启用列表”和“后端补丁齐全（`patches.allPatched`）”，同编号包升级须原子替换 | [开发记录-统一模组工坊.md](../../mod-manager/开发记录-统一模组工坊.md) |
| **沙盒回读报 `IndexError` / `mod.json["names"]` 没进 `nm`** | 检查客户端 `tools/rebuild_mod_resources.py` 是否退回旧版未保留 `framework 1.2` 的 `nm` 写入补丁 | [mods/adm141-tald/开发记录.md](../../mods/adm141-tald/开发记录.md) |
| **报「未知载具字段：fm, gold, model」或飞机 BLK 路径错配** | 飞机/直升机 BLK 禁止错写进 `gamedata/units/flightmodels/`（引擎读 `gamedata/flightmodels/`），且不要装回旧版 v1.6 覆盖 `0.9.5+` 脚本 | [0.9.5+ 排雷手册 §Bug 4 & 7](../guides/WOP-0.9.5-升级0.9.5plus指南与常见Bug排雷手册.md) |

---
*© 2026 TinMinL · 本作品采用 TinMinL 自定义「署名-非商业-强传染开源」许可证 v1.0（NC-Copyleft），仅限个人离线学习；必须署名、严禁商用倒卖，二改再分发必须同协议开源全部源码与文档。*
