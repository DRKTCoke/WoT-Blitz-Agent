# 客户端数据导出与发布

## 1. 固定输入

- 为每个 dataset 保留独立客户端快照。记录 `version.txt.dvpl` 的客户端 build、DLC 清单和 DX11 正文的 SHA-256、动态本地化，以及源快照的逐件清单。SmartDLC 从基础客户端快照应用对应槽位的覆盖层。覆盖写入使用原子替换，避免改写基础快照的硬链接。
- 设置 `WOTB_CLIENT_SNAPSHOT=1`。所有导出器传入同一份只读 `Data` 或显式的本地化目录。`apply_data_version.py` 和 `finalize_data_version.py` 自动进入此模式。
- 增量以线上 `versions.json` 所指的不可变 release 为包基线。先比对 release ID 与 manifest SHA-256。`release/test-data`、本地历史候选和不同客户端版本只能用于各自环境。

## 2. 导出完整候选包

### 全量导出

`tools/export_data_version.py full` 从冻结快照创建独立工作目录和候选包。正式、超测和 SmartDLC 使用同一流程。构建当前提交的 Agent CLI，并准备已安装依赖的 WotbTools 前端和 vgmstream-cli。WotbTools 前端用于烘焙地面和车库缩略图。

```bash
python tools/extract_client_snapshot.py --zip "$client_zip" --out "$snapshot"
cargo build --release --locked
python tools/export_data_version.py full \
  --game-data "$snapshot/Data" --snapshot "$snapshot/snapshot.json" \
  --agent-bin "$agent" --frontend "$wotbtools/frontend" --vgmstream "$vgmstream" \
  --work "$new_work" --dataset-id "$dataset_id" --jobs 4
```

可用 `--bridge` 指定发布车辆集合及内部标识。省略时从当前客户端车辆注册表生成。需要本地化覆盖时用可重复的 `--localizations` 指定冻结目录。SmartDLC 先应用对应槽位的覆盖层，再使用覆盖完成的快照及逐件清单。导出器校验快照中完整的文件路径集合及 SHA-256。

全量入口重建车辆与模型 PB、炮管遮罩、研发与科技树、机制、该版原生 Equalizer、装甲和游戏数据、弹种、封面、悬挂、履带印、炮声、模型、涂装、挂件、车库、回放特效、UI 和地图。地图按原始场景和地形导出、归档俯视缓存、固定 `YX` 合成、物化变体和导出 2D 底图的顺序派生。最终包位于 `$new_work/pack`，烘焙缓存留在工作目录。

收尾核对客户端 build、源快照及研发清单 SHA-256 和逐车集合，然后把该证据及整包摘要写入 `data/data_version.json`。可传 `--release` 在收尾成功后自动 stamp 并运行整包验证。已发布的包保留原有契约和回滚能力。

缺少客户端 XML 明确引用的炮塔或炮管时，全量导出默认终止。经复核确认视觉及碰撞 GLB 都缺少该节点后，可用 `--unavailable-model-parts` 提供 JSON 数组，逐项填写 `[车辆 ID, 炮塔局部 ID, 炮管局部 ID, "turret" 或 "gun", 节点编号]`。发布包保留这些配置的数值和原版模型，`model_mapping_error` 标记对应配置无法渲染，缺失节点的索引为 null。封包逐项核对产物和声明。声明中已存在的节点、未声明的缺口、重复项和无匹配项均终止导出。

### 按严格计划增量导出

先用 `plan_data_version.py --strict` 对照两份冻结快照并提供完整 `--tank-bridge`。使用 `tools/export_data_version.py incremental --base-pack "$base_pack" --plan "$plan" --bridge "$bridge"`，同时传入目标客户端 `--game-data`、`--agent-bin`、`--work` 和 `--dataset-id`。入口验证基线，运行 `apply_data_version.py` 和 `finalize_data_version.py`，收尾复算客户端文件摘要。新车从同一快照生成车辆和模型 PB 及炮管遮罩，经 `--pb-dir` 和 `--gun-mask-slices` 接入。变化影响外观时提供同版 `--camouflage-dir`、`--attachments-dir`、`--garage-dir`。延期地图变更和只运行部分 handler 的候选包不能进入发布。缺少可信基线或完整计划时，从冻结快照走全量入口。

`--refresh-manifest` 只更新文件清单。新 release 的 stamp 强制校验完整性与逐文件内容。已 stamp 的目录保持不可变，补件也生成新 release。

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

## 4. 清华云盘独立资产入口

WotbTools 的 TX1 网关通过 `https://wotbtools.com/cloud` 提供统一入口。版本目录、manifest、版本比较输入等 `.json` 和 `.pb` 文件由阿里资产服务器供给。模型、地图场景、贴图及其他文件从清华云盘供给。普通 GET 由网关解析云盘下载地址，再由客户端直接下载正文。Range 等请求仍由网关代理。

云盘保存每个已发布版本的完整副本，包含阿里同步分发的小文件。两处共用同一个网关索引，以文件路径选择来源，以 SHA-256 和长度核对字节。阿里的小文件按内容摘要存至 `/srv/wotb-assets/diffs/input-objects/v1/<sha[:2]>/<sha>.gz`。网关对照索引校验阿里返回的正文，错误时返回 502。

从要发布的已 stamp release 准备文件树，`--pack` 可重复，输出需位于同卷的新目录：

```bash
python tools/prepare_cloud_asset_snapshot.py \
  --pack /path/to/releases/<release-id> --default <dataset-id> \
  --content-addressed --out /path/to/new-snapshot
```

工具从 `asset_release.py` 复用 release 契约，预检逐件 SHA-256，输出 `upload/` 和私有 `index.json`。`upload/` 中的对象是硬链接，准备和上传期间保留源 release，不得原地修改。通过 WotbTools 上传工具把缺失对象加入清华云盘专用的只读分享目录。先回读验证云盘的完整快照，再从同一份索引和本地对象准备阿里小文件。

```bash
python tools/prepare_cloud_small_origin.py plan \
  --snapshot /path/to/new-snapshot/index.json --out small-inventory.json
python tools/prepare_cloud_small_origin.py seed \
  --inventory small-inventory.json --objects /path/to/new-snapshot/upload/objects \
  --out small-seed
# 把工具、清单及种子目录传到阿里资产机，再执行以下命令。
python prepare_cloud_small_origin.py install \
  --inventory small-inventory.json --root /srv/wotb-assets \
  --provided small-seed --missing small-missing.json
```

按阿里报告的待补清单续传时，`seed --inventory` 可读取 `small-missing.json`。安装复验仍用完整清单。启用或回滚前，确认缺件清单为空，并检查候选索引所需的小文件均可从阿里回读，再原子切换 TX1 网关索引。切换后从统一入口逐件回读改动路径，并复验版本清单、模型的 Range 请求和版本比较。需要从完整云盘副本恢复分发时，移走 TX1 上的 `/srv/wotb-cloud-assets/ali-small-v1.enabled` 并重启云盘网关，然后复验目录和文件。默认生产域 `assets.wotbtools.com` 仍在提供完整发布包。切换默认客户端入口并验证回滚后，才可安排释放旧包中的大文件空间。

全量迁移另用 `tools/prepare_cloud_origin_inventory.py --archive <metadata.tar.gz> --out <snapshot>`。在资产机的发布锁下读取 `versions.json`、`current`、`datasets`、`diffs` 和 `releases/*/{manifest,version,delta}.json`，流式归档到迁移工作机。工具生成现役私有网关索引、每个公开对象的原始读取路径、历史元数据和唯一对象清单。现役任务按冻结清单复制；`stage_cloud_origin_history.py` 可通过已授权的 SSH 身份把历史独有对象流式读取到本地对象库，逐个校验后落盘。网关按 `objects/<sha[:2]>/<sha>` 回源，保留根入口、`/v` 别名和 `/diffs`。暂存完成的候选需经过逐件哈希回读才能启用，原始 release 保留到回滚演练通过。

部署步骤见 [WotbTools 云盘代理手册](https://github.com/A158Coke/WotbTools/blob/main/deploy/assets/cloud/README.md)。
