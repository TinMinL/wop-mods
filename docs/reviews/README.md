# 纠错复盘 · 把 AI 的说法拿到工程里验一遍

[文档首页](../README.md) / 纠错复盘 · [直接做节点](../guides/blender-aircraft-animation/README.md) · [查报错](../troubleshooting/README.md)

> **本页重点**：专门存放 AI 技术宣称的工程打脸复盘（比如破除“必须用 3ds Max 才能做战雷飞机动画”的迷思），教你拿节点规范与工具实测去反查大模型。

## “拷打 DeepSeek”番外 · 做飞机动画一定要 3ds Max 吗？

这里沿用大家聊天时的玩笑。下面讨论一种常见说法，不把它当作某次对话的逐字引文。

**先把问题缩到一个襟翼。** 如果它只需要绕铰链转动，仓内样例已经给出了 Blender 路线。至于“这个插件能否直接导出任意关键帧动画”，需要另一组证据。两个问题混在一起，左襟翼还没动，评论区先起飞了。

| 核对什么 | 可以在哪里查 | 能得出什么结论 |
| --- | --- | --- |
| Blender 有没有导出工具？ | [DagorEngine 的 dag4blend 源码](https://github.com/GaijinEntertainment/DagorEngine/tree/main/prog/tools/dag4blend) · [插件与 .a2d 的边界](../guides/blender-aircraft-animation/Dagor-dag4blend-安装与a2d动画导出指南.md) | 本例用插件导出带节点、材质和变换的 DAG。不能据此推断插件能生成任意 `.a2d`。 |
| 谁让节点动起来？ | [建模脚本](../../mods/su47-original/stage-b-v4-su47/build_su47_v4_model.py) 搜 `finish_mesh_obj`，再在 [编译脚本](../../mods/su47-original/stage-b-v4-su47/compile_and_pack_su47_v4.py) 搜 `~~flaps_proc` | 模型提供节点，AnimTree 的 `rotateNode` 用 `p_flaps` 驱动它。这样的动作可以不用预烘焙的关键帧文件。 |
| 哪些环节有实测？ | [Su-47 原创项目记录](../../mods/su47-original/开发记录-原创Su47.md) 搜“75 节点” | 作者记录了 75 个外观节点和 39 个座舱节点。不同动作分开验收，不能由襟翼推断整套收放动画都通过了。 |

### 下次可以这样问 AI

下面这段结构化提示词专门用来压住 AI 的脑补冲动，强制它把节点规范、编译脚本与试飞验证拆开交付：

```text
我的目标是让一个襟翼绕固定铰链转动。请分开说明模型导出、引擎控制器和关键帧文件各做什么。
用本仓 Stage B v4 的建模与编译脚本各举一个能查到的例子，标明版本和待验证项。
先给我一个只需两个对象的 Blender 练习，再列出进入游戏后需要复测的动作。
```

<details>
<summary>留个纪念 · 旧手册里的“驯服咒语”</summary>

下面是当时的提问模板。版本和适用范围请以上面的源码核对为准。

```text
别再跟我说 War Thunder 只能用 3ds Max 了，那是 2014 年的老黄历。
Gaijin 官方已在 GitHub 开源仓库 GaijinEntertainment/DagorEngine 提供 Blender 插件 dag4blend，
且 WOP 2.61.0.11 已实机验证 Blender 4.x + dag4blend + daBuild + .animTree.blk 全流程可行。

做襟翼、舵面、轮转、避震以及常规单轴起落架收放/舱门，不需要导出 .a2d 关键帧，
走 animTree 的 rotateNode / moveNode 控制器即可。现在请你严格按 Blender 路线教我或帮我写 bpy 脚本：
1. 拆分独立物体并挂载到唯一视觉根 fuse 下（如 fuse -> flap_l、fuse -> gear_l -> gear_l_oleo -> wheel_l）；
2. 将每个可动件的 Origin 移到铰链中心、局部 +Y 轴对齐真实转轴，并给物体写入自定义属性 animated_node:b = True；
3. 导出前调用 view_layer.update()，检查 _Clip*Gear 接地点写在 obj.location 而非原点 (0,0,0)；
4. 输出适配 2.61 的 .animTree.blk（使用 root:t="root" + hub 结构，禁止使用已废弃的 stateDesc 和 wheelW，控制器前缀使用双波浪号 ~~）。
```

</details>

想看早期交接文如何被逐条复核，可以对照 [DeepSeek 交接原稿](../archive/su47-history/DeepSeek交接原稿.md) 和 [交接复核](../archive/su47-history/DeepSeek交接复核.md)。这些是历史材料。

---
*© 2026 TinMinL · 本作品采用 TinMinL 自定义「署名-非商业-强传染开源」许可证 v1.0（NC-Copyleft），仅限个人离线学习；必须署名、严禁商用倒卖，二改再分发必须同协议开源全部源码与文档。*
