# 代码与模块架构审查

2026-12-05 以本地 `5c45105` 为审查基线，同时核对抓取到的 `origin/master`（`84b7911`）。执行顺序、后续拆分和验收条件见 [清理计划](CODEBASE_CLEANUP_PLAN.md)。

## 范围与判定

以 Git 跟踪文件为范围，沿产品入口、动态注册、命令行、测试和公开接口复核可达性。删除需要同时满足无有效调用者、无外部或文档约定、替代路径已有验证。通过引用计数得到的名单是候选集。

本地基线有 785 个跟踪文件，其中 676 个为源码、测试或脚本。142 个前端 TS/TSX 文件中，135 个从生产入口可达，1 个为 Vite 环境声明，6 个属于文档明确留存的旧页面及专用模块，共 1,236 行。468 个 Python 文件中，按 AST 检查的 769 个非测试私有函数候选有 11 个未见普通引用，其中 7 个由 Pydantic 装饰器注册。

## 模块边界

审查开始时，选址求解器已共享建模目标与标量化公式，求解前的采样和归一化各自实现了三遍。本次将三份实现归入一个公共模块。选址公共评价是清晰的模块边界，同一输入应有相同目标顺序、数据类型和采样结果。梯度训练、搜索状态和发布结果各有调用约定，应保持独立。

任务状态写入使用数据库条件更新，能防止取消后被迟到的进度或结果覆盖。SQLite 与 PostgreSQL 是两个有效的存储适配器。场景导入的预览与确认从统一入口进入，仍使用农田模块的投影、栅格化和发布函数。

前端主要复杂度集中在地图工作区（基线 4,600 行），其后是地图渲染（1,357 行）。后端 API 总路由为 1,315 行。体积是排查线索，拆分优先级取决于能否隔离一次完整的用户操作。基线的 50 个前端 `.test.mjs` 中有 10 个直接读取地图工作区源码。合入远端的选址复核与本地助手更新后，交付版本的地图工作区为 4,766 行，后端总路由为 1,341 行。两处后续拆分的验收条件见清理计划。

## 已处理的代码

| 模块 | 判定依据 | 处理结果 |
| --- | --- | --- |
| 地图工作区 | `fastSaveProvenance` 及另外两个 React 引用只有写入。地图实际以 `saveFilterCase` 保存当前快照。 | 移除搜索结束后对整批候选位姿的额外复制，以及草稿、可行性显示的多余引用。 |
| 前端工具与请求 | 对前端、测试、脚本及文档复核名称。旧坐标转换、线路组辅助函数、文案、八个请求包装器仅剩声明。TypeScript 另报告三处未用局部量。 | 移除旧前端声明。坐标仍由 `SiteFrame` 与 proj4 处理。保留服务端公开接口及生成的请求类型。 |
| 场景写入 | 农田的旧预览、确认入口已由统一场景导入取代。用地编辑的旧重置没有调用方。 | 移除两条遗留写入路径。保留栅格化、旧目录清除和现有发布逻辑。 |
| 任务、助手与发布 | 两个无条件 SQL 写方法、助手旧内存读取和发布包旧枚举函数均无有效调用方。插件依赖声明要求 Pydantic v2。 | 移除四个私有函数和 v1 回退。运行时注册的字段校验器保留。 |
| 选线结果面板 | 空结果提示引用了已退出界面的原始 Pareto 切换操作。 | 有建筑净距门槛时显示实际门槛和空结果，去掉无对应操作的提示。 |
| 面板连线测试 | 原测试依赖另一组临时编译目录，所有 npm 测试命令均未调用。 | 接入 `npm run test:scheme-panels`，执行其原有的边缘、边界和偏移断言。 |

选址公共评价的接口（Interface）接受场景、建模配置和位姿，返回位姿及按名称组织的目标。删除测试（Deletion test）能区分两类情况。删除无人消费的候选副本后，保存流程已经包含全部所需信息。若去掉公共归一化实现（Implementation），三个求解器又要自行维护采样、评价和标量化之间的约定。共享这段实现可以把数值修订集中在一处。

核心清理涉及 29 个源码、测试及配置文件，新增 156 行、删除 510 行。前端删除了 13 个工具或常量导出、8 个请求包装器、3 个只写引用及其构造逻辑。历史页面的 1,236 行单独统计。

### 可复查的删除清单

| 位置 | 已移除的声明或路径 |
| --- | --- |
| `frontend/src/map/map_workspace.tsx` | `fastSaveProvenance`、`rememberFastSave`、`landuseDraftRef`、`feasibilityVisibleRef` |
| `frontend/src/map/` | `site_frame.ts` 中的 `mercatorToLngLat`、`lngLatToMercator`、`siteRing`；`site_edit.ts` 的 `clampSitePoint`；`scene_build.ts` 的 `buildStageLabel`；`landuse_draft.ts` 的 `LANDUSE_PREVIEW_NOTE`、`WATER_CORRECTION_PREVIEW_NOTE`、`CLASS_CORRECTION_PREVIEW_NOTE` |
| 其他前端工具 | `routing/routing_portfolio.ts` 的 `groupNeedsReview`、`sameRouteGeometry`、`publishedBundleUnchanged`；`experiment_name.ts` 的 `filteredExperimentName`；`agent/memory.ts` 的 `SOURCE_LABELS` |
| `frontend/src/api.ts` | `saveRoutingExperiment`、`saveExperiment`、`previewCadLanduse`、`confirmCadLanduse`、`clearCadLanduse`、`createLanduseEdit`、`updateLanduseEdit`、`deleteLanduseEdit` 八个无调用者的前端包装器 |
| 后端、数据与发布 | `SQLiteJobRepository._update`、`PostgresJobRepository._update`、`agent_routes._read_memory`、`masking_pipeline.bundle._bundle_names`、`landuse_edits.reset_landuse_edits`。农田模块清除 `_preview_dir`、`preview_overlay_file`、`preview_zip`、`commit_preview`，统一导入仍使用原栅格化和发布逻辑。 |

已按使用方确认的范围删除全部六个历史页面及专用模块。可从 `f40067d` 读取删除前的文件。本地原基线、包含助手选线更新 `c6b469d` 的版本及远端新版分别重建，三组各自删除前后的 7 个生产文件逐字节相同。源码规模减少，已发布页面的下载体积相同。

任务状态在数据库原子条件更新处形成明确边界（Seam）。SQLite 与 PostgreSQL 各自实现一个适配器（Adapter），任务开始、进度、取消和终态的七个方法共享同一份策略。上层仍使用原 `JobRepository` 接口。

## 保留并核验的更新

| 变更 | 为什么保留 | 回归入口 |
| --- | --- | --- |
| 精确 CPU 选址排序与分批策略（`1bfedeb`） | 候选排序和同分排序会影响后续整条搜索轨迹，CPU 路径有独立作用。 | `tests/test_guided_cpu_selection.py`、`tests/test_guided_batch_plan.py` |
| 选线投影缓存与塔位地形、曲折系数（`1e941bc`、`90e90bc`） | 地图复用相同几何的投影。经纬度、地面海拔、塔基高差与最大坡度随塔位重评并保存，绕行系数 K 随整条线路保存。 | `tests/test_routing_terrain_refinement.py`、`tests/test_routing_workspace.py`、`tests/test_routing_reevaluation.py` |
| 既有线路交叉次数（`e6ed8b4`） | 有既有线路时，交叉次数参与搜索的目标比较，也可在最终方案表中筛选。 | `tests/test_routing_line_crossings.py`、`frontend/tests/ranking_browser.tsx` |
| 塔基到建筑的实际最小净距（`1c0358a`） | 结果表按当前几何的实际值筛选。搜索时设定的目标距离不限制表中可输入的米数。 | `tests/test_routing_building_clearance.py`、`frontend/tests/ranking_browser.tsx` |
| 共享既有电力线（`ad46c9b`） | 生成、重评和历史快照均有明确的数据来源，并区分多段几何。 | `tests/test_shared_power_lines.py`、`tests/test_existing_power_lines.py` |
| 线路删除请求（`5c45105`） | 删除使用 JSON 请求体并核验编辑修订，OpenAPI 依赖模块级请求模型。 | `tests/test_v0_api.py` |
| 远端选址编辑与局部复核（至 `84b7911`） | 最新远端增加了选址编辑持久化，同时改动地图工作区。应单独验证远端已有行为。 | 远端 `tests/test_scene_compute.py` 中原始结果和历史结果的编辑、子集复核用例 |

## 合并时发现的实际故障

| 复现场景 | 原因 | 修复及针对性验证 |
| --- | --- | --- |
| 远端旧选址案例另存返回 422 | 另存请求继承了写回原实验的校验器，仅提供来源实验也会被要求提交重评版本号。未经清理的 `84b7911` 有 20 个既有保存测试失败。 | 本地合并提交 `0c6ef57` 将两类请求的场景表单与写入校验分开。未提供版本时可另存，写回来源时需提供版本和稳定方案编号。 |
| 显式指定过期版本仍创建案例 | 普通与快速保存读取了当前场景，却未将客户端提交的版本与实际归档版本比较。两个独立 HTTP 回归均在修复前返回 201。 | 两条路径都核对实际读取的版本。过期返回 422，输出目录没有新案例。旧保存和定向复核共 29 个用例通过。合并前后的完整 OpenAPI 文档一致。 |
| 提供草稿自动保存回调时，选线仍可能在准备阶段被阻止 | `c6b469d` 对可选的启动阻塞标志使用了“有草稿”的默认值。标准地图显式传入阻塞标志，省略该标志的控制器调用方会提前返回。 | 控制器统一计算土地条件，左侧按钮和提交入口读取同一结果。Chromium 覆盖发布被阻止、保存失败、等待保存、成功后提交及重评中断重试。 |
| 前端生成的接口声明只含 47 个路径 | 后端实际发布 65 个路径，已提交的生成文件落后于运行时接口。 | 使用仓库锁定的 OpenAPI 生成器从合并版服务重新生成，得到全部 65 个路径。生成文件的行数单独看待，严格 TypeScript 检查与生产构建均通过。 |

最终生产构建的主 JavaScript 文件约 2,088 kB，gzip 后约 611 kB。旧页面退出构建早于这次删除。后续若以首屏加载为目标，需测量地图依赖、可延迟功能与网络传输各占多少时间。

## 保留项与局限

已确认历史页面仅保留在 Git 历史，文件清单与退役顺序见[清理计划](CODEBASE_CLEANUP_PLAN.md)。旧前端保存构造仍供 `save_experiment.test.mjs` 和 `site_size.test.mjs` 验证历史尺寸与请求格式。后续可把这些历史断言迁移到保存协议测试，再评估是否退役。公开静态资源 `frontend/public/basemap.jpg` 可由 URL 直接访问，内部引用数无法证明外部无人使用。研究脚本、CLI、插件注册、HTTP 公开接口和历史格式读取也有各自入口。此次验证覆盖的行为和计数见[工程实验记录](EXPERIMENT_LOG.md)，实际场景耗时沿用其中对应版本的实验记录。
