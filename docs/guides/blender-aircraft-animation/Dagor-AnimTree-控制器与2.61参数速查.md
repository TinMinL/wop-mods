# Dagor `AnimTree` 控制器与 `2.61` 实查参数速查表

> **本页重点**：收录 `2.61.0.11` 已去掉老旧 `stateDesc` 的合法 `AnimTree` 骨架、双波浪号 `~~` 防转义规则，以及实查可动的 `p_*` 襟翼/舵面/机轮控制器写法。  
> **作者**：TinMinL ｜ **原创首发**：https://github.com/TinMinL/wop-mods ｜ **许可**：TinMinL NC-Copyleft v1.0（强制署名、严禁商用倒卖、二改再分发必须同协议强传染开源，详见 LICENSE 与 NOTICE.md）
> 专门治两类毛病：  
> 1. 照抄老 CDK `_aircraft_animtree.blk` 导致 `2.61` 实机报错 `bad cond_target=1`；  
> 2. 瞎猜参数名字（比如写 `wheelW` 结果轮子死活不转）。

---

## 一、老模板 vs `2.61.0.11` 实机可用语法（避坑第一眼）

| 项目 | 老 CDK `_aircraft_animtree.blk` 陷阱 | `2.61.0.11` 实机实测正确写法 |
| --- | --- | --- |
| **AnimGraph 入口** | `root:t="fifo3"` + `stateDesc { chan { cond_target:i=1 } }` | **砍掉 `stateDesc`！** 改用 `root:t="root"` → `hub { name:t="root"; const:b=yes; child { ... } }` |
| **控制器名前缀** | 单波浪号 `~rotate_wheel_l` | **必须双波浪号 `~~rotate_wheel_l`**（BLK 解析器会把单 `~r` 转义成回车 `\r` 截断名字！） |
| **机轮滚动参数** | `wheelW` | **`p_wheel_rotate_1`**（左）/ **`p_wheel_rotate_3`**（右）/ **`p_wheel_rotate_5`**（前/中），配合 `kMul:r=57.0`（弧度转角度） |
| **避震伸缩参数** | 无直接示例 | **`p_wheel_sink_1`** / **`p_wheel_sink_3`** / **`p_wheel_sink_5`**（`moveNode` + `frameRef:t="Global"`） |
| **副翼参数** | 单一 `p_ailerons` | 支持分左右：**`p_ailerons_l`** 与 **`p_ailerons_r`**（混控可再加 `paramAdd:t="p_elevator_l/r"`） |

---

## 二、常用程序化控制器字段速查

**程序化动画靠 `rotateNode`、`moveNode`、`paramsCtrl` 和 `condHide` 四个积木按局部轴向与参数联动，写对双波浪号前缀和局部 `+Y` 旋转轴就能跑通大半动作。**

### 1. `rotateNode`（绕局部轴旋转：舵面 / 襟翼 / 轮转 / 单轴收放）

下面这段控制器块把左右襟翼节点 `flap_l` / `flap_r` 绑定到实时气动参数 `p_flaps`，按 Blender 对齐好的局部 `+Y` 轴叠加偏转角度：

```blk
rotateNode{
  name:t="~~flaps_proc"
  targetNode:t="flap_l"       // 可写多行 targetNode 一次绑左右翼
  targetNode:t="flap_r"
  param:t="p_flaps"           // 主控制参数
  // paramAdd:t="p_elevator_l" // 可选第二参数（如三角翼/鸭翼混控）
  relativeRot:b=yes           // 在节点初始姿态基础上叠加旋转
  dirAxis:p3=0, 1, 0          // 旋转轴：约定在 Blender 里全对齐到局部 +Y 轴！
  kMul:r=-35.0                // 倍率（方向不对直接正负取反）
  // kMul2:r=0.5              // 可选第二参数倍率
}
```

### 2. `moveNode`（沿轴平移：起落架避震压缩 `oleo`）

起落架减震支柱压缩走 `moveNode` 沿轴平移，把 `gear_l_oleo` 绑定到 `p_wheel_sink_1` 并在 `Global` 参考系下调正方向：

```blk
moveNode{
  name:t="~~sink_wheel_l"
  targetNode:t="gear_l_oleo"
  param:t="p_wheel_sink_1"
  dirAxis:p3=0, 1, 0
  frameRef:t="Global"         // 注意 2.61 里用 Global 配合 Blender 导出坐标，进试飞看伸缩方向调整轴向/正负
}
```

### 3. `paramsCtrl`（轮子/螺旋桨持续累加旋转）

轮子与螺旋桨这类持续自转的部件靠 `paramsCtrl` 按时间累加参数值（取余 `360` 防数值溢出）：

```blk
paramsCtrl{
  name:t="#rot_wheels"
  changeParam{
    param:t="p_wheel_rotate_1"
    changeRate:r=0
    mod:r=360
    variableChangeRate:b=yes
  }
}
```

### 4. `condHide`（条件显隐：挂架/火焰/断裂替代件）

外挂武器架、加力尾焰或战损残骸等按开关隐藏的部件，由 `condHide` 按条件比较参数控制显示与否：

```blk
condHide{
  name:t="nodeVisCtrl"
  targetNode{ node:t="flare1"; param:t="fire_on"; op:t="<="; p0:r=0; }
}
```

---

## 三、`2.61.0.11` 真机二进制实查出的 `p_*` 参数清单

以下参数名直接提取自 `2.61.0.11` 客户端真实 `su_47.grp`，按用途分类并标明验证边界：

| 类别 | `2.61` 真实参数名 | 当前验证状态 | 说明 |
| --- | --- | --- | --- |
| **襟翼 / 前缘襟翼** | `p_flaps`、`p_flaps_rel`、`p_flaps1_rel`~`p_flaps3_rel`、`p_flaps_airbrakes`、`p_slat_rel_l/r` | `p_flaps` **已在 `stage-b-v4` 实机验证** | 默认角度/归一化输出，可直接接 `rotateNode` |
| **常规气动舵面** | `p_ailerons_l`、`p_ailerons_r`、`p_elevator`、`p_elevator_l/r`、`p_rudder`、`p_airbrake_l/r` | **已在 `stage-b-v4` 实机验证** | 混控鸭翼/尾翼可用 `param` + `paramAdd` |
| **机轮滚转 & 避震** | `p_wheel_rotate_1..7`、`p_wheel_sink_1..7` | `1/3/5` **已在 `stage-b-v4` 实机验证** | 三轮常用 `1`（左）、`3`（右）、`5`（前/中）；`moveNode` 抵消 `SpringHeight` 静态下沉 |
| **起落架收放** | `p_gear`、`p_gear_1..7`、`p_gear_control` | **2.61 二进制实查存在**；纯 `rotateNode` 收放待小方块探针实机测正负号 | `p_gear` 为全局收放；`p_gear_1..7` 可对应分腿/分门独立状态 |
| **其他常用机械** | `p_blister`（座舱盖）、`p_bomb_hatch`（弹舱）、`p_hook`（尾钩）、`p_nozzle_1..7`（矢量/收放喷口）、`p_wing_sweep_rel`（可变后掠翼） | **2.61 二进制实查存在** | 其中 `p_wing_sweep_rel` / `p_bomb_hatch` 等可按同样 `rotateNode` 模式挂接验证 |

> **一句话实战建议**：永远先拿一个最简单的立方体/长条小样（`1` 条腿 + `1` 片襟翼）写进 `.animTree.blk` 上机按 `F` 和 `G`，**实机看到往哪个方向转、角度对不对，再把参数抄回正式精模**。这比空想一万字参数规格管用得多。

---
*© 2026 TinMinL · 本作品采用 TinMinL 自定义「署名-非商业-强传染开源」许可证 v1.0（NC-Copyleft），仅限个人离线学习；必须署名、严禁商用倒卖，二改再分发必须同协议开源全部源码与文档。*
