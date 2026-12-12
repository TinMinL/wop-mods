# Blender 飞机动画 · 从一个节点到整条起落架

> **作者**：TinMinL ｜ **原创首发**：https://github.com/TinMinL/wop-mods ｜ **许可**：TinMinL NC-Copyleft v1.0（强制署名、严禁商用倒卖、二改再分发必须同协议强传染开源，详见 LICENSE 与 NOTICE.md）

[教程目录](../README.md) / 飞机动画 · [故障排查](../../troubleshooting/models.md) · [工具选择争议](../../reviews/README.md)

**先试左襟翼。** 看它能不能独立转动，再让一整条起落架跟着支柱走。前者练转轴，后者练父子关系。

| 顺序 | 读哪份 | 读完检查什么 |
| --- | --- | --- |
| 1 | [动手做一个节点](零3dsMax-Blender制作战雷可动襟翼与起落架实战手册.md#one-node) | 转襟翼时机身不动，移动机身时襟翼跟着走。 |
| 2 | [节点名和父子层级](WT-CDK-飞机节点命名与父子层级规范.md) | 支柱、避震内筒和机轮各跟谁走？ |
| 3 | [铰链原点与局部轴](Blender-铰链轴心与脚本动画防坑笔记.md) | 试转后，铰链两端都留在原位吗？ |
| 4 | [安装插件和导出 DAG](Dagor-dag4blend-安装与a2d动画导出指南.md) | 读出导出的节点，核对名字和 Dagor 属性。 |
| 5 | [AnimTree 控制器与参数](Dagor-AnimTree-控制器与2.61参数速查.md) | 从 `p_flaps` 找到控制器，再核对 `targetNode`。 |

**想对照完整项目** · [Stage B v4 模型和编译脚本](../../../mods/su47-original/stage-b-v4-su47/) · [检查工具](../../../mods/su47-original/tools/README.md) · [2.61 模型与贴图手册](../2.61-原创3D模型与动画避坑手册.md)

本系列示例基于 Blender 4.5.16 LTS、dag4blend 2.13.1、daBuild v1.38 和客户端 2.61.0.11。换工具版本后先复核导出结果。

---
*© 2026 TinMinL · 本作品采用 TinMinL 自定义「署名-非商业-强传染开源」许可证 v1.0（NC-Copyleft），仅限个人离线学习；必须署名、严禁商用倒卖，二改再分发必须同协议开源全部源码与文档。*
