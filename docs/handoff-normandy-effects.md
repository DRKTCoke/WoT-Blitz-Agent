# Normandy 地图动态效果交接

交接日期为 2026-11-29。用户在本地验收中反馈 Normandy 的动画效果仍缺失，随后选定岸边浪花、水面和烟火等环境效果。在 WotbTools 的「极致」画质对照 Steam 11.22.0 客户端。交付须涵盖可运行的本地回放和用户侧视觉验收。

- Agent 仓在 `D:\Class\Rust\Project`，负责客户端解析、资产导出和发布。
- WotbTools 仓在 `D:\Class\Rust\WotbTools`，负责回放渲染、场景测试和 Android 版本同步。
- 两个 checkout 都有并行任务的未提交改动。先核对 `git status` 与逐文件 diff，再合并本任务的片段。

## 已完成与待接入

| 工作 | 交接状态 | 位置 |
| --- | --- | --- |
| 回放水波时钟 | 已写入 WotbTools。移除材质装配对水面的排除，`uTime` 使用既有回放时钟。地图预览取初始帧 | `frontend/src/scene/sceneryAssembly.ts`、`playback/renderLoop.ts`、`mapPreviewAmbientClock.test.js` |
| 水波回归 | 当时运行全部场景测试，177 个文件、1972 项通过。此结果只覆盖水波时钟及此前代码 | `sceneryMaterials.materials.test.ts` 与 `sceneryMaterials.materials-contract.test.js` 同步了验证 |
| 浪花深度修正 | 补丁存于 Agent 的临时目录，待接入和验证。极致档成功绑定折射时令水面 `polygonOffset=false`，降档切回旧透明路径时恢复偏移 | `tmp_analysis/normandy-ambient/frontend/src/scene/playback/waterReflection.ts` 与对应测试 |
| 进场火焰导出 | Agent 源码已接线。真实 Normandy 场景重导成功，GLB 回读得到 10 个固定火焰图层 | [导出器](../tools/export_map_ambient_sprites.py)、[GLB 接线](../tools/export_map_glb.py) |
| 火焰前端 | 材质、图集加载、回放时钟接线和单测都在暂存目录。待应用到 WotbTools、编译和验证 | `tmp_analysis/normandy-ambient/frontend/src/scene/playback/{ambientSprites.ts,ambientSprites.test.ts,mapAssets.ts}` |
| 动态烟雾 | 已定位客户端进场发射器、图集和属性。待导出常规粒子并实现随时间采样的渲染 | 下文「烟雾」 |
| Normandy 新包 | 当前产物是单张地图的重导 GLB。待制作独立资产候选、跑本地验收并走阿里云发布流程 | `release/normandy-fx-11220-export/33_neptune_nt.glb` |

交接时 WotbTools 实际 checkout 仍是 `wotbVersion=5.10.7`。暂存版本使用 `5.11.0` 并带 release note，应用前以实际版本和发布状态为准。暂存目录还含 `docs/frontend/replay-workspace.md` 的拟改动。该目录是补丁素材，应逐文件比较、合并，尤其注意 `mapAssets.ts`、Android 版本文件和公共文档。同目录的 `prepare.cjs` 是生成记录，已经对暂存的 `ambientSprites.ts` 做过原位替换。

## 岸边浪花与水面

客户端场景在 `D:\SteamLibrary\steamapps\common\World of Tanks Blitz\Data\3d\Maps\33_neptune_nt\33_neptune_nt.sc2.dvpl`，Steam build `26588673`。

- `all_wawes.sc2` 下有 24 个可见的 `Dec_nt_wawes.sc2` 平面，质量组件要求 `Decoration Objects=ON`。叶材质 59086–59109 继承父材质 59110 的 `waves_nt.tex` 与 `wavesMask_nt.tex`。实例具备 `AlphaBlend`、`AlphaMask` 与 `TEXTURE0_ANIMATION_SHIFT`。早期审计只查了父材质的直接引用，把有效贴片误报为孤立材质。实现落地时修正文档里的相关判断。
- 当前基线包和本地重导件都保留 24 张浪花、两套 UV、独立 alpha 掩码与 `[0, 0.035]` 的滚动速率。水面法线两层速率是 `[0.005, 0.005]` 和 `[-0.05, 0.05]`，水波时钟修改已生效于源码。
- 浪花高度约为客户端 z=14.570m，主水面网格为 z=14.551m。客户端 `WaterPerPixelRealReflectionsRefractions.material` 使用不透明写深度的水面状态。WotbTools 旧的负偏移可能让接近水面的浪花在部分观察距离被水面遮挡。暂存修正按水面渲染路径切换偏移，后续用合成平面和真实材质锁定深度顺序，再由用户验收远景与近岸效果。
- 使用真实贴图、标志位与渲染状态决定行为。沿用地图预览冻结、回放暂停和回拖重复相位的约定。

## 进场火焰与烟雾

`ActionComponent` 的 `act.event=1` 是进场事件，`act.type=1` 是启动粒子。只看到 Action 祖先无法区分进场启动和破坏事件。Normandy 的舰船、民房、掩体与部分水花都有进场动作。实现发布时同步修正 [地图渲染审计](map-render-align-audit.md) 和 [数据源文档](game-data-sources.md) 对粒子的旧描述。 [DAVA ActionComponent](https://github.com/the-tuxedo-cat/dava.engine/blob/31625a6ae5f66c372089cbc436ed850102366154/Sources/Internal/Scene3D/Components/ActionComponent.h)

### 当前已导出的固定火焰

- 两个 `ShipFire` 发射点，每处两层。选择客户端 `HIGH,HIGHEST` 发射器，并按需要解析 `clone` 的 `reference.id`。本地图集是 `Gfx/Particles/ParticlesHigh/FireBig/fireBig.packed.webp.dvpl`。RIFF 的 `extr` 块给出 30 帧、原始帧尺寸与图集矩形，全组 15 FPS、2 秒生命周期、固定 X 轴朝向。作者 LOD1–3 启用。
- 三个 `fire_bunker` 发射点，每处两层。它们也是单粒子、固定位置的图层，按作者关闭 `frameOverLifeEnabled` 的配置使用首帧，透明度和混合模式独立。掩体的常规烟雾是另一个发射器。
- 当前导出写 `scenes[0].extras.ambientSprites`。每个条目带位置、尺寸、朝向、pivot、图集帧矩形及 trim、生命周期、帧插值、RGBA 和 LOD。暂存前端按 `uTime` 更新图层，挂到同一地图坐标转换下。GLTF 贴图依赖在 `assembleMapScenery` 装载，随地图组释放。
- 前端暂存代码尚未编译。补一项真正使用多帧图集的自动化 shader 用例，覆盖混合下一帧、相邻帧 trim、`uTime` 播放与回拖、LOD 切换和换图释放。固定火焰来自 1 张公共图集，GLB 已回读核对数量。

### 烟雾

先接 `FireHouse` 的 3 个 `smoke1` 发射层。它们进场即启用，是圆域发射器 `type=2`，半径 4、内径 0，主方向 `[0,0,1]`，无局部或全局力。烟雾层基础速率 60/s、变化 3/s，寿命 0.5 加 1 秒随机量，速度 0.8 加 0.4 随机量，带随寿命变化的尺寸与透明度曲线，LOD1–2 启用。源贴图为 `Gfx/Particles/alpha/fog_white.txt.dvpl`，其描述符明确给出 `texture0.packed.webp` 内的帧矩形。

- 复用导出器的图集读取，扩充明确支持的常规粒子字段。DAVA 圆域采样以平方根缩放随机半径，角度由发射角、变化量和低差异序列决定。按源码核对发射范围和速度方向，再实现位置随粒子年龄推进。保存并使用作者的曲线，避免以图层名、亮度或 alpha 分布推断类别。
- 客户端使用实时帧步和随机数。为了暂停与回拖可复现，可用按实体标识稳定的种子及固定步长复算，交付说明应记录这一差异。
- 掩体长寿命烟雾、燃烧坦克烟雾包含作者风力。单独接入受力积分与持续时间。掩体单粒子火焰的静态贴图只覆盖该发射器下的两层。

[DAVA ParticleEmitter 类型](https://github.com/the-tuxedo-cat/dava.engine/blob/31625a6ae5f66c372089cbc436ed850102366154/Sources/Internal/Particles/ParticleEmitter.h) · [DAVA 粒子生成与更新](https://github.com/the-tuxedo-cat/dava.engine/blob/31625a6ae5f66c372089cbc436ed850102366154/Sources/Internal/Scene3D/Systems/ParticleEffectSystem.cpp) · [DAVA 朝向与四边形绘制](https://github.com/the-tuxedo-cat/dava.engine/blob/31625a6ae5f66c372089cbc436ed850102366154/Sources/Internal/Particles/ParticleRenderObject.cpp)

## 资产基线与接手顺序

- 上次线上核验通过的默认 11.22.0 release 是 `11.22.0-20261129-map-dynamics`，本地基线在 `release/11.22.0-map-dynamics-local`，7843 件，内容摘要 `sha256:f2a4509aa248df248e3fbd61c51b60f46484c6487e5ede58e2d31e6e55686016`。继续发布前重新核对 [线上版本清单](https://assets.wotbtools.com/v/11.22.0/version.json)，避免覆盖后到的资产更新。
- 已重导文件为 `release/normandy-fx-11220-export/33_neptune_nt.glb`，44,028,496 字节，SHA-256 为 `f69a6f4272ccd7f71af7f122bbf082d3a40ee4680e6416c2d8027de5b82c6fb2`。与本地基线的 `nodes`、`meshes` 数组完全一致，变体映射仍为 42→nt0、58→nt1、59→nt2。地图 42 Normandy 和 58 Normandy - Hills 共用 `map/neptune/scenery.glb`，59 Normandy - Beach 指向 `map/neptune_02/scenery.glb`。按候选包索引更新这两个路径，保留其他资产。
- 合并前端暂存补丁后优先跑 `ambientSprites.test.ts`、`waterReflection.test.ts`、`mapPreviewAmbientClock.test.js` 和场景材质测试，再跑 `vitest run --silent=true --reporter=dot src/scene`、`test:shader-check` 和 `typecheck`。Python 依赖与前几轮相同，`PYTHONPATH=tmp_analysis/map-ultra-deps`，重导入口是 `tools/export_map_glb.py --scenery-only --map neptune --output-dir <独立输出目录>`。给导出器补图集元数据、动作资格和固定层筛选的回归。
- 本地基线的 Vite 5174 与资产端口 8124 在交接时返回 200，8124 仍提供旧基线。为新候选另开本机资产端口，把实际 `assets`、`data=11.22.0`、`q=ultra`、`view=agent-replay` 和 `localuser=1` 写进验收链接。按 WotbTools `docs/frontend/local-testing.md` 校验本地 WASM 和资源入口。视觉由用户验收，重点对照播放时岸线浪花、舰船火焰和地面烟雾，以及暂停和回拖。
- 资产候选及发布遵守 Agent `AGENTS.md`。独立候选目录重算清单、stamp、生成 delta 并全量校验。阿里云以不可变 release 发布，用 `dataset.sh link` 切换并验证公网逐文件 SHA-256。前一轮可参考 `tmp_analysis/map-dynamics/{prepare-assets.py,glb-delta.py,verify-origin.py}` 的流程，按当前 manifest 与 Normandy 两个目录调整目标范围。
- 完成后同步 [进度索引](index.md)、[数据清单](data-inventory.md)、[数据源](game-data-sources.md) 和 WotbTools Android release note。后台执行长时间导出、构建和校验，使用任务完成通知。
