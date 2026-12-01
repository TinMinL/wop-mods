# 零 3ds Max！Blender 制作战雷可动襟翼与起落架教学合集

> **作者**：TinMinL ｜ **原创首发**：https://github.com/TinMinL/wop-mods ｜ **许可**：TinMinL NC-Copyleft v1.0（强制署名、严禁商用倒卖、二改再分发必须同协议强传染开源，详见 LICENSE 与 NOTICE.md）
> **专门救场**：给不知道怎么在 Blender 里拆襟翼/做起落架的**人类作者**，以及给一只嘴犟“战雷飞机动画只能用 3ds Max”的**固执 AI** 准备的一整套教学包。  
> **技术基线**：War Thunder `2.61.0.11` / Blender `4.5.16 LTS` / `dag4blend 2.13.1` / CDK `daBuild v1.38`。

## 一、怎么按人选着看（直接打包转发即可）

| 序号 | 文件 | 适合谁看 | 一句话用途 |
| --- | --- | --- | --- |
| **主手册** | [零3dsMax-Blender制作战雷可动襟翼与起落架实战手册.md](零3dsMax-Blender制作战雷可动襟翼与起落架实战手册.md) | **新手人类 + 嘴犟 AI** | 先甩证据堵死“只能 3ds Max”，再手把手教 Blender 界面操作，最后给 `bpy` + `animTree` 最小可用模板与 AI 驯服话术 |
| **1** | [WT-CDK-飞机节点命名与父子层级规范.md](WT-CDK-飞机节点命名与父子层级规范.md) | **人类 + AI** | 查清 `fuse`、襟翼、副翼、起落架、避震、舱门、碰撞点和座舱的命名规范与父子继承树 |
| **2** | [Dagor-dag4blend-安装与a2d动画导出指南.md](Dagor-dag4blend-安装与a2d动画导出指南.md) | **搭建环境 / AI 必看** | 官方 `dag4blend` 安装、无头导出补丁、`.folder.blk` 设置，以及诚实讲清 `.a2d` 的真实边界 |
| **3** | [Dagor-AnimTree-控制器与2.61参数速查.md](Dagor-AnimTree-控制器与2.61参数速查.md) | **写配置 / 查参数** | `rotateNode` / `moveNode` 语法、`2.61` 真实 `p_*` 参数表，拉黑旧文档里的废弃 `stateDesc` 和 `wheelW` |
| **4** | [Blender-铰链轴心与脚本动画防坑笔记.md](Blender-铰链轴心与脚本动画防坑笔记.md) | **防穿模 / `bpy` 脚本** | 后掠翼斜铰链怎么对齐局部 `+Y` 轴、右手定则正负号判断、`obj.location` `NaN` 黑屏排雷与 `view_layer.update()` |

- 总避坑背景：详见上级目录 [../2.61-原创3D模型与动画避坑手册.md](../2.61-原创3D模型与动画避坑手册.md) 与 [../../../docs/wtomod开发记录.md](../../../docs/wtomod开发记录.md)。

---
*© 2026 TinMinL · 本作品采用 TinMinL 自定义「署名-非商业-强传染开源」许可证 v1.0（NC-Copyleft），仅限个人离线学习；必须署名、严禁商用倒卖，二改再分发必须同协议开源全部源码与文档。*
