# Blender 铰链轴心对齐、父子变换与脚本动画防坑笔记

> **作者**：TinMinL ｜ **原创首发**：https://github.com/TinMinL/wop-mods ｜ **许可**：TinMinL NC-Copyleft v1.0（强制署名、严禁商用倒卖、二改再分发必须同协议强传染开源，详见 LICENSE 与 NOTICE.md）
> 给手搓 Blender 遇到“襟翼歪着转穿模”的人类，也给写 `bpy` 自动化建模脚本经常忘记刷矩阵的 AI。

---

## 一、核心几何道理：为什么后掠翼襟翼会转歪？

真飞机（尤其是现代后掠翼、三角翼、或者斜着往机身肚子里面缩的起落架）的**转轴几乎从来不平行于世界坐标的 X / Y 轴**！  
你在 `.animTree.blk` 里写了 `dirAxis:p3=0, 1, 0`（让引擎绕部件自身的**局部 `+Y` 轴**旋转），结果你的部件如果直接借用了世界坐标轴，那它一转起来就会像拧断的门板一样斜插进翅膀里。

**唯一正确做法**：  
**保持网格顶点在世界空间的位置一毫米不动，但把物体的变换矩阵（Origin + 局部坐标轴）整个拧到“原点踩在铰链点、局部 `+Y` 轴穿过铰链线”上**！

---

## 二、给 AI 直接用的 `bpy` 铰链对齐函数（局部 `+Y` 指向铰链）

下面的数学思路直接对照本仓 `build_su47_v4_model.py` 的可动舵面写法，适用于任何襟翼、副翼、斜垂尾舵面与斜收起落架：

```python
import bpy
from mathutils import Matrix, Vector

def align_pivot_to_hinge(obj, hinge_start: Vector, hinge_end: Vector, up_hint: Vector = Vector((0.0, 0.0, 1.0))):
    """
    在不改变网格世界位置的前提下：
    1. 将 obj 原点移到 hinge_start（也可取中点 (hinge_start + hinge_end) * 0.5）；
    2. 将 obj 的局部 +Y 轴精确对齐到 (hinge_end - hinge_start) 方向。
    """
    y_axis = (hinge_end - hinge_start).normalized()
    # 防止与参考上方向完全平行
    if abs(y_axis.dot(up_hint.normalized())) > 0.99:
        up_hint = Vector((1.0, 0.0, 0.0))
    x_axis = y_axis.cross(up_hint).normalized()
    z_axis = x_axis.cross(y_axis).normalized()

    new_world_rot = Matrix((x_axis, y_axis, z_axis)).transposed().to_4x4()
    new_world_mat = Matrix.Translation(hinge_start) @ new_world_rot

    # 先算出旧网格顶点在世界空间的真实坐标，再逆乘到新局部矩阵里
    bpy.context.view_layer.update()
    old_world_mat = obj.matrix_world.copy()
    delta_local = new_world_mat.inverted() @ old_world_mat
    obj.data.transform(delta_local)
    obj.matrix_world = new_world_mat
    bpy.context.view_layer.update()
```

### 右手定则快速判方向（少返工一次）
- 在 Blender 里握紧右手，**大拇指指向物体局部 `+Y` 轴箭头方向**，四指弯曲的方向就是 **`kMul > 0`（正角度）时的旋转方向**！
- 所以**左翼与右翼对称襟翼**：
  - 如果左翼 `flap_l` 的 `+Y` 朝翼尖（外侧）、右翼 `flap_r` 的 `+Y` 也朝翼尖（反向），两者往下偏转时 `kMul` 符号往往**相反**；
  - 如果像 `stage-b-v4-su47` 那样**左右两侧的局部 `+Y` 全部统一指向机身左侧（port-ward）**，那左右襟翼用同一组 `kMul:r=-35.0` 就能一起向下压！**强烈建议全机所有襟翼/副翼/机轮统一把局部 `+Y` 指向左侧（`+Y` world），省心一半！**

---

## 三、写 `bpy` 脚本最容易翻车的 5 个坑

1. **导出 `.dag` 前忘调 `bpy.context.view_layer.update()`**  
   在 Python 里刚改完 `obj.location`、`obj.rotation_euler` 或 `obj.parent`，如果不刷新依赖图直接调用 `bpy.ops.export_scene.dag(...)`，导出器读到的 `matrix_world` 还是旧缓存！
2. **把 `_Clip*Gear` 坐标烘焙进顶点而不是写在 `obj.location`**  
   千万记住：**Dagor 算三点接地只看 `node.tm.pos`（也就是 `obj.location`）**！把几何放进顶点而让 `obj.location == (0,0,0)`，机库直接黑屏 `NaN`、机场 3 秒淹死。
3. **忘了在 `Options` 里取消勾选 `Affect Only: Origins`**（界面手动党专属惨案）  
   手调完轴向忘记关这个开关，后面一按 `G` 移动飞机结果只把原点拖跑了、零件还呆在原地。
4. **父子物体用 `obj.parent = fuse` 却没设 `matrix_parent_inverse`**  
   脚本里直接 `child.parent = parent` 时如果不保留世界位置，子物体会被直接瞬移偏移！要么用 `bpy.ops.object.parent_set(type='OBJECT', keep_transform=True)`，要么用局部坐标算好再挂。
5. **用 `bmesh` / 脚本挖孔或拆件后没清非流形面与法线**  
   拆完襟翼记得切进 Edit Mode 全选按 `Shift + N` 重算外法线，切勿留反面黑面（单面剔除后游戏里看是隐形的）。

---

## 四、一句话工作流保命总结

> **“先用 1 个方块底座 + 1 条长方体起落架腿 + 1 片矩形襟翼跑通 `daBuild` 和游戏里按 `F`/`G` 实测，再回去精雕 4K 机身。”**  
> 只要这 3 个丑方块在游戏里能听话地按 `F` 下放、按 `G` 收进肚子里，剩下的只是把丑方块替换成漂亮网格——**零 3ds Max，照样全流程通关**！

---
*© 2026 TinMinL · 本作品采用 TinMinL 自定义「署名-非商业-强传染开源」许可证 v1.0（NC-Copyleft），仅限个人离线学习；必须署名、严禁商用倒卖，二改再分发必须同协议开源全部源码与文档。*
