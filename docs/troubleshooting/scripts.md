# 排错 · 脚本与资源档案

[按症状返回](README.md) · [跨版本规范](../../script-mods/兼容性与跨版本适配规范.md) · [文本补丁实验](../guides/workshop/README.md#lab)

## 先看失败发生在哪一步

| 现象 | 下一步 |
| --- | --- |
| 找不到 `script_mod.json` | 核对 [入门示例](../动手入门.md) 的目录层级。 |
| `validate` 成功，但报锚点未能唯一匹配 | 看候选次数。0 表示没找到，2 表示找到了两处。先核对客户端版本和目标文件，保留原始基线。见 [小实验](../guides/workshop/README.md#lab)。 |
| Linux 导入 `msvcrt` 失败，或测试缺 `free_notice_policy.py` | 前者需要 Windows，后者需要游戏自带工具。没有对应环境时可以做清单检查，另行记录未执行的集成测试。 |

## 历史案例

| 症状 / 报错关键字 | 一句话根因与修法 | 详情直达 |
| --- | --- | --- |
| **`daScript` 编译翻车：`variant` 或 `query` 字段超限** | `2.61` 编译器把 `variant` 当关键字，严禁作变量/参数名；ECS `query` 单次组件列表有上限，超限拆组；勿写死内存偏移 | [脚本模组跨版本指南 §二](../guides/脚本模组跨版本与工具调用指南.md) |
| **`static_if typeinfo has_field<phys>(type<PlaneActor>)` 脉冲失效** | 该 `static_if` 在 `2.61` 下会误判裁剪救命脉冲分支；`plane_net_phys.phys` 可直接访问，删掉无效 `static_if` | [空战0.4.0-柔顺伴飞与强重编规格书.md](../../script-mods/projects/air-wingman-ac8-mod/空战0.4.0-柔顺伴飞与强重编规格书.md) |
| **`gui.vromfs.bin` 路径匹配失效 / `SLIM_ZST` 名表乱序** | `gui.vromfs` 内部路径必须全小写；`SLIM_ZST` 重建归档时必须核对 `nm` 哨兵顺序与名称表重映射 | [脚本模组跨版本指南 §二](../guides/脚本模组跨版本与工具调用指南.md) · [ModCompat 互鉴 §六](../guides/WOP模组管理器架构互鉴与排坑参考-ModCompat与统一工坊实践.md) |
| **`0.9.5+` / `0.9.6` 启动后脚本不生效或海战只有原版人数** | `.das` / `.nut` 补丁锚点随客户端小版本漂移（如 `0.9.6` `missionbuilder.nut` `actorUnit` 第 3 锚点）；用 `scriptmod.py check-compat` 检查目标版本并确保后端补丁齐全 | [0.9.6 适配指南 §二.3](../guides/WOP-0.9.6-升级与模组安装差异及适配指南.md) · [ModCompat 互鉴 §七](../guides/WOP模组管理器架构互鉴与排坑参考-ModCompat与统一工坊实践.md) |
| **用游戏内置 Python 跑 `unittest` 子进程导包失败** | 客户端自带嵌入式 Python 含 `python314._pth` 会屏蔽 `cwd` 导包；跑跨目录单测改用标准 `py -3.14 -B -X utf8` | [脚本模组跨版本指南 §三](../guides/脚本模组跨版本与工具调用指南.md) |

---
*© 2026 TinMinL · 本作品采用 TinMinL 自定义「署名-非商业-强传染开源」许可证 v1.0（NC-Copyleft），仅限个人离线学习；必须署名、严禁商用倒卖，二改再分发必须同协议开源全部源码与文档。*
