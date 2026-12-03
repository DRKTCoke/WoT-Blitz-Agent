# 装甲查看器外观交接

2026-11-29。待完成事项是降低展台亮度，给涂装和挂件图卡使用客户端原生预览图，移除多余边框，并实现有客户端证据的动态效果。用户已要求暂时停用装甲查看器里的车库展示，以免拉远时被几何遮挡。五座车库的资产继续保留。此前的暂缓上传要求仍适用。

## 工作区与可用基线

- 资产与导出器在 `D:/Class/Rust/Project`。实际前端在 `D:/Class/Rust/WotbTools/frontend`。两个工作树均有较多已有改动，按文件和差异检查后续修改。
- 已验证的本地基线是 `release/viewer-11220-native-cosmetics/datasets/11.22.0`，版本 `11.22.0-20261129-viewer9`。manifest SHA-256 是 `6a161019eea63d94dd58c2c68660c01e927682280c5d943a14648f84ea9ae941`，13,427 件，13,436,416,109 字节。资产服务 8143 与 WotbTools Vite 5191 在交接时均返回 HTTP 200。
- 基线的车库开关 `ARMOR_GARAGE_ENABLED` 为 `false`。浏览器门禁已核对车库入口消失、无车库请求、展台仍有环境光。涂装与挂件基线已按传奇、史诗、稀有、普通降序，同组按客户端 ID 升序，现有简中、英文、俄文原名需随新候选保留。
- 客户端是 `D:/SteamLibrary/steamapps/common/World of Tanks Blitz/Data`，11.22.0.1379_7407169。安装的 `wotblitz.exe` SHA-256 是 `1a33f2ac03e7bc101d8642a8cc82a1cbef31d9bf696d051e32d1d28348878eaf`。下文的 PE 地址是此次静态分析使用的地址。
- WotbTools 在 Agent 仓可写根之外，按现有授权方式提交具体文件写入。共享 Web 运行时改动需要同步 Android `wotbVersion`，当前实际值为 `5.10.7`。

[基线装甲查看器](http://127.0.0.1:5191/?view=agent-armor&tank=6145&assets=http%3A%2F%2F127.0.0.1%3A8143&data=11.22.0&heatmap=0&camview=front_left)

## 展台与图卡

以下四份 WotbTools 修改草稿在 `release/.native-preview/wotbtools/`，旁边各有原文件的 `.orig`。它们还未写入实际前端。迁移前比对当前文件与 `.orig`，有并行改动时按差异合入。

| 相对 WotbTools 的路径 | 已准备的内容 |
| --- | --- |
| `frontend/src/scene/tankViewer/tankScene.ts` | 展台已改为默认车库方向光 + IBL 与按太阳强度归一曝光（2026-12-01）；旧的展台主光、轮廓光与 0.8/1.15 曝光常量已移除。 |
| `frontend/src/components/agent-armor/ArmorAppearanceControls.vue` | 有库存图标时优先使用原图。原实现对传奇涂装优先用 `iconBig` 对应的百科车辆封面。无库存图标时的原生规则还需按下文落地。 |
| `frontend/src/components/agent-armor/ArmorAppearanceDialog.vue` | 移除图卡外框和内层图片底框，采用方形图片、文本下划线悬停态、选中勾和键盘焦点轮廓。默认项只保留文字入口。 |
| `android/gradle.properties` | 预备升级到 `5.10.8`。 |

### 客户端预览图来源

- 已解包的 `release/.native-cosmetics/CamouflageItem.yaml` 第 85–109 行直接绑定 `camoItem.texturePath`，有 `ulrImagePath` 时使用 URL 图片。当前 XML 的 `urlImage` 与 `urlImage2x` 仅出现于两项语音登记，涂装与挂件选择窗会过滤语音。
- `camouflages.xml` 的 `icon` 对应库存图。实查 455 款涂装和 56 套挂件各有可读的 `@2x.packed.webp.dvpl`，解包后为单帧 256×256 WebP。基线 `camouflage/icons.json` 和 `icons/` 已包含这些资源，原始 WebP 可以直接复用。优先保留原图字节及来源。动态的材质或挂件效果属于三维预览状态，库存原图继续独立使用。
- 其余 623 款涂装走原生纹样预览。静态分析已定位 `CamoDataProvider::CacheSprite`（`0x7a0830`）。它加载 `extended.camoInfo.textures[0]`（调用 `0xb23b20`），把整张纹理传给 72×72 的 sprite 构造函数（`0x7a0c67 → 0xe77130`）。调试名为 `FBO sprite for camo %d`，该调用没有颜色、第二张纹理或 UV 变换参数。还需要确认 `textures[0]` 具体取哪个声明槽及其覆盖顺序。当前前端 `general.colorMap ?? general.texture` 只能作为旧实现对照。可用 `steppe_taiga` 核对，YAML 同时声明 `ussr/ussr_s_01` 和 `ussr/images_pbr/ussr_s_01_BC`。
- 资产入口是 `tools/export_tank_camouflage_media.py` 的 `export_media`。图卡可复用当前 `patterns.json` 指向的原始纹样解码。确认映射前保留可见的缺图状态。验证 IS-4 精通、风暴及特斯拉炮分别使用 `CamouflagesShop/Skin` 或 `CamouflagesShop/CustomSet` 的图片，普通纹样使用已证实的原生槽。

## 挂件动态效果

Agent 仓已改 `tools/export_tank_glb.py` 与 `tools/export_tank_attachments.py`。选配的 `texture_motion=True` 让挂件 GLB 在材质 extras 中写入 `wotbTextureScroll`，字段为 `speed`、`offset`，有证据的加色材质另有 `additiveTint`。`MaterialLib` 的新字段解析就近继承的 flag、预设和 UV 属性，材质缓存键含动画参数。基础车模与旧调用默认保持原行为。最新版源码的加色分支还需复核实际导出。

`release/attachments-11220-motion` 已经成功生成，因此可当作滚动字段的检查产物。它有 56 套、72 个 GLB 和 8,759 个可预览配对，820 个配对仍有原来的材质或几何诊断。目录 75,442,327 字节，索引 SHA-256 为 `f5ea2632e18dc3fbcb60aadab6f151b9dc6de6000bb35bc13556a4551270c15c`，inventory SHA-256 为 `94c108f1e68576c7f0dc03b662e67b7317650b23d9098fdb1afc15e9f0b095d3`。该批五个变更 GLB 含滚动参数，三个光圈的字段尚无 `additiveTint`。这批目录还未接进任何候选数据集。

| 部件文件（`parts/` 下） | 已核对的动画材质 |
| --- | --- |
| `8d521e3ea280bcbc57cf8b81.glb`、`b1349f0e1d9bf9f95481a90b.glb`、`6d5cc4e4618e2f4494d9d393.glb` | 蓝、紫、橙光圈，`Material #26`，速率 `(6,0)` |
| `29195343ba54831182cece4f.glb` | 超立方体的 `set_tesseract_cubes`，速率 `(0.2,0.025)` |
| `7599274006aa9502a5c92d48.glb` | 遥控坦克履带和带面，分别 `(0,2)` 与 `(0,-2.46)` |
| `6daf5200008a4f2e40f35829.glb` | 客户端周年挂件候选 `Birthday_Ten_Trace_mtr`，声明 `(0,0.15)`。这批导出没有滚动字段，先核对当前活动配置、继承和实际材质实例。 |

客户端 `materials-vp.sl` 224–231、`pbr-vp.sl` 247–253 及 `lit-materials-vp.sl` 335–342 给出 UV0 规则。开启 `TEXTURE0_SHIFT_ENABLED` 时加 `texture0Shift`，开启 `TEXTURE0_ANIMATION_SHIFT` 时再加 `frac(tex0ShiftPerSecond * globalTime)`。负值走 `x - floor(x)`，沿用客户端 UV0 和原始图像行序。导出的 GLB 纹理可在装载挂件时按材质独立克隆，只更新使用 UV0 的纹理及矩阵，避免共享纹理串动。将更新和回收接进 `appearanceScene.ts` 的挂件层，保留炮塔、炮管锚点与切换取消处理。

光圈的 `Textured.material` 使用 `AlphaBlendAdditive`，混合为 SrcAlpha + One，关闭写深度和投影。片元着色器将样本乘以 `flatColor`。源 RGB 中大于 1 的值应继续保留，颜色分别为蓝 `(0.481009811,0.952133596,1.894409895)`、橙 `(1.397515535,0.832517087,0.267497301)`、紫 `(0.932043314,0.762215614,1.894409895)`。先用当前导出器重导到新目录并查 extras，再实现运行时无光照加色。骨骼、粒子、动画脚本还需按实际资源核对，原索引中的诊断继续保留。

## 涂装动态效果

`projectedPaint.ts` 现只混合静态底色。它把 `look.animation`、`spreading` 等当作部分支持，且 PBR 分支只读 `colorMap`。当前 86 个顶层 `isAnimated` 涂装中，52 个同时声明 PBR `colorMap` 与旧式 `texture`，34 个仅声明旧式纹样。可以先接入有明确纹样、遮罩及坐标证据的脉冲。覆盖层应按原生规则逐字段合并 `animation`，根 → 国家 → 车辆，保留显式关闭。

默认值由 PE 构造函数 `0x79157c–0x791629` 与 `pbr-vp.sl` 143–151 确认。默认 `isAnimated=false`、`aniMask=false`、`power=1`、`speed=1`、`aniAmplitude=.5`、`middle=.5`、`width=.1`、`smooth=.3`、`waveSpeed=2`、`waveLength=1`。递归复制再覆盖见 `0x7a99e9/0x7a99f8`，属性写入见 `0x865462–0x865557`。

```text
window = aniAmplitude * sin(t * speed)
x = (middle - .5 * width + window - smooth) / smooth
y = (middle + .5 * width + window) / smooth
z = 1 / smooth
w = .5 * power * (1 + cos(nativeVertexY * waveLength + t * waveSpeed))
selector = saturate(brightness * z - x) - saturate(brightness * z - y)
```

`w` 在顶点计算再插值。PBR 分支以 sRGB 纹样的 RGB 均值为 `brightness`，将 `tile.rgb * animMask * w * selector` 加入纹样后再转线性、按车辆覆盖混合。开启 `aniMask` 时，`animMask=tile.a`，底色覆盖使用车辆遮罩。普通分支以车辆遮罩与纹样 alpha 的乘积为覆盖。旧式材质的脉冲进入受光计算之后的发光累加。着色器出处为 `pbr-vp.sl` 270–276、`pbr-fp.sl` 的 `TILED_DECAL_ANIMATED_EMISSION` 分支及 `lit-materials-vp.sl` 356–362。

- 装甲查看器的基础坦克 GLB 会把部分静态节点矩阵烘进顶点。客户端 shader 的 `input.position.y` 取原始顶点空间。`export_visual(..., capture_phase=True)` 已加入试验入口，按导出批次节点保存逆矩阵的第二行到 `stats.nativeCamoPhase`。尚无候选资产写入或前端消费。可用该导出遍历复算源批次，并与当前基础 GLB 的节点关系和 POSITION 顶点数据精确核对，再输出小型映射供前端按 GLTFLoader 节点关联读取。无法核对的模型按原有部分支持提示处理。
- 仅有旧纹样时，原生 PBR 客户端在 `0x86cf00` 路径构建组合纹理（`0x86d701–0x86d820`），然后绑定 `decalColorMap`。直接把 `texture` 当作 PBR 原图缺乏依据。UV 变换顺序是先乘逐材质平铺比例与坦克参数 `textureTransform` 的逐部件 `scale`，再以 `(.5,.5)` 为中心应用 `tiledDecalTextureTransform`。YAML 角度与矩阵构造、逐部件 `shear`/`rotation`/`offset`、组合纹理解包及扩散时间推进有待核对。扩散模式 1 为噪声、2 为空间，单独于脉冲；效果暂按当前部分支持状态保留。
- 三个只读调查任务已随上轮中断。已有确定证据汇总在本文，未完成的重点是普通卡片的 `textures[0]` 来源、PBR 组合纹理、附属客户端动态资源。没有发生自动发布。

## 完成与验证

1. 合入展台与图卡草稿，完成原生图片绑定。检查前端文档及 Android 版本同步。前端工作在 WotbTools，Agent 仓的 `frontend/` 为冻结副本。
2. 接入已证实的脉冲与滚动效果，验证生效顺序、取消、切车和资源回收。重导挂件使用下列命令，运行时涂装索引与新增相位资料按同版候选的 manifest 登记。
3. 从 viewer9 建新本地候选，以硬链接复用未变更项。要改写的路径应在复制时排除，再把新文件放到这些路径。车库目录逐文件 SHA-256 应与 viewer9 一致。重算 manifest、stamp、catalog，执行 `tools/asset_release.py verify --pack <candidate> --full`。
4. 前端运行 `node node_modules/vue-tsc/bin/vue-tsc.js --noEmit -p tsconfig.app.json`，以及选择窗口、`appearanceScene` 和动画参数的定向测试。可沿用 `release/.native-cosmetics/picker-probe.mjs` 的自动浏览器测试方式，确认无车库请求、原图 URL 和原生顺序。新增断言应验证动效随时间变化并在移除后停止，覆盖负速率、UV0 与资源共享。请用户在本地复查亮度、图卡和视觉效果。
5. 按 `AGENTS.md` 补齐 `docs/index.md`、`docs/data-inventory.md`、`docs/game-data-sources.md` 及对应数据契约，刷新实际大小、计数与哈希。仅使用结构和声明判定资源语义。长跑任务在后台完成；遵守工作区关于可视验收和发布的约束。

```powershell
$env:PYTHONPATH = 'release/.camo-python;tools'
python tools/export_tank_attachments.py --localizations release/.native-cosmetics/cdn-localizations --localizations release/.native-cosmetics/dynamicContentLocalizations --out release/attachments-11220-motion-v2
```

系统 Python 不可用时，可用此次已验证的 `C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1123-915-0_26.1123.915.0_x64__3k8sg7r9htsxt/dependencies/python/python.exe`。基线外观契约和上一轮计数见 [涂装与挂件数据](tank-camouflage-client-re.md) 与 [车库资产](tank-garage-client-re.md)。
