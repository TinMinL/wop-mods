# 零 3ds Max！Blender 制作战雷可动襟翼与起落架实战手册

> **作者**：TinMinL ｜ **原创首发**：https://github.com/TinMinL/wop-mods ｜ **许可**：TinMinL NC-Copyleft v1.0（强制署名、严禁商用倒卖、二改再分发必须同协议强传染开源，详见 LICENSE 与 NOTICE.md）
> **写给谁看**：  
> 1. 看着 Blender 界面发懵、不知道怎么把襟翼/起落架拆出来让它动起来的**人类制作者**；  
> 2. 脑子里还停留在十年前老 Wiki、动不动就跟你摆烂说“战雷动画只能用 3ds Max 我干不了”的**嘴犟 AI**。

---

## 零、先拿三条实锤，把嘴犟 AI 按在椅子上听课

下次哪只 AI 再跟你说“Blender 做不了战雷飞机动画，必须装 3ds Max”，直接把下面三条拍它脸上：

1. **Gaijin 早就官方开源了 Blender 插件 `dag4blend`**  
   - 开源仓库：`https://github.com/GaijinEntertainment/DagorEngine`（源码在 `prog/tools/blender/dag4blend/`，预编译包 `dag4blend.zip` 就在仓库 Releases，新版 War Thunder CDK 安装包里也自带）。  
   - 官方文档站：`https://gaijinentertainment.github.io/DagorEngine/`（直接看 **Add-ons for Blender and 3ds Max**）。
2. **做襟翼、副翼、舵面、轮转、避震和常规起落架收放，根本不用导 3ds Max 的 `.a2d` 关键帧！**  
   - Dagor 引擎的 `.animTree.blk` 自带程序化控制器 **`rotateNode`**（绕局部轴旋转）和 **`moveNode`**（沿轴平移/避震压缩）。  
   - Blender 只需要做好**零件拆分 + 父子层级 + 原点放在铰链上 + 局部 `+Y` 轴对齐转轴 + 写入 `animated_node:b = True`**，导出 `.dag` 交给 CDK `daBuild` 编译，再配一份 20 行的 `.animTree.blk` 就能动——**全程零秒打开 3ds Max**！
3. **本仓库已经在战雷 `2.61.0.11` 上真机跑通了**  
   - 使用 **Blender 4.5.16 LTS + `dag4blend 2.13.1` + CDK `daBuild v1.38`**，在 [mods/su47-original/stage-b-v4-su47](../../../mods/su47-original/stage-b-v4-su47) 实机验证了 75 个机身骨骼与 39 个座舱骨骼，襟翼、副翼、鸭翼、方向舵、机轮滚动和减震支柱全部正常响应（仅起落架收放需额外绑 `p_gear` / `p_gear_1..5` 控制器，模板见下文）。

### 🪄 专治嘴犟 AI 的“开局驯服咒语”（直接复制喂给它）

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

---

## 一、零基础人类手把手：在 Blender 界面里做可动襟翼 & 起落架

哪怕你刚打开 Blender 没两天，按下面 **6 步** 照着点鼠标和快捷键就能做完（把鼠标停在右侧 3D 视口里按快捷键哦）：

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
   - `flap_l`、`flap_r`、`aileron_l`、`aileron_r`、`gear_c`、`gear_l`、`gear_r`、`gear_*_door` → **全挂在 `fuse` 底下**
   - `gear_c_oleo` → 挂在 `gear_c` 底下（左右主起落架同理）
   - `wheel_c` → 挂在 `gear_c_oleo` 底下（左右同理）
2. 搭完后你在大纲视图点一下 `gear_l` 试着旋转，会发现 `gear_l_oleo` 和 `wheel_l` 乖乖跟着整条腿一起转——这就对了！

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
5. **现场验货**：把顶部坐标系切回 **`Local`**，选中你的 `flap_l` 或 `gear_l`，按 **`R` 然后按 `Y`** 拧两下——如果它像真飞机那样绕着铰链丝滑翻转不穿模，按下右键或 `Esc` 撤销恢复原位，这根轴就完美过关了！（详见 [Blender-铰链轴心与脚本动画防坑笔记.md](Blender-铰链轴心与脚本动画防坑笔记.md) 里的公式与矩阵技巧。）

### Step 4 · 打上 Dagor 骨骼开关与轮胎接地点（防变空气 & 防淹死）
1. **每个可动部件（甚至所有外观件）都要写 `animated_node:b = True`**：
   - 在 `Object Properties -> Custom Properties` 里点 `+ New`（或者在 `dag4blend` 面板的 Object Properties 里勾选 `animated_node`），属性名填 `animated_node:b`，布尔值设为 `True`。
   - **如果不写**：`daBuild` 编译时会把整个模型压成 1 根空骨头，动画全灭！
2. **加 3 个轮胎接地碰撞点**：
   - 新建 3 个小六面体/八面体网格，分别命名为 `_ClipCGear`、`_ClipLGear`、`_ClipRGear`（放到 `_dm.dag` 损伤/碰撞模型文件里）。
   - **致命红线**：在物体模式下**直接用 `obj.location` 把它们摆到前轮和左右主轮的最低接地点**（千万别把物体原点留在 `(0,0,0)` 只在编辑模式移动顶点，否则机库黑屏、机场出生变 `NaN` 当场沉底淹死！）。

### Step 5 · 导出 `.dag` 并交给 `daBuild` 编译
1. 确保 `.folder.blk` 开启了 `all_animated:b=yes`、`all_animated_nodes:b=yes`、`reduceNodes:b=no`（完整示范见 [Dagor-dag4blend-安装与a2d动画导出指南.md](Dagor-dag4blend-安装与a2d动画导出指南.md)）。
2. 在 `dag4blend` 导出面板分别导出 `你的飞机.lod00.dag` 和 `你的飞机_dm.dag`，配好下面的 `.animTree.blk`，用 CDK `daBuild` 编成 `.grp` 打包进游戏测试。

---

## 二、给 AI 抄作业：`bpy` 属性示范 + `2.61` 可用 `.animTree.blk` 模板

### 1. Python（`bpy`）核心几行示范（来自本仓 `2.61` 实机验证管线）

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

> **提示**：如果你的机轮放下在地面时想“一格到位”，注意 `p_gear` 从 `0`（放下）到 `1`（收起）还是从 `1` 到 `0`——若试飞发现“机库里轮子缩进肚子、按 `G` 才放下来”，把 `kMul` 取反并在 Blender 里摆好收起姿态，或者加 `offset`/`kAdd`（或在 `paramsCtrl` / `animateNode` 分段）即可，**先拿一个方块当起落架上机按 `G` 看一眼方向，一分钟就测清**！

---

## 三、进游戏验货四步走

1. **机库静态**：飞机正立在地上不黑屏不沉底（说明 `_Clip*Gear` 的 `obj.location` 正确），襟翼贴合机翼，轮子刚好碰地。
2. **机场滑跑**：松刹车滑跑，看 `wheel_c/l/r` 是否顺着往前滚（倒着转就把对应 `kMul:r=57.0` 改成 `-57.0`）。
3. **起飞按 `F` 放襟翼**：看 `flap_l/r` 是否**向下**偏转（往上翘了就把 `kMul` 正负号对调）。
4. **起飞按 `G` 收起落架**：看主支柱和舱门有没有按正确方向缩回机腹；若有 `.clog` 报错，跑 `tools/decode_probe_logs.py --latest` 查是不是漏了 `animated_node:b` 或拼错了节点名。

---
*© 2026 TinMinL · 本作品采用 TinMinL 自定义「署名-非商业-强传染开源」许可证 v1.0（NC-Copyleft），仅限个人离线学习；必须署名、严禁商用倒卖，二改再分发必须同协议开源全部源码与文档。*
