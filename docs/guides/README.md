# 制作教学与技术参考

> **维护者**：TinMinL ｜ **协作者**：阿末（`GSEMS`） ｜ **官方仓**：https://github.com/TinMinL/wop-mods  
> **许可**：原创指南采用 **TinMinL NC-Copyleft v1.0**，第三方参考资料与协作者署名边界见 [../../NOTICE.md](../../NOTICE.md)。  
> **本页重点**：按任务领域归档 WOP 升级排坑、Blender 原创建模动画、脚本兼容指南与协作者实战案例的总手册目录。

[文档目录](../README.md) / 教学 · [已经报错](../troubleshooting/README.md) · [纠错复盘](../reviews/README.md)

## 第一次来，挑个能做完的小练习

| 起点 | 动手做 | 再查原理 |
| --- | --- | --- |
| 只有 Python | [读一个项目清单并校验](../动手入门.md) | [脚本加载器](../../script-mods/README.md) |
| 想读工坊代码 | [给菜单加一行](workshop/README.md#lab) | [一次应用的完整流程](workshop/README.md) · [工坊源码地图](../../mod-manager/README.md) |
| 有 Blender | [做一个会转的襟翼](blender-aircraft-animation/零3dsMax-Blender制作战雷可动襟翼与起落架实战手册.md#one-node) | [节点、转轴、导出与动画](blender-aircraft-animation/README.md) |

下面按主题找完整手册。WOP 发行版、客户端构建号和接口版本分开核对。0.9.6b 的验证范围见 [项目总录](../wtomod开发记录.md#current)。

## 一、`0.9.5 → 0.9.5+ → 0.9.6` 升级排雷与模组管理器架构互鉴

| 文档 | 一句话适用场景 |
| --- | --- |
| [WOP-0.9.6-升级与模组安装差异及适配指南.md](WOP-0.9.6-升级与模组安装差异及适配指南.md) | **【0.9.6 迁移】** `WTO-Launcher` 模组页与 `data/builtin-vehicles/` 迁移、`overlay/manifest.json` + `nmExtras` + `verify_client --allow-overlay`、`builtIn: true`、`WtSynth` 并存升级与旧 `Save/` 防爆 |
| [WOP-0.9.5-升级0.9.5plus指南与常见Bug排雷手册.md](WOP-0.9.5-升级0.9.5plus指南与常见Bug排雷手册.md) | **【0.9.5+ 置顶】** `WtSynth` 并存四步法、Bug 1–7 精确排雷（登录失败、预演缺 31.11 KB、`EPERM`、v1.6 边界、`air_wingman_ac8` 漂移、飞机 BLK 路径错配）、NTFS 硬链接真相 + 6 条工具链工程避坑 |
| [WOP模组管理器架构互鉴与排坑参考-ModCompat与统一工坊实践.md](WOP模组管理器架构互鉴与排坑参考-ModCompat与统一工坊实践.md) | 面向模组管理器作者的工程硬核手册：解决 `aces` 启动洗白、`resource-build.lock` 误判、ACL 回滚、~40x 纯内存重打包、`wpcost.blk` 按单位块合并、`ModCompat` 平台文件防火墙与 `SLIM_ZST` `nm` 重映射 |

## 二、3D 模型与 Blender 动画

| 文档 | 一句话适用场景 |
| --- | --- |
| [2.61-原创3D模型与动画避坑手册.md](2.61-原创3D模型与动画避坑手册.md) | `dag4blend` 空槽补丁、紫黄棋盘格探针、`_n.tga` `RAGB` 原通道、`_Clip*Gear` 防 `NaN`、`animated_node` 骨骼规则、`2.61` AnimGraph 删 `stateDesc` 与 `~~` 转义；**新增 §六 陆战 3D 拼装、骨骼 `CHANGE @ M` / 绕序对齐、`0.9.6` 工坊注入与 WT Live 迁移** |
| [Blender 飞机动画系列](blender-aircraft-animation/README.md) | 从层级、铰链到 DAG 和 AnimTree。另有 [插件能力复盘](../reviews/README.md)。 |

## 三、脚本模组跨版本与工具调用

| 文档 | 一句话适用场景 |
| --- | --- |
| [脚本模组跨版本与工具调用指南.md](脚本模组跨版本与工具调用指南.md) | `daScript` `variant` 避雷、ECS 查询上限拆组、`gui.vromfs` 全小写、`SLIM_ZST` vs `FAT_ZST`、双管理器严禁并发、PS5.1 编码、`mklink /J` 安全删除 |

## 四、协作者阿末（`GSEMS`）专题与多载具实战范例

| 文档 | 一句话适用场景 |
| --- | --- |
| [阿末（GSEMS）的技术索引](协作者阿末-GSEMS-贡献与技术检索.md) | [苏-37 座舱、动画与菜单排错](../troubleshooting/models.md#su37) · 九条跨载具排查经验 · 开发与交接参考 |
| [WOP-0.9.5-载具模组开发与交接手册.md](WOP-0.9.5-载具模组开发与交接手册.md) | 阿末（`GSEMS`）工作区整理出的 WOP `0.9.5` 载具开发、内构/观瞄/雷达与多 AI 交接通用参考标准 |
| [Su37-N012与R27EA技术审查及Su47互鉴报告.md](Su37-N012与R27EA技术审查及Su47互鉴报告.md) | 围绕 `Su-37` N012 雷达、`R-27EA` 挂架与 `Su-47` 的跨机型互鉴审查记录 |
| [CFA44_X02A模型导入与挂架开发日志.md](CFA44_X02A模型导入与挂架开发日志.md) | 独立载具导入、自定义挂架槽位与武器挂点实操参考 |

## 五、过渡期 WOP 管理器 `v1.6` 接口规范（社区资料归档）

> 提醒：管理器 `v1.6`（Framework `1.2` / API `1`）只是过渡方案，写源码时务必保持业务数据与打包清单解耦。

- 完整 8 份接口文档索引：[wop-v1.6-transitional/README.md](wop-v1.6-transitional/README.md)

---
*© 2026 TinMinL · 原创内容采用 TinMinL 自定义「署名-非商业-强传染开源」许可证 v1.0（NC-Copyleft），第三方及协作者归属详见 `NOTICE.md`。*
