# 排错 · 模型与动画

[按症状返回](README.md) · [节点与层级](../guides/blender-aircraft-animation/WT-CDK-飞机节点命名与父子层级规范.md) · [从头做一遍](../guides/blender-aircraft-animation/README.md)

> **本页重点**：模型进游戏隐身、机库报错黑屏或起落架错位，九成出在 `bones`（骨骼节点层级）、`AnimTree`（动画控制状态树）轴向与 `DDSx`（压缩贴图包）属性漏勾；下面按现象对照排查，别忘了保留带 `#` 的原锚点定位。

<a id="nodes"></a>

## 先分清哪一步开始出错

1. **Blender 里就动错**。单独旋转 `flap_l`，若机身跟着转，查父子关系。零件绕远处画圈，查原点。铰链一端跑掉，查 [局部轴](../guides/blender-aircraft-animation/Blender-铰链轴心与脚本动画防坑笔记.md)。
2. **Blender 正常，导出后找不到对象**。对比 Outliner、导出节点表和控制器的 `targetNode`。先找拼写和自动添加的 `.001`，再看 Dagor 属性与 [导出设置](../guides/blender-aircraft-animation/Dagor-dag4blend-安装与a2d动画导出指南.md)。
3. **节点在，游戏里不响应**。查 [控制器参数](../guides/blender-aircraft-animation/Dagor-AnimTree-控制器与2.61参数速查.md)，一次只改一项。记下客户端版本和新一轮日志，别拿上次导出的模型当证人。

### 日志对照

| 日志现象 / 报错 | 可能原因 | 核对方法 |
| --- | --- | --- |
| `tree node 'blister1' not found` | 部件没挂在 `fuse` 下，或漏写 `animated_node:b = True` 导致骨架塌缩 | 把对象设为 `fuse` 子节点，补齐 `animated_node:b = True` |
| `Invalid IK node 'pilot1'` | 骨架只剩 1 个空根（`176 B`），或者单位 BLK 写的名字与模型不一致 | 确认 `.folder.blk` 有 `all_animated_nodes:b=yes` 与 `reduceNodes:b=no`，且模型带 `animated_node:b=True` |
| 机库黑屏 `globtm_psf variable to nan` + 3 秒 `REASON_DROWN` | `_Clip*Gear` 的 `obj.location` 全在 `(0,0,0)` 导致接地法线除零变 `NaN` | 把局部几何归零，用 `obj.location` 摆坐标，导出前调 `view_layer.update()` |

<a id="su37"></a>

## 苏-37 · 机库里好好的，为什么一进座舱就闪退？

这个例子来自[阿末（GSEMS）](../guides/协作者阿末-GSEMS-贡献与技术检索.md)的 WOP `0.9.5+`、客户端 `2.61.0.11` 测试记录。遇到相似症状时，先找出**哪一步第一次出错**。

| 症状 | 怎样缩小范围 | 这次查到了什么 |
| --- | --- | --- |
| 外视角正常，切进座舱就退出 | 在同一版中分别记录机库、外视角和第一次切换。核对实际加载的座舱，再对照骨架、动画和可绘制网格中的节点名。 | `1.1.32` 的四屏位置已对齐，`1.1.33` 合并重复网格后仍闪退。两处占位节点没有对应网格。`1.1.34` 同步调整骨架与动画中的名称后，玩家确认能切换视角、四屏正常。 |
| 起落架放到底正常，半路却穿模 | 分别拖动收起和放下的时间轴，记下首次相交的帧和左右侧。先看轮胎经过舱门的那几帧，再看终点。 | 只缩小开角会让轮胎在中途碰到舱门。`1.1.38` 先留出通过的空间，再让前后门对齐。左右各检查了 401 个采样位置。 |
| 改一个菜单选项，旁边的也被清空 | 在空白方案中只改一格，保存再打开。用旧方案重复一次，分别记录邻格变化和读档结果。 | 旧的整组入口和逐格选项共用了位置。`1.1.37` 改用逐格选择。旧方案仍要单独复测。 |

**怎样写复测结论？** 记录版本、触发动作、实际画面和证据来源。`1.1.39` 更新了翼尖外观，现有记录覆盖静态检查和安装核对。完整试飞、连续收放和视角切换仍待确认。上表的玩家反馈只对应当时测试的版本。

<a id="transforms"></a>

## 原点、父子变换和法线

1. **导出 `.dag` 前忘调 `bpy.context.view_layer.update()`**<br>
   在 Python 里刚改完 `obj.location`、`obj.rotation_euler` 或 `obj.parent`，如果不刷新依赖图直接调用 `bpy.ops.export_scene.dag(...)`，导出器读到的 `matrix_world` 还是旧缓存！
2. **把 `_Clip*Gear` 坐标烘焙进顶点而不是写在 `obj.location`**<br>
   千万记住：**Dagor 算三点接地只看 `node.tm.pos`（也就是 `obj.location`）**！把几何放进顶点而让 `obj.location == (0,0,0)`，机库直接黑屏 `NaN`、机场 3 秒淹死。
3. **忘了在 `Options` 里取消勾选 `Affect Only: Origins`**（界面手动党专属惨案）<br>
   手调完轴向忘记关这个开关，后面一按 `G` 移动飞机结果只把原点拖跑了、零件还呆在原地。
4. **父子物体用 `obj.parent = fuse` 却没设 `matrix_parent_inverse`**<br>
   脚本里直接 `child.parent = parent` 时如果不保留世界位置，子物体会被直接瞬移偏移！要么用 `bpy.ops.object.parent_set(type='OBJECT', keep_transform=True)`，要么用局部坐标算好再挂。
5. **用 `bmesh` / 脚本挖孔或拆件后没清非流形面与法线**<br>
   拆完襟翼记得切进 Edit Mode 全选按 `Shift + N` 重算外法线，切勿留反面黑面（单面剔除后游戏里看是隐形的）。

<a id="plugin"></a>

## dag4blend 2.13.1 插件案例

对应 [安装和导出指南](../guides/blender-aircraft-animation/Dagor-dag4blend-安装与a2d动画导出指南.md)。改动插件前先核对版本，在独立副本里验证并保留原件。

1. **空贴图槽报错补丁**：
   - `dag4blend/dagormat/build_node_tree.py` 里遇到未填贴图路径时，`int(tex[-1])` 会直接报错崩溃。
   - **修复**：改为 `i = 10 if tex.endswith('10') else (int(tex[-1]) if tex and tex[-1].isdigit() else 0)`。
2. **无头脚本操作 `mat.dagormat` 前必建项目**：
   - 脚本改材质前，务必往 `bpy.context.preferences.addons['dag4blend'].preferences.projects` 添加一项并置 `prefs.project_active = '0'`。
3. **透明座舱预览着色器会被清空**：
   - 给材质赋值 `mat.dagormat.shader_class = "dynamic_glass_chrome"` 的瞬间，插件会自动清空 `node_tree` 重建 Dagor 节点组。
   - 如果想在 Blender EEVEE 里预览透明玻璃，务必**先设置 `shader_class`，再往后接自己的预览 `Principled BSDF`**（走 `Alpha` + `BLENDED`，关闭 `Transmission Weight`）。

## 其他模型症状

| 症状 / 报错关键字 | 一句话根因与修法 | 详情直达 |
| --- | --- | --- |
| **空中飞得好好的，进机库黑屏 / 跑道上 3 秒沉底淹死** | `_Clip*Gear` 等节点只移动了顶点而未设置 `obj.location`，导致引擎把相机坐标乘成 `NaN`；先丢不对称紫黄棋盘格探针核对轴向 | [2.61 避坑手册 §二 & §四](../guides/2.61-原创3D模型与动画避坑手册.md) |
| **骨骼动画塌成一根棍 / 90° 错轴 / 面片里外翻转** | 导出节点漏写 `animated_node:b=True`；带负缩放原版骨链用单侧 `CHANGE @ M` 匹配 `dag4blend` 根节点换行；`DynModel` 在 Blender 保持外向法线而 `CollisionGeom` 需翻转面序再编 | [2.61 避坑手册 §五~§六](../guides/2.61-原创3D模型与动画避坑手册.md) · [ariete-c2/开发记录.md](../../mods/ariete-c2/开发记录.md) · [Blender 动画合集](../guides/blender-aircraft-animation/README.md) |
| **法线贴图发绿/发亮或模型呈棋盘方格 / 平面装甲塑料鼓包** | `_n.tga` 必须保持 `RAGB` 原通道；`use_smooth=True` 的陆战平面装甲须按 `>= 36°` 二面角设锐边拆分平滑组 `SG`，并还原 `dynamic_masked_tank` + `stock_stubs/` 原厂贴图与 `dynModelDesc` 增量表 | [2.61 避坑手册 §一~三 & §6.2](../guides/2.61-原创3D模型与动画避坑手册.md) · [ariete-c2/开发记录.md](../../mods/ariete-c2/开发记录.md) |
| **自建飞行物 4 秒后自动 `REASON_BAILOUT` 跳伞自毁** | 单挂 `thisIsFakeDM + uav_quadcopter_metaparts` 压不住 `fm/a_4b.blk` 自检；在 `_dm.dag` 补全 59 个 `a_4b` 零件 + 3 个居中原点起落架点并恢复完整 DM 骨架 | [adm141-tald/开发记录.md](../../mods/adm141-tald/开发记录.md) |

---
*© 2026 TinMinL · 本作品采用 TinMinL 自定义「署名-非商业-强传染开源」许可证 v1.0（NC-Copyleft），仅限个人离线学习；必须署名、严禁商用倒卖，二改再分发必须同协议开源全部源码与文档。*
