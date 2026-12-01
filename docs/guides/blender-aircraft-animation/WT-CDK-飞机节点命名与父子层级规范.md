# WT CDK 飞机节点命名与父子层级规范

> **作者**：TinMinL ｜ **原创首发**：https://github.com/TinMinL/wop-mods ｜ **许可**：TinMinL NC-Copyleft v1.0（强制署名、严禁商用倒卖、二改再分发必须同协议强传染开源，详见 LICENSE 与 NOTICE.md）
> 对照来源：War Thunder CDK 官方飞机模型规范、本地 CDK `sample_i_185` / `_aircraft_animtree.blk`、真机 `2.61.0.11` 二进制实查，以及 `mods/su47-original/stage-b-v4-su47` 实机验证层级。

---

## 一、必须死守的两条层级铁律

1. **所有外观网格都必须挂在 `fuse`（机身）节点下**：
   - `fuse` 是引擎默认查找的根骨架父节点；如果你把座舱盖 `blister1` 或襟翼留在场景顶层没挂到 `fuse` 下面，进游戏 `.clog` 会直接刷 `tree node 'blister1' not found` 并让动画罢工。
2. **父子关系严格按“带谁一起动”来挂**：
   - 主起落架支柱收起来时，避震内筒和机轮必须跟着整条腿走，所以层级必须是：  
     `fuse` → `gear_l` → `gear_l_oleo` → `wheel_l`

```text
fuse                          (唯一外观主根)
├── aileron_l / aileron_r     (副翼)
├── flap_l / flap_r           (襟翼)
├── elevon1_l / elevon1_r     (外侧平尾/副翼混控，按机型选用)
├── elevon2_l / elevon2_r     (鸭翼，按机型选用)
├── elevator0 / elevator1     (升降舵)
├── rudder0 / rudder1         (方向舵)
├── airbrake_l / airbrake_r   (减速板)
├── slat1_l / slat1_r         (前缘缝翼，按机型选用)
├── blister1                  (活动座舱盖)
├── hatch1 / hatch2 ...       (弹舱门)
├── hook1                     (着舰尾钩)
├── gear_c                    (前起落架主支柱)
│   ├── gear_c_brace          (前起落架斜撑杆，随支柱动)
│   └── gear_c_oleo           (前起落架避震伸缩内筒)
│       ├── gear_c_axle       (轮轴)
│       └── wheel_c           (前轮)
├── gear_l                    (左主起落架主支柱)
│   └── gear_l_oleo           (左主避震伸缩内筒)
│       └── wheel_l           (左主轮)
├── gear_r                    (右主起落架主支柱)
│   └── gear_r_oleo           (右主避震伸缩内筒)
│       └── wheel_r           (右主轮)
└── gear_c_door* / gear_l_door* / gear_r_door*  (舱门：独立开合挂 fuse，随腿带走挂 gear_*)
```

---

## 二、常见部件命名速查表

### 1. 外观模型（`*.lod00.dag` ~ `*.lod03.dag`）

| 类别 | 常用节点名 | 备注 |
| --- | --- | --- |
| **机身主根** | `fuse` | 必有；可附加细部子件如 `wing_l` / `wing_r` |
| **翼面舵面** | `aileron_l`、`aileron_r`、`flap_l`、`flap_r`、`flap1_l`、`slat1_l`、`airbrake_l`、`airbrake_r` | 同一套控制可绑定多个 `targetNode` |
| **尾翼** | `elevator`、`elevator0`、`elevator1`、`rudder`、`rudder0`、`rudder1`、`elevon1_l/r` | 单片用无数字或 `0`，双垂尾用 `0/1` |
| **起落架与轮胎** | `gear_c`、`gear_l`、`gear_r`、`gear_c_oleo`、`gear_l_oleo`、`gear_r_oleo`、`wheel_c`、`wheel_l`、`wheel_r` | `c`=前/中、`l`=左、`r`=右；双轮可复用同一 `wheel_*` 父节点或并入旋转节点 |
| **舱门 / 弹舱 / 尾钩** | `gear_c_door_l/r`、`gear_l_door`、`gear_r_door`、`hatch1..N`、`hook` / `hook1` | `hatch` 在老模板正则为 `^hatch\d+$` |
| **座舱与飞行员（外视）** | `blister1`、`pilot1` | `ikPilot.pelvisTargetNode` 对齐到真实 `pilot1` 节点 |
| **内视座舱（`*_cockpit.lod00.dag`）** | `stick_elevator` → `stick_ailerons`、`throttle`、`pedals1`、`pedals2` | 座舱必须做独立 `<model>_cockpit` 四件套 |

### 2. 损伤与物理碰撞模型（`*_dm.dag`）

| 节点名 | 作用 | 踩坑提醒 |
| --- | --- | --- |
| `_ClipCGear`、`_ClipLGear`、`_ClipRGear` | 机库站姿 & 跑道三点接地参考点 | **必须用 `obj.location` 放在真实轮底 3D 坐标**，内部 6 顶点八面体居中在局部 `(0,0,0)`；绝不能把 `obj.location` 留在 `(0,0,0)`！ |
| `fuse_dm`、`wing_l_dm`、`gear_c_dm`、`gear_l_dm`、`gear_r_dm` 等 | 物理碰撞与受弹判定盒 | 写入 `dagorprops`：`collidable:b=yes; collision:t="mesh"; animated_node:b=yes` |

---

## 三、少了关键节点/属性时 `.clog` 会报什么错？

| 日志现象 / 报错 | 真正原因 | 解药 |
| --- | --- | --- |
| `tree node 'blister1' not found` | 部件没挂在 `fuse` 下，或漏写 `animated_node:b = True` 导致骨架塌缩 | 把对象设为 `fuse` 子节点，补齐 `animated_node:b = True` |
| `Invalid IK node 'pilot1'` | 骨架只剩 1 个空根（`176 B`），或者单位 BLK 写的名字与模型不一致 | 确认 `.folder.blk` 有 `all_animated_nodes:b=yes` 与 `reduceNodes:b=no`，且模型带 `animated_node:b=True` |
| 机库黑屏 `globtm_psf variable to nan` + 3 秒 `REASON_DROWN` | `_Clip*Gear` 的 `obj.location` 全在 `(0,0,0)` 导致接地法线除零变 `NaN` | 把局部几何归零，用 `obj.location` 摆坐标，导出前调 `view_layer.update()` |

---
*© 2026 TinMinL · 本作品采用 TinMinL 自定义「署名-非商业-强传染开源」许可证 v1.0（NC-Copyleft），仅限个人离线学习；必须署名、严禁商用倒卖，二改再分发必须同协议开源全部源码与文档。*
