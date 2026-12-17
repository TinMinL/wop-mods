# 零 3ds Max！Blender 制作战雷可动襟翼与起落架实战手册

> **作者**：TinMinL ｜ **原创首发**：https://github.com/TinMinL/wop-mods ｜ **许可**：TinMinL NC-Copyleft v1.0（强制署名、严禁商用倒卖、二改再分发必须同协议强传染开源，详见 LICENSE 与 NOTICE.md）  
> **本页重点**：做可动襟翼与起落架关键在“把零件原点挪上铰链线且让局部 `+Y` 对齐转轴”，再配合 `animated_node:b = True` 与 `obj.location` 写入 `_Clip*Gear` 接地碰撞点，用纯 Blender 即可替代 3ds Max。

[动画目录](README.md) · [节点命名表](WT-CDK-飞机节点命名与父子层级规范.md) · [遇到报错](../../troubleshooting/models.md)

<a id="one-node"></a>

## 先做一个会动的左襟翼

先在场景副本中只做 `fuse` 和 `flap_l`。第一轮的目标很小，选中左襟翼后，它能绕铰链转，机身纹丝不动。先别急着把整架飞机拆成零件盲盒。

1. 按下文 **Step 1** 分离左襟翼。若没有整机模型，也能用两个长方体分别代替机身和襟翼，只练父子关系与转轴。
2. 按 **Step 2** 让 `flap_l` 成为 `fuse` 的子对象。移动机身时两者同走，单独选中襟翼时机身不动。每次试完按 `Esc` 取消变换。
3. 按 **Step 3** 设置铰链，试转约 15°。看铰链线两端是否都停在原位。通过后再加右襟翼与起落架，按 **Step 4–5** 处理导出。

这一步只验证 Blender 场景。要让游戏驱动它，还需要导出节点并配置控制器。本文示例使用 Blender 4.5.16、dag4blend 2.13.1 和客户端 2.61.0.11。

## 一、在 Blender 里拆件、建立层级与导出

### Step 0 · 装插件 & 对齐战雷坐标系
1. 在 Blender 点顶部菜单：`Edit -> Preferences -> Add-ons -> Install from Disk...`（右上角小箭头或按钮），选中 `dag4blend.zip` 安装并勾上启用。
2. 记住战雷飞机的世界坐标系（单位全部是**米**）：
   - **`+X`**：机头朝向（往前飞）
   - **`+Y`**：左翼方向（站在机尾看机头，左手边是 `+Y`）
   - **`+Z`**：机背朝上

### Step 1 · 把襟翼和起落架从机身上“切”成独立零件
如果整架飞机现在是一坨连在一起的网格，引擎没法只动襟翼不动翅膀：
1. 选中机身，按 **`Tab`** 进入 **编辑模式（Edit Mode）**，按 **`3`** 切到面选择（Face Select）。
2. 框选或按 **`L`** 选中左边襟翼的所有面 → 按 **`P`** → 选 **`Selection`**，把它单独拆成一个独立物体！
3. 同理把下面这些需要单独动或单独压缩的零件**拆成独立物体**，并在右上角大纲视图（Outliner）双击改名（命名规范见 [WT-CDK-飞机节点命名与父子层级规范.md](WT-CDK-飞机节点命名与父子层级规范.md)）：
   - 机身主视觉根：**`fuse`**（**必须叫 `fuse`！所有外表部件都得挂它下面**）
   - 左右襟翼：`flap_l`、`flap_r`
   - 左右副翼：`aileron_l`、`aileron_r`
   - 起落架主支柱（负责收放摆动）：`gear_c`（前）、`gear_l`（左）、`gear_r`（右）
   - 避震内筒（负责落地上下伸缩）：`gear_c_oleo`、`gear_l_oleo`、`gear_r_oleo`
   - 机轮（负责滑跑滚动）：`wheel_c`、`wheel_l`、`wheel_r`
   - 起落架舱门（可选）：`gear_c_door`、`gear_l_door`、`gear_r_door`

### Step 2 · 搭好父子级联（谁带着谁一起动）
想想现实里怎么动：主支柱收进机腹时，下面的避震筒和轮子必须跟着一起收进去；避震压缩时，轮子跟着往里缩。
1. **口诀：先选“儿子”，最后按住 `Shift` 点“爸爸”，按 `Ctrl + P` → 选 `Object (Keep Transform)`**：
   - `flap_l`、`flap_r`、`aileron_l`、`aileron_r`、`gear_c`、`gear_l`、`gear_r` → 本例挂在 `fuse` 底下。独立开合的舱门跟机身，随支柱一起收放的舱门跟对应的 `gear_*`。
   - `gear_c_oleo` → 挂在 `gear_c` 底下（左右主起落架同理）
   - `wheel_c` → 挂在 `gear_c_oleo` 底下（左右同理）
2. 搭完后你在大纲视图点一下 `gear_l` 试着旋转，会发现 `gear_l_oleo` 和 `wheel_l` 乖乖跟着整条腿一起转，层级联动就对了！

### Step 3 · 最核心一步：把原点（Origin）放上铰链，让局部 `+Y` 轴对着转轴！
**为什么很多人做完襟翼一动就飞到机翼外面去，或者歪着拧麻花？**  
因为物体的原点（那个橙色小圆点）还在机身肚子中间，而且局部轴没对齐后掠翼的斜铰链线！

**标准 4 步调轴法（手搓 Blender 必背）**：
1. 选中 `flap_l`，按 `Tab` 进编辑模式，按 `2` 选**线模式**，选中襟翼前缘那条**真实转轴铰链边**（或两端铰链点）。
2. 按 **`Shift + S`** → 选 **`Cursor to Selected`**，把红白圈圈 3D 游标吸到铰链轴心上。
3. 顺手在 3D 视口顶部中间的坐标系下拉框（默认写着 `Global`）点 **`+`** 号，从当前选中的铰链边创建一个**自定义坐标系**（此时它的某一条轴就精确平行于你的斜襟翼铰链！）。
4. 按 `Tab` 退回**物体模式（Object Mode）**：
   - 右键点物体 → **`Set Origin` → `Origin to 3D Cursor`**（橙色小圆点成功挪上铰链！）。
   - 点视口右上角 **`Options` → 勾选 `Affect Only: Origins`**（只旋转坐标轴，不拖着网格一起乱转）。
   - 把局部坐标轴转到 **`+Y` 轴沿着刚才的铰链边方向**（可开轴向显示：`Object Properties -> Viewport Display -> Axes`）。
   - **千万记得把 `Options -> Affect Only: Origins` 取消勾选！**
5. **现场验货**：把顶部坐标系切回 **`Local`**，选中你的 `flap_l` 或 `gear_l`，按 **`R` 然后按 `Y`** 拧两下。如果它像真飞机那样绕着铰链丝滑翻转不穿模，按下右键或 `Esc` 撤销恢复原位，这根轴就过关了！（详见 [Blender-铰链轴心与脚本动画防坑笔记.md](Blender-铰链轴心与脚本动画防坑笔记.md) 里的公式与矩阵技巧。）

### Step 4 · 打上 Dagor 骨骼开关与轮胎接地点（防变空气 & 防淹死）
1. **本例给每个可动部件写 `animated_node:b = True`**：
   - 在 `dag4blend` 的对象属性中设置并核对导出结果。本仓 [建模脚本](../../../mods/su47-original/stage-b-v4-su47/build_su47_v4_model.py) 的 `finish_mesh_obj` 写入 `obj.dagorprops["animated_node:b"]`。仅添加同名的普通自定义属性不保证插件会导出它。
   - 对照 [编译脚本](../../../mods/su47-original/stage-b-v4-su47/compile_and_pack_su47_v4.py) 搜索 `flap_l`，你会看到控制器如何把 `p_flaps` 关联到左右两个节点。
2. **加 3 个轮胎接地碰撞点**：
   - 新建 3 个小六面体/八面体网格，分别命名为 `_ClipCGear`、`_ClipLGear`、`_ClipRGear`（放到 `_dm.dag` 损伤/碰撞模型文件里）。
   - **关键要求**：在物体模式下**直接用 `obj.location` 把它们摆到前轮和左右主轮的最低接地点**（千万别把物体原点留在 `(0,0,0)` 只在编辑模式移动顶点，否则机库黑屏、机场出生变 `NaN` 瞬间沉底淹死！）。

### Step 5 · 导出 `.dag` 并交给 `daBuild` 编译
1. 确保 `.folder.blk` 开启了 `all_animated:b=yes`、`all_animated_nodes:b=yes`、`reduceNodes:b=no`（完整示范见 [Dagor-dag4blend-安装与a2d动画导出指南.md](Dagor-dag4blend-安装与a2d动画导出指南.md)）。
2. 在 `dag4blend` 导出面板分别导出 `你的飞机.lod00.dag` 和 `你的飞机_dm.dag`，配好下面的 `.animTree.blk`，用 CDK `daBuild` 编成 `.grp` 打包进游戏测试。

---

## 二、对照源码 · `bpy` 属性示范 + `2.61` 可用 `.animTree.blk` 模板

**下面两段示范分别管住导出前的 Blender 骨骼开关标记和 `daBuild` 编译时的 `.animTree.blk` 旋转参数映射。**

### 1. Python（`bpy`）核心几行示范（来自本仓 `2.61` 实机验证管线）

下面这个函数用于在 Blender 自动化脚本里给可动零件和接地碰撞点写 `dag4blend` 专属 `dagorprops` 属性并强制刷新依赖图；运行导出前调用它能保住全部骨骼节点不被 `daBuild` 合并塌缩：

```python
import bpy

def mark_animated_node(obj, collidable=False):
    # 必须打上 animated_node:b，否则 daBuild 会把骨架塌缩成 1 节点
    obj.dagorprops["animated_node:b"] = True
    if collidable:
        obj.dagorprops["collidable:b"] = True
        obj.dagorprops["collision:t"] = "mesh"

# 导出 .dag 前必须刷新依赖图矩阵，确保 obj.location 与父子变换全数生效
bpy.context.view_layer.update()
```

（若要用代码把斜向襟翼/起落架的局部 `+Y` 轴自动对齐铰链，直接抄 [Blender-铰链轴心与脚本动画防坑笔记.md](Blender-铰链轴心与脚本动画防坑笔记.md) 里的 `align_pivot_to_hinge` 函数。）

### 2. `2.61.0.11` `.animTree.blk` 襟翼 + 轮转 + 避震 + 起落架收放示范

> ⚠️ **证据边界先说清**：
> - `p_flaps`、`p_ailerons_l/r`、`p_wheel_rotate_1/3/5`、`p_wheel_sink_1/3/5` 与 `root:t="root"` + `hub` + `~~` 语法均已在 `2.61.0.11` 实机验证（见 `compile_and_pack_su47_v4.py`）。
> - `p_gear` / `p_gear_1/3/5` 是从 `2.61.0.11` 真机 `su_47.grp` 实查出的起落架参数名；下面演示用纯 `rotateNode` 驱动单轴起落架收放和舱门（`kMul` 正负号与收起角度需按你自己的铰链朝向和舱内角度调整，建议先上单方块探针按 `G` 键试飞验证）。

```blk
export:b=yes
root:t="root"

initAnimState{
  fifo3{
    fifo3:t="default"
  }
}

AnimBlendCtrl{
  fifo3{
    name:t="fifo3"
    varname:t="fifo"
  }

  // 1. 机轮滚动累计器（2.61 请用 p_wheel_rotate_1/3/5，别抄老教程的 wheelW）
  paramsCtrl{
    name:t="#rot_wheels"
    changeParam{ param:t="p_wheel_rotate_1"; changeRate:r=0; mod:r=360; variableChangeRate:b=yes; }
    changeParam{ param:t="p_wheel_rotate_3"; changeRate:r=0; mod:r=360; variableChangeRate:b=yes; }
    changeParam{ param:t="p_wheel_rotate_5"; changeRate:r=0; mod:r=360; variableChangeRate:b=yes; }
  }

  // 2. 襟翼（已实机验证：绕各襟翼自身局部 Y 轴旋转）
  rotateNode{
    name:t="~~flaps_proc"
    targetNode:t="flap_l"
    targetNode:t="flap_r"
    param:t="p_flaps"
    relativeRot:b=yes
    dirAxis:p3=0, 1, 0
    kMul:r=-35.0
  }

  // 3. 机轮滚动 & 避震压缩（已实机验证）
  rotateNode{ name:t="~~rotate_wheel_l"; targetNode:t="wheel_l"; param:t="p_wheel_rotate_1"; relativeRot:b=yes; dirAxis:p3=0, 1, 0; kMul:r=57.0; }
  rotateNode{ name:t="~~rotate_wheel_r"; targetNode:t="wheel_r"; param:t="p_wheel_rotate_3"; relativeRot:b=yes; dirAxis:p3=0, 1, 0; kMul:r=57.0; }
  rotateNode{ name:t="~~rotate_wheel_c"; targetNode:t="wheel_c"; param:t="p_wheel_rotate_5"; relativeRot:b=yes; dirAxis:p3=0, 1, 0; kMul:r=57.0; }

  moveNode{ name:t="~~sink_wheel_l"; targetNode:t="gear_l_oleo"; param:t="p_wheel_sink_1"; dirAxis:p3=0, 1, 0; frameRef:t="Global"; }
  moveNode{ name:t="~~sink_wheel_r"; targetNode:t="gear_r_oleo"; param:t="p_wheel_sink_3"; dirAxis:p3=0, 1, 0; frameRef:t="Global"; }
  moveNode{ name:t="~~sink_wheel_c"; targetNode:t="gear_c_oleo"; param:t="p_wheel_sink_5"; dirAxis:p3=0, 1, 0; frameRef:t="Global"; }

  // 4. 起落架收放与舱门（纯 rotateNode 示范：p_gear=0 放下 / p_gear=1 收起，正负号按局部 Y 轴调整）
  // 如果前/左/右起落架被损毁需独立状态，可分别改用 p_gear_5 / p_gear_1 / p_gear_3
  rotateNode{ name:t="~~retract_gear_c"; targetNode:t="gear_c"; param:t="p_gear"; relativeRot:b=yes; dirAxis:p3=0, 1, 0; kMul:r=95.0; }
  rotateNode{ name:t="~~retract_gear_l"; targetNode:t="gear_l"; param:t="p_gear"; relativeRot:b=yes; dirAxis:p3=0, 1, 0; kMul:r=90.0; }
  rotateNode{ name:t="~~retract_gear_r"; targetNode:t="gear_r"; param:t="p_gear"; relativeRot:b=yes; dirAxis:p3=0, 1, 0; kMul:r=-90.0; }
  rotateNode{ name:t="~~gear_door_l";    targetNode:t="gear_l_door"; param:t="p_gear"; relativeRot:b=yes; dirAxis:p3=0, 1, 0; kMul:r=-85.0; }
  rotateNode{ name:t="~~gear_door_r";    targetNode:t="gear_r_door"; param:t="p_gear"; relativeRot:b=yes; dirAxis:p3=0, 1, 0; kMul:r=85.0; }

  hub{
    name:t="root"
    const:b=yes
    child{ name:t="#rot_wheels" }
    child{ name:t="~~flaps_proc" }
    child{ name:t="~~rotate_wheel_l" }
    child{ name:t="~~rotate_wheel_r" }
    child{ name:t="~~rotate_wheel_c" }
    child{ name:t="~~sink_wheel_l" }
    child{ name:t="~~sink_wheel_r" }
    child{ name:t="~~sink_wheel_c" }
    child{ name:t="~~retract_gear_c" }
    child{ name:t="~~retract_gear_l" }
    child{ name:t="~~retract_gear_r" }
    child{ name:t="~~gear_door_l" }
    child{ name:t="~~gear_door_r" }
  }
}
```

> **提示**：如果你的机轮放下在地面时想“一格到位”，注意 `p_gear` 从 `0`（放下）到 `1`（收起）还是从 `1` 到 `0`。若试飞发现“机库里轮子缩进肚子、按 `G` 才放下来”，把 `kMul` 取反并在 Blender 里摆好收起姿态，或者加 `offset`/`kAdd`（或在 `paramsCtrl` / `animateNode` 分段）即可，**先拿一个方块当起落架上机按 `G` 看一眼方向，一分钟就测清**！

---

## 三、进游戏验货四步走

以下是复测清单。请用独立游戏副本和隔离存档，并记录哪些动作实际看到了。

1. **机库静态**：飞机正立在地上不黑屏不沉底（说明 `_Clip*Gear` 的 `obj.location` 正确），襟翼贴合机翼，轮子刚好碰地。
2. **机场滑跑**：松刹车滑跑，看 `wheel_c/l/r` 是否顺着往前滚（倒着转就把对应 `kMul:r=57.0` 改成 `-57.0`）。
3. **起飞按 `F` 放襟翼**：看 `flap_l/r` 是否**向下**偏转（往上翘了就把 `kMul` 正负号对调）。
4. **起飞按 `G` 收起落架**：看主支柱和舱门有没有按正确方向缩回机腹；若有 `.clog` 报错，先查 [节点日志对照表](../../troubleshooting/models.md#nodes)。

---
*© 2026 TinMinL · 本作品采用 TinMinL 自定义「署名-非商业-强传染开源」许可证 v1.0（NC-Copyleft），仅限个人离线学习；必须署名、严禁商用倒卖，二改再分发必须同协议开源全部源码与文档。*
