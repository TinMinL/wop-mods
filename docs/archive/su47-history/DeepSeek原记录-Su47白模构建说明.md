# Su-47 白模：构建与文件说明

这个目录是 Su-47 模组载具的模型源文件与构建产物。整条链路都是脚本化的，改一个数字跑三条命令就能出新版。

## 目录

```text
work/su47/model/
  su_47_blockout.blend        程序化生成的 Blender 场景（可手动打开继续雕）
  tex/su_47_c.tga             2048² 机身贴图（程序化生成）
  export/                     导出的 DAG
    su_47.lod00.dag           2124 面，0–70 m
    su_47.lod01.dag            932 面，70–200 m
    su_47.lod02.dag            146 面，200–550 m
    su_47.lod03.dag             72 面，550 m+
    su_47_dm.dag              简化碰撞体：4 个盒子（2.6 KB）
  assets/                     daBuild 的输入（DAG + 贴图 + .folder.blk）
  package/                    daBuild 的输出（pkg_local_su47.grp + .dxp.bin）
  preview/                    四视图离线渲染
```

## 三条命令

```powershell
# 1) 生成/修改几何，导出 5 个 DAG（打开 Blender 4.5 + dag4blend）
$env:BLENDER_USER_CONFIG='D:\WarThunderOffline\work\su47\tooling\blender-config'
$env:BLENDER_USER_SCRIPTS='D:\WarThunderOffline\work\su47\tooling\blender-scripts'
& .\work\su47\tooling\blender\blender.exe -b --python tools\build_su47_blockout.py

# 2) 编译成 GRP2 + DxP2
& .\runtime\python\python.exe -X utf8 tools\build_su47_model_package.py

# 3) 装进客户端（游戏必须已退出）
Copy-Item work\su47\model\package\output\pkg_local\res\pkg_local_su47.* client\content\pkg_local\res\ -Force
```

预览渲染（可选）：

```powershell
& .\work\su47\tooling\blender\blender.exe -b --python tools\render_su47_preview.py
```

## 坐标与尺寸约定

- **机头 +X，+Y 向左，+Z 向上**，原点是重心（CG）。
- 机身长 22.6 m、翼展 16.7 m；加空速管后包围盒总长 24.05 m。
- 米制，物体变换全部为单位矩阵（顶点直接在机身坐标系里）。

## 部件命名（WT 约定）

| 类别 | 对象 |
|---|---|
| 机身 | `fuse`、`blister1`（座舱+背脊整流罩） |
| 主翼 | `wing_l`、`wing_r` |
| 鸭翼 | `canard_l`、`canard_r` |
| 尾翼 | `fin_l`、`fin_r`（固定段）、`rudder0`、`rudder1`（方向舵） |
| 平尾 | `elevator0`、`elevator1` |
| 增升/操纵 | `aileron_l`、`aileron_r`、`flap_l`、`flap_r` |
| 进气/动力 | `intake_l`、`intake_r`、`engine1`、`engine2` |
| 起落架 | `gear_c`、`gear_l`、`gear_r`、`wheel_c`、`wheel_l`、`wheel_r` |
| 细节 | `pitot`、`antenna_l`、`antenna_r`、`boom_l`、`boom_r` |

`rudder0/1`、`elevator0/1`、`aileron_*`、`flap_*` 是**独立对象**，以后要做舵面动画直接从这些对象上取枢轴即可。

## 外形依据

- 俯视：Wikimedia `Sukhoi Su-47 Berkut top-view silhouette` 逐行量像素（鼻尖 y=38、尾 y=288，0.0904 m/px）。
  翼根前缘落在机身 52% 处（x≈-0.6），翼展峰值 x≈-1.5，翼根弦 5.6 m、翼尖弦 2.7 m，前掠约 23°。
- 用户提供的真机俯视图用于校准翼弦与鸭翼位置。
- 尺寸/质量参考 Jane's（长 22.6 m、翼展 16.7 m、高 6.4 m、机翼面积 56 m²）。

## 已知限制（明确写清楚，别当成缺陷遗漏）

1. **没有动画**：起落架固定放下、舵面不动。Blender 侧的 dag4blend 不导出 `.a2d`，首版接受静态。
2. **机身与机翼是硬接**：不是真正翼身融合的曲面，侧面看翼根有一条边界。
3. **贴图是程序化占位**：深灰底 + 分块线 + 机翼红星，不是真机涂装；三平面 UV，机徽位置是近似。
4. **DM 只有四个盒子**：`dm_fuse / dm_wing_l / dm_wing_r / dm_tail`，够跑但不够精细，没有分舱段/油箱/操纵面。
5. 没有座舱内部、弹舱、挂架、外挂物。

## 模组侧接线

- 载具：`Mod/su47_probe/`（`mod.json` + `vehicles.json` + `native/wedge.blk`）
- `native/wedge.blk` 里 `model:t="su_47"`，其余参数沿用 base `i-15_1934`（飞行模型、武器、经济）。
- 客户端资源：`client/content/pkg_local/res/pkg_local_su47.grp` + `.dxp.bin` + `resPacks.blk`。
- 验证：科技树 → 苏联 → 空军 → 高级载具 → **Su-47 白模** → 试飞。
