# 代码地图

本文是当前仓库的阅读入口。先按“数据 → 建模 → 算法 → 实验输出 → 软件外壳”的顺序理解，
再进入具体文件。文件只在所属目录内承担一种职责；跨目录调用应遵守下面的依赖方向。

系统级架构、任务时序、跨模块数据对象和 Mermaid 总图维护在
[`markdown/V0_ARCHITECTURE.md`](V0_ARCHITECTURE.md)。本文只维护目录、文件职责和代码阅读入口；
不要在这里复制完整的任务时序或算法流程。

2026-12-05 的[代码与模块架构审查](CODEBASE_ARCHITECTURE_AUDIT.md)记录可达性与验证证据，[清理计划](CODEBASE_CLEANUP_PLAN.md)列出分批验收条件。

2026-12-22 的[软件问题审查](SOFTWARE_REVIEW_20261222.md)列出已复现的问题、影响范围、回归入口和待讨论项。

同日的[选址与选线算法核查](ALGORITHM_REVIEW_20261222.md)区分可行性误判、搜索漏解和模型适用范围。

`frontend/src/map/solution_context.ts` 维护方案集合的坐标归属与历史元数据校验，`frontend/src/map/use_site_reevaluation.ts` 管理重评提交、按任务恢复、终态处理与恢复记录的清理，`frontend/src/map/reevaluation_recovery.ts` 组装请求、校验归属并重建工作区；`frontend/src/map/decision_run.ts` 为自动载入和重试共用任务方案读取及坐标校验；重评恢复模块校验重评终态并一次生成更新后的保留和显示方案。`experiments/experiment_identity.py` 供案例目录和评价写入共用，负责实验目录校验与选址案例的场景归属。`backend/app/domain/site_pose.py` 定义即时评价与后台重评共用的位姿字段。完整口径见 `markdown/FRONTEND_IMPLEMENTATION_SPEC.md` 5.7。

场景区域清单与擦除、撤销接口在 `backend/app/api/scene_regions.py`。四类手绘区域的持久化与任务绑定在 `backend/app/infrastructure/scene_regions.py`，楼群选择与任务绑定由 `experiments/building_cluster_zones.py` 维护。手绘区域与收藏共用 `user_state_database.py` 的 SQLite 连接管理。前端 `frontend/src/map/scene_regions.ts` 按场景读取和提交区域，`scene_region_controls.tsx` 负责删除确认和失败重试。选址与选线工作区都从这份列表生成计算请求。

整轮方案重评入口为 `plugins/reevaluation_plugin.py`，复用现有场景上下文、目标评价和 Jobs。选线重评入口为 `plugins/routing_reevaluation_plugin.py`，评价实现在 `experiments/routing_reevaluation.py`。成功后的人工修改报告由 `experiments/routing_edited_store.py` 写入该实验的 `routes_edited.json`，原始 `routes.json` 和 `routes_all_pareto.json` 不覆盖。与另存共用评价，不运行选线搜索，也不重算 Pareto。计算占用及短数据锁在 `experiments/scene_lock.py`，输入快照与已发布场景目录描述在 `experiments/scene_store.py`。行为口径见 `markdown/V0_ARCHITECTURE.md`「任务流」。

```text
data/                 原始输入文件，只读，不放 Python 代码
data_tools/           四类数据 tool：读取、坐标转换、校验和标准化输出
modeling/             PyTorch 目标、约束、pose 和共享问题上下文
algorithms/           可替换的算法实现和多目标公共数学工具
experiments/          把数据、建模和算法组装成可运行实验，并写出结果
figures/              公共图件生成；不读取原始数据，也不计算目标
config/               dataclass 配置和默认 JSON
frontend/             React 用户界面
backend/              FastAPI 接口、用例编排和基础设施适配器
agent/                只读助手、偏好建模和方案推荐。提出编辑操作，确认前不改地图
worker/               生产形态下的后台任务进程入口
plugins/              显式注册的插件实现
tests/                小型、确定性的回归测试
markdown/             权威设计口径、运行指南和实验记录
deploy/               Docker Compose 部署编排
masking_pipeline/     卫星、分割、道路和 DEM 四文件流水线；由 worker 调用，不单独提供网站
```

## 当前模块关系

```text
浏览器 / CLI
    ↓ HTTP 或直接实验入口
frontend → backend/app → queue → worker → plugins
                                      ↓
                                  experiments
                         ┌────────────┼────────────┐
                         ↓            ↓            ↓
                    data_tools    modeling     algorithms
                         ↓            ↓            ↓
                      scenes  ←── ProblemContext ──┘
                                      ↓
                                  outputs
                                      ↓
                         backend artifact API → frontend
```

模块传输的核心对象是：

- 场景 bundle：统一 1 m 栅格、道路局部坐标、可选永农掩膜、坐标帧、版本和来源；
- 任务配置：场景、用户约束、算法参数、设备、随机 seed 和实验名；
- 问题上下文：对齐数组、约束掩膜、缓存和 evaluator；
- 算法结果：候选、目标值、可行性、Pareto 集、评价次数和执行信息；
- 实验 artifact：CSV、JSON、PNG、HTML、manifest 和输入快照。

依赖方向固定为：

```text
data_tools → modeling → algorithms
experiments 负责装配三者并写出结果
frontend/backend/worker/plugins 只通过任务和结果契约使用 experiments
```

`frontend/` 不读取 `outputs/`，`backend/app/` 不实现算法，`algorithms/` 不读取原始数据，
`modeling/` 不读取 tif/csv/GeoJSON。发现新文件无法归入这条方向时，先更新模块边界和本文，再实现代码。

## 研究代码

地图的三档「方案多样性」由 `frontend/src/map/solution_diversity.ts` 从已评价的可行候选逐层选取，`decision_run.ts` 读取实验快照，`map_workspace.tsx` 管理显示范围和未显示方案缓存。分层规则见 `markdown/GUIDED_SEARCH.md`，控件行为见 `markdown/FRONTEND_IMPLEMENTATION_SPEC.md`。

### 根目录和配置

- `pyproject.toml`：Python 工具链和项目元数据。
- `environment.yml`：研究环境及 CUDA/PyTorch 依赖。pip 包名单在 `requirements.txt`。环境变量 `PYTHONUTF8=1` 让默认文本编码在中文 Windows 上也是 UTF-8。
- `requirements.txt`：本机 `torch311` 的 pip 依赖，含 `requests`、`mercantile`、`transformers`。CUDA 版 PyTorch 仍只写在 `environment.yml`。
- `restart.sh`：先快进拉取当前分支，再停掉本仓库占用 8010 和 5176 的进程并重新启动。工作区不干净、不能快进或依赖安装失败时不停止正在运行的进程。停进程时跳过脚本自己。新进程没有就绪时退回拉取前的提交再启动。页面上的「软件更新」走同一脚本，密码是 `UPDATE_PASSWORD`。`--no-pull` 只重启当前代码：不拉取、失败不回滚、不改写页面读取的更新状态，Windows WSL2 部署的开机任务用它。
- `restart.ps1`：Windows 原生部署的重启脚本。不带参数对应 `./restart.sh --no-pull`，`-Pull` 对应 `./restart.sh`，Windows 上页面「软件更新」调用后者。按启动命令行里的日志路径认出本仓库启动的进程并停掉，跳过运行本脚本的进程及其子进程；端口被别的程序占着就拒绝。构建前端，后台无窗口启动 API 和决策地图，做同样的健康检查。文件须为带 BOM 的 UTF-8。
- `.gitattributes`：shell 脚本和 `.githooks/` 固定 LF。本机 `core.autocrlf=true`，拉取后若成了 CRLF，bash 跑不了 `restart.sh`。
- `config/default_config.json`：建模与算法参数唯一的取值处，不放算法实现。插件表单默认值、助手说明和测试都经 `load_default_config()` 读取它；变电站占地 `rect_w_m`、`rect_h_m` 也在这里，决策界面和接口都可以改。前端地图的初始尺寸仍单独写在 `frontend/src/map/`。
- `config/project_config.py`：各配置段的 dataclass，只定义字段和类型，不写数值默认值；`load_project_config` 对缺字段或多字段直接报错，`load_default_config` 缓存读取上面的 JSON。
- `validation_data/build_preferences.py`：生成固定的验证偏好权重表。
- `validation_data/preferences_step_0.1.csv`：验证集的确定性输入数据。

### `data_tools/`：数据处理工具

- `dem_tool.py`：读取 DEM，并重采样到统一的 1 m 局部栅格。
- `landuse_tool.py`：读取 landuse，执行类别映射并生成 obstacle mask。
- `landuse_prompt.py`：点击分割的可替换接口。当前占位实现明确报错，不加载模型。
- `traffic_tool.py`：读取 WGS84 道路 GeoJSON，按参考 GeoTIFF 或显式已准备场景网格转换局部坐标，按原始共享节点分段做拓扑保持简化，并生成与新线段一一对应的 Voronoi 图。
- `road_voronoi.py` / `road_voronoi_cuda.py`：最近连续线段标签的统一分派、原版 CPU 搜索及分块 CUDA 融合归约；精度和显存口径见 `markdown/DATA_MODULE_SUMMARY.md`。
- `demand_tool.py`：按数量和 seed 生成连续需求点。
- `io_utils.py`：研究产物的 JSON、数组和路径写入辅助函数。

数据 tool 不读取算法配置，也不计算目标函数。它们的正式输入输出口径见
`markdown/DATA_MODULE_SUMMARY.md`。

### `modeling/`：可微建模层

- `context.py`：`SiteProblemContext`，一次实验共享的 numpy/PyTorch 数据包；分别保存 HaulField 使用的土地约束掩膜，以及建筑硬评价使用的土地约束、道路退距和水体退距合并掩膜。道路退距是遥感类别 3 与 OSM 中心线并集的 1 m 距离变换，默认 5 m。水体退距是土地类别 5 的 1 m 距离变换，默认 5 m，只进入建筑硬掩膜。
- `pose.py`：raw pose 到 bounded pose 的参数化和边界计算。
- `masks.py`：候选矩形的 soft footprint 和 hard footprint。
- `dem_model.py`：DEM soft/hard 指标。
- `slope.py`：足迹内最大坡度，只用于报告。
- `footprint_terrain.py`：足迹内各用地类别占比和高程落差，只用于助手的方案分析。
- `logistics_cost.py`：一次构建道路端点图，并为一个进货原点预计算单源最短路；查询站址路径和分段长度，以专用异常区分真实道路不连通。
- `construction_cost.py`：保留的独立单点进站路径与对照接口，不再作为方案报告或地图黄线的权威路径；`rasterize_road_mask()` 复用 Gate 的 `_road_cells()` 栅格化规则，提供无宽度的 OSM 中心线格，再由 `context.py` 做建筑退距。
- `haul_projection.py` 负责进站接入口的邻近路段索引和精确投影。
- `haul_field.py`：一次优化建一次的进站距离场。用 Numba 加速多源 Dijkstra，按逐步水平距离加高程惩罚选路，长度和累计高差分别报告；进站固定八连通，斜步不抄障碍角。有进货原点时只让同一道路分量内的 Gate 初始化距离场；同时记录紧凑前驱、Gate 归属、道路接触点和接触路段。优化查表、方案报告和地图黄线由同一字段给出。可选的 `connector_blocked` 拒绝穿过永久基本农田缓冲区的 Gate 到道路中心线短线；不传时与原来相同。
- `haul_model.py`：距离场的双线性插值，只给前期梯度引导使用。格子中心上等于精确查表。
- `access_path.py`：直线进站路径，只留作对照测试。报告和搜索不再使用它。
- `obstacle_model.py`：障碍物 soft overlap 和 hard count/ratio。
- `road_model.py`：候选点到道路的距离。
- `demand_model.py`：候选点到需求点的加权距离。
- `site_model.py`：`SiteObjective`、`SiteConstraint` 和 `SiteModel`。改一个目标或一条硬约束时继承这里的类。
- `evaluator.py`：调用默认 `SiteModel`，保持原来的函数入口。
- `numpy_evaluator.py`：原版 soft/硬指标/精确进站评价装配，支持 CPU 和 CUDA 模型。
- `tensor_evaluator.py`：演化用的分批设备评价器，缓存硬掩膜与进站距离场；道路格候选保留精确 CPU 查询。

### `algorithms/`：算法层

- `guided_search/search.py`：决策界面的引导式多目标搜索。默认比较平整度、进站长度与累计高差；需求目标和进货原点按配置增加比较项。支配比较用精确查表，不收成权重。
- `guided_search/evolution.py`：配置后端分派、CPU 时选择 NumPy，以及两后端共用的退火日程与输出。
- `guided_search/numpy_nsga2.py` 保留 NumPy 演化的随机流。`guided_search/cpu_selection.py` 实现保持原前沿顺序的精确选择。
- `guided_search/tensor_nsga2.py`：设备常驻种群、批量锦标赛/算术交叉/高斯变异、约束分层、拥挤距离与环境选择。
- `guided_search/initialization.py`：原始高斯、均匀和田口采样，以及允许域内按面积均匀采样与实际方法选择。
- `guided_search/guide.py`：进化前的短程梯度引导；初始化和每步引导检查中心点硬格与原始多边形。损失不参加支配。
- `guided_search/batch_planner.py`：一次搜索按足迹窗口和剩余显存确定引导、评价、报告三个批次的上限以内的实际值；包含 Windows/Linux 主机物理内存查询。CPU 不查询显存，查询与预算口径见 `markdown/GUIDED_SEARCH.md`。
- `cma_es/`：CMA-ES 搜索核心和该算法的入口。研究脚本仍使用它。
- `multistart_adam/`：多起点 Adam 搜索核心和入口。
- `vae_like_multihead/`：VAE-like multi-head 模型、训练和入口。
- `common/`：多个算法共享的多目标工具。`site_evaluation.py` 提供选址批评价与固定归一化采样，`scalarization.py` 维护标量化公式；该目录也包含 `SiteSearch`、Weiszfeld 和 Pareto。
  其中 `cma_es/pareto.py` 与 `cma_es/weiszfeld.py` 只是兼容导出，不维护第二份实现。

每个算法目录中，`*_main.py` 只负责加载配置、组装实验和写输出；算法数学和搜索循环留在同目录的核心文件中。
算法口径见 `markdown/ALGORITHMS_MODULE_SUMMARY.md` 及其链接文档。

### `experiments/`：实验装配层

`validate_evolution_backends.py` 验证显式后端选择和无 GPU 的真实场景回退；`compare_tensor_nsga2.py` 在同一场景下对照旧 Git 版本与多个张量版种群规模，保存完整搜索耗时、显存及共同参考下的前沿质量。

`scene_files.py` 负责场景路径、读写保护、元数据与坐标帧，其中 `scene_display_frame()` 给模型网格装配研究域和显示窗口，建成场景、未构建预置场景和新建场景预览共用它；`scene_overlays.py` 负责地图图件及展示查询；`scene_publication.py` 负责道路产物备份、发布和回滚。整场景发布和目录登记由 `scene_store.py` 协调。

`scene_store.py` 还登记苍南/永嘉的固定四文件输入，把完整构建先写到临时目录再发布到 `scenes/`，并为未构建的预置场景提供真实 GeoTIFF 预览 frame。

其中 `publish_road_bundle` 是道路专用重建与外部道路导入共用的发布入口；备份、保护标记和故障恢复的唯一口径见 `markdown/DATA_MODULE_SUMMARY.md`「道路 bundle 发布与故障恢复」。

`import_road_shapefile.py` 提供外部折线路网的 ZIP/RAR/SHP 试验入口：按场景网格投影裁剪、保留属性和来源、调用现有道路 tool 生成候选，显式 `--apply` 后备份并发布道路 bundle，失败恢复旧道路。`tests/test_road_import.py` 保护这一独立试验链。

`admin_boundaries.py` 是行政边界只读显示图层的服务端：加载区域 GeoJSON、按场景 frame 转出的经纬度外框筛选要素后返回；口径见 `markdown/DATA_MODULE_SUMMARY.md`「行政边界显示数据」。

- `base_constraint_cache.py`：进程内 LRU，缓存道路、水体、高速建筑退距和永农进站缓冲的只读布尔掩膜。键包含源文件身份、本次输入数组内容摘要、实际退距或进站宽度、网格形状和缓存版本；缓存失效口径见 `markdown/MODELING_MODULE_SUMMARY.md`。不含禁区、可行域或整段约束 JSON。上限 400 MiB、16 条。`load_scene` 在场景锁内读完数组后记录文件身份，再交给 `context_from_arrays`；没有这份身份时直接计算，不入缓存。
- `site_context.py`：从已发布场景快照组装站址约束和共享进站距离场，供搜索、单点评价和重评使用。运输报告沿用轻量的数组读取，共用其中的进站掩膜规则。
- `problem_context.py`：调用四个数据 tool，构造一个共享的 `SiteProblemContext`。`scene_store.py` 把构建好的场景放在 `scenes/`，优化只读取这个目录；`scene_overlays.py` 从现有 DEM 生成不影响场景就绪状态的彩色地图缓存，以只读形式提供现有局部道路段，并提供建设可行性 PNG。`feasibility_overlay_cache.py` 按土地、道路和永农文件签名以及当前约束缓存这份 PNG，小场景同时保留道路栅格和道路/水体距离场；超过约 400 万格不保留距离场，退距改为沿源格子按同一 1 m 欧氏半径扩展，前端也不预取。不超过这个格子数时，当前场景会在空闲时预取同一张图。判定仍走原来的硬掩膜和 `<=` 退距比较。这张图不是旋转站址的完整判定，也不进入进站距离场。`constraint_mask.py` 在搜索前按用地类别和手绘禁区、可行域合成硬掩膜与软代价掩膜，不改写场景文件。`protected_farmland.py` 把确认后的永农栅格并入这组硬掩膜，并生成进站通行缓冲；没有该文件的场景不增加约束。`official_water.py` 在写出最终用地前，把 `masking_pipeline/data/regional/water_polygons` 里 `fclass=water` 的面按场景仿射变换栅格化并并入类别 5，其他类别跳过。`water_lines.py` 先把 `water_lines` 纠偏到遥感河道中心，再估计河宽。两端可靠且不超过 200 m 的缺口用两端河岸直线连成面；其余缺口沿纠偏后的官方线按已有宽度做窄走廊，只跳过明显拐折或贴着别的水面的局部。融合前的道路和建筑格子不改成水体。结果补进类别 5。建设可行性 PNG 同时包含当前水体退距。`landuse_patch.py` 把点击处的四连通同类区域收成禁区外环；`landuse_edits.py` 按场景保存人工分类图斑，并从原始场景基准栅格重建有效土地利用、建设掩膜和着色图层。`replace_landuse_edits` 在同一把场景锁里核对场景版本后，把整份图斑列表一次叠加、一次发布；内容相同则不写文件、不换版本。发布中途失败时，用暂存的旧文件把本次替换过的栅格、图和版本换回去。`haul_field_cache.py` 用安全数组文件和 JSON 清单在共享场景卷中发布按源文件/实际数组/通行约束（不含禁区）/原点寻址的 `HaulField`，同一键用 `.building/<key>.lock` 跨进程只构建一次，供 Worker、`site-report` 和 `pose-objectives` 跨进程复用，并负责原子写入、损坏回退和容量清理。`site_report.py` 汇总足迹坡度、运输成本和进站坡度。同一进程里，若搜索或精确重算已经发布过场景文件、通行约束、原点、进站高程权重和道路宽度都一致的已校验距离场，报告直接复用那一个对象；否则仍先查容量 1 的进程内缓存，再查共享距离场缓存。显式掩膜请求不走这条复用。不运行搜索。`launch_site_run.py` 在引导式搜索前取得并发布共享距离场，另存 `site_form_snapshot.json`，保留重现约束所需的已校验原始任务表单。
- `output_writer.py`：统一写入 CSV、摘要、候选图和 Pareto HTML。界面搜索由 `launch_site_run.py` 在临时目录写完后整体发布，覆盖失败保留旧实验，成功时不混入旧文件。`auto_result_retention.py` 在选址或选线正式发布后，按场景和优化类型保留最近 2 次已完成自动结果；手动案例和无法识别的旧目录不删除。
- `partitioned_search.py`：把统一场景安全中心范围切成矩形，限流并发运行有界 Guided Search，共享全局 HaulField，在全局坐标上复核候选并写入一个合并实验结果；算法口径见 `markdown/GUIDED_SEARCH.md`。
- `run_cma_es_region.py`、`run_multistart_adam_region.py`、`run_vae_like_multihead_region.py`：三个算法的命令入口。
- `validate_modeling.py`：小规模端到端建模验证。
- `compare_initialization.py`：固定场景及其余参数，对比高斯、均匀和田口正交初始化；保存阶段位姿及共同参考下的前沿质量。`plot_initialization_comparison.py` 只读取已完成结果，生成指标箱线图和阶段点位图。
- `diagnose_road_alignment.py`：道路坐标对齐的诊断脚本，不属于正式算法流程。
- `compare_road_voronoi.py`：原始 CPU 与 GPU 的完整栅格构建对照，包含原场景和明确标注的 9 km 压力场景，保存精确标签哈希、时间和显存。
- `diagnose_road_topology.py`：只读比较原始、旧简化和拓扑保持简化网络，并可报告指定原点在已发布场景中的分量及 Gate 可达数。
- `agent_eval.py`、`agent_eval_cases.json`：用固定请求给助手打分。它复用 `backend/app/application/agent_gateway.py` 的工具上下文，让评测和线上对话用同一套工具。这是 `experiments/` 里唯一引用 `backend/` 的文件。

## 软件外壳

`experiments/scene_cad_files.py` 保存 CAD 附件；`data_tools/cad_tool.py` 负责 CAD 解析、投影及单图层真实轮廓转换；`experiments/cad_feasible.py` 组装当前页面的可行域预览和确认，输出接入 `SiteEdit`。`experiments/cad_landuse.py` 保留已有用地分类的发布和重建恢复，发布复用 `experiments/landuse_edits.py`。HTTP 在 `backend/app/api/routes.py`，导入界面在 `frontend/src/map/scene_data_import_dialog.tsx` 和 `frontend/src/map/cad_import_panel.tsx`。`experiments/validate_cad_import.py` 验证真实转换器及隔离的合成分类图纸导入；`deploy/install_libredwg.sh` 为容器构建固定版本转换器。接口见 `markdown/V0_ARCHITECTURE.md`「CAD 场景附件」。

### `agent/`

独立于 HTTP 的助手包。`config.py` 读取模型环境变量。`workspace.py` 定义工作区快照、编辑操作和 `validate_ops`。`tools.py` 注册只读工具。`llm.py` 调用 OpenAI 兼容接口。`loop.py` 跑一轮对话，连续出错的只读工具会在本轮内撤下。`prompts.py` 放系统规则、每种操作的说明卡，并把记忆拼进系统提示。`memory.py` 读写本机 `memory/MEMORY.md`，校验并执行记忆改动。`analysis.py` 用快照里的目标值给一个方案排名，并定出本次比较的目标和可参加比较的方案（有目标值且未标为不可行），供 `analyze_pose` 和 `recommend_poses` 使用。`preference/` 读本机 `memory/` 下用户设的默认重要程度和点下的选择，以前者为起点、用 SLFN 学效用，给快照里的方案排出带多样性和占优理由的推荐。它不读原始栅格，也不修改地图；确认后的地图写入在前端 `edit_ops.ts`，记忆和选择记录分别走各自的 Agent API。

### `backend/app/`

- `main.py`：FastAPI application factory，组装 service、queue、repository 和 experiment catalog。
- `api/routes.py`：HTTP 请求/响应模型和路由；不写算法实现。方案重算接口只转调 `experiments.launch_site_run.evaluate_form_poses`；建设可行性接口只转调场景层的只读 hard mask PNG 渲染。`POST /landuse-edits/batch` 用客户端给出的完整图斑列表一次性替换并发布；版本不符返回 409。列表可混用普通 `class_id` 覆盖、`operation: class_to_other` 和旧的 `operation: water_to_other`；旧 JSON 无 operation 时仍按覆盖处理。单项图斑接口仍是一次编辑一次发布，且只接受普通 `class_id`。`/software-update` 只校验密码和是否允许快进，真正的拉取和重启在 `restart.sh`。
- `software_update.py`：核对 `UPDATE_PASSWORD`、拒绝脏工作区，并在新会话里启动 `restart.sh`，Windows 上启动无窗口的 `restart.ps1 -Pull`（脚本停 API 时跳过自己）。密码不进入命令行。
- `api/agent_routes.py`：agent 对话、操作 schema、记忆读写和偏好（默认重要程度、选择记录）接口。对话只组装配置、记忆、工具上下文和 `run_turn`，并把正文增量按行转给页面。
- `application/agent_gateway.py`：把场景、实验目录、插件、单点报告和选择记录装进 agent 的 `ToolContext`。
- `domain/plugins.py`、`domain/jobs.py`、`domain/experiments.py`：领域协议和不可变记录。
- `application/registry.py`：显式插件注册；`application/service.py`：提交、执行和查询任务的用例。任务函数返回后，以及 `pose-objectives` 每次返回后，归还没有引用的 CUDA 缓存块；方案重算仍引用的场景张量保留。
- `infrastructure/repository.py`：任务存储接口、两种数据库共用的任务状态转换，以及 SQLite 条件写入。
- `infrastructure/queue.py`：内存队列和 Redis 队列适配器。
- `infrastructure/postgres_repository.py`：PostgreSQL 任务存储适配器。
- `infrastructure/experiment_catalog.py`：扫描 `outputs/` 下已完成的实验目录，按需筛选手动案例，安全地暴露产物，并删除其中一个已完成目录。自动保留复用这个删除边界；读出的摘要不带 `result_origin` 和 `completed_at`。

### `frontend/src/`

选址与选线详情共用 `frontend/src/map/use_scheme_panel.ts` 组装拖动、首次定位、位置保持和卡片边界测量；`frontend/src/map/scheme_panel_geometry.ts` 只计算空位与矩形关系，`frontend/src/map/panel_obstacles.ts` 观察界面面板并提供共用的面板选择器，供方案详情浮窗避让使用。`frontend/src/map/site_viewport.ts` 负责可见视区、相机定位边距和地理范围计算；相机边距只计入停靠在地图边缘的遮挡：横贯顶部的标题栏和工具栏按上边计算，内部浮窗不投影成整边 padding。`frontend/src/map/use_draggable_panel.ts` 保持通用拖动与缩放，不读取方案或操纵页面布局。两者的虚线由 `frontend/src/map/scheme_connector.tsx` 绘制；地图对象的屏幕投影仍由 `frontend/src/map/world_map.tsx` 负责。`frontend/tests/scheme_panel_browser.html`、`frontend/tests/scheme_panel_browser.tsx` 和 `frontend/tests/scheme_panel_browser.mjs` 组成隔离浏览器回归，不调用真实场景或优化任务。

地图手动另存由 `map/save_experiment_dialog.tsx` 收集名称，`map/map_workspace.tsx` 固定当前候选与筛选快照，经 `api.ts` 的 `saveFilterCase` 提交，由 `backend/app/infrastructure/filter_cases.py` 保存案例。旧选址保存接口仍使用 `experiments/save_workspace.py` 与 `experiments/fast_save.py`。`map/decision_run.ts` 也可载入历史案例的 `workspace_solutions.json`。界面口径见 `markdown/FRONTEND_IMPLEMENTATION_SPEC.md`「筛选案例快照」。

地图工作区从场景 API 取得 `SiteFrame`。顶部苍南/永嘉切换会重挂地图，并清空上一场景的临时编辑、方案、比较和图层缓存；历史方案只有 `scene_name` 与当前场景 id 相同才列入导入案例并允许导入。

- `App.tsx`：应用外壳。当前只挂决策地图，并显示服务健康状态。
- `agent/`：决策地图上的助手。`workspace_snapshot.ts` 把 `SiteEdit` 收成快照，并从快照拼出一次选择记录，`edit_ops.ts` 把提案应用到这份编辑，`agent_api.ts` 发送对话和选择记录，`memory.ts` 读写记忆并描述记忆改动，`preference.ts` 读写各目标的默认重要程度，`agent_panel.tsx` 展示差异、等待确认，并有「对话」「偏好」页。读写口径见 `markdown/AGENT_MODULE.md`。
- `map/`：公开卫星世界地图。`map_toolbar.tsx` 提供选址和选线共用的悬浮快捷按钮，`optimization_panel.tsx` 负责两种参数工作栏的展开、收起和土地草稿操作区。`basemap.ts` 只放瓦片地址。`SiteFrame` 保存局部米网格，并按旋转后矩形的真实角点限制完整建筑边界。`BuildingFootprint` 计算带朝向的建筑矩形。`SiteEdit` 组合场景区域、进货原点和候选方案，再生成搜索、单点报告和精确重算请求。`favorite_points.ts` 封装 WGS84 收藏记录与局部坐标/建筑朝向转换；`favorite_store.ts` 管理按场景访问代次隔离的收藏列表、写请求和拖动预览，`use_favorite_points.ts` 将它接入 React；`favorite_evaluation.ts` 组装当前约束与收藏自身尺寸，依次调用既有目标和运输报告接口；共享报告类型放在 `site_report_types.ts`。`favorite_panel.tsx` 展示只读详情和删除。新增收藏由优化方案详情卡保存，收藏状态不进入 `SiteEdit`；功能口径见 `markdown/FRONTEND_IMPLEMENTATION_SPEC.md` 7.5。`landuse_sketch.ts` 负责土地类型类别映射和点位查询。`landuse_visibility.ts` 把 GIS 手动勾选和当前编辑类别合成地图可见性；用户关掉当前自动高亮后，在这次编辑选择结束前不再自动打开。`landuse_draft.ts` 分开保存已发布图斑和未提交草稿；勾画和擦除图斑只改草稿。普通图斑带 `class_id`；「去除类别」带 `operation: class_to_other` 和 `target_class_id`，保存后只把圈内当前属于该类的像元改为其他。旧 `water_to_other` 仍按去除水体读取。用户点击「保存土地类型修改」才调用一次 `POST /landuse-edits/batch`，这次保存不开始评价或优化。从结果面板发起重评或点击「开始优化」时，如有未保存草稿，也先调用这一次批量发布，确认新的 `scene_revision` 后再计算。退出土地类型工具不发布。`landuse_compute.ts` 固定这个顺序。刷新会丢失未保存草稿。草稿不进入 `SiteEdit`。已保存图斑的边线默认不显示。图斑类别为农田、建筑、道路区域和水体，另含按指定类别的条件性纠正。`GuidedDecisionRun` 提交 `site.guided_search`（含方框内的局部优化）并读取该次帕累托方案；`completion_alert.ts` 决定优化结束提醒走系统通知还是标签标题加声音，`completion_alert_browser.ts` 接到当前页面。`refinedChoices` 挑出局部优化并入地图的方案，`measuredChoice` 把 `pose-objectives` 的重算记录写回方案。`decision_run.ts` 同时保存原始 pose 和原始指标，负责度/弧度转换、合法移动、合法旋转、单步恢复，以及“原值 → 调整后值”文本。`ExclusionSketch` 负责把自由笔迹简化成闭合圈。`MapShortcuts` 处理地图平移、绘制、取消等快捷键。`toolbar_commands.ts` 和 `map_toolbar.tsx` 是顶部功能区，页签为文件、主页、视图、编辑、设置；「文件 → 新建场景…」打开 `scene_build_dialog.tsx`，经纬度表单和构建进度在这个弹窗里，关闭窗口不取消任务，任务轮询仍在 `map_workspace.tsx`。「文件 → 导出优化场景 PNG…」打开 `scene_export_dialog.tsx`，用当前 MapLibre 画布合成 PNG。「文件 → 导入数据」打开 `scene_data_import_dialog.tsx`，预览并确认道路及永久基本农田；`scene_data_import.ts` 组装三种上传组合；GIS 面板只控制显示。图层和 Pareto 勾选只作用于这一次导出；`scene_export.ts` 从已有 `diversityPool` 按 `paretoLayer` 筛选，不重算层级，也不改工作区图层、方案或视角。左侧工作栏按模式展示选址或选线配置。主页预置场景准备的文案是「数据有效性检查」。主页和左侧工作栏的「清空方案」以及 Agent 的 `clear_poses` 最终都调用 `map_workspace.tsx` 的统一清理流程，方案代次号阻止导入、优化和报告的旧响应回填，评价 key 阻止过期指标写回。「设置」里的「浅色主题」由 `theme.ts` 记在浏览器里，只改面板和文字。「软件更新」由 `software_update_dialog.tsx` 打开密码框，轮询逻辑在 `software_update.ts`。常驻「图层」入口打开 `layer_panel.tsx`，集中控制 DEM、四类 landuse、建设可行性、道路网络和两类用户范围。`feasibility_overlay.ts` 只负责从搜索配置提取约束请求，以及旧请求和 Blob URL 生命周期。禁区和可行域在编辑页各有画圈、方框两个二级选项；橡皮擦依次命中进货原点、收藏点、方案、人工土地图斑、用户绘制范围，悬停目标由 `site_overlay.tsx` 高亮。「导入案例」由 `history_panel.tsx` 列出、导入和删除已完成结果；`saved_cases.ts` 共用日期显示和名称/日期/可行数搜索逻辑。`site_compare.ts` 提供选址地图与对比折线共用的插入顺序色板，`BuildingFootprint` 携带颜色，`site_overlay.tsx` 将对比方案绘制在普通候选之上；创建和更新共用同一份矩形图层样式定义，数据同步时只设置发生变化的样式，保证长期存在的地图不会沿用旧配色。`world_map.tsx` 负责平移缩放、连续拖拽事件及土地类型图斑编辑和橡皮擦删除，`site_overlay.tsx` 管理栅格、道路、范围、候选和交互对象的叠放，`scene_build.ts` 只做坐标表单的换算、校验和建成场景的精确选择。`scene_rect_select.ts` 把拖框换成中心经纬度和偶数 UTM 边长。新建场景定位预览向 `GET /api/v1/scene-preview` 取研究域 frame，再用 `siteFrameFromInfo()` 的 `ring()` 绘制。`map_workspace.tsx` 的详情卡与橡皮擦共用单方案删除流程，保持保留集合、附件和报告一致；它组装页面状态，并管理土地类型草稿、一次批量保存、坐标构建进度、角度输入、单步恢复和按 `pose_evaluation.ts` 评价 key 驱动的分批重算、手动添加与单方案删除。`site_results.tsx` 提供待重评入口，统一校验导出和另存所需的评价结果；重评和失败详情动作由 `map_workspace.tsx` 管理；`site_edited_result.ts` 合并恢复 `experiments/site_edited_store.py` 写入来源实验的评价记录。未保存的土地类型草稿不会自动重算方案。
- `problem_snapshot.ts`：把实验 manifest 中的产物适配成 `ProblemSnapshot`，不计算目标、约束或坐标。
- `run_status.ts`：把任务状态、配置和失败信息格式化成展示文本，不发起请求。
- `solution_record.ts`：从 `solutions.csv` 与 `pareto_solutions.csv` 读取方案字段，不计算目标或 Pareto。
- `config_check.ts`：提交前检查必填、数值范围、权重和与实验名覆盖；不代替后端校验。
- `api.ts`：前端 API 类型和请求函数；`site-report` 接收 pose 和当前完整搜索约束，按搜索同一 hard mask 返回施工与进站报告；`pose-objectives` 接收当前搜索配置和一个或多个 pose，按搜索同一口径返回精确 objective 与 hard constraint 字段；`construction-feasibility-overlay` 接收当前约束并返回 PNG Blob；`loadProblemSnapshot` 只按 manifest URL 读取问题概览。`generated/api.ts` 是 OpenAPI 自动生成文件，不手工编辑。
- `backend/app/api/favorites_routes.py`：收藏点 CRUD 的 HTTP/schema 边界；`backend/app/infrastructure/favorite_repository.py`：SQLite 持久化，数据与场景栅格隔离。
- `backend/app/api/map_images.py`：按配置限制地图 PNG 响应尺寸，保留相同地理外框和透明度，不修改场景矩阵或完整图片。
- `main.tsx`：React 挂载点；`styles.css`：全局视觉样式。

前端模块通过 `api.ts` 访问后端，不直接读取 `outputs/`，也不包含算法逻辑。当前入口为决策地图。

`frontend/src/map/coordinate_dialog.tsx` 只负责可拖动窗口和关闭入口，通过内容插槽承载表单；`coordinate_inputs.tsx` 只管理经纬度草稿、确认和错误提示，接收经纬度数值及对象身份，不读取场景或方案。`pose_coordinates.ts` 接收显式场景投影，分别校验建筑足迹的选址范围和进货原点的场景网格范围；未改坐标时保留原局部点，避免往返投影误差。`map_workspace.tsx` 组装三个入口并沿用既有方案重评、原点锁定和写入流程。

### `plugins/`、`worker/`、`deploy/`

- `deploy/build_release.py` 与 `deploy/standalone/` 负责[精简运行包](V0_ARCHITECTURE.md#精简运行包)的构建、启动和使用说明。
- `third_party/libredwg/` 存放随软件分发的 [DWG 转换器](DATA_MODULE_SUMMARY.md#dwg-转换器)、许可、源码及构建说明。

- `plugins/demo/plugin.py`：用于验证软件外壳链路的确定性 Demo 插件。
- `plugins/site_plugin.py`：引导式多目标搜索、矩形分区并行搜索、CMA-ES、多起点 Adam、预置场景构建和 `site.build_scene` 的配置 schema。决策界面使用 `site.guided_search`；`site.partitioned_guided_search` 通过现有 Jobs API 调用，不改前端。界面不注册 VAE-like。
- `experiments/coordinate_scene.py`：校验经纬度和边长，调用 masking pipeline，检查四文件，再把现有场景重建接到该 bundle。
- `masking_pipeline/`：上游流水线源码。`run.py` 是 CLI 和 `run_pipeline`。区域 PBF、DEM、水系面 `water_polygons` 和水系线 `water_lines` 都在 `masking_pipeline/data/regional/`。`extract_admin_boundaries.py` 从区域 PBF 提取区县级和乡镇级行政边界，生成只读显示用的 `admin_boundaries.geojson`。
- `experiments/launch_site_run.py`：把表单配置交给引导式多目标搜索、CMA-ES 或 Adam 入口，并写入一个实验目录。完成后只写 CSV 和 JSON，不调用四张候选地图或 Pareto 三维 HTML。它读取 `scenes/` 里已构建的数据，不在这次搜索里重建 DEM、道路或需求点。引导式多目标搜索不使用目标权重。`constrained_problem` 是搜索和单点重算共用的场景加约束装配；`evaluate_form_poses` 按同一口径重算搜索之外的位姿，供 `pose-objectives` 接口使用。研究用的 CMA-ES 仍沿项目 `weight_grid_step` 搜索。Adam 仍使用提交的一组权重。`site.prepare_scene` 才负责重新构建场景。
- `experiments/routing_geometry_report.py` 为搜索发布、复评和案例归档生成逐点经纬度、地面海拔及整线绕行系数。`experiments/routing_table_metrics.py` 按归档版本补读历史线路和筛选快照。
- `experiments/route_favorite_snapshot.py` 负责线路收藏的工程报告副本及旧收藏按来源与塔位匹配恢复。收藏列表只读取几何，`frontend/src/routing/route_favorite_details.tsx` 在展开时读取单条报告。
- `experiments/save_routing_workspace.py`：评价上下文未变时复用来源线路的完整评价；场景、工程约束或几何变化，或来源评价不可靠时，按当前场景重新评价。人工重评的可信报告优先来自 `experiments/routing_edited_store.py` 写的 `routes_edited.json`。两种路径都原子发布独立的手动选线案例，不复制来源实验的修改文件，也不把历史 Pareto 标记重新计算成当前前沿。 重新评价调用 `experiments/routing_reevaluation.py`。
- `plugins/routing_reevaluation_plugin.py`：`routing.reevaluate_routes` 固定提交的杆塔坐标。场景锁内对当前场景文件计算哈希并复用基础栅格缓存，不复制场景矩阵；整批只构建一次选线上下文，成功后一次返回。工程违规写入评价结果。
- `worker/main.py`：独立 worker 进程入口，复用 backend 的 service 和基础设施适配器。进程启动时限制数值库默认线程，并在拿到 worker 锁后写出计算设备清单。
- `deploy/compose.yaml`：API、worker、Redis、PostgreSQL 和前端的生产形态编排；API 与 worker 共用只读 `data/` 和可写 `scenes/`、`outputs/` 绑定挂载。`deploy/compose.masking.yaml` 只补充 worker 的模型缓存和设备设置。
- `worker/requirements.txt`：worker 镜像的地理处理和 CPU PyTorch 依赖。API 镜像仍只用 `backend/requirements.txt`，所以 API 启动链（含 `config/project_config.py`）不能在模块顶层导入 PyTorch；`tests/test_project_config.py` 保护这一点。

## 测试文件的对应关系

测试文件按被保护的职责命名，不按实现细节命名：

- `conftest.py`：CUDA 测试夹具，以及场景、输出和收藏状态的临时目录隔离。默认文本编码不是 UTF-8 时在启动阶段报错。
- `fixtures/`：landuse 类别样例，供映射测试读取。
- `test_landuse_mapping.py`：landuse 类别到 obstacle mask 的映射。
- `test_landuse_prompt.py`、`test_landuse_patch.py`：分割占位接口和点选同类区域。
- `test_pose_and_masks_cuda.py`、`test_objectives_cuda.py`：CUDA pose、footprint 和 soft objective。
- `test_hard_metrics.py`、`test_site_model.py`：hard metrics、可行性口径和建模对象。
- `test_construction_cost.py`、`test_construction_report.py`、`test_site_report_api.py`：单点进站长度、动态约束方案报告、静态掩膜兼容、字段缓存复用/失效、同进程已校验距离场复用和 API 完整约束校验。
- `test_traffic_topology.py`、`test_haul_field.py`、`test_haul_model.py`、`test_cangnan_haul_field.py`：道路简化拓扑、进站距离场查表及前驱回溯、道路连通性、5 cm 末段规则、真实场景 40 个参考位置的可达/不可达与指标一致、Gate 过滤和可微插值。固定输入在 `tests/fixtures/cangnan_p2b_reference.csv`。`test_osm_building_avoidance.py` 检查 OSM 中心线建筑禁建、旋转足迹、土地/手绘约束叠加、Pareto 过滤、道路更新失效和 HaulField 隔离。`test_road_setback.py` 检查遥感道路与 OSM 中心线的并集退距、零退距、非法参数、进站隔离，以及优化、重算和可行性预览的同一建筑掩膜。
- `test_evolution_backends.py`：双后端配置、原版固定 seed、CPU 全流程和无 GPU 任务产物、分区继承及 CPU/CUDA 评价一致性。
- `test_tensor_nsga2.py`、`test_tensor_hard_metrics.py`：张量算子对照标量参考、固定 seed 复现，以及批量硬足迹与报告几何一致。
- `test_guided_search.py`、`test_search_guide.py`、`test_guided_batch_plan.py`：引导式多目标搜索的支配比较、一次建场、重算与方案表一致、前期引导，以及三个批次的一次性规划。
- `test_constrained_initialization.py`：只测撒点和前期引导，独立几何检查中心点位于可行域并集内、禁区外；不运行演化。
- `test_cma_es_utils.py`、`test_multistart_adam.py`、`test_vae_like_multihead.py`：其余算法的公共数学和搜索组件。
- `test_constraint_mask.py`、`test_construction_feasibility_overlay.py`、`test_landuse_edits.py`、`test_scene_store.py`、`test_launch_site_run.py`、`test_coordinate_scene.py`：用地掩膜、人工图斑写入与恢复、建设可行性 PNG/API、场景目录、坐标构建任务和决策任务装配。
- `test_site_plugin_schema.py`：选址插件的配置校验。
- `test_figures.py`、`test_experiment_output_writer.py`：公共图件、实验输出契约和清理异常保留。
- `test_host_memory.py`：Windows/Linux 主机物理内存查询与报错，不运行搜索。
- `test_v0_plugins.py`、`test_v0_api.py`、`test_v0_experiments.py`：插件、任务 API 和实验 artifact API。
- `test_agent.py`：编辑操作校验（含 `refine_pose` 的限制和前后端半宽界限）、前后端 op 清单、说明卡覆盖、只读工具循环和护栏、评测打分规则，以及未配置时的 503。
- `test_agent_memory.py`：记忆文件格式和报错行号、缺文件时自动创建、三种记忆改动、按场景筛选、只带记忆的提案、记忆接口和记忆评测打分。
- `test_agent_analysis.py`：足迹地形统计、方案排名、`analyze_pose` 在进站报告出错时的返回、附件消息的转写和 422，以及方案重算接口的表单装配和 422。
- `test_invalid_inputs.py`：明确拒绝非法输入，而不是静默兜底。

## 测试和文档

- `tests/test_*.py`：模块边界和协议的轻量回归测试，不运行完整大实验。
- `markdown/TESTING_STRATEGY.md`：pytest 与端到端验收的边界。
- `markdown/LOCAL_RUN_GUIDE.md`：本机运行命令。
- `markdown/EXPERIMENT_LOG.md`：已经完成的实验唯一记录。
- `markdown/V0_ARCHITECTURE.md`：当前系统总架构、软件外壳任务流、插件协议、数据对象和部署结构。
- `markdown/DECISION_REQUIREMENTS.md`：分割、点选标注和施工成本需求，以及选线模块的设计索引、分步实施与验收记录。

如果新增文件不能在本地图中归入一个明确职责，应先调整模块边界或补充本文，再开始实现。

- `experiments/scene_data_import.py`：统一预览/确认、来源持久保存和按本场景登记来源恢复 OSM；共享道路 bundle 发布保护覆盖道路和永农的联合事务。
- `experiments/migrate_road_kinds.py`：为已有场景生成类别和普通路 Voronoi，线段逐字节一致后备份发布。`experiments/verify_road_kinds.py` 独立抽查标签距离和高速退距，并核对实际进站口类别。
- `frontend/src/map/pose_evaluation.ts`：评价 key、待评价筛选和批次拆分；工作区驱动负责过期响应与重试。

米制场景相关代码：`data_tools/metric_grid.py` 定义 UTM 目标及网格身份，`data_tools/scene_coordinates.py` 是后端唯一的场景网格与经纬度转换，`data_tools/display_grid.py` 生成显示栅格，`data_tools/study_domain.py` 计算正北研究域及其显示窗口和域外掩膜；`experiments/scene_version.py` 管理数据修订，`experiments/migrate_metric_scene.py` 从独立旧场景生成新场景。它们不实现目标函数或搜索算法。

`world_map.tsx` 管理固定北向相机及旋转手势禁用；`scene_export_map.ts` 设置完整范围导出的北向相机并绘制 PNG 真北箭头。显示方向口径仅在 `markdown/FRONTEND_IMPLEMENTATION_SPEC.md`「米制网格与地图显示」维护。

`data/sites/cangnan-utm-v2/` 保存默认米制场景的原始输入快照，`SOURCES.json` 记录来源及哈希；目标网格和默认场景 id 仍只由项目 JSON 指定。迁移发布复制已验收场景、备份收藏数据库并封存旧场景；`tests/test_metric_migration.py` 验证其失败清理与历史保护。

`experiments/import_retention.py` 只管理导入临时文件和已核实的备份保留，不决定场景数据口径。`experiments/benchmark_pareto.py` 是离线验证入口，不参与搜索主循环。

选线建模从 `modeling/routing/types.py` 开始：配置约束、UTM 场景帧、可变新增塔位和评价记录；算法默认配置在 `config/project_config.py` 的 `RoutingConfig` 与默认 JSON。`tests/test_routing_config.py` 保护严格字段、参数与坐标往返。

`modeling/routing/context.py` 组合只读选线上下文；站址与选线共用的道路占地/退距在 `modeling/road_control.py`，不通过站址上下文模块调用；`tests/test_routing_context.py` 检查土地、永农、地表道路/隧道、退距与输入保全。

`modeling/routing/zone_index.py` 提供任务级塔基和档段矢量查询。`modeling/routing/clearance.py` 生成保证覆盖禁落塔多边形的预筛掩膜。建模口径见 `markdown/MODELING_MODULE_SUMMARY.md` 的「经确认的楼群禁跨区」。

`modeling/routing/existing_lines.py` 按任务叠加既有线路的中心线避让和跨越影响带，不改场景缓存。`modeling/routing/line_crossings.py` 管理线段索引、批量计数与交点报告，`modeling/routing/line_crossings_cuda.py` 在设备上筛查批量档段。`modeling/routing/geometry.py` 与 `evaluator.py` 分别负责栅格几何和统一四目标/硬约束；`tests/test_routing_evaluator.py` 用 3-4-12 三维长度、5.2 m 跨越手算、独立 Shapely 并集、相切与批量补齐回归验证。

`algorithms/routing/initial_population.py` 编排初代并隔离填充依赖；`initialization.py` 生成参考线路并按水平档距布塔，`repair.py` 修复塔基/档段，`postprocess.py` 做带预算删塔，`ranges.py` 维护下界/扩展状态；`tests/test_routing_initialization.py` 保护可跨水体、人工禁跨区、冗余塔取舍、失败修复和固定 seed。

`algorithms/routing/strict_seed.py` 提供有界网格绕行搜索，`initial_recovery.py` 调度 `algorithms/routing/geometry_seed/` 的多走廊提议和带内布塔，将通过复核的候选合入初代及档案，仍无合规短线时调度常规补搜、连通性预判、全图补搜及不限长搜索，`global_recovery.py` 管理全图补救的共享预算、塔位采样与整线复核。`recovery_corridors.py` 建立和加细走廊，`recovery_guidance.py` 在粗图上生成备选方向并预筛确定穿障的档段，`recovery_links.py` 按来向连接及双向汇合，`recovery_repair.py` 在断点处尝试局部调整。`local_detour.py` 只替换演化阶段的局部冲突档段。`feasibility_precheck.py` 调度全图断开检查，`tower_cut.py` 验证连续落塔区域之间的连接，`landing_grid.py` 共享任务内的采样和区域筛查。`outlet_graph.py` 连接狭窄出口和另一端，`outlet_search.py` 反查端点侧的转弯塔。无硬可行线时，`reference_search.py` 在限时内复核已有档案、调用 `reference_graph.py` 的稀疏图提议和单端试移，并局部挪塔，只保留经 `modeling/routing/reference_issues.py` 按严重冲突、位置数和差额排序的参考线；`tests/test_routing_references.py` 保护这一边界。`relaxation.py` 在楼群与道路退距的共同上限上二分，每档只运行初始化与初始补救，由 `experiments/launch_routing_run.py` 在找到的档上发起完整选线，并按原标准逐个复核保存的几何（含地形精修变体）；`tests/test_routing_relaxation.py` 保护这一边界。`corridor_recovery.py` 管理追加预算，`tower_connectivity.py` 搜索可落塔的连接序列，`safe_corridor.py` 构造凸邻域和方向约束，`continuous_siting.py` 在固定序列内连续求解。`tests/test_safe_corridor.py` 和 `tests/test_routing_outlet.py` 保护这些边界，`experiments/qualify_safe_corridor.py` 分离参考解生成和盲测回放，`experiments/compare_safe_corridor.py` 按输入指纹和种子核对成对结果。演化阶段的候选选择、尝试配额与记账在 `algorithms/routing/pilot_reference/global_detour.py` 和同目录的 `hybrid.py`。

`markdown/PILOT_ROUTING_MIGRATION.md` 是 PILOT 原机制迁移的权威规格。`tests/reference/pilot_v2/` 冻结原文件及来源哈希，`tests/pilot_reference.py` 只在测试中提取原函数执行，不导入旧应用；`tests/test_pilot_source.py` 检查来源与受控行为。

`experiments/pilot_migration_metrics.py` 只做迁移专项指标与门槛，参数由实验协议显式传入；`experiments/compare_pilot_migration.py` 核对工况后对已保存候选作成对比较，不参与演化。

`algorithms/routing/evaluation_budget.py` 为标准与迁移策略共用搜索评价记录与调用窗口；`algorithms/routing/pilot_reference/adapter.py` 隔离原路径列表与当前 `Route`、私有随机数及模型几何查询。生产来源元数据只标记冻结源码身份，不导入测试目录。`tests/test_pilot_integration.py` 保护空策略复现、严格配置、阶段额度与增量几何一致性。

`algorithms/routing/pilot_reference/rrt.py` 保留原单树扩展与父链回溯，使用当前模型检查并注入完整评价的唯一可行种子；不混入 A* 回退、定长编码或种群填充。`tests/test_pilot_rrt.py` 对照受控原函数并覆盖分支、取消、固定接入点和预算内注入。RRT 已纳入默认 PILOT 初始化，可在显式配置中关闭，收益判定见唯一实验记录。

`algorithms/routing/pilot_reference/initialization.py` 负责可选的最终种子组装、来源槽位和完整评价下的初代填充；内部试探保留在档案中，不自动作为处理后种子。`tests/test_pilot_initialization.py` 检查删塔、实际初代大小、来源比例、复用槽位、上界探测锚点与旧任务解析。具体模式与累计消融口径仍以迁移规格为准。

`algorithms/routing/navigation.py` 在曲线初始化失败时生成合法塔位导航参考线，节点检查塔基、边检查水平档距与人工禁跨区；`tests/test_routing_navigation.py` 检查可跨地物、长障碍绕行、端点、取消和两种演化后端接入。

`algorithms/common/nsga2.py` 是两类问题共享的纯排序；`algorithms/routing/operators.py` 提供独立 CPU 动作与互斥调度，`selection.py` 装配原生选择，`numpy_search.py` 与 `tensor_search.py` 各自维护驱动。`search.py` 编排会话、初始化、驱动与归档，`components.py` 提供 Python 内部装配，`archive.py` 维护首次候选顺序及 CPU 复核。`pilot_reference/cd_lookahead.py`、`pilot_reference/cd_q_learning.py` 和 `pilot_reference/cd_contextual_q_learning.py` 实现可选的 CD-RL、CD-QL 和 CTX-QL 调度。结果契约在 `types.py`。`tests/test_routing_search.py` 保护端点固定、扩展、非支配取舍、复现和预算。

`config/routing_task.py` 是历史回填接口、插件、CLI 与实验共用的任务配置；`plugins/routing_plugin.py` 只适配选线 Jobs，`plugins/schema.py` 为两类插件共用 schema 展开；`experiments/compute_resources.py` 读取 Worker 的 CPU 配额和 CUDA 设备，并在一次选线任务内设置计算线程；`backend/app/application/routing_workspace.py` 绑定场景手绘区及收藏几何。`experiments/routing_constraints.py` 统一解析新请求与历史运行所用的楼群和共享电力线。`experiments/launch_routing_run.py` 组装独立快照和 CLI，`routing_output.py` 写线路产物。`experiments/routing_three_mode_output.py` 在 `routes.json` 之后写出完整帕累托前沿和筛选方案；代表线路的逐塔扩圈精修在 `algorithms/routing/terrain_refinement.py`，候选控制圆的批量地形评价在 `modeling/routing/terrain.py`；筛选去重在 `algorithms/routing/similarity.py`，正式写出不读取 `diagnostics/`。筛选失败时摘要分开记录优化完成、已发布线路、完整前沿和筛选结果。两类实验共用 `output_writer.prepare_output_dir` 和 `staged_experiment`，选线不导入站址启动器。

`frontend/src/routing/routing_edit.ts` 管理接入点、参数和两类区域；`routing_polygon.ts` 校验区域几何，`routing_interaction.ts` 和 `routing_toolbar.ts` 管理绘制与选线工具；`routing_result.ts` 检查线路产物身份、可选逐档指标并排序显示结果，`routing_portfolio.ts` 读取筛选方案和帕累托解；`route_arc.ts` 提供水平弧长参数化，`corridor_groups.ts` 做确定性粗走廊分组，`routing_layer.ts` 将保留成员绘制为按线路条数叠加的走廊宽带和独立塔位热力层，并复用线路、塔基投影；`routing_portfolio.ts` 的 `routingFileRoutes` 提供生成时筛选方案目录，常规批量重评复用同一目录；`tortuosity_limit.tsx` 提供可重置的全局曲折系数上限，`routing_filter_snapshot.ts` 汇总全部走廊的候选并合并全局与各自筛选条件，供统一另存与导出；`routing_result.ts` 的 `routingRouteNumbers` 恢复持久化数字编号，`routing_export.ts` 生成数字编号的线路导出，CSV 的线路点用结果自身网格换成 CGCS2000 六位小数经纬度，字段为经度、纬度、高程和类型；后端 routes.json 仍是局部米坐标；`routing_hover.ts` 组织悬停指标与档段命中，`routing_detail_card.tsx` 展示点击对象的详情和操作，`routing_compare.ts` 和 `routing_compare_panel.tsx` 管理线路对比归一化、颜色与折线图；`use_routing_controller.ts` 管理任务、历史与过期响应，`routing_recovery.ts` 区分历史任务和本页正在运行的任务，并只按该次自动实验 id 恢复已完成选线；`routing_controls.tsx`、`routing_algorithm_controls.tsx` 和 `routing_results.tsx` 展示状态并发出回调，`routing_references.tsx` 单独展示无解时的原位参考线和条件调整线，`routing_workspace.tsx` 只组装控制器和视图。`frontend/src/map/work_panel_resize.tsx` 管理选址与选线共享的工作栏宽度。`frontend/src/agent/routing_context.ts` 组装选线对话上下文，`frontend/src/agent/routing_preference.ts` 保存浏览器侧选线偏好。`map_workspace.tsx` 仅连接模式与地图挂载，`world_map.tsx` 接收线路图层、点击和走廊视角命令，不计算目标。`use_job_polling.ts` 是任务页与选线的共用顺序轮询；404 只标记任务缺失并停止该 id，选线是否提示由控制器区分历史恢复和正在运行。

`experiments/validate_routing_refactor.py` 记录逐评价、选择及随机流并比较冻结快照/真实矩阵；`tests/test_routing_refactor.py` 验证替换能力、共享预算和分层依赖。`experiments/validate_routing.py` 是显式真实场景验收入口，复核发布线路、数据保全、快照独立、固定 seed 复现和资源用量；`tests/test_routing_agent.py` 保护模式隔离。源代码内容哈希及阶段计时由 `experiments/routing_output.py` 记录。

`algorithms/common/tensor_nsga2.py` 是站址与选线共享的分块张量排序；`algorithms/routing/tensor_operators.py` 管理带数量的变长塔位，`tensor_search.py` 调用外部评价器完成全局演化。`tests/test_routing_tensor.py` 对照四目标排序、受控算子与 CPU/CUDA 重复搜索。

`modeling/routing/compiled_geometry.py`、`compiled_evaluator.py` 与 `tensor_geometry.py`、`tensor_evaluator.py` 是同一精确口径的加速实现。CPU 初始化的立塔判断查净距表，贴边时退回逐格圆检查；`tensor_types.py` 属于建模层共用数据表示。`experiments/routing_context_cache.py` 在内存中保留一份基础栅格和两张净距表；放不下时由 `experiments/routing_disk_cache.py` 把派生栅格写在场景目录 `.routing_cache/`，DEM 和土地利用仍从任务快照读取。`algorithms/common/four_objective_front.py` 提供精确四目标扫描，`algorithms/routing/pareto.py` 复用该扫描提取含交叉次数的五目标前沿；`experiments/benchmark_routing.py` 与 `routing_metrics.py` 分别负责显式实验矩阵和报告指标。`experiments/tune_routing.py` 按 `experiments/manifests/routing_tuning.json` 并行跑等搜索时间的默认参数校准，只覆盖默认 JSON 字段。

`algorithms/routing/pilot_reference/driver.py` 是独立 CPU 搜索循环；`runtime.py` 维护本次几何/随机流/评价身份及观测摘要；`astar.py` 和 `hybrid.py` 分别负责三维 A* 与原顺序混合填充；`astar.py` 同时含逐位等价的 numba 搜索，`rrt.py` 含逐位等价的 numba RRT（复现两条 MT19937 随机流）。`runtime.py` 对远离矢量约束的修复使用栅格内核，`cpu_projection.py` 批量处理靠近禁落塔区和既有线路的 CPU 种子塔位。`population.py` 只适配中性父代/精确去重并复用公共排序；`variation.py` 组合邻近交叉和编码，`mutation.py` 做多次试探，`refinement.py` 提供删塔/平滑/VNS，`local_search.py`、`global_search.py` 编排阶段。组件之间传递当前 Route 和已评价候选，不读取原场景、不依赖测试源码。`tests/test_pilot_components.py`、`test_pilot_local_search.py`、`test_pilot_global_search.py` 覆盖原函数对照和预算接入；`experiments/validate_pilot_components.py` 是不计算质量的真实工况与隔离 Jobs 验收入口。全部来源映射、米制差异、开关与诊断协议只在 `markdown/PILOT_ROUTING_MIGRATION.md` 维护。

`modeling/routing/clearance.py` 提供像素中心净距表和人工多边形栅格化。整幅净距由 `modeling/routing/distance_field.py` 计算，float32 结果与原来的 SciPy 距离变换逐格相同。障碍与无效高程两张表由 `modeling/routing/context.py` 在构建选线问题时各算一次，评价器与 PILOT 共用；禁立塔区域的表由张量评价器按任务建立。禁跨多边形用包围盒排除不可能相交的档段，其余档段做精确相交，不把栅格跨越长度当作最终判断。`modeling/routing/tensor_queries.py` 用净距表判断塔基：离半径足够远时直接确定，贴着半径的点退回原来的逐格判断，立塔判定与逐格判断相同。禁立塔和禁跨只把可能碰到的点或档段交给精确参考。点、路径和塔对工作量分块。它复用当前模型，不读取原始文件。`tests/test_routing_clearance.py` 保护净距表和加速判断与旧判断一致，`tests/test_pilot_tensor_geometry.py` 保护预筛一致、工作分块以及几何查询不触发完整目标评价。

`algorithms/routing/pilot_reference/tensor_geometry.py` 处理设备上的 PILOT 净距提示、一次邻域投影和变长路径去重/重采样。与禁立塔区及既有线路的影响范围都不相交时，投影使用净距表；邻近矢量约束时逐候选核对塔基。`projection_cache.py` 管理当前任务内已求出的精确塔位修复。线路目标由建模层评价。`tests/test_pilot_tensor_paths.py` 对照现有 CPU 几何流程；TowerBatch 的复制、补齐和按掩膜合并仅维护张量表示。

`modeling/routing/building_clearance.py` 维护已标建筑的栅格索引与独立距离校验。`modeling/routing/terrain_classification.py` 提取多尺度 DEM 粗网格特征并融合 1 m 语义边界，供选线上下文和山地预览共用。`modeling/routing/terrain_profiles.py` 按八个方向检查下坡段高差和两侧谷壁。`experiments/scene_overlays.py` 复用粗网格特征并缓存最终显示图。`algorithms/routing/clearance_screen.py` 从三目标搜索的完整可行归档提取达标前沿。`experiments/routing_three_mode_output.py` 组装地形精修、复核与两档产物，保存案例时读取已记录的编号和几何。

`algorithms/routing/pilot_reference/tensor_repair.py` 批量执行有限塔位/最长档修复，并组合原重采样、投影和一次必要的重复处理；它不评价目标。固定正态提案的参考对照在 `tests/test_pilot_tensor_repair.py`。

`algorithms/routing/pilot_reference/tensor_population.py` 维护设备候选、原中性父代规则、精确身份去重和连续存活，排序数学仍来自公共张量模块；它不读取数据或计算四目标。受控规则由 `tests/test_pilot_tensor_population.py` 保护。

`algorithms/routing/pilot_reference/tensor_runtime.py` 统一设备候选的固定批次评价、预算截断和 CPU 档案边界；`tensor_variation.py` 编排交叉、独立变异及重编码，`tensor_refinement.py` 提供保留线路内部顺序的批量 VNS。`tensor_driver.py` 连接完整演化、环境选择、每代全局注入与存活刷新；`tensor_local_search.py` 平分精英额度、把全部精英作为 VNS 并行车道处理，并做编码后检查。初始化/全局新种子调用既有 CPU 规划器，其他组件只调用建模接口。受控接受、父代保护和截断由 `tests/test_pilot_tensor_variation.py`、`test_pilot_tensor_vns.py` 核对，主循环、双设备、复现及取消由 `tests/test_pilot_tensor_driver.py` 保护。

`algorithms/routing/pilot_reference/frozen_population.py` 提供 Python 研究组装用的固定坐标种子和 GPU 随机补齐，复用现有模型、有限塔位修复与完整驱动；`experiments/screen_routing_population.py` 只装配缓存先验的种群筛查及报告，规划来源、阶段总额度与质量口径见 `markdown/PILOT_ROUTING_MIGRATION.md`。它不进入 Jobs/前端。默认生成器现在由默认 JSON 选择完整 PILOT 主线；缓存先验仍是独立研究组装。`tests/test_routing_population_screen.py` 保护先验边界、候选唯一性与预算。

`experiments/routing_table_metrics.py` 在选线结果表读取历史产物时按原几何和场景版本补算缺失的建筑净距，普通快速另存复用相同口径。

前端共用结果排序筛选位于 `frontend/src/results/ranking_pipeline.ts`，轮次状态由 `use_ranking_pipeline.ts` 管理，`use_scoped_state.ts` 按结果来源和显示档隔离轮次及视图编辑状态；地图显示集合统一通过 `rankingMapIds` 从当前列表生成，记录和列头控件在 `ranking_controls.tsx`，小滑条与放大分布明细在 `ranking_range_control.tsx`，样式在 `ranking.css`；选址和选线结果组件复用这些模块。

筛选案例共用快照在 `frontend/src/results/filter_snapshot.ts`，`use_filter_case_source.ts` 向文件栏提供最新捕获入口与启用状态，`filter_export.ts` 复用选址/选线完整导出器；保存复用 `map/save_experiment_dialog.tsx`。选址/选线结果组件提供几何、精确指标和恢复上下文。`backend/app/infrastructure/filter_cases.py` 校验轮次重放、保留数量及顺序，原子写入独立案例，不调用评价或优化；`experiments/filter_case_artifacts.py` 将快照转换为领域数据，`experiments/case_artifacts.py` 与完整结果的普通保存、快速保存共用文件写入。交互口径见 `markdown/FRONTEND_IMPLEMENTATION_SPEC.md`「筛选案例快照」。

坐标网格身份共用 `frontend/src/map/site_frame.ts` 的 `sameSceneGrid`，比较 CRS、transform 和栅格宽高；版本信息不参与。结果面板同时由当前模式 active 和该模式的打开状态控制显隐，用 display:none 关闭且不卸载；关闭时分布明细 portal 一并隐藏。工作区切换不销毁筛选状态，也不重置另一模式的打开状态。公共 `experiments/output_writer.py` 的模型/config 类型只在类型检查时导入；数据 JSON 写入依赖在标准实验输出调用时导入，因此快照文件写入不加载建模或 PyTorch。

选线 FM-Steer 实现在 `algorithms/routing/flow_matching/`。任务选择由 `policy.py` 计算，局部改写由 `rewrite.py` 编排，`zone_windows.py` 从已评价线路中定位受阻档段，`zone_potential.py` 为 `steering.py` 计算禁区作用于塔位和档段的梯度。快照对齐由 `experiments/routing_flow_input.py` 完成。算法口径见 `markdown/ALGORITHMS_MODULE_SUMMARY.md`。

共享电力线的 ZIP 读取与分段索引位于 `data_tools/shapefile_archive.py` 和 `data_tools/power_lines.py`。`config/power_line_exclusions.py` 定义源记录和排除区间，`data_tools/power_line_exclusions.py` 沿原折线切分。`experiments/power_line_catalog.py` 管理发布版本、场景排除及任务快照，`backend/app/api/power_lines.py` 提供导入、图层与排除接口。地图交互位于 `frontend/src/map/` 的 `power_line_import.tsx`、`power_line_controls.tsx`、`power_line_overlay.ts` 和 `power_line_exclusion.tsx`。CPU 与张量选线共用 `modeling/routing/existing_lines.py` 和 `line_crossings.py` 的几何口径。

楼群聚合位于 `data_tools/building_clusters.py`，场景预览、确认和任务绑定由 `experiments/building_cluster_zones.py` 管理。`backend/app/api/building_clusters.py` 提供接口。选线工作栏使用 `frontend/src/routing/building_cluster_panel.tsx` 和 `use_building_clusters.ts`。

## 线路收藏

`backend/app/infrastructure/route_favorite_edits.py` 负责案例编辑发布与收藏报告的中断恢复，`frontend/src/routing/routing_evaluation.ts` 比较场景约束与收藏几何。`backend/app/infrastructure/route_favorites.py` 保存地理折线和「作为既有线路」勾选，并在 API 提交选线/重评任务和普通另存时只把已勾选的收藏换入快照；`backend/app/api/route_favorites_routes.py` 提供列表、创建、勾选与删除。`frontend/src/routing/route_favorites.ts` 负责坐标转换和几何匹配，`use_route_favorites.ts` 管理按场景访问代次隔离的异步读写，并把已勾选的收藏作为约束、未勾选的作为虚线参考线交给选线控制器；候选清空不触及收藏。`routing_favorite_action.tsx` 在原线路详情卡内提供收藏及两步删除，不新增收藏弹窗；左侧收藏列表支持清空候选后的独立管理。交互契约见 `markdown/FRONTEND_IMPLEMENTATION_SPEC.md`「收藏线路」。

选线开始前的土地发布由 `map_workspace.tsx` 通过 `beforeStart` 交给 `use_routing_controller.ts`，复用 `landuse_compute.ts` 的保存/版本确认顺序；`RoutingEdit.searchTask` 仅规范化界面新选线任务（FM 自动选择、移除 CD-RL/CD-QL），历史读取与通用 task 保持独立。选址优化取消复用 MapWorkspace 的 Jobs 取消接口及既有轮询。

人工调整记录的几何与差异在 `backend/app/domain/adjustments.py`，SQLite 记录与评价匹配在 `backend/app/infrastructure/adjustments.py`，案例冻结和查询在 `backend/app/application/adjustment_history.py`。两个地图详情卡共用 `frontend/src/results/adjustment_panel.tsx`，操作与历史规则见 `markdown/FRONTEND_IMPLEMENTATION_SPEC.md`「方案调整记录」。

`frontend/src/routing/terrain_controls.tsx` 提供山地判定、预览和本场景保存入口。`frontend/src/routing/use_scene_engineering.ts` 管理按场景读取和保存工程参数。选线工程规则和场景档位校验位于 `config/routing_engineering.py`，任务快照由 `config/routing_task.py` 生成。`backend/app/infrastructure/routing_engineering.py` 持久保存场景档位、上次电压等级和全系统分电压的覆冰计价表，前端编辑入口为 `frontend/src/routing/icing_pricing_dialog.tsx`。逐塔覆冰报告使用 `experiments/routing_icing.py` 和 `modeling/routing/icing.py`。
