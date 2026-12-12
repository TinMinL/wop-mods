# 统一模组工坊 · WOPModWorkshop

[首页](../README.md) / 工坊源码 · [使用教程（1.1.0-beta）](使用教程.md) · [历次改动与验证](开发记录-统一模组工坊.md) · [详细介绍与安全说明](详细介绍与安全说明.txt)

**想弄懂原理，先读 [点下“应用更改”之后](../docs/guides/workshop/README.md)。** 只有 Python 也能在 [examples/](examples/) 跑 [三行菜单实验](../docs/guides/workshop/README.md#lab)。遇到运行错误请查 [启动与工坊排错](../docs/troubleshooting/startup.md)。

工坊把载具、脚本和社区归档放在同一个 Windows 桌面工具中管理。看界面先读 [图文资料](../docs/player-guides/WOPModWorkshop/README.md)。读代码可以从一个问题开始，例如“设置在哪儿保存？”

| 要追踪的行为 | 入口 | 对照 |
| --- | --- | --- |
| 点击按钮后如何调用引擎 | [窗口布局](shell/MainWindow.xaml) → [事件与进程调用](shell/Program.cs) → [命令入口](engine/manager.py) | [工坊集成测试](tests/test_unified_manager.py) |
| 工坊与游戏怎样共用设置 | [设置窗口](shell/ScriptSettingsWindow.cs) → [配置定义](engine/offline_settings.py) → [会话同步](engine/script_session_patch.py) | [会话测试](tests/test_script_session_patch.py) |
| 同一项目覆盖升级与撤回 | [社区归档](engine/community_archives.py) · [载具扩展](engine/overlay_vehicle_extras.py) | [覆盖升级测试](tests/test_package_updates.py) · [扩展测试](tests/test_vehicle_extras.py) |
| 定位失败原因 | [诊断](engine/diagnostics.py) · [平台文件保护](engine/platform_guard.py) | [管理器架构与案例](../docs/guides/WOP模组管理器架构互鉴与排坑参考-ModCompat与统一工坊实践.md) |

[engine/](engine/) 的 `scriptmod_core.py` 与 [脚本加载器](../script-mods/scriptmod.py) 应逐字节一致。[shell/](shell/) 是 C# / WPF 前端，[tests/](tests/) 中有测试和弹窗验证辅助脚本。

## 本地构建范围

在 Windows 上使用 64 位 .NET Framework 4.x 的 C# 编译器、WPF 和 PowerShell。从仓库根目录运行以下命令。先关闭正在使用的同名程序，并确认 `mod-manager/dist/` 和 `obj/` 中没有要保留的旧产物。

```powershell
.\mod-manager\build.ps1 -CopyToWorkspaceRoot:$false
```

[构建脚本](build.ps1) 把 Python 引擎嵌入 `mod-manager/dist/WOPModWorkshop.exe`。上面的开关避免额外覆盖仓库上一级的启动文件。运行时还要有离线客户端自带的 Python。部分测试需要对应版本的游戏副本、外部工具或本地样本，先看测试开头的路径和跳过条件。

Linux 上可先做 [独立脚本校验](../docs/动手入门.md)。工坊使用 Windows 专属的 `msvcrt`，该校验不覆盖桌面端。涉及游戏写入时只用隔离副本，保留正式存档。

© TinMinL · [原仓](https://github.com/TinMinL/wop-mods) · [许可](../LICENSE)
