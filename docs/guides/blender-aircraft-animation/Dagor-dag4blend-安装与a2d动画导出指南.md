# Dagor `dag4blend` 安装、无头导出与 `.a2d` 真相说明

> **作者**：TinMinL ｜ **原创首发**：https://github.com/TinMinL/wop-mods ｜ **许可**：TinMinL NC-Copyleft v1.0（强制署名、严禁商用倒卖、二改再分发必须同协议强传染开源，详见 LICENSE 与 NOTICE.md）  
> **读者对象**：给自己装插件的人类作者，以及负责写自动导出脚本的 AI。  
> **本页重点**：用 Blender + `dag4blend` 导出战雷模型时，不仅要在物体属性写入 `animated_node:b = True`，还必须在 `.folder.blk` 同时开启 `reduceNodes:b=no` 和 `all_animated_nodes:b=yes`，否则 `daBuild` 会把整机骨架塌缩成 1 节点。  
> [Dagor 官方文档](https://gaijinentertainment.github.io/DagorEngine/) · [插件上游源码](https://github.com/GaijinEntertainment/DagorEngine/tree/main/prog/tools/dag4blend) · [版本与能力复盘](../../reviews/README.md)

---

## 一、怎么安装 `dag4blend`

### 1. 用 Blender 界面安装
1. 拿到 `dag4blend.zip`（优先选与本机 CDK 和 Blender 版本匹配的插件包）。
2. 打开 Blender（实机 `2.61` 已验证 **Blender 4.5.16 LTS** + `dag4blend 2.13.1` 稳定）。
3. 顶部菜单 **`Edit` → `Preferences` → `Add-ons` → `Install from Disk...`**，选中 `dag4blend.zip`，勾选启用即可。

### 2. 便携环境与无界面脚本
不想污染系统全局配置，可以把插件放进独立便携目录：
- 运行前同时设定环境变量：`BLENDER_USER_CONFIG` 与 `BLENDER_USER_SCRIPTS`，把 `dag4blend` 放在 `blender-scripts\addons\dag4blend`。
- 第一次初始化启用：`addon_utils.enable("dag4blend", default_set=True, persistent=True)` + `bpy.ops.wm.save_userpref()`。

---

遇到空贴图槽、无头运行和透明玻璃材质问题，参见 [插件排错](../../troubleshooting/models.md#plugin)。

## 二、`.folder.blk` 编译关键开关（决定 `daBuild` 编不编骨骼）

只导出 `.dag` 还不够，CDK `daBuild` 读的是同目录 `.folder.blk`：

```blk
virtual_res_blk{
  find:t="^(.*_cockpit)\.lod00\.dag$"
  className:t="dynModel"
  contents{
    lod{ range:r=200; }
    ref_skeleton:t="$1_skeleton"
    all_animated:b=yes
    all_animated_nodes:b=yes
  }
}

virtual_res_blk{
  find:t="^(.*)\.lod00\.dag$"
  stopProcessing:b=false
  className:t="skeleton"
  name:t="$1_skeleton"
  reduceNodes:b=no
}

virtual_res_blk{
  find:t="^(.*)\.lod00\.dag$"
  className:t="dynModel"
  contents{
    lod{ range:r=70; }
    lod{ range:r=200; }
    lod{ range:r=500; }
    lod{ range:r=3000; }
    ref_skeleton:t="$1_skeleton"
    all_animated:b=yes
    all_animated_nodes:b=yes
  }
}
```

- **`reduceNodes:b=no`** + **`all_animated_nodes:b=yes`** + 每个模型物体上的 **`animated_node:b = True`**，缺哪一个都不行；漏掉任何一个，`*_skeleton` 就会塌缩成 1 个节点，全部舵面和起落架动画一起失灵。
- 注意 `*_cockpit.lod00.dag` 的单档正则要排在通用正则前面，防止引擎去寻找不存在的座舱 `.lod01..03`。

---

## 三、选择动画形式

本例使用的 `dag4blend 2.13.1` 可导出带网格、层级、轴向、材质和自定义属性的 `.dag`，也提供 `.cmp` 组合体导出。该版本没有原生 `.a2d` 关键帧动画导出器。

- 固定轴的旋转或直线位移，先试 [AnimTree 控制器](Dagor-AnimTree-控制器与2.61参数速查.md) 的 `rotateNode` 或 `moveNode`。
- 若项目明确要求烘焙关键帧，先确认目标版本兼容的 `.a2d` 导出工具与样本。用一个短动作验证时间、轴向和层级后，再制作整套动画。

---
*© 2026 TinMinL · 本作品采用 TinMinL 自定义「署名-非商业-强传染开源」许可证 v1.0（NC-Copyleft），仅限个人离线学习；必须署名、严禁商用倒卖，二改再分发必须同协议开源全部源码与文档。*
