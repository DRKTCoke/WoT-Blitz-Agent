# 外观资产基线、版本比对与 PR 交接

2026-12-03（Asia/Shanghai）。用户已审查未提交文件的范围，授权提交两个工作树内的正式代码、测试和文档。挂件、涂装、车库三类资产要进入各游戏版本自身的默认数据基线，版本变更页随后按两侧实际资产比对。用户因额度切换接手人，本轮停在下述状态。当前没有新提交、推送、PR 或线上资产切换。

## 工作树和暂存区

| 仓库 | 当前分支和 HEAD | 最后已读取的 `origin/main` | 现场 |
| --- | --- | --- | --- |
| `D:/Class/Rust/Project` | `feat/version-diff`，`1635b79` | `cd81675` | 已暂存 55 个正式文件，共 +11150 / −659。`tools/version_diff.py` 的新外观比对草稿在暂存区。`git diff --cached --check` 仅发现 `docs/handoff-camo-appearance-2026-12-01.md:565` 有多余文件末尾空行。本文是本轮交接时新增的未跟踪文件。 |
| `D:/Class/Rust/WotbTools` | `feat/agent-version-diff`，`f7237520a` | `90432c23b` | 已暂存 162 个正式文件，共 +10060 / −2268。后续的三语文案、组件、Android 版本、空白清理还在工作树，未重新暂存。原分支跟踪的 `origin/feat/agent-version-diff` 已消失。 |

审查前逐文件快照位于 `D:/Class/Rust/Project/release/2026-12-03-working-tree-review.md`。此前 Agent 有 1,769 个未跟踪文件，其中 `.tmp-blitzinfo/` 是本地浏览器取证目录。保留 `release/`、`.tmp-*`、`data/tmp_*`、`tools_835/` 和根目录临时 XML/YAML。WotbTools 的 `frontend/src/composables/useAuth.ts` 是 `?localuser=1` 的本机登录桩，仍未暂存，`frontend/.env.local` 也仅用于本机。提交其他正式改动时按路径复核，避免将这些本机文件带入提交。

WotbTools 的待重新暂存路径是 `android/gradle.properties`、`docs/android/releases/5.10.0.md`、新文件 `docs/android/releases/5.13.0.md`、`frontend/src/components/version-diff/VersionDiffItemChanges.vue`、`frontend/src/locales/feature-messages.json`、`frontend/src/scene/playback/ambientSprites.ts`，以及 `frontend/src/scene/tankViewer/` 下的 `attachmentMaterials.ts`、`attachmentMeshParticles.ts`、`attachmentParticleStripes.test.ts`、`attachmentParticleStripes.ts`。主线 `wotbVersion` 为 5.12.0，本工作树已写 5.13.0；接手后以实时远端主线再核实版本号。不要修改 Agent 的 WASM 发布版本来发资产。

两个当前分支均有陈旧基线。Agent 旧版本对比 PR #85、后续 #86–#89，以及 WotbTools 版本对比 PR #1132 和布局 PR #1167 已合并。未找到挂件专用的开放 PR。地图专用 PR 当前为 Agent #92 和 WotbTools #1166。提交前刷新两仓远端，核对这两个开放 PR 的已有文件和最新 SHA，避免重复提交地图改动或覆盖已合并的版本对比服务、装甲布局和维修功能。尤其 Agent 暂存区中的 `tools/serve_version_compare.py` 是当前旧分支的新增文件，主线已跟踪同名文件；应合并差异并保留主线的懒加载、预热和缓存。不要把现有脏工作树直接 reset 到主线，也不要强推覆盖其他工作。

## 资产基线和执行进度

线上目录 `https://assets.wotbtools.com/versions.json` 的最后一次只读核对如下。四份线上 manifest 当时都没有 `attachments/`、`camouflage/` 或 `garage/`。默认数据集为 `11.22.0`。现有上传账户已通过只读探测，资产服务器尚未写入。

| 数据集 | 核对时的线上 release | 既有 manifest 文件数 | 对应源和当前本地状态 |
| --- | --- | ---: | --- |
| `11.22.0` | `11.22.0-20261129-map-dynamics` | 7,843 | Steam `11.22.0.1379_7407169`，本地源 `release/t11_11220_work/Data`。已验收的三类运行时资产同在 `release/attachment-effects-expanded-acceptance/datasets/11.22.0-attachment-effects-expanded-r9`，可从中提取三个目录。其余目录沿用线上基线，不能把本地测试包整体覆盖到线上。 |
| `11.21.0_1` | `11.21.0_1-20261125-ui1` | 7,817 | `release/t11_11210_1_work/Data` 是 `11.21.0.1235_7376187` 加 474 件对应 SmartDLC 覆盖，车辆桥为同目录 `tank_id_bridge_11210_1.json`。三类导出进度见下方。 |
| `11.21.0` | `11.21.0-20261125-ui1` | 7,810 | 738 辆的原始 11.21.0 数据基线。尚未定位可用的原版客户端完整 `Data` 根。不能直接用 `_1` 根复用，因为 `packs_manifest.json` 明确包含外观注册、涂装图集、挂件和车库资源变更。若找不到原版源，保留此项阻塞并列明证据。 |
| `11.4.0.138-r5` | `t11r3-20261125-ui3` | 6,244 | 预览资产基线由原始 11.21 数据与 9 辆超测 XI 构成，见 `docs/game-data-sources.md` §2.7。已登记的客户端归档是 `WotBlitz_11.4.0.138_t11r3.zip`，预览标记 `11.22_supertest_tier11_6`。现有 `t11r3_core_work` 和 `t11r3_research_work` 是部分提取，尚未接出对应外观。需要按原发布的基线和预览覆盖提取，保留两个退役别名的指向。 |

- `11.21.0_1` 挂件已导出到 `release/attachments-11210_1-baseline`，实读 `index.json` 为 56 套、159 个 GLB、75 份源场景、9,542 个可加载配对、0 个挂载导出错误。该计数不等于所有粒子语义均已覆盖。
- `11.21.0_1` 车库已导出到 `release/garage-11210_1-baseline`，5 个场景，主车库为 `hangar_main_2022`。`hangar_platoon22` 有 1 个未解析纹理，出包前先从 `index.json` 核对具体条目及影响。此轮未传入缩略图目录。
- `11.21.0_1` 涂装进程仍在后台，统一执行会话 `59766`。最后回执是 1,683 张共享纹理、1,120 条注册、433 个命名材质预设、739 辆绑定，静态预览已到 175/433。命令先生成 `release/camouflage-11210_1-baseline-full`，成功后自动生成 `release/camouflage-11210_1-baseline-runtime`。临时 staging 目录由导出器管理，正式输出只有成功才出现。接手时先读本进程终态和产物清单，避免对同一目标重复启动。长任务按仓库规则后台执行。
- `11.22.0` R9 安装前已验证挂件目录 1,136 件 / 468,272,908 字节，九个魔术箱状态 GLB 及挂件 inventory 是与 R7 相比仅有的十个资产变化。该数据集仍是本地测试包。R9 的挂件逐文件 HTTP 哈希已通过，自动化已验证魔术箱互斥、车库内三个道具顺序与重播，以及魂引者、火焰鱼叉、评级指示器、超立方体、雪人、聚宝盆、Blitz mau5、特斯拉炮的既有路径。101 个挂件状态仍有 28 个部分覆盖，魂引者车库的场景雾和部分动作目标仍缺。

## 已写入版本比对的草稿

`D:/Class/Rust/Project/tools/version_diff.py` 的 `APPEARANCE_CATALOGS`、`appearance_catalog`、`diff_appearance` 和 `compare_pair` 已接线。`attachments` 使用客户端挂件注册键，`camouflageAppearance` 使用涂装注册键并排除已经在挂件域统计的 `customization` 项，`garages` 使用场景注册 ID。按类别比较资格和挂载、源动画/粒子依赖、预览资源、涂装参数与登记、车库布局光照及其媒体。提供 `summary.json` 和 `items.json` 的 `appearanceAvailability`，若一侧缺正式基线，则该类别不计真实增删。源内容变化与预览生成物变化使用不同字段。相关前端草稿已为三个类别和字段增加中英俄标签。

这部分还没有运行回归，接手时优先做以下验证和修正。

1. 用已有 R7→R9 包检查 `diff_appearance` 只归因到百变魔术箱的预览变化，用同包自比检查三类均为零变化。再跑实际 `11.21.0_1 → 11.22.0` 和反向比对，验证三类都可用、数量互为反向。补只有单侧基线、重复注册键、子场景/贴图文件和逐车挂载的针对性测试。
2. 草稿已比较涂装的 `catalog.json` 参数、封面和 GLB，但还未按 `patterns.json` / `masks.json` 的资源绑定比对相同逻辑路径下改变的贴图。补这一项，并验证挂件状态名到 GLB 与 `partial` 元数据的对应、车库默认 ID 和光照变化。采用注册键及真实声明，避免把清单的计数变化或重新压缩直接当成客户端玩法变化。
3. 核对在线比对服务合并后的版本号、缓存失效和发布方法，补外观列表的界面测试。`appearanceAvailability` 草稿只进数据契约，页面尚未明确展示缺失基线时的状态。产品测试跑 WotbTools 工作树，Project 冻结的 `frontend/` 保持只读。最终仍由用户做视觉验收。

## 完成提交与发布

先复查暂存与未暂存差异，重暂存已批准的正式改动，跑 `git diff --cached --check`。补齐数据侧 `docs/index.md`、`docs/data-inventory.md`、`docs/game-data-sources.md` 同批记录及最终哈希。使用远端最新基线完成两仓必要的集成测试，再提交并推到对应 PR。保持现有 PR 归属，确认没有才新建，跟进最终 SHA 的 CI 与全部审查面，无有效待处理项才收尾，不自动合并。

线上发布前按 [`AGENTS.md`](../AGENTS.md) 的不可变版本流程再次核对每个线上基线的 release 与 manifest，只叠加本次的三个外观目录。保留其他目录、默认数据集 ID、预览别名及回滚版本。先补历史基线，再更新现役并核对相邻版本的版本变更。新 release 重算逐文件 SHA，发布后从公网回读可用性和哈希。若同时有人发布地图或贴图，以新的实际线上 manifest 为起点重新叠加。源档案无法唯一确认的版本及资产明确标记阻塞，不能拿别的版本的资产冒充。
