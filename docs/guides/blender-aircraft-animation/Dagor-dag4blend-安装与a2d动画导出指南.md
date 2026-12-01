# Dagor `dag4blend` 安装、无头导出与 `.a2d` 真相说明

> **作者**：TinMinL ｜ **原创首发**：https://github.com/TinMinL/wop-mods ｜ **许可**：TinMinL NC-Copyleft v1.0（强制署名、严禁商用倒卖、二改再分发必须同协议强传染开源，详见 LICENSE 与 NOTICE.md）
> 给自己装插件的人类作者，以及负责写自动导出脚本的 AI 看。  
> **官方文档入口**：`https://gaijinentertainment.github.io/DagorEngine/` ｜ **开源插件仓库**：`https://github.com/GaijinEntertainment/DagorEngine`（路径 `prog/tools/blender/dag4blend/`，预编译 `dag4blend.zip` 在 Releases 页，新版 War Thunder CDK 压缩包内也自带）。

---

## 一、怎么安装 `dag4blend`

### 1. 给人类界面装（30 秒搞定）
1. 拿到 `dag4blend.zip`（推荐用随 CDK 配套的版本，或从 `GaijinEntertainment/DagorEngine` Releases 下载与你 Blender 匹配的最新版）。
2. 打开 Blender（实机 `2.61` 已验证 **Blender 4.5.16 LTS** + `dag4blend 2.13.1` 稳定）。
3. 顶部菜单 **`Edit` → `Preferences` → `Add-ons` → `Install from Disk...`**，选中 `dag4blend.zip`，勾选启用即可。

### 2. 给 AI / 便携工具链无头跑脚本装
不想污染系统全局配置，可以把插件放进独立便携目录：
- 运行前同时设定环境变量：`BLENDER_USER_CONFIG` 与 `BLENDER_USER_SCRIPTS`，把 `dag4blend` 放在 `blender-scripts\addons\dag4blend`。
- 第一次初始化启用：`addon_utils.enable("dag4blend", default_set=True, persistent=True)` + `bpy.ops.wm.save_userpref()`。

---

## 二、`dag4blend 2.13.1` 三处必知暗坑（照抄少踩三小时）

1. **空贴图槽报错补丁**：
   - `dag4blend/dagormat/build_node_tree.py` 里遇到未填贴图路径时，`int(tex[-1])` 会直接报错崩溃。
   - **修复**：改为 `i = 10 if tex.endswith('10') else (int(tex[-1]) if tex and tex[-1].isdigit() else 0)`。
2. **无头脚本操作 `mat.dagormat` 前必建项目**：
   - 脚本改材质前，务必往 `bpy.context.preferences.addons['dag4blend'].preferences.projects` 添加一项并置 `prefs.project_active = '0'`。
3. **透明座舱预览着色器会被清空**：
   - 给材质赋值 `mat.dagormat.shader_class = "dynamic_glass_chrome"` 的瞬间，插件会自动清空 `node_tree` 重建 Dagor 节点组。
   - 如果想在 Blender EEVEE 里预览透明玻璃，务必**先设置 `shader_class`，再往后接自己的预览 `Principled BSDF`**（走 `Alpha` + `BLENDED`，关闭 `Transmission Weight`）。

---

## 三、`.folder.blk` 编译关键开关（决定 `daBuild` 编不编骨骼）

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

- **`reduceNodes:b=no`** + **`all_animated_nodes:b=yes`** + 每个模型物体上的 **`animated_node:b = True`**，三者缺一不可——少一个，`*_skeleton` 就会塌缩成 1 个节点，所有舵面/起落架动画瞬间失灵。
- 注意 `*_cockpit.lod00.dag` 的单档正则要排在通用正则前面，防止引擎去寻找不存在的座舱 `.lod01..03`。

---

## 四、关于 `.a2d` 关键帧动画，我们把实话说透

（先查源码再说话，不吹牛不唬人！）检查本机已安装的 `dag4blend 2.13.1` 插件源码后，事实边界如下：

1. **实话实说**：当前 `dag4blend 2.13.1` 负责导出 **`.dag`（三维网格、节点父子层级、坐标轴向、材质、Dagor 自定义属性）** 和 **`.cmp`（Composite 组合体）**，本身**并不带原生 `.a2d` 关键帧动画导出器**。
2. **那是不是说明没法用 Blender 做飞机动画了？错得离谱！**
   - **路线 A（零 3ds Max，覆盖 90% 飞机可动件）**：用 Blender + `dag4blend` 导出拆好父子层级与铰链轴向的 `.dag` 模型，配合 `.animTree.blk` 里的程序化控制器 **`rotateNode` / `moveNode`** 驱动——襟翼、副翼、升降舵、方向舵、鸭翼、减速板、机轮滚动、避震伸缩、单轴起落架收放和单轴舱门**全部通吃**！
   - **路线 B（真遇到极复杂多连杆扭转才需要 `.a2d`）**：只有像某些二战机带“一边后掠折叠一边 90° 扭转收进翼根 + 三段先后延迟舱门”的多自由度连杆机构，纯 `rotateNode` 才显得吃力。此时可先核查上游 `GaijinEntertainment/DagorEngine` 最新版是否已补充 `.a2d` 导出，或拿 `sample_i_185_m82_anim.a2d` 与 Blender 动作烘焙脚本做过渡；**无论如何，第一架飞机先用路线 A 把起飞、襟翼、轮转、避震、基础收放全跑通再考虑折腾 `.a2d`！**

---
*© 2026 TinMinL · 本作品采用 TinMinL 自定义「署名-非商业-强传染开源」许可证 v1.0（NC-Copyleft），仅限个人离线学习；必须署名、严禁商用倒卖，二改再分发必须同协议开源全部源码与文档。*
