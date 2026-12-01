# PL-15 / Kh-38 满配实验（v2.3.1）

J-16 专用。只保留满配 / 最小预设，全部使用模型里**可见**的挂架：

| 预设 | 挂法 | 总数 |
|---|---|---|
| `mod_pl15_flankers_j16_pl15_10` | 2–11 全单挂 | 10 |
| `mod_pl15_flankers_j16_pl15_18` | 3/10 三联；5/8 双联；其余单挂；1/12 外侧 | 18 |
| `mod_pl15_flankers_j16_pl15_20` | 3/10 三联；5/8 双联；6/7 机腹双联；2/4/9/11 单挂；1/12 外侧 | 20 |
| `mod_pl15_flankers_j16_kh38ml_10` | Kh-38ML，2–11 单挂 | 10 |
| `mod_pl15_flankers_j16_kh38ml_18` | 3/10 三联；5/8 双联；其余单挂；1/12 外侧 | 18 |
| `mod_pl15_flankers_j16_kh38ml_20` | 3/10 三联；5/8 双联；6/7 机腹双联；2/4/9/11 单挂；1/12 外侧 | 20 |
| `mod_pl15_flankers_j16_kh38mt_10` | Kh-38MT，2–11 单挂 | 10 |
| `mod_pl15_flankers_j16_kh38mt_18` | 3/10 三联；5/8 双联；其余单挂；1/12 外侧 | 18 |
| `mod_pl15_flankers_j16_kh38mt_20` | 3/10 三联；5/8 双联；6/7 机腹双联；2/4/9/11 单挂；1/12 外侧 | 20 |

## 图标

- PL-15 三联：`missile_type_s_air_to_air_midrange_group_x3`；双联：`missile_type_s_air_to_air_midrange_group`
- Kh-38ML：三联 `missile_air_to_uni_smal_x3`，双联 `..._smal_group`，单发 `..._smal`
- Kh-38MT：三联 `missile_air_to_uni_large_x3`，双联 `..._large_group`，单发 `..._large`

## 单槽选项

每个挂点还有单发 / 双联 / 三联选项，并且额外复制了一份 **PL-12 / PL-12A** 的同样选项
（武器换成 `cn_pl12.blk` / `cn_pl12a.blk`，解锁沿用 `cn_pl12` / `cn_pl12a`）。

## 注意

- 20 发预设的机腹双联依赖可选机腹模型工具；不装工具时 6/7 的双联架不可见。
- 18 发预设不用机腹双联，不需要模型工具。
- 三联用的是 3/10 号挂点的 `pylon_3/4_ch_triple_bomb_adapter`（原本挂 GB250 炸弹）。
- 所有数量、间隙、脱架都未在游戏内验证。
