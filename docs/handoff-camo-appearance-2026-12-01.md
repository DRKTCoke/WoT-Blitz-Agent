# 交接：装甲查看器涂装外观仍与客户端不一致（2026-12-01）

> 目的：把当前调查状态、已确认证据、已尝试修复和未解决问题完整交给下一个 agent。
> 用户明确要求「生成交接文档我让另一个 agent 处理，包括我的描述」。
> 本文件不是最终结论，也不代表用户已验收；视觉判定权在用户。

## 0. 一句话状态

> **2026-12-01 后续修正（优先阅读，已覆盖下文旧结论）**
>
> 另一个 agent 的检查报告指出两处代码分歧，已核实并修复：
>
> 1. **PBR 覆盖率不应取 `decalmask`**。`pbr-fp.sl` 306–308 读的是材质
>    `maskMap` 的 `mask.r`；`decalmask` 只是 `0x8652b5` 的**应用门禁**和
>    legacy 着色器的覆盖率。此前把 PBR 覆盖也换成 `decalmask.A` 是错误方向：
>    Super Conqueror 负重轮的 `decalmask.A` 均值约 0.29（不排除轮面），而
>    `maskMap.R≈0` 才是客户端排除轮面的依据。现已改为：
>    - 门禁：材质必须有 `decalmask`，否则整块跳过（履带等）；
>    - PBR 材质：覆盖率取 `maskMap`（`pngChannel` 通常 R）；
>    - legacy 材质：覆盖率取 `decalmask`（PVR3 0x6C→R、0x61→A）。
> 2. **动画 shader program 缓存冲突**：`buildPaint` 原先把脉冲常量直接内联进
>    GLSL，`customProgramCacheKey` 又没区分 `aniMask`/参数；同车切换缤纷与
>    `anim_rating_battles_2022` 时可能复用错误的 program。现已把脉冲常量改为
>    `wotbCamoPulseA/B` uniform，`customProgramCacheKey` 纳入 `aniMask`；
>    回归用例锁定「不同常量共享 program 时 uniform 各自生效」和
>    「aniMask 分支不同 key 不同」。
>
> 当前前端：`src/scene/tankViewer` **63/63 passed**，`vue-tsc --noEmit` 0 error。
> 负重轮/履带的数据解释已明确（见 §3.2/§5.2），但**白色纸纹的颗粒感仍未解决**：
> 用户尚未在本次修正后给出新的视觉结论；下一个 agent 应先把 normal/RM/pulse
> 三项分离验证（§5.1/§6），不要继续改覆盖率。

查看器（WotbTools `agent-armor`）的投影涂装仍与游戏内不一致。用户在最近几轮修正后
仍反馈：

> 「还是不对，白色部分的颗粒感和游戏内差异很大，而且超级征服者的负重轮不应当有贴图。
> 应该是变色效果有问题」

下一个 agent 需要从这里继续，不要假设覆盖率修正已经解决白色颗粒问题。

## 1. 用户的原始描述（逐条，按时间顺序）

以下为本次涂装外观问题相关的用户原话，未改写：

1. 「所有贴图都是最高精度的版本 了嘛？然后目前查看器中的光照还是太强了，检查游戏车库中对应的光照渲染参数并应用，然后打开测试页」
2. 「通用涂装效果看起来和客户端并不一致，检查问题。看起来图案相比客户端放大了很多，变得比较模糊」
3. 「动态效果的涂装比如缤纷的效果还是不对，看起来比较模糊，检查」
4. 「并不是纹理大小的问题，而是纹理材质，看起来很杂乱，有类似噪声的东西」
5. 「问题还是一样的。而且部分坦克（比如超级征服者的履带还被改了贴图，不应当这样）」
6. 「还是不对，白色部分的颗粒感和游戏内差异很大，而且超级征服者的负重轮不应当有贴图。应该是变色效果有问题」
7. 「还是不对，生成交接文档我让另一个agent处理，包括我的描述」

更早的相关背景（非本轮视觉问题，但影响上下文）：

- 「追加一点问题：通用涂装的表现存在问题，检查客户端是怎么渲染的」
- 「涂装全部导出…应用涂装之后击穿概率模式又回到原始模型了…某些涂装/挂件有动画效果需要实现」
- 「这两个问题还是没有解决。挂件全部做完，然后为什么有些涂装显示暂无预览」
- 「粒子效果全部加入。然后为什么装甲查看器中无法选择挂件和涂装？」
- 「涂装是否有更高精度的版本？」

用户当前关注的具体对象：

- 通用/common 涂装（如 `the_stony_soil`、`green_tundra`）。
- 动态涂装「缤纷」`anim_ny2022_camo`（catalog item id 579）。
- 超级征服者 `uk:GB91_Super_Conqueror`，tankId `19281`：
  - 履带不应被涂装改贴图；
  - 负重轮不应有涂装贴图。
- 白色区域的颗粒感与游戏内差异很大；用户判断「变色效果」有问题。

## 2. 复现环境

### 2.1 当前运行中的服务

- 资产服务器（Project 根目录启动，读磁盘，已运行）：
  ```bash
  node scripts/serve_asset_pack.mjs 8123 release/asset_pack release/test-data/datasets release/diffs
  ```
  - `/v/<dataset>/...` 提供数据集；`release/versions.json` 提供版本列表。
  - `Cache-Control: no-cache`，但仍建议浏览器硬刷新。
- WotbTools 前端 dev server（`WotbTools/frontend`，端口 5173）：
  ```bash
  npm run dev
  ```
- 本地测试页（登录 stub 已按 WotbTools 手册配置，未提交）：
  ```
  http://localhost:5173/?view=agent-armor&localuser=1&admin=1&data=11.22.0&assets=http://127.0.0.1:8123
  ```

### 2.2 数据目录

- 查看器实际使用的数据集：`release/test-data/datasets/11.22.0/`
  - 涂装 catalog：`camouflage/catalog.json`
  - 车辆遮罩绑定：`camouflage/vehicles/<tankId>.json`
  - 解码后的遮罩 PNG：`camouflage/masks/*.png`
  - 图案/法线/RM：`camouflage/patterns/**`
- 生成该数据集的候选/源导出：
  - `release/camouflage-11220-all/`（full 源导出）
  - `release/asset_pack_11220_camouflage_candidate/`（候选包；`masks.json` 已修正通道）
- 生产包 `release/asset_pack/` 是 11.21.0，且不含 `camouflage/`；本轮没有重新打包/发布。

### 2.3 关键对象

- Super Conqueror：tankId `19281`，GLB `release/test-data/datasets/11.22.0/glb/19281/model.glb`。
  - GLB 材质只有两个：`Super_Conqueror_mtr`、`Super_Conqueror_track_mtr`。
  - 车辆 JSON 有 78 行遮罩：65 行 `Super_Conqueror_mtr` 同时有 `decalmask`+`maskMap`；
    13 行 `Super_Conqueror_track_mtr` 只有 `maskMap`。
- IS-4：tankId `6145`，`IS_4_mtr` 的 `textureTransform` hull/turret/gun 为 `1.4`。
- 缤纷：`anim_ny2022_camo`，catalog item id `579`；`appearance` 同时声明
  `colorMap`、`normalMap`、`rmMap` 与旧式 `texture`；`scale [0.514493, 0.514493]`，
  `decalNormalBlend 1.0`，`overrideTankNormalMap/RmMap true`，
  `general.decalTileRotation 60`；动画参数见 `catalog.json` item 579。

## 3. 已确认的事实与证据（不要重复推翻）

### 3.1 客户端迷彩应用门禁

- `0x8652b5`：
  - `push 0x474ee1c`（FastName `decalmask`）
  - `call 0xce7ef0`（HasProperty/HasTexture）
  - `test al; je 0x865686` → 材质没有 `decalmask` 时整块跳过迷彩。
- 应用函数 `0x86cf00`，调用者 `0x864ee0`；`0x86c8a0` 是
  `RemoveCamouflageLogicFromMaterials`（清理），不是应用路径。
- 车辆材质绑定 `decalTileCoordScale`（现代坦克常见 `5×5`），
  `pbr-vp.sl` 260 先 `varTexCoord0.xy * decalTileCoordScale`，再应用
  `tiledDecalTextureTransform`；坦克参数 `textureTransform` 的逐部件 `scale`
  （IS-4 = 1.4）参与同一比例。查看器实现为
  `lookScale × materialScale × partScale`。

> 注意：上述地址证据来自本会话之前的逆向分析。当前 REA/Ghidra 会话对
> `inspect_native_instruction` / `procedure_pseudo_code` 多次 60s 超时，
> 不能重新读取；需要重新打开目标或改用 Hopper 复核 `0x86cf00` 的实际纹理绑定、
> 合成和材质属性。

### 3.2 `decalmask` 与 `maskMap` 的语义

- `decalmask` = `CamouflageMasks/*_CM.tex`：
  - 是客户端 `0x8652b5` 的**应用门禁**：没有该属性的材质整块跳过迷彩；
  - 是 **legacy** 着色器的覆盖率：`lit-materials-fp.sl` 288
    `FP_A8(tex2D(decalmask, input.varTexCoord0.xy))`；
  - **不是 PBR 的覆盖率**（这是此前两次误改的根源）。
- `maskMap` = `images_pbr/*_MASK.tex`：
  - 是 **PBR** 着色器的覆盖率：`pbr-fp.sl` 306–308
    `mask = FP_SWIZZLE(tex2D(maskMap, texCoord))`，decal 分支用 `mask.r`；
  - `mask.g` 在 `DIRT_COVERAGE` 里是污渍遮罩；同一图集另有材质细节通道；
  - 只有在 `decalmask` 门禁通过后，PBR 材质才用它做覆盖。
- 数据统计（742 辆车 JSON）：
  - 同时有 `decalmask`+`maskMap`：31,863 行（PBR 车）。
  - 只有 `decalmask`：15,443 行（legacy 车）。
  - 只有 `maskMap`：6,630 行（履带、轮组、部分 style 件；客户端因缺
    `decalmask` 跳过，即使 `maskMap.r=255`）。
- Super Conqueror（19281）实测：
  - 28 个负重轮 primitive 全部使用 `Super_Conqueror_mtr`，该材质**有**
    `decalmask`，所以门禁不会跳过负重轮；
  - 负重轮顶点的 `decalmask.A` 均值约 0.29（1216/2160 顶点非零，含轮胎外圈），
    **不能**用 decalmask.A 排除轮面；
  - 同一批顶点的 `maskMap.R` 均值约 0.0025（58/2160 非零，典型轮面顶点为 0），
    这才是客户端排除负重轮的覆盖率依据；
  - `Super_Conqueror_track_mtr` 只有 `maskMap`（`.r` 全 255），无 `decalmask`
    → 门禁跳过整条履带。
- 全量采样（80 张 decalmask）：
  - `0x80000006C` PVR3：R=G=B 有变化、A 恒 255（53/80）。
  - `0x800000061` PVR3：RGB 恒 255、A 有变化（27/80）。
  - 这是由 PVR3 像素格式决定的，不看统计阈值；该通道规则只影响 legacy
    decalmask（PBR 的 maskMap 是 DDS，`pngChannel=R`）。

### 3.3 PVR3 通道修正（对 legacy 有效，不能修 PBR 负重轮）

- 旧代码 `tools/export_tank_camouflage_media.py` / `tools/export_tank_camouflage.py`
  把 `0x80000006C` 与 `0x800000061` 都映射为 `R`。
- 后果：`0x61` 遮罩（221 张，含 Super Conqueror）被读出恒 255 的 legacy
  覆盖率；对 legacy 材质会过度涂装。**但 PBR 负重轮的问题不是这个**：
  PBR 走 `maskMap`，即使 decalmask.A 正确也仍会把轮面涂上（decalmask.A≈0.29）。
- 现已改为：
  - `0x80000006C → R`
  - `0x800000061 → A`
  - 未知格式 `None` → 导出 fail-closed。
- 新增 `pvr3_mask_channel()` 与 `tools/test_camouflage_pack.py` 用例。
- 本地数据集已按源 PVR3 格式重算：
  - 218 辆车、15,284 条绑定、221 张遮罩 `R → A`；
  - `release/test-data/datasets/11.22.0/camouflage/{vehicles/*.json,masks.json}`；
  - `release/camouflage-11220-all/masks.json` 与
    `release/asset_pack_11220_camouflage_candidate/camouflage/masks.json`
    各 221 张同步。
- 当前数据核对：
  - 742 辆车：32,022 条绑定取 R，15,284 条取 A；
  - 每条都与源 PVR3 格式一致，0 冲突；
  - Super Conqueror 服务端返回的 `decalmask.pngChannel = "A"`，PNG alpha 完整（0..220）；
    但该 A 通道在负重轮上非零，**不能**作为 PBR 轮面排除依据（见 §3.2）。

### 3.4 查看器当前实现（WotbTools）

文件：`D:\Class\Rust\WotbTools\frontend\src\scene\tankViewer\projectedPaint.ts`

- `resolvedMask(rows, name)`：
  - 只接受带 `decalmask` 的行（对应客户端 `0x8652b5` 门禁）；
  - 同一材质名下无 `decalmask` 的实例被忽略（GLB 按材质名合并实例；
    J29_Ju_Nu_BP 为 70/73 的已知限制）；
  - 同名候选必须对选中遮罩文件/通道/`pbr`/`decalTileCoordScale` 完全一致，否则 null；
  - `pbr = !!row.masks.maskMap`；`mask` 按路径取：
    PBR 取 `maskMap`（`pbr-fp.sl` 306–308 的 `mask.r`），legacy 取 `decalmask`
    （`lit-materials-fp.sl` 288 的 `FP_A8`）。
- 涂装循环：
  - 没有 `decalmask` 的材质整块跳过；只有存在 `decalmask` 但解析失败才标 partial；
  - `partScale = vehicleTextureScale(child, vehicle.textureTransform)`；
  - `scale = lookScale × mask.decalTileCoordScale × partScale`；
  - 覆盖率纹理传给 `buildPaint`，着色器按 `pngChannel` 采样。
- `buildPaint`：
  - 底色混合：`wotbCamoCoverage = tile.a * strength * alpha`（静态）；
  - PBR 脉冲：`coverage`/`animMask` 按 `aniMask` 分支；
  - 法线：保留坦克底色法线，在切线空间按 `NormalBlendUDN` + 两段
    `saturate(2×)` lerp 混合（`pbr-fp.sl` 405–416、`normal-blending.slh`）；
  - RM：`roughnessFactor = mix(base, rm.r, coverage)`、
    `metalnessFactor = mix(base, rm.g, coverage)`；
  - 发光/emission：按 `mask × decalAlpha` 累加；
  - 遮罩 UV 用基础 UV，decal 图案用缩放/旋转后的 UV；
  - 脉冲常量已改为 `wotbCamoPulseA/B` uniform（不再内联进 GLSL），
    `customProgramCacheKey` 纳入 `aniMask` 分支（不同常量可共享 program，
    uniform 各自生效）。
- `appearanceScene.show()`：
  - `const now = performance.now() / 1000`；`paint.show(visual, now)` 每帧调用。
- 现有回归：`projectedPaint.animation.test.ts`（19 例），
  含「仅有 maskMap 的履带材质不参与涂装」「PBR 覆盖取 maskMap、legacy 取
  decalmask」「不同脉冲常量共享 program 时 uniform 各自生效」「aniMask 分支
  不同 key」。
- 最近运行：`src/scene/tankViewer` 63/63 passed，`vue-tsc --noEmit` 0 error。

### 3.5 图案/法线/RM 的实际内容（避免误判为“坏图”）

- 缤纷 `anim_ny2022_camo_BC`（256² DXT1）：红白彩纸图案，白色纸面**自带明显颗粒**
  （R 均值约 0.646，G/B 约 0.5，标准差 0.11–0.31）。这是源贴图内容，不是解码噪声。
- `anim_ny2022_camo_NM`（256² DXT5nm）：极高频率的纸纤维法线，RGB 预览接近噪声，
  重建 Z 后是强高频法线。
- `anim_ny2022_camo_RM`（256² DXT5nm）：解码后 R≈0.15（粗糙度）、G≈1.0（金属度）。
  这会让覆盖区域接近金属镜面；如果通道/混合有误会非常显眼。
- 旧式 `common/anim_ny2022_camo`（256² DXT1）与 BC 几乎同一张纸纹图。
- 共享图案源最高 512²（1,586 张 256² + 113 张 512²）；没有更高精度的共享图案，
  2048² 只存在于 356/391 个传奇皮肤 `*_skin*_BC`。

## 4. 已尝试的修复与结果

| 轮次 | 修复 | 结果 |
| --- | --- | --- |
| 1 | 所有贴图 `max_dim=0`，车库 IBL/太阳参数按客户端 | 用户未再提精度/整体光照 |
| 2 | 图案 UV 乘以 `decalTileCoordScale`（5×5）与逐部件 `textureTransform.scale`（1.4） | 图案大小/模糊有改善；用户随后说「不是纹理大小的问题」 |
| 3 | 保留底色法线 + 客户端 UDN 混合 | 用户说「问题还是一样的」；不是噪声主因 |
| 4 | 加 `decalmask` 门禁，但把 PBR 覆盖也换成 `decalmask` | 履带修好；负重轮被涂（decalmask.A≈0.29 不排除轮面）；白色颗粒未解决 |
| 5 | PVR3 通道 `0x61 → A` | legacy 数据修正；PBR 负重轮问题仍在（PBR 不走 decalmask）。用户仍说「还是不对」 |
| 6 | PBR 覆盖改回 `maskMap.r`（legacy 仍 decalmask）；脉冲常量 uniform + cache key 纳入 aniMask | 代码/单测通过；负重轮应由 `maskMap.R≈0` 排除；白色颗粒待用户视觉复核 |

> 轮次 6 是本文件更新前的最后状态。用户尚未对轮次 6 给出新的视觉结论；
> 下一个 agent 应先让用户硬刷新确认负重轮已排除、履带保持原贴图，再针对
> 白色颗粒做法线/RM/脉冲分离验证（§5.1/§6）。

## 5. 仍未解决的问题与高优先级假设

### 5.1 白色区域颗粒感（最高优先级）

用户原话：「白色部分的颗粒感和游戏内差异很大」「应该是变色效果有问题」。

已确认覆盖率最终按 shader 分支取（PBR=`maskMap.r`，legacy=`decalmask`），
白色颗粒仍可能是法线/RM/脉冲/decal 合成。以下按优先级：

1. **法线贴图作用过强/不该按当前方式作用**（高）
   - 缤纷的 NM 是极高频率纸纤维；`decalNormalBlend=1.0`、`overrideTankNormalMap=true`。
   - 当前查看器在覆盖率为 1 的区域把 decal 法线按 UDN 全量混合。
   - 需要确认客户端：
     - `TILED_DECAL_BLEND_NORMAL` 是否对该材质启用；
     - `overrideTankNormalMap` 的精确语义（替换/叠加/禁用底色法线）；
     - `decalNormalBlend` 是否真的按 `fullMask` 线性参与；
     - decal 法线的 UV 是否与颜色图案完全同一套（当前实现是同一套）。
   - 若客户端对白色纸面不施加这么强的法线，颗粒感会显著降低。

2. **RM（金属度/粗糙度）通道或混合错误**（高）
   - 缤纷 RM 解码为 R≈0.15、G≈1.0；按当前映射就是「粗糙度 0.15、金属度 1」，
     接近镜面，会把车库环境的高频细节反射成颗粒状。
   - 需要确认 `decalRMMap`（array texture）的通道布局是否与 `baseRMMap` 相同：
     `pbr-fp.sl` 注释写 `RG or AG(DXT5NM) or GA(ASTC) - roughness / metallic`，
     说明通道顺序随格式变化；`decode_dds` 对 DXT5nm 的重排是否适用于
     **decal** RM，而不仅是 base RM，需要逐格式核对。
   - 如果实际是「粗糙度 1、金属度 0.15」，纸面会变成哑光，颗粒/镜面噪声会消失。
   - 可用临时 debug：在查看器里关闭 RM 混合或交换 R/G，观察颗粒是否消失；
     但不要把猜测性的交换提交为最终实现，必须先取得格式/客户端证据。

3. **`0x86cf00` 的 decal 纹理合成未复刻**（中高）
   - 客户端对「旧纹样 + PBR」会在 `0x86cf00` 路径合成 decal 纹理再绑定；
     当前查看器在 PBR 材质上直接用 `colorMap`，没有复刻合成。
   - 缤纷同时声明 `colorMap` 与旧式 `texture`；如果客户端把旧式纹理的某些通道
     合成进 PBR decal（或反之），白色纸面的颗粒/亮度会不同。
   - 需要逆向 `0x86cf00`/`0x86d701–0x86d820` 的实际绑定和合成，而不是继续猜。

4. **脉冲/变色（`TILED_DECAL_ANIMATED_EMISSION`）的覆盖率/相位**（中）
   - 用户明确说「变色效果有问题」。
   - 当前实现：selector 用图案亮度；`aniMask=false` 时 `animMask = coverage`；
     `wotbCamoPattern += pattern * animMask * W * selector`，再转线性。
   - 需要确认：
     - 客户端对该 look 是否启用 `TILED_DECAL_ANIMATED_EMISSION`；
     - `aniMask` 默认值/覆盖链；
     - `phase.json` 的 `input.position.y` 相位是否与当前材质/部件匹配；
     - 脉冲的 `globalTime` 单位（当前秒）和 `speed/waveSpeed` 是否一致。
   - 白色纸面亮度高，selector 可能长期处于窗口内；如果相位/窗口错了，
     白色区域会持续被加亮，看起来像变色噪声。

5. **遮罩对齐/采样**（中）
   - 负重轮排除已按 `maskMap.R` 修正（见 §5.2）；若仍上色，检查：
     - GLB UV 与 maskMap 的方向/翻转是否一致（PNG `flipY=false`，UV 原点左上）；
     - maskMap 的 `pngChannel` 是否为 R（DDS 首通道）；
     - 查看器是否真的采样 `maskMap`（可在 shader 里临时输出 coverage 调试）。
   - 不要再把覆盖改成 `decalmask.A`（它不能排除负重轮）。

6. **纹理 LOD/尺度/过滤**（中低）
   - 白色颗粒可能因 256² 源贴图在近景被放大；客户端可能有不同的 mip bias、
     各向异性或图案尺度。当前查看器 `TextureLoader` 默认生成 mipmap，
     并对图案设置 Repeat + anisotropy。
   - 需要与客户端同镜头对比；不要用统计阈值判断“颗粒是否正常”。

7. **光照/IBL 放大高光**（低中）
   - 已按车库 IBL/太阳参数接入；但金属度/粗糙度错误时，IBL 会把颗粒放大。
   - 先排查 RM/法线，再怀疑光照。

### 5.2 负重轮仍有贴图

用户原话：「超级征服者的负重轮不应当有贴图」。

**已定位（代码已改，待用户硬刷新复核）**：

- 28 个负重轮 primitive 全部使用 `Super_Conqueror_mtr`，该材质有 `decalmask`，
  所以 `0x8652b5` 门禁不会跳过负重轮；
- 负重轮顶点的 `decalmask.A` 均值约 0.29（1216/2160 非零，包含轮胎外圈），
  **decalmask 不排除轮面**；
- 同一批顶点的 `maskMap.R` 均值约 0.0025（58/2160 非零，典型轮面顶点为 0），
  PBR `pbr-fp.sl` 的 `fullMask = decalColor.a * mask.r` 用 `mask.r` 排除轮面；
- 因此正确实现是：门禁取 `decalmask`，PBR 覆盖率取 `maskMap.r`。当前
  `resolvedMask` 已按此分支（PBR → maskMap，legacy → decalmask）。

若硬刷新后仍看到负重轮被涂：

1. 确认 Network 里 `vehicles/19281.json` 的 `Super_Conqueror_mtr` 行仍同时有
   `decalmask` 与 `maskMap`，且查看器加载的是 `maskMap` 文件
   （`masks/1024x1024-e6c3...png`），不是 decalmask；
2. 确认该 maskMap PNG 的 R 通道在轮面 UV 为 0（实测 58/2160 非零，轮面为 0）；
3. 确认 `resolvedMask` 返回的 `mask` 是 `maskMap`（`pbr=true`），而不是
   `decalmask`；
4. 检查 maskMap 的 UV 方向/翻转是否与 GLB 一致（PNG `flipY=false`，UV 原点
   左上；若方向反了，轮面会采到别的区域）；
5. 检查 GLB 材质名是否与车辆 JSON 完全一致（`Super_Conqueror_mtr`，区分大小写）。

旧的「负重轮在 decalmask alpha 中为 0」判断是**错误**的（把 R 通道的白色
误当成 alpha 轮廓）；不要回退到 decalmask-only 覆盖。

### 5.3 “变色效果”具体指什么

用户没有给出更细的定义。当前理解为以下之一（需要在复现时确认）：

- Boomfetti 的脉冲/加色（`TILED_DECAL_ANIMATED_EMISSION`）颜色不对；
- 同车切换两款动画涂装时复用了错误的 shader program（本轮已修：
  脉冲常量改 uniform、cache key 纳入 `aniMask`；待用户复核）；
- 迷彩颜色随视角/光照变化异常（RM 金属度过高导致）；
- 白色纸面在动画中被错误加亮；
- 覆盖率错误导致颜色在整车/非涂装区域变化（覆盖率分支已修，见 §3.2）。

交接后应先让用户明确「变色」是静态颜色、动画脉冲还是高光变化，再针对性排查。

## 6. 建议的下一步（按顺序）

1. **确认 PBR 覆盖率按新分支生效**
   - 硬刷新测试页；Network 里确认 `vehicles/19281.json` 的
     `Super_Conqueror_mtr` 同时有 `decalmask` 与 `maskMap`；
   - 确认查看器加载的是 `maskMap` 文件（`masks/1024x1024-e6c3...png`），
     `resolvedMask` 返回 `mask`=maskMap、`pbr=true`；
   - 确认 `Super_Conqueror_track_mtr` 因无 `decalmask` 被整块跳过。

2. **给负重轮做 UV/材质取证**
   - 28 个负重轮 primitive 全部使用 `Super_Conqueror_mtr`（已核实）；
   - 用 CPU 采样 **`maskMap.R`** 在这些 UV 的值（不是 decalmask.A）：
     实测 58/2160 非零，轮面典型为 0；
   - 若画面仍上色但 `maskMap.R` 为 0，检查 maskMap 的 `pngChannel`/UV 方向/
     shader 采样；若 `maskMap.R>0`，检查 UV 映射或该 GLB 的 UV 导出。

3. **验证 shader program 缓存修复**
   - 同车连续切换「缤纷」与 `anim_rating_battles_2022`（两者都有 BC/NM/RM，
     参数不同），确认第二款的脉冲参数和 `aniMask` 分支实际生效；
   - 当前实现：脉冲常量是 `wotbCamoPulseA/B` uniform，`customProgramCacheKey`
     已纳入 `aniMask`；回归用例锁定「不同常量共享 program 时 uniform 各自生效」。

4. **分离白色颗粒的来源**
   - 临时在 `projectedPaint` 中加调试开关（不要提交）：
     - 关闭 decal 法线；
     - 关闭 RM 混合；
     - 关闭脉冲/emission；
     - 只显示 coverage（maskMap.r）。
   - 让用户对比哪一种关闭后白色纸面恢复正常；这是最快定位“法线 vs RM vs 脉冲”的方法。
   - 视觉判定仍由用户做，agent 不截图验收。

5. **核对客户端 shader permutation**
   - 需要知道缤纷材质实际启用哪些 define：
     `TILED_DECAL_BLEND_NORMAL`、`TILED_DECAL_OVERRIDE_ROUGHNESS_METALLIC`、
     `TILED_DECAL_ANIMATED_EMISSION`、`TILED_DECAL_ANIM_MASK`。
   - 这些由材质属性/着色器变体决定，不能仅凭 look 字段推断。
   - 优先逆向 `0x86cf00`：它设置了哪些 material property、绑定哪些纹理、
     是否合成 decal。当前 Ghidra 超时，需要重开目标或换 Hopper。

6. **校验 decal RM 通道**
   - 对比 `baseRMMap` 与 `decalRMMap` 的纹理格式/通道顺序；
   - 用一张已知的 decal RM（例如 Boomfetti）在客户端/查看器里交换 R/G 做对照；
   - 只有拿到格式证据后才改映射，不能按“看起来像”来交换。

7. **校验脉冲相位/时间**
   - 检查 `phase.json` 对 Super Conqueror/IS-4 的批次是否覆盖当前部件；
   - 检查 `appearanceScene.show` 的 `now` 单位（秒）与客户端 `globalTime`；
   - 对比 `aniCamoParams.x/y/z/w` 的符号与窗口；
   - 如果白色区域一直处于 selector 窗口内，考虑 `aniMask`/coverage 的语义是否反了。

8. **最后才回到图案尺度/纹理精度**
   - 用户已明确“不是纹理大小的问题”；除非有新的同镜头对比证据，不要重复调 scale。

## 7. 约束与注意事项

- **不要做视觉验收**：不要用截图/浏览器读屏判断 3D 是否正确；视觉判定归用户。
  可以跑自动化门禁和 CPU/数据校验。
- **不要用统计阈值/内容统计决定语义**：遮罩通道必须由 PVR3 格式/客户端定义决定；
  不要按“哪条通道变化更多”来猜。
- **fail-closed**：无法确认的格式/通道/材质映射要报错或跳过，不要猜。
- **前端归 WotbTools**：`Project/frontend` 是冻结的调试副本；所有查看器改动在
  `WotbTools/frontend`。本轮未提交任何改动。
- **未发布**：`release/test-data` 是本地数据集；生产包/资产 origin 未更新。
  候选包的 `masks.json` 已修正通道，但正式发布需要按导出链重新打包/校验。
- **文档同提交**：若下一个 agent 改了行为，同步更新
  `Project/docs/index.md`、`Project/docs/tank-camouflage-client-re.md`、
  `WotbTools/docs/android/releases/5.11.0.md`（或对应 release note）。

## 8. 关键文件与入口

### Project（本仓库）

- `tools/export_tank_camouflage.py`
  - `pvr3_mask_channel()`：PVR3 通道规则；
  - `export_projection()`：遮罩/图案导出与通道写入。
- `tools/export_tank_camouflage_media.py`
  - `projection_image()`：PVR3/DDS 遮罩解码与通道；
  - `export_runtime()`：把 `masks.json` 的 `pngChannels` 写进
    `vehicles/*.json` 的 `pngChannel`。
- `tools/test_camouflage_pack.py`：PVR3 通道回归（5 tests）。
- `docs/tank-camouflage-client-re.md`：客户端迷彩逆向、UV/遮罩/材质说明；
  第 109 节起是投影材质扩展，含本轮通道修正。
- `docs/index.md`：进度总览（第 8/10 行有涂装相关条目）。
- 客户端 shader 解包：
  - `data/tmp_shaders_full/Shaders/Default/pbr-fp.sl`
  - `data/tmp_shaders_full/Shaders/Default/pbr-vp.sl`
  - `data/tmp_shaders_full/Shaders/Default/lit-materials-fp.sl`
  - `data/tmp_shaders_full/Shaders/normal-blending.slh`
- 关键 shader 行：
  - `pbr-vp.sl` 260–268：decal UV + 脉冲参数；
  - `pbr-fp.sl` 302–308：base normal/RM/mask；
  - `pbr-fp.sl` 360–421：decal 颜色/发光/法线/RM；
  - `lit-materials-fp.sl` 288–330：legacy decalmask/脉冲。
- 数据：
  - `release/test-data/datasets/11.22.0/camouflage/vehicles/19281.json`
  - `release/test-data/datasets/11.22.0/camouflage/masks/`
  - `release/test-data/datasets/11.22.0/camouflage/patterns/`
  - `release/test-data/datasets/11.22.0/glb/19281/model.glb`

### WotbTools（前端）

- `frontend/src/scene/tankViewer/projectedPaint.ts`
  - `resolvedMask()`：`decalmask` 门禁/一致性/通道；
  - `buildPaint()`：颜色、法线、RM、脉冲、emission 的 shader 注入；
  - `paintVehicle()`（涂装循环）：按材质/部件/缩放绑定。
- `frontend/src/scene/tankViewer/projectedPaint.animation.test.ts`
- `frontend/src/scene/tankViewer/appearanceScene.ts`
  - `show()`：`performance.now() / 1000` 作为动画时间。
- `docs/android/releases/5.11.0.md`：本轮 release note。

## 9. 常用命令

```bash
# 前端单测 / 类型检查（WotbTools/frontend）
npx vitest run src/scene/tankViewer
npx vue-tsc --noEmit

# Python 涂装导出回归（Project/tools；不要加 -I，否则当前目录不在 sys.path）
cd tools && python test_camouflage_pack.py

# 资产服务器（Project 根目录）
node scripts/serve_asset_pack.mjs 8123 release/asset_pack release/test-data/datasets release/diffs

# 检查服务端返回的遮罩通道
curl -s http://127.0.0.1:8123/v/11.22.0/camouflage/vehicles/19281.json \
  | python -c "import sys,json;d=json.load(sys.stdin);r=[x for x in d['masks'] if 'decalmask' in x['masks']][0];print(r['masks']['decalmask']['pngChannel'])"

# 检查 PNG alpha
python - <<'PY'
import numpy as np
from PIL import Image
p='release/test-data/datasets/11.22.0/camouflage/masks/1024x1024-30543139576a5e3a37c3a3fe5e77ea7b3e5ced31d3b07860cbfc0b5ece76c5af.png'
a=np.asarray(Image.open(p).convert('RGBA'))
print('R uniq',len(np.unique(a[:,:,0])),'A uniq',len(np.unique(a[:,:,3])),'A min/max',a[:,:,3].min(),a[:,:,3].max())
PY
```

## 10. 当前工作树状态（交接时）

- 未提交、未推送、未发布。
- Project 相关改动：
  - `docs/index.md`（修改）
  - `docs/tank-camouflage-client-re.md`（新增/未跟踪）
  - `tools/export_tank_camouflage.py`（新增/未跟踪）
  - `tools/export_tank_camouflage_media.py`（新增/未跟踪）
  - `tools/test_camouflage_pack.py`（新增/未跟踪）
- WotbTools 相关改动：
  - `frontend/src/scene/tankViewer/projectedPaint.ts`（未跟踪）：
    PBR/legacy 分路径覆盖、脉冲常量 uniform、cache key 纳入 `aniMask`；
  - `frontend/src/scene/tankViewer/projectedPaint.animation.test.ts`（未跟踪）：
    19 例，含覆盖分支与 program cache 回归；
  - `frontend/src/scene/tankViewer/appearanceScene.ts`（未跟踪）
  - `docs/android/releases/5.11.0.md`（未跟踪）
- 本地数据集 `release/test-data` 与候选 `masks.json` 已按 PVR3 规则重算，属于
  本地生成产物（gitignored），不在提交内容中。

## 11. 给下一个 agent 的第一条建议

先不要继续改覆盖率。先做三件事：

1. 让用户硬刷新，确认查看器对 `Super_Conqueror_mtr` 采样的是 **`maskMap`**
   （`resolvedMask` 返回 `pbr=true`、`mask`=maskMap），履带因无 `decalmask`
   整块跳过；
2. 用 CPU 采样负重轮 UV 的 **`maskMap.R`**（不是 decalmask.A），确认轮面为 0；
   若画面仍上色而 maskMap.R=0，查 maskMap 的 pngChannel/UV 方向/shader 采样；
3. 加临时调试开关分别关闭 decal 法线、RM、脉冲（并同车切换两款动画涂装验证
   program cache 修复），让用户指出哪一个关闭后白色纸面恢复正常。

这三步能把「PBR 覆盖没生效」「maskMap 的 UV/通道错」「法线/RM/脉冲」三类原因
分开，避免继续在错误的层面上反复修改。

## 12. 2026-12-02 接手结果：节日魔法 state GLB

「节日魔法」`set_dreams_ny24` 的客户端 SC2 没有 `ParticleEffectComponent`（组件类型仅为
`RenderComponent` / `MotionComponent` / `SkeletonComponent` / `ScenarioComponent` 等），
所有动态内容就是三个 state 的 3 个渲染批次（主体 + 两层 `AlphaBlendAdditive` 光效网格）
与 7 轨 DVAF 动画。因此该挂件不需要单独的粒子渲染器；state GLB 已覆盖其全部动态/光效。

本地 `11.22.0` 测试数据集已把 attachments 换成 75 GLB（`set_dreams_ny24` 为
`state-0/1/2`，555,212 / 570,344 / 556,304 字节），release
`20261202-holiday-attachments`，content digest `sha256:3a41c1be…`，`verify --full` PASS。
`attachments/index.json` 的每个挂载点写 `variants`，旧的无 state 后缀 GLB 已不存在
（HTTP 404）；`state-0.glb` 返回 200。WotbTools 的 `appearanceScene.ts` 每次加载从
`variants` 为整个挂件选一个 state（`attachmentVariantFiles`，同一挂件的所有挂点共享，
不会每个挂点独立随机），`setupAttachmentAnimation` 播放 11 s 动画并从 `loopStart=3 s`
循环，`setupCosmeticMotion` 把 `additiveTint` 材质转为 `SrcAlpha+One` 无光照 halo，
并按 `angleBlend` 做视角衰减。

回归：`npx vitest run src/scene/tankViewer/appearanceScene.test.ts
src/scene/tankViewer/cosmeticMotion.test.ts
src/scene/tankViewer/projectedPaint.animation.test.ts` → 29/29；`npm run typecheck` 通过。

测试页（需硬刷新，避免浏览器缓存旧 `attachments/index.json`）：

`http://127.0.0.1:5173/?view=agent-armor&localuser=1&admin=1&data=11.22.0&assets=http://127.0.0.1:8123`

后续（同日）：挂件粒子层已接入，`set_ghost` 的 4 层发射粒子、特斯拉炮的 144 层固定精灵、
火焰鱼叉的 3 层发射粒子均由 WotbTools `ambientParticles`/`ambientSprites` 渲染。导出器修正
了无 `sizeOverLife3ds` 时把 `sizeOverLife` 写成裸 `[0,1]` 的问题（运行时校验会整层拒绝）；
当前 attachments 为 1,052 件 / 242,176,396 字节，release `20261202-particle-fix`，content
digest `sha256:21fa8b1e…`，`verify --full` PASS。仍待处理：mesh/superEmitter/粒子条带层
（特斯拉炮 44 层、雪人 5 层）需要客户端对应的网格/条带运行时语义。
