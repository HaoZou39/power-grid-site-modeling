# v0 软件框架

## 文档定位

v0.1 最初只验证软件骨架和插件边界：浏览器通过 FastAPI 提交一个任务，Worker 从队列领取任务，
插件执行后将状态和结果写回数据库，前端查询并展示结果。deterministic demo plugin 仍保留用于外壳回归，
但当前仓库已经接入真实 DEM、landuse、道路、场景、选址和选线实验。本文件先说明共享的软件外壳和当前系统边界，
算法内部口径继续由各算法文档维护。

## CAD 场景附件

当前页面使用 `POST /api/v1/scenes/{scene_id}/cad-files/{cad_id}/feasible-preview`，请求仅含 `source_crs`，返回 token、局部米制 `feasible_zones` 和面积。预览 PNG 沿用 `cad-files/preview/{token}.png`。`POST /api/v1/scenes/{scene_id}/cad-files/feasible-confirm` 接收 token，在场景写入限制及修订核对后将整批可行域原子写入场景区域表后返回范围；重试同一预览复用已应用的结果；不发布用地或改变场景修订。前端接入现有 `SiteEdit`，与手绘可行域采用同一优化和评价请求。下述用地分类接口保留已有数据功能。

场景区域的读取和修改经由场景下的 GET 与 PATCH /regions。四类区域和收藏点共用 SQLite 数据库，各表按场景 ID 隔离。修改使用稳定的操作 ID，按区域 ID 追加或移除，整个批次提交一次事务。同一操作可重试。地图确认删除后结束此次编辑。已有 API 客户端仍可提交被删记录和原操作 ID 请求恢复，服务端核验删除凭据和内容摘要后恢复原网格顶点与经纬度。写入核验当前网格和场景可写状态，同时保存原网格标识、局部米制顶点和 WGS84 顶点。历史任务与案例保留提交时的快照。永久删除场景时清理所属区域及操作记录。地图任务提交时冻结场景区域供 Worker 使用，重评与建设可行性预览采用相同范围。每类工作区第一次持久化区域后，即使用户删到零块，后续请求也以场景记录为准。历史案例中的区域不会自动写入场景。尚未使用场景区域的工作区仍可通过 API 显式提交单次实验范围。局部选址请求在任务外层通过 refine_within_scene 标明局部窗口，入队时将其与已保存可行域逐块求交。

导入预览摘要、备份发布回执及恢复保护标记的 JSON 均显式以 UTF-8 读写，清理预览和审计备份时同样如此，不依赖 Windows 的默认编码。中文图层名称不能使后续预览生成失败。

以下分类接口统一带 `/api/v1` 前缀：`POST /scenes/{scene_id}/cad-files/{cad_id}/inspect` 读取图层摘要；`POST /scenes/{scene_id}/cad-files/{cad_id}/preview` 接收 `source_crs` 与 `layer_kinds`（图层名到 `field/building/road/water/ignore` 的映射），返回预览令牌、场景修订及类别统计。`GET /scenes/{scene_id}/cad-files/preview/{token}.png` 只读图片；`POST /scenes/{scene_id}/cad-files/confirm` 接收令牌并发布分类。确认在场景写锁内再次检查活动任务、封存状态和场景修订，拒绝过期预览。`DELETE /scenes/{scene_id}/cad-landuse` 撤销当前 CAD 分类。附件列表的 `active` 标明当前分类来源。数据口径唯一维护在 `markdown/DATA_MODULE_SUMMARY.md`「CAD 用地图层导入」。

`GET /api/v1/scenes/{scene_id}/cad-files` 返回当前已准备场景的附件列表；`POST` 到同一路径，以 multipart `file` 上传单个 DWG 或 DXF。新文件名返回 HTTP 201 和附件记录。记录包含 `id`、`source_name`、`size_bytes`、`uploaded_at`。扩展名忽略大小写，只做文件类型和大小校验，不解析 CAD 内容；空文件或扩展名不符返回 400，超过 80 MiB 返回 413，场景未准备返回 404，封存场景和活动任务沿用现有场景写入限制。

同名比较只在当前场景内进行，按 NFC 后的 basename 忽略大小写，内容用 SHA-256。同名且内容相同返回 HTTP 200 和已有记录，并标明 `reused`，不新建附件。同名但内容不同返回 HTTP 409，`code` 为 `cad_name_conflict`，`matches` 列出全部同名附件；不猜测替换目标，也不写文件。确认后 `POST /scenes/{scene_id}/cad-files/{cad_id}/replace` 只替换该 id：先写入临时目录，再替换原目录，失败时保留原附件，并丢掉该附件尚未确认的预览。`DELETE /scenes/{scene_id}/cad-files/{cad_id}` 只删除该附件。当前 `cad_landuse_import.json` 指向的附件不能直接替换或删除，须先用 `DELETE /scenes/{scene_id}/cad-landuse` 撤销分类。删除附件不撤销已交给页面的可行域，也不改其他场景。

`experiments/scene_cad_files.py` 在场景锁内读写附件。新附件仍用随机 id，目录为 `scenes/<scene_id>/cad_files/<id>/`，原始字节保存为 `source.dwg` 或 `source.dxf`，记录写入 `metadata.json`。客户端文件名只用于显示，不用于构造保存路径。场景重建复制并保留整个附件目录，删除场景时随场景删除。附件不属于建模标准产物，不改变场景数据版本和约束，不进入任务快照或自动重评。页面行为以 `markdown/FRONTEND_IMPLEMENTATION_SPEC.md`「CAD 文件添加」为准。

## 目录边界

选线模块化改造保持现有 Jobs/Worker/HTTP 协议。任务配置在不依赖插件实现的配置模块维护，插件与 CLI/实验共同引用；旧导入名兼容保留。运行结果数据类型不放在搜索入口，输出写入只依赖结果契约。公共输出目录处理由输出工具维护，选线运行器不再导入站址运行器。算法组件只在算法内部显式装配，不增加后端任务服务的算子分支。

```text
frontend/       React + TypeScript 页面和 API client
backend/app/    FastAPI、领域协议、用例和基础设施适配器
worker/         后台任务执行入口
plugins/        显式注册的内置插件
agent/          只读工具和编辑提案。确认前不改地图，也不提交搜索
experiments/    实验上下文、标准输出和 artifact 编排
data_tools/     数据读取和转换模块
modeling/       目标、约束、指标和 evaluator 模块
algorithms/     引导式多目标搜索、CMA-ES、Adam 和 VAE-like 算法模块
deploy/         Docker Compose 部署文件
masking_pipeline/ 按坐标生成四份站点数据的流水线；不单独提供 Web 服务
```

## 精简运行包

Git 源码部署和独立 ZIP 均携带 `third_party/libredwg/` 下的两套 x64 程序、许可和对应源码。源码部署沿用设置中的软件更新与重启，独立包沿用解压升级。导入时无需下载、修改系统 PATH 或写入全局安装目录。容器从同一份源码构建镜像内的转换器。选择顺序见[DWG 转换器](DATA_MODULE_SUMMARY.md#dwg-转换器)。

Windows 和 Linux 共用一个 ZIP。打包器从指定 Git 提交提取软件运行文件，用锁文件安装前端依赖并在临时目录构建。交付预编译页面、Python 运行代码、依赖声明、默认配置和空密钥模板。按插件、任务、报告和导入依赖保留必要的实验装配模块。除内置 FM-Steer 权重、选线来源清单和[固定覆冰图版](DATA_MODULE_SUMMARY.md#温州选线覆冰规划推定分区)等软件资源外，不交付现场资料、区域图层、已建场景、个人状态、缓存和结果。测试、历史迁移、研究脚本和开发环境也不进入 ZIP。

专用入口从解压目录启动本地队列和内置执行线程，前端与 API 共用 `127.0.0.1:8010`，端口可显式指定。只公开编译后的静态目录。沿用现有 API、插件和计算规则。初次运行可无数据。运行包等场景坐标框架可用后再加载在线地图，缺少输入时引导用户准备场景。真实任务需要另备数据。运行包禁用 Git 更新，保留管理员密码对助手设置的保护，升级时另解压新版并迁移所需状态。安装和验收入口见[运行说明](LOCAL_RUN_GUIDE.md#standalone-zip)。

## 当前系统总架构

本节描述仓库当前的实际运行边界。v0.1 的 deterministic demo 仍用于验证软件外壳，
但真实场景、选址和选线已经通过同一套 Jobs、Worker、插件和实验输出协议接入。
系统按“交互与任务 → 实验装配 → 科研计算 → 场景与产物”分层；上层只调用下层的明确接口，
不把算法实现写进 API 或前端。

```mermaid
flowchart TD
    U[用户 / 浏览器 / CLI] --> FE[frontend\n决策地图、配置、结果、Agent 面板]
    FE --> API[backend/app\nFastAPI 路由与请求模型]
    API --> APP[application\nJobService、Registry、AgentGateway]
    APP --> Q[TaskQueue\n内存队列或 Redis]
    Q --> W[worker\n任务领取、进度、取消、失败恢复]
    W --> PL[plugins\n显式注册的 Data / Algorithm / Site 插件]
    PL --> EX[experiments\n场景快照、问题装配、算法调用、输出发布]
    EX --> DT[data_tools\n读取、坐标转换、1m 标准化]
    EX --> MD[modeling\n目标、约束、指标、Evaluator]
    EX --> AL[algorithms\nGuided Search、Routing NSGA-II、CMA-ES、Adam、VAE-like]
    DT --> SC[scenes\n标准场景数组与 metadata]
    SC --> EX
    MD --> AL
    AL --> EX
    EX --> OUT[outputs\nCSV、JSON、PNG、HTML、manifest]
    OUT --> API
    API --> FE
    AG[agent\n只读工具、记忆、偏好、编辑提案] --> APP
    FE --> AG
    INF[Repository / PostgreSQL / SQLite\n场景锁、输出目录、任务状态] --> APP
    DEP[deploy\nCompose、API、Worker、Redis、PostgreSQL] -.部署.-> API
    DEP -.部署.-> W
```

### 一级模块职责

| 一级模块                   | 主要职责                                         | 关键边界                                     |
| -------------------------- | ------------------------------------------------ | -------------------------------------------- |
| `frontend/`              | 展示地图、编辑问题、提交任务、查看实验和方案     | 不读取`outputs/`，不实现目标函数或搜索算法 |
| `backend/app/`           | HTTP、任务用例、插件注册、任务状态和基础设施适配 | 不直接实现算法，不在路由里读取科研矩阵       |
| `worker/`                | 在后台执行插件，报告阶段、处理取消和失败         | 不处理 HTTP，不决定算法细节                  |
| `plugins/`               | 把稳定插件 ID、schema 和`run()` 接到任务系统   | 通过显式注册发现，不做动态算法扫描           |
| `experiments/`           | 把场景、配置、建模和算法组装成一次可复现实验     | 负责快照、缓存、结果写出和原子发布           |
| `data_tools/`            | 生成统一坐标和 1 m 栅格数据                      | 不训练算法，不计算优化目标                   |
| `modeling/`              | 提供目标、硬约束、后验指标和统一 evaluator       | 不读取原始 tif/csv/GeoJSON                   |
| `algorithms/`            | 生成候选、搜索、选择和优化                       | 不读取原始数据，不重写建模公式               |
| `agent/`                 | 读取当前工作区并提出编辑方案                     | 用户确认前不改地图，不直接提交搜索           |
| `scenes/` / `outputs/` | 保存标准场景和完成实验产物                       | 通过版本、哈希、锁和临时目录保证一致性       |

### 依赖方向

```text
frontend
  → backend/app API
  → application / domain protocols
  → worker + plugins
  → experiments
  → data_tools / modeling / algorithms
  → scenes / outputs
```

科研计算层的内部方向是：

```text
data_tools → modeling → algorithms
      \\          ↓          /
       └──── experiments ───┘
```

`experiments/` 是组合层：它读取场景产物、构造 `ProblemContext`，把 `modeling` 的 evaluator
传给 `algorithms`，然后把结果写成标准 artifact。`algorithms` 不反向调用 `experiments`。

### 跨模块数据对象

| 数据对象                   | 生产者                              | 消费者                                   | 内容                                                 |
| -------------------------- | ----------------------------------- | ---------------------------------------- | ---------------------------------------------------- |
| `SceneBundle`            | `data_tools/`、`scene_store.py` | `experiments/`、只读 API、地图         | DEM、landuse、道路、可选永农掩膜、坐标帧、版本和来源 |
| `TaskConfig`             | 前端 schema/API、CLI                | `plugins/`、`experiments/`、算法配置 | 场景、用户约束、算法参数、设备、seed、输出名         |
| `ProblemContext`         | `experiments/` + `modeling/`    | `algorithms/`、单点重算、报告          | 对齐数组、坐标范围、约束掩膜、缓存和 evaluator       |
| `Evaluator`              | `modeling/`                       | `algorithms/`、报告、复核              | 候选解 → objectives、feasibility、hard metrics      |
| `AlgorithmResult`        | `algorithms/`                     | `experiments/`                         | 候选、Pareto 集、评价次数、执行信息、停止原因        |
| `ExperimentArtifacts`    | `experiments/`                    | backend artifact API、frontend           | CSV、JSON、图片、HTML、summary、输入快照             |
| `AgentWorkspaceSnapshot` | frontend Agent 模块                 | `agent/`、Agent Gateway                | 当前编辑、候选、偏好、场景和选择记录                 |

### 实验任务时序

```mermaid
sequenceDiagram
    participant Browser as Frontend
    participant API as Backend API
    participant Queue as Queue
    participant Worker as Worker
    participant Plugin as Plugin
    participant Exp as Experiments
    participant Compute as Data/Model/Algorithm
    participant Store as Scenes/Outputs

    Browser->>API: POST /api/v1/jobs + config
    API->>API: 校验 plugin_id 与 JSON schema
    API->>Queue: 创建 queued Job
    Queue-->>Worker: 领取 job
    Worker->>API: 状态 running / 阶段进度
    Worker->>Plugin: validate_config + run()
    Plugin->>Exp: 组装一次实验
    Exp->>Store: 锁定并复制场景快照
    Exp->>Compute: 构造上下文、评价器和算法
    Compute-->>Exp: 结果与执行统计
    Exp->>Store: 临时目录写出并原子发布 artifacts
    Plugin-->>Worker: PluginResult
    Worker->>API: succeeded / failed / cancelled
    Browser->>API: 轮询 Job 与实验 artifact
    API-->>Browser: 状态、summary、CSV、JSON、图片
```

### Agent 数据流

Agent 是交互辅助层，不是算法执行层：

```mermaid
flowchart LR
    WS[Frontend workspace\nSiteEdit + 当前方案] --> SNAP[workspace snapshot]
    SNAP --> GW[Agent Gateway]
    GW --> TOOLS[只读场景、实验、报告和方案工具]
    GW --> LLM[Agent loop / LLM]
    LLM --> PROP[编辑提案 / 说明 / 记忆变更]
    PROP --> CONF{用户确认}
    CONF -- 否 --> DISCARD[丢弃提案]
    CONF -- 是 --> APPLY[frontend edit_ops / memory API]
    APPLY --> SCENE[场景或用户状态发布]
```

Agent 可以读取场景、实验和报告，但不直接修改算法参数、提交 Job 或写地图；确认后的具体写入仍由前端和后端既有接口完成。

前端由 `App.tsx` 加载服务健康状态与决策地图。地图工作区提交任务并读取状态，选址和选线的结果面板分别处理对应的方案。`problem_snapshot.ts`、`run_status.ts` 和 `solution_record.ts` 提供实验快照、任务状态和 CSV 适配。详细文件地图见 `markdown/CODE_MAP.md`。

API 层不读取算法代码，Worker 不处理 HTTP，插件不读取数据库。跨层数据通过明确的 Python 类型和 JSON schema 传输。

## 任务流

`site.reevaluate_poses` 的结果包含实际计算使用的 `coordinate_context`，由同一输入快照生成，前端与持久化工作区核对。数据发布接口返回的版本应在客户端同步失效旧方案之后再异步刷新，版本未确认时不得发起评价或运输报告。坐标绑定和恢复流程以 `markdown/FRONTEND_IMPLEMENTATION_SPEC.md` 5.7 为准。

选址重评使用内置 `site.reevaluate_poses` Job，输入为场景、预期 `scene_revision`、当前约束和带稳定 id 的待评或失败位姿。携带来源实验 id 的任务在成功时通过 `experiments/site_edited_store.py` 写入实验记录，口径见 `markdown/FRONTEND_IMPLEMENTATION_SPEC.md` 的「选址方案重评与记录」。整轮共用一份输入快照和距离场，分批评价；成功后一次发布结果，失败或取消不应用部分结果。选线重评使用 `routing.reevaluate_routes`，输入为场景、预期版本和坐标网格、当前工程约束，以及带编号的完整局部米坐标。与选线任务共用入队时绑定的楼群禁跨区和共享电力线版本。返回的 `objective_names` 给出当前任务的目标顺序，普通另存用同一顺序写入案例。它固定这些杆塔，在场景锁内对当前场景文件计算哈希并复用基础栅格缓存，不复制场景矩阵；整批只构建一次选线上下文，成功后一次返回；失败或取消不返回部分线路。工程违规留在评价结果里。两条重评都不运行搜索。提交和执行都校验版本。同场景的排队、运行及取消中任务互斥，并拒绝数据修改。同步评价、报告及可行性图生成使用独立计算锁协调，通常先取计算锁再取短数据锁；删除为保留并发删除后返回 404 的语义，在数据锁内非阻塞探测计算占用，绝不等待计算锁；地图资源和场景目录不取计算锁。提交任务时，已排队、运行或取消中的同场景任务仍立即互斥。若仅有短时间的同步计算（如预加载可行性图），提交可短暂等待读取结束，取得锁后再次检查任务占用和场景版本。超时仍返回场景忙。执行锁由内核管理，进程退出自动释放，任务遗留状态沿用 Worker 恢复规则。

场景输入在数据锁内完整读取到独立数组，并记录版本、来源签名和永农掩膜；约束、缓冲和距离场在锁外计算，不能再读取活动场景补充输入。场景列表读取原子发布的轻量目录快照，启动迁移已有场景描述；列表请求不等待场景数据锁，不读取大矩阵。数据准备状态与计算占用状态分别返回。发布失败保留原描述，删除成功移除描述。

地图区域路由只依赖 `experiments/scene_files.py` 提供的场景路径和网格标识，可在轻量进程中导入。

1. `POST /api/v1/jobs` 校验插件 ID 和配置。
2. API 将 `queued` 任务写入数据库后返回任务编号，并用队列通知 Worker。通知失败时，同一个任务仍可查询和取消。
3. Worker 收到通知或等待超时后，从数据库按提交顺序领取待执行任务，原子更新为 `running`。通知丢失、重复或队列暂时离线时，同一条记录仍只执行一次。
4. 插件通过 reporter 写入进度、阶段和消息。
5. 插件返回结构化结果，Worker 将任务更新为 `succeeded`；异常则更新为 `failed`。失败阶段留在任务的 `stage` 上；没有阶段信息时记为 `failed`。
6. 前端通过 `GET /api/v1/jobs/{job_id}` 查询状态，通过 `/result` 查询结果。刷新页面后仍读取同一条任务记录。
7. `POST /api/v1/jobs/{job_id}/cancel` 将排队任务直接取消，运行任务改为 `cancelling`，执行器到检查点退出后才确认为 `cancelled`。取消中仍占用场景，进度检查和发布前检查不得省略。若在执行器处理异常或恢复中断任务时，取消先于失败写入生效，执行器仍须确认取消并释放场景。任务失败的公开响应不含 traceback，完整堆栈只写服务端日志。

部署只允许一个 Worker（含内置 Worker），用共享输出目录下的 `user-state/worker.lock` 系统锁独占。持锁启动时将遗留运行任务标失败、取消中任务确认取消。已排队的任务保留在数据库中，由 Worker 继续领取。

`site.build_scene` 使用这条阶段序列：`generating_data`、`validating_data`、`rebuilding_scene`，成功后阶段为 `ready`。路径、QA 和失败时保留旧数据包的规则写在 `markdown/DATA_MODULE_SUMMARY.md`。它不新增任务系统。

开发测试默认使用内存 SQLite 和内存队列，API 在同一进程启动内置 Worker。设置 `DATABASE_URL=sqlite:///outputs/v0/jobs.db` 后可使用文件 SQLite。Docker Compose 使用 PostgreSQL、Redis 和独立 Worker，具体适配由 Repository 和 TaskQueue 接口隔离。

## 插件协议

每个插件提供：

- 稳定的 `id` 和 `version`
- `describe()` 返回名称、类型、说明和配置 schema
- `validate_config()` 校验配置
- `run()` 执行任务并返回 `PluginResult`

插件通过显式注册表发现。新增插件只需实现协议并在组合根注册，不修改任务服务、API 路由或前端任务页面。

`PluginSpec.config_schema` 是配置表单的唯一来源。前端根据该 JSON Schema
渲染对象、字符串、数字、布尔值、枚举和基础数组字段，并在提交前按 schema
归一化配置；新增插件字段不需要修改 `App` 或 API 路由。`create_app` 接受显式
`PluginRegistry`，因此测试、实验入口和部署组合根都可以注入不同插件集合。

`JobService` 只依赖 `PluginRegistry`、`JobRepository` 和 `TaskQueue` 接口。
内存/SQLite、PostgreSQL 和 Redis 实现位于基础设施适配器中，插件不会依赖数据库
或 HTTP；这使得同一个插件可以在本地测试、嵌入式 worker 和独立 worker 中复用。

`site.partitioned_guided_search` 是一个普通 Job 插件，通过现有 Jobs API 提交并由单个 Worker 执行。它在实验层把安全搜索中心范围切成 4 或 6 个矩形分区，对同一全局场景和 HaulField 运行有界的 Guided Search；`max_parallel_tiles` 限制插件内部并发。所有子搜索完成后以全局坐标重算、合并候选并输出一个标准实验目录。它不新增前端交互或 Job/Queue 数据模型；分区和输出契约见 `markdown/GUIDED_SEARCH.md`。

后续插件类型包括：

- `DataTool`：生成统一 1 m 局部栅格和数据 manifest
- `AlgorithmPlugin`：执行优化算法
- `ObjectivePlugin`：计算 soft objective
- `ConstraintPlugin`：计算 hard feasibility 和约束
- `MetricPlugin`：生成后验指标

## v0.1 API

- `GET /api/v1/health`
- `GET /api/v1/plugins`
- `GET /api/v1/compute-inventory`：只读返回实际执行任务的 Worker 的逻辑核、可用核与配额、CUDA 及每块 GPU 的编号、型号和总显存。本地 Worker 与 API 同进程时现场读取并缓存；独立 Worker 启动时把同一份结果写到 `outputs/user-state/worker-compute.json`，API 只读该文件。
- `GET /api/v1/experiments`
- `POST /api/v1/experiments`
- `GET /api/v1/experiments/{experiment_id}`
- `GET /api/v1/experiments/{experiment_id}/artifacts/{artifact_id}`。选线表格可附 `routing_table=true` 读取补全显示字段的历史线路或筛选快照。补读使用归档的坐标网格，高程和实际建筑净距只从对应版本的栅格恢复，历史文件保持原样。
- `DELETE /api/v1/experiments/{experiment_id}`
- `POST /api/v1/jobs`
- `POST /api/v1/jobs/{job_id}/cancel`
- `GET /api/v1/jobs/{job_id}`
- `GET /api/v1/jobs/{job_id}/result`
- `GET /api/v1/scene-preview` 按 `lat`、`lon`、`side_length_m` 返回与建成场景相同的研究域 frame。它只计算边界，不构建场景、不下载数据、不切换场景，也不改全局坐标系。
- `GET /api/v1/scenes`
- `GET /api/v1/scenes/{scene_id}/landuse-overlay/{layer}`
- `GET /api/v1/scenes/{scene_id}/obstacle-overlay`
- `GET /api/v1/scenes/{scene_id}/map-layers`
- `GET /api/v1/scenes/{scene_id}/dem-overlay`
- `GET /api/v1/scenes/{scene_id}/routing-engineering` 返回当前场景的 `terrain`，内含 `mountain_slope_deg` 和 `terrain_options`（周边高差倍数 `relief_factor`、谷地档位 `valley_strength`），以及已保存的 `selected_voltage_kv` 和覆冰重现期；没有电压记录时 `selected_voltage_kv` 为空。同一路径的 PUT 可单独保存该对象，或随电压工程表单一起保存电压、重现期和该电压档位。两档电压共用地形设置，省略时保留已保存值。新任务按显式参数、场景设置、系统默认依次取值并写入快照。重评、另存、收藏与评价一致性检查保留当时的设置。旧客户端漏传地形设置时从来源任务补全。历史任务不自动升级，主动切换新版后重评另存。删除场景同时清理场景参数。
- `GET /api/v1/scenes/{scene_id}/terrain-classification-overlay`（选线山地/平地判定只读参考图）。查询参数含 `mountain_slope_deg`、`relief_factor`、`valley_strength`，响应头 `X-Terrain-Mountain-Percent` 给出图中山地像元百分比。进程内按场景、DEM、用地、网格元数据、判定配置、坡度、周边高差门槛、谷地识别和显示尺寸缓存完成投影、研究区裁剪和最近邻缩放的 PNG。每次预览在场景锁内核对 DEM、用地、网格元数据的文件标识、大小、修改时间、状态变更时间和完整内容的 SHA-256。即使同尺寸文件原地改写且时间戳不变，也要重新生成受影响的预览。用地或网格元数据变化不使 DEM 特征失效。相同请求共用计算，响应保持 `no-store`。调坡度时复用同一 DEM 和判定配置的只读粗网格特征，仅留最近一组，受内存上限约束且不写场景文件。仅地形预览对最近邻重投影使用可用的选线计算线程，在同一张调色板图上依次完成研究区裁剪和限长边缩放，最后仅编码一次。未指定显示尺寸的内部调用仍返回完整图。
- `GET /api/v1/scenes/{scene_id}/road-segments`
- `GET /api/v1/scenes/{scene_id}/admin-boundaries`
- `POST /api/v1/scenes/{scene_id}/data-import/preview`（multipart：可选 farmland、roads，外部道路须 provider）
- `GET /api/v1/scenes/{scene_id}/data-import/preview/{token}/farmland.png`
- `GET /api/v1/scenes/{scene_id}/data-import/preview/{token}/roads`
- `POST /api/v1/scenes/{scene_id}/data-import/confirm`（token）
- `POST /api/v1/scenes/{scene_id}/data-import/restore-osm`
- `DELETE /api/v1/scenes/{scene_id}/protected-farmland`
- `GET /api/v1/scenes/{scene_id}/protected-farmland-overlay`
- `POST /api/v1/scenes/{scene_id}/landuse-patch`
- `POST /api/v1/scenes/{scene_id}/site-report`
- `POST /api/v1/scenes/{scene_id}/pose-objectives`
- `POST /api/v1/scenes/{scene_id}/construction-feasibility-overlay`
- `GET /api/v1/scenes/{scene_id}/favorites`
- `POST /api/v1/scenes/{scene_id}/favorites`
- `PUT /api/v1/scenes/{scene_id}/favorites/{favorite_id}`
- `DELETE /api/v1/scenes/{scene_id}/favorites/{favorite_id}`

删除收藏成功返回 HTTP 204 空响应；路由显式禁用响应模型，避免 FastAPI 从返回注解推导响应体而阻断应用启动。

收藏场景身份支持固定预置项和 `SCENE_ROOT` 下已发布全部标准产物的动态场景；只检查受控路径和产物存在性，不读取大矩阵，不要求动态场景出现在原始输入的固定映射中。收藏创建与单点评价分开，保存请求不触发建场或优化。

`DELETE /api/v1/scenes/{scene_id}` 在工作线程中取得场景写锁，锁内检查存在性和活动任务，再删除场景目录、该场景区域及收藏；历史实验产物保留。锁的取得、使用和释放必须在同一线程，不跨 `await` 持锁。并发删除同一场景时，先到的请求成功，后到的请求返回 404；有排队、运行或取消中任务时返回 409。

`PATCH /api/v1/scenes/{scene_id}` 只更新 `scene.json` 的 `title`。目录名仍是场景 id，不改矩阵、frame、实验或收藏。空名称返回 422。该场景有活动任务时返回 409。列表读取时优先用这份显示名，没有时才用预置名称或目录名。

- `POST /api/v1/agent/chat`
- `GET /api/v1/agent/ops`
- `GET /api/v1/agent/settings`
- `PUT /api/v1/agent/settings`
- `GET /api/v1/agent/memory`
- `POST /api/v1/agent/memory`
- `GET /api/v1/agent/preferences`
- `PUT /api/v1/agent/preferences/defaults`
- `POST /api/v1/agent/preferences/choices`

`GET /scenes` 固定返回 `cangnan`（苍南）和 `yongjia`（永嘉），即使后者尚未构建。每项包含 `ready`、`missing`、显示名和地图 frame；就绪 frame 来自场景 metadata，未就绪预览 frame 来自该场景真实 reference GeoTIFF 与 landuse shape，并同样带上正北研究域。`site.prepare_scene` 接受当前场景 id。苍南、永嘉使用 `experiments/scene_store.py` 中受控的四文件路径；其他已发布场景使用该目录 `scene.json` 记录的原始文件。构建在私有临时目录完成后发布；失败不产生 ready 场景。已 ready 场景在普通打开时直接复用；`rebuild: true` 会重新生成并融合官方水系。具体输入路径和发布口径见 `markdown/DATA_MODULE_SUMMARY.md`。

`/scenes/{scene_id}/pose-objectives` 接收决策搜索的约束字段（`searchConfig()` 去掉 `scene_name`）和至多 200 个解码后的 `{x, y, theta}`，按 `experiments.launch_site_run.evaluate_form_poses` 返回与 `solutions.csv` 同列的记录。它不提交任务。Worker 在优化阶段把进站距离场的安全数组缓存发布到 API 与 Worker 共享的场景卷；`pose-objectives` 与 `site-report` 按 `markdown/MODELING_MODULE_SUMMARY.md` 的原点绑定与失效规则跨进程复用。API 仍保留进程内 LRU；共享缓存缺失、损坏或版本不兼容时回退到原有构建流程。两个接口只在读取场景文件快照时持有场景锁，距离场在锁外读取或构建；同一缓存键用 `.haul_field_cache/.building/<key>.lock` 跨进程只构建一次，后到者等前者写完再读盘。`site-report` 进程内缓存命中不取场景锁。`POST /jobs` 取场景锁最多等待 30 s（`SUBMIT_SCENE_LOCK_WAIT_SECONDS`），仍被占用时返回 409 `scene_busy`，不再报 422。两个接口的日志都输出分段耗时：`pose_objectives total_s/scene_s/eval_s` 与 `pose_objectives scene_build inputs_s/building_s/total_s`，进站距离场读盘或构建耗时记录在 `haul_field_cache`，详情耗时记录在 `site_report total_s/field_s/...`。前端何时调用见 `markdown/FRONTEND_IMPLEMENTATION_SPEC.md` 7.5。

`/scenes/{scene_id}/construction-feasibility-overlay` 接收当前山地/农田策略及手绘禁区、可行域，只读加载场景 `landuse_1m.npy`，复用优化器的约束掩膜组合函数，并返回红绿二值 RGBA PNG。它不创建任务，不写场景或实验文件，也不改变优化约束；绿色仅表示对应 1 m 地表网格未被当前 hard mask 阻止。

`/scenes/{scene_id}/favorites` 为人工点选与优化结果提供同一套独立收藏 CRUD。API 只传经纬度、长宽快照和北向顺时针方位角，不参与算法、`SiteEdit` 或 Agent。SQLite 文件由 `FAVORITES_DB_PATH` 配置，默认 `outputs/user-state/favorites.sqlite3`；默认路径和环境变量中的相对路径均相对于仓库根目录，放在场景目录之外以免场景重建覆盖。当前无用户认证，同一服务的用户共享收藏。字段、坐标、持久化和地图交互口径见 `markdown/FRONTEND_IMPLEMENTATION_SPEC.md` 7.5。

三个地图图层 GET 接口都是只读可视化服务。`map-layers` 返回 DEM、四类 landuse 图片和当前道路段（含供应来源、道路产品 id 和永农内容哈希）的可用状态及 DEM 真实高程范围；`dem-overlay` 返回由对齐后 DEM 生成的缓存 PNG；`road-segments` 返回既有 `[x1, y1, x2, y2]` 局部米坐标与逐段 `kinds`，道路到 WGS84 的显示转换仍统一由前端 `SiteFrame` 完成。这些接口不改变场景数组、优化配置或实验结果，DEM 图片缺失也不改变场景就绪状态。

`admin-boundaries` 也是只读可视化服务：按场景显示范围加少量缓冲裁剪 `masking_pipeline/data/regional/admin_boundaries.geojson`，返回 WGS84 GeoJSON（区县级与乡镇级边界及名称标注点），前端直接作为地图 source，不经 `SiteFrame`。边界文件缺失时，直接请求返回 404 和 `admin_boundaries_missing`，只提示待补齐的相对路径。它是区域显示数据，不随场景数据版本变化，不参与场景锁；来源与提取口径见 `markdown/DATA_MODULE_SUMMARY.md`「行政边界显示数据」。

`/agent/chat` 接收当前工作区快照和对话，返回说明以及可选的编辑提案。提案里的操作清单、校验和确认流程以 `markdown/AGENT_MODULE.md` 为准。`/agent/ops` 只返回这组操作的 JSON Schema。`/agent/settings` 管理长期记忆开关和私密模型配置，写操作不需要管理员密码；GET 不返回 API Key。记忆和偏好的写接口只在用户确认或点击后调用，口径同样以 `markdown/AGENT_MODULE.md` 为准。部署时只有 API 挂载忽略提交的 `memory/` 目录，用于保存设置、文字记忆与偏好记录。

任务状态为 `queued`、`running`、`cancelling`、`succeeded`、`failed`、`cancelled`。实验目录扫描
`EXPERIMENT_OUTPUT_ROOT`（默认 `outputs/`）下包含 `run_summary.json` 的直接子目录，
并通过安全 artifact URL 提供 PNG、HTML、JSON 和 CSV。界面搜索先在输出根目录下的临时子目录生成完整产物，成功后再整目录发布到实验名称对应的位置；`resolved_config.json` 中仍记录最终输出路径。覆盖同名实验时，计算或写出失败保留原实验的配置、方案和完成标记；发布替换失败时恢复旧目录。成功覆盖不保留上一种算法的残余文件，例如 `runs.csv`。选线上下文从输入快照完整读取普通 NumPy 数组，不保留快照文件的内存映射或打开句柄；只读栅格缓存持有这些独立数组，不能延长临时快照文件的占用时间。因此上下文和缓存仍存在时，Windows 也必须能重命名发布目录，或在失败、取消时删除临时快照。缓存容量、失效键和算法评价口径不因此改变。失败或取消时如果清理临时目录也失败，保留原始任务异常，将清理失败和残留路径记录到异常说明及日志；没有原始异常时直接报告清理错误。`DELETE /api/v1/experiments/{experiment_id}`
只删除这样一个已完成目录，不能通过路径离开输出根目录，也不会删除没有 `run_summary.json` 的目录。API 容器必须能写入 `outputs/`，只读挂载会让确认删除失败。
`POST /experiments` 手动另存当前工作区，接收名称、场景、完整评价约束和保留方案的 id、位姿、手动标记、层级与局部优化来源。另存时可以用 `source_experiment_id` 记录出处。若请求提供预期场景版本，复用来源指标与重新评价两条保存路径都要核验实际归档的版本。向来源实验写回位姿评价时，调用方须同时提供场景版本和方案编号。后端拒绝忙碌场景，复用现有评价器重新计算目标和可行性，在输出根目录的私有临时目录写入 CSV、场景/约束引用与 `workspace_solutions.json`，完整完成后原子发布为独立案例。目录 id 由服务端生成，显示名称存入摘要，同名不覆盖。目录扫描忽略私有临时目录。新案例可通过原有列表、artifact 和删除接口管理；其工作区文件保留全部方案而不按当前可行性再次筛掉。选址与选线另存由 `backend/app/application/experiment_save.py` 编排。选址优先核对并复用未修改自动结果的评价；核对未通过时在场景计算占用下重新评价。来源受保留策略保护，直至本次另存退出。HTTP 只校验请求并转换结果和错误。交互口径见前端权威文档。

「导入案例」通过 `GET /experiments?cases_only=true` 只列手动另存的案例：新案例摘要以 `is_case=true` 标记，已有选址 `workspace_solutions.json` 和旧选线 `routing_workspace` 案例继续识别。选址案例摘要若没有 `scene_name`，目录读取时只在 `site_form_snapshot.json` 或 `resolved_config.json` 的顶层字符串能明确读到时补进返回的摘要，不改目录里的文件；仍读不到的案例不归入任何场景。自动选址结果仍不返回 `scene_name`。自动优化目录不列入案例。一次选址（含局部优化）或选线成功发布后，`experiments/auto_result_retention.py` 只检查该场景、该类型：保留最近 2 次已完成自动结果，并删除更早且不受保护的整个目录（选线包含其场景快照）。手动案例、来源不明的旧目录、没有 `run_summary.json` 的目录、正在写入的目录，以及当前结果、另存来源和排队/运行/取消中的任务所占用的结果都不删除。清理失败只记后端日志，不把已成功的优化改成失败。应用启动时不批量清理。新自动结果在 `run_summary.json` 写入 `result_origin=auto` 和 `completed_at`，目录接口读摘要时去掉这两项；选址摘要也不因此多返回 `problem_type` 或 `scene_name`。自动优化产物仍完整保存在原输出目录，任务完成后通过原有实验列表或单项查询和 artifact 接口读取，不依赖案例列表。`POST /routing-experiments` 接收案例名称、来源实验 id 和当前任务配置，从来源线路读取塔位；在场景锁内使用当前场景和约束逐条重新评价，不运行优化，不复制大型场景矩阵，保存全部线路、可行性、逐档报告、配置、数据版本和来源，完整写出后原子发布。`resolved_config.json` 的实验名和摘要显示名均为案例名称，目录使用独立 id。`data_metadata.json` 的 `input_hashes` 是本次重评时实际读取的场景文件 SHA-256，`source_input_hashes` 是来源结果记录的输入哈希，两者可不同；源文件不存在对应记录时不虚构。场景网格或端点与线路不一致时拒绝；零塔线路允许，重新评价变为不可行的线路也保留。场景锁保护评价和发布期间的场景一致性。

任务生成的插件 artifact 后续应复用同一 manifest 结构。正式身份认证、数据集版本管理和真实
算法接入在后续增量中实现。

旧的 protected-farmland 预览与确认接口已移除。统一导入的备份、版本核对、发布保护与回滚契约以 `markdown/DATA_MODULE_SUMMARY.md` 为准。有运行或排队任务时拒绝导入与恢复。API 镜像通过 `backend/requirements-data.txt` 安装同步数据处理依赖，API 与 worker 都需要 libarchive-tools 解压 RAR。

前端 Nginx 代理允许 170 MiB 请求体，覆盖一次两份各不超过 80 MiB 的道路与永农上传及 multipart 开销；`proxy_read_timeout` 为 300 s，以覆盖同步预览及报告计算。单文件实际限制仍由 API 校验，代理放大上限不放宽单文件规则。

Worker 的每个进度检查点通过一次带 running 状态条件的原子更新写入进度。写入成功即可继续计算，条件未满足时才读取任务并处理取消。取消或完成后迟到的回调不能覆盖阶段、文案或更新时间。插件自定义的成功阶段与结果在同一次条件更新中提交，不再成功后另写一次进度。

`backend/app/infrastructure/repository.py` 集中定义任务开始、取消、进度和终态的允许转换。SQLite 与 PostgreSQL 适配器分别用带当前状态条件的原子 SQL 更新执行同一组规则。

## 选线任务接入

`routing.nsga2` 通过现有 Jobs API 注册，配置为 `plugins/routing_plugin.py` 的 `RoutingRunConfig`，必须提供两端经纬度和实验名。最大水平档距、塔基半径、最大转角和道路退距可显式填写，缺省值来自项目配置。它复用 Worker、取消、场景占用、实验目录和 artifact 查询，不新增队列或任务状态。`plugins/schema.py` 与站址共用嵌套 schema 展开。

`experiments/launch_routing_run.py` 在场景锁内保存独立输入快照，之后只读计算；输入哈希及数据版本保存在 metadata。`routes.json` 保存有序线路和报告，`run_summary.json` 的 `problem_type=routing` 区分站址。`experiments/output_writer.py` 的 `staged_experiment` 由两类实验共同使用，发布失败恢复原目录；发布前进度回调是取消检查点。净空未校核。

选线新任务在常规搜索后、正式写出前调用独立的无解诊断。仅有诊断时在 `routes.json` 增加同级可选数组 `references`，各项有独立编号、类型、位置数、严重冲突数与原格式的线路报告，`near` 类型必须是有违规明细的不可行线路。条件调整的 `relocated` 记录提供 `endpoint`、`original` 及 `distance_m`，新位置取随附线路报告中的对应端点。其可行标记只适用于副本条件。两类参考线的报告都标为非前沿。诊断计数与时间单列在 `run_summary.json`。它们不写入 `routes`、前沿、正式 CSV、推荐清单或收藏数据源。旧任务缺少该字段时仍可读取。普通手动重评、另存和收藏均不触发诊断。

放宽探索沿用 `routing.nsga2` 插件。任务配置增加可选字段 `relaxation`，前端只填 `source_experiment_id`（无可行线的原任务），其余字段取已载入该结果的编辑区，与原任务相同。电压和工程参数随编辑区取自来源任务，不使用为下一次选线选择的电压，不套用也不回写场景保存的工程参数。Worker 把提交时的两项退距记入 `original_highrise_clearance_m` 和 `original_road_setback_m`，按 `markdown/ALGORITHMS_MODULE_SUMMARY.md`「放宽探索」二分，再把找到的上限写入 `highrise_clearance_m` 与 `road_setback_m` 运行完整选线。带卡口的任务或两项原值都为 0 的任务在校验时拒绝。`resolved_config.json` 记录实际使用值和 `relaxation` 原值。`routes.json` 增加同级 `relaxation`：原值、`cap_m`（0 米也不通时为 null）、实际值、`step_m`、`probe_seconds`、`levels`、`stricter`、`conservative`。`run_summary.json` 保存同一记录。`routes.json` 与 `routes_all_pareto.json` 中每个保存的几何，包括 `routes`、`screened_routes` 和地形精修后的 `terrain_variant`，各带 `original_issues`：按该几何自己的塔位、用原任务两项退距复核的 `feasible`、`locations`、`severe_count` 和 `details`。精修会移动塔位，所以变体不沿用原线路的复核。前端移动塔位后清除该字段。没有 `relaxation` 的任务行为不变。原任务结果只读，放宽任务按普通任务写入历史，可以收藏，收藏快照的 `parameters.relaxation` 保存原值记录。

后端按线路 id 和有序点位归档几何。发布集、完整 Pareto 集、筛选变体、重评报告与另存案例中，每条线路记录自己的水平绕行系数 `tortuosity_k` 和 `tortuosity_status`。每个接入点和中间塔点一并保存局部米坐标 `x/y`、角色 `role`、WGS84 十进制度 `longitude_deg/latitude_deg` 和 DEM 地面海拔 `z`（米）。经纬度取自该方案自己的仿射网格。高程按建模文档的 DEM 像元中心双线性采样，无数据记为 null。K 用本条折线各档水平长度之和除以首末点水平直线距离，两端重合记为 null 和 invalid。按相同点序跳过两端接入点，线路报告保存当前塔基高差 `tower_ranges_m` 和最大坡度 `tower_slopes_deg`，每基一项，缺值记为 null。结束编辑后，后端按提交的点位和当前塔基半径重新计算。打开旧结果时可用原版本 DEM 和原任务半径补齐塔基地形，生成时的微调记录在 `terrain_refinement` 中逐塔保存前后高差（`tower_ranges_before_m` 和 `tower_ranges_after_m`）以及原位到最终位置的水平距离（`tower_displacements_m`，单位米）。读取历史完整结果时可由原始和精修后的对应局部坐标恢复位移。塔位几何改变后只展示当前评价。筛选快照中的点位和排序指标与归档线路同步；可读取原版本 DEM 时在后端取样，独立历史快照沿用已有高程。

删除工作区线路使用 `POST /api/v1/experiments/{experiment_id}/routing-edits/delete`。JSON 请求体包含 `route_id`、`expected_edit_revision`、`scene_name` 和 `frame_id`。成功返回新的工作区修订号，修订冲突返回 409。

读取人工编辑产物 `routes_edited.json` 的线路表视图时，API 根据文件中的工程约束生成 `evaluation_hash`。各条报告按自身的约束指纹和场景修订核对，既有归档文件可直接读取。

选线产物在生成时保存完整目录中的显示编号，发布子集和同一线路的塔基微调版本沿用该编号。人工编辑按线路 id 和显示编号一起校验。旧实验缺少显示编号时，按完整目录原顺序从 1 开始恢复。仅有发布结果的旧实验按自身目录恢复，筛选案例沿用快照中的 `original_number`。删除其他线路后，剩余线路保留原编号。

结束塔位编辑后，后台按该条线路的新几何生成并保存报告。同一份产物的后续编辑复用编号索引，替换目录文件后重新读取。点选方案直接显示已有报告。重新打开改过塔位的方案只显示与当前几何匹配的塔基微调信息。

## 筛选案例接口

`POST /api/v1/filter-cases` 接收命名的筛选快照，经 `backend/app/infrastructure/filter_cases.py` 校验轮次数量和最终顺序后独立归档。复用实验目录、产物读取、案例列表与删除接口；不依赖来源目录，不调用插件、评价器或优化器。保存时统一校验候选身份，各走廊独立检查筛选轮次与计数，再应用 scope.max_tortuosity（缺省或 null 表示不限），复核各组与全局保留顺序。任务摘要中 stop_reason 为 engineering_disconnected 时表示全图放宽检查已证明断连，正常保存空结果并标记 optimizer_executed 为 false。阶段诊断记入 execution_details.initialization_recovery。新清单 max_tortuosity 为 null，search_preferred_k 记录搜索参考值，min_display_k 记录微调后代表中的最小有效 K，二者同步写到任务摘要，旧清单沿用所存上限。按几何补齐绕行系数后再次核对实际归档指标。完整数据和交互口径见 `markdown/FRONTEND_IMPLEMENTATION_SPEC.md`「筛选案例快照」。

## 共享电力线导入

整目录发布场景时，在场景写锁内从当前目录保留已确认的线路排除记录。场景重建期间刚确认的修改也随场景保留。区段位置以共享数据集原折线为基准，重新构建场景网格后按原数据集版本判断其有效性。

`GET /api/v1/power-line-datasets` 列出活动版本。`POST /api/v1/power-line-datasets/preview` 接收文件、数据集名称或编号、当前场景及检索距离，`POST /api/v1/power-line-datasets/confirm` 按预览令牌发布。`GET /api/v1/scenes/{scene_id}/power-lines` 返回场景当前自动采用的来源、命中统计和 GeoJSON。预览仅生成候选版本，确认时核对预览所依据的活动版本。六项电力线接口的响应模型定义在 `backend/app/api/power_line_responses.py`。前端使用 OpenAPI 生成的类型。确认导入、线路排除、任务提交及另存遇到来源冲突时返回 HTTP 409，详情含 `code=power_line_source_changed` 与可显示消息。API 和 Worker 从同一个持久化场景根目录读写。新选线和线路重评以服务端受理时的目录为准，即使提交来自旧案例，也在入队时固定当前适用版本。Worker 从该版提取到任务快照。普通另存按当前数据重新判断评价上下文，历史结果与筛选快照保留原版。数据契约见 `markdown/DATA_MODULE_SUMMARY.md`。

`POST /api/v1/scenes/{scene_id}/power-line-exclusions/preview` 预览整条或同一源分段上的两个点击位置之间的折线，`POST .../power-line-exclusions` 确认。写入时检查当前来源版本、网格和场景排除记录的修订值。只读场景不接受写入。每个场景独立保存数据集版本、源记录以及原折线上的区间；地图与计算共用裁切结果。排除整条后仍选用原先适用的最新来源，避免回退到重叠的旧数据集。任务把适用的排除规则连同来源版本一起冻结。重新发布其他版本后旧规则失效，地图提示失效数量。

### 场景楼群避让

`GET /api/v1/scenes/{scene_id}/building-clusters` 读取当前已确认区域与生成参数，`POST .../preview` 生成或读取该场景候选，`PUT .../selection` 按预览版本、上次生效版本与候选编号原子发布选择。过期预览或其他窗口已提交新选择时返回冲突。任务入队、普通另存均在场景锁内解析生效区域，与手绘约束分开记录。场景区域接口 `GET/PATCH /api/v1/scenes/{scene_id}/regions?catalog=true` 返回同一场景锁内的区域清单和楼群复核版本。已确认的每片楼群以一个 `building_cluster` 区域出现，保留外环和孔洞。擦除指定楼群时校验复核版本；对已有 API 客户端的恢复请求，服务端核验原删除操作。两条避让规则随同一条记录原子更新。显式重新发布选择或底图版本变化后，过期的撤销请求返回冲突。已有场景直接读取原选择文件。

## 线路收藏接入

带卡口的来源案例在重评、升级另存和工作区保存时固定卡口配置及两塔顺序。后端同时核对来源配置与每条提交几何，拒绝漏传、替换或移除卡口，也禁止给原本无卡口的来源追加豁免。收藏工程参数保留有序的 `checkpoint.entry` 和 `checkpoint.exit` 经纬度。无卡口的历史快照继续省略此字段。筛选案例使用快照内的任务，早期仅含候选编号或坐标网格的快照沿用来源配置。坐标网格可附带 `frame_id`，还原投影只取坐标系、仿射变换和宽高。

选线提交、固定线路重评和普通另存在同一场景锁内读取手绘禁区、已勾选为既有线路的收藏、已确认楼群及当前共享电力线。收藏记录的 `as_existing_line` 默认为否，`PATCH /api/v1/scenes/{scene_id}/route-favorites/{favorite_id}` 在场景写锁内修改它，只读场景拒绝。重评同时记录每条线路应排除的自身收藏编号，只对已勾选的收藏生效。任务回放和离线验证沿用已记录的来源，包括明确记录的空来源。缺少来源字段的旧配置才在运行时补齐。收藏线路的几何和来源绑定在入队时冻结。写入重评报告前先在收藏数据库登记待同步记录，案例发布后按同一编辑标识和原收藏绑定更新几何与报告，在同一 SQLite 事务清除记录。进程中断后，读取场景收藏或修改、删除来源案例时核对发布状态，恢复已经发布的编辑。接口、字段、作用域及生命周期以 `markdown/FRONTEND_IMPLEMENTATION_SPEC.md`「收藏线路」为准。

## 人工调整记录

`/api/v1/adjustments` 提供记录写入、查询和匹配评价补录。独立记录表使用既有用户状态 SQLite 文件。记录绑定场景、网格、方案类型、工作区来源和候选身份，保存理由、起止几何、评价条件、可用指标及最终差异。客户端操作编号保证重试幂等。筛选案例按保存时的记录内容独立归档；派生案例延续已冻结的历史，后续记录绑定新的案例。交互见 `markdown/FRONTEND_IMPLEMENTATION_SPEC.md`「方案调整记录」。

### 选线任务的电压与工程参数

新选线面板优先沿用该场景已保存的电压等级，没有保存记录时默认为 110 kV，用户可改选 220 kV。每个场景独立保存两档电压各自的五种塔价、高层楼群退距、既有线路并行退距、上次选择的电压等级，以及上次选择的覆冰重现期。面板优先沿用该场景已保存的有效重现期，没有有效保存值时默认为 30 年。保存本场景工程参数或成功提交选线后，同步保存当前电压和重现期。加载历史案例只恢复该案例的工程参数，不改写场景已保存的电压等级。创建任务时冻结电压、两项退距、塔价、分区图版本、重现期和各区完整分档表。旧任务按原始配置读取。使用新版规则重评旧案时，沿用所提交的杆塔坐标并生成一份独立案例，原案例及关联收藏可继续回看。

逐塔覆冰成本系数表随选线任务冻结。移塔、改塔型和普通另存读取该案例的计价表。缺少系数表的旧版电压任务沿用原有冰厚提示和塔型单价。收藏和人工调整记录保留作出评价时的计价条件，报告仅在计价表、几何和场景等评价条件一致时复用。

「设置 → 默认参数」中的覆冰计价表由本部署全部场景共用，110 kV 和 220 kV 独立保存。每个单元格可输入倍数或以系统默认塔价为基准的万元/基。后台只保存未经显示取整的系数。场景自己的基础塔价仍参与实际计价。新选线及明确按当前默认参数另存重评时取对应电压整张表写入任务快照，普通重评沿用原表。缺少该表的历史电压任务继续单独报告冰厚。
