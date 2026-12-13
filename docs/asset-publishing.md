# 客户端数据导出与发布

## 1. 固定输入

- 为每个 dataset 保留独立客户端快照。记录 `version.txt.dvpl` 的客户端 build、DLC 清单和 DX11 正文的 SHA-256、动态本地化，以及源快照的逐件清单。SmartDLC 从基础客户端快照应用对应槽位的覆盖层。覆盖写入使用原子替换，避免改写基础快照的硬链接。
- 设置 `WOTB_CLIENT_SNAPSHOT=1`。所有导出器传入同一份只读 `Data` 或显式的本地化目录。`apply_data_version.py` 和 `finalize_data_version.py` 自动进入此模式。
- 增量以线上 `versions.json` 所指的不可变 release 为包基线。先比对 release ID 与 manifest SHA-256。`release/test-data`、本地历史候选和不同客户端版本只能用于各自环境。

## 2. 导出完整候选包

1. 用 `plan_data_version.py --strict` 对照旧、新客户端快照，提供完整 `--tank-bridge`。`--preview-bridge` 只补充预览车辆。新车用同一快照生成 `tanks.pb`、`models.pb` 和 `gun_mask_slices.json`，通过 `apply_data_version.py --pb-dir ... --gun-mask-slices ...` 接入。版本变化涉及对战地图时重走地图派生链。[*数据源和格式*](game-data-sources.md)
2. 增量使用 `apply_data_version.py`。逐车模型、碰撞、断带及涂装相位由模型导出器一起生成。全量从源缓存使用 `scripts/export_asset_pack.py`，先更新模型、封面与内容框、配置器、弹种、履带印、悬挂、炮声和地图缓存。重打包会覆盖 ground，之后依次运行俯视合成、地图变体物化、2D 底图导出和 manifest 重算。俯视缓存必须带 `ground=true`。[*地图派生顺序*](game-data-sources.md#55-俯视合成均衡档地面的朝向契约与重烘)
3. 按变化重导 `camouflage/`、`attachments/`、`garage/`。涂装注册集变更须跑 `export_tank_camouflage.py --all`，再用 `--runtime-from` 生成发布版。使用同客户端的 `--localizations`。挂件与车库各有独立导出器和逐件 inventory。要复用整个资源域，先验证客户端文件和它消费的本地化没有相关变化。
   目录名（`names`）按客户端语言表 + 动态本地化载荷重算：`export_tank_camouflage.py --refresh-from <线上同字节 runtime 包> --localizations <cdn-localizations> --localizations <dynamicContentLocalizations-<slot>>` 只重写 `index.json`/`inventory.json`，其余文件硬链接不变。动态本地化载荷是累积的，名字键对所有带涂装域的版本一致有效；基线缺键会让版本比对出现 identity 幻影差异，发现后应在**所有**带涂装域的数据集上以同一份载荷统一刷新，而不是逐对修补。
4. 所有新候选包在 stamp 前通过 `finalize_data_version.py` 收尾。正式、超测和 SmartDLC 走相同检查。基础包仍由步骤 1、2 提供车辆表、研究、音频、地图场景及其派生文件。以下全量命令从本版 `tanks.pb` 生成挂件和涂装车辆表，并重导所有车辆模型、碰撞、相位、断带、涂装及运行包、挂件、车库与缩略图、回放特效、七组 UI 和地图基地。完整导出时无需手工执行步骤 3。使用干净的工作目录，`--frontend` 指向已安装依赖的 WotbTools 前端，用于离线烘焙车库缩略图。

```bash
python tools/extract_client_snapshot.py --zip "$client_zip" --out "$snapshot"
python tools/finalize_data_version.py --pack "$pack" --game-data "$snapshot/Data" \
  --snapshot "$snapshot/snapshot.json" --frontend "$wotbtools/frontend" \
  --export-all "$new_work" --jobs 4
```

ZIP 必须含唯一的 `Data/version.txt.dvpl`。解压读取该根下全部文件并验证 ZIP 成员 CRC，输出归档 SHA-256 及逐件 SHA-256，不按资源类别筛选。全量收尾对照 `snapshot.json` 检查实际文件集合与每个摘要。已物化 SmartDLC 覆盖层时，使用对应冻结快照的逐件清单（`schema=1`，`files` 为 Data 相对路径到 SHA-256 的映射）。可重复传入同版 `--localizations`。

增量计划使用 `plan_data_version.py --strict --new <已物化的 Data 目录>` 生成。严格检查通过后写入逐文件摘要集合的 `strict_source_sha256`，收尾时按实际 Data 重算。旧计划须重新生成，延期地图变更不能进入发布。使用 `--plan` 传入 apply 所用的计划，变化影响外观时必须传入相应的 `--camouflage-dir`、`--attachments-dir`、`--garage-dir`。已有分节也校验同版索引及逐件 inventory。断带、UI、回放特效和地图基地每次重导。共用场景的地图键依据 terrain 中的 SC2 路径复用解析结果。若缺少可验证的基线和计划，使用全量模式。

`--refresh-manifest` 只生成中间清单。收尾检查车辆覆盖、地图、UI、声音和查看器引用，把数据版本与文件摘要绑定到 `data/data_version.json` 的 `finalized`。新 `stamp`（含 `--dry-run`）强制验证该记录和整包 SHA-256，任何内容变化须重新收尾。已 stamp 的目录不得重写。新包 `verify` 复核完整性契约，历史不可变包仍可按旧契约验证和回滚。

**旧版补件**可以用冻结客户端独立重导一个资源域。旧版缺少可信客户端来源时保留现有线上 release，并在总账记录缺口。禁止用其他版本的几何文件填齐计数。

完整重打地图包后，用同 generation 的俯视缓存和客户端底图继续生成派生文件。渲染缓存如仍在旧包的 `overhead/` 中，先用 `archive_overhead_bake.py --clear-pack` 成对归档。

```bash
python scripts/export_asset_pack.py --data "$data" --out "$pack" --map-index map_index.json
python tools/composite_overhead.py --pack "$pack" --all --write --render-dir "$renders" --base-dir "$data/cache/maps"
python tools/materialize_destructible_variants.py --pack "$pack" --map-index map_index.json
python tools/export_2d_basemaps.py --pack "$pack"
python scripts/export_asset_pack.py --data "$data" --out "$pack" --refresh-manifest
```

## 3. 发布、回读和回滚

执行 stamp 或校验新版契约的机器须同步同一代码版本的 `tools/asset_release.py`、`tools/asset_completeness.py`、`tools/camouflage_pack.py`、`tools/pack_incremental.py` 和 `tools/common_io.py`。只在本地完成收尾后，使用完整候选清单生成差异包。单独的资源 overlay 仍需在未 stamp 目录完成收尾。

1. 用 `asset_overlay_bundle.py prepare --complete --base-manifest <origin-manifest> --overlay <candidate> --bundle <delta.zip>` 生成完整 manifest 对应的字节差异。已独立验证的同版补件可以省去 `--complete`，此时 `--overlay` 只放已核准的新增或替换文件。
2. 上传到 `/srv/wotb-assets/incoming-<batch>/`。主机使用 `asset_overlay_bundle.py materialize --base releases/<old> --bundle <delta.zip> --out releases/<new>`，或按对象库流程 import/materialize。增量打包器验证基线 manifest，原有内容通过硬链接复用。[*对象库操作*](asset-store.md)
   `cp -al` 克隆之后，`manifest.json`/`version.json`/`delta.json` 与上一 release 共享 inode：重算或改写这些元文件必须 **unlink + 临时文件 + `os.replace`**，用 `open('w')` 截断会把上一 release 的同名元文件一起改坏。overlay 差异清单必须保留命名空间前缀（`camouflage/…`），否则文件会落到 release 根的错误层级。
   上传前确保候选包内不含俯视烘焙中间件 `overhead/*.rgba`（按图 64 MB；先用 `archive_overhead_bake.py --clear-pack` 归档到 `release/overhead-bake/`），否则目录遍历会误传临时文件。
3. 给新 release `asset_release.py stamp`，生成 `delta.json`，以 `asset_release.py verify --pack <release> --full` 对所有文件重算哈希。切换前确认目标 dataset 仍指向本批使用的基线，再运行 `dataset.sh link`。默认版本只由 `dataset.sh default` 管理。
4. 公网回读 `versions.json`，并运行 `asset_overlay_bundle.py verify-origin --url https://assets.wotbtools.com/v/<dataset> --release <new> --bundle <delta.zip>`。该命令校验公开版本身份和 manifest，并重新下载所有新增或变更的文件比对 SHA-256。运行 WotbTools `deploy/assets/verify.sh`。保留上一 release，回滚使用 `dataset.sh rollback`。COS 仅用于旧版回滚。
   Caddy 对未内容寻址文件使用短 TTL（`max-age=300, must-revalidate`），排障“浏览器仍显示旧图”时先排查 300 s 缓存窗口（App 原生代理带 `If-None-Match` 条件重取，换内容即时生效）。
5. 新正式版本追加 `data/version_lineage.json` 的相邻关系。核对浏览器在线版本比对，以及仍依赖 `/diffs` 的客户端使用的静态派生数据。数据总账记录本次正式 release、文件数、回读结果与缺口。[*数据总账*](data-inventory.md) · [*版本比对通道*](game-data-sources.md#58-版本变更-diff-通道diffs2026-11-27)
