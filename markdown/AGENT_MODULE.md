# Agent 模块

Agent 是决策地图上的只读助手。它能查看当前编辑、场景、历史实验和插件，并提议一组编辑操作。操作在用户点确认之前不写入 `SiteEdit`，也不提交搜索。

助手默认使用简体中文回答，结论、解释、分析、建议、提案理由、确认信息、错误和反馈都以中文为主。用户用英文提问时仍默认用中文，只有明确要求英文、翻译或指定输出语言时才切换。代码、API 字段、文件路径、单位、专有名词等必要技术标识可以保留英文，但不能因此输出整段纯英文；面向用户的目标名要把内部英文字段映射为中文。该规则只约束自然语言，不改变工具调用和结构化输出。

坐标沿用地图口径：1 m 局部坐标，原点在选址范围左上角，x 向东，y 向南。`theta` 用弧度，0 表示建筑宽边沿局部网格 x 轴。新场景使用 WGS84 UTM 网格；界面真北方位角包含网格收敛角，不能直接用 `theta + 90°` 代替。

## 目录和依赖

```text
agent/                              不依赖 FastAPI
  config.py                         AgentConfig.from_env()
  workspace.py                      WorkspaceSnapshot、EditOp、Proposal、validate_ops
  tools.py                          工具注册表。只调用 ToolContext 上的函数
  llm.py                            ChatModel 与 OpenAI 兼容实现
  loop.py                           run_turn 和循环护栏
  prompts.py                        系统提示和每种操作的说明卡
  memory.py                         记忆条目、记忆文件读写、MemoryOp 校验与执行
  settings.py                       助手设置、.env 中的模型 API 配置与记忆开关锁
  analysis.py                       用快照里的目标值给方案排名，定出本次比较的目标
  preference/                       选择记录、SLFN 效用和推荐，见「偏好推荐」
memory/MEMORY.md                    本机记忆文件，不入 git
memory/AGENT_SETTINGS.json          长期记忆开关，不入 git
memory/PREFERENCE_CHOICES.jsonl     本机选择记录，不入 git
memory/PREFERENCE_DEFAULTS.json     本机默认重要程度，不入 git
experiments/agent_eval.py           对真实模型跑评测集
experiments/agent_eval_cases.json   评测用例
backend/app/application/agent_gateway.py
                                    把场景、实验目录、插件和 site report 装进 ToolContext
backend/app/api/agent_routes.py     对话、操作 schema、记忆和选择记录的路由
frontend/src/agent/                 快照、reducer、对话面板
```

`agent/` 不保存会话，也不保存编辑。每一轮请求都带上最新的 `WorkspaceSnapshot`。写入地图的唯一入口是前端 `applyOps`。跨会话保留的只有记忆文件和选择记录。记忆的唯一写入口是 `POST /api/v1/agent/memory`，见「记忆」一节；选择记录的唯一写入口是 `POST /api/v1/agent/preferences/choices`，见「偏好推荐」一节。

## 让助手跟上新功能

主地图不再比较需求点距离，农田只提供允许选址和禁止选址。助手不得提出 `costly` 或 `field_cost` 修改；历史案例和旧重评记录的处理唯一口径见 `markdown/FRONTEND_IMPLEMENTATION_SPEC.md` 5.7。

历史结果缺少原始坐标身份时拒绝地图恢复与坐标导出，助手不能猜用当前场景解释旧坐标。数据发布至版本确认完成期间不请求运输报告；待重评或尚未完成评价的方案也不自动报告。重评恢复先还原所属场景和完整输入，冲突时保留任务记录与显式恢复入口；规则见 `markdown/FRONTEND_IMPLEMENTATION_SPEC.md` 5.7。

场景数据导入、替换或删除后，旧方案只进入待重评，不隐式重算。用户点击重新评价旧方案才提交 `site.reevaluate_poses` 后台任务，助手不能代为提交。计算期间同场景数据修改会被拒绝，地图浏览仍可用；待重评目标与可行性不得作为当前结论提供给助手。

选址优化栏的「方案名称」及「优化占地口径」交互以 `markdown/FRONTEND_IMPLEMENTATION_SPEC.md` 为准。助手暂不选择预设或切换口径，应指引用户在该栏操作；仍可用 `set_building` 修改下一次优化的长宽。已有方案的快照仍是当前展示尺寸，确认后不因此重算；新结果成功加载后展示尺寸才换成这次长宽。

匝道与高速地表段共用高速建筑退距，取值来自默认配置或本次显式参数；不允许建筑覆盖该退距带，隧道保持原地表规则。

选址优化栏可勾选「启用最高海拔限制」。默认关闭。开启后整个建筑占地的最高地面高程不得超过所填米数，等于该值仍可建设；关闭时不显示海拔范围、数字和滑块，草稿改为当前场景最高海拔向上取整到 0.1 m，并且不提交该限制。勾选后滑块只覆盖当前场景 DEM 的高程范围，数字输入可以超出该范围，保存和优化都用数字本身；手填和历史导入的精确数值不按 0.1 m 截断。开启后输入为空或非有限数时须先修正，不能另存案例，也不自动评价。助手不能代设，应指引用户在该栏填写。它不改变进站路径，也不是新的优化目标。

选址任务计算完成，不代表找到了可行站址。没有可行方案时，优化按钮下方会一直显示「计算已完成 · 未找到可行站址」，并给出本次候选、可行和 Pareto 数量。助手不能把这种情况说成任务失败，也不能把地图上留下的旧方案说成这次的结果。局部优化没有新站址时，原方案保留。

任务状态 `cancelling` 表示正在等待执行步骤退出，场景仍被占用，不能指导用户立即导入或修改土地。最终 `cancelled` 才表示执行器已退出。助手不直接提供取消操作。

用户可在「文件 → 另存当前实验…」输入名称，把全部未删除方案（包括隐藏方案）保存为独立案例，并从「导入案例」重新打开。刚完成且未改动的自动选址结果会沿用原始评价；方案、尺寸、约束、场景或土地有改动时仍按当前约束重新评价。助手暂不提供另存操作，应指引用户点击该入口；不使用 `run_search` 代替保存。

选址和选线的优化结果自动保存在后端，但只有当前场景下手动另存的案例出现在「导入案例」。列表按案例保存的场景 id 与当前场景 id 精确对应，不显示其他场景或缺少场景归属的案例。每个场景的选址、选线各自只保留最近 2 次已完成的自动结果；正在查看、另存或任务占用的自动结果可以暂时多留。手动案例不自动删除。导入案例列表支持按名称模糊搜索、日期前缀（年-月或年-月-日）搜索及可行数精确搜索。界面没有清理设置，助手也不提示清理过程。选线另存在评价上下文、场景版本和线路几何都未变时复用来源实验已有评价；场景、工程约束或土地版本变化时才重新评价。种群、迭代次数、线程数和计算设备变化不会单独触发重新评价。结束塔位编辑后，后台按当前几何评价该线路。确认或撤销楼群、更换共享电力线或修改工程约束时，已有线路显示待评价。用户可以点击「重新评价旧方案」按当前版本评价。普通另存复用相同场景版本、工程约束和塔位的评价报告，案例保留当时的禁区和电力线快照。有线路时先清空线路才能修改起终点。选线栏「开始选线」旁和顶部「主页 → 清空方案」做同一件事：只清当前候选线路、选中和对比，并解除起终点锁定；起终点、工程参数、手绘禁区和既有线路保留，历史实验不删除。正在选线或没有线路时不可用。助手不能代为清空，也不能绕过该限制或代替用户另存。选线成功加载后，刷新只恢复这次自动实验；该实验已按保留规则删除，或只剩下失效任务 id 时，不提示任务记录已失效，也不清掉已经显示的线路。本页正在运行的选线突然消失时，才提示任务已中断。清空线路同时清掉这次浏览器里的恢复记录。不会自动打开别的实验。

助手只知道三样东西：系统提示（`agent/prompts.py` 的规则、说明卡和 `UNSUPPORTED`）、工具（`agent/tools.py`），以及快照里的字段。软件新增或改动了功能，而这三样没跟着改，助手就会答错、乱拒绝，或者去凑相近的操作。所以每次改动都对照下表；已有的知识就地改，不另加一条重复的规则；没有的才新增。

| 这次改了什么 | 助手侧要同步 |
| --- | --- |
| 用户在界面上多了一种编辑（新按钮、新参数、新用地策略） | 要让助手也能做：加 `EditOp`，同时改四处——`agent/workspace.py` 的模型、`agent/prompts.py` 的说明卡、`frontend/src/agent/edit_ops.ts` 的分支、两边测试里的 op 清单。暂不让助手做：在 `UNSUPPORTED` 加一句事实，说明用户该去哪里点 |
| 原来不支持的事现在支持了 | 从 `UNSUPPORTED` 删掉对应的那句，把评测里对应的拒绝用例改成期望提案 |
| 新的只读数据或分析 | 在 `agent/tools.py` 注册，在网关加取值函数，补本文「工具」表；何时调用、怎么称呼结果写进 `prompts.py` 的通用规则。`loop.py` 和路由不用改 |
| 新增目标、改目标名或改比较口径 | `frontend/src/agent/workspace_snapshot.ts` 的 `OBJECTIVE_FIELDS`、`agent/analysis.py` 的 `RANKED_OBJECTIVES`（`label` 与方案小窗一致）和 `compared_keys`，以及本文「读：WorkspaceSnapshot」 |
| 新插件或换决策算法 | `run_search` 允许的 `plugin_id`、`UNSUPPORTED` 里的算法一句、`prompts.py` 里提到的插件名。仅供 Jobs API 使用的插件必须明确标出助手不支持直接提交 |
| 用户可见的名称或单位改了 | 说明卡和规则里的叫法，`RANKED_OBJECTIVES` 的 `label` |
| 只改了内部实现，用户能做的事和看到的字段没变 | 不用改助手 |

改完再往 `experiments/agent_eval_cases.json` 加至少一条用例：能做的事用 `expect`，要调用工具的用 `expect_tools`，不支持的标 `unsupported`。然后跑一次评测，结果写进 `markdown/EXPERIMENT_LOG.md`。

能自动对上的部分由 `tests/test_agent_sync.py` 检查：工具表与注册表一致，前端目标键与 `RANKED_OBJECTIVES` 一致，评测用例里的工具名都存在。`tests/test_agent.py` 检查说明卡与操作种类一一对应、前后端 op 清单一致。语义上是否跟上了（新按钮有没有对应的操作或不支持说明），测试查不出，由 `.githooks/pre-commit` 在提交时提醒：改了界面、插件、建模或配置，却没碰助手相关文件时，打印本节路径，不拦截提交。启用方法：`git config core.hooksPath .githooks`。

## 读：WorkspaceSnapshot

前端 `toSnapshot` 把当前 `SiteEdit` 收成下面的 JSON。未完成的笔迹留在 `draft`，不进入快照。

```text
scene_name
site            { width_m, height_m }
building        { width_m, height_m }
policies        { mountain_policy, field_policy, field_cost }
origin          { x, y } 或 null
regions[]       { id, kind, ring }。kind 为 exclusion 或 feasible
poses[]         { id, x, y, theta, objectives?, feasible?, derived_from? }
selected_pose_id
experiment_id   当前导入的实验目录；没有则为 null
layers          当前 GIS 显示状态和资源可用性，见下文
```

`objectives` 只转写方案上已经有的数字，键为 `dem_soft`、`road_distance`、`demand_distance`、`road_haul_m`、`offroad_haul_m`、`haul_rise_m`。没有的键不补。方案被挪动，或建筑尺寸、策略、原点、退距变化后、重算结果回来之前，这个方案没有 `objectives` 和 `feasible`。土地类型图斑先记在前端草稿里，含普通覆盖图斑和「去除类别」条件性纠正。去除类别可选农田、建筑、道路或水体，只改圈内当前属于该类的像元。未保存时，保存和放弃在左侧工作栏底部，切到橡皮擦或平移后仍然保留。点「保存土地类型修改」只提交场景，不开始评价或优化。退出编辑工具也不提交。编辑时地图自动显示当前目标类别，GIS 勾选与地图一致。用户取消勾选后该类别立即隐藏，直到切换目标、切换设置或清除、或退出编辑。助手改图层显隐只写手动开关，不能把自动显示写成用户勾选，也不能因此重新打开用户关掉的当前类别。用户点击「重新评价旧方案」或「开始优化」时，如有未保存草稿，会先提交一次，成功并确认新场景版本后再计算。未保存草稿期间不会自动重算。保存后若场景版本变化，方案进入待重评，仍不自动重算，快照同样不带这些数字。只新增、删除或改回禁区、可行域时，界面标「待重评」，快照不带旧数字，不能当成当前约束下的结果。从「导入案例」打开历史结果时则直接保留保存的目标值和可行性，不因此待重评；这些是案例保存值，不证明后来修改过的场景仍然可行。导入后移动或旋转该方案仍会自动重算。`feasible` 来自方案表的 `is_feasible`。`derived_from` 是局部优化时原方案的 id，优化器原本给出的方案没有这一项。

`layers` 的结构为：

```text
panel_open
scene_ready
dem             { visible, opacity, available }
landuse         { field, building, road, water }，每项为 { visible, available }
osm_roads       { visible, available }
admin_boundaries { visible, available }
regions         { exclusion, feasible }
```

这里的状态只描述前端显示。`available` 表示当前已准备场景里是否有相应数据资源；旧客户端没传 `layers` 时后端使用“场景未准备、数据图层不可用、禁区和可行域显示”的兼容默认值。永久基本农田图层在首次进入和切换场景时默认关闭；用户打开后，普通刷新不会再关掉。隐藏只影响地图，不取消永农禁建。

用户可在顶部场景列表搜索、切换和重命名场景。重命名只改显示名，不改场景 id。当前场景无论是否已就绪，都可以在「主页」点击「数据有效性检查」重新构建；按经纬度新建场景只在顶部「+ 新建场景」。弹窗里的「定位」只在地图上预览 UTM 正方形，不提交构建。助手能从快照和 `list_scenes` 看见当前场景及 ready 状态，但不能替用户切换、重命名或提交构建任务。

「道路网络」可以来自 OSM 或外部试验导入。快照键 `osm_roads` 仍表示当前道路网络的显隐和可用性，不含供应来源；助手不能从这个键断言当前一定是 OSM。用户可在「文件 → 导入数据」单独或同时上传永农和道路，也可显式改回 OSM。CLI 仍可运行 `experiments/import_road_shapefile.py`。助手不新增导入 EditOp，不能通过 `run_search` 变相切换来源。接入、运输和高速退距以 `markdown/MODELING_MODULE_SUMMARY.md` 为准。

用户可在同一窗口的「CAD 可行域」区点击「导入 CAD」，按钮下说明为「根据CAD图层自动生成可行域」。该区与下方「地理数据导入」分开，CAD 报错留在本区。同名且内容相同不重复保存；同名但内容不同须确认替换哪一个附件。每个附件可单独删除，不删除已经加入的可行域。当前 CAD 土地类型来源不能直接替换或删除。DWG/DXF 的唯一几何图层闭合区域经源 CRS 转换、预览确认后追加到当前可行域，保留已有范围并取并集，可按手绘范围继续编辑和删除，不修改用地分类；旧方案待重评。多个几何图层或无效、不闭合边界明确报错。助手没有附件读取、上传或导入应用工具，不能宣称已分析图纸或用 `run_search` 代替；接口见 `markdown/V0_ARCHITECTURE.md`「CAD 场景附件」，数据口径见 `markdown/DATA_MODULE_SUMMARY.md`「CAD 用地图层导入」。

CAD 转换提示用中文说明影响和下一步，完整诊断留在后端日志；出现兼容提示时不能宣称边界已经完整，仍应核对预览。具体提示口径见上述数据文档。

「行政边界」是区县和乡镇/街道两级界线与名称标注，来自 OSM 社区数据，非官方勘界成果，仅供空间参考；助手回答行政区划问题时必须保留这层限定。永嘉等场景乡镇级边界缺失是数据缺漏，不是图层故障。助手可用 `set_layer_visibility` 的 `admin_boundaries` 控制显隐，默认开启。只有数据已加载且当前范围有要素时 `available` 才为真；请求失败或没有要素时不能提案启用。网页没有行政边界上传或补全入口，不能建议通过「文件 → 导入数据」导入这一层。

变电站尺寸口径：
- width_m 对应用户界面的“长度”，默认值是 `config/default_config.json` 的 `modeling.rect_w_m`。
- height_m 对应用户界面的“宽度”，默认值是 `modeling.rect_h_m`。
- 该命名为内部兼容字段，不因 UI 术语变化而修改数据结构。
- Agent 必须按照上述映射理解用户的长宽指令，不能直接将 width_m 翻译为“宽度”。

## 写：EditOp

`Proposal` 是 `{ rationale, ops, memory }`。`rationale` 必须是非空中文理由，即使只切换一个图层也不能漏填，不能用普通对话说明代替这个工具参数。`ops` 是地图编辑，`memory` 是记忆改动（见「记忆」一节），两者至少一个非空。`ops` 里的每一项都带 `kind`：

| kind | 字段 | 确认后 |
| --- | --- | --- |
| `set_building` | `width_m`, `height_m` | 改下一次优化的建筑长宽。两者都必须大于 0。已有方案保持当前展示尺寸，不因此重算 |
| `set_policies` | `mountain_policy?`, `field_policy?` | 至少改一项。农田只接受 `allowed` 或 `blocked`；协议仍保留 `field_cost`，但主地图拒绝成本策略和代价系数修改 |
| `set_origin` | `x`, `y` | 替换进货原点。点必须在当前场景网格内，当前有方案或优化任务活动时拒绝 |
| `clear_origin` | 无 | 去掉进货原点。当前有方案或优化任务活动时拒绝 |
| `clear_poses` | 无 | 清空当前地图上的全部方案，保留历史实验、GIS 数据和用户约束。必须是提案中唯一的地图操作，当前没有方案时无效 |
| `add_region` | `region_kind`, `ring` | 追加禁区或可行域。`ring` 至少三个 `{x, y}`，都在范围内。四角矩形的转换规则见 `markdown/FRONTEND_IMPLEMENTATION_SPEC.md`「助手矩形范围转换」；不规则多边形保持原顶点 |
| `remove_region` | `region_id` | 按 id 删除已有范围 |
| `update_pose` | `pose_id`, `x?`, `y?`, `theta?` | 修改已有方案。至少改一项，中心仍在范围内。确认后按搜索口径重算该方案（见下文「调整方案」） |
| `select_pose` | `pose_id` | 切换当前方案 |
| `run_search` | `plugin_id` | 只接受 `site.guided_search`。先应用同一提案里的其他操作，再用得到的 `searchConfig()` 提交任务 |
| `refine_pose` | `pose_id`, `half_width_m`（30 到 400，默认 150） | 在方案周围、边与正北研究域平行的方框里局部优化，新方案加到地图上，原方案保留。一个提案最多一个，不能和 `run_search` 同时出现 |
| `set_layer_visibility` | `layer`, `visible` | 设置 GIS 图层显隐。layer 取 `dem`、`field`、`building`、`road`、`water`、`osm_roads`、`exclusion`、`feasible` |
| `set_dem_opacity` | `opacity` | 设置 DEM 渲染透明度，范围 0 到 1，含两端 |
| `set_layer_panel_open` | `open` | 打开或关闭右侧 GIS 图层控制面板，不改变任何图层显隐状态 |

`validate_ops` 按顺序检查。id 不存在、坐标出界、ring 太短或数值不合法时直接 `ValueError`。快照已有方案时，`set_origin`、`clear_origin` 直接拒绝，避免模型绕过方案绑定；优化任务活动状态不在快照里，由前端展示提案、确认前和实际应用时再次校验。启用 DEM、土地利用或 OSM 道路，以及设置 DEM 透明度时，场景必须准备完成且相应资源可用；隐藏数据图层和切换禁区、可行域显示不依赖资源。`half_width_m` 的界限同时写在 `agent/workspace.py` 的 `RefinePose` 和前端 `REFINE_HALF_WIDTH_M`，`tests/test_agent.py` 检查两边一致。

图层操作只影响显示：隐藏禁区不删除几何，隐藏农田不改建设策略，显示 DEM 不增加优化目标，透明度不修改 DEM 数据。`road` 是土地利用道路区域，`osm_roads` 是当前道路网络。`set_layer_panel_open` 只改 `layers.panel_open`；关闭面板不等于隐藏图层，“隐藏所有图层”也不能用关闭面板代替。

### 调整方案

用户只说「调整」「优化」「再优化」「重新优化」某个方案时，模型用 `refine_pose`，不自己挑坐标，也不用 `run_search`；给了具体位移或朝向时才用 `update_pose`。`run_search` 会替换地图上的全部方案，只用于没指向某个方案的整体重跑。整次优化或局部优化给出方案、失败或取消时，打开着的页面会提醒一次；助手不能代发这条提醒。口径见 `markdown/FRONTEND_IMPLEMENTATION_SPEC.md`「局部优化」后的结束提醒。助手看不到卫星影像，不能据此设目标奖励，这一条写在 `UNSUPPORTED` 里。

用户可在「编辑 → 进货原点」窗口输入经纬度并点击「确定坐标」，也可在地图点选；已有方案或优化任务活动时仍不能改原点。助手的 set_origin 仍使用局部米坐标，不能代填原点窗口。用户也可选中方案后通过「编辑 → 调整方案」窗口或方案详情填写经纬度并点击「确定坐标」；调整窗口可通过标题栏移动，地图拖动也可用。合法坐标应用后调整窗口关闭，并显示方案详情及评价状态；在详情里修改后详情保持打开。越界时保留原位置并显示原因。助手的 `update_pose` 仍使用局部米坐标，不能代填或代点这些输入框。

`site.partitioned_guided_search` 是供用户通过 Jobs API 显式提交的后台批量插件，不属于 Agent 的 `run_search` 操作。Agent 不代用户提交分区任务；`run_search` 仍只允许 `site.guided_search`。

`refine_pose` 确认后，前端用当前编辑的 `searchConfig()` 提交一次 `site.guided_search`，实验名为 `refine-<时间>`，只把 `feasible_zones` 换成方案中心周围、裁到选址范围内的方框，禁区和策略不变。挑选规则和并入方式见 `markdown/FRONTEND_IMPLEMENTATION_SPEC.md`「局部优化」。

`update_pose` 确认、拖动结束，或提案改了策略、原点（且不含 `run_search`）时，受影响方案先显示「重算中」，再由 `POST /api/v1/scenes/{id}/pose-objectives` 按方案表同一口径重算目标和可行性。所以调整后的方案和优化器给的方案放在同一个快照里，排名、分析和推荐都直接可用。提案只改禁区或可行域时不走这条自动重算：方案留在地图上，目标标为「待重评」，用户自己点「重新评价旧方案」或直接「开始优化」。助手不能代点重新评价，待重评的旧目标和旧排名不能当成当前结果。可行性硬评价包含土地约束、遥感道路与普通道路中心线并集按 `road_setback_m` 扩展的建筑退距、高速地表段独立退距，以及类别 5 水体按 `water_setback_m` 扩展的建筑退距。两项退距都不改变进站路径。本次请求若带有 `max_elevation_m`，建筑占地内最高地面高程也不得超过该值；未带则不限制。海拔限制同样不改变进站路径。遥感道路类别 3 禁止建站，进站道路可以穿过这些格子。助手不能修改这两项退距。`run_turn` 把这个错误交回模型重试一次；再失败就返回不带提案的说明。

用户要求清空当前全部方案或地图上的全部候选站址时，模型只提出一个 `clear_poses`，不使用 `run_search`、`clear_origin` 或多条逐项删除操作。助手不支持指定删除某一个方案，用户可在详情卡两步确认「删除方案」，或用「编辑 → 橡皮擦」点击地图上的方案删除，不能扩大解释为清空全部方案。两个入口共用删除流程，保留未删除的隐藏方案和历史实验。确认卡中的数量由前端对提案快照里的 `poses` 计数，模型不填写数量。确认前不改地图；确认后 `MapWorkspace` 调用与顶部和工作栏按钮相同的 `clearDisplayedSolutions()`，并直接结束本次应用，不触发目标重算或搜索。优化任务正在启动、排队或运行时，确认会明确报错且不清空。

清空后，`SiteEdit.poses` 和 `selected_pose_id` 为空，同时清理方案卡、连接线、对比、推荐、报告、运输路径、预览和编辑临时状态；工作区的场景、图层、禁区、可行域、土地修正、进货原点、建筑尺寸、策略参数、助手对话和长期记忆保留。方案导入、任务结果、局部优化和报告响应受方案代次号保护。目标重算以当前位姿、约束和土地修订/道路/永农版本的评价 key 核对，过期响应不得回填。位姿或其他非禁区/可行域输入变化才自动发起最新请求；只改禁区或可行域时标为待重评，不自动请求。快照包含 `poses`，所以清空后依赖旧方案的待确认提案会按 `snapshotStamp` 自动过期。

工作栏「清除」和地图橡皮擦是前端对同一 `SiteEdit.clearOrigin()` 的直接入口，不增加新的 `EditOp`。助手仍使用现有 `set_origin`、`clear_origin` 及确认流程。优化任务正在提交、排队或运行，或工作区已有生成/导入方案时，原点新增、替换、清除和撤销恢复全部拒绝；Agent 提案在写入记忆或应用任何地图操作前先整体验证，含违规原点操作的混合提案不会部分执行。清空当前方案解除结果锁定，但保留原点和历史实验。确认 `set_origin` 后，前端会使用户此前删除原点留下的单步撤销快照失效，避免后续 `Ctrl+Z` 覆盖助手刚设置的新原点。

`GET /api/v1/agent/ops` 返回这组操作的 JSON Schema，给后续客户端对照。前端 reducer 不靠这份 schema 执行。

## 工具

| 工具 | 作用 |
| --- | --- |
| `get_workspace` | 返回本轮快照 |
| `list_scenes` | 复用 `experiments.scene_store.list_scenes` |
| `list_experiments` | 复用实验目录的已完成记录 |
| `get_experiment` | 读取一个实验的摘要和产物清单 |
| `list_plugins` | 复用插件 `describe()` |
| `evaluate_pose` | 复用 `build_site_report`。返回数字，不返回进站路径折线 |
| `analyze_pose` | 分析一个已有方案，见「方案附件与分析」 |
| `propose_changes` | 唯一会结束本轮的工具。只校验并携带提案，不改数据 |
| `recommend_poses` | 按以往的选择给当前方案排序，见「偏好推荐」 |

## 偏好推荐

推荐有两个来源，都只由用户在界面上写入，助手只读：

- 默认重要程度：助手「偏好」页给每个目标设 0 到 5，0 表示不看。第一次使用、还没有选择记录时，推荐就按它排序；有记录后，它是学习的起点。
- 选择记录：用户在方案小窗点「记为我的选择」，就记下一次选择——选中的方案，加上当时地图上所有带目标值的方案作为候选。用户在对话里说「就选它」时，助手请用户去点按钮。

两者都不分场景，所有场景共用一份，因为学的是同一位决策者的取舍。

```text
agent/preference/
  store.py       ChoiceInput、PreferenceChoice、PreferenceDefaults，两个文件的读写
  slfn.py        SlfnUtility：从选择对学效用
  recommend.py   PreferenceConfig、recommend_poses
```

一条记录是一行 JSON：

```text
scene_name      记下时的场景
experiment_id   记下时导入的实验目录，没有则为 null
chosen_id       选中的方案 id，必须在 candidates 里
candidates[]    { id, objectives }，至少两个，id 不重复。objectives 与快照同键
recorded_at     服务端写入的 ISO 8601 时间
```

选择记录文件由 `AGENT_PREFERENCE_HISTORY_PATH` 指定，默认 `memory/PREFERENCE_CHOICES.jsonl`。默认重要程度文件由 `AGENT_PREFERENCE_DEFAULTS_PATH` 指定，默认 `memory/PREFERENCE_DEFAULTS.json`，内容为 `{"weights": {目标键: 0 到 5}}`；键只能是 `RANKED_OBJECTIVES` 里的，没写的键按 1 算。`GET /api/v1/agent/preferences` 返回 `{ defaults, choice_count }`，`defaults` 没设过时为 null；`PUT /api/v1/agent/preferences/defaults` 收 `{ weights }`，校验后整份覆盖，返回同样的结构。`POST /api/v1/agent/preferences/choices` 收 `ChoiceInput`（上表去掉 `recorded_at`），校验后追加一行，返回 `{ count }`。任一文件损坏时返回 422 `preference_file_invalid`，并指出原因，不写入。没有删除接口；要删记录时手动编辑这个文件。

`recommend_poses` 工具的口径：

1. 比较的目标由 `agent.analysis.compared_keys` 给出：顺序为 `dem_soft`、`demand_distance`、`road_haul_m`、`offroad_haul_m`、`haul_rise_m`，没有进货原点时去掉 `road_haul_m`。参加比较的方案由 `agent.analysis.ranking_candidates` 决定：要有目标值，且 `feasible` 不是 false。没标可行性的方案仍参加，避免旧快照被整批丢掉。`feasible` 为 false 的不参加：进站走不通时长度和高差记成 0，而目标全部最小化，这些 0 会压过真实方案。只保留每个参加比较的方案都有的键，所以需求点距离没打开时，快照里没有这个键，也就不比较。全部最小化。这样的方案少于两个时报错。`analyze_pose` 用同一组方案算名次；被点名的方案本身不可行时直接报错，不给名次。
2. 某条记录只有在每个候选都带齐这些目标时才用上，否则跳过，并计入 `choices_skipped`。目标比本次多的记录照样能用，多出的键不看。
3. 归一化：把本次方案和用上的记录里的候选拼在一起，每个目标取最小值和极差，线性缩放到 [0, 1]，极差下限 1e-9。训练和打分用同一套缩放。
4. 效用：分数越低越好，由线性项、平方项、两两交叉项和随机 ReLU 项（单隐层网络，SLFN）组成。每次选择拆成「选中的胜过同一组里其他每个」这样的成对比较，用 logistic 损失加 L2 正则，配合 L-BFGS-B 求解。线性权重从先验 `prior` 出发，正则把它拉回先验。`prior` 是默认重要程度在本次比较的目标上的取值，再缩放到和为 1；没设默认值时为等权；全为 0 时报错。只有一次选择时，平方项的惩罚放大 16 倍。没有可用的记录时不训练，分数就是先验加权和，此时设过默认值则 `basis` 为 `defaults`，否则为 `equal_weights`；用上了记录则为 `past_choices`。
5. 多样性：按分数从低到高挑，跳过与已挑方案在归一化空间里欧氏距离小于 `min_distance` 的；不够 `top_k` 个时，再按分数补齐。

参数在 `PreferenceConfig` 和 `SlfnConfig` 里，默认值如下：

| 参数 | 默认 | 含义 |
| --- | --- | --- |
| `top_k` | 5 | 推荐个数，工具参数可覆盖，1 到 10 |
| `min_distance` | 0.08 | 多样性门槛，归一化空间的欧氏距离 |
| `n_hidden` | 16 | 随机 ReLU 特征数 |
| `lambda_delta` | 0.5 | 线性权重偏离先验的惩罚 |
| `lambda_quad` | 0.1 | 平方项和 ReLU 项的惩罚；交叉项不罚 |
| `single_choice_quad_multiplier` | 16 | 只有一次选择时平方项惩罚的倍数 |
| `delta_cap` | 2.0 | 线性权重相对先验的增量上界 |
| `max_iter` | 200 | L-BFGS-B 迭代上限 |
| `seed` | 42 | 随机 ReLU 特征的种子 |

工具返回 `basis`、`choices_used`、`choices_skipped`、`weights[]`（`{key, label, prior, weight}`：`prior` 是起点；`weight` 是学完后整个效用在当前方案上对各目标的平均斜率（数值求导，截掉负值后归一化），平方项和 ReLU 项也算在内，因为一两次选择学到的主要在这些项里。两者对比，说明选择记录改变了什么），以及 `recommendations[]`（`{rank, pose_id, index, score, objectives, strengths}`）。`index` 从 1 开始，与界面上的「方案 N」一致；`objectives` 以方案小窗上的中文目标名为键；`strengths` 是该方案在地图上排进前 25% 的目标名，按 `weight` 从大到小排，作为第 1 名的推荐理由；`better_than_first` 与 `worse_than_first` 以中文目标名为键，给出该方案比第 1 名好多少、差多少（正数，最多三位小数），作为其余名次的推荐理由。

回答里不写 `prior`、`weight`、`score` 的数字。`weight` 是整张图上的平均斜率，学过选择以后效用是非线性的，单个方案的名次可能和它对不上，直接给用户看反而读不懂。用户追问为什么这样排时，才用 `weights` 说哪些目标更受看重，并说明这是平均影响。

一轮对话里调用过 `recommend_poses` 时，回复 `AgentReply.recommended` 带上最后一次调用的 `pose_id`，按名次排列；没调用时为空。前端据此按名次给这些方案上色，见 `markdown/FRONTEND_IMPLEMENTATION_SPEC.md` 7.5「AI 助手」。上色只改显示，不改编辑，不需要确认。后端每轮在日志里记一行 `agent turn tools=[…] recommended=[…] proposal=…`，只有工具名、成败和 id，不记对话内容，用来排查「助手说了但地图没变」。

决策搜索的目标顺序以 `markdown/GUIDED_SEARCH.md` 为准，全部最小化。默认是 `dem_soft`、`offroad_haul_m`、`haul_rise_m`；有进货原点才比较 `road_haul_m`；主地图新任务不比较 `demand_distance`，历史快照中已有的该目标只按原快照解释。进站路径由多源 Dijkstra 按逐步水平距离和高程惩罚选出，报告的进站长度与累计高差仍是分开的目标。进站固定八连通，助手不能切换；路径口径见 `markdown/MODELING_MODULE_SUMMARY.md` 和 `markdown/GUIDED_SEARCH.md`。`road_distance` 写入方案表，不参加支配比较。快照里没有的目标键不要当成正在比较的目标。

回答方案数据时只使用当前快照和本轮工具结果。快照的 `objectives`、分析工具的 `ranks`、推荐工具的 `recommendations[].objectives` 与方案小窗的目标口径一致；`site_report` 和 `footprint` 属于详细报告，不得拿名称相近的报告指标替换优化目标。若需要同时说明两者，必须标清口径。面向用户的数值四舍五入到最多三位小数并去掉末尾零，不主动降成一位小数；目标名和单位跟方案小窗一致。推荐的 `rank` 只表示综合名次，`index` 才是方案编号。优势、短板和差距必须由工具返回的数值或名次支持；全部目标越小越好，综合第一不等于每项目标第一。

## 说明卡

光有 JSON Schema，模型知道字段名，却不一定知道一句话该落到哪个操作、数值怎么算。`agent/prompts.py` 给每个 `EditOp` 写一张说明卡：什么时候用、数值从快照里怎么算、一个例子。系统提示由通用规则加全部说明卡拼成。测试保证说明卡和操作种类一一对应。

通用规则里写死这几条：

- 相对说法（往东挪 50 米、转 90 度、加宽 3 米）从快照当前值算出绝对值，直接提案。`evaluate_pose` 只在用户要数字时调用，不是提案前的必经步骤。
- 能改的只有说明卡里的操作。其余改动都算「目前不支持」：回复里必须写出「目前不支持」这几个字，原因和替代做法由模型用自己的话说。不许调用工具去试，不许用相近的操作凑，也不许拿默认参数的 `run_search` 顶替。
- 一句话里既有能做的又有不支持的，能做的部分照常提案，并在 `rationale` 里写明哪部分目前不支持。

`prompts.py` 的 `UNSUPPORTED` 列出已知不支持的事，每条写一句事实，拼进系统提示。它只是例子，帮模型把口径说准；不在清单里、但说明卡做不到的请求，同样按上面的规则处理，由模型自己判断。当前清单：算法参数（种群、代数、初始化方式、演化后端、`sigma0`、种子、设备、目标权重）、水体/建筑/道路这三类用地、目标函数、选址范围和场景重建、换算法、通过 Agent 启动矩形分区并行搜索、由助手新增方案、删除单个指定方案或设置单个方案尺寸、历史结果导入和删除、由助手代为导出文件、代记选择、代设偏好、站址收藏、软件更新、界面主题、方案多样性显示档位、点选同类用地、最高允许海拔。用户可在「编辑 → 添加方案」点地图新增，在详情卡两步确认「删除方案」，或用「编辑 → 橡皮擦」点击方案删除。清空地图上当前显示的全部方案由 `clear_poses` 支持，但不会删除历史实验。用户可在决策地图「文件」里选择「导出 CSV」，导出当前工作区全部候选及筛选状态，位置为 CGCS2000（EPSG:4490）经纬度。选线导出的 CSV 线路点都用该结果自己的坐标网格换成同样的六位小数经纬度。后端 routes.json 和正式案例仍是局部米坐标。结束塔位编辑后只重新评价改过的线路；工程约束变化后由用户点击「重新评价旧方案」，助手不能代为提交。待评价线路不能另存。场景已准备时还可以选择「导出 PNG」，选址从保留项再选 Pareto 层级及排名，选线绘制全部走廊保留项并使用走廊色；GIS 图层和范围可配置，不改变当前地图。某一项有了对应 `EditOp` 后，从清单里删掉。软件更新只能在决策地图「设置」输入 `UPDATE_PASSWORD`，助手不能代做。

决策搜索的默认种群、初始化方式等取值只在 `config/default_config.json`；`agent/prompts.py` 从这份 JSON 生成「当前默认种群」一句，改 JSON 后助手说明随之更新，不手改数字。`gaussian`、`uniform`、`taguchi` 的显式配置及对照实验入口见 `markdown/GUIDED_SEARCH.md`。助手继续使用插件默认参数，不能通过 `run_search` 改种群或切换初始化方式。演化后端默认取 JSON 中的值（当前为 `tensor`），显式配置 `evolution_backend=numpy` 可选原版；无 CUDA 时自动使用 NumPy 演化和 CPU 评价/Adam。后端和设备不属于 Agent 编辑操作，助手不能用 `run_search` 修改。`guide_batch_size`、`evaluation_batch_size` 和报告批次的 JSON 值是自动规划上限；每次 CUDA 搜索按足迹和剩余显存定一次实际批次，CPU 不查显存。助手不能修改这三个批次。两种后端输出同一目标与报告口径，实际后端、设备与批次以实验元数据里的 `batch_plan` 为准。

助手的场景说明同步默认 UTM 场景与历史封存状态：未准备的新场景可由用户点击准备，已封存的旧场景不能重建、导入数据或运行新优化。迁移后移出活动目录的旧场景不再作为预置占位项出现，助手以当前场景列表为准，不承诺恢复归档入口。地图固定真北朝上，用户通过「定位选址区」恢复场景范围；助手不能代改相机。显示和 PNG 方向口径见 `markdown/FRONTEND_IMPLEMENTATION_SPEC.md`「米制网格与地图显示」。坐标、默认输入和迁移口径仅在 `markdown/DATA_MODULE_SUMMARY.md` 维护；助手不增加场景切换、相机或迁移操作。

演化结束后不再追加局部微调，相关实现和配置参数已移除。初始化阶段的梯度引导仍保留；当前搜索流程以 `markdown/GUIDED_SEARCH.md` 为准，助手不能启用后期微调。

正式搜索初始化在当前允许的中心栅格内均匀撒点，避开可行域之外和禁区等硬格；前期梯度引导也保持中心点在该域内。不规则约束域中的田口/高斯请求改用均匀采样，实际方式记录在实验元数据；完整建筑足迹和道路可达性仍需硬约束评价。该内部修正不新增助手操作，助手依旧不能切换初始化参数。

道路 Voronoi 构建新增 CPU/CUDA 自动选择和分块参数，配置与精度口径见 `markdown/DATA_MODULE_SUMMARY.md`。它只改变场景数据处理的执行方式，不新增地图操作、优化目标或 Agent 工具；依照「只改内部实现」规则不新增 `EditOp`。助手仍不能替用户修改数据构建后端或重建场景。

引导搜索的运行消息显示实际 GPU/CPU 演化及评价设备，不写内部算法名称，完成后描述保存在实验元数据。当前地图快照不含实时任务设备，助手不能仅凭机器有显卡或显存占用断言当前任务采用 GPU，也不能修改设备配置；显示口径见 `markdown/FRONTEND_IMPLEMENTATION_SPEC.md` 5.4。本次没有新增编辑操作或只读工具。

选址与选线共用排序、区间、轮次记录及最终保留项显示规则，两类指标和筛选记录独立保存。选线筛选方案先显示纵向走廊卡片；卡片呈现代表编号、总数、保留数、均值指标和组内最大走向偏差，色标与地图线路一致。点击卡片后直接进入该组线路列表，排序、区间及轮次只作用于当前走廊，并按走廊独立保存；详情不重复显示走廊指标卡；回退箭头与标题同行，标题计数可切换显示本范围全部线路或筛后线路；列表不提供塔位密度控件。筛除项在当前组列表置灰，其他组筛选不受影响。走廊总览地图按组色绘制代表线和受控透明度的线路叠加带；单独走廊地图移除叠加带，仅绘制当前组保留线路及塔位。几何编辑后地图、走向偏差和指标同步更新，走廊成员、数量和焦点不变。删除线路只从原走廊移除；筛后保留数为 0 不删除走廊。单成员走廊即使暂时无保留项也保持线路可见，手动编辑后待评价的几何仍在地图可见。结果表内的「只看前十」只控制当前组地图显示；走廊浏览时隐藏「走廊概览/全部保留/全部方案」地图开关。普通另存、筛选版保存和导出范围保持既定规则，不受走廊浏览影响。用户可在详情卡编辑可行或不可行线路的塔位；优化期间禁用，修改后仍需重新评价，不能据此宣称线路已可行。助手不能代为移动或添加塔位。其余排序表头、轮次编辑、详情、对比、编号和案例规则见 `markdown/FRONTEND_IMPLEMENTATION_SPEC.md`。

选线筛选方案的粗走廊仅用于结果展示：按水平走向的双向 90% 点到路径距离选取最多 6 个代表，少量局部绕行和塔位差异不单独拆组，几乎重合的代表最终合并。该分组在优化完成或结果载入时确定，不参与搜索、A5 去重、Pareto 判定或保存范围。同一结果内的塔位编辑、增塔、重新评价和筛选不再重新分组。已保存的成员优先恢复，多出的线路裁到本次候选；无法恢复时才按当前候选分组一次。进入单独走廊后移除蓝色密度宽带，只显示该组保留线路及塔位。助手不能把走廊编号解释为质量等级或优化层级。

## 循环护栏

`run_turn` 里，一个只读工具连续两轮都报错时，本轮后面不再把它交给模型，并在对话里加一条系统说明：直接提案，或说明做不到。`propose_changes` 不受这条限制，它仍按上面的规则只重试一次。

## 方案附件与分析

方案小窗的「问 AI」按钮打开助手，把当前方案附到输入框上，并预填「分析一下这个方案」；助手里没有附件时，输入框上方的「＋ 附上方案 N/M」也能附上当前选中方案。附件只跟着一条用户消息走：`POST /api/v1/agent/chat` 的 `messages[i].pose_id` 可选，发送后输入框上的附件标签清掉，用户气泡上留一个方案小标签。`pose_id` 不在快照的 `poses` 里时返回 422（`attached_pose_unknown`）。`run_turn` 把附件转写成该条用户消息后面的一句「（本句附上方案 3，pose_id 为 pose-3）」。方案 N 是界面序号。

`analyze_pose(pose_id)` 返回：

```text
pose          { id, index, x, y, theta, objectives }   index 从 1 开始
ranks[]       { key, label, value, rank, of, best_value, best_pose_id, best_index }
              label 与前端方案小窗同名；best_index 从 1 开始
strengths[]   名次在前 25% 的目标键
weaknesses[]  名次在后 25% 的目标键
road_distance 该方案的 road_distance，只报值，不排名；没有则为 null
footprint     footprint_terrain 的结果（见 markdown/MODELING_MODULE_SUMMARY.md）
site_report   evaluate_pose 的结果；报 ValueError 时为 { error }
```

排名只用快照里已有的 `objectives`，目标顺序和全部最小化同上；没有进货原点时不排 `road_haul_m`。名次 1 为最好，同值同名次。只有方案自己带有、且至少两个方案都有值的目标才排名。`site_report` 使用快照中的山体/农田策略、农田代价、禁区、可行域和可选进货原点，和当前地图单方案报告使用同一约束口径。它出错（例如中心格不可建）时，排名和 `footprint` 照常返回，模型在回答里说明这一项缺失。

分析规则写在系统提示里：附上方案并要求分析时，先调用 `analyze_pose`；回答按一句结论、占优项、短板及和最好方案的差距、占地用地与地形、进站情况、可以试的改动来组织，数字带单位。方案按界面序号称「方案 N」，不说 id；目标名用 `label`，不写英文字段名。附件方案是本句里「这个方案」「它」所指，改动时 `pose_id` 用附件方案，不用 `selected_pose_id`。改动仍走 `propose_changes`。

## 记忆

记忆让助手跨会话记住决策者的偏好、常用说法和场景备注。设计取自三类做法：Mem0 对照已有条目决定新增、改写还是删除（[arXiv 2504.19413](https://arxiv.org/abs/2504.19413)）；Claude Code 用一份可读的 `MEMORY.md` 整份放进上下文；持久记忆综述指出偏好会逐步放宽确认边界（[arXiv 2606.30306](https://arxiv.org/html/2606.30306)）。所以这里的记忆只由用户确认写入，只作为建议，不改变确认流程。

### 文件

路径由 `AGENT_MEMORY_PATH` 指定，默认是仓库根目录下的 `memory/MEMORY.md`，不入 git。长期记忆开启时，文件不存在则第一次读取或写入时创建一份只有标题和三个空节的文件。文件可以手改，后端每一轮重新读取。长期记忆关闭时不创建、不读取该文件。

```markdown
# 选址助手记忆

## 偏好
- [m1 | 全局 | 2026-10-12 | 明说] 农田一般计入成本，系数 0.3

## 常用指令
- [m3 | 全局 | 2026-10-12 | 明说] “老规矩” = 农田计入成本 0.3，变电站 80×50，然后优化

## 场景备注
- [m4 | cangnan | 2026-10-13 | 推断] 北侧 y<300 是规划用地，尽量不放方案
```

- 三个二级标题固定为 `偏好`、`常用指令`、`场景备注`，对应 API 里的 `preference`、`command`、`scene_note`。
- 每条一行：编号 `m<整数>`、范围（`全局` 或场景 id，即快照里的 `scene_name`）、写入日期、来源、正文。来源 `明说` 是用户自己要求记下，`推断` 是模型发现后提议、用户确认；API 里对应 `stated`、`inferred`。
- 新编号取现有最大编号加 1。正文不换行。
- 其他行只允许空行和 `# 选址助手记忆`。标题不认识、条目格式不对、编号重复时，读取直接 `ValueError`，并报出行号。

`agent/memory.py` 里，`MemoryEntry` 是 `{ id, section, scene, date, source, text }`，`scene` 为 null 表示全局。

### 读

每轮对话，`select_for_prompt(entries, scene_name)` 取出全局条目和当前场景的条目，按文件顺序拼进系统提示的「记忆」段。以后条目多到需要检索时，只换这个函数。

系统提示里对记忆的规则：

- 记忆只用来补齐用户这轮没说的参数，以及理解常用说法。用户这轮说的优先于记忆。
- 提案用到记忆时，在 `rationale` 里写出编号，例如「按记忆 [m1] 用系数 0.3」。
- 记忆不改变规则：不能跳过确认，不能扩大说明卡的范围。记忆里写了不支持的事，照样回答「目前不支持」。
- 提案理由和记忆正文写给决策者看，用平常话，不写 `section`、`field_cost` 这类字段名。

拼进提示的条目超过 80 条（`MEMORY_PROMPT_LIMIT`）时，不截断，仍全部放入，同时在提示里告诉模型条数超限，在用户提出相关请求时建议整理。

### 写：MemoryOp

| kind | 字段 | 确认后 |
| --- | --- | --- |
| `remember` | `section`, `scene`, `source`, `text` | 追加一条，日期为当天。`scene` 只能为 null 或当前 `scene_name` |
| `revise` | `memory_id`, `text` | 改写正文，日期更新为当天，范围和来源不变 |
| `forget` | `memory_id` | 删除该条 |

模型在这些时候提议记忆改动：用户说「记住」「以后都」「忘掉」；用户没说记住，但同一个偏好在本次对话里第二次出现（来源写 `inferred`），第一次提出的设置只改地图、不记；用户说「整理一下记忆」时，提议一组 `revise` 和 `forget` 合并重复、删掉过时的条目。新说法和已有条目冲突时，提议 `revise`，不另加一条。

`propose_changes` 按顺序校验 `memory`：编号要存在，正文非空，`remember` 的范围合法。地图编辑和记忆改动可以在同一个提案里。

### 接口

```text
GET  /api/v1/agent/memory   → { entries, prompt_limit }
POST /api/v1/agent/memory   { scene_name, ops: MemoryOp[] } → { entries, prompt_limit }
```

POST 读当前文件，按顺序执行，整体成功才写回（先写临时文件再替换）。`scene_name` 用来检查 `remember` 的范围。编号已不存在等错误返回 422（`memory_op_invalid`），文件不变。记忆文件格式不对时，两个接口和对话都返回 422（`memory_file_invalid`），并带出行号。确认提案和「记忆」页的删除按钮都走这个接口。

长期记忆开关默认开启，状态写在 `memory/AGENT_SETTINGS.json`。关闭操作在同一把跨线程、跨进程文件锁内先持久化 `memory_enabled=false`，再删除 `MEMORY.md`；只清文字记忆，不清 `PREFERENCE_CHOICES.jsonl` 和 `PREFERENCE_DEFAULTS.json`。关闭后四层同时生效：系统提示不带记忆段和记忆规则，`propose_changes` 的模型 schema 不含 `memory`，记忆接口不读文件且 POST 返回 409 `memory_disabled`，前端中止正在流式返回的旧请求并在确认前再次检查开关。已经在途的后端回复也会在返回前再次检查，关闭后移除混合提案里的记忆改动，纯记忆提案直接丢弃。纯记忆请求固定回复「长期记忆未开启」；同一句还有地图编辑时仍可生成地图提案，但不保存记忆。

设置接口为：

```text
GET /api/v1/agent/settings
  → { memory_enabled, base_url, model, api_key_configured }
PUT /api/v1/agent/settings
  action=update_model | enable_memory | disable_memory_and_clear
```

GET 返回当前生效的 `base_url`、`model`、`api_key_configured`、`config_source`，以及这三个字段能否由界面修改；永不返回 API Key。PUT 的 `update_model` 操作必须携带管理员密码 `password`，复用 `UPDATE_PASSWORD` 校验及失败限流；未配置返回 503，密码错误返回 401，锁定返回 429。鉴权先于配置写入。两个记忆操作不要求管理员密码。`update_model` 只改模型配置，`enable_memory` 和 `disable_memory_and_clear` 只改长期记忆。关闭记忆必须由前端二次确认。记忆开关和锁位于 `AGENT_SETTINGS_DIR`（默认 `memory/`），可用 `AGENT_SETTINGS_PATH` 覆盖。模型 API 只写仓库根目录 `.env`（可用 `AGENT_ENV_FILE` 覆盖）里的 `AGENT_BASE_URL`、`AGENT_MODEL`、`AGENT_API_KEY`，保留其余行、注释和权限；写入使用文件锁和临时文件替换。若仍存在旧的 `memory/AGENT_MODEL_CONFIG.json`，首次读取时把其中未被进程环境锁住的字段迁入 `.env`，核对写入成功后再删除该文件；被锁住的字段留在原文件里。Docker 给 API 挂载 `../memory:/app/memory`，本地 Compose 再把仓库 `.env` 挂进 API，frontend 和 worker 不接触这些文件。

## 评测

```bash
conda run -n torch311 python experiments/agent_eval.py --name <实验名> [--model <模型名>] [--repeats N]
```

`experiments/agent_eval_cases.json` 里有一份基础快照和一组用例。每条用例是 `{id, ask, expect, unsupported?}`：`expect` 为操作列表时，要求提案的操作个数、顺序和种类一致；用例里写了的字段要相等，没写的字段必须为空。数值容差 0.01，`ring` 按点集合比较，不管起点和方向。`expect` 为 `null` 时，要求不出提案。`unsupported` 为真时，回复或提案理由里还要出现「目前不支持」。不支持类用例既有清单里的，也有清单外的，用来检查模型的泛化。

方案附件类用例可写 `attach`（这条用户消息的 `pose_id`）和 `expect_tools`（本轮必须成功调用过的工具名列表）。

记忆类用例另有三个可选字段。`memory` 是预置的条目列表（`MemoryEntry` 的 JSON），没有则为空记忆；`memory_enabled` 默认 true，false 用于检查关闭状态；`snapshot_scene` 覆盖快照的 `scene_name`，用来检查别的场景的条目不生效。`expect_memory` 是记忆改动列表：种类和顺序要一致，写了的 `section`、`scene`、`source`、`memory_id` 要相等，`text_has` 里的每个片段都要出现在正文里。没写 `expect_memory` 时，要求提案不带记忆改动。

脚本复用 `.env` 里的地址和密钥，`--model` 只替换模型名。工具上下文走 `live_tool_context`，和线上对话是同一套工具。输出写到 `outputs/agent_eval/<实验名>/`：

```text
results.tsv         每次调用一行：case_id, repeat, passed, reason, ops, memory, tools, message, seconds
eval_summary.json   模型名、用例文件、总通过数和每条用例的通过次数
```

文件名不用 `run_summary.json`，所以评测不会出现在「导入案例」里。评测要调用外部模型，不放进 pytest。打分函数本身有 pytest。

## 配置

模型配置的初始来源是环境变量：

```text
AGENT_BASE_URL    OpenAI 兼容地址，含 /v1 前缀，例如 https://api.openai.com/v1
AGENT_MODEL       模型名
AGENT_API_KEY     密钥
```

「设置 → AI 助手设置」保存的模型配置写回 `.env` 的上述三项。每一轮新的 `POST /api/v1/agent/chat` 都重新读取这份文件，已经开始的请求继续使用开始时的 `AgentConfig`。设置页显示并保存 `.env` 里的 `AGENT_BASE_URL`。本地 Docker 的对话仍发到本机中继 `http://host.docker.internal:18080/v1`，中继每次转发前重新读取 `.env`，所以保存后的上游地址在下一次请求生效。其它和 `.env` 不一致的进程环境变量仍以进程环境为准，界面标成外部环境变量并拒绝修改。两边一致，或该项只写在 `.env` 时，以文件为准。API Key 不回显；目标 URL 不变时，输入新值即替换，留空保留文件中的原值。更改 URL 必须同时填写新密钥或明确 `clear_api_key=true`，避免将旧密钥发送到新目标；密钥由外部环境锁定时拒绝 URL 变更。管理员密码只用于本次请求，保存后或关闭窗口即清空。缺任何有效项时返回 503，`code` 为 `agent_not_configured`。不猜测地址，也不改用别的模型。进程启动时，若环境变量还没设置，仍会把 `.env` 里其余未设置的变量读进环境，供 `UPDATE_PASSWORD` 等使用；模型三项不靠这次启动注入冒充后续更新。

可选：`AGENT_MAX_TOOL_ROUNDS`（默认 6）、`AGENT_TIMEOUT_S`（默认 60）。不是数字时直接报错。`AGENT_MEMORY_PATH`（默认 `memory/MEMORY.md`）指定记忆文件；记忆和设置接口不需要模型配置。

密钥只留在 `.env` 或确实注入的进程环境里。不回传前端、不写日志、不提交 `.env` 或 `memory/`。API Base URL 必须是 HTTPS；HTTP 只允许 loopback 和既有的 `host.docker.internal`。地址不得包含凭据、查询或 fragment，也不得解析到非 loopback 的私网、链路本地、保留或组播地址。本地 Docker 经中继转发时，上游地址只检查是否为 HTTPS，由宿主机解析，因此可以保存只在校园网 DNS 中的地址。模型名为 1 到 128 个非空白、非控制字符。模型 HTTP 客户端不跟随重定向，降低服务端请求伪造和密钥转发风险。

模型调用是 `POST {AGENT_BASE_URL}/chat/completions`，`stream` 为真，密钥放在 `Authorization` 头。`POST /api/v1/agent/chat` 把正文增量按一行一个 JSON 转给页面：`{"type":"delta","text"}`，结束时 `{"type":"done","reply"}`。`reply` 仍是原来的 `AgentReply`。思考过程不往外传。上游中途失败时同一条流里返回 `{"type":"error","message"}`，响应里不带回密钥。配置缺失仍是请求开始前的 503。

## 前端确认

对话记录只留在浏览器里。面板展示提案理由和 `describeOps` 的差异。地图用虚线画出提案里新增或改动的范围、位姿和进货原点。

确认时先把 `memory` 发给 `POST /api/v1/agent/memory`，成功后再调用 `applyOps`。记忆写入失败时报错，地图也不改。含 `run_search` 时接着走现有的优化提交，含 `refine_pose` 时提交局部优化。`clear_poses` 的无副作用预览只生成确认说明；确认后由 `MapWorkspace` 调用统一清空流程并立即结束，不另建 Agent 执行 API。图层操作在 `applyOps` 预览阶段只生成无副作用的 `layerChanges`，确认后才由 `MapWorkspace` 用绝对值更新现有 React 图层状态。普通图层显隐或透明度操作沿用原行为，自动展开图层面板；提案含 `set_layer_panel_open` 时按其最终绝对值打开或关闭面板。纯图层或面板操作不重算候选方案、不搜索也不局部优化。拒绝则丢弃提案，面板和图层状态都不变。地图上的方框预览也画出 `refine_pose` 的搜索范围。提案生成后如果地图或图层快照变了，提案标为过期，不能确认。提案卡片在地图差异之后列出记忆改动，例如「将记下：…」「将忘掉 [m2]」。

助手窗口保留「对话」和「偏好」两页，不再直接展示或删除文字记忆。长期记忆与模型 API 配置统一在顶部「设置 → AI 助手设置」管理。助手回复使用 GitHub Flavored Markdown 渲染，用户输入仍按纯文本显示；链接只允许 HTTP、HTTPS、mailto 和相对地址，新窗口打开并带 `noopener noreferrer`，代码块和表格在气泡内横向滚动。

## 这次不实现的扩展

- 新的写操作，例如改用地分类或算法参数：按上面的四处一起加。
- 多个角色：换 `prompts.py`，并按角色挑选工具子集。快照和 `EditOp` 不变。
- 记忆检索：条目到几百条时，把 `select_for_prompt` 换成关键词或语义取前若干条。文件格式不变。
- 多个决策者：按人拆记忆文件，前端选择当前是谁。
- 一次附多个方案做对比：`pose_id` 改成列表，`analyze_pose` 不变，逐个调用。

## 选线插件能力边界

`routing.nsga2` 已提供 Jobs API 和 `experiments.launch_routing_run` CLI。助手尚无选线编辑或提交工具，可说明三项基础目标、可选建筑退距缺口、绘有既有线路时追加的平面交叉次数目标和逐塔转角硬约束及「净空未校核」范围，不能用站址 `run_search` 代替。对应能力事实在 `agent/prompts.py` 的 `UNSUPPORTED` 就地维护；评测用例 `refuse_routing_search` 保护这一边界。地图顶部「选线」已提供点选/经纬度输入、参数、禁落塔、禁跨越、既有输电线路、跨越影响距离、运行和历史回读入口；对应说明已同步。助手可说明共享电力线的导入、来源选择和历史版本。架空线参与选线，电缆仅展示，隐藏图层仍执行评价。导入入口及交互见 `markdown/FRONTEND_IMPLEMENTATION_SPEC.md`。助手不能代为发布或修改既有线路。悬停结果线路可查看已保存的既有线路影响带长度和平面交叉次数。

解释选线预检或发布方案时采用 `markdown/ALGORITHMS_MODULE_SUMMARY.md` 的「选线算法规格」与「发布前沿」。摘要给出不可达端点时可以说明最大档距内无法落塔。只读到普通代数用尽的空结果时，说明本次搜索未找到可行线路。

选线高级参数支持独立选择演化/评价后端、计算设备和 CPU 计算线程数、评价批次、每卡显存与上下文缓存预算。计算设备从实际执行任务的 Worker 读取，新任务优先选首张可用 GPU，只有 CPU 时选 CPU。CPU 与 GPU 互斥，多块 GPU 可以组合；线程数默认来自项目 JSON，且不超过该 Worker 的可用逻辑核。旧任务缺少线程数时使用该默认值。历史设备在当前 Worker 上不存在时仍可查看结果，重新运行前必须改选，助手不能把它说成已经自动换成别的设备。助手只解释这些参数，不承诺 GPU 或双卡一定更快，不修改当前搜索目标或工程约束；实测推荐与运行方法见 `markdown/LOCAL_RUN_GUIDE.md`，加速验收和最佳已知质量记录只在 `markdown/EXPERIMENT_LOG.md` 维护。

助手已同步选线按迭代次数停止：初始化不计入代数，评价次数只记录，运行状态随现有任务轮询显示从提交起计算的已用时。默认种群和默认迭代次数由 `agent/prompts.py` 从 `config/default_config.json` 的 `routing.popsize` 与 `routing.max_generations` 写入说明，不在提示里另写数字。历史表单与 Jobs 共用配置迁移，早于策略字段的旧任务可按原执行后端重跑，最早未记录后端时恢复 NumPy/reference/CPU。需要使用当前默认值时可在高级参数显式恢复；交互口径见 `markdown/FRONTEND_IMPLEMENTATION_SPEC.md`。

助手能力说明同步默认 PILOT 的 CPU 规划与完整张量后端：后者要求演化/评价同时为 tensor，新任务按 Worker 的可用设备设置默认值；可显式指定 CPU、单 CUDA 或双 CUDA；初始化及全局新种子规划仍在 CPU，最终结果仍经 CPU 复核。默认配置启用 hybrid A*/RRT 初始化、精英局部搜索和条件式全局注入；保存的显式配置可以关闭或做消融。初始化模式和阶段评价上限可在高级参数显式选择并保留在历史中。助手不能替用户切换后端、启动选线或修改接入点。是否获得时间/质量收益以实验记录为准，不能仅凭 GPU 或组件存在宣称提高。迁移阶段与验收只在迁移权威文档和实验记录维护。

选线结果窗口可拖动，标题栏「×」关闭面板，地图右上角「方案展示」重新打开；关闭不改变线路、筛选和走廊。尺寸按内容自适应；走廊概览和线路列表默认贴齐地图工作区右边缘，切换视图时重新贴边，未手动拖动时随宽度变化保持右对齐，两种视图分别记住宽高。详情列表首次默认宽 400 px，后续保留手动尺寸，标题字号随面板宽度调整并保持单行。两种视图均可从左下角拖动调整宽高，缩放时保持右边缘。结果页只展示筛选方案目录，不再提供帕累托解切换标签。新任务写出 `routes_all_pareto.json`、`routing_a5_groups.json`、`routing_recommendations.json` 和 `routing_portfolio_manifest.json`；`routes.json` 仍为发布线路。筛选方案先按曲折系数上限和 A5 去重生成候选，再按水平走向划分最多六个展示走廊；分组不改变候选生成、保存或导出范围。走廊卡和地图线路使用同一颜色。总览只画每组代表与线路数量叠加带，单组总透明度受控；进入走廊后立即显示该组结果表，轮次排序和筛选只作用于该组并独立保存，地图移除叠加带且只显示该组保留线路及塔位。编辑塔位会更新线路几何和走向偏差，走廊成员及当前视角保持稳定。单成员走廊即使暂时无保留项也保持线路可见，手动编辑后待评价的几何仍可见。走廊详情不显示重复指标卡；标题同行提供回退箭头，标题计数可切换显示本范围全部线路或筛后线路；不提供塔位密度控件、「上一视角」或额外「返回全图」。筛选案例可恢复完整候选与筛选记录。帕累托解仍是完整非支配前沿；旧结果缺少前沿文件时显示实际保存的数据并明确提示，不冒充完整前沿。保存案例包含全部走廊候选和各自条件，导入恢复最后打开的走廊并可回到概览；CSV 导出全部候选和保留/筛除状态，PNG 范围与配色以 frontend 规范为准。
筛选方案可包含逐塔地形精修后的代表。净距作为搜索后门槛时，帕累托档保留原始搜索前沿，筛选档也可能包含原始前沿以外的达标线路。两档的「最小建筑净距（m）」均可排序并输入米数筛选。它是所有新增塔基外缘到已识别建筑的实际最小水平距离，允许用户在原搜索门槛以上继续筛选。

选线助手的「偏好」页使用当前选线目标；开启建筑期望退距时增加建筑退距缺口，重要程度保存在当前浏览器，与站址后端偏好独立。保存后随选线对话附带给助手作解释参考，不更改搜索或自动推荐排序。`frontend/src/agent/routing_context.ts` 同时附带当前选线配置、选中线路指标与区域，并说明地图同时显示可行 Pareto 线路、各对比轴按可行线路归一化、结果表指标排序及选线编辑入口；服务端不增加选线编辑或推荐工具。线路详情卡的「问 AI」附上点击时的线路、区域及所选塔位、端点或档段快照，用户可取消附件并修改问题后发送；后续切换选中线路不改变已附上的快照。用户可在拖拽模式下点地图空白或按 Esc 取消当前线路选中并关闭详情卡；只关详情卡不会取消选中。塔位编辑期间，空白点击、其他线路、Esc 和关闭详情卡不会退出编辑或更换线路，只能点「结束塔位编辑」。助手不能代为取消选中，也不能代为结束塔位编辑。

助手快照新增可选 `problem_type`，缺失仍按 site。routing 模式清除站址 poses、regions、origin 和所选站址，不把建筑目标当作线路指标；工具只提供工作区、场景、实验及插件读取，不提供站址评价、排名、偏好推荐或编辑。服务端 `validate_ops` 额外拒绝 routing 模式的站址操作，切换模式中止旧请求和提案。`tests/test_routing_agent.py` 使用脚本模型验证提示与工具可见性，不调用外部模型，不代表真实模型效果评测。

选线左侧不再显示 CD-RL、CD-QL；新提交的界面选线任务不启用这两项，底层实现和历史配置仍可读取。

选线高级参数只保留上下文塔数 Q-learning（CTX-QL）调度开关。助手可以解释，但不能代为启用或启动选线。

界面新选线任务固定采用 FM「按长度自动」，不显示模式选择控件；长度阈值仍可编辑，默认来自项目配置。不兼容后端关闭 FM。历史结果不改写。左侧不再显示 CPU/CUDA 执行说明和机制长列表。

「搜索预算」的快跑和精修只设置迭代次数，快跑结果可用于查看初步线路和取舍。等代数比较使用同一算法配置和工程约束。FM 的整图和分块缓存由 GPU 可用预算选择，影像以相同米制栅格和重采样方式对齐。

助手可解释选线工作栏的「楼群避让」、候选覆盖率与确认流程，引导用户对照建筑图层。场景识别与复核接口见 `markdown/V0_ARCHITECTURE.md`。工作区保留明确的用户确认动作。

### 收藏线路能力说明

用户可以在线路详情卡「收藏线路」，永久保存当前整条线路；刷新、服务重启和清空候选都保留。收藏自动按手绘既有输电线路的同一口径参与后续选线、重新评价和普通另存，参数使用本次设置，已运行任务与历史指标不变。原线路详情卡收藏后变为「取消收藏」，再点击「确认取消」后取消收藏，不新增弹窗；清空候选后可在选线栏展开收藏并删除；助手不能代为收藏或删除。有来源实验的收藏以实验编号加线路编号识别，重新评价成功后更新该收藏的地理坐标，不新建一条收藏。正在评价的线路排除自己的收藏，其他收藏仍作为既有线路。取消收藏或删除实验线路都不删除另一侧的记录。橡皮擦可以删除手绘既有输电线路的整条折线，地图和工程约束一起更新，已有方案随之进入待重新评价。橡皮擦命中收藏线路时单击即调用同一删除接口，不再次确认；成功后地图上的收藏线和对应既有线路约束一起移除，受影响方案进入待重新评价，原实验方案及其评价报告保留。与候选线路重叠时先命中收藏。取消失败则地图和约束保持原样。详情卡和选线栏仍是两步确认。助手不能代为取消收藏。完整交互与持久化口径见 `markdown/FRONTEND_IMPLEMENTATION_SPEC.md`「收藏线路」。

人工调整线路后，最新几何和工程报告在实验目录的 `routes_edited.json`，原始 `routes.json` 不覆盖。详情卡可删除中间塔位。几何与该线路原始文件中的初始塔位不一致时显示「恢复初始线路」，点击后直接恢复初始塔位并按当前约束重新评价，新报告写入 `routes_edited.json`，不覆盖原始实验文件，也不恢复旧指标。同编号的原始线路和地形调整线路各自保留初始几何。重新评价不会清掉这份初始几何。不可行、待评价、评价失败和超出筛选是四种不同状态。不可行详情来自评价报告的塔位和档段明细，地图把对应塔位和档段标红；没有这份明细的历史报告仍用汇总原因。待评价或评价失败时不保留过期标红。助手不能代替用户判断约束或修改塔位。导出和另存遇到待评价线路时先补评再继续，助手不能代为点击。人工调整不重新计算当前 Pareto。含已保存人工修改的自动实验不会被自动清理；用户仍可删除，删除前界面会提示其中有人工修改。

选线点击开始时先自动保存土地类型草稿，确认版本后才提交任务，失败不启动。选址优化运行时用户可点击「取消优化」，取消中等待执行器退出；助手不能代为取消。

选线 CPU/GPU 计算设备在算法参数折叠区外的前方设置；随机种子控件不再显示，新界面选线使用插件默认 seed，历史读取保留原值。「数据有效性检查」仅更名，仍是原场景重建入口，助手不能将其解释为只读校验。
