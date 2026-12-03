# 外观资产基线、版本比对与 PR 交接（第二轮）

2026-12-03（Asia/Shanghai），第二轮交接。本轮由续接 Agent 完成 Project 仓提交与主线合并、11.22 涂装基线重导、实包比对验证、服务器空间清理和 WotbTools 前端契约；**WotbTools 的主线合并尚未完成**，尚余 13 个冲突文件。本文取代同日第一轮的交接内容。

## 0. 用户口径（覆盖第一轮）

**用户 2026-12-03 明确指令：全部改动一并提交（含地图、天空/表面流图、WG 模块等），交接稿中“避免重复提交地图改动 / 把地图文件移出本次提交”的旧口径不再适用。** 本轮已照此把地图相关文件纳入 Project 提交与合并。WotbTools 侧同理，ambient/地图相关文件已包含在功能提交中。

## 1. 仓库状态（精确）

| 仓库 | 分支 | HEAD / 状态 | 远端基线 |
| --- | --- | --- | --- |
| `D:/Class/Rust/Project` | `feat/version-diff` | 功能提交 `6175726`（外观三类导出器/测试/文档 + version_diff 外观域）；合并提交 `67d9cba`（merge `origin/main` `cd81675`）。工作树干净，未推送 | `origin/main` = `cd81675`（#91 track damage 已并入） |
| `D:/Class/Rust/WotbTools` | `feat/agent-version-diff` | 功能提交 `8760855ad`（163 文件：装甲查看器外观/车库/挂件、版本比对外观域、场景更新、Android 5.13.0）；**主线合并进行中**：`MERGE_HEAD=90432c23b`，13 个冲突文件未解决 | `origin/main` = `90432c23b`（含 #1165 track module damage、#1167 armor layout 等 313 个提交） |

WotbTools 本地登录桩（`?localuser=1`，dev-gated，**不得入库**）在 `frontend/src/composables/useAuth.ts`。合并开始前已 `git checkout --` 还原；补丁保存在
`D:/Class/Rust/Project/release/.handoff-2026-12-03/useAuth.patch`（gitignored，随本交接保留；另有一份在 `C:/Users/Administrator/AppData/Local/Temp/wotb-merge/useAuth.patch`，临时目录可能被清理；内容等同 WotbTools `docs/frontend/local-testing.md` §4.1 的桩）。合并提交完成后重新 `git apply` 恢复为工作树改动。

## 2. 本轮已完成

### 2.1 Project（已提交、已合并主线）

功能提交 `6175726`：51 文件，+10,194/−633。

- 外观导出链：`export_tank_attachments.py`、`export_tank_camouflage.py`、`export_tank_camouflage_pack.py`、`export_tank_camouflage_media.py`、`export_tank_garage.py`、`attachment_preview_actions.py`、`export_attachment_{effects,motion,particles}.py`、`camouflage_pack.py`、`render_garage_previews.mjs` 及对应测试。
- `tools/version_diff.py` 外观域（相对第一轮草稿的修正）：
  - 挂载键 = **`模块/槽位`**（如 `turret_01/SlotType1`、`turret_02/SlotType1`）；同模块同槽位重复仍 fail-closed。修复了 R7/R9 上 `set_teslagun` 因同名槽位挂多模块而误报 `Duplicate attachment slot` 的问题。
  - 涂装 `tiles`：按导出器同一语义递归收集 `texture|colorMap|normalMap|rmMap`（含 `Gun/Turret/Mask` 后缀）引用，经 `patterns.json` 逻辑键 → 文件 → manifest sha256；同一逻辑路径内容变化可检出。缺失绑定 fail-closed。
  - 车库语义字段：`identity`、`default`（对比 `index.default`）、`layout`、`lighting`、`missingTextures`、`environment`、`scene`；**`preview` 已移除**——它是导出器渲染的派生缩略图而非客户端资产（11.21 基线未渲染，曾误报 5 个车库变化）。
  - 挂件 placement 的 `partial`/`error` 进入快照（导出覆盖缺口可见）。
  - 新增 `appearanceResources`：涂装 `patterns`/`masks` 资源表（逻辑键 → 内容哈希）的 added/removed/changed，写入 `items.json` 与 `summary.json`。
  - `APPEARANCE_VALUE_FIELDS` 白名单：小字段把 old/new 写进变化行；挂载矩阵、effects 场景图等大结构只报字段变化。
  - 单侧缺基线：`appearanceAvailability[label]={from,to}` 为 false，该类不计增删；`diff_appearance` 返回 4 元组。
- 合并 `origin/main`（`67d9cba`）：
  - `tools/version_diff.py` = 主线新版（`lazy_maps`/`_map_group_result`/`map_detail`/`MapNotInPair`）+ 外观块与接线；
  - `tools/test_version_diff.py` = 主线测试 + 12 个外观测试（**39 PASS**）；
  - `tools/serve_version_compare.py` = **主线版**（懒加载/预热/缓存，252 行），旧分支 153 行版本被取代；
  - `tools/export_tank_glb.py` = 主线 `track_damage` + 外观/挂件参数（`scene/preset/texture_motion/attachment_skin/attachment_switches`）；
  - `scripts/serve_asset_pack.mjs` = 保留 HEAD 的流式错误处理（`respondAssetError`），主线旧版被取代；
  - docs 冲突 = 两侧并集（`docs/index.md`、`data-inventory.md`、`game-data-sources.md`；可能存在重复段落，待整理，不得删主线内容）。
- 按用户指令纳入的地图/天空流图改动：`tools/export_map_ambient_sprites.py`、`tools/export_map_glb.py`、`tools/test_export_map_ambient_sprites.py`、`tools/test_export_sky_flowmap.py`。

### 2.2 WotbTools（已提交，合并未完成）

功能提交 `8760855ad`：163 文件，+10,162/−2,268。

- 前端外观契约：
  - `frontend/src/composables/useVersionDiffPage.ts`：基于主线 `useVersionDiffSelection` 版本重建，新增 `DiffAppearanceState`/`DiffResourceTable` 类型、`appearanceAvailability`、`appearanceMissing`、`appearanceResourceChanges`，并纳入 `hasData`。
  - `frontend/src/components/AgentVersionDiff.vue`：新增 `.vd-appearance` 块，显示“某类缺基线、未比较”和资源表 `+added / −removed / ~changed` 计数。
  - `frontend/src/components/version-diff/VersionDiffItemChanges.vue`：外观字段标签 fallback（`appearanceFields.<field>`）。
  - `feature-messages.json` 三语新增：`appearanceTitle`、`appearanceBaselineMissing`、`baselineFrom/To`、`resourceTables.{patterns,masks}`、`appearanceFields.{tiles,missingTextures}`。
  - 测试：`AgentVersionDiff.test.js` 新增“基线缺失 + 资源表”用例（该文件 19 PASS；连同 locales/messages + useVersionDiff 共 50 PASS）。
- 装甲查看器外观/车库/挂件渲染模块（新文件）：`appearance.ts`、`appearanceScene.ts`、`garageCamera.ts`、`garageLighting.ts`、`stageLighting.ts`、`tankShadows.ts`、`projectedPaint.ts`、`cosmeticMotion.ts`、`attachment*`、`sunShadow.ts`、`ambientSprites.ts`、`ambientParticles.ts` 等。
- Android：`wotbVersion=5.13.0`（主线为 5.12.0），新增 `docs/android/releases/5.13.0.md`。

### 2.3 WotbTools 合并进度（关键）

已解决并 `git add` 的冲突：

- `android/gradle.properties`（保留 5.13.0）
- `frontend/src/styles/tokens/scale.css`（取主线 parallax 变量）
- `frontend/src/components/AgentArmorView.vue`（保留我们的外观控件）
- `frontend/src/components/ArmorShotHud.vue`（取主线 shell 详情字段/样式）
- `frontend/src/components/version-diff/VersionDiffItemChanges.vue`（保留我们的字段标签与 v-else-if）
- `frontend/src/components/AgentVersionDiff.vue` / `AgentVersionDiff.test.js`（保留外观）
- `frontend/src/composables/useVersionDiffPage.ts`（主线 `useVersionDiffSelection` + 我们的外观 computeds，499 行）
- `frontend/src/locales/feature-messages.json`（保留三语外观键）
- `frontend/src/scene/tankViewer/tankScene.ts`：以主线类型化宿主（`TankHost`/`TankPreparedHost`/`requireTankResource`）为底座，移植我们的车库相机、展台/车库光照、阴影地板、`appearanceScene`、`textureAnisotropy`、`getVisualModel`；`initTankScene` 返回增加 `appearance`。459 行。
- `frontend/src/scene/tankViewer/tankApi.ts`（主线类型化工厂 + `setAppearance`）、`tankArmor.ts`（`setPenetrationMode` 加 `S.appearance.show()`）、`tankLoop.ts`（`setCollisionMode` 加 `S.appearance.show()`）、`tankApi.test.ts`（取主线）
- `frontend/src/scene/viewer/debugUi.ts`（取主线弹着点标记同步）
- `frontend/scripts/browser-armor-mobile.mjs`、`browser-armor-shot-readiness.mjs`、`browser-home-reduced-motion.mjs`、`browser-version-diff-mobile.mjs`、`test-armor-mobile-geometry.mjs`（均取主线新版）
- 发布说明 `docs/android/releases/5.8.2/5.8.3/5.9.0/5.9.1/5.10.0/5.11.0/5.12.0.md`（取主线）
- `docs/frontend/{architecture,design-language,ui-system}.md`、`docs/features/battle-playback.md`（并集）

**剩余 13 个冲突（未解决）**：

```
frontend/src/components/HomePage.vue
frontend/src/components/HomePage.test.js
frontend/src/scene/playback/mapAssets.ts
frontend/src/scene/playback/publicApi.ts
frontend/src/scene/playback/renderLoop.ts
frontend/src/scene/playback/sceneAssembly.ts
frontend/src/scene/playback/sceneState.renderSettings.test.ts
frontend/src/scene/playback/sceneState.ts
frontend/src/scene/playback/sessionRuntime.ts
frontend/src/scene/playback/vehicleModelAssets.ts
frontend/src/scene/sceneryAssembly.ts
scripts/android-release/check_agent_diffs_ready.py
scripts/android-release/test_agent_diffs_ready.py
```

建议策略（主线架构作底座，移植我们的功能接线；不要整体取旧版）：

- `HomePage.vue`/`HomePage.test.js`、`publicApi.ts`、`scripts/android-release/*`：**取主线**（`resolveComparisonVersions` 新 catalog 形状、`S.applyRenderSettings`、新版发布检查）。
- `mapAssets.ts`：主线 `resolveSceneryExtras(gltf, ctx.stale, noteAsset)` 的 stale/asset-note 流程 + 我们的 `buildAmbientSprites(gltf)` / `buildAmbientParticles(gltf)` 与 stale 时两级 group dispose 合并。
- `renderLoop.ts`：主线播放核心（`updateSunShadowFocus`、去掉空闲跳帧、`applyRenderSettings` 预览时钟）与我们地图预览挂钟/ambient 调试字段合并。
- `sceneAssembly.ts`：主线 context lost/restored 监听、`S.dynResCtl`/`bindHost` 绑定 + 我们的 `configureSunShadow`/`S.sunShadow` 接线。
- `sceneState.ts`：主线 `RenderTarget`/`applyRenderSettings`/`contactShadowCtl` 架构 + 我们的 `S.syncSunShadow` 与画质切换逻辑；拿不准时以主线为底座补接线。
- `sessionRuntime.ts`：主线 `disposeCore()` 与我们的 `rebuildRenderer` 合并（主线的标注/相机/上下文释放 + 我们的 renderer 重建）。
- `vehicleModelAssets.ts`：主线 catch 分支 `deps.disposeObject3D(model)` + rethrow，合并我们的 `neutralizeDefaultMetalness`/`dropDuplicateGunMasks`。
- `sceneryAssembly.ts`：主线 flowmap 字段（`skyFlowByMatIndex`/`surfaceFlowByMatIndex`）与我们 ambient/材质接线合并。

## 3. 基线与实包验证（本轮证据）

### 3.1 11.21.0_1 三类基线

- attachments `release/attachments-11210_1-baseline`：56 套 / 159 GLB / 9,542 个可加载逐车配对 / 0 unresolved；effects 75 场景；`gameVersion` 11.21.0.1235_7376187。
- garage `release/garage-11210_1-baseline`：5 场景，默认 `hangar_main_2022`；**无缩略图**（导出未传 `--preview-dir`；`preview` 已从语义 diff 移除）。
- camouflage `release/camouflage-11210_1-baseline-full`（19,870 件 / **23.92 GB**）与 `-runtime`（7,927 件 / **9.80 GB**）：1,120 项 / 739 车 / 1,683 图案 / 1,400 遮罩引用（1,395 图）/ **433/433** 静态预览 / 0 vehicleErrors。

### 3.2 11.22 涂装重导（关键发现）

**R9 的 `camouflage/` 是旧导出器世代，不能作为 11.22 涂装基线。** 证据：用当前代码从 11.22 客户端重导同一皮肤样本（`skin_it20_car_comb_45t` / tank 10113），GLB 与 11.21 基线**逐字节一致**（sha `53659240…`, 21,179,536 B），与 R9 的 `5c505af9…` / 21,167,892 B 不同。R9 仍可用于 attachments（当日 18:07 重导）与 garage（12-01 同代）。

重导命令：

```
python tools/export_tank_camouflage.py --game-data release/t11_11220_work/Data \
  --bridge release/t11_11220_work/tank_id_bridge_11220.json --all --jobs 4 \
  --out release/camouflage-11220-baseline-full
python tools/export_tank_camouflage.py --game-data release/t11_11220_work/Data \
  --runtime-from release/camouflage-11220-baseline-full \
  --out release/camouflage-11220-baseline-runtime
```

结果：`camouflage-11220-baseline-full` 20,010 件 / **24.17 GB**、`-runtime` 7,975 件 / **9.97 GB**；1,136 项 / 742 车 / 1,699 图案 / 1,407 遮罩引用（1,402 图）/ **441/441** 预览 / 0 vehicleErrors。

### 3.3 实包比对（`release/.diffpacks/{11.21.0_1,11.22.0}`）

构建法（可复现）：硬链接复制 `release/asset_pack_11210_1_r2` 与 `release/asset_pack_11220`；只写入外观元数据 JSON（attachments：`index.json`/`effects/index.json`；camouflage：`index.json`/`catalog.json`/`patterns.json`/`masks.json`；garage：`index.json`），并把对应导出 `inventory.json` 的逐文件 `{path,bytes,sha256}` 追加进 manifest——**媒体不复制**（diff 只读 manifest 哈希）。11.22 侧涂装用 `release/camouflage-11220-baseline-runtime`，挂件/车库用 R9。

验证结果（`compare_pair` 双向）：

- R7→R9：仅 `set_emobox`（百变魔术箱）`previews` 变化，attachments/camouflage/garage 其余零；同包自比三类与资源表全零。
- `11.21.0_1 → 11.22.0`（正向；反向逐项互反已核对）：
  - attachments：45 changed（effects 26 / mounts 23 / vehicles 9 / identity 1）。样本：共享材质 `BlinnPhongAllQualities.material` 在 11.22 更新；`set_teslagun` 5 辆由未解析变已解析、4385 挂载矩阵更新。
  - camouflageAppearance：16 added / 0 removed / 625 changed（vehicles 588 / identity 5 / previews 27 / registration 7 / appearance 1）。
  - garages：0（布局/光照/环境/场景一致）。
  - resources：patterns +16 / masks +7 / masks changed 3。
  - diff 产物：53 文件 / **0.58 MB**（`/diffs` 通道用，不含媒体）。

## 4. 服务器空间（已执行清理，不可逆）

- 清理前：40 GB 盘，20 G 用 / 18 G 可用；对象库 `gc --dry-run` 0 可回收。
- 已删除（用户授权）：
  - `wotb-assets-initial-20261019.tar` **4.19 GB**（`releases/initial-20261019` 5,766 文件全部命中对象库，独有内容 0）；
  - 已导入的 incoming（map-ultra 1.09 G、map-dynamics 0.40 G、11.21-r2/11220-r2/relic/sounds/t11p2* ≈0.1 G；manifest 全部 `missing=0`）；
  - 旧涂装候选 `incoming-11.22.0-20261128-camouflage1` **0.81 GB**（25,376 条中 17,533 条不在对象库，从未发布）；
  - 旧 APK 9 个（保留 `5.11.1`/`5.11.2`/`5.12.0`）。
- 清理后：**13 G 用 / 25 G 可用**；对象库 gc 仍 0；45 个 release 独有内容合计仅 0.39 GB（不建议删 release）。
- 上传预算（内容寻址去重，按 R9 涂装计，与重导同尺寸）：11.21.0_1 外观 10.67 GB（唯一 10.02 GB）、11.22.0 10.84 GB；**两版并集 17.94 GB**；其中涂装 `models/`（皮肤静态预览 GLB，版本专属）**15.92 GB**，非 models 约 2.0 GB。分两批顺序上传（import 后在主机 `asset_store.py prune` 并清 incoming）峰值安全；两版落盘后约剩 7 GB。
- `11.4.0.138-r5` 预览基线（预计 ~10 GB）**仍放不下**；`11.21.0` 原版数据源（完整 `Data` 根）**仍缺**。仅当用户接受裁剪（不发布 `models/` 则两版合计 ≈2 GB）或扩容/再清 APK 时才可推进。

## 5. 续接步骤（按顺序）

1. **完成 WotbTools 合并**：按 §2.3 策略解决剩余 13 个冲突；`git add -A`（先确认 `useAuth.ts` 不是桩）；`git apply useAuth.patch`（或按 §4.1 重建）；`git commit --no-edit`。
2. **类型检查与测试**（`D:/Class/Rust/WotbTools/frontend`）：
   - `npm run build`（vue-tsc 会抓出移植遗漏，如 `S.appearance`/`setGarageLighting`/`textureAnisotropy` 的类型）；
   - `npx vitest run src/components/AgentVersionDiff.test.js src/locales/messages.test.js src/composables/useVersionDiff.test.js`（当前基线 50 PASS）；
   - 再跑更广（vitest 全量 / `npm run test`）。
3. **推送与 PR**：两仓各推送分支（两分支均无对应开放 PR；Project `feat/version-diff`、WotbTools `feat/agent-version-diff`）；PR 目标 main。每次 push 后按 AGENTS.md「PR review rounds」补扫 conversation / inline / 未解决 thread；CI 用后台 watch，退出码必须是 gh 的退出码。
4. **Project 文档**：本轮改动已在同一提交/合并里带 docs（`docs/index.md` 外观条目、`data-inventory`、`game-data-sources`）；若补写本轮服务器口径/11.22 重导结论，与代码同批。
5. **资产发布（未执行）**：按 AGENTS.md 不可变 release 流程；只叠加 `attachments/`、`camouflage/`、`garage/` 三个目录；11.22 涂装用 `release/camouflage-11220-baseline-runtime`（**不要用 R9**）；11.21.0_1 三类用 §3.1 基线；对象库 import → materialize → `dataset.sh link`；manifest 逐文件 SHA 复核 0 mismatch；公网逐文件回读。
6. **11.4.0.138-r5**：按原发布基线+预览覆盖导出三类；空间不足时先与用户确认裁剪口径。
7. **11.21.0 原版**：仍阻塞（缺原版客户端 `Data` 根）；不要拿 `_1` 根冒充。

## 6. 风险与注意事项

- **WotbTools 合并是本轮最大风险**：主线 313 个提交重构了 tankViewer/playback 的类型与模块（`sceneHost.js`、`RenderTarget`、`disposeCore`、`applyRenderSettings` 等）。已解决文件必须用 `npm run build` 验证；剩余冲突坚持“主线架构作底座 + 移植我们的功能接线”，不要整体取旧版。
- `frontend/src/composables/useAuth.ts` 本地登录桩绝不能入库；合并后工作树应保持未暂存改动（或按 §4.1 重建）。
- `release/.diffpacks` 是硬链接副本（直接写文件会穿透源包）；manifest 用 `os.replace` 写入，源包未改。可随时删除重建。
- R9 camouflage 世代陈旧已证实；任何发布/比对都不得直接使用 R9 的 `camouflage/`。
- docs 合并采用并集，可能出现新旧描述重复；整理时不得删除主线已有内容。
- 服务器清理不可逆（tar/incoming/旧 APK 已删）；对象库与 release 未动。

## 7. 快速校验

- Project：`python tools/test_version_diff.py` → **39 PASS**；实包复现见 §3.3。
- WotbTools：`cd frontend && npx vitest run src/components/AgentVersionDiff.test.js` → **19 PASS**。