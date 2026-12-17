# Blender 铰链轴心对齐、父子变换与脚本动画防坑笔记

> **作者**：TinMinL ｜ **原创首发**：https://github.com/TinMinL/wop-mods ｜ **许可**：TinMinL NC-Copyleft v1.0（强制署名、严禁商用倒卖、二改再分发必须同协议强传染开源，详见 LICENSE 与 NOTICE.md）  
> **读者对象**：手搓 Blender 遇到「襟翼歪着转穿模」的作者，以及负责写 `bpy` 自动化脚本却漏刷依赖图的 AI。  
> **本页重点**：后掠翼/斜垂尾的转动轴不平行世界坐标轴，必须在保持网格顶点空间位置不变的前提下，把部件原点移上铰链、将局部 `+Y` 轴拧成铰链方向（且导出前调用 `view_layer.update()` 刷进依赖图），`.animTree.blk` 的绕局部 Y 旋转才会精准贴合。

---

## 一、核心几何道理：为什么后掠翼襟翼会转歪？

**因为 `.animTree.blk` 默认让节点绕自身的局部 `+Y` 轴转动，如果部件坐标轴偷懒借用世界轴，转动时斜掠襟翼就会像扭断的门板一样切进翼面。**

真飞机（后掠翼、三角翼或斜向收入机腹的起落架）的**转轴通常不平行世界坐标 X / Y 轴**！  
当你在 `.animTree.blk` 写 `dirAxis:p3=0, 1, 0` 时，引擎驱动的是部件自身的**局部 `+Y` 轴**。

**正确操作顺序**：**网格顶点世界坐标保持不动，先将物体的变换矩阵（`Origin` 原点 + 局部轴向）拧到“原点踩住铰链、局部 `+Y` 对齐铰链向量”**。

---

## 二、可以直接复用的 `bpy` 铰链对齐函数（局部 `+Y` 指向铰链）

**下面这段 Blender Python 辅助函数把 `obj` 的矩阵重设到指定铰链点与铰链向量方向，并反向乘入顶点坐标保持外观不移位；运行后在物体模式切 `Local` 按 `R → Y` 可见零件丝滑贴合铰链翻转，导出前记得补一句 `view_layer.update()`。**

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

手动变换或导出结果不对？查 [原点、矩阵与法线排错](../../troubleshooting/models.md#transforms)。

## 三、一句话工作流保命总结

> **“先用 1 个方块底座 + 1 条长方体起落架腿 + 1 片矩形襟翼跑通 `daBuild` 和游戏里按 `F`/`G` 实测，再回去精雕 4K 机身。”**  
> 只要这 3 个丑方块在游戏里能听话地按 `F` 下放、按 `G` 收进肚子里，剩下的只是把丑方块替换成漂亮网格。这说明**零 3ds Max 同样可以走通完整流程**！

---
*© 2026 TinMinL · 本作品采用 TinMinL 自定义「署名-非商业-强传染开源」许可证 v1.0（NC-Copyleft），仅限个人离线学习；必须署名、严禁商用倒卖，二改再分发必须同协议开源全部源码与文档。*
