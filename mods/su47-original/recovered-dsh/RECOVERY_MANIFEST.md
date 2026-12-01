# DSH 原会话脚本恢复清单

来源：`%USERPROFILE%/.dsh/sessions/--D-WarThunderOffline--/session-f1ba49f7-afd2-424f-b679-ebdf4f107ef5/session.v4.jsonl.zstd`
说明：仅纯文本重放 `write`/`edit`/补丁链，未执行历史部署或复制命令。路径仍保留原 0.9.0 外层 `D:\WarThunderOffline` 约定，后续适配 2.61.0.11 时将在新工程脚本中单独参数化。

## `blender_export_test.py`
- 行数：39，字节：1206，SHA-256 前 12 位：`96c8030b0909`，语法校验：`ast.parse` 通过
  - seq=1967 (full write, supersedes seq=1945)

## `build_su47_blockout.py`
- 行数：459，字节：19572，SHA-256 前 12 位：`03c927805efc`，语法校验：`ast.parse` 通过
  - seq=2067 (full write)
  - seq=2315: TEXTURE -> su_47_c.tga
  - seq=2386+2394: rewrite fuselage/canopy/wing/lerx/canards/intakes/booms/fins/stabs/nozzles/gear (supersedes seq=2175/2226/2242/2287/2345)
  - seq=2480: slim nose, adjust canards and stabilisers
  - seq=2518+2532: move wing planform and canards to silhouette positions
  - seq=2546: add progressive decimate LOD1-3 export
  - seq=2562+2578: add triplanar UV generation to loft() and box()
  - seq=2570: add separate aileron/flap/rudder objects
  - seq=2620: deepen fuselage sections
  - seq=2644: upgrade ellipse_ring to superellipse (exponent=3.0)
  - seq=2695: extend blister1 into canopy+dorsal spine
  - seq=2725: remove LERX shelves, tuck wing root/fins/stabs inward
  - seq=2741/2749/3856/3878/3892: add 43-part named DM collision export after LODs
  - seq=2846: add rect_ring and rebuild side intake ducts
  - seq=2958: add pitot & spine antennas, thin wing root & fins
  - seq=3652+3666: add level-1 Catmull-Clark smoothing & 0.06m control surface overlap
  - seq=4010/4018/4034/4080/4102: add pilot1 mesh, ventral fins, wing pylons
  - seq=4149+4197: add glass material & canopy_glass, wing-root fillets, blunter radome, CD nozzles

## `build_su47_model_package.py`
- 行数：125，字节：4030，SHA-256 前 12 位：`2f23163fc76e`，语法校验：`ast.parse` 通过
  - seq=2081 (full write)
  - seq=2087: add dm.dag fallback copy
  - seq=2103: preserve texture basename
  - seq=2315: point TEXTURE to su_47_c.tga
  - seq=2554: update .folder.blk to 4 LOD ranges (70/200/550/3000)
  - seq=4157: copy all *.tga textures (body + glass)

## `make_su47_texture.py`
- 行数：85，字节：2621，SHA-256 前 12 位：`06e3fe43b332`，语法校验：`ast.parse` 通过
  - seq=2582 (full write, supersedes seq=2309)
  - seq=2620: reposition wing red stars to (1126,82)/(1126,1966)
  - seq=2709: brighten base/line/light grey palette
  - seq=4141: append 512x512 su_47_glass.tga generator

## `render_su47_preview.py`
- 行数：57，字节：1891，SHA-256 前 12 位：`0f6332b0439e`，语法校验：`ast.parse` 通过
  - seq=2145 (full write)
  - seq=2604: shading.color_type -> TEXTURE
  - seq=2709: clay 4-view + textured quarter pass

## `inspect_dag.py`
- 行数：70，字节：2417，SHA-256 前 12 位：`599ba3406681`，语法校验：`ast.parse` 通过
  - seq=3023 (full write)
  - seq=3053/3069/3077: node name offset body_start+8
  - seq=3061: fix DAG chunk framing total = size + 4
