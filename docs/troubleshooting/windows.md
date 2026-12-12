# 排错 · Windows 与隔离环境

[按症状返回](README.md) · [隔离环境约定](../../AGENTS.md)

| 红线场景 | 正确操作 |
| --- | --- |
| **删除带目录联接（`mklink /J`）的沙箱** | 先用 `cmd /c rmdir <联接路径>` 断开联接，**严禁直接 `Remove-Item -Recurse` 或 `shutil.rmtree` 顺着联接把真实 `runtime\` 端掉** |
| **PowerShell 5.1 写中文脚本** | 统一保存为 **UTF-8 with BOM**；字符串内用 `「`/`」` 替代中文弯引号 `“`/`”`，写完先跑 PS AST 解析自检 |
| **旧过渡管理器与脚本管理器混用** | `ScriptModManager-Admin.cmd` 与 `WOPModManager-Admin.cmd` **严禁并发**，防止互抢 `resource-build.lock` 或撞坏 `base-aces` 哈希（新版推荐直接用 `WOPModWorkshop.exe`） |
| **真机启动与存档回滚** | 正式 `Save/` 只读保护，实机测试一律通过 `-DataDir` 指向隔离存档目录 |

---
*© 2026 TinMinL · 本作品采用 TinMinL 自定义「署名-非商业-强传染开源」许可证 v1.0（NC-Copyleft），仅限个人离线学习；必须署名、严禁商用倒卖，二改再分发必须同协议开源全部源码与文档。*
