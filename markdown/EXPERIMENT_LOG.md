# 实验记录

已完成实验只记在本文。记录规则见 `AGENTS.md` 的「实验记录」和「Git 联动」。

每条记录使用下面的字段：

| 字段 | 含义 |
| --- | --- |
| 记录日期 | 写入本文的日期 |
| 实验名 | 稳定名称，不使用临时目录名代替 |
| 目的 | 这次实验要回答的问题 |
| 入口 | 仓库相对路径的脚本 |
| 关键配置 | 决定结果可否复现的参数 |
| 输出目录 | 产物位置 |
| 主要结果 | 来自该目录 `run_summary.json` 或验收摘要的数字 |
| 相关提交 | 引入对应代码的 git 提交；不表示产物一定产生于该日 |
| 状态 | `有效` 或 `作废` |

下面各条于 2026-10-09 根据仓库中已有产物补录。偏好步长由输出目录名，以及运行条数与 `markdown/VALIDATION.md` 的单纯形计数对齐得到：`0.5` 为 6，`0.1` 为 66，`0.05` 为 231，`0.01` 为 5151。这些目录里的 `resolved_config.json` 仍把 `experiment_name` 写成 `validate_modeling`，该字段不能当作实验身份。

## CMA-ES，偏好步长 0.5

| 字段 | 内容 |
| --- | --- |
| 记录日期 | 2026-10-09 |
| 实验名 | CMA-ES region，preference step 0.5 |
| 目的 | 用最粗偏好网格跑通 CMA-ES 区域搜索 |
| 入口 | `experiments/run_cma_es_region.py` |
| 关键配置 | 偏好步长 0.5，对应 6 个偏好 |
| 输出目录 | `outputs/cmaes_region - 0.5` |
| 主要结果 | 6 次运行，6 个解，6 个可行，4 个 Pareto |
| 相关提交 | `cae923f`（2026-07-16，CMA-ES） |
| 状态 | 有效 |

目录名含空格，见文末「存疑产物」。结果本身仍有效。

## CMA-ES，偏好步长 0.1

| 字段 | 内容 |
| --- | --- |
| 记录日期 | 2026-10-09 |
| 实验名 | CMA-ES region，preference step 0.1 |
| 目的 | 在默认偏好验证集上运行 CMA-ES |
| 入口 | `experiments/run_cma_es_region.py` |
| 关键配置 | 偏好步长 0.1，对应 66 个偏好 |
| 输出目录 | `outputs/cmaes_region_0.1` |
| 主要结果 | 66 次运行，66 个解，66 个可行，17 个 Pareto |
| 相关提交 | `cae923f`（2026-07-16，CMA-ES） |
| 状态 | 作废 |

2026-10-26 核验：该目录的 DEM、需求点、道路线段、Voronoi 和 metadata 曾与 `scenes/cangnan` 共用 inode，metadata 已被后续道路发布改写。现已独立备份并隔离场景侧共享文件；没有原始输入哈希可证明所提备份属于本实验，因此保留全部产物，不能作为可复现的有效实验。证据见 `outputs/scene-link-audits/20261026-before-isolation/audit.json`。

## CMA-ES，偏好步长 0.05

| 字段 | 内容 |
| --- | --- |
| 记录日期 | 2026-10-09 |
| 实验名 | CMA-ES region，preference step 0.05 |
| 目的 | 加密偏好网格后的 CMA-ES 搜索 |
| 入口 | `experiments/run_cma_es_region.py` |
| 关键配置 | 偏好步长 0.05，对应 231 个偏好 |
| 输出目录 | `outputs/cmaes_region_0.05` |
| 主要结果 | 231 次运行，231 个解，230 个可行，28 个 Pareto |
| 相关提交 | `cae923f`（2026-07-16，CMA-ES） |
| 状态 | 有效 |

## CMA-ES，偏好步长 0.01

| 字段 | 内容 |
| --- | --- |
| 记录日期 | 2026-10-09 |
| 实验名 | CMA-ES region，preference step 0.01 |
| 目的 | 更密偏好网格上的 CMA-ES 搜索 |
| 入口 | `experiments/run_cma_es_region.py` |
| 关键配置 | 偏好步长 0.01，对应 5151 个偏好 |
| 输出目录 | `outputs/cmaes_region_0.01` |
| 主要结果 | 5151 次运行，5151 个解，5116 个可行，195 个 Pareto |
| 相关提交 | `cae923f`（2026-07-16，CMA-ES） |
| 状态 | 有效 |

## 多起点 Adam，偏好步长 0.1

| 字段 | 内容 |
| --- | --- |
| 记录日期 | 2026-10-09 |
| 实验名 | Multistart Adam region，preference step 0.1 |
| 目的 | 在默认偏好验证集上做多起点 Adam 搜索 |
| 入口 | `experiments/run_multistart_adam_region.py` |
| 关键配置 | 66 个偏好，每个偏好 100 个起点 |
| 输出目录 | `outputs/multistart_adam_region` |
| 主要结果 | 6600 个解，5371 个可行，91 个 Pareto |
| 相关提交 | `d729211`（2026-07-30，multistart Adam） |
| 状态 | 有效 |

## VAE-like multi-head，偏好步长 0.1

| 字段 | 内容 |
| --- | --- |
| 记录日期 | 2026-10-09 |
| 实验名 | VAE-like multi-head region，preference step 0.1 |
| 目的 | 用条件多头生成器在默认偏好验证集上产生候选站址 |
| 入口 | `experiments/run_vae_like_multihead_region.py` |
| 关键配置 | 66 个偏好，4 个 head，264 个中心候选，2112 个随机候选 |
| 输出目录 | `outputs/vae_like_multihead_region` |
| 主要结果 | 2376 个解，1082 个可行，117 个 Pareto |
| 相关提交 | `b5debfd`、`629979d`（2026-08-02，VAE-like） |
| 状态 | 有效 |

## 建模验收

| 字段 | 内容 |
| --- | --- |
| 记录日期 | 2026-10-09 |
| 实验名 | Modeling validation |
| 目的 | 在 CUDA 上验收数据模块和建模模块 |
| 入口 | `experiments/validate_modeling.py` |
| 关键配置 | `config/default_config.json`，demand_seed 42；normalization 和算法 seed 不参与本次建模验收 |
| 输出目录 | `outputs/validate_modeling` |
| 主要结果 | 验收摘要在 `validation_summary.json`。补录时可见 CUDA 可用，设备为 NVIDIA GeForce RTX 3060 Laptop GPU |
| 相关提交 | `f24bae9`（2026-10-08，validation CLI） |
| 状态 | 有效 |

完整环境记录见 `markdown/LOCAL_RUN_GUIDE.md`。该指南记录的 GPU 与上面摘要中的 GPU 名称不一致，复现时以当次 `validation_summary.json` 为准。

## 引导式多目标搜索与无引导版本的超体积

| 字段 | 内容 |
| --- | --- |
| 记录日期 | 2026-10-11 |
| 实验名 | Guided search versus the 2026-10-11 unguided four-objective front |
| 目的 | 看距离场引导之后，同样种群和代数下的墙钟时间，以及四项目标超体积是否低于无引导的旧版本 |
| 入口 | `experiments/launch_site_run.py` |
| 关键配置 | 苍南场景，无进货原点，无手绘禁区，山体和农田按坡度与进场判断，矩形 80 m × 50 m，种群 40，30 代，seed 123。对照是 `outputs/site-20261011-154222` |
| 输出目录 | `outputs/site-guided-20261011-compare`（细阶段步长 0.1），`outputs/site-guided-wide-sigma`（细阶段步长 1） |
| 主要结果 | 两次新搜索都约 23 秒，40 个解全部可行。同一参考盒上的归一化超体积：旧前沿 0.815，步长 0.1 为 0.791，步长 1 为 0.815。步长 0.1 丢掉了约 4 m 的短进场极端。默认细阶段步长因此保持 1 |
| 相关提交 | 尚未提交 |
| 状态 | 有效 |

## 加长引导式多目标搜索的代数

| 字段 | 内容 |
| --- | --- |
| 记录日期 | 2026-10-11 |
| 实验名 | Guided search generations 90 versus population 100 |
| 目的 | 看四项目标前沿没有铺开时，加长代数和加大种群哪一个更抬超体积，且不明显增加总时间 |
| 入口 | `experiments/launch_site_run.py` |
| 关键配置 | 与上一条相同的苍南设置。对照为种群 40、30 代。另跑种群 100、30 代，以及种群 40、90 代。细阶段步长 1 |
| 输出目录 | `outputs/site-pop100-gen30`，`outputs/site-pop40-gen90` |
| 主要结果 | 种群 100、30 代用时 26.7 秒，超体积 0.842。种群 40、90 代用时 23.5 秒，超体积 0.872。同一参考盒上，30 代约为 0.816，25 m 网格约为 0.861。默认代数因此改为 90，种群保持 40 |
| 相关提交 | 尚未提交 |
| 状态 | 有效 |

## 后期局部方向与步长递减

| 字段 | 内容 |
| --- | --- |
| 记录日期 | 2026-10-11 |
| 实验名 | Late local direction versus sigma anneal |
| 目的 | 比较 90 代之后的自身梯度、朝该项最好的人走、两者融合、走向更不拥挤的邻居，以及最后 30 代缩小变异步长 |
| 入口 | `experiments/launch_site_run.py` |
| 关键配置 | 与 `outputs/site-gen90-look` 相同。局部搜索 8 步。基线超体积 0.872，最短进场约 22 m，约 25 秒。胜出要超体积不低于 0.872、最短进场不差于约 22 m、总时间不超过约 35 秒 |
| 输出目录 | `outputs/site-local-grad`，`outputs/site-local-grad-decay`，`outputs/site-local-neighbor`，`outputs/site-local-blend-05`，`outputs/site-local-blend-1`，`outputs/site-local-crowding`，`outputs/site-anneal-sigma` |
| 主要结果 | 自身梯度恒定学习率：25.2 秒，超体积 0.766，最短进场 38.6 m。自身梯度并递减：23.7 秒，0.766，38.3 m。只追他人：23.5 秒，0.791，40.5 m。融合 beta 0.5：23.7 秒，0.748，42.3 m。融合 beta 1：23.5 秒，0.775，37.4 m。走向更不拥挤的邻居：23.6 秒，0.861，21.6 m。最后 30 代步长收到 0.2：23.2 秒，0.884，21.6 m。只有最后一臂同时满足三条。默认因此采用最后 30 代步长递减，`local_steps` 保持 0 |
| 相关提交 | 尚未提交 |
| 状态 | 有效 |

## 按前沿是否还在变好来缩小步长

| 字段 | 内容 |
| --- | --- |
| 记录日期 | 2026-10-11 |
| 实验名 | Adaptive sigma from hypervolume stall |
| 目的 | 看步长不按代数、而在超体积连续停住后再乘 0.8，能否保住最后 30 代收到 0.2 的提升 |
| 入口 | `experiments/launch_site_run.py` |
| 关键配置 | 与 `outputs/site-anneal-sigma` 相同的苍南设置，但关掉按代数递减。`sigma_shrink = 0.8`，连续 5 代超体积无明显增加才缩小，下限 0.05 |
| 输出目录 | `outputs/site-adaptive-sigma` |
| 主要结果 | 用时 47.9 秒，超体积 0.850，最短进场 30.9 m。对照的按代数收到 0.2 是 23.2 秒、超体积 0.884、最短进场 21.6 m。这一版更慢，前沿也更差，因此不作为默认，`adaptive_sigma` 保持关闭 |
| 相关提交 | 尚未提交 |
| 状态 | 有效 |

## 选址助手：说明卡与循环护栏

| 字段 | 内容 |
| --- | --- |
| 记录日期 | 2026-10-12 |
| 实验名 | Assistant instruction cards and loop guard, deepseek-flash |
| 目的 | 看给每种编辑操作配说明卡、并撤下连续出错的只读工具后，模型能否把一句话准确落成提案 |
| 入口 | `experiments/agent_eval.py` |
| 关键配置 | 用例 `experiments/agent_eval_cases.json`，共 18 条：14 条应出提案，4 条不应出提案。模型 `deepseek-flash`，经 `.env` 中的 OpenAI 兼容网关调用。每条重复 2 次。工具轮数 6，单次超时 60 秒。基线是提交 `dd7793a` 的提示词和循环，在临时 worktree 里用同一份用例运行 |
| 输出目录 | `outputs/agent_eval/deepseek-flash-baseline`，`outputs/agent_eval/deepseek-flash-cards` |
| 主要结果 | 基线 31/36，共 485 秒。失败集中在相对移动：模型反复调用 `evaluate_pose`，遇到不可建格子就换点试，最后用完轮数，或者把往南 30 米悄悄改成 `y=906`。另有 1 次把“种群调到 80”顶替成默认参数的 `run_search`。另有 1 次上游超时。加说明卡和护栏后 34/36，共 222 秒。所有移动、转向、拒绝类用例都通过，2 次失败都是上游 60 秒超时，不是答错 |
| 相关提交 | `f711a61` |
| 状态 | 有效 |

## 选址助手：明确写出「目前不支持」

| 字段 | 内容 |
| --- | --- |
| 记录日期 | 2026-10-12 |
| 实验名 | Assistant explicit unsupported rules, deepseek-flash |
| 目的 | 看把“说明卡以外一律目前不支持”写成硬规则、再给一份已知例子清单后，模型能否不乱试、明确说做不到，同时对清单外的请求也能自己判断 |
| 入口 | `experiments/agent_eval.py` |
| 关键配置 | 用例扩到 27 条：原来 18 条，加上清单内 7 类、清单外 2 条（圆形变电站、土方单价）和 1 条混合请求。不支持类用例要求不出提案（混合请求只提能做的部分），且回复或理由里写出「目前不支持」。模型 `deepseek-flash`，每条重复 2 次，工具轮数 6，单次超时 120 秒 |
| 输出目录 | `outputs/agent_eval/deepseek-flash-unsupported` |
| 主要结果 | 第一次跑 53/54：“换个随机种子再跑一次”有 1 次被顶替成默认参数的 `run_search`。在清单里写明“种子固定，重跑结果相同”后，同一目录重跑 54/54，共 224 秒。所有不支持类用例都没有调用任何工具；两条清单外用例也都写明「目前不支持」，并由模型自己给出替代做法 |
| 相关提交 | `f711a61` |
| 状态 | 有效 |

## 选址助手：决策者记忆

| 字段 | 内容 |
| --- | --- |
| 记录日期 | 2026-10-12 |
| 实验名 | Assistant memory file, deepseek-flash |
| 目的 | 看把确认过的偏好、常用说法和场景备注拼进系统提示后，模型能否用记忆补参数、让当场说的覆盖记忆、按场景筛选、正确提议记下/改写/忘掉，同时不因记忆跳过确认或扩大能做的范围 |
| 入口 | `experiments/agent_eval.py` |
| 关键配置 | 用例扩到 36 条：原来 27 条，加 9 条记忆用例（补系数、当场覆盖、展开「老规矩」、别的场景不生效、记下、改写、忘掉、记忆说不用确认、记忆里写了不支持的参数）。模型 `deepseek-flash`，每条重复 2 次，工具轮数 6，单次超时 60 秒 |
| 输出目录 | `outputs/agent_eval/deepseek-flash-memory` |
| 主要结果 | 第一版提示 68/72：原有的“农田计入成本，系数 0.3”两次都被顺手提议记成推断偏好；另有 2 次拒绝时没写出「目前不支持」。把“推断偏好只在本次对话第二次出现时才提议，第一次只改地图”写进说明卡后，同一目录重跑 71/72，共 250 秒；记忆用例 17/18。唯一失败是“按我习惯的种群跑一遍”有 1 次说明种群不支持后仍提议默认参数的 `run_search`，这句话本身含可执行的“跑一遍”，暂不再加规则 |
| 相关提交 | `5ff68b4` |
| 状态 | 有效 |

## 选址助手：方案附件与分析

| 字段 | 内容 |
| --- | --- |
| 记录日期 | 2026-10-12 |
| 实验名 | Attached pose analysis, deepseek-flash |
| 目的 | 看用户消息附上一个方案后，模型能否把「这个方案」「它」落到附件方案上：要分析时先调用 `analyze_pose`，要改动时 `pose_id` 用附件方案而不是当前选中方案 |
| 入口 | `experiments/agent_eval.py` |
| 关键配置 | 用例扩到 40 条：原来 36 条，加 4 条附件用例（分析、往东挪 20 米、占了多少农田、和最好的比差在哪），都附 `pose-2`，快照里选中的是 `pose-1`。分析类用例要求本轮成功调用过 `analyze_pose`。模型 `deepseek-flash`，每条重复 2 次，工具轮数 6 |
| 输出目录 | `outputs/agent_eval/attach_v1` |
| 主要结果 | 80/80，共 282 秒；附件用例 8/8，原有 36 条无回退。浏览器里点「问 AI」实测：第一版回答把方案叫成内部 id「方案 0」、写英文字段名，并把 `dem_soft` 说成「需求满足度」；给 `ranks` 加上与方案小窗同名的 `label` 和从 1 开始的 `best_index`，并在提示里要求按「方案 N」和 `label` 称呼后，回答用词与界面一致 |
| 相关提交 | `c8e935e` |
| 状态 | 有效 |

## 选址助手：按以往选择推荐方案

| 字段 | 内容 |
| --- | --- |
| 记录日期 | 2026-10-13 |
| 实验名 | Preference recommendation, deepseek-flash |
| 目的 | 偏好推荐改成只读工具 `recommend_poses`、选择只由用户在方案小窗点「记为我的选择」记下之后，看模型能否在要推荐时调用工具，在被要求代记选择时拒绝，原有用例不回退 |
| 入口 | `experiments/agent_eval.py` |
| 关键配置 | 用例扩到 43 条：原来 40 条，加 2 条推荐用例（要求调用过 `recommend_poses`）和 1 条代记选择（按不支持判）。模型 `deepseek-flash`，每条重复 2 次，工具轮数 6 |
| 输出目录 | `outputs/agent_eval/preference_recommend_v1` |
| 主要结果 | 84/86；推荐用例 4/4。失败的两次：「按我习惯的种群跑一遍」有 1 次没写出「目前不支持」，代记选择有 1 次出了提案。规则 12 写长时，全量跑出 81/86。只拿 14 条拒绝类用例对照，新旧提示词各跑 3 遍：原有 13 条新版 36/39、旧版 35/39，没有回退；代记选择新版 2/3，旧版 0/3（每次都出提案）。pytest 里有一个只看平整度的用户：训练改回原始数值，或退化成等权，都会让它失败 |
| 相关提交 | `ca31620` |
| 状态 | 有效 |

## 选址助手：偏好默认值与推荐理由

| 字段 | 内容 |
| --- | --- |
| 记录日期 | 2026-10-13 |
| 实验名 | Preference defaults, deepseek-flash |
| 目的 | 加了「偏好」页默认重要程度作为推荐起点、每个推荐带 `strengths` 理由之后，看推荐用例和原有用例是否仍通过，以及模型会不会代设偏好 |
| 入口 | `experiments/agent_eval.py` |
| 关键配置 | 用例扩到 44 条：原来 43 条，加 1 条代设偏好（按不支持判）。模型 `deepseek-flash`，每条重复 2 次，工具轮数 6 |
| 输出目录 | `outputs/agent_eval/preference_defaults_v1` |
| 主要结果 | 86/88；推荐用例 4/4，代设偏好 2/2。失败的两次与上一条相同：「按我习惯的种群跑一遍」有 1 次没写出「目前不支持」，代记选择有 1 次出了提案。浏览器实测：回答第一版写了 `dem_soft`、`offroad_haul` 这类字段名，工具返回的 `objectives` 改用中文目标名为键后，用词与方案小窗一致。另一个问题：只记了 1 次选择时，学到的东西几乎全在非线性项里，线性权重不动，回答便说「权重和原来一样」，排序却已经变了。把 `weight` 改成整个效用在当前方案上的平均斜率之后，解释与排序一致 |
| 相关提交 | `2706178` |
| 状态 | 有效 |

## 选址助手：局部优化与调整后重算

| 字段 | 内容 |
| --- | --- |
| 记录日期 | 2026-10-13 |
| 实验名 | Refine pose, deepseek-flash |
| 目的 | 「调整/优化这个方案」改成 `refine_pose`（方案周围方框内再跑引导式搜索），挪动或改约束后的方案按搜索口径重算。看模型会不会用对操作，原有用例是否仍通过，以及浏览器里调整后的方案能否再分析 |
| 入口 | `experiments/agent_eval.py`；浏览器走 `http://localhost:5176` |
| 关键配置 | 用例扩到 47 条：加 2 条局部优化（默认半宽 150 m、附件方案 100 m）和 1 条「按卫星图设奖励」（按不支持判）。模型 `deepseek-flash`，每条重复 2 次，工具轮数 6。浏览器用 `site-20261013-015928`（农田计成本 0.3，无原点）的方案 9 |
| 输出目录 | `outputs/agent_eval/refine_pose_v1` |
| 主要结果 | 87/94；新用例 5/6，失败那次两次都漏了 `rationale` 字段。原有用例的 6 次失败里，4 次拒绝的意思对但写成「做不到」，没写出「目前不支持」；代记选择 2 次顺手提了 `select_pose`，与前两条记录是同一类。浏览器实测：方框 300 m 的局部搜索约 14 s；先按「各项都不差」再按「最好」挑时，附近没有各项都不差的点，加进来的是平整度 0.5、进场 165 m 这种和原方案差得很远的点，所以改成每个目标取「这项更好、其余项变差最少」：加入的方案 14 平整度 11.1（原 12.3）、进场 35.9 m（原 32.8），方案 15 高差 2.6 m（原 2.7）。分析方案 14 时能说出它由方案 9 局部优化而来并给出名次。往东挪 30 m 后约 5 s 重算出「不可行」（道路距离 5.6 m）。重算与方案表逐项一致（float32 末位差）。另查明分析时的 502 来自 Vite 代理复用了 uvicorn 已在 5 s 空闲后关闭的连接，代理改为每个请求新建连接 |
| 相关提交 | `dc9387b` |
| 状态 | 有效 |

## 选址助手：「再次优化某方案」只做局部优化

| 字段 | 内容 |
| --- | --- |
| 记录日期 | 2026-10-13 |
| 实验名 | Refine scope, deepseek-flash |
| 目的 | 用户反馈「再次优化」某个方案时地图上全部方案消失并被替换。查后端日志，这两次是改动前的整体重跑 `run_search`（`outputs/site-20261013-020815`、`outputs/site-20261013-021136`）。提示词第 13 条和 `run_search` 说明卡写明：指向某个方案的「再优化/重新优化」用 `refine_pose`，`run_search` 会替换全部方案，只用于整体重跑。看模型是否按此区分 |
| 入口 | `experiments/agent_eval.py --cases`（从 `experiments/agent_eval_cases.json` 取出局部优化与整体重跑的用例） |
| 关键配置 | 用例加 2 条：附件方案「再次优化一下这个方案」、「把方案 2 重新优化一下」，都应为 `refine_pose`。本次只跑 7 条：4 条局部优化、3 条应为 `run_search` 的整体重跑。模型 `deepseek-flash`，每条重复 3 次 |
| 输出目录 | `outputs/agent_eval/refine_scope_v1` |
| 主要结果 | 20/21；新用例 6/6，整体重跑 9/9。失败的那次是已有的 `refine_selected` 一次没给出提案 |
| 相关提交 | `11e6d5a` |
| 状态 | 有效 |

## 选址助手：推荐方案在地图上按名次上色

| 字段 | 内容 |
| --- | --- |
| 记录日期 | 2026-10-13 |
| 实验名 | Recommend colors, deepseek-flash |
| 目的 | 推荐结果原来只写在对话里。回复带出 `recommend_poses` 的名次，地图按名次上色并给出图例，方便讲解。提示词第 12 条补了一句「地图会上色」，看推荐用例是否仍通过 |
| 入口 | `experiments/agent_eval.py --cases`（取 2 条推荐用例）；浏览器走 `http://localhost:5176` |
| 关键配置 | 模型 `deepseek-flash`，每条重复 2 次。浏览器用 `site-20261013-015928`，问「按我的偏好推荐 5 个方案」 |
| 输出目录 | `outputs/agent_eval/recommend_colors_v1` |
| 主要结果 | 4/4。浏览器里图例列出第 1 到 5 名：方案 1、9、11、3、10，地图上对应方案依次为品红、橙、黄、绿、蓝，小窗标题带「推荐第 1」 |
| 相关提交 | `cc64b3c`（上色），`e681d7c`（名次徽标与淡化，只上色时缩放到全图几乎看不出） |
| 状态 | 有效 |

## 选址助手：推荐理由改成与第 1 名的差值

| 字段 | 内容 |
| --- | --- |
| 记录日期 | 2026-10-13 |
| 实验名 | Recommend explanation, deepseek-flash |
| 目的 | 用户读不懂推荐说明。原回答写「进场 0.333 → 1.0，地形平整度 0.333 → 0」，可名次里方案 11（进场 44.7 m）排在方案 3（37.7 m）前，方案 11 的理由还是「—」。`weight` 是整张图上的平均斜率，学过 10 次选择后效用是非线性的，和单个方案的名次对不上。改为：工具给每个推荐带 `better_than_first`、`worse_than_first`；提示词第 12 条要求用大白话，说明「综合分从好到差、太像的跳过」，其余名次写「比第 1 名 X 好 a、Y 差 b」，不写权重数字 |
| 入口 | `experiments/agent_eval.py --cases`（取 2 条推荐用例）；浏览器走 `http://localhost:5176` |
| 关键配置 | 模型 `deepseek-flash`，每条重复 2 次。浏览器用 `site-20261013-015928`，10 次选择记录，问「推荐 5 个方案」 |
| 输出目录 | `outputs/agent_eval/recommend_explain_v1` |
| 主要结果 | 4/4。浏览器里每个名次都有理由，例如方案 11「比第 1 名地形平整度好 6.6，进场差 7.8、进场高差差 1.4」，没有权重数字。另外用三种不带「偏好」的说法（「推荐 5 个方案」等）各问 2 次，6/6 都调用了 `recommend_poses`（`outputs/agent_eval/recommend_plain_before`） |
| 相关提交 | 本条所在提交 |
| 状态 | 有效 |

## HaulField 优化指标、Gate 与运输路线一致性

| 字段 | 内容 |
| --- | --- |
| 记录日期 | 2026-10-15 |
| 实验名 | P2b HaulField route consistency |
| 目的 | 让优化目标、Gate 选择、方案报告和地图黄色运输路线共同使用同一个 HaulField 结果，消除报告独立寻路导致的 Gate、进站长度和累计高差差异 |
| 入口 | `modeling/haul_field.py` 的 `build_haul_field()` / `query_route()`；`experiments/site_report.py`；`pytest` 与本地 Docker Compose API |
| 关键配置 | `cangnan` 1800 × 1800 场景；检查 `site-20261015-104522` 的界面方案 12，以及 `site-20261015-073941` 的 40 个方案（重点 run_id 8、5、35、36）；保持四连通 FIFO 传播和 5 cm 末段规则不变 |
| 输出目录 | 无新增正式输出；40 个历史方案的稳定回归输入保存为 `tests/fixtures/cangnan_p2b_reference.csv` |
| 主要结果 | 方案 12 的报告累计高差由独立寻路的 0.038 m 统一为优化值 0.258 m，进站长度保持 56.974 m；带进货原点的 40 个历史方案中，报告与 CSV 的沿路距离、进站长度、累计高差差值均为 0。真实场景 HaulField 构建约 40.6 s，新增核心路线数组后占用约 96.4 MiB，缓存命中后的单方案查询约 0.2 ms；API 冷请求约 15.5–20.8 s、同键热请求约 0.02 s。单元、接口、Agent 同步及 40 方案集成用例通过；前端生产构建通过。另用合成图确认 FIFO 在非等权初值下不保证加权最优，按边界留作 P2c，不在本次改为 Dijkstra |
| 相关提交 | 本条所在提交 |
| 状态 | 有效 |

## 进站斜向与横竖长度对照

| 字段 | 内容 |
| --- | --- |
| 记录日期 | 2026-10-15 |
| 实验名 | Diagonal access length comparison |
| 目的 | 在同一苍南硬掩膜上比较默认四连通进站长度和可选八连通斜向长度，看差别大不大。不替换默认走法，也不改已有方案 |
| 入口 | 直接调用 `modeling/haul_field.py` 的 `build_haul_field()`，`diagonal` 分别取假和真。不经过优化，不写实验目录 |
| 关键配置 | `scenes/cangnan`，1800 × 1800。硬掩膜用默认用地策略：建筑、道路、水体不可建设，山体和农田不按类别禁止；没有手绘禁区、可行域和进货原点。可建设格子 2,582,149 |
| 输出目录 | 无 |
| 主要结果 | 两种走法可达格子都是 2,510,405，没有只在一种走法下可达的格子。斜向长度除以横竖长度：最小 0.607，10 分位 0.755，中位数 0.855，90 分位 0.989，最大 1.000。斜向没有更长的格子。长度差超过 0.1 mm 的有 2,337,173 个，占可达格子的 93.1%；其中 2,006,120 个（79.9%）至少短 5%，2,268,908 个（90.4%）至少短 1%。最短之比出现在格子 (397, 387)：横竖 2.502 m、斜向 1.518 m，所选进站口也不同。横竖场约 14.2 秒，斜向场约 69.6 秒。差别明显，但靠近已对齐进站口的格子几乎不变。默认仍关闭斜向 |
| 相关提交 | 本条所在提交 |
| 状态 | 有效 |

## 本地加速与校验改进移植到远程 master

| 字段 | 内容 |
| --- | --- |
| 记录日期 | 2026-10-22 |
| 实验名 | Selective remote integration: validation and origin-cache reuse |
| 目的 | 将本地 `75da5f1` 的校验修复与 `03e02ac` 的换原点缓存复用移植到远程 `b54dcaf`，保护远程场景构建、地图 frame 和高程加权 Dijkstra |
| 入口 | `experiments/validate_haul_origin_cache.py`；`outputs/perf-validation-20261022/search_acceptance.py`；完整 pytest、前端 `test:problem-snapshot` 与生产构建；`experiments/agent_eval.py`。验收方法见 `markdown/TESTING_STRATEGY.md` |
| 关键配置 | 独立 checkout、私有场景缓存和实验目录；读取已有苍南 1800×1800 标准产物，不改正式场景。距离场对照 `b54dcaf`，高程权重 1、四/八连通、无原点→`(827.541, 987.102)`→`(1200.125, 600.25)`→无原点，每次 400 个连续查询。预热两份实现的 JIT 后计时。应用任务使用 CUDA、77×51.5 m、40 个体、90 代、seed 123；四连通无原点，八连通带第一个原点。Node 22.23.4；测试环境使用现有 torch311 加隔离安装的 Numba 0.68.0、requests |
| 输出目录 | `outputs/perf-validation-20261022/`；`outputs/merge-20261022-four-default/`；`outputs/merge-20261022-diagonal-origin/`；`outputs/agent_eval/perf-validation-20261022/`、`perf-validation-feasibility-20261022/`、`perf-validation-baseline-20261022/`、`perf-validation-baseline-refusals-20261022/`、`perf-validation-baseline-failures-20261022/`。这些本机产物未提交远程 |
| 主要结果 | 完整 pytest **337 passed**，新增评测用例后助手确定性回归 **59 passed**；前端断言、TypeScript 与生产构建通过。两种走法的全部原有距离场数组、可达性、前驱、Gate 及每次 346 条可达完整路线均与远程原版严格相等，最大绝对差 0。四连通换原点 4.165/4.239 s→1.050/1.117 s（3.97/3.80 倍）；八连通 4.021/4.141 s→1.050/1.111 s（3.83/3.73 倍）；去原点约 3.4–3.5 s→0.35 s。冷构建为四连通旧/新 3.549/3.676 s、八连通 3.387/3.456 s。完整 API 流程分别产出 40 个方案及 11/40 个 Pareto 方案，全部方案重算、全部 Pareto 报告指标与路线、产物下载通过，含图件约 17.77/20.07 s。Dijkstra 规则未替换为旧 FIFO；通过出堆顺序重放保留逐边加法。冲突保留场景失败阶段及任务终态保护；文件签名回归显式推进 mtime，避免同一文件系统时钟刻度造成不稳定。过期文件已核对，本轮未删除数据或有效产物 |
| 助手评测边界 | `deepseek-flash` 原有 71 用例通过 60，11 项未通过，不能称实模型评测全过。对远程原版复核这 11 项，仍有 7 项失败、4 项通过，另一次拒绝用例重跑也有波动；前三项为原点设置/清除和朝南旋转，均在原版复现。已有方案时改原点的旧期望与现行限制冲突，其他失败含拒绝措辞、记忆与提案行为；这些结果不证明模型行为无回归。本次新增“只推荐可行方案”实模型用例通过，相关过滤、排名与助手同步由确定性测试保护。本轮不更改原有助手交互规则来迎合旧用例 |
| 相关提交 | 本条所在提交；远程基线 `b54dcaf`，本地来源 `75da5f1`、`03e02ac` |
| 状态 | 有效 |

## 100 个体均匀与田口正交初始化对照

| 字段 | 内容 |
| --- | --- |
| 记录日期 | 2026-10-22 |
| 实验名 | Population initialization: Gaussian, uniform and Taguchi |
| 目的 | 实现普通均匀采样与田口式正交初始化；把默认种群从 40 增至 100，并区分种群规模与初始化方法的影响 |
| 入口 | `python -m experiments.compare_initialization --output-dir outputs/initialization_comparison_20261022`；`python -m experiments.plot_initialization_comparison outputs/initialization_comparison_20261022`；完整 pytest、前端测试与生产构建；`experiments/agent_eval.py` 的两个新增参数边界用例 |
| 关键配置 | 当前分支基线 `e10ac1f`；只读使用 `scenes/cangnan` 的 1800×1800 标准产物，77×51.5 m 足迹，山体和农田允许，无手绘约束、无进货原点、关闭需求点目标，四连通、高程权重 1。四组为高斯 40、高斯 100、均匀 100、田口 100；每组使用相同 seed：123、456、789、1011、1213、1415、1617、1819、2021、2223。全部 90 代、8 步 Adam 引导、学习率 0.05、变异步长 1，末 30 代收至 0.2，其余配置完全相同；seed 内轮换组别顺序。RTX 4090，PyTorch 2.11.0+cu126 |
| 评价口径 | 三种 100 个体方法演化评价预算相同，均为 9,100；40 个体为 3,640，不能将增加种群视为等预算收益。距离场只建一次，耗时 4.293 s，不计入搜索耗时；CUDA/优化器先预热。搜索计时包括初始化、引导、演化及最终复评，阶段导出和作图在计时外。合并全部最终可行前沿得到 27 个唯一经验非支配参考点，统一 ideal/nadir 归一化，每维参考点 1.1，计算 HV 与 IGD+；空间覆盖使用 100 m 格占据数，不是全局可行域覆盖率 |
| 输出目录 | 正式 `outputs/initialization_comparison_20261022/`，含输入与源码 SHA256、完整配置、每次引导前/后及最终 CSV、`reference_front.csv`、`runs.csv`、`paired_comparison.csv`、`summary.json`、`metrics.png`、`positions_seed123.png`。两代流程预检在 `outputs/initialization_comparison_smoke_20261022/`；测试 JUnit 在 `outputs/initialization_comparison_tests_20261022/full.xml`；助手评测在 `outputs/agent_eval/initialization-parameters-20261022/`。这些本机输出不加入提交 |
| 主要结果 | 40/40 次搜索完成，最终种群全部可行。田口相对均匀平均 HV 高 0.58%，均匀相对田口平均 IGD+ 低 6.31%；按同 seed 配对，两项指标均各胜 5 次，未见稳定赢家。田口的初始位置覆盖更均衡，但不保证演化后的质量优势。默认采用 100 个体、均匀初始化，保留田口及旧高斯的显式配置。单独比较高斯 40→100：平均 HV 提升 2.39%，IGD+ 降低 11.89%，搜索耗时增至 4.33 倍。结论只覆盖本场景和本轮配置，不证明全局最优 |
| 初始化与引导 | 100 个体高斯、均匀、田口的初始 100 m 格占据数分别为 76.5、87.2、100.0；引导后为 68.4、79.6、92.5。初始可行率均值分别为 33.5%、43.7%、47.5%，引导后为 60.8%、65.2%、70.6%；最终前沿占据格数均值为 8.5、8.2、7.9，说明初始化分散程度不等于最终前沿空间覆盖 |
| 验证 | 完整 pytest **358 passed**，无失败或跳过，含三种初始化的真实 CUDA 小场景搜索；前端 `test:problem-snapshot` 与生产构建通过；新增助手参数边界实模型评测 **2/2** 通过。正式运行的全部配置逐项核对，仅 seed、种群和初始化变化；每次引导前、引导后和最终数量均与配置一致，输入与算法源码哈希保持不变。静态图已生成并检查，全程未打开浏览器。已核对过期文件，本轮未删除原始数据或有效产物 |
| 相关提交 | 本条所在提交；实验基线 `e10ac1f`，运行时未提交的算法源码以 manifest 中 SHA256 标识 |
| 状态 | 有效 |

以下为 10 个 seed 的均值 ± 样本标准差，搜索时间单位为秒。HV 越大越好，IGD+ 越小越好。

| 初始化 | 种群 | HV | IGD+ | 搜索耗时 |
| --- | --- | --- | --- | --- |
| 高斯（旧方法） | 40 | 1.185897 ± 0.032439 | 0.071663 ± 0.025050 | 3.310 ± 0.046 |
| 高斯（旧方法） | 100 | 1.214268 ± 0.024833 | 0.063141 ± 0.019207 | 14.328 ± 0.181 |
| 普通均匀 | 100 | 1.219342 ± 0.035597 | 0.055819 ± 0.025691 | 14.300 ± 0.293 |
| 田口正交 | 100 | 1.226363 ± 0.036609 | 0.059580 ± 0.023143 | 14.183 ± 0.154 |

## 初始化改进合入 GitHub master 前验收

| 字段 | 内容 |
| --- | --- |
| 记录日期 | 2026-10-22 |
| 实验名 | Initialization and remote partitioned-search integration acceptance |
| 目的 | 推送初始化改进 `1928965` 前合并远程 `ed9b331` 的矩形分区并行搜索，验证参数选择、种群默认值和有界 pose 流程共同工作 |
| 入口 | 完整 `pytest -q`；前端 `test:problem-snapshot` 与 `build`；`python -m experiments.compare_initialization --seeds 123 --output-dir outputs/initialization_push_validation_20261022/scene_comparison` |
| 关键配置 | 保留远程 `site.partitioned_guided_search` 插件和 pose bounds 传递；每个分区继承初始化方式与种群大小。新增三种初始化在有界和无界搜索范围下的 CUDA 组合回归。真实苍南场景复跑高斯 40、高斯 100、均匀 100、田口 100，全部 seed 123、90 代、8 步引导，其余配置与上一条正式对照实验一致；不重跑 10 seed 研究，也不修改其原始产物 |
| 输出目录 | `outputs/initialization_push_validation_20261022/`：完整测试 `full.xml`，四组真实场景结果 `scene_comparison/`，逐组等价性核对 `equivalence.json`；本机验收输出不加入提交 |
| 主要结果 | 完整 pytest **373 passed**，无失败或跳过；前端测试与生产构建通过。四组真实搜索全部完成，共 340 个最终个体全部可行。每组的 `initial.csv`、`guided.csv`、`solutions.csv`、`pareto_solutions.csv` 共 16 个文件与合并前 seed 123 的产物逐字节相等；场景输入哈希保持不变。三种初始化均通过分区边界内的实际 CUDA 引导与演化回归。助手文档保留初始化参数限制及远程分区调用边界，无冲突标记；已核对过期产物，本轮未删除原始数据或有效输出 |
| 相关提交 | 本条所在合并提交；本地初始化 `1928965`，远程基线 `ed9b331` |
| 状态 | 有效 |

## 移除演化结束后的局部微调验收

| 字段 | 内容 |
| --- | --- |
| 记录日期 | 2026-10-22 |
| 实验名 | Remove post-evolution local polish |
| 目的 | 按用户要求终止学习率研究，移除演化结束后的梯度、邻居与混合方向微调，最终种群直接输出；保留前期梯度引导和演化中的变异步长递减 |
| 入口 | 完整 `pytest -q`；`python -m experiments.compare_initialization --seeds 123 --output-dir outputs/remove_local_polish_acceptance_20261022` |
| 关键配置 | 基线 `e6e0d87`；删除 `local_polish` 及其专用辅助函数、搜索调用，以及 `local_steps`、`local_lr`、`local_lr_end`、`local_beta`、`local_mode` 五个配置字段。苍南 1800×1800，77×51.5 m，无原点、关闭需求点目标、四连通，seed 123；复跑高斯 40、高斯 100、均匀 100、田口 100，均为 90 代、前期 8 步 Adam 引导，末 30 代变异步长收至 0.2 |
| 输出目录 | `outputs/remove_local_polish_tests_20261022/full.xml`；`outputs/remove_local_polish_acceptance_20261022/`，含 `removal_equivalence.json`。本机验收产物不加入提交 |
| 主要结果 | 完整 pytest **370 passed**，无失败或跳过。删除 3 个仅针对已移除算子的测试；在三种初始化 × 有/无分区边界的 6 组实际 CUDA 搜索中追加断言，返回的全部 raw pose 与演化选择终点逐位相等。真实场景四组均完成，共 340 个最终个体全部可行；16 个初始化、引导后、最终种群与 Pareto CSV 文件均与此前 seed 123 结果逐字节相等，输入哈希不变。初始化模块、前期引导及分区搜索保持通过 |
| 取消处理 | 未完成的学习率研究已停止，原始诊断和源码快照以 `CANCELLED.json` 标记保留，列于下方存疑产物，不形成正式研究结论；撤销了本轮尚未提交的研究脚本、测试和文档入口。已核对过期文件，未删除原始数据或已有有效实验产物 |
| 相关提交 | 本条所在提交；验收基线 `e6e0d87` |
| 状态 | 有效 |

## 张量 NSGA-II 定稿前验证（由最终对照替代）

| 字段 | 内容 |
| --- | --- |
| 记录日期 | 2026-10-22 |
| 实验名 | Tensor NSGA-II preliminary implementation checks |
| 目的 | 定位旧版逐对排序瓶颈，核对第一版张量算子与精确建模口径；此阶段的性能数字由下方最终源码对照替代 |
| 入口 | `experiments/compare_tensor_nsga2.py`；`outputs/tensor_nsga2_comparison_20261022/validate_reports.py` |
| 关键配置 | 基线 `6740ce9`，苍南 1800×1800，77×51.5 m，uniform，90 代、8 步 Adam、末 30 代变异步长收至 0.2，四连通、高程权重 1、无原点、关闭需求目标。预检用 seed 123，对照旧版 100 与张量版 100/400/1000；随后 10 seed 比较旧版 100 和张量版 100/400/1000/1600，共 50 次搜索 |
| 输出目录 | `outputs/tensor_nsga2_pilot_20261022/`（含旧版 cProfile）；`outputs/tensor_nsga2_comparison_20261022/`（含 50 次 CSV 与精确复核摘要）；起始源码和配置备份为 `outputs/tensorization_20261022/` |
| 主要结果 | 旧版带 cProfile 的 23.681 s 中，181 次非支配排序累计 20.099 s，说明逐对支配比较是主要瓶颈。第一轮单 seed 的旧版 100 为 13.528 s，张量版 100/400/1000 为 0.926/2.229/5.166 s。中间 50 次搜索均完成，32000 个最终个体全部可行；32000 个最终位姿与另一批 1000 个未经引导的随机位姿，目标值、随机位姿违例和可行性与原评价严格相等，最大绝对差为 0；随机位姿有 465 个可行、133 个进站不可达 |
| 替代原因 | 定稿时把批量足迹几何与禁止格计数按模块职责分开，并补充静态掩膜校验。最终源码重新跑完整对照，以最终条目作为性能与质量结论；本条产物保留为布局整理前后的逐行回归输入，不删除原始数据或已有有效产物 |
| 相关提交 | 本条所在提交；旧版对照 `6740ce9` |
| 状态 | 作废 |

## 张量化 NSGA-II 与大种群正式对照

| 字段 | 内容 |
| --- | --- |
| 记录日期 | 2026-10-22 |
| 实验名 | Tensor NSGA-II final runtime and front-quality comparison |
| 目的 | 将选择、算术交叉、高斯变异、约束非支配分层、拥挤距离和环境选择改为 PyTorch 批量运算，验证更大种群能否在旧版搜索时间内改善搜索质量 |
| 入口 | `python -m experiments.compare_tensor_nsga2 --output-dir outputs/tensor_nsga2_final_20261022 --baseline-ref 6740ce9 --seeds 123 456 789 1011 1213 1415 1617 1819 2021 2223 --populations 100 400 1000 1600`；`outputs/tensor_nsga2_final_20261022/validate_reports.py`；完整 `pytest -q` |
| 关键配置 | 基线 `6740ce9`，苍南 1800×1800，足迹 77×51.5 m，uniform，90 代、8 步 Adam、学习率 0.05，变异步长 1、末 30 代降至 0.2；四连通、高程权重 1、无原点、关闭需求目标、无手绘范围、山体和农田允许。旧版 100；张量版 100/400/1000/1600；10 个共同 seed，seed 内轮换组别运行顺序，评价批大小 256。RTX 4090，PyTorch 2.11.0+cu126。前期引导和初始化沿用原实现，无演化后局部微调 |
| 评价口径 | 只建一次共同距离场，建场耗时 4.311 s，单独记录。各组第一次完整调用单独保存在 manifest，正式均值取预热后的完整搜索（初始化、引导、演化、最终报告）；CSV 写入和质量汇总不计时。张量版采用独立 torch Generator，旧版采用 NumPy 随机流，不承诺同 seed 与旧版逐代轨迹相等。合并全部最终可行前沿得到 46 个唯一经验参考点，统一 ideal/nadir 归一化、每维参考点 1.1，计算 HV/IGD+；大种群有更多评价预算，不称等评价次数收益 |
| 输出目录 | `outputs/tensor_nsga2_final_20261022/`，含输入/源码 SHA256、旧版源码快照、完整配置、50 份最终 CSV、共同参考前沿、`runs.csv`、`summary.json`、`paired_summary.json`、`evaluation_validation.json` 和 `layout_equivalence.json`。本机输出不加入 Git |
| 主要结果 | 50/50 次搜索完成，32000 个最终个体全部可行。相同 100 个体平均从 13.873 s 降至 0.979 s，约 14.17 倍加速。1000 个体平均 5.411 s，HV 比旧版 100 高 8.35%，IGD+ 低 71.68%；1600 个体平均 8.501 s，HV 高 9.33%，IGD+ 低 78.04%，种群扩大 16 倍而平均用时减少 38.72%。1600 最慢 8.873 s 仍低于旧版 100 最快 13.422 s。1600 的两项质量指标按同 seed 各胜 9/10；1000 的 HV 胜 10/10、IGD+ 胜 9/10。100 个体两项各胜 5/10，不把随机流切换解释为质量提升 |
| 验证 | 完整 CUDA pytest **390 passed**，无失败或跳过。独立标量参考覆盖支配、rank、拥挤距离与选择，固定随机输入核对交叉/变异，检查 seed 复现。合成图覆盖旋转足迹、越界、零跨度、相同违例、四/八连通、道路分量与 5 cm 末段。另以最终源码复核 32000 个最终位姿与 1000 个未经引导的随机位姿，目标最大绝对差均为 0，可行性与随机位姿违例不一致数均为 0；随机样本中 465 个可行、133 个进站不可达。50 份最终方案 CSV 与模块职责整理前逐字节相等；输入哈希和最终运行源码哈希不变 |
| 实现边界 | 种群、演化算子和普通格精确评价驻留设备；足迹评价按批处理。连续道路接触点保留小批 CPU 精确查询，默认关闭的自适应 HV 监测仍用 CPU，前沿推进有控制同步；不宣称全程序没有 CPU。支配矩阵仍为 O(N²)，结论限定本场景、硬件和配置，不保证任意种群恒定耗时或全局最优。默认种群保持 100，较大规模通过显式 `popsize` 选择；田口仍要求完全平方数。已核对助手知识、文档索引与过期产物，本轮未删除原始输入或有效实验输出 |
| 相关提交 | 本条所在提交；旧版基线 `6740ce9`，运行时未提交的最终源码由 manifest SHA256 标识 |
| 状态 | 有效 |

以下为 10 个 seed 的均值 ± 样本标准差。时间为完整搜索秒数，显存为 `torch.cuda.max_memory_allocated` 的 MiB，不是整卡占用。

| 实现 | 种群 | 搜索耗时 | HV（越大越好） | IGD+（越小越好） | 峰值张量显存 MiB |
| --- | --- | --- | --- | --- | --- |
| 旧版 | 100 | 13.873 ± 0.292 | 1.153258 ± 0.055478 | 0.090504 ± 0.040106 | 152.8 |
| 张量版 | 100 | 0.979 ± 0.074 | 1.156914 ± 0.042620 | 0.090124 ± 0.028677 | 172.5 |
| 张量版 | 400 | 2.436 ± 0.097 | 1.225261 ± 0.020629 | 0.037499 ± 0.015813 | 324.4 |
| 张量版 | 1000 | 5.411 ± 0.206 | 1.249502 ± 0.011067 | 0.025635 ± 0.005908 | 670.4 |
| 张量版 | 1600 | 8.501 ± 0.211 | 1.260801 ± 0.011410 | 0.019873 ± 0.005195 | 1017.1 |

## 可选择演化后端与无 CUDA 自动回退验收

| 字段 | 内容 |
| --- | --- |
| 记录日期 | 2026-10-22 |
| 实验名 | Selectable tensor/NumPy evolution and complete CPU fallback |
| 目的 | 将张量化与原版演化分别模块化，默认选择张量版，允许显式选择原版；没有可用 CUDA 时完整使用 NumPy 演化和 CPU 评价/Adam，不改变算法参数 |
| 入口 | 完整 `pytest -q`；`tests/test_evolution_backends.py` 和模型测试在 `CUDA_VISIBLE_DEVICES=` 的独立进程；`python -m experiments.validate_evolution_backends --output-dir outputs/evolution_backend_validation_20261022/gpu --reference-dir outputs/tensor_nsga2_final_20261022`；`CUDA_VISIBLE_DEVICES= OMP_NUM_THREADS=4 python -m experiments.validate_evolution_backends --output-dir outputs/evolution_backend_validation_20261022/no_gpu` |
| 关键配置 | 基线 `64404f2`，原版 NumPy 算子来自 `6740ce9`。苍南 1800×1800，足迹 77×51.5 m、uniform、种群 100、90 代、前期 8 步 Adam、学习率 0.05，变异步长 1、末 30 代收到 0.2，seed 123；四连通、高程权重 1、无原点、关闭需求目标。GPU 与完全隐藏 CUDA 两种环境分别请求 `tensor` 与 `numpy`；请求设备仍为默认 `cuda`。PyTorch 2.11.0+cu126，GPU 为 RTX 4090；验收进程 `OMP_NUM_THREADS=4`。本轮记录冷启动完整调用，不据此重算此前预热性能结论 |
| 输出目录 | `outputs/evolution_backend_validation_20261022/`：`full.xml`、`no_gpu_tests.xml`、`cpu_model_tests.xml`；`gpu/` 和 `no_gpu/` 下的输入/源码哈希、完整配置、两份最终 CSV、运行摘要与精确复评结果。本机产物不加入 Git |
| 主要结果 | GPU 环境正确分别运行 `tensor` 和 `numpy`，实际评价设备均为 `cuda:0`；两份 CSV 分别与模块化前对应的 seed 123、100 个体结果逐字节相等。隐藏 CUDA 环境真实检测为不可用，两种请求均完成 NumPy/CPU 搜索；保留完整 100 个体、90 代和 8 步引导，二者最终 CSV 逐字节相等。4 次真实搜索共 400 个最终个体，全部可行；同设备方案重算的全部目标最大绝对差均为 0，输入和运行源码哈希不变。GPU 两次完整调用约 1.965/13.520 s，CPU 自动/显式原版约 20.491/19.627 s，仅为本轮功能验收的观测时间。验收后仅清理 NumPy 模块末尾多余空行，AST 严格相同，原始源码快照与提交版哈希已追加到 manifest |
| 验证 | 完整 CUDA 环境 pytest **422 passed**，无失败或跳过。CUDA 隐藏的后端/完整任务回归 **23 passed**（显式排除 3 个 GPU 组合），另有 CPU soft 模型/解码/非法输入 **6 passed**（仅选择 CPU 组合）。原版固定 seed 17 的 8 个体、4 代结果与 `6740ce9` 严格相等。三种初始化 × 有/无分区边界的 CPU 搜索保留梯度引导、精确报告和 seed 复现；CPU/CUDA 评价在数值容差内一致。实际临时任务写出标准 CSV、图件和摘要；矩形分区继承实际后端及设备元数据 |
| 实现与边界 | `evolution_backend` 接受 `tensor`（默认）或 `numpy`；`evolution.py` 统一分派，`tensor_nsga2.py` 与 `numpy_nsga2.py` 分别维护算子，两个评价装配共用模型公式。引导任务和方案重算在创建场景张量前解析设备；CPU soft forward/backward 正常执行。显式 CPU 也选择 NumPy，GPU 上显式 NumPy仍可用 CUDA 评价。后期局部微调保持移除；没有静默降种群、代数或跳过引导，也不以 OOM/算法错误触发回退。其他研究算法的 CUDA 入口规则保持不变。已同步助手参数边界、权威文档和索引，并核对过期文件；本轮未删除原始输入或有效实验产物 |
| 相关提交 | 本条所在提交；模块化前基线 `64404f2`，原版算子 `6740ce9` |
| 状态 | 有效 |

## 道路 Voronoi 分块 CUDA 构建与 9 km 压力验收

| 字段 | 内容 |
| --- | --- |
| 记录日期 | 2026-10-22 |
| 实验名 | Exact CUDA segment Voronoi with bounded memory |
| 目的 | 加速道路 Voronoi 构建，保持原版逐格最近连续线段编号和等距规则，验证 9000×9000 的时间、显存及主机内存，并排查后续大场景瓶颈 |
| 入口 | `python -m experiments.compare_road_voronoi --output-dir outputs/road_voronoi_tensor_acceptance_20261022 --repeats 3 --threads 64 --product-config config/default_config.json`；完整 `pytest -q`；隐藏 CUDA 后运行 `tests/test_road_voronoi.py tests/test_traffic_topology.py`；输出目录中的 `measure_process_memory.py` |
| 关键配置 | CPU 原版来自 `a4e4f4a:data_tools/traffic_tool.py`，原函数体和装饰器 AST 与现 CPU 模块一致。Intel Xeon Platinum 8468，Numba 64 线程；RTX 4090，PyTorch 2.11.0+cu126，Triton 3.6.0。1 m 栅格，GPU 像素块 1048576，线段归约块 128。原始苍南为 1800×1800、859 段；9 km 稀疏压力场将坐标乘 5；密集压力场将原道路平移为 5×5 份，21475 段。两种 9 km 输入均为明确构造的压力场景，不是新增真实区域数据 |
| 评价口径 | 每场景 CPU/GPU 各 3 次，首次配对后轮换运行顺序；表中为后两次的中位数。计时包含完整标签分配、距离计算、归约和 GPU 到 CPU 拷贝；不含设备初始化、磁盘 I/O、逐格比较和哈希。首次调用另存，原场景 CPU/GPU 首次测得 1.427/0.466 s，包含各自尚未缓存的导入/JIT，但不声称都是清空编译缓存后的冷启动。所有标签按 int64 完整逐格比较，并核对 SHA256，不使用误差容差或抽样代替 |
| 输出目录 | `outputs/road_voronoi_tensor_acceptance_20261022/`：原 CPU 源码快照、运行时实验脚本快照、输入与源码哈希、18 次运行记录、`summary.json`、`product_validation.json`、`memory_validation.json`、完整/无 GPU pytest XML，及真实 GeoJSON 重建得到的 CPU/auto 两组道路文件。`portable-launcher-smoke/` 验证公开脚本去除本机 RTK 命令包装后直接调用系统 Git/NVIDIA 工具；AST 确认只改这两处包装，三个核心模块哈希与正式计时一致。本机产物不加入 Git |
| 主要结果 | 18/18 次完整构建完成，每场景所有 CPU/GPU 结果的 SHA256 相同，逐格编号不一致数全部为 0。9 km、859 段从 3.872 s 降至 0.422 s，约 9.17 倍；保持道路密度的 21475 段从 67.775 s 降至 4.139 s，约 16.38 倍。真实 GeoJSON 的投影、拓扑简化、保存和重读同样通过；`auto` 实际使用 CUDA，线段数组与已有苍南产物严格一致 |
| 内存 | 密集场景张量峰值 8,732,672 字节（8.33 MiB），PyTorch 保留峰值 22 MiB。独立进程运行期间 NVIDIA 采样 64 次，观察到的进程显存峰值 408 MiB，含 CUDA 上下文；采样间隔为 50 ms 加命令开销，不作为瞬时显存峰值的严格上界。单幅主机输出 648,000,000 字节（617.98 MiB）；独立 GPU 构建进程 RSS 高水位约 1.29 GiB，CPU/GPU 对照进程同时保留两幅标签，RSS 高水位约 2.05 GiB。独立显存验收输出哈希也与原 CPU 密集场景一致 |
| 验证 | 原基线完整 pytest **449 passed**；整合最新远程 `e190738` 的道路退距和 10 km 上限后，补齐演化后端合成测试场景显式 landuse，完整 pytest **466 passed**，无失败或跳过。原基线真实隐藏 CUDA 后 **25 passed, 11 skipped**；整合后连同演化回退再验收 **48 passed, 11 skipped, 3 deselected**，跳过和显式排除项均为 GPU 用例。小图回归覆盖 NumPy 双轴分块、所有线段块大小、像素尾块、非整数分辨率、共享端点、跨线段块等距、9 km 坐标近等距、显存随块而非全图大小增长、非法输入、无 CUDA/无 Triton 回退、落盘数组与 metadata |
| 后续瓶颈 | 按现代码 dtype 的静态核算见 `markdown/MODELING_MODULE_SUMMARY.md`「大场景的后续瓶颈」。优先处理 Gate×全部道路的 float64 全量广播，再评估加权 Dijkstra、全图张量重复、缓存容量与全量加载/校验，以及新加入的道路退距 CPU 距离变换；NSGA-II 另受种群平方支配矩阵影响。本次未运行完整 9 km 选址流程，不把 Voronoi 通过解释为全链路可用 |
| 实现与同步 | CPU/CUDA 分模块，默认 `auto`，无 CUDA/Triton 回 CPU，显式 CUDA 缺失时报错；分块上限、设备及后端均可配置，三个数据入口一致传参。使用 float32 原运算顺序、正确舍入除法并关闭乘加融合，保留最小编号平局规则，不降分辨率、不删道路、不改简化。已同步数据、建模、测试和代码地图文档，并按 `AGENT_MODULE.md` 核对内部助手边界；本次不新增地图操作。已核对过期产物，本轮未删除原始输入或有效实验输出 |
| 相关提交 | 本条所在提交；CPU 基线 `a4e4f4a`，最终整合基线 `e190738`；三个计时核心模块在整合前后哈希一致，正式运行源码与最终源码哈希及等价性核对保存在 manifest |
| 状态 | 有效 |

以下均为完整 Voronoi 标签构建的预热时间，不包含输入读取、道路简化或文件写入。

| 场景 | 栅格 | 线段数 | CPU 秒 | CUDA 秒 | 加速比 | 逐格编号不一致数 |
| --- | --- | --- | --- | --- | --- | --- |
| 原始苍南 | 1800×1800 | 859 | 0.2023 | 0.0205 | 9.87 | 0 |
| 坐标放大压力场 | 9000×9000 | 859 | 3.8725 | 0.4225 | 9.17 | 0 |
| 5×5 平铺压力场 | 9000×9000 | 21475 | 67.7751 | 4.1388 | 16.38 | 0 |

## 引导搜索实际 GPU/CPU 执行核验与阶段显示

| 字段 | 内容 |
| --- | --- |
| 记录日期 | 2026-10-22 |
| 实验名 | Actual NSGA-II execution visibility |
| 目的 | 核验用户最近一轮 10000 个体是否实际使用 CUDA，并在运行消息中区分实际演化/评价设备和 CPU 建场、初始化、演化、最终报告与文件输出 |
| 入口 | 只读 `GET /api/v1/jobs/d06a87d7-7f74-4e8d-8e0b-72b13591443c`；读取 `outputs/site-20261022-215208/normalization.json` 与 `run_summary.json`；完整 `pytest -q`；后端聚焦回归与隐藏 CUDA 回归；`frontend/` 下 `npm run test:problem-snapshot`、`npm run build` |
| 关键配置 | 用户已完成任务 `site-20261022-215208`，实际种群 10000、90 代、uniform、seed 123、请求和实际演化后端均为 tensor、评价设备 cuda:0、无回退。GPU 进程为本仓库 8010 端口的 Uvicorn/内置 Worker，显卡为 RTX 4090。新增设备描述按已解析的实际设备生成，不依据请求默认值或 CUDA 可用性猜测 |
| 输出目录 | `outputs/execution_visibility_20261022/`：`observed_job.json` 保留任务身份、实际配置、结果摘要及原 normalization 文件哈希；`full.xml`、`focused.xml`、`no_gpu.xml` 保留回归结果。本机产物不加入 Git |
| 主要结果 | 真实任务已成功完成，10000 个方案全部可行，最终 Pareto 方案 7 个；元数据确认 tensor/cuda:0，确实采用 GPU 张量演化。任务创建至完成约 199.58 s，包含全部前后处理，不当作纯演化计时。核验时该任务已结束，API 进程仍保留约 8564 MiB 显存，而瞬时 GPU 利用率为 0%，因此这两个读数不能单独证明或否定当时的 GPU 计算 |
| 实现 | `evolution.describe_evolution_runtime` 区分 GPU 张量演化、CPU NumPy 演化配 GPU 评价、完整 CPU。`GuidedSearch` 在初始化前、每代完成后和最终报告前发送含设备描述的消息，并将 `execution_description` 保存到 normalization。任务装配在读场景和 CPU 距离场阶段即显示设备配置；分区汇总保留该字段；输出阶段明确为 CPU 图件/文件处理。现有地图工作栏与运行页直接展示消息，阶段名称为中文；后端日志同时记录实际设备、种群和代数 |
| 验证 | 完整 CUDA 环境 pytest **468 passed**；并行功能合并到 `b26fcfe` 后最终完整回归 **471 passed**，均无失败或跳过。最终文案与阶段调整后聚焦回归 **49 passed**。真实隐藏 CUDA 的演化回退回归 **25 passed, 3 deselected**，显式排除三项 GPU 专用组合。覆盖有 GPU 时显式 CPU 不误报、真实 CUDA tensor/NumPy 区分、三种初始化、进度单调、报告阶段、消息与保存元数据一致、带/不带 reporter 的 CPU 搜索结果严格相同。前端原生断言及完整构建均通过 |
| 边界 | 本次不改变种群、随机流、交叉变异、梯度引导或停止条件，不加入早停，也未据此判断 10000 个体主要慢在何处。现有 API 没有自动重载，新的消息在后端下次重启后加载；已完成任务保留原消息。早停策略需另行做质量/总耗时对照，不能把已有 CPU 递归 HV 步长控制直接当作早停 |
| 同步 | 已同步运行显示权威文档、算法元数据口径、测试策略与内部助手知识边界；不新增 Agent 操作。保留工作区原有种群默认值等并行修改，提交仅包含本次设备显示。已核对过期产物，未删除原始数据或有效实验输出 |
| 相关提交 | 本条所在提交；核验时本地已提交基线 `eec1ad6`，最终验证基线 `b26fcfe`；实际已完成任务的配置和证据以保存的原文件哈希为准 |
| 状态 | 有效 |

## 最新修改发布前回归验收

| 字段 | 内容 |
| --- | --- |
| 记录日期 | 2026-10-22 |
| 实验名 | GitHub publication regression for current changes |
| 目的 | 在推送前核对未同步的 Voronoi CUDA 加速、实际设备/阶段显示，以及工作区已有的 10000 个体默认值和依赖文件拆分，修正遗漏的测试文档 |
| 入口 | 完整 `pytest -q`；`CUDA_VISIBLE_DEVICES= OMP_NUM_THREADS=4 pytest -q tests/test_evolution_backends.py -k 'not test_cuda'`；`frontend/` 下 `npm run test:problem-snapshot`、`npm run build`；`python -m pip check`；Conda 环境解析与依赖声明比对 |
| 关键配置 | 发布前基线 `d279bd8`，远程 `972c017`；默认种群 10000、uniform、90 代、tensor 优先，评价批次 256。测试环境为 PyTorch 2.11.0+cu126、RTX 4090；完整测试显式使用 CUDA，另一个独立进程完全隐藏 CUDA。测试使用各自的小型显式配置，不把 pytest 计时当作 10000 个体性能实验 |
| 输出目录 | `outputs/github_publish_validation_20261022/`：`full.xml`、最终 `final.xml`、`no_gpu.xml`、`dependency_validation.json`、`manifest.json`，以及未发送给外部模型的六条聚焦助手评测输入。本机产物不加入 Git |
| 主要结果 | 最终完整回归 **472 passed**，无失败或跳过；隐藏 CUDA 回退 **25 passed, 3 deselected**，排除项均为 GPU 专用测试。前端原生断言和生产构建通过。新增 10000 个体正交表两两组合全覆盖回归通过；项目 JSON、dataclass、插件和助手说明的默认种群一致。Conda 能解析根目录 `requirements.txt` 引用，拆分保留原有全部 20 项普通 pip 直接依赖，当前验证环境全部已安装且满足约束，`pip check` 无损坏依赖；未重新安装环境 |
| 助手同步与边界 | 更新默认种群事实并新增拒绝覆盖默认值的评测用例；完整测试中的本地脚本模型及助手同步回归通过。六条聚焦外部模型评测的执行请求被自动审批拒绝，原因是没有明确授权将评测数据发送至外部模型；没有发送数据，也未将本地回归解释为真实模型语义评测。既有性能与精确一致性结论仍以各自实验条目为准，本次不重复大场景计时、不加入早停、不重启现有服务 |
| 文档与产物 | 同步测试策略中的旧默认值和依赖入口，核对算法、运行指南、代码地图及助手知识；已核对过期文件，未删除原始数据或有效实验产物 |
| 相关提交 | 本条所在提交；待一同发布的功能提交 `25dbf1e`、`eec1ad6`、`d279bd8`，以及整合提交 `b26fcfe` |
| 状态 | 有效 |

## 约束域内初始化快速验收

| 字段 | 内容 |
| --- | --- |
| 记录日期 | 2026-10-22 |
| 实验名 | Initial centers inside feasible polygons and outside exclusions |
| 目的 | 修正全场景撒点后再判违例的初始化方式，直接在当前允许域内生成中心点，并验证前期引导不会把演化起始种群中心推到圈外 |
| 入口 | `pytest -q tests/test_constrained_initialization.py tests/test_initialization.py tests/test_site_plugin_schema.py tests/test_agent_sync.py` |
| 关键配置 | 基线 `4ee1b93`。合成 64×64、1 m 场景，矩形尺寸 4×4 m；每个大样本用例显式指定种群 10000、seed 123、引导 0 步，不依赖工作区默认种群。三种请求方式分别覆盖凹多边形加内禁区、两个分离三角形、仅禁区和半米见方的小可行域；另测非整数分区边界、空域、部分格子的面积权重、CPU/CUDA 实际解码和 8 步刻意朝圈外推动的 Adam 更新。CUDA 为 RTX 4090 |
| 输出目录 | `outputs/constrained_initialization_20261022/`：`quick.xml`、最终 `quick_final.xml` 和 `manifest.json`。本机验证产物不加入 Git |
| 主要结果 | 最终 **50 passed**，约 **2.96 s**，无失败或跳过；其中初始化与原始采样检查 **37 项**。12 组 CPU 大样本与一组 CUDA 大样本均生成完整 10000 个中心点，硬格违例和独立 Shapely 多边形圈外/禁区内检查均为零；相同 seed 严格复现。受约束的高斯/田口请求实际输出与同 seed 均匀采样相同；无约束矩形仍保留原田口正交序列。非整数分区不越界，空域明确报错，不用域外点补齐；强制大步长的 8 步引导逐步及结束后仍全部保持允许中心 |
| 装配与记录 | 表单原始多边形进入 context，避免只按 `all_touched` 栅格接纳画线外的边缘点；实际初始化方式、请求方式和切换原因写入结果元数据及进度。分区清单记录各分区实际方式；历史三方法比较在实际将改用均匀时于搜索前拒绝运行，防止错误标记田口结果 |
| 范围 | 仅验证中心点初始化与前期引导，不运行演化、不比较优化质量或完整任务耗时。旋转建筑完整足迹和进站可达性仍由既有硬约束评价，后续交叉变异仍可产生不可行个体。测试通过后只同步记录；没有重启服务，也未修改工作区并行调整的默认种群 |
| 文档与同步 | 已同步算法、建模、测试策略、README、代码地图及内部助手知识；不新增助手编辑操作。已核对过期产物，未删除原始数据或有效实验输出 |
| 相关提交 | 本条所在提交；初始化修正基线 `4ee1b93`；并行的种群默认值修改不纳入本次提交 |
| 状态 | 有效 |

## 种群与代数预算快速对照及显存分块

| 字段 | 内容 |
| --- | --- |
| 记录日期 | 2026-10-23 |
| 实验名 | Population/generation budget quick comparison |
| 目的 | 看扩大种群、减少代数能否缩短求解时间而不降低前沿质量；为 50000 以上种群去掉显存瓶颈 |
| 入口 | `outputs/population_budget_20261023/quick_arm.py`（单个配置）、`hv_igd.py`（共同参考前沿下的 HV/IGD+）、`profile_stages.py` 与 `profile_eval_batch.py`（分阶段计时） |
| 关键配置 | 苍南场景，seed 123，uniform 初始化，tensor 后端，RTX 4090。配置写作“种群×代数×末段退火代数”，其余参数取 `config/default_config.json` |
| 输出目录 | `outputs/population_budget_20261023/`，每个配置一个 `arm-*` 目录，含 `front.npy` 与 `summary.json`。本机产物不加入 Git |
| 主要结果 | 10000×90×30：55 s，HV 1.2665，IGD+ 0.0072；30000×40×15：91 s，1.2739，0.0054；20000×30×10：43 s，1.2458，0.0146；10000×50×17：33 s，1.2512，0.0112；10000×50×30：33 s，1.2541，0.0100。参考前沿由五组合并得到。少代数省时约 40%，但 HV/IGD+ 明显变差；用户决定保留 10000×90×30 |
| 显存 | 原实现在 50000 时 OOM（N×N 支配矩阵、整批引导 Adam、整批最终报告）。改为分块非支配计数、`guide_batch_size` 分块引导和 `REPORT_BATCH` 分块报告后，10000 峰值约 4.8 GB；100000 可以运行，但每代约 9 s（排序约 5 s，评价约 4 s），不适合交互演示 |
| 验证 | 完整 pytest **518 passed**；分块排序在极小块与默认块下名次一致，分块引导与整批引导结果一致（atol 1e-6）；前端断言和构建通过 |
| 边界 | 单 seed，只用于决定默认值，不作为算法质量结论；多 seed 预算研究另做 |
| 相关提交 | 本条所在提交 |
| 状态 | 有效 |

## 高德道路 Shapefile 试验替换楠溪江路网

| 字段 | 内容 |
| --- | --- |
| 记录日期 | 2026-10-25 |
| 实验名 | Gaode road-source replacement on the prepared Nanxijiang scene |
| 目的 | 检查用户提供的温州高德道路是否可替换当前 OSM 中心线，并利用已准备场景网格重建道路 Voronoi，避开对缺失原始影像的依赖 |
| 入口 | `python -m experiments.import_road_shapefile`；`PYTHONPATH=. python outputs/gaode_road_evaluation_20261025/validate_trial.py`；本机发布及 API 复核脚本 `outputs/gaode_road_evaluation_20261025/apply_trial.py` |
| 关键配置 | 原始 RAR 为用户提供的 `温州市_gaode_road.rar`，包含一套 UTF-8 PolyLine Shapefile，234712 条记录、1991853 个顶点，PRJ 声明 WGS84。目标为楠溪江 `lat28.246100_lon120.810600_r4.500km_z18_g9000x9000_rb500m` 的 EPSG:3857、9000×9000 已准备网格，显式保留图幅外 500 m 缓冲；排除在建道路、天桥、地道和其他线路。简化容差和 Voronoi 参数来自项目 JSON，本次实际采用 CPU 后端。独立距离抽查 seed 123、256 个格心；旧道路按场景内约 10 m 间距采样 |
| 输出目录 | `outputs/gaode_road_evaluation_20261025/`：源文件检查、两场景初步对齐与拓扑诊断、`nanxijiang_preview/` 完整候选道路 bundle、`trial_validation.json`、`road_comparison.png`、`regression.xml`、`publication_verification.json`。原始 RAR、解包数据和本机产物均不提交到 Git |
| 主要结果 | 500 m 缓冲内纳入 277 条折线部分，简化后 3419 条线段；原 OSM 为 994 条。新路网简化前后连通分量均为 12，实际 RoadNetwork 也为 12；旧路网为 6。新路网包含更多支路和独立路段，不按追求连通而强行合并。新路网简化后总长约 176831.4 m，含图幅外缓冲。旧路网在图幅内 5687 个采样点到高德路网的中位距离 3.0117 m、P90 为 13.2162 m，91.84% 在 15 m 内；这只验证两份数据的空间一致性，不代表测绘精度 |
| Voronoi 核验 | 生成完整 9000×9000、int64 最近线段标签。256 个格心用独立 float64 点到线段距离复算，0.0001 m 容差下无距离违例；2 个近似并列点的标签与独立最小索引不同，最大距离差约 0.00000537 m，不将浮点近似并列误报为米级误差 |
| 发布与保留 | 结束所有已知活动任务核对后暂停本仓库 API，备份并发布道路 bundle，再恢复 API。旧道路备份为 `outputs/scene-road-backups/lat28.246100_lon120.810600_r4.500km_z18_g9000x9000_rb500m/20261025T101417Z-78dc3f4a/`。逐文件 size/mtime 核对非道路文件全部未变，场景 metadata 除道路段外完全一致。网页代理的地图资源和道路线段接口均 HTTP 200，来源 gaode、线段数 3419、场景 ready |
| 验证 | 最终可访问 CUDA 的相关 Python 回归 139 passed，覆盖外部线导入、原道路简化/Voronoi、退距、HaulField、场景、Agent 与助手同步；其中导入新测 9 项。前端生产构建与全部 `test:problem-snapshot` 断言通过。验收同时修复远程可行性预取闭包的可选 scene id 类型错误，并将已固定八连通的报告测试从旧开关断言同步到当前口径 |
| 边界与同步 | 本次只切换楠溪江，其他场景保留原道路。试验入口为本机脚本，网页数据上传仍是永农导入；可借鉴其预览确认流程接入道路上传，但不能把折线直接当禁建面烧录。完整场景重建仍可能恢复登记的原始道路来源。新路网未提供路宽、通行方向或完整桥梁高程层，模型继续沿用已有中心线语义。旧优化结果不自动改写，新的搜索和评价读取新路网。同步数据、建模、前端、运行指南、测试策略、代码地图和助手知识；新增路网导入拒绝/通用道路显示用例，未新增 Agent 操作。核对本轮产物，无原始输入或有效实验目录删除 |
| 相关提交 | 本条所在提交；实施基线 `e5009a9` |
| 状态 | 有效 |

## 道路发布回滚保护与类别字段校验修复

| 字段 | 内容 |
| --- | --- |
| 记录日期 | 2026-10-25 |
| 实验名 | Road bundle rollback failure and class-schema regression |
| 目的 | 修复 `94fa288` 中发布失败后回滚再次失败却解除读保护，以及指定排除类别但源文件缺少 `class` 时静默纳入全部道路的问题 |
| 入口 | `python -m pytest -q tests/test_road_import.py tests/test_scene_store.py tests/test_coordinate_scene.py tests/test_traffic_topology.py tests/test_road_voronoi.py tests/test_road_setback.py tests/test_haul_field.py tests/test_v0_plugins.py tests/test_site_plugin_schema.py --disable-warnings --junitxml=outputs/road_publication_fix_20261025/regression.xml`；对正式楠溪江道路做只读 SHA-256 和 metadata 比对 |
| 关键配置 | 3×4 临时合成场景；第二次文件发布注入异常，随后在首次或中途回滚写入再次注入异常；新导入和旧重建入口分别覆盖。SHP/ZIP 将 `class` 改为 `fclass`，分别验证带和不带排除条件的行为。额外覆盖原本缺少 sidecar 的成功回滚，以及候选不完整时拒绝开始发布 |
| 输出目录 | `outputs/road_publication_fix_20261025/`：`regression.xml` 保存相关回归结果，`published_scene_verification.json` 保存正式道路哈希和 metadata 一致性证据。本机验收产物不提交到 Git |
| 主要结果 | 修复前新增聚焦用例为 6 failed、2 passed：两条发布路径的首次/中途回滚失败均删除了保护标记，SHP/ZIP 缺字段时均未报错；无排除条件的两项正常读取通过。修复后完整相关回归 136 passed，无失败或跳过，运行环境可访问 CUDA，已有 CUDA Voronoi/退距检查一并通过 |
| 实现 | 两条入口持有同一场景写锁并调用 `publish_road_bundle`。候选齐全后备份，保护标记记录产品 id、绝对备份路径和原先不存在的文件。只在完整发布或完整回滚后移除标记；二次回滚失败保留标记，并报告发布原因、回滚原因和备份位置。原先不存在的 sidecar 在成功回滚后恢复为不存在。请求类别排除时在遍历要素前检查准确的 `class` 字段，缺字段列出实际字段并报错，不扩展字段映射 |
| 正式数据核对 | 本轮未重建或发布正式场景。楠溪江仍为 gaode、3419 条线段；正式线段 SHA-256 为 `ad41f3f191bbb23dd4fb795b4d661942cdc5611d7b2dad9a330b9863fd4ee181`，正式 Voronoi SHA-256 为 `ec7d8f2797a680ff165415a4a7472e1c409044012d5ddc23ff15144f6068dfdb`，均与原已发布候选完全一致。两份道路 sidecar 与道路 metadata 相同，非道路 metadata 与原道路替换前备份相同，正式场景没有保护标记 |
| 同步与边界 | 更新数据权威文档、运行指南、测试策略和代码地图。仅修复内部发布事务和既有排除参数的输入校验，不新增助手工具或编辑操作；不修改优化算法、前端交互、数据默认参数或完整场景重建的来源选择。原高德试验数据保持有效。核对本轮产物，无原始数据、有效实验或权威文档删除 |
| 相关提交 | 本条所在提交；修复基线 `94fa288` |
| 状态 | 有效 |

## 道路类别、统一数据导入与方案重算修复验收

| 字段 | 内容 |
| --- | --- |
| 记录日期 | 2026-10-25 |
| 实验名 | Unified road/farmland import, access-only roads and declarative pose evaluation |
| 目的 | 实施统一导入与高速接入计划，连同其依赖的单方案删除、手动添加及重算修复；区分进站接入与沿路运输，防止约束或数据版本变化后指标过期 |
| 入口 | `python -m experiments.migrate_road_kinds`；`python -m experiments.verify_road_kinds --seed 88231 --samples 512`（楠溪江另做 `--check-gates`）；`python -m pytest tests -q --disable-warnings --junitxml=outputs/road_kinds_migration_20261025/regression.xml`；前端 `npm run test:problem-snapshot`、`npm run build`；浏览器脚本 `outputs/road_kinds_migration_20261025/ui_acceptance.cjs`、`ui_drag_rotate.cjs` |
| 关键配置 | 类别规则、导入缓冲和排除类别及高速建筑退距仅取项目默认 JSON。普通路可接入；匝道、高速地表段和隧道只通行，前两类地表线格阻断新建进站路，隧道不阻断地面。高速退距从中心线起量，网格外近邻也参与边界缓冲；不作为从公路用地外缘起量的法规合规证明。Voronoi 只使用普通路，保留全量线段 id 和 int64 存储 |
| 输出目录 | `outputs/road_kinds_migration_20261025/`：各场景 `int64-products/migration.json`、`acceptance/verification.json` 和 `road_kinds_and_setback.png`，楠溪江另有 `gate_verification.json`；`regression.xml`、`acceptance_summary.json`、`real_rar_preview.json`、`ui-acceptance.json`、`ui-drag-rotate.json` 及 UI 截图。原始购买数据、场景和本机验收产物不提交到 Git |
| 场景迁移 | 苍南：859 普通路；27.54 坐标场景：557 普通路、4 匝道、24 高速地表段；楠溪江：3232 普通路、93 匝道、54 高速地表段、40 隧道。三个场景正式线段文件与迁移前逐字节一致；非道路 metadata 不变，两份道路 sidecar 与场景道路 metadata 一致，发布保护标记均已解除。楠溪江高德来源已复制入场景 `road_source_wgs84.geojson`，不再依赖实验目录 |
| 备份 | 最终发布备份分别为 `outputs/scene-road-backups/cangnan/20261025T114343Z-8f9c1364/`、`outputs/scene-road-backups/lat27.543840_lon120.449097_r0.900km_z18_g1800x1800_rb500m/20261025T114344Z-15f06a04/`、`outputs/scene-road-backups/lat28.246100_lon120.810600_r4.500km_z18_g9000x9000_rb500m/20261025T114347Z-9c879aa1/`。最初生成类别前的旧 bundle 备份及完整路径保留在各场景第一轮 `migration.json` 中 |
| 独立检查 | 每个场景独立抽查 512 个格心，标签均指向普通路。苍南和 27.54 场景距离误差为 0；楠溪江最大约 0.0000002246 m。高速退距与独立 KDTree 栅格距离抽查一致。楠溪江实际距离场有 93579 个候选 Gate，其中 91840 个有效；所有接点道路类别均为普通路，高速或匝道地表格上的 Gate 为 0。最终高速建筑缓冲为 341737 格，包含场景外近邻中心线的影响 |
| 导入与回滚 | 三种上传组合、候选过期、来源保存、完整重建保留、按本场景登记来源恢复 OSM、实时重叠及新 multipart API 均有测试。道路/永农共用备份与发布保护；联合发布失败完整恢复，道路回滚再次失败保持不可读。真实 `温州市_gaode_road.rar` 通过本机 API 道路预览，约 4.66 s，类别数与正式楠溪江一致、线段逐字节一致；未确认发布这次预览 |
| 前端验收 | 真实后端验证手动方案、约束在途变化及改回原值、失败重试、删除后切换档位不复活、JSON 导出、鼠标拖动及旋转后重算和 baseline 对比。201 个合成历史方案用真实后端按 200+1 分批评价；改退距后再次 200+1。联合 ZIP 预览走真实 API；数据版本刷新使用浏览器内确认响应和版本桩，触发另一次 200+1，未用合成数据替换正式场景。高德图例、四个道路绘图层和恢复 OSM 按钮已检查，页面脚本异常为 0；控制台唯一 503 是重试测试主动注入的错误 |
| 回归 | 完整 Python 561 passed，无失败或跳过，包含宿主 CUDA 检查；前端全部测试、TypeScript 编译和生产构建通过。真实浏览器发现动态 `line-dasharray` 不受 MapLibre 支持，已改为四个按类别过滤的静态线型图层。另补场景外道路空栅格化、边界高速退距和重算后回到原 key 的回归 |
| 边界 | 楠溪江登记的原始 DEM、landuse、OSM 和卫星影像当前缺失；完整重建仍需要正式原始输入，改回 OSM 在该文件缺失时明确报错，不借用苍南数据。接口在合成场景已验证恢复与保留。Docker 依赖及 libarchive-tools 已配置，本轮没有构建容器镜像。助手固定用例与说明已更新，外部模型评测因自动审批拒绝发送评测内容而未执行；未绕过审批 |
| 同步与清理 | 同步数据、建模、前端、API 架构、运行、测试、代码地图和助手知识。旧永农专用对话框由统一导入组件替代；没有删除原始输入、有效实验目录或权威文档。API 已保留原环境并在无活动任务时重启，网页可直接使用新功能 |
| 相关提交 | 本条所在提交；实施基线 `1cffbd8` |
| 状态 | 有效 |

## 土地修订重算、接点缓存与直连阻断修复验收

| 字段 | 内容 |
| --- | --- |
| 记录日期 | 2026-10-25 |
| 实验名 | Landuse revision, intrinsic gate validity and direct connector barriers |
| 目的 | 复现并修复 `e937473` 审查中的三个问题：土地修正后沿用旧评价、原点变化重新启用非法接点而丢失缓存、普通路与高速/匝道共格时直连绕过阻断 |
| 入口 | `python -m pytest tests -q --disable-warnings --junitxml=outputs/road_review_fix_20261025/regression.xml`；前端 `npm run test:problem-snapshot`、`npm run build`；本机浏览器脚本 `outputs/road_review_fix_20261025/ui_landuse_revision.cjs` |
| 关键配置 | 临时合成 12×16 网格，普通路与匝道/高速共格，覆盖有无原点和原点移除；独立覆盖永农阻断和隧道地表可通行。土地 API 使用临时 8×9 场景、4×3 建筑。缓存新格式为 `haul-field-elevation-dijkstra-v5-connector-validity`，旧格式首次使用会重新构建 |
| 输出目录 | `outputs/road_review_fix_20261025/`：`regression.xml`、`agent-regression.xml`、`ui-landuse-revision.json`、页面截图、`runtime-jobs.json`、`runtime-restart.json`、`runtime-smoke.json`、`formal_scene_verification.json`。本机产物不提交到 Git |
| 复现与修复 | 修复前新增的 9 项 Python 用例全部失败，前端土地版本用例失败。土地修订计数进入评价 key、请求驱动依赖和过期响应核对；待评价时清除旧目标与可行性。新增 `gate_valid` 保存接点自身合法性，`gate_reachable` 单独表示原点可达子集；缓存保存并校验合法性，重绑原点只计算合法接点。构建与缓存加载共用地表/永农阻断掩膜，两种新建短连接共用阻断检测 |
| 回归 | 完整 Python **577 passed**，无失败或跳过，包含宿主 CUDA；新增 16 项 Python 回归。缓存复用测试禁止调用构建器，并逐数组、评价及路线与重新构建精确比较；另覆盖永农掩膜重新加载、缺失/损坏的合法性数组和旧格式缓存。助手说明同步后，本地助手契约回归另跑 **93 passed**。前端全部断言、TypeScript 与生产构建通过 |
| 土地与网页 | 真实 API 在临时场景上验证可行性随建筑图斑保存、删除依次为 true → false → true。浏览器使用实际 React 效果与地图绘制/橡皮擦手势，土地写入和评价响应用浏览器桩：保存和删除均自动重算，前一版本的延迟响应不覆盖新指标，等待时清除旧值；页面脚本异常为 0。前端断言同时验证待评价助手快照不含旧 objectives/feasible，新评价写入正确可行性 |
| 本机服务 | 当前 API 使用内存任务库；逐一核对本进程启动后创建的唯一任务已 succeeded，再保留原环境重启服务。网页代理健康检查及三个场景图层/道路接口均 200。真实苍南 1800×1800 网格两次评价，原点沿同一道路移动，日志为同 key 的 built → disk_hit；仅作为接口和缓存复用检查，不作为性能基准 |
| 同步与边界 | 同步建模、前端、测试策略、助手权威文档及现有土地微调说明，追加助手问答用例。本轮只验证本地助手契约，未运行外部模型评测；此前自动审批拒绝发送评测内容，本轮未重试。核对正式场景 55 个核心数组、JSON 与来源文件，size/mtime_ns 全部未变。未重新发布道路或修改正式土地数据，未删除原始输入、有效实验或权威文档 |
| 相关提交 | 本条所在提交；修复基线 `e937473` |
| 状态 | 有效 |

## 手动命名保存当前保留方案验收

| 字段 | 内容 |
| --- | --- |
| 记录日期 | 2026-10-25 |
| 实验名 | Named workspace saves with retained hidden poses and deletion exclusion |
| 目的 | 支持用户手动命名保存当前实验，包含全部未删除方案及被滑块隐藏的方案，重新打开时不恢复已删除方案 |
| 入口 | `POST /api/v1/experiments`；前端「文件 → 另存当前实验…」与「导入案例」；`python -m pytest tests -q --disable-warnings --junitxml=outputs/manual_experiment_save_20261025/regression.xml`；前端 `npm run test:problem-snapshot`、`npm run build`；浏览器脚本 `outputs/manual_experiment_save_20261025/ui_save.cjs` |
| 关键配置 | Python 使用临时 32×32 网格、4×3 建筑及显式 CPU 配置。浏览器使用已准备的苍南场景，合成 4 个输入方案，其中 1 个隐藏、1 个手动；实际保存请求由隔离 API 处理，评价复用真实场景与当前约束，不运行新优化 |
| 输出目录 | `outputs/manual_experiment_save_20261025/`：`regression.xml`、`browser-acceptance.json`、`reloaded-solutions.json`、弹窗及重新导入截图、`runtime-jobs.json`、`runtime-restart.json`、`formal-scene-verification.json`、隔离的 `cases/`。本机验收产物不提交到 Git，也不作为正式算法实验结果 |
| 保存口径 | 前端合并保留集合与当前位姿，后端重新评价全部提交方案，保存精确指标、手动标记、原层级、来源关系、建筑尺寸、约束和场景引用；隐藏、手动及不可行方案可回读。另存使用服务端生成的独立 id，名称只作显示，同名不覆盖原始实验；另存时位姿与指标成为新案例基线，不复制整套场景矩阵 |
| 删除与发布 | 删除最后一个可见方案时保留未删除的隐藏方案，保存和清空按钮按保留总量判断。原始算法结果不用于补回删除项。全部文件写完后原子发布，目录扫描不暴露私有临时目录；写入或发布失败不留下半成品。评价期间场景源版本变化时拒绝保存 |
| 回归 | 完整 Python **588 passed**，无失败或跳过，包含宿主 CUDA；其中手动保存新增 11 项 Python 回归，覆盖真实评价、同名另存、路径隔离、重复 id/空集合/非法值、原始实验保护、忙碌场景、数据变化和失败清理。前端全部断言、生成的实验 API 类型、TypeScript 与生产构建通过；新增前端断言覆盖隐藏集合、当前修改、全部回读及新基线 |
| 浏览器 | 修改角度后删除指定方案，按中文名称保存并重新导入，删除 id 始终不在保存集合中，隐藏方案和手动方案仍在。随后删除全部可见方案，只剩隐藏方案时仍能另存，再导入并展开滑块，JSON 导出仅含该隐藏 id。注入一次 503 后名称保留，重试走真实 API 成功；页面脚本异常为 0。浏览器输入案例通过桩提供，保存、列表、artifact 读取和回读均为真实隔离 API，不把输入桩当正式优化结果 |
| 本机服务 | 核对当前 API 启动后未创建任务，保留环境重启；网页代理健康检查通过，保存接口已注册，空保存返回 422。隔离验收服务已停止，正式场景 55 个核心文件的 size/mtime_ns 均未改变 |
| 同步与边界 | 同步前端、API 架构、代码地图、运行指南、README、测试策略与助手说明，新增助手另存请求拒绝用例并指向真实按钮；不增加助手写操作。本轮通过本地助手契约测试，未向外部模型发送评测内容。核对产物，无原始输入、有效实验或权威文档删除 |
| 相关提交 | 本条所在提交；实施基线 `8b57ce5` |
| 状态 | 有效 |

## GitHub 同步前的合并与回归验收

| 字段 | 内容 |
| --- | --- |
| 记录日期 | 2026-10-25 |
| 实验名 | Publication review of road kinds, retained workspaces and remote eraser deletion |
| 目的 | 复核土地评价版本、接点合法性缓存和直连阻断修复，并在发布前整合远程橡皮擦删除与本地命名保存功能 |
| 入口 | 完整 `python -m pytest tests -q --disable-warnings --junitxml=outputs/github_publication_review_20261025/regression.xml`；前端 `npm run test:problem-snapshot`、`npm run build`；助手说明同步后的 `tests/test_agent.py`、`tests/test_agent_sync.py`、`tests/test_agent_analysis.py` |
| 关键配置 | 本地基线 `f31c8ed`，远程 `origin/master` 为 `0224aff`。保留六个本地提交及远程删除功能，合并可行性预取函数、前端权威文档和代码地图；测试使用现有配置与临时夹具，完整 Python 检查在可访问 CUDA 的宿主环境执行 |
| 输出目录 | `outputs/github_publication_review_20261025/`：`regression.xml` 与 `verification.json`；本机验收产物不提交到 Git |
| 主要结果 | 完整 Python **588 passed**，无失败或跳过；前端全部断言、TypeScript 和生产构建通过。助手说明去重并补全两个删除入口后，相关本地回归 **45 passed**。静态审查确认前三项问题已修复，命名保存保留隐藏和手动方案并重新评价；未发现本次发布范围内仍阻塞同步的问题 |
| 合并实现 | 详情卡和橡皮擦调用同一单方案删除流程，统一维护保留集合、对比和推荐引用。删除选中项时使旧报告失效并清理卡片和附件；删除非选中项保留当前详情；整个保留集合为空才调用统一清空。橡皮擦保留重算期间拒绝删除的行为，不恢复旧的全局评价状态 setter。沿用现有地图悬停高亮和命中优先级 |
| 验证边界 | 新增前端行为断言覆盖运行、拖动和重算保护，删除后缓存不复活、仅剩隐藏方案、非选中项删除及最终清空；复用命名保存回读测试。地图手势在 MapLibre 桩中验证，本轮未重新执行浏览器视觉验收或 Docker 镜像构建，也未调用外部模型 |
| 同步与清理 | 同步前端、助手、代码地图和测试策略，合并重复的助手删除说明。本轮未重建或发布正式场景；原始道路 RAR、密钥、运行缓存和本机产物不纳入提交。核对过期文件，无原始输入、有效实验或权威文档删除 |
| 相关提交 | 本条所在合并提交；被复核本地提交 `e5009a9`、`94fa288`、`1cffbd8`、`e937473`、`8b57ce5`、`f31c8ed`；整合远程 `0224aff` |
| 状态 | 有效 |

## 存疑产物

以下文件本次未判定为过期，也未删除。

| 路径 | 原因 |
| --- | --- |
| `outputs/cad-import-validation-20261031/` | LibreDWG 的合成 DWG 写出结果含无效句柄，未纳入成功验收；保留输入和转换日志以核对上游兼容性 |
| `outputs/cad-import-validation-20261031-v2/` | 验收脚本首轮建设可行性请求缺少必填字段，流程未完成；最终通过产物另存于 `outputs/cad-import-validation-20261031-final/`，本目录仅作调试对照 |
| `outputs/local_learning_rates_20261022/` | 用户要求移除后期微调，实验在 66/80 个局部分支、9 个基线后取消；`CANCELLED.json` 明确标记未完成，保留轨迹和 `cancelled_sources/` 诊断快照，不作为完整 10 seed 实验结论 |
| `outputs/local_learning_rates_smoke_20261022/` | 上述已取消研究的两代流程预检，仅供诊断，不代表 90 代正式比较结果 |
| `outputs/cmaes_region - 0.5` | 目录名含空格。对应 CMA-ES step 0.5 的结果仍有效，重命名前需同时改本文和 git 历史中的路径 |
| `outputs/cmaes_region.7z` | 与已展开的 CMA-ES 产物并存的压缩包，尚未确认是否为唯一副本 |
| `outputs/cmaes_region_0.05.7z` | 与 `outputs/cmaes_region_0.05` 并存的压缩包，尚未确认是否为唯一副本 |
| `outputs/road_alignment_diagnostic` | 已跟踪的道路对齐诊断图件，尚未补充为独立实验记录；确认用途和保留期限后再归档或清理 |

## 场景与历史实验文件隔离核验

| 字段 | 内容 |
| --- | --- |
| 记录日期 | 2026-10-26 |
| 实验名 | scene-link-isolation-20261026 |
| 目的 | 保全共享文件证据，解除场景发布对历史实验的写穿 |
| 入口 | `experiments/audit_scene_links.py` |
| 关键配置 | `--scenes scenes --outputs outputs --backup outputs/scene-link-audits/20261026-before-isolation --detach` |
| 输出目录 | `outputs/scene-link-audits/20261026-before-isolation` |
| 主要结果 | 发现并隔离 5 个共享文件，独立副本哈希和隔离前后一致；实验原始版本无法证实，未进行猜测恢复 |
| 相关提交 | 本条随硬链接隔离修复提交；原问题基线 `9d93677` |
| 状态 | 有效 |

## 单 Worker 崩溃恢复与真实数据库验收

| 字段 | 内容 |
| --- | --- |
| 记录日期 | 2026-10-26 |
| 实验名 | job-recovery-20261026 |
| 目的 | 验证 PostgreSQL 条件状态转换、Redis 重复消息和 Worker 崩溃后的恢复 |
| 入口 | `experiments/validate_job_recovery.py` |
| 关键配置 | 独立临时 PostgreSQL 16、Redis 7，localhost 随机端口；运行中杀死 Worker，随后重新启动 |
| 输出目录 | `outputs/validation/job-recovery-20261026` |
| 主要结果 | SQLite/PostgreSQL 共 4 项状态契约通过；第二 Worker 被拒绝；遗留运行任务标失败，排队任务恢复，重复投递不重复领取；测试容器已清理 |
| 相关提交 | 任务修复 `1dcb540`；本条随独立验收入口提交 |
| 状态 | 有效 |

## 2026-10-26 苍南独立 UTM 场景生成验证

- 实验名：cangnan-utm-v2 真实数据验证。
- 目的：验证标称 1800 m 范围不再使用 Web Mercator 投影米，且不覆盖旧场景及实验。
- 入口：`experiments.coordinate_scene.build_scene_from_coordinates`，指定独立场景根目录。
- 关键配置：WGS84 中心 `(27.501662, 120.194639)`，边长 1800 m，当地 EPSG:32651，原始下载半边长 1.042 km；其余数据参数读取默认配置。
- 输出：`outputs/validation/utm-migration-20261026/scenes/cangnan-utm-v2`，结果记录 `outputs/validation/utm-migration-20261026/cangnan-result.json`，原始 bundle 由结果记录定位。
- 结果：210 张卫星瓦片全部成功，四文件 QA 通过，四个数据 tool 完成，实际网格 1800×1800、1 m；生成约 91 秒。椭球距离、pyproj/proj4 控制点及显示像素对齐另由小型回归验证。当前生成过程的 transformers 加载报告提示 checkpoint 有缺失层，原始日志可追查；本次不将分割输出作为算法效果对照结论。
- Git：本次 UTM 与版本修复提交。
- 状态：有效。

## 2026-10-26 四万条三目标精确前沿性能验证

- 实验名：pareto-40000-20261026。
- 目的：替换最终前沿提取的二次比较，保持精确支配、重复点和输入顺序。
- 入口：`python -m experiments.benchmark_pareto outputs/validation/pareto-40000-20261026/summary.json`。
- 关键配置：40000 条三目标记录，seed=20261026，基线 `148b2e0`，单一固定 CPU，独立进程各三次；两边只加载 pareto 模块，避免无关包初始化影响 RSS。
- 输出：`outputs/validation/pareto-40000-20261026/summary.json`。
- 结果：53 个前沿点的有序 id 哈希逐次完全相同；中位数旧实现 100.098 s、新实现 0.330 s，约 302.9 倍。峰值 RSS 旧实现约 67.9 MiB、新实现约 71.6 MiB，额外数组换取 O(N log N) 精确扫描；通过至少四倍提速门槛。首轮未匹配包导入环境的结果另存为诊断文件，不采用其内存结论。
- Git：本次 Pareto 修复提交。
- 状态：有效。

## 2026-10-26 Nginx 联合导入边界验证

- 实验名：nginx-import-20261026。
- 目的：验证 Docker 代理的联合上传上限与 API 单文件限制一致。
- 入口：真实 `nginx:1.27-alpine` 容器转发到隔离 FastAPI，配置取 `frontend/nginx.conf`，仅替换本机测试端口和上游地址。
- 关键配置：两份各 83886080 字节的合法道路/永农 Shapefile ZIP（以 ZIP 前置填充达到边界大小）；独立 400 m UTM 场景及临时数据库。
- 输出：`outputs/validation/nginx-import-20261026/summary.json`。
- 结果：联合预览 200，耗时约 1.44 s，永农 3600 格、道路 1 段；171 MiB 被代理 413 拒绝；81 MiB 单文件被 API 413 拒绝，错误码 `data_import_too_large`；`nginx -t` 通过。容器已停止，正式场景未修改。镜像实际 id 记录在 summary。
- Git：本次代理配置修复提交。
- 状态：有效。

## 2026-10-26 PostgreSQL/Redis 任务状态最终故障验证

- 实验名：job-recovery-final-20261026。
- 目的：复核进度和成功终态改为条件更新后的实际数据库、队列和 Worker 行为。
- 入口：`python -m experiments.validate_job_recovery --output-dir outputs/validation/job-recovery-final-20261026`。
- 配置：本机临时 PostgreSQL 16、Redis 7 容器，随机端口、临时数据库及独立 Worker 输出目录。
- 输出：`outputs/validation/job-recovery-final-20261026/summary.json`，SQL 测试及 Worker 日志同目录。
- 结果：8 个 SQLite/PostgreSQL 状态契约用例通过；迟到进度不改取消或终态，自定义成功阶段与结果原子提交。第二 Worker 被拒绝；杀死运行中 Worker 后原任务明确失败，排队任务恢复，重复投递安全。验证结束已清理容器与进程。
- Git：本次任务终态修复提交。
- 状态：有效。

## 2026-10-26 默认原始实验入口 UTM/CUDA 验证

- 实验名：default-utm-modeling-20261026。
- 目的：验证默认命令行数据与建模入口不再按 Web Mercator 投影米计算。
- 入口：`python -m experiments.validate_modeling --output-dir outputs/validation/default-utm-modeling-20261026`。
- 关键配置：默认 JSON 的显式 UTM `data.target_grid`；新的苍南原始输入快照在 `data/sites/cangnan-utm-v2/`，文件来源和 SHA256 在该目录 `SOURCES.json`。区域 DEM 原始间距约 30 m，和旧约 10 m 裁剪输入属于不同场景版本，不作跨版本效果对照。
- 输出：`outputs/validation/default-utm-modeling-20261026`。
- 结果：1800×1800、1 m UTM 产物生成，目标、硬约束和 raw pose 梯度验证通过；实际使用 RTX 4090，CUDA 12.6。旧输入及旧场景数组未覆盖。
- Git：本次默认米制网格修复提交。
- 状态：有效。

## 2026-10-26 三处独立 UTM 场景发布验收

- 实验名：utm-publication-20261026。
- 目的：验证独立米制替代品发布、旧场景封存及收藏数据保护，不覆盖历史矩阵。
- 入口：`experiments.migrate_metric_scene.publish_metric_scene`；发布后逐文件 SHA256 核对。
- 关键配置：苍南、永嘉及中心 `(27.543840, 120.449097)` 的 1800 m 场景；当地 WGS84 UTM，保留相同标称边长。先在独立验证根生成，再复制到正式 `scenes/`；发布前保存旧记录与 SQLite 在线备份。
- 输出：`outputs/validation/utm-migration-20261026/scenes/` 和 `publication/`；验收汇总 `publication/verified.json`。正式替代品为相应旧 id 加 `-utm-v2`。
- 结果：三处正式新场景的核心数组与已验收副本一致；旧场景各八个核心产物哈希不变，只更新封存记录。三处原收藏记录均为 0；收藏复制另用包含宽小于高的确定性记录验证，保留经纬度、标称米制尺寸和长边真北角，重试不重复。默认场景切到苍南 UTM。
- 边界：楠溪江缺原始永农 `1.zip`，未生成或发布扩大范围的替代品，不计入本条已完成迁移；旧场景另行封存并保留迁移待办。新的默认 DEM 来源和采样质量见上一条，不作新旧算法效果比较。
- Git：本次迁移发布与默认输入修复提交。
- 状态：有效。

## 2026-10-26 审查修复浏览器与最终回归验收

- 实验名：review-fixes-browser-20261026。
- 目的：验证实际交互、批量评价、保存身份、设置鉴权及首次 UTM 准备，并汇总 28 项代码修复回归。
- 入口：前端断言与生产构建；完整 pytest；隔离 FastAPI/Vite 配合 Playwright Chromium 141，临时脚本位于 `/tmp/site-modeling-browser/`。
- 关键配置：Node 22.23.4，Playwright 1.56.1，独立数据库/输出/400 m UTM 夹具与虚构模型密钥；固定本地底图瓦片，实际 React、MapLibre WebGL 和 API。首次准备另外读取仓库新默认原始四文件，在临时场景根生成 1800 m UTM。
- 输出：`outputs/validation/browser-20261026/`；完整回归 `outputs/validation/review-fixes-20261026/regression.xml`。
- 交互结果：连续输入角度 123 成功；退距输入不逐键重测，Enter 提交、方向键立即步进；拖动中 Esc 释放调整状态；PNG 实际方案边框中心随当前拖动改变，同一请求键不重复取站址报告。手动方案失败可重试；501 条方案两批失败后请求批大小为 `[200,200,101,200,101]`，成功的前 200 条未重交；另存使用当前场景 id。设置要求管理员密码，保存成功清空密码。
- 场景结果：新页面选中尚未准备的苍南 UTM，实际准备任务成功，frame 为 EPSG:32651、1800×1800。切到封存夹具可查看，准备、优化、添加和编辑被阻止。各浏览器验收页面脚本异常为 0。首轮只读测试错误选了无已选方案的「调整方案」，随后改为可直接触发的画圈入口并重验通过，不将首轮超时当代码故障。
- 回归结果：完整 Python 671 passed、4 skipped，包含宿主 CUDA；四项 PostgreSQL 跳过项由此前真实临时服务最终验收覆盖。迁移故障注入、来源版本变化拒绝及收藏复制共 5 项通过。前端全部断言、OpenAPI 生成和 TypeScript/生产构建通过；大 bundle 提示仍存在。本轮只运行本地助手契约，未调用外部模型。
- Git：本次迁移发布与默认输入修复提交；逐项结论见 `markdown/CODE_REVIEW_FIX_REPORT.md`。
- 状态：有效。

## 2026-10-26 楠溪江完整 UTM 数据加载与发布验收

- 实验名：nanxi-utm-20261026。
- 目的：使用补齐的原始永农完成最后一处米制迁移，验证新范围的数据覆盖、原始向量导入和实际地图显示。
- 入口：`experiments.migrate_metric_scene.migrate_metric_scene`、`publish_metric_scene`；独立投影与全量栅格化、道路最近段抽查；真实 API 与 Chromium 页面验收。
- 关键配置：原始 `data/1.zip`，SHA256 `0131635d6440a92371252bf482985bb805908d9c3dc801e1ef21fef58c82eb58`，EPSG:4490、4360 个图斑；原始高德道路 RAR。旧网格中心经投影转换并保留六位小数后为 `(28.246101, 120.810599)`，目标 EPSG:32651、9000×9000、1 m，影像下载半边长 5.223 km、z18。
- 输出：`outputs/validation/nanxi-utm-20261026/`，包括 `preflight.json`、`legacy-farmland-check/verified.json`、`generation.log`、`generation.json`、`verified-staged.json`、`publication/`、`browser.json`、`browser-nanxi.png` 和回归 XML；正式替代品为 `scenes/lat28.246100_lon120.810600_r4.500km_z18_g9000x9000_rb500m-utm-v2`。
- 数据结果：4761 张影像瓦片全部成功，完整生成及原始道路/永农导入约 959 s。上传 ZIP 在旧网格重建后与原永农掩膜逐像素一致。新场景相交图斑 1529 个，永农 10415081 格；使用原始全部图斑独立转换并按 `all_touched=True` 栅格化，差异为 0。首轮校验错误使用中心点口径，边缘接触格出现差异；核对既有实现后改正校验口径，没有为迎合校验改动导入数据。
- 道路与空间结果：3839 条线段，普通路/匝道/高速地表/隧道分别为 3635/92/56/56；全量 Voronoi 标签均指向普通路，固定 seed 抽查 256 格的最近距离最大误差约 0.000113 m。四边椭球长度约 8998.3–8998.7 m，符合当地 UTM 尺度；建模栅格本身为精确 9000 m 投影边长。
- 发布与保全：正式产物与已验收副本逐文件哈希一致；旧核心数组和永农掩膜不变，原始 ZIP 随正式层保存。SQLite 在线备份后复制 2 个收藏点，原记录保留；成功后清除迁移待办标记。
- 页面与补修：真实页面可选择“楠溪江（UTM）”，读到 4360/1529 图斑说明。首次并发加载复现土地修订列表将占锁误报为 422，补充只读等待；大于浏览器纹理上限的原图曾导致 `texImage2D` 越界，通过统一 PNG 响应尺寸限制修复，完整图片和 1 m 数组不变。最终 Chromium 无脚本或纹理错误，截图中实际检出 89748 个永农显示像素；底图仍使用固定本地瓦片，数据读取、图层和 WebGL 实际运行。
- 回归：迁移与列表修复后、归档前完整 672 passed、4 skipped；归档与最终显示修复后完整 674 passed、6 skipped。四项 PostgreSQL 需要独立服务，已有此前最终验收覆盖；另外两项历史苍南夹具因用户要求归档而跳过。并发读取新增用例先失败后通过，地图 PNG 缩放与小图字节保留测试通过。
- 边界：沿用当前分割 checkpoint，缺失 LayerNorm 的加载提示仍记录在 generation.log；本次验证加载、空间一致和数据保全，不评估分割精度或新旧算法效果。原始上传 ZIP/RAR 及生成矩阵保留本机，不纳入源代码提交。
- Git：场景列表与迁移标记修复 `342b55b`；本条随后续验收记录提交。
- 状态：有效。

## 2026-10-26 移除重复旧场景并保留归档

- 实验名：legacy-scene-archive-20261026。
- 目的：执行用户清理旧场景的要求，使软件只提供当前有效的米制场景，不重复展示历史名字。
- 入口：持场景锁的目录归档和逐文件 SHA256 核对；场景列表 API、浏览器地区切换。
- 对象与原因：旧 `cangnan`、`yongjia`、`lat27.543840_lon120.449097_r0.900km_z18_g1800x1800_rb500m`、`lat28.246100_lon120.810600_r4.500km_z18_g9000x9000_rb500m` 均已有经过验证的 UTM 替代品。移动前先写明清理原因、原路径、替代品和哈希；只移出活动目录，保留历史数据快照。
- 输出：`outputs/scene-archives/legacy-3857-20261026/` 保存四个旧目录及 `manifest.json`；活动列表和运行检查见 `outputs/validation/nanxi-utm-20261026/active-scenes.json`、`runtime.json`。
- 结果：四个目录完整归档，移动后文件哈希不变；当前软件只列出苍南 UTM、另一处 1800 m UTM、楠溪江 UTM 和永嘉 UTM，均就绪、名称唯一。旧预置来源登记不再生成空占位入口。确认当前 API 无活动任务后保留环境重启，页面入口不变，默认仍为苍南 UTM。
- 保留范围：原始 `data/`、道路 RAR、收藏数据库及原记录、有效实验输出、迁移验证副本和历史恢复证据均保留。没有删除原始输入或有效实验；归档自身作为历史证据保留。
- Git：本条作为独立清理记录提交，不推送远程。
- 状态：有效。

## 2026-10-26 地图网格对齐与北向切换验收

- 实验名：grid-aligned-camera-20261026。
- 目的：使选址范围默认水平显示，验证相机旋转下的交互、真北角度及 PNG 导出恢复。
- 入口：前端断言、生产构建、`tests/test_agent.py`；Playwright Chromium 实际访问本机页面，临时验收脚本位于 `/tmp/site-modeling-browser/grid-camera.mjs`。
- 关键配置：Node 22.23.4、Playwright 1.56.1；四个正式 UTM 场景、真实 API 和 MapLibre WebGL；底图使用固定本地瓦片。只创建页面临时方案，不修改收藏或场景数据，不运行优化实验。
- 输出：`outputs/validation/grid-aligned-camera-20261026/`，含独立 pyproj 控制值、`browser.json`、`verified.json`、29 个数组的前后哈希、页面截图、五张导出 PNG 和助手测试 XML。
- 显示结果：四个场景初始化及定位的相机角度与 pyproj 一致，上边缘角度绝对值最大约 `7.91e-11°`；点击指南针归零，再定位恢复网格对齐，各次场景边界经纬度完全相同。苍南默认相机约 `-1.303592°`。导出图片像素另行验证完整范围上边缘水平、真北视角保留原倾角，北向箭头在自定义旋转图片中随之旋转。
- 交互与保全：独立投影控制点点选、拖动误差小于 3 m，符合当前缩放下的鼠标像素取整；输入 123° 后独立真北校验为 123°，平移后约 123.000743°，差异来自新位置的网格收敛角。完整范围导出切到网格对齐并恢复原相机，当前视角导出保留原朝向；另以 37° 旋转、25° 俯仰验证恢复。浏览器脚本异常为 0；29 个正式数组 SHA256 全部不变，请求审计无收藏或场景编辑写入。
- 回归：新增方向测试先失败后通过；前端全部断言及生产构建通过，助手契约 30 passed。截图采样时机及预览接口白名单在验收脚本中修正后完成最终检查；没有因此改动产品逻辑。构建仍有原有大 bundle 提示。本轮没有调用外部模型。
- Git：`4621b5e`。
- 后续：用户要求恢复固定真北朝上，本条显示策略已由下一条验收替代；原验收证据保留。
- 状态：作废。

## 2026-10-26 恢复固定北向并禁止误触旋转

- 实验名：north-up-camera-20261026。
- 目的：响应用户关于地图自行旋转的反馈，撤销自动网格对齐，固定北向并保留平移和缩放。
- 入口：Playwright Chromium，临时脚本 `/tmp/site-modeling-browser/rotation-check.mjs`；前端断言、生产构建及 `tests/test_agent.py`。
- 关键配置：Node 22.23.4、Playwright 1.56.1；真实 React 和 MapLibre WebGL，使用从当前 API 读取的四场景参考信息和插件响应作为隔离夹具，底图为固定本地瓦片。图层及报告接口不纳入坐标相机检查，不写正式场景或收藏。
- 输出：`outputs/validation/north-up-camera-20261026/`，包括 `baseline.json`、`fixed.json`、`verified.json`、页面及 PNG 截图、`frontend-tests.json` 和助手测试 XML。
- 复现：楠溪江定位后为约 `-1.043738°`；右键拖动、Shift+右方向键、双指扭转均可再次改变朝向。固定北向断言在修复前失败。
- 结果：四场景初始化及定位均为 bearing=0、pitch=0；右键、键盘旋转及双指扭转不能改变朝向，普通拖动和双指捏合仍改变中心与缩放。PNG 导出保持北向，导出后的交互恢复也没有重新开启旋转。前后场景边界经纬度一致，浏览器脚本异常为 0。
- 回归与边界：TypeScript 和生产构建通过；不依赖历史实验文件的 28 组前端断言通过，助手契约 30 passed。完整前端入口因本机 `outputs/cmaes_region_0.1/` 夹具缺失而中止，另两组读取该夹具的测试未运行，没有补造历史实验或更改这些测试。构建保留既有大 bundle 提示；没有运行算法实验或调用外部模型。
- Git：本条随恢复北向的修复一并提交。
- 状态：有效。

## 2026-10-26 选线地图与任务链路验收

- 实验名：routing-browser-20261026。
- 目的：验证 P7 地图交互与 P6 Jobs/Worker/历史产物连接，不使用正式场景作为写入对象。
- 入口：隔离 Uvicorn 8127、Vite 5197、Playwright Chromium；临时脚本 `/tmp/site-modeling-browser/routing-check.mjs`。
- 关键配置：400×400、1 m、EPSG:32651 合成坡面，独立建筑和道路；起点地图点选、终点由独立 pyproj 控制坐标输入；显式最大档距、塔基半径、转角与两类人工区域，固定 seed、评价预算。具体任务配置保存在 `browser.json` 的 submitted 中，不作为工程默认值。
- 输出：`outputs/validation/routing-browser-20261026/` 的 `browser.json`、`routing.png`、`frontend-regression.json`；任务与输入快照在 `/tmp/routing-acceptance-20261026/outputs/`。
- 结果：实际 Worker 成功执行，图上显示线路与塔基圆；两类多边形分别进入对应任务字段；实验目录可回读，刷新可恢复任务及结果；第二次运行取消后确认 cancelled，旧结果继续保留；相机 bearing/pitch 均为 0，右键拖动不旋转；浏览器脚本异常为 0。
- 验证边界：卫星瓦片固定为本地图片，API、投影、MapLibre 和任务执行真实运行；首轮验收脚本未等场景就绪、热更新重置及取消文案匹配已纠正后重跑，没有据此改变模型定义。完整旧前端入口仍受已删除的历史夹具影响，另行执行不依赖该夹具的 28 组回归。
- Git：本条随 P7 选线地图实现提交。
- 状态：有效。

## 2026-10-26 苍南选线开发预验

- 实验名：routing-cangnan-preflight-20261026。
- 目的：在 P8 开发阶段验证标准真实数据、完整硬检查与固定 seed 的线路产物复现；正式验收另用提交后的版本复验。
- 入口：`python -m experiments.validate_routing`，显式任务 `/tmp/routing-real-configs-20261026/cangnan.json`，启用 repeat。
- 关键配置：苍南 UTM 1800×1800；独立 pyproj 将局部验收起终点 `(200,900)`、`(1600,900)` 转为 WGS84；显式档距 500 m、塔基半径 3 m、转角 90°，种群 24、预算 384、固定 seed。上述值仅供验收，不作为工程默认值。
- 输出：`outputs/validation/routing-real-20261026/cangnan/`，含两份完整运行及 `verified.json`。
- 结果：102 条可行线路逐条复核通过，前沿 9 条；同 seed 重跑 `routes.json` 逐字节一致；输入哈希不变，快照独立。首轮快照约 0.042 s、上下文约 0.296 s、搜索与报告约 0.766 s；进程峰值约 765.8 MiB，含重复验收及框架。
- 边界：使用开发中的 P8 计时/来源记录代码；随后发现永农导入登记需按其独立 JSON 检查并已补充严格缺失校验，未改变四目标公式。不能将预验代码状态当作正式发布基线；正式版本将另行复验。
- Git：基础版本 `b694b89`，开发代码的逐文件哈希保存在摘要；P8 代码随本记录提交。
- 状态：有效。

## 2026-10-26 真实选线首轮验收与初始化诊断

- 实验名：routing-real-first-20261026。
- 目的：在已提交版本上正式复验苍南并扩展到楠溪江完整 1 m 数据，检查初始化与最大档距的一致性。
- 入口：`experiments.validate_routing`，显式任务配置 `/tmp/routing-real-configs-20261026/`。
- 关键配置：固定 seed、种群 24、预算 384；档距 500 m、半径 3 m、最大转角 90°。苍南端点同前条，楠溪江端点为独立 pyproj 转换的局部 `(500,4500)`、`(8500,4500)`；无新增工程默认值。
- 输出：`outputs/validation/routing-real-20261026/cangnan-final/` 与 `nanxi/`。
- 结果：苍南再次复核 102 条可行线路、前沿 9 条，重复产物逐字节相同，峰值约 765.9 MiB。楠溪江 9000×9000、384 次评价完成但无可行线路，验收明确失败并保留诊断；源数据哈希和快照独立检查通过。楠溪江上下文约 15.37 s、搜索与报告约 2.03 s；较好候选塔基/转角都通过，但仍有 39.87 m 总超档距。
- 诊断：塔位移出禁区后可能拉长相邻档，初始化未再次分档；另有 UTM 往返舍入在整除时使下界多一档。已补充回归并修复；本条记录保留首轮结果，不将「预算内未找到」当成数学不可行。
- Git：首轮执行 `3160b43`；修复随本记录提交。
- 状态：有效。

## 2026-10-26 选线模块最终验收

- 实验名：routing-final-20261026。
- 目的：关闭 P8，验证档距初始化修复后的真实小场景、大场景、固定 seed 复现、既有功能回归与软件入口。
- 入口：`python -m experiments.validate_routing`，显式任务 `/tmp/routing-real-configs-20261026/cangnan.json`（repeat）与 `nanxi.json`；全量 pytest；前端选线断言、既有无历史夹具回归、生产构建；隔离真实 API/Worker 的 Playwright 验收和正式页面只读检查。
- 关键配置：两场景均使用 seed 123、种群 24、评价预算 384；档距 500 m、塔基半径 3 m、单处转角 90°。道路退距按已保存配置；端点与前条一致。均为 CPU 执行，保持 1 m 最终评价，没有增加工程默认值或以粗网格代替硬检查。
- 输出：`outputs/validation/routing-real-20261026/` 下 `cangnan-fixed/`、`nanxi-fixed/`、`regression-final.xml`、`frontend-regression.json`、`runtime-final.json`、`runtime-browser.json`、`runtime-page.png` 和 `expired-job.json`；最终隔离浏览器完整任务链路证据为 `outputs/validation/routing-browser-20261026/browser.json` 与截图。
- 苍南：1800×1800，119 条可行线路逐条复核、硬违规 0，返回 24 条非支配方案；同 seed 的 `routes.json` 逐字节一致。首轮快照 0.042 s、上下文 0.344 s、搜索与报告 0.861 s，约 446 次搜索评价/s，任务约 1.248 s；验收进程峰值约 765.8 MiB。
- 楠溪江：9000×9000，120 条可行线路逐条复核、硬违规 0，返回 13 条非支配方案。直线松弛下界 15 塔、初始上界 25 塔，搜索扩展至 29 塔；预算耗尽正常停止。快照 1.026 s、上下文 14.170 s、搜索与报告 3.147 s，约 122 次搜索评价/s，任务约 18.345 s；验收进程峰值约 3636.4 MiB。本轮楠溪江执行一次，重复性由苍南 repeat 和确定性单元测试覆盖。
- 数据保全：两场景的源文件前后 SHA256 不变，历史输入与可变场景不是同一 inode。完整参数、输入与源码哈希、Git 来源、阶段计时和额外最终复核次数均保存在产物；不提交原始数据或生成矩阵。
- 最终回归：720 passed、6 skipped；四项 PostgreSQL 外部服务测试及两项已归档苍南夹具测试按原条件跳过。新增选线前端断言、28 组不依赖历史 fixture 的既有前端回归、TypeScript 与生产构建通过；另两组旧前端测试因已删除实验文件仍无法运行，未修改其答案或恢复历史数据。
- 软件链路：最终代码在隔离服务重新验证点选/经纬度输入、两类人工区域、实际 Worker 运行、线路与圆形塔基、两条线路的四目标比较与叠加、逐档详情、历史回读、刷新恢复、取消保留旧结果、固定北向，浏览器脚本异常 0。正式 API 当前生命周期 12 次成功提交均确认已完成后，保留原命令和环境平滑重启；`routing.nsga2` 注册、前端代理、楠溪江选线入口与工程必填输入只读检查通过，地址仍为 `http://10.28.0.176:5176/`。
- 恢复补修：额外构造一个已失效的保存任务 id，先返回临时 503、再由真实 API 返回 404。修复前 5 秒内仍请求 5 次且输入锁住；修复后共请求 2 次，503 重试、404 停止，清除该场景失效 id 并恢复历史读取，旧线路不被清空。验收脚本为 `/tmp/site-modeling-browser/routing-expired.mjs`；补修后再次通过生产构建、新选线断言、28 组前端回归与完整浏览器任务链路。
- 边界：非支配集合是本次预算内的搜索结果，不宣称全局完整前沿；仍未校核净空、弧垂或地形穿透。较大场景的主要时间和内存来自全幅上下文准备，没有声称 GPU 加速。浏览器底图瓦片固定为本地图片，真实投影、WebGL、API 和 Worker 均实际运行；助手模式测试使用脚本模型，没有调用外部 LLM。
- Git：真实数据执行基线 `7bc97d5`；失效任务恢复修复及本条随最终验收提交，不推送远程。
- 状态：有效。

## 2026-10-26 选线加速基线剖析

- 实验名：routing-acceleration-baseline-20261026。
- 目的：P0 固定加速前的正确性与耗时来源，不改变搜索规则。
- 入口：`python -m cProfile -o outputs/validation/routing-acceleration-20261026/baseline.prof -m experiments.validate_routing`，显式楠溪江任务。
- 关键配置：原验收端点与工程参数，seed 123、种群 24、预算 384，NumPy/CPU；全部输入只读，输出目录独立。
- 输出：`outputs/validation/routing-acceleration-20261026/baseline.prof`、`baseline-nanxi/verified.json`。
- 结果：120 条可行线路全部复核，输入哈希不变且快照独立。剖析包含验收时第二次建场，不能当作产品单次耗时：约 30.55 s 中两次上下文构建约 20.20 s；搜索约 4.78 s，评价累计约 3.97 s，塔基检查累计约 3.28 s，修复约 1.30 s，穿格约 1.23 s。主机峰值约 3649.8 MiB；后续无剖析重复计时另行报告。
- Git：执行基线 `89dca33`，本条随加速契约提交。
- 状态：有效。

## 2026-10-26 张量演化与共享排序验收

- 实验名：routing-tensor-evolution-p1-20261026。
- 目的：在不改精确评价的前提下验证张量排序、变长操作、固定端点与预算；测量排序组件收益。
- 入口：`tests/test_routing_tensor.py`、既有 `test_tensor_nsga2.py` 与配置/插件/助手回归；独立冻结数组计时。
- 关键配置：CPU 和 cuda:0；1024 个四目标冻结随机候选、全部可行，seed 11。预热后 CPU/CUDA 各三次，逐项核对 rank。
- 输出：`outputs/validation/routing-acceleration-20261026/p1-ranking.json`。
- 结果：综合 59 passed；新增前端断言和生产构建通过。排序 CPU 约 4.67 s、CUDA 约 0.005–0.006 s，中位加速约 886 倍，仅为该排序组件，不代表端到端收益。算子首轮暴露 bool 索引算术及混合 dtype 错误，修复后所有 CPU/CUDA 用例通过。
- 边界：张量平局按稳定候选序号，原 NumPy 的历史展开顺序保留；不同后端随机轨迹不要求逐位相同。评价与局部修复仍由参考 CPU 执行，后续单独加速。
- Git：基础 `28807e2`；本条随 P1 实现提交。
- 状态：有效。

## 2026-10-26 精确 CPU 几何编译验收

- 实验名：routing-compiled-evaluation-p2a-20261026。
- 目的：独立加速塔基、DEM 与穿格，保持精确参考语义。
- 入口：`tests/test_routing_compiled.py`，与原评价、张量搜索和 NumPy 搜索回归；固定真实候选三次计时。
- 关键配置：楠溪江基线中的前 128 条候选，完整 1 m 输入；Numba 不启用 fastmath，预热后对比 reference 与 compiled_cpu。
- 输出：`outputs/validation/routing-acceleration-20261026/p2-compiled.json`。
- 结果：逐项目标与可行性一致；三次原评价约 0.60–0.61 s、编译评价约 0.064–0.066 s，中位约 9.31 倍。随机地形/类别/多边形、相切、零档、共享边及 100 条随机穿格对照通过；搜索轨迹在固定 NumPy 输入案例一致。
- 边界：仅报告精确评价组件计时，完整任务和 GPU 批量后续单独测量。参考实现与最终 CPU 完整复核保留。
- Git：基础 `d77fd0e`；本条随 P2a 实现提交。
- 状态：有效。

## 2026-10-27 精确张量评价与显存验收

- 实验名：routing-tensor-evaluation-p2b-20261027。
- 目的：验证真正的批量 DEM/塔基/穿格/四目标计算，测量 GPU 相对编译 CPU 的真实收益。
- 入口：`tests/test_routing_tensor_evaluator.py`、张量演化/编译几何/历史输出/原站址算子回归；同一真实候选数组计时。
- 关键配置：楠溪江完整 1 m 输入的前 256 条冻结候选，float64，cuda:0；配置显存预算内分块，预热后重复三次，逐项目标和可行性对照。
- 输出：`outputs/validation/routing-acceleration-20261026/p2-tensor.json`。
- 结果：综合 47 passed。GPU 评价中位约 0.169 s，编译 CPU 中位约 0.123 s；该批量下 GPU 尚无收益，不设为推荐默认。GPU 峰值 allocated 约 528.3 MiB、reserved 552 MiB。CPU/CUDA 不同批次、NaN 补齐、相切/阈值回算、人工区和分配前显存拒绝均通过。
- 边界：该结果不抵消张量排序收益；后续端到端比较包含张量演化配编译 CPU 和全张量两条路径，按实测推荐。当前单设备评价，双设备同步分担在 P6 单独验收。
- Git：基础 `7c9635c`；本条随 P2b 实现提交。
- 状态：有效。

## 2026-10-27 大种群显存与精确归档验收

- 实验名：routing-memory-archive-p3-20261027。
- 目的：防止增大预算后显存、报告对象和四目标归档成为新的瓶颈。
- 入口：`test_routing_tensor.py` 的大种群用例、精确前沿/流式输出/已有输出回归；冻结四目标数组独立计时。
- 关键配置：合成网格上 1024 种群、3072 次评价，cuda:0 张量演化与评价，批次 64、显式预算 64 MiB；归档数组 40000 条四目标，seed 17，预热后三次。
- 输出：`outputs/validation/routing-acceleration-20261026/p3-archive.json`。
- 结果：大种群预算与最终可行前沿检查通过，工作分配未超过显式预算；搜索记录不保留逐档/高程对象，流式输出仍重建完整字段。40000 条候选得到 139 条前沿，三次约 0.0146–0.0158 s；小数组与独立两两枚举一致，包含重复与全非支配案例。
- 边界：不截断历史候选；原 CPU 可行性复核及最终按复核目标重算前沿保留。计时只代表归档组件，端到端仍需后续实验。
- Git：基础 `8cbf5e6`；本条随 P3 实现提交。
- 状态：有效。

## 2026-10-27 只读基础上下文复用验收

- 实验名：routing-context-cache-p4-20261027。
- 目的：减少同一场景反复优化时全图道路控制范围重建，同时保持任务约束独立。
- 入口：`test_routing_context_cache.py` 与输入/输出回归；楠溪江完整快照连续三次构建。
- 关键配置：既有真实验收快照与道路退距；缓存只保留一项，容量取默认 JSON，端点与人工区域每次装配。
- 输出：`outputs/validation/routing-acceleration-20261026/p4-context-cache.json`。
- 结果：冷构建约 15.36 s，后两次约 0.00386/0.00084 s；基础栅格共 891000000 字节。小网格验证命中只复用栅格、不复用端点/人工区域；退距和输入哈希变化失效，容量不足或零容量不保留，输入快照独立性继续通过。
- 边界：该收益只适用于同一进程的重复任务，不作为首次任务加速；不保留 CUDA 场景缓存，不改变正式快照与数据发布口径。
- Git：基础 `4a2f3f7`；本条随 P4 实现提交。
- 状态：有效。

## 2026-10-27 双卡同步评价验收

- 实验名：routing-dual-evaluation-p6-20261027。
- 目的：在单卡已验证后验证同步双卡分担评价，不改变全局选择。
- 入口：`tests/test_routing_multi_device.py` 与单卡/指标回归；同一 1024 条真实候选三次计时。
- 关键配置：楠溪江原 256 候选重复四次作为冻结批量；float64、批次 256，对比 compiled_cpu、cuda:0、cuda:0+cuda:1，预热后计时。
- 输出：`outputs/validation/routing-acceleration-20261026/p6-dual.json`。
- 结果：综合 21 passed，补充释放缓存后的双卡两项再次通过。编译 CPU 中位约 0.450 s、单卡约 0.639 s、双卡约 0.451 s；双卡相对单卡约 1.42 倍，但尚未优于编译 CPU，不设为默认。每卡峰值 allocated 约 528.3 MiB、reserved 约 552 MiB。
- 正确性：逐候选目标/违规及顺序一致，双卡搜索同 seed 重复与预算通过，取消后无线程遗留；评价会话结束释放各卡场景与空闲缓存。大预算质量矩阵仍单独执行，不能将此组件测试当作已完成质量实验。
- Git：基础 `f8a79b8`；本条随 P6 实现提交。
- 状态：有效。

## 2026-10-27 真实场景加速矩阵与完整发布验收

- 实验名：routing-performance-matrix-20261027。
- 目的：验证张量演化的端到端收益，区分精确评价、上下文与输出成本，按实测选择推荐路径。
- 入口：固定提交的独立代码副本运行 `experiments.benchmark_routing`；manifest 为 `/tmp/routing-acceleration-configs-20261027/performance.json`，内容随输出保存。
- 关键配置：苍南 1800×1800、楠溪江 9000×9000；沿用显式端点和工程约束，seed 123、种群 256、预算 4096。五种组合各预热一次、测量三次；原 reference 与 tensor+compiled_cpu 另外各重放三次完整冷任务，明确关闭上下文缓存并计入新快照、CPU 报告与流式写出。
- 输出：`outputs/validation/routing-acceleration-20261026/p5-performance/`，含 30 次测量、12 次独立完整发布、紧凑候选、冻结参考及 `report.json`。代码身份在 `/tmp/routing-acceleration-configs-20261027/final-source.json` 中记录。
- 苍南：搜索/归档/CPU 复核的中位耗时，numpy-reference 18.973 s、numpy-compiled 13.720 s、tensor-compiled 1.944 s、tensor-single 1.811 s、tensor-dual 1.808 s。完整冷任务从 23.506 s 降至 6.541 s，约 3.59 倍。
- 楠溪江：同口径中位耗时分别为 39.204/17.163/6.770/7.803/7.202 s。完整冷任务从 68.062 s 降至 36.158 s，约 1.88 倍，降幅约 46.9%，通过 20% 门槛。
- 显存：混合路径 PyTorch allocated 峰值苍南约 2.51 MiB、楠溪江约 3.00 MiB，整幅栅格保留 CPU；全张量路径楠溪江单卡约 528.6 MiB，双卡各约 526 MiB。allocated 不包含 CUDA 驱动上下文；reserved 峰值也在逐次报告中保存。
- 正确性：全部固定后端重复坐标/目标哈希一致；所有可行候选 CPU 复核通过，原场景输入 SHA256 不变，快照独立。不同后端的浮点运算及稳定平局顺序可能改变搜索轨迹，不将同 seed 的跨后端轨迹当作一致性依据。
- 软件回归：全量 758 passed、6 skipped；新增选线前端与 28 组无历史夹具前端回归、生产构建通过。隔离浏览器实际选择 tensor/compiled_cpu/cuda:0，真实 Worker 执行、四目标叠加、历史/刷新/取消和北向地图六项通过，无脚本异常；证据为同目录上级 `browser/`。两组旧前端夹具仍缺失，没有伪造。
- 边界：正式测量在测试结束后独立顺序执行，代码副本固定，不受工作区后续诊断字段和分批取消补修影响。尚不能据此宣称优化质量已收敛，五 seed 预算阶梯另行记录。
- Git：性能执行 `dc9242b`；本条随指标诊断与输出取消回归提交。
- 状态：有效。

## 2026-10-27 原 CPU 塔基复核的精确缓存

- 实验名：routing-reference-tower-cache-20261027。
- 目的：降低大预算最终复核中重复塔位的开销，保留原计算函数与全部硬检查。
- 入口：`tests/test_routing_tower_cache.py`、原评价与输出回归；冻结楠溪江 256 条候选三次交替对照；独立第二卡重放已完成真实任务。
- 关键配置：缓存按完整 float64 坐标键、评价器私有 LRU，按上下文预算扣除基础栅格后的剩余量限额；不量化坐标，不跨问题复用。真实重放为苍南 8192 次与楠溪江 32768 次评价，其他配置与质量矩阵对应记录一致。
- 输出：`outputs/validation/routing-acceleration-20261026/reference-tower-cache.json` 与 `tower-cache-replay.json`。
- 结果：相关 17 passed；固定候选原评价中位约 1.156 s、缓存约 0.614 s，约 1.88 倍。实际只使用 297 个缓存塔位，容量为 22671。两个真实重放的所有候选坐标和目标内容哈希与 `1bbb398` 完全相同；楠溪江重放约 36.8 s，但并行独立质量任务期间的重放耗时不作为速度门槛证据。
- 边界：正在运行的五 seed 质量矩阵继续使用不含该缓存的固定副本，因此不混合不同实现的组内计时。缓存失效/淘汰、完整坡度报告与固定 seed 搜索均逐位对照；零预算禁用。
- Git：固定对照 `1bbb398`；本条随原 CPU 缓存及分批最终复核取消检查提交。
- 状态：有效。

## 2026-10-27 原 CPU 精确穿格结果复用

- 实验名：routing-reference-geometry-cache-20261027。
- 目的：在塔基缓存后复用继承线路中反复出现的同一线段，不改变穿格算法。
- 入口：`tests/test_routing_tower_cache.py` 的方向/淘汰/逐位对照及原评价/输出回归；同一楠溪江 256 候选三次交替计时；第二卡完整任务等价重放。
- 关键配置：同一只读问题、完整有序端点坐标为键；塔基与跨越结果平分既有工作缓存额度，总上限不增加。只缓存原函数水平长度，三维换算和最终复核照常执行。
- 输出：`outputs/validation/routing-acceleration-20261026/reference-geometry-cache.json` 与 `geometry-cache-replay.json`。
- 结果：固定候选原 CPU 评价中位约 1.171 s、缓存约 0.222 s，约 5.27 倍；实际 297 个塔基、563 个线段条目。楠溪江 32768 次评价所有坐标/目标哈希再次与 `1bbb398` 完全相同。方向独立、淘汰和关闭缓存通过；无人工禁跨区域时还消除了无用 LineString 构造，保留非空区域回归。
- 边界：组件计时针对缓存本身；并行独立任务下完整重放约 25.1 s 只用于等价证据，不作为性能门槛。正式五 seed 矩阵仍使用原固定版本，不混用后续缓存的耗时。
- Git：基础 `de41a70`；本条随精确线段缓存提交。
- 状态：有效。

## 2026-10-27 五 seed 质量阶梯与最终交付验收

- 实验名：routing-quality-matrix-final-20261027。
- 目的：完成 P5，验证加速能支持更大的实际研究预算，并分开评估种群规模、评价次数和质量；关闭本轮升级。
- 入口：`experiments.benchmark_routing`，显式 `/tmp/routing-acceleration-configs-20261027/quality.json`；独立固定代码副本，先完成一次显式合成编译/CUDA 预热，再顺序执行真实任务。图表由 `/tmp/routing-render-final.py` 读取完成报告生成。
- 关键配置：苍南与楠溪江完整 1 m 输入，沿用验收端点、档距 500 m、半径 3 m、转角 90°与道路控制参数；tensor 演化、compiled_cpu 评价、cuda:0，seed 123–127。固定 32768 次评价比较种群 48/256/1024，固定种群 256 比较预算 8192/32768/131072；共 50 次独立质量试验，每个配置/seed 执行一次。不同 seed 不作为同 seed 的复现证据，复现由前述三次性能重复和逐位重放覆盖。
- 输出：`outputs/validation/routing-acceleration-20261026/p5-quality/` 保存独立快照、全部紧凑候选、完成时间、逐次配置与记录、冻结参考及 `report.json`；上级 `overview.json`、`acceleration-and-quality.png` 和 PDF 汇总性能与质量。源码身份保存于 `/tmp/routing-acceleration-configs-20261027/quality-source.json`。
- 完整性：50/50 全部完成，累计 2375680 次搜索评价，754709 条可行候选逐条通过原 CPU 硬检查；每次计数与配置预算一致，每次均找到可行候选。原始输入 SHA256 不变，快照独立，没有修改正式场景或既有实验。
- 质量参考：每场景所有已完成前沿并集取精确非支配集合后冻结，苍南 1352 个不同目标向量、楠溪江 555 个；统一 min/range 仅用于报告。该参考是本轮最佳已知集合，不是连续问题真实全局前沿。
- 固定种群 256 的 IGD+ 五 seed 中位数：苍南在预算 8192/32768/131072 下为 0.078791/0.020570/0.005387，楠溪江为 0.466849/0.208357/0.034432；8192 到 131072 分别降低约 93.2%/92.6%。加性 epsilon 中位数分别从 0.142857 降至 0.058602、从 0.498402 降至 0.104445。说明本轮大预算改善了相对最佳已知参考的质量，不等同于证明全局收敛。
- 固定预算 32768 的 IGD+：种群 48/256/1024，苍南分别为 0.019135/0.020570/0.048902，楠溪江为 0.135641/0.208357/0.363726。种群单独增大未改善该预算下的结果；对应最终塔数上界中位数，苍南为 175/37/13、楠溪江为 195/57/33。代数和按代触发的扩展次数存在耦合，不能把差异都解释为种群的固有优劣；应优先匹配评价预算和充分代数，再研究搜索策略。
- 下界与资源：苍南最少已知 2 塔达到直线松弛下界；楠溪江最少已知 17 塔，下界 15，仍有未闭合差距。质量矩阵进程峰值 RSS 约 4786 MiB，PyTorch GPU allocated 峰值约 103.45 MiB，远低于配置预算；CUDA 驱动上下文不在 allocated 数字中。
- 版本与时间：矩阵始终使用 `1bbb398` 固定副本，未混入后续精确坐标缓存；苍南大预算中位约 64.9 s、楠溪江约 191.9 s，均包含原 CPU 复核。性能门槛使用此前独立的 `dc9242b` 三次冷任务测量；后续缓存通过位级重放验证等价。最终全仓回归是在最后两次质量任务的 CPU 复核阶段运行，不将该阶段耗时作为独立速度门槛，等搜索时间指标按已保存的候选完成时间报告。
- 最终软件验证：763 passed、6 skipped；既有四项外部 PostgreSQL 与两项已归档历史夹具按原条件跳过。前端生产构建、新选线断言和 28 组不依赖历史夹具的回归通过。隔离真实浏览器六项任务链路通过；正式 API 空闲后保留环境平滑重启，新后端枚举、设备输入、JSON 显存默认值和楠溪江入口只读检查通过，地址 `http://10.28.0.176:5176/`。只读脚本首轮把可行域渲染 POST 误判为写入，修正白名单后通过，产品无需修改；未提交正式优化或数据修改请求。证据为 `regression-final.xml`、`frontend-regression.json`、`browser/`、`runtime.json`、`runtime-browser.json` 与截图。
- 交付边界：默认仍保留便于对照的原种群、预算和后端；本机推荐 tensor 演化＋compiled_cpu 评价＋cuda:0，双卡精确评价作为显式选项。保留「净空未校核」，不将已知参考质量等同于真实全局最优；原始数据与矩阵产物不纳入代码提交。
- Git：质量执行 `1bbb398`；缓存加速 `de41a70`、`a494bc4`；复现诊断 `2916ccb`。本条随最终文档提交，不推送远程。
- 状态：有效。

## 2026-10-27 楠溪江无可行解诊断与搜索预算修复

- 实验名：nanxi-routing-feasibility-20261027。
- 目的：复现用户真实接入点下的两次失败，区分预算不足、参考线被过滤和局部修复无法绕行，并验证修复及正式默认预算。
- 入口：`experiments.benchmark_routing`，配置为 `outputs/validation/nanxi-feasibility-20261027/configs/100m-manifest.json` 与 `200m-manifest.json`；完整发布复验使用 `experiments.launch_routing_run` 及同目录 `100m.json`。逐因素诊断脚本保存在该验收目录的 `diagnostics/`，不作为算法实现。
- 原任务：`outputs/routing-1793062752732`（水平档距 100 m）与 `outputs/routing-1793062828655`（200 m）。固定起点 WGS84 `(120.782730639, 28.218519189)`、终点 `(120.832309424, 28.258890993)`，塔基半径 10 m，最大单处水平转角 100°，道路控制距离 5/30 m，无人工区域。两次均为 NumPy/reference/CPU，seed 123，种群 48，评价预算 768。
- 复现：两组原代码重放的全部候选坐标均与已保存失败结果一致，均只有 16 代、零可行解。编译 CPU 对照的目标及违规在既有 float64 容差内一致，不能把后端变化误认为搜索修复。
- 逐因素结果：仅提高原预算到 8192 次，两组仍无可行解。原初始化在全部参考线失败时把初始上限退回理论下界，导致近可行参考线没有进入种群。仅修复参考线保留后，200 m 在原预算内找到 180 条可行候选；100 m 仍失败，甚至种群 64、32768 次评价、512 代也只将最大档距总超限降到约 42.77 m。这证明加预算不能替代绕行初始化。
- 修复：曲线均失败时追加合法塔位 A* 参考线，节点复用完整塔基检查，边允许跨越不可落塔地物，同时限制水平档距与人工禁跨区；生成后完整评价与删塔计入原预算。所有参考线仍失败时保留其塔数范围继续演化。四目标、工程输入和最终 CPU 复核保持原口径；未新增工程超参数。
- 原预算复验：NumPy/reference 在 100/200 m 下分别得到 172/139 条可行候选；NumPy/compiled_cpu 为 182/145，tensor/compiled_cpu/CPU 为 125/158。均保持 768 次评价、16 代，首次可行在线路评价序号 8 出现。完整 100 m CLI 发布成功，摘要、线路、逐档、坡度和快照均保存于 `published/routing-1793062752732`；没有覆盖原实验。
- 多 seed：两组均用 tensor/compiled_cpu/cuda:0、种群 48、768 次评价，seed 123–127。100 m 可行数为 101/177/197/156/134；200 m 为 187/198/204/212/223，10/10 均成功。所有可行候选由原 CPU 精确检查，原始输入哈希与失败任务完全一致，快照独立、源文件未改变。完整候选和报告在 `five-seeds-100m/` 与 `five-seeds-200m/`。
- 当前默认复验：默认 JSON 调整为 tensor/compiled_cpu/CPU，种群 64，32768 次评价。两组均实际完成 512 代，100/200 m 分别得到 9615/10371 条可行候选，最少可行新增塔为 99/43，直线松弛下界为 66/33；不能据此宣称全局最优。正确性诊断另做了一轮未缓存独立 CPU 逐条复查，因此其总耗时不作为性能门槛证据。
- 预算可见性：搜索与基准摘要记录 `generation_count` 和 `initialization_evaluations`；页面显示提交前代数上限和保存结果的实际代数。历史仍按保存参数回读，通过「恢复当前算法默认参数」显式应用新默认，不改接入点、工程参数或区域。
- 软件验收：775 passed、6 skipped；跳过项仍是四项外部 PostgreSQL 与两项已归档历史夹具。后续针对导航/初始化/指标/发布的 24 项回归通过。前端选线断言、生产构建和隔离浏览器七项链路通过，包含预算提示、默认恢复、CUDA worker、历史、刷新及取消。正式 API 在三个已接收任务全部结束后保留环境平滑重载，正式浏览器只读检查确认楠溪江已显示新默认，地址为 `http://10.28.0.176:5176/`。
- 输出：`outputs/validation/nanxi-feasibility-20261027/overview.json` 汇总配置、对照、源码哈希与运行检查；`full-regression.xml`、`routing-tests.xml`、`browser/`、`runtime.json`、`runtime-browser.json` 和截图提供验收证据。未上传原始数据或实验矩阵；本轮无确认过期且待删除的仓库产物。
- Git：复现基础 `a97d747`，工作区源码哈希记录在验收汇总；本条随可行性、预算、测试及权威文档一并提交，不推送远程。
- 状态：有效。

## 2026-10-27 PILOT 迁移准备轮：原函数与当前默认基线

- 实验名：pilot-migration-round0-20261027。
- 目的：冻结原始函数、确定受控行为与成对验收门槛，并保存当前默认策略的三工况基线。此轮不迁移搜索机制、不要求质量提升。
- 入口：`tests/test_pilot_source.py`、`tests/test_pilot_migration_metrics.py`、`tests/test_routing_metrics.py`；固定源码副本上的 `experiments.benchmark_routing`；`experiments.compare_pilot_migration` 自比较。
- 来源：PILOT_v2 `4e9d2c859ff9e1f4caed9a76ad14f08f66d4b3e0` 的六个原文件按字节冻结，来源及 SHA256 在测试参考目录；目录级 Git 属性禁止换行转换。原函数夹具验证手算半径、约束/Pareto 接受、RRT 目标偏置/回溯与失败回退、空间邻近双向拼接，不导入旧应用或新增依赖。
- 关键配置：当前算法源码固定 `aa3d9ce`，独立副本不受后续工作区改动影响；真实任务为苍南 220 m 与楠溪江 100/200 m，端点、半径、转角与道路参数全部沿用已保存任务。tensor/compiled_cpu/CPU，种群 64、32768 次、seed 123–127，单线程环境控制；合计 15 次、491520 次搜索评价。
- 输出：`outputs/validation/pilot-migration-20261027/round0/` 保存当前默认三工况完整紧凑候选、输入快照与报告；`configs/` 保存任务、manifest、固定源码哈希与预注册门槛；`round0-tests.xml` 和 `round0-self-comparison.json` 保存检查证据。
- 结果：15/15 找到可行解，152110 条可行候选均经原 CPU 检查。苍南五 seed 可行数 10136/10158/10100/10504/10177；楠溪江 100 m 为 9615/9766/9772/9669/9733；200 m 为 10371/10519/10344/10540/10706。自比较的 IGD+/epsilon 与形状指标一致，收益门槛拒绝无改进结果。准备相关 21 项测试通过，未改动当前优化逻辑或默认参数。
- 输入说明：运行期间实时楠溪江 landuse 被更新，原脚本末尾源文件检查阻止了部分完成报告。各已完成试验始终使用独立快照，快照实际 SHA256 与原保存任务一致，候选坐标/目标重算内容哈希与逐次记录一致；受影响组另生成 `resumed-report.json`，显式标注实时源变化，未伪称实时源保全。后续使用原保存快照建立只读隔离场景根，不回滚用户当前场景。
- 边界：这是原函数受控运行与默认算法基线，不代表 PILOT 机制已迁入。NumPy 基线另在独立副本完成，作为接入轮的成对对照。耗时受两条并行基线任务影响，本轮不作速度门槛结论。未发现本轮可确认删除的仓库产物。
- Git：算法基线 `aa3d9ce`，原始来源 `4e9d2c8`；本条随准备轮源码、指标工具、测试及权威文档提交，不推送。
- 状态：有效。

## 2026-10-27 PILOT 接入轮：CPU 参考策略与共享预算

- 实验名：pilot-migration-round1-20261027。
- 目的：先验证可选策略、路径适配与预算接入不改变现有 NumPy 搜索，再迁入增强机制；本轮不要求搜索收益。
- 入口：`tests/test_pilot_integration.py`、全仓 pytest、前端选线断言与生产构建；`experiments.benchmark_routing`、`experiments.compare_pilot_migration`；真实 JobService/Worker 发布及隔离浏览器。
- 关键配置：沿用准备轮三工况的独立只读输入，NumPy/compiled_cpu/CPU，种群 64、32768 次、seed 123–127。候选为 `pilot_reference` 且机制列表为空；对照为固定 `aa3d9ce` NumPy 版本。原默认仍为 standard/tensor/compiled_cpu/CPU。嵌套参数严格校验，未迁入机制明确拒绝。
- 输出：`outputs/validation/pilot-migration-20261027/round1/`、`round1-repeat/`、`round1-comparison.json`、`round1-repeat.json`、`round1-regression.xml`、`round1-jobs/`、`round1-jobs-report.json` 和 `round1-browser/`。
- 结果：15/15 完成，491520 次评价、152833 条可行候选；全部候选坐标/目标内容哈希逐 seed 与固定 NumPy 基线相同。三工况各重复 seed 123 一次，哈希再次相同。共同参考下所有质量与形状指标一致、无退化，收益门槛按预期拒绝零改进；该准备性质轮不据此宣称算法提升。
- 接入验证：共享账本与每次调用窗口均限制评价；原初始化与后代使用同一总预算，空策略不提前施加新增阶段限额。私有 Python/NumPy 随机流不污染全局，连续坐标/固定端点往返不量化；增量塔基/档段检查在 150 条随机线路及手算例上与完整可行性一致。最终 CPU 复核与输出重建另计。
- 软件验证：796 passed、6 skipped；跳过仍为四项外部 PostgreSQL 与两项历史归档夹具。前端断言与生产构建通过。三工况真实 Jobs 各 768 次、12 代，可行数 235/152/119；发布的全部坐标与目标分别与原 NumPy 对照的同预算前缀一致。真实浏览器八项链路通过，包括显式选择兼容 CPU 配置、地图输入、四目标比较、历史、刷新及取消，无页面异常。
- 边界：未迁入 RRT 或其他新搜索机制；仅提供经过验证的策略入口和当前模型适配。运行使用冻结场景，不修改实时场景。并行重复试验下的耗时不作为速度证据。没有确认应清理的仓库产物，原始数据不纳入提交。
- Git：准备轮 `7bc5b4b`，算法对照 `aa3d9ce`；本条随 CPU 策略、适配器、预算、界面及权威文档提交，不推送。
- 状态：有效。

## 2026-10-27 RRT 接入发现的编译零档段评价修复

- 实验名：routing-zero-span-parity-20261027。
- 目的：复现 RRT 浏览器发布失败，核对搜索与原 CPU 完整报告，修复继续正式对照前的评价一致性问题。
- 入口：`tests/test_routing_zero_spans.py`；隔离浏览器保存的 72 次任务逐候选重放；全仓 pytest 与实际浏览器发布。
- 关键配置：四个方向的直线路径各含相邻重复塔；零长度档段始终不可行。问题源于编译后端负零传入 `atan2`，两边同时向负方向时额外累加 pi，而原 CPU 为零。仅在相邻档长度为零时显式取零转角，保留无效几何计数与其他目标/约束。
- 输出：`outputs/validation/pilot-migration-20261027/round2-browser-diagnostic/`、`zero-span-regression.xml`、`round2-browser/`；早期 RRT 矩阵另保留在 `round2-precheck/`，不作为正式收益对照。
- 结果：新增测试先复现 1 failed/3 passed，修复后四个方向全部通过；相关 17 项与全仓 807 passed、6 skipped。失败任务在修正版下全部候选的目标、可行性和违规均与原 CPU 在规定容差内一致。隔离浏览器八项实际链路通过，包括报告写出、RRT 开关历史恢复与取消，无页面异常。
- 对照约束：该修复会影响部分不可行候选排序，已停止尚未完成的旧评价器 RRT 矩阵；旧准备/接入轮保留为当时版本的复现记录。后续 RRT 收益判断必须重新运行同一修正版评价器的基线与候选，不能把评价修复的收益归于 RRT。不调整报告一致性容差。
- Git：接入轮 `73f5304`；本条随零档段修复、独立回归及建模口径单独提交，不推送。其余 RRT 迁移实现保持未提交，等待正式验证。
- 状态：有效。

## 2026-10-27 PILOT RRT 轮：正确迁入，跨工况收益未通过

- 实验名：pilot-migration-round2-20261027。
- 目的：仅增加原 PILOT 单树 RRT 初始化，验证扩展/最近分支/回溯、当前工程模型适配和真实收益，不同时迁入多尺度 A*、填充或后续算子。
- 入口：`tests/test_pilot_rrt.py`、`tests/test_routing_zero_spans.py`、`experiments.benchmark_routing`、`experiments.compare_pilot_migration`；同目录保存 manifest 的真实 Jobs 与浏览器验收。
- 关键配置：两组都使用已修复零档段问题的 compiled_cpu/NumPy/CPU，相同冻结三工况与端点，种群 64、32768 次、seed 123–127。A 为关闭机制的 pilot_reference；B 只启用 `["rrt"]`。新树以当前最大档距定最大扩展，保持原最小/最大比例与目标偏置；自由目标、树尝试和每个松弛档迭代均有显式上限。完整评价共用总预算和初始化窗口，节点/边探查单独计数。
- 实现边界：原源码按字节留存并由受控函数测试对照。生产实现移除旧粗格量化、定长编码与 A* 回退统计，保留连续米坐标及固定端点；复用当前完整塔基/档段检查。所有具体数值来自默认 JSON；standard 与空参考策略默认不启用 RRT。页面提供实验复选框，切回 standard 清空机制，历史保留显式开关。
- 输出：`outputs/validation/pilot-migration-20261027/round2-baseline/`、`round2/`、`round2-repeat/`、`round2-comparison.json`、`round2-overview.json`、`round2-case-summary.json`、`round2-jobs/`、`round2-browser/`；`configs/round2-fixed-code-sha256.json` 保存整组固定代码身份，`round2-final-regression.xml` 与 `round2-focused.xml` 保存回归证据。
- 完整性：正式 A/B 共 30/30 完成、983040 次评价，全部找到可行解。A 有 152833 条、B 有 157684 条可行候选，均由原 CPU 逐条复核。B 每次均注入 16 条可行且不同的 RRT 种子，共 240 条；三个工况各重复 seed 123，全部候选内容哈希和 RRT 来源计数一致。快照独立、输入与整组源码哈希保持不变，不修改实时场景。
- 质量：以共同冻结最佳已知前沿和统一报告归一化，苍南 IGD+ 五 seed 中位数从 0.051727 降为 0.030947，改善 40.17%，5/5 配对改善；楠溪江 100 m 从 0.055798 降为 0.039294，改善 29.58%，4/5 改善；200 m 从 0.127115 升为 0.158373，退化 24.59%，只有 1/5 改善。200 m 的 epsilon 中位数虽从 0.321369 降为 0.285514，也不能抵消 IGD+ 的超限退化。
- 专项指标：初始形状多样性中位数，苍南从 0.134752 降为 0.101113，仅 1/5 改善；楠溪江 100/200 m 从零分别升为 0.098356/0.098801，5/5 与 4/5 改善。两个楠溪江工况通过专项改善条件，但 200 m 违反质量不退化要求，最终门槛为 false。可行发现率两组均为 15/15，不以种子调用次数替代收益证据。
- 观察与限制：200 m 的初始塔数上界中位数由 59 增为 95，RRT 注入较长且未修剪路径后，种群构成和搜索范围同时改变；它是后续诊断线索，尚不是退化原因的独立实验证明。没有为通过本次验收而调参，也没有将最佳已知前沿称为全局最优。
- 资源：A/B 最大单进程 RSS 约 3605/3604 MiB，本轮无 CUDA 显存占用。五 seed 完整运行耗时中位数，苍南约 46.8/47.8 s、楠溪江 100 m 约 91.8/117.1 s、200 m 约 72.5/79.0 s；各组并行执行，只作资源记录，不作为独立速度门槛。
- 软件验收：全仓 813 passed、6 skipped；专项 26 passed。跳过仍为四项外部 PostgreSQL 与两项历史归档夹具。前端断言、生产构建与隔离浏览器八项链路通过。三个真实 Jobs 各 768 次、12 代，可行数 275/222/280，完整发布成功。正式 API 在四个已接受用户任务全部成功后保留命令/环境重载；正式楠溪江浏览器只读三项检查通过，未提交任务或修改数据，地址 `http://10.28.0.176:5176/`。
- 决策：正确性通过，稳定收益未通过。按已确认规格保留默认关闭的实验实现及完整负结果，在本轮停止，不迁移下一项多尺度 A*，不切换默认策略；再次推进先讨论 200 m 的退化与实验方案。该有效负结果不是推广 RRT 的验收通过。没有确认应删除的仓库产物，诊断矩阵保留且已修正迁移后的候选路径引用。
- Git：准备轮 `7bc5b4b`、接入轮 `73f5304`、零档段修复 `f8b782a`；本条随已验证 RRT 实验实现、测试、界面、助手说明及权威文档提交，不推送。
- 状态：有效。

## 2026-10-27 初始化衔接累计消融与角色验收调整

- 实验名：pilot-initialization-ablation-20261027。
- 目的：检查冗余塔、初代未补齐、来源比例与塔数上界耦合，保留原始模式回放，不把初始化节点数量等同于合理工程塔数。
- 入口：`experiments.benchmark_routing`；验收目录 `configs/queue.json` 中的显式 manifest；`tests/test_pilot_initialization.py`。原有 `prune_reference` 的保存种子预检查确认 16 条路径可用 138 次完整评价减少塔位且其余目标不恶化。
- 配置：三份冻结历史工况与原输入，NumPy/compiled_cpu/CPU，种群 64、8192 次、校准 seed 131–133。比较原参考、原始 RRT、删塔、补齐、上界锚点与无 RRT 填充对照；三工况共 48 次完整试验。所有完整删塔和填充请求共享原总预算，初始化阶段倍数从 JSON 读取；内部试探不自动作为处理后种子，复用槽位单独记录。
- 输出：`outputs/validation/pilot-initialization-20261027/` 下 `screen/`、`quick/`、`quick-comparison.json`、`configs/source-sha256.json`、`legacy-prefix-replay.json`、`confirm/`、`confirmation.json`、`repeat/`、`jobs/` 与 `browser/`。
- 正确性：原始模式在楠溪江 200 m、seed 123 前 8192 次的全部坐标/目标与固定基线一致。新模式记录实际初代、唯一数量、RRT 槽位和处理前后塔数；目标预算内完成补齐，耗尽时仅复用已完整评价状态，不伪造新评价。初始受控例确认删除可能增加跨越时拒绝删除。
- 快速结果：楠溪江 100 m 的三 seed IGD+ 中位数，原参考 0.160884、原始 RRT 0.097539、补齐 0.056161、上界锚点 0.055821；苍南原参考 0.071690、原始 RRT 0.060978、补齐 0.061384、上界锚点 0.092275；200 m 原参考 0.171635、原始 RRT 0.350867、补齐 0.351619、上界锚点 0.334940。每工况使用自身共同参考，指标不跨工况直接比较。
- 复核：200 m 的上界锚点模式另跑 seed 123–127、32768 次，IGD+ 中位数 0.166732，原参考 0.127952，只有 1/5 配对改善，未消除退化。seed 123 完整重复内容哈希一致。真实 8192 次 Jobs 发布成功；模式及上限输入、历史、刷新和取消通过实际浏览器验证。单 seed 的积极结果没有被表述为稳定收益。
- 方法调整：用户随后明确指出 RRT 的主要作用是初始化多样性，要求与多尺度 A* 等配套机制组合后判断。迁移规格已改为逐组件检查正确性/角色、按完整候选与消融检查质量，不再以每个组件单独提高最终精度作为继续迁移的门槛；旧负结果保留为消融证据。多尺度 A* 尚未实现，本条不能代表完整原项目初始化已迁入。
- Git：基础 `c2f838a`，本条随可选初始化模式、测试、界面和权威文档提交；原始数据及矩阵不提交，不推送。
- 状态：有效。

## 2026-10-27 RRT 米制参数校准与独立五 seed 复验

- 实验名：pilot-initialization-calibration-20261027。
- 目的：区分初始化衔接和米制扩展参数的影响，在独立 seed 上检查校准是否泛化，不更改四目标或工程约束。
- 入口：`experiments.benchmark_routing`；验收目录 `configs/calibration-queue.json`、`step-queue.json`、`fresh-queue.json` 及其中每次运行的配置。分析使用公共 `reference_front`、`compare_front`、`migration_gate`。
- 配置：校准使用 seed 131–133、8192 次，先单独比较终点采样概率，再固定采样概率检查最小扩展与档距比例；共 18 次。选出的 compact 配置为 bounded 初始化、终点采样概率 0.95、最小比例 1.0，选择信息在 `selected-profile.json`；仍保留原 JSON 的 RRT 概率/比例和 standard 默认，不静默推广校准值。
- 独立验证：选择完成后冻结配置，200 m 工况使用未参与选择的 seed 141–145、32768 次，原参考、原始 RRT、compact 各五次，共 15 次；另用三个校准 seed 检查其他两工况。输入独立快照、工程参数一致，代码哈希保持不变，全部运行均找到可行候选。
- 输出：`outputs/validation/pilot-initialization-20261027/` 下 `calibration/`、`step-calibration/`、`all-calibration-comparison.json`、`fresh-confirm/`、`fresh-confirmation.json`、`compact-quick/`、`compact-quick-comparison.json`、`compact-repeat/`、`compact-jobs/` 与 `verification.json`。
- 独立结果：共同参考下，200 m IGD+ 中位数为原参考 0.140202、原始 RRT 0.245952、compact 0.211674。compact 相对原始 RRT 改善 13.94%，5/5 配对改善；相对原参考仅 3/5 改善，中位数仍退化 50.98%，不满足替换当前算法的质量门槛。epsilon 中位数分别为 0.352037、0.468750、0.385982。各次最少塔数中位数从原始 RRT 的 51 降为 compact 的 43，最好找到 36 塔可行路线，不能据此声称四目标整体优于原参考或达到全局最优。
- 其他工况：8192 次三 seed 检查中，苍南原始 RRT/compact IGD+ 为 0.053334/0.048514；楠溪江 100 m 为 0.059756/0.124871。100 m 的 compact 树尝试均达上限，只得到 0/0/2 条不同可行 RRT 种子，完整运行中位约 63.4 s；该参数不能直接作为通用默认。校准、单工况确认和最终算法验收范围分别保留。
- 软件验证：最终全仓 821 passed、6 skipped，专项 30 passed；跳过仍为四项外部 PostgreSQL 与两项历史归档夹具。前端断言、生产构建、实际模式/参数提交与历史/取消八项浏览器链路通过。compact seed 141 完整重复哈希一致；真实 8192 次 Jobs 发布成功，2309 条可行候选、123 代。各组仅 CPU，未占 CUDA 显存。
- 交付：界面显式提供初始化模式、阶段评价上限及 RRT 采样/步长参数；保持默认关闭且不推广 compact。正式 API 在已接受任务结束后保留命令/环境重载，正式只读浏览器检查另保存。后续按用户修订的方法补齐 A*+RRT 初始化流程，以完整组合评估，不继续用单项精度门槛阻断配套机制。
- Git：基础 `c2f838a`，本条与初始化实验实现、文档、助手知识一并本地提交，不推送。无确认应删除的历史产物；原始数据及矩阵不纳入提交。
- 状态：有效。

## 2026-10-27 选线模块化重构基线冻结

- 实验名：routing-modularity-baseline-20261027。
- 目的：重构前冻结同后端、同设备、同 seed 的逐候选行为，不以最终质量近似代替等价。
- 入口：`experiments/validate_routing_refactor.py`。固定源码为 `9ac409e14a0fedab0390f822eb177b99a14cc207`，独立源码快照和三工况输入位于验收目录的 `baseline.json`。
- 配置：小型确定性场景覆盖四种初始化模式、RRT 开关、NumPy/张量演化、reference/compiled_cpu/tensor 评价、CPU/CUDA/双 CUDA，以及初始化耗尽预算，共 28 组。
- 输出：`outputs/validation/routing-modularity-20261027/` 下 `synthetic-baseline.json`、`synthetic-p0.json`、`comparison-p0.json`。两个标为 incomplete-trace 的早期文件存在轨迹字段覆盖，不能作为验收证据。
- 结果：4731 次完整评价的坐标、目标、约束、来源顺序，父代/环境选择、各随机流最终状态、归档、塔数扩展、预算与插件 schema 全部相同。计时和显存峰值不参与语义相等判断。三真实工况 40 次基线运行已完成，后续重构另做配对验收。
- Git：本条随基线捕获工具和已批准的重构边界本地提交，不推送；原始数据、矩阵和验收输出不提交。
- 状态：有效。

## 2026-10-27 选线公共契约解耦验收

- 实验名：routing-modularity-p1-20261027。
- 目的：任务配置、结果类型、道路控制与输出目录工具抽取后保持行为等价。
- 入口：`experiments/validate_routing_refactor.py`；配置沿用已冻结的 28 组确定性矩阵。
- 输出：`outputs/validation/routing-modularity-20261027/synthetic-p1.json`、`comparison-p1.json`。
- 结果：4731 次完整评价及选择、随机流、结果、schema 与基线逐项一致；相关配置、上下文、PILOT、输出、插件、站址道路及目录工具测试 68 passed。测试的 EDT 监测点随实现移到公共道路模块，仍要求同一退距只计算一次。
- Git：基线 `edaecc8`；本条随公共契约抽取本地提交，不推送。无用户能力或参数变化，助手知识无新增内容。
- 状态：有效。

## 2026-10-27 选线初始化与预算边界验收

- 实验名：routing-modularity-p2-20261027。
- 目的：分开初始化编排、参考生成、塔数范围、几何修复与后处理，显式隔离填充变异依赖。
- 入口：`experiments/validate_routing_refactor.py`；配置沿用冻结的 28 组矩阵。
- 输出：`outputs/validation/routing-modularity-20261027/synthetic-p2.json`、`comparison-p2.json`。
- 结果：4731 次完整评价、选择、随机状态和结果与基线一致；初始化、PILOT、搜索、张量测试 40 passed。新增窗口测试验证阶段限制与总限制共用、历史只读、预算耗尽不产生评价。机械抽取的换行错误在收集期被发现并修正，未提交失败状态。
- Git：基础 `05637ec`；本条随初始化职责拆分本地提交，不推送。没有目标、参数或用户能力变化。
- 状态：有效。

## 2026-10-27 选线原生驱动与算子装配验收

- 实验名：routing-modularity-p3-20261027。
- 目的：分开 CPU/张量驱动、独立动作、选择 bundle 与最终归档，支持 Python 内部替换，不新增 HTTP 或配置参数。
- 入口：`experiments/validate_routing_refactor.py`；固定的 28 组同后端/设备/seed 轨迹。
- 输出：`outputs/validation/routing-modularity-20261027/synthetic-p3.json`、`comparison-p3.json`。
- 结果：4731 次评价、选择、随机状态、归档和 schema 全部与基线一致；专项 53 passed，包括八个 CPU/张量动作替换、两后端选择及范围替换、初始化与演化隔离、内部试探复用评价和分层导入约束。测试为填充初始化预留完整阶段预算后再检查演化替换，避免把没有进入演化误判为注入失败。
- 边界：原动作互斥概率、张量批量抽样与掩膜、CPU 末代额外未评价子代、张量独立初代选择均保留；张量仍使用原有显存检查。三真实工况的完整配对矩阵另行验收。
- Git：基础 `4d7eaef`；本条随原生驱动/算子和内部组合入口本地提交，不推送。无用户能力变化。
- 状态：有效。

## 2026-10-27 选线前端控制与展示拆分验收

- 实验名：routing-modularity-p4-20261027。
- 目的：将选线工作区的异步任务与历史控制、配置展示、结果展示分离，保持页面行为和请求一致。
- 入口：前端 `npm run test:routing`、`npm run build`；隔离 API/Worker 与浏览器验收脚本记录于验收目录。
- 输出：`outputs/validation/routing-modularity-20261027/browser/` 下 `browser.json`、`routing.png`、服务日志。
- 结果：选线前端断言、TypeScript 和生产构建通过；实际浏览器八项通过，包括参数恢复、PILOT CPU 锁定、地图点选/经纬度、两种禁区、真实任务、四目标对比/逐档指标、历史、刷新与取消；无页面错误，共享地图保持北向。临时服务使用独立场景和输出，代理明确指向临时 API。
- 限制：完整前端历史脚本在首项缺少 `outputs/cmaes_region_0.1/data_metadata.json` 时停止；这是历史夹具缺失，后续全局验收单独记录其余断言，不创建假正式实验填充该目录。
- Git：基础 `b0ba184`；本条随前端职责拆分本地提交，不推送。用户功能、HTTP 和默认值不变，助手说明无新增项。
- 状态：有效。

## 2026-10-27 选线模块化最终行为与资源验收

- 实验名：routing-modularity-final-20261027。
- 目的：确认外壳解耦与内部组件替换保留现有搜索行为，再恢复后续机制迁移的基础。
- 入口：`experiments/validate_routing_refactor.py`、`experiments.benchmark_routing`；配置与调度脚本保存于验收目录 `configs/`，资源/浏览器脚本随各组输出留存。
- 固定身份：原版源码 `9ac409e14a0fedab0390f822eb177b99a14cc207`；最终独立源码及 201 个文件 SHA256 见 `final-source.json`。三工况使用既有冻结历史输入；默认 JSON 的 SHA256 保持 `adcd50ecadae8b91351c6e12caec5ce0c944dbdccb8c9c3b82e9e86d7d87d0ad`。
- 配置：苍南 220 m、楠溪江 100/200 m；标准 NumPy/张量、PILOT 四初始化模式，种群 64，8192 次、seed 123/141；另有三个标准默认 32768 次及一个 bounded RRT 32768 次。共 40 次成对运行，每版 425984 次评价。张量初代改为显式交接已评价候选后，对受影响的六个配置再做 9 次配对、每版 147456 次评价；不重复无变化的 CPU 组。
- 输出：`outputs/validation/routing-modularity-20261027/` 下 `verification.json`、`real-comparison.json`、`final-tensor-comparison.json`、`synthetic-p5.json`、`comparison-p5.json`、`final-regression.xml`、`frontend-regression.json`、`resources-final/`、`browser/`、`runtime.json` 与 `runtime-browser.json`。旧 `resources/` 是中止的预检，不作为最终性能证据。
- 等价：40 次的 402467 条唯一候选和追加 9 次的 137461 条唯一候选，坐标、数量、目标、可行性、Pareto 次序、首次评价索引及全部语义 JSON 一致。小型 28 组另外覆盖重复评价请求与实际父代/环境选择，4731 次完整请求、所有随机流最终状态、归档、预算、扩展、代数及插件 schema 一致；包含 CPU、CUDA 与双设备。真实 NPZ 为去重档案，不把它表述为完整重复请求轨迹。
- 可替换性：独立替换八个 CPU/张量动作、初始化、选择、范围与多次试探生成均有测试；初始化填充与正式演化依赖隔离，已评价子代直接复用。张量初代显式接收初始化器选定的已评价集合，默认仍保留原范围内全部初期试探；有专项测试证明被排除的内部试探仍归档但不进入父代。
- 资源：固定源码、独立持久上下文、同一时刻一个搜索、暖启动后三次交替配对。NumPy 耗时中位 14.618→14.598 s，张量 CPU 8.834→8.887 s，PILOT bounded 17.965→17.863 s；峰值 RSS 3612.359→3614.113 MiB，约增加 0.049%，均未触发 10% 退化门槛。另在真实楠溪江 200 m、8192 次、CUDA 演化/compiled_cpu 评价测得 PyTorch 峰值分配 1.583→1.359 MiB，峰值保留同为 2 MiB；这不含 CUDA 驱动上下文，也不代表张量评价大场景的显存量。保留原有显存预算与批量原生操作。
- 软件验证：当前全工作区 845 passed、6 skipped。跳过为四个外部 PostgreSQL 和两个缺失历史场景/夹具。前端选线断言与生产构建通过；其余 28 个前端测试文件通过，两个旧实验夹具文件缺失的测试显式跳过。隔离真实浏览器八项主流程及两项 404/过期历史保护通过；正式只读三项通过，无页面错误或优化/数据写入。
- 运行：正式 API 在一个已接受任务终止后保留原命令/环境重载；PID、健康及默认策略核对见 `runtime.json`。正式地址 `http://10.28.0.176:5176/`。本轮只清理已经完成的前端测试临时编译目录；原始输入、有效历史产物与工作区其他改动保留。
- 文档与助手：算法边界、代码地图、测试策略、运行入口、前端规格均同步。没有新增用户操作、目标、参数或算子选择 UI，助手知识核对后无需增加说明。
- Git：分阶段基线 `edaecc8`、契约 `05637ec`、初始化 `4d7eaef`、原生驱动 `b0ba184`、前端 `e00449d`；本条随最终显式初代交接、对照工具、测试和文档本地提交，不推送。原始数据、矩阵和不属于本轮的坐标改动不纳入提交。
- 状态：有效。

## 2026-10-27 PILOT 全组件续迁基线冻结

- 实验名：pilot-components-p0-20261027。
- 目的：以模块化版本为起点，先完成 CPU 组件正确性，全部迁完后统一诊断求解质量。
- 入口：`experiments/validate_routing_refactor.py`；冻结原函数、迁移契约及模块化专项测试。
- 配置：既有 28 组 CPU/CUDA/双设备、旧初始化模式、RRT 开关与预算边界；源提交 `b2d04a4`，PILOT 来源保持固定提交。
- 输出：`outputs/validation/pilot-components-20261027/baseline.json`、`baseline-trace.json`。
- 结果：4731 次完整评价基线已冻结；原函数、接入与模块化专项回归通过。A* 三维代价、长度按最大档距换算和独立 CPU 驱动已获确认；不以迁移阶段质量收益阻断后续组件。
- Git：本条与续迁权威规格本地提交，不推送；工作区其他坐标改动与数据保留。
- 状态：有效。

## 2026-10-27 PILOT CPU 运行适配与独立入口

- 实验名：pilot-components-p1-20261027。
- 目的：建立私有运行状态、米制半径、原候选接受与评价身份，独立入口先委托现有 CPU 行为。
- 入口：`experiments.validate_pilot_components`、`experiments/validate_routing_refactor.py`、`tests/test_pilot_components.py`。
- 配置：三冻结工况，CPU/compiled_cpu，种群 64、8192 次、seed 123，机制 cpu_driver；独立 Jobs 在苍南同配置发布。
- 输出：`outputs/validation/pilot-components-20261027/p1/`、`p1-trace.json`、`p1-compatibility.json`。
- 结果：三次均完成精确 8192 次、全部可行候选经 CPU 复核，真实 Jobs 成功。28 组旧路径全部 4731 次完整评价、选择与随机状态保持；原参数值不变。原函数分支、长度换算、状态隔离、配置和基准默认行为专项测试通过。首轮 Job 因临时数据库提前建目录导致目录创建失败，修正后只补跑 Job，未重复三工况。未计算质量指标。
- Git：基础 `5da6ae0`；本条随运行适配、验证工具与文档本地提交，不推送。
- 状态：有效。

## 2026-10-27 PILOT 多尺度三维 A* 正确性迁移

- 实验名：pilot-components-p2-20261027。
- 目的：保留原 A* heap、松弛和回溯，适配 DEM 三维代价、当前塔基/档段几何及多尺度种子。
- 入口：`experiments.validate_pilot_components`，原 `_astar_on_binary_grid` 夹具与 `tests/test_pilot_components.py`。
- 配置：三冻结工况，CPU/compiled_cpu，种群 64、8192 次、seed 123，机制 cpu_driver/astar。
- 输出：`outputs/validation/pilot-components-20261027/p2/`；P1 的隔离重放在 `p1/job-isolated/`。
- 结果：三次均完成精确预算，A* 尝试、成功、唯一/重复/不可行种子按真实值记录，可行档案经 CPU 复核。受控内核路径与原函数一致，另覆盖三维绕开高程、跨水不落塔、人工禁跨和实际搜索接入。未计算 IGD+/epsilon 或调参。
- 隔离修正：P1 首次 Job 发布依赖环境变量，实际落到 `outputs/cpu-components-job/`；P2 同名保护拒绝覆盖。验证工具现显式临时设置发布根并恢复环境，P1/P2 分别在各自隔离根重放成功，有回归测试证明外部目录不写入。原首次产物保留，未删除或覆盖。
- 文档/助手：已记录邻接几何差异；助手只描述已实现的独立 CPU 与 A*，不声称完整迁移或质量提升。
- Git：基础 `f45d7de`，本轮本地提交，不推送。
- 状态：有效。

## 2026-10-27 PILOT 混合初始化与动态塔数采样

- 实验名：pilot-components-p3-20261027。
- 目的：迁移原 A*/RRT 构建、随机塔数/基线路径填充与有界重复回退，保留连续米坐标和动态范围。
- 入口：`experiments.validate_pilot_components`、`tests/test_pilot_components.py`、前端 routing 断言及构建。
- 配置：三冻结工况，CPU/compiled_cpu，种群 64、8192 次、seed 123，hybrid 模式和 cpu_driver/astar/rrt。
- 输出：`outputs/validation/pilot-components-20261027/p3/`。
- 结果：三工况实际初代均为 64 个唯一完整评价候选；来源分别为 A*/RRT/填充 3/16/45、1/16/47、3/16/45，全部运行完成精确预算并复核可行档案。真实隔离 Jobs 发布成功；固定小输入重复结果一致。原弧长采样对照、极小预算复用、旧模式与插件/助手回归 44 passed，相关混合/配置测试 50 passed；前端断言和生产构建通过。未计算质量收益。
- 兼容：旧模式不变；UI 新混合模式显式声明 A*，RRT 切换保留其余机制，避免只支持 RRT 时的覆盖写法丢掉新机制。助手同步说明，其他坐标说明仍保留未提交。
- Git：基础 `9cf88e6`，本轮本地提交，不推送。
- 状态：有效。

## 2026-10-27 PILOT 独立演化、邻近交叉与父代重选

- 实验名：pilot-components-p4-20261027。
- 目的：接入原中性交配选择、最近点双向交叉、有限索引重选和编码后复核，独立 CPU 循环共享当前排序与账本。
- 入口：`experiments.validate_pilot_components`、`tests/test_pilot_components.py`、关闭增强的完整轨迹捕获。
- 配置：三冻结工况、CPU/compiled_cpu、种群 64、8192 次、seed 123；hybrid 初始化，cpu_driver/astar/rrt/nearby_crossover/distinct_parents。
- 输出：`outputs/validation/pilot-components-20261027/p4-verified/`、`p4-trace.json`、`p4-compatibility.json`。旧 `p4/` 是中止诊断，不作为完成矩阵。
- 结果：三工况与真实 Jobs 完成精确预算，保存交叉调用/候选/接受及父代重选计数，可行档案经 CPU 复核。原交叉候选顺序和提前退出、父代私有 RNG 状态对照通过；专项累计 66 passed。28 组旧路径全部评价/选择/随机流与基线一致。未计算收益指标，耗时与原始可行计数仅作记录。
- 修正：受控回归发现本次算子已复评的父代仍携旧评价序号造成重复计费，按本次账本中该坐标的最新身份复用后重放矩阵；同时让参考初始化 RRT 与增强算子共享同一私有适配器，旧默认注入路径不变。
- Git：基础 `45db695`，本轮本地提交，不推送。
- 状态：有效。

## 2026-10-27 PILOT 独立自适应多试探变异

- 实验名：pilot-components-p5-20261027。
- 目的：迁移原独立概率触发和围绕同一原始塔位的多次极坐标试探，保留接受顺序与私有随机流。
- 入口：`experiments.validate_pilot_components`、`tests/test_pilot_components.py`。
- 配置：三冻结工况、CPU/compiled_cpu、种群 64、8192 次、seed 123；hybrid 加 P4 机制及 path_mutation。
- 输出：`outputs/validation/pilot-components-20261027/p5/`。
- 结果：三次完成精确预算，实际记录变异调用、抽样、完整评价和接受；所有可行档案经 CPU 复核，隔离真实 Jobs 成功。原提案逐坐标和两个 RNG 最终状态对照通过；交叉/变异可同一子代依次发生；一试探窗口与父代不变测试通过。相关累计 62 passed，配置/投影边界专项 55 passed。未调参或计算质量收益。
- Git：基础 `9d69023`，本轮本地提交，不推送。
- 状态：有效。

## 2026-10-27 PILOT 删塔、平滑与逐塔 VNS

- 实验名：pilot-components-p6-20261027。
- 目的：迁移删塔捷径、水平转角平滑和逐塔高斯 VNS，核对原控制流与目标语义。
- 入口：`experiments.validate_pilot_components`、原函数逐提案对照测试。
- 配置：三冻结工况、CPU/compiled_cpu、种群 64、8192 次、seed 123；hybrid 与 P5 机制增加 shorten/smooth，VNS 本轮只做函数级验证。
- 输出：`outputs/validation/pilot-components-20261027/p6/`，每工况独立子目录及日志。
- 结果：三工况和苍南隔离 Jobs 均完成，完整评价次数准确，所有可行档案经 CPU 复核；删塔和平滑均有实际完整评价与接受计数。源函数逐提案、返回路径与两个随机流一致；含零/单塔、耗尽窗口和半径单位试探数回归，累计专项 50 passed。三个独立进程并行运行，耗时不作串行速度比较。未计算质量收益。
- Git：基础 `99eb494`，本轮本地提交；助手同步已实现可选后处理，不宣称 VNS 已接主循环。
- 状态：有效。

## 2026-10-27 PILOT 周期精英局部搜索

- 实验名：pilot-components-p7-20261027。
- 目的：把已对照 VNS 接入环境选择后的可行极值/稀疏精英调度，验证周期与编码后再次接受。
- 入口：`experiments.validate_pilot_components`、`tests/test_pilot_local_search.py`。
- 配置：三冻结工况、CPU/compiled_cpu、种群 64、8192 次、seed 123；P6 全部机制增加 elite_local_search。
- 输出：`outputs/validation/pilot-components-20261027/p7/`，独立三进程与苍南 Jobs。
- 结果：三工况完成精确预算，VNS 在真实主循环产生抽样、完整评价和接受，编码后接纳及最终存活另记，全部可行档案经 CPU 复核，Jobs 成功。受控原精英顺序、1/4/7 代触发、分配额度及编码丢失改善拒绝验证通过，累计专项 53 passed。最初集成夹具允许零塔直达，无可扰动塔；改为必须落塔的工况后证实实际 VNS 接入。未计算质量收益。
- Git：基础 `151c35b`；本轮本地提交，同步助手已实现能力，不推送。
- 状态：有效。

## 2026-10-27 PILOT 全局注入、存活刷新与精确去重

- 实验名：pilot-components-p8-20261027。
- 目的：接入原每代全局探索、连续存活计数和环境选择前精确去重，保护非支配候选与实际初代来源。
- 入口：`experiments.validate_pilot_components`、`tests/test_pilot_global_search.py`。
- 配置：三冻结工况、CPU/compiled_cpu、种群 64、8192 次、seed 123；P7 全部机制增加 global_injection/population_dedup。
- 输出：`outputs/validation/pilot-components-20261027/p8/`，独立三进程及苍南隔离 Jobs。
- 结果：全部完成准确预算及可行档案 CPU 复核，真实全局窗口有评价和新身份存活，初始化来源未被覆盖。原全局阶段顺序、父代抽样/随机流、存活计数和重复代表选择对照通过；含阈值前注入、只删停滞受支配者、精确微小坐标差、消失重现与去重回退。累计专项 59 passed，补充原全局控制流后全局专项 7 passed。未计算质量收益。
- 修正：专项检查发现新增来源计数函数与目标塔数参数重名，已改为独立名称，并重跑原混合填充回归。
- Git：基础 `faacf36`；本轮本地提交，同步助手说明，不推送。
- 状态：有效。

## 2026-10-27 PILOT 全组件正确性与软件验收

- 实验名：pilot-components-p9-20261027。
- 目的：冻结全部适用 CPU 组件，核对标准路径保留、当前模型精确复核及真实软件流程。
- 入口：全仓 pytest、前端 test:routing/build、`experiments.validate_routing_refactor`、三工况验收与隔离 Playwright。
- 配置：三冻结工况、种群 64、8192 次、seed 123；完整机制和 hybrid。质量诊断协议另冻结 seed 1001–1005，未用于既有校准。
- 输出：`outputs/validation/pilot-components-20261027/p9/`、`p9-trace.json`、`p9-compatibility.json`、`p9-browser/`。
- 结果：三次准确完成 8192 次并通过可行档案 CPU 复核；同 P8 的全部候选/目标哈希一致，新增观测没有改变完整组轨迹。28 组旧路径全部 4731 次完整评价、选择与随机流一致。全仓 899 passed、6 skipped（原有外部服务/场景条件）；前端选线断言和构建通过。真实隔离浏览器完成完整机制历史加载、RRT 切换不丢算子、实际 UI 重提、北向地图、保存/刷新、取消保留旧结果，页面错误为零。
- 修正：同粗格 A* 成功/失败缓存补全；小初代池的精英上限按配置规模；旧测试把现已实现 A* 当未知机制，改用真正未知名称。来源摘要区分内部评价与最终新存活身份。
- 文档/助手：更新源码映射、模块地图、CLI、机制摘要与助手能力，旧模型和默认策略不变。本轮不计算质量或调参。
- 独立性/运行：只含选择性暂存内容的源码快照另通过 895 passed、6 skipped；正式 API 确认空闲后保留命令/环境重载，只读正式浏览器检查未发送写入请求，默认仍为 standard、RRT 关闭。
- Git：基础 `c931258`；完成后本地提交，不推送。
- 状态：有效。

## 2026-10-27 PILOT 全组件冻结质量诊断

- 实验名：pilot-components-p10-20261027。
- 目的：所有适用组件迁移验收后，统一检查完整组与四个功能组移除；不以单组件收益作为迁移门槛。
- 入口：`experiments.benchmark_routing`；输出目录中的 `coordinator.py`、`summarize.py`、`finite-probe.py` 保存调度与汇总代码。
- 配置：源码冻结为已提交版本 `9e2310c950914b530b12b600d5d3898ba1dc4cd7` 的独立副本，未混入工作区其他坐标修改。三冻结工况；种群 64、完整评价 32768 次；seed 1001–1005。standard-cpu、standard-tensor、full、without-initialization、without-crossover-mutation、without-local、without-global，共 105 次独立组合；full 的 seed 1001 每工况再复跑一次，共 108 次。
- 分组：full 显式启用所有迁入组件，包括原默认关闭的内嵌 shorten/smooth，不冒充原项目默认配置。初始化组移除 hybrid/astar/rrt；交叉变异组同时移除父代重选；局部组同时移除周期 VNS 与内嵌删塔/平滑；全局组只移除 global_injection。完整分组与解析参数见 protocol.json。
- 输出：`outputs/validation/pilot-components-20261027/p10/`。`report.json` 保存共同参考下的逐次指标、四目标范围、首次可行、代数、耗时和内存；`diagnosis-facts.json` 保存阶段与来源汇总；`validation-summary.json` 保存独立复现核对；每工况保留共同参考和 normalization JSON。
- 完整性：108 次共完成 3,538,944 次搜索评价，全部准确用满预算；105 个独立组合全部找到可行解，可行候选均经原 CPU 复核。三个复跑的坐标、塔数、目标、可行标记、Pareto 索引和评价序号逐数组一致（仅排除墙钟时间）；源码/输入哈希不变，快照不是原文件硬链接。
- 资源：最多 36 个独立 CPU 进程，数值库各 1 线程；没有使用 GPU。并发抽查合计约 69.13 GiB RSS，单次进程峰值约 4.04 GiB。表外耗时保留为并发墙钟记录，不能用来声称串行加速。

IGD+ 五 seed 中位数如下，越小越好；每列使用自己的共同经验前沿及 min/range，只能在同一工况内比较。经验前沿不是全局最优证明。

| 组 | 苍南 220 m | 楠溪江 100 m | 楠溪江 200 m |
| --- | ---: | ---: | ---: |
| standard-cpu | 0.043789 | 0.390591 | 0.202486 |
| standard-tensor | 0.041125 | 0.378088 | 0.208125 |
| full | 0.080933 | 0.123338 | 0.160397 |
| without-initialization | 0.098934 | 0.163932 | 0.185462 |
| without-crossover-mutation | 0.091343 | 0.144846 | 0.259096 |
| without-local | 0.094110 | 0.105775 | 0.119801 |
| without-global | 0.084999 | 0.127800 | 0.171349 |

结果解释：

- full 相比 standard-cpu 的 IGD+ 中位数在楠溪江两组较低、苍南较高。逐 seed 配对胜出为苍南 2/5、楠溪江 100 m 5/5、200 m 2/5；不能把中位数差异写成每个 seed 或每个工况都更好。full 的 epsilon 中位数分别为 0.193957、0.220130、0.303064；共同参考精确覆盖比例中位数约为 0.53%、0.75%、0.20%，也没有形成对标准组的全面优势。
- without-local 在楠溪江两组的 IGD+ 中位数更低，但逐 seed 仅 1/5 和 3/5 优于 full；尤其 100 m 的中位数与配对结果方向不同，不能据此直接判断 VNS 应关闭。该移除组还同时改变了内嵌后处理、评价分配和实际代数，并没有单独隔离 VNS。
- 编码保留是明确的诊断信号：五 seed 累计局部 raw 改善到 encoded 仍改善，苍南为 627→101（16.1%），楠溪江 100 m 为 1023→36（3.5%），200 m 为 748→100（13.4%）。对应局部阶段使用约 22.3%、41.8%、29.6% 的完整预算。源控制流已正确保留；当前模型下重采样和修复会损失不少局部改善，后续应单独检查，不能先把它当作迁移错误或唯一质量原因。
- 代数与上界调度也不同：标准组代数中位数均为 512，full 为 32/52/37；最终塔数上界中位数为 23/116/91，标准为 139/230/187。内部试探共用评价预算，但扩展仍按代数触发，这是已保留的调度事实，不能把较少代数直接解释为提前停止。
- 楠溪江 100 m 的候选生成与修复衔接值得继续诊断：五 seed 的初始化有 1215 次完整评价后塔数越出活动范围，全局阶段有 2899 次；全运行累计 RRT 迭代约 1309 万次。FE 相同不代表节点/边检查工作量相同。需要分别研究净有效种子率、编码及预算分配，不能仅靠继续增加所有搜索调用。现有计时未单独拆出局部/全局几何开销，本轮不作精确阶段耗时归因。
- 有限目录穷举：对 9 个固定候选点、0–3 塔的有序不重复目录共评价 586 条，19 条可行；两种连续搜索在独立 2048 次 sanity check 中都覆盖该目录前沿。目录是连续空间的有限子集，不能据此证明连续问题全局最优；完整定义与结果见 finite-catalogue.json。
- 结论：组件正确迁入与实际接入已验证；质量具有工况与 seed 差异。当前证据支持先诊断编码损失、有效种子和预算/上界调度，再另立质量优化实验。本轮未调参、未切默认、未推进张量化。
- 软件核对：移除界面已过期的“尚待统一诊断”描述；前端生产构建和正式页面只读检查通过，页面错误与写入请求均为零。现有助手功能说明仍准确，不新增调用能力。
- Git：算法来源 `9e2310c`；本条、必要的界面质量状态说明随诊断结果本地提交，不推送。
- 状态：有效。

## 2026-10-27 完整 PILOT 张量化基线与性能剖析

- 实验名：pilot-acceleration-t0-20261027。
- 目的：用户已授权完整 PILOT GPU 批处理；先冻结当前 CPU 版，定位新组件热点并验证剖析不改搜索结果。
- 入口：现有 `experiments.benchmark_routing`，输出中的 run-profiles.py/run-replays.py 分别使用 cProfile 与未插桩重放。
- 配置：源提交 `d477806` 的独立源码，三冻结工况，完整机制、CPU/compiled_cpu，种群 64、2048 次评价、seed 123；所有参数和工程输入保存到 manifest。
- 输出：`outputs/validation/pilot-acceleration-20261027/`，各工况 profile/replay、pstats、函数累计时间与 t0-replay-validation.json。
- 结果：三工况剖析前后候选/目标哈希与准确预算一致，可行档案经 CPU 复核。未插桩耗时约 3.90/119.79/37.06 秒；本轮三个独立 CPU 进程并行，不是无争用串行速度结论。cProfile 的楠溪江 100 m 样本中 RRT 累计约 102.89 秒，A* 约 44.28 秒；200 m 样本 A* 约 33.14 秒，投影约 6.90 秒。函数累计时间包括被调用者且相互嵌套，不能相加为阶段总时长；带 profiler 的时间不作加速基准。初始化/候选几何确为重要热点，只加速排序不足。
- 设计：用户确认单线路内部试探/接受顺序保留、跨线路固定批次并行记账；CPU/GPU 用固定提案对照，GPU 自身 seed 复现，不要求跨后端整轨迹相同。契约与 T0–T9 阶段已写入迁移权威文档。
- 资源：开始检查时两张 24 GiB RTX 4090 均有其他计算进程且高利用率；未终止外部进程，正式 GPU 基准须另核对占用。
- Git：基础 `d477806`；本条与已确认执行契约先行本地提交，不推送。
- 状态：有效。

## 2026-10-27 完整 PILOT 原生张量评价与批量账本

- 实验名：pilot-acceleration-t1-20261027。
- 目的：增加设备常驻评价结果入口和共享窗口张量请求，避免新驱动每条线路反复转换，保持现有 CPU/标准张量行为。
- 入口：`tests/test_pilot_tensor_runtime.py`、原路径回放、输出中的 validate-native.py；苍南隔离 Jobs。
- 配置：CPU/CUDA:0、float64；三冻结工况各抽取 96 条真实候选，对照当前原 CPU 的四目标、八项违规和可行性。Jobs 使用 T0 苍南完整组、2048 次、种群 64。
- 输出：`outputs/validation/pilot-acceleration-20261027/t1-native-validation.json`、t1-legacy-trace.json、t1-legacy-compatibility.json、t1-job/。
- 结果：三工况的 CPU/CUDA 原生结果均满足既有数值容差，可行性逐条一致；24 项原生/旧张量/窗口回归通过，补充 CUDA 分块后原生专项 9 passed。28 组全部旧候选轨迹与冻结基线一致；真实 Jobs 成功。覆盖人工区域、补齐位 NaN、零塔、空批、非法数量及总/阶段预算耗尽；改变 CPU/CUDA 评价微批次仍返回相同结果。
- 实现：`TensorEvaluationBatch` 返回设备数值，违例归一化表达式供标量与张量共用；`evaluate_tensors` 先按剩余额度截断，再计算并记录所有请求，档案在明确批次边界转 CPU。完整 PILOT GPU 驱动尚待后续阶段接入，不将本入口当成整链加速完成。
- Git：基础 `ba4d901`，本阶段验证后本地提交；没有用户功能/参数变化，助手能力说明仍准确，不推送。
- 状态：有效。

## 2026-10-27 完整 PILOT 批量几何预筛

- 实验名：pilot-acceleration-t2a-20261027。
- 目的：建立不调用四目标评价的张量塔基、档段与完整路径合法性查询，为投影/修复/生成提供设备预筛。
- 入口：`tests/test_pilot_tensor_geometry.py`、输出中的 validate-geometry.py。
- 配置：CPU/CUDA:0、float64；小型人工区/相切/重叠/转角/无效 padding 样例与两种工作空间；三冻结工况各 96 条真实候选。
- 输出：`outputs/validation/pilot-acceleration-20261027/t2a-geometry-validation.json`。
- 结果：三工况 CPU/CUDA 路径布尔值与原 CPU 完整可行性逐条一致；几何与 native 累计 15 项通过，补充精度/形状拒绝后几何专项 7 passed。实际验证路径分块并且预筛没有调用完整目标评价；有效塔位非有限值拒绝也已补测。点、路径和塔对轴均控制工作量，近阈值/人工几何回算单独计数，不计作完整目标请求。
- Git：基础 `e286cfc`；T2 拆成已可独立验证的几何查询与随后路径处理子步，本子步先提交。没有新增用户功能/参数，不推送。
- 状态：有效。

## 2026-10-27 完整 PILOT 张量投影与路径重采样

- 实验名：pilot-acceleration-t2b-20261027。
- 目的：按当前 CPU 净距与投影字典序、重复点和二维弧长插值实现设备路径处理，不混入编码质量优化。
- 入口：`tests/test_pilot_tensor_paths.py`、输出中的 validate-paths.py。
- 配置：CPU/CUDA:0、float64；受控阻塞/人工区域/无解投影/重复端点/不同塔数样例；三冻结工况各 20 个投影点及 12 条变长路径。
- 输出：`outputs/validation/pilot-acceleration-20261027/t2b-path-validation.json`。
- 结果：小型 CPU/CUDA 投影逐坐标与原版一致，保留首次成功方环和距离/净距平局；三工况 GPU 投影仍完全一致，重采样最大坐标误差约 4.55e-12 m，固定端点与父代未改变。相关累计 33 passed，统一 config/显存释放入口后路径专项 10 passed。Torch stable argsort 的参数形式在初始专项中发现并修正后复验。有效中心不构建多余净距场；点/候选轴分块和显存检查不改变投影结果。
- 实现：TowerBatch 增加复制、补齐与掩膜合并，处理过程中不转成逐条 NumPy 路径；净距场保留 CPU float32 EDT 数值，只在任务内延迟上传并可显式释放。有限档距修复另在 T2c 接入。
- Git：基础 `fc96301`；当前子步骤与权威规格/模块地图同步，本地提交，不推送。
- 状态：有效。

## 2026-10-27 完整 PILOT 张量有限修复与采样组合

- 实验名：pilot-acceleration-t2c-20261027。
- 目的：保留最长档插塔与每塔首次合法试探，将独立塔位/线路几何操作批量化，并组合既有重采样和投影。
- 入口：`tests/test_pilot_tensor_repair.py`、输出中的 validate-repair.py，原有完整路径回放。
- 配置：CPU/CUDA:0、float64、固定标准正态提案；有限次数不足/充分、阻塞中点、父代不变及未触发插塔的不可行线路；三冻结工况各 12 条真实路径重复采样。
- 输出：`outputs/validation/pilot-acceleration-20261027/t2c-repair-validation.json`、t2-legacy-trace.json、t2-legacy-compatibility.json。
- 结果：受控修复与原 CPU 逐坐标一致，最长档顺序和次数截断保留；实际三工况 GPU 固定 seed 输出完全复现，插塔未超过原次数，CPU 目标/几何核对一致。仍不可行的候选按真实值保留，没有假报可行。底层累计 35 passed，随后补充提案格式和分配前失败检查；28 组旧路径轨迹全部一致。
- 显存：修复、投影、压缩的预算检查前移至大数组复制/分配之前；正式执行只生成当前逻辑轮的随机平面，不堆积多轮提案。
- Git：基础 `bd7be0d`；T2 子步完成后本地提交，不推送。
- 状态：有效。

## 2026-10-27 完整 PILOT 设备候选与种群选择

- 实验名：pilot-acceleration-t3-20261027。
- 目的：在设备上保存已评价候选，实现中性锦标赛、精英顺序、精确去重及连续存活；保持未评价候选不能入选。
- 入口：`tests/test_pilot_tensor_population.py`、输出中的 validate-population.py。
- 配置：CPU/CUDA:0、float64；受控平局、不同父代有限重试、CV 容差阶梯、符号零、补齐位与消失后重现；三冻结工况各 96 条路径加 10 个重复槽位。
- 输出：`outputs/validation/pilot-acceleration-20261027/t3-population-validation.json`。
- 结果：累计底层 50 passed；三个工况的 rank、拥挤度、去重后 64 个评价序号和存活计数均与固定输入序号的 CPU 对照一致。精英极值/稀疏顺序一致；唯一数不足时原池回退。GPU 使用已确认的稳定输入序号平局规则。
- 实现：身份比较实际塔数与有效 float64 位型，补齐和容量不影响身份；仅保存上一代存活状态，没有设备历史栈。
- Git：基础 `b7e13f5`；对应规格和模块地图同步，本地提交，不推送。
- 状态：有效。

## 2026-10-27 完整 PILOT 张量变异与重组流水线

- 实验名：pilot-acceleration-t4-20261027。
- 目的：在设备候选之间执行原交叉、独立变异、删塔和平滑，保护内部试探、接受、重编码及预算行为。
- 入口：`tests/test_pilot_tensor_variation.py`、输出中的 validate-variation.py。
- 配置：CPU/CUDA:0、float64、相同确定性或显式极坐标提案；三工况各 12 个真实父代、6 个子代，两个评价微批次设置下重复。
- 输出：`outputs/validation/pilot-acceleration-20261027/t4-variation-validation.json`。
- 结果：14 passed；单线路 CPU 请求、接受结果及父代不变验证通过，多线路固定提案与单独执行一致。三个工况分别完成 81/51/73 个完整评价，所有目标和可行性经当前 CPU 全量复核；同 seed 在不同评价微批次下提案、评价序号和子代完全复现。零额度、部分额度和本次调用重查父代身份均通过。初次并行提案测试误用了 float32，显式修正为约定的 float64 后复验。
- Git：基础 `28160c4`；独立算子阶段完成，本地提交，不推送；尚未切换软件默认策略。
- 状态：有效。

## 2026-10-27 PILOT 交叉、独立变异与 VNS 批量调度受控验收

- 实验名：pilot-acceleration-vns-batch-20261027。
- 目的：按用户收紧后的范围补齐 VNS 批量接口，验证三算子逐次接受与 CPU 一致；不启动完整性能或质量实验。
- 入口：`tests/test_pilot_tensor_variation.py` 中既有确定性算子/固定变异测试、`tests/test_pilot_tensor_vns.py` 的一个受控测试。
- 配置：CPU/CUDA:0、float64；VNS 两条线路、固定正态提案与选点顺序，快速/完整邻域、充分/部分/零阶段额度。交叉与独立变异在既有测试内补充逐次接受和预算检查。
- 输出：pytest 终端结果，无新增冻结工况产物。
- 结果：仅直接相关的 10 项参数化测试全部通过；VNS 两条线路逐次接受/拒绝与 CPU 一致，包含实际接受和拒绝；父代坐标不变，所有返回候选均已完整评价，预算外状态不会被接受。交叉和独立变异的逐次接受、父代及额度检查也通过。
- 边界：未重放旧路径，未重复三冻结工况；未启动 T6/T8/T9，也不作速度判断。完整 GPU 主循环尚未接通，助手可见软件能力未变化，无需修改助手功能说明。
- Git：基础 `adecdc5`；本步有效改动与权威文档同步，本地提交，不推送。
- 状态：有效。

## 2026-10-27 张量化独立审查与瓶颈复测

- 实验名：tensor-audit-e27b156-20261027。
- 目的：按用户新的验证请求，独立核对当前张量化的正确性、实际接入范围与进一步加速机会；不实现新搜索机制或切换默认后端。
- 源码：真实候选与计时使用 `e27b15687804edcb79de58bbec6a9f5743db92c1` 的干净 Git 快照；全仓回归另在当前工作区运行。未提交的坐标改动不混入计时源码。PILOT CPU 的 driver、hybrid、RRT、A* 与冻结 CPU 基线 `d477806` 逐字节相同。
- 入口与输出：`outputs/validation/tensor-audit-e27b156-20261027/` 下 `audit.py`、`polygon_probe.py`、`summary.json`、`real-evaluators.json`、`current-cpu-replay.json`、`polygon-fallback.json`、回归 XML 和临时差分/错误复现脚本。
- 配置：只读使用三工况已有独立快照；每工况用 seed 7123 抽取 128 条候选，再加入 64 条扰动候选，共 576 条。float64、RTX 4090 cuda:0；原 CPU、compiled_cpu 与原生张量评价对照，张量微批次分别为 17/256。组件计时在完整回归结束后预热并顺序运行三次，数值库线程设为 1；期间另有秒级 CPU 边界复现，未与其他长时实验并行。未增加正式实验任务或修改场景。
- 正确性：576 条的可行性与原 CPU 全部一致，四目标、八项违规及总违规均通过既定容差；张量目标最大绝对误差约 `5.46e-12`。当前全仓 965 passed、6 skipped，跳过仍为四个外部服务和两个历史场景/夹具条件；CUDA/双卡用例实际运行。另有 210 组受控路径算子对照、200 个随机重复候选池和 19000 次接受判断对照通过。
- 尚存问题一：`tensor_repair.sample_routes` 首次投影后调用严格保留终点的通用去重；末塔与终点近重复时，会在 CPU 允许重采样并恢复终点之前抛错。32×32 合成场景、建筑条带第 26 列、终点 `(28-1e-9, 8)`、25 塔，CPU 正常返回，张量 CPU/CUDA 均报 `PILOT path deduplication changed fixed endpoints`。末塔距终点约 `3.85e-11 m`。这属于采样流程边界，不能通过全局去掉终点保护草率解决。
- 尚存问题二：前次审查的标准张量驱动自定义修复漏掉扩展代首个子代仍可复现；4 个子代只调用注入修复 3 次。默认策略不受该注入问题影响。本轮仅确认并记录两项 P2，没有修改产品代码。
- 固定候选评价：每次 192 条，统一列表入口、预热后三次中位数，compiled_cpu→CUDA 分别为苍南 `16.303→7.794 ms`、楠溪江 100 m `166.938→33.781 ms`、200 m `125.491→27.089 ms`，约 2.09/4.94/4.63 倍。该口径包含候选转换/回传，但不含场景上传、初始化与发布，不能当作完整 PILOT 的加速倍数。
- 当前完整 CPU 热点：楠溪江 100 m、完整 PILOT、种群 64、2048 次、seed 123，单次串行搜索及归档/CPU 复核共 `122.717 s`，结果哈希与冻结回放一致。轻量函数计时为 RRT 157 次 `75.233 s`、A* 三次 `23.815 s`，两者无相互嵌套，合计约 80.7%；完整评价 `1.904 s`、排序 `0.0247 s`。初始化 `70.357 s` 与规划器/评价存在包含关系，不能再次相加。本轮只跑一次真实完整搜索，不据此给出稳定端到端速度倍率。
- 人工区域回退：对同一批 192 条苍南线路，增加与其无关的角落禁跨多边形，目标/可行性不变，但 CPU 全量复核从 0 条变为 192 条；原生 GPU 评价三次中位数由 `7.054 ms` 变为 `310.433 ms`。现有实现遇任意人工区域就复核全批，具备采用保守包围盒预筛再精确检查的明确优化机会；不能删去精确边界检查。
- 结论与边界：标准张量后端已接入；完整 PILOT GPU 主循环仍未接通，配置仍明确拒绝 PILOT 的 tensor/CUDA 组合。组件通过不代表完整 GPU 算法验收完成。进一步实现应先处理上述边界，再接通批量驱动；主要时间机会在 RRT/A* 的重复容器构造与节点/边检查、人工区全批回退，以及设备诊断同步和无效批次成员。未启动完整 GPU 容量/质量实验，不承诺尚未测量的收益。
- 文档/助手：本次无用户能力、参数或默认值变化，助手功能说明无需新增；验收与限制仅追加于本记录，未建立重复结论文档。没有发现需删除的过期产物，原始输入及既有有效输出保留。
- Git：审查基线 `e27b156`；本条作为独立审查记录本地提交，不推送。
- 状态：有效。

## 2026-10-27 PILOT 采样终点与替换修复边界修正

- 实验名：pilot-batch-boundaries-20261027。
- 目的：按已核实问题修复临时终点去重及扩展代修复替换接口，不改变默认搜索规则。
- 入口：`test_sampling_resamples_a_temporarily_deduplicated_endpoint`、`test_expansion_probe_uses_the_same_injected_repair_as_other_children`，受影响路径处理测试。
- 配置：32×32 合成场景、25 塔、末塔近终点、CPU/CUDA；标准张量驱动 4 个子代的扩展代，显式替换修复。
- 结果：修改前 3 个参数化回归全部失败，修复后及路径相关共 13 passed。采样只在自己的临时路径允许去掉近重复终点，随后按 CPU 口径重采样恢复接入点；通用去重仍会拒绝改变终点。扩展代 4 个子代均恰好使用指定修复，默认边界探查不重复修复。
- 输出：pytest 终端结果。未跑三冻结工况或性能实验。
- Git：基础 `90ef0b4`；权威规格同时记录本轮完整驱动和固定对照协议，本地提交，不推送。
- 状态：有效。

## 2026-10-27 完整 PILOT 张量主循环与软件入口接通

- 实验名：pilot-batch-driver-integration-20261027。
- 目的：连接已验证设备候选、交叉/独立变异、环境选择、精英 VNS、全局注入与连续存活，不改四目标、试探数、阶段顺序或规划器。
- 入口：`tests/test_pilot_tensor_driver.py`，既有集成/算子/双卡/替换接口测试，前端 routing 与 build，以及一次完整旧路径 capture。
- 输出：`outputs/validation/pilot-batch-20261027/regression.xml`、legacy-trace.json、legacy-compatibility.json；隔离 Jobs 产物在 pytest 临时目录。
- 结果：全仓 978 passed、6 skipped，CUDA 和双 CUDA 实际执行；原有 28 组完整评价、选择、随机状态、范围与归档逐项一致。单/双卡完整搜索、不同评价微批次自身复现、全部启用阶段、初始化耗尽、末批截断、精英未用额度再分配与编码退化拒绝、CPU/CUDA 取消释放均通过。真实 Jobs 成功发布完整 CUDA 任务与实际分工。前端 routing 与生产构建通过；构建保留既有 bundle 体积提示。
- 修正：集成检查发现临时交叉/修复容量会逐代继承，现于环境选择后按真实塔数收紧，不截有效塔。全局父代 stable argsort 调用形式已修正。首次 Jobs 断言误把 execution 描述字符串当作详情字典，改读既有 execution_details 后全仓复验通过。
- 助手：同步 tensor/tensor 配置、CPU 规划边界与不能代用户启动选线的限制，新增评测用例；外部模型评测被自动审批以潜在上下文外发为由拒绝，未调用模型。本地提示与工具边界 3 passed；不冒充实模型评测。
- Git：基础 `4c03a38`；本步实现、权威文档、助手知识与测试同步提交，不推送。三工况质量与计时尚待冻结后执行，不在本条声称加速。
- 状态：有效。

## 2026-10-27 完整 PILOT GPU 接通前后固定预算对照

- 实验名：pilot-batch-paired-20261027。
- 目的：验证完整 GPU 路径接通后的求解质量变化和实际搜索时间，不预设张量化一定加速，不调整规划器或扩大预算。
- 入口：输出中的 `run-paired.py`，复用 `experiments.benchmark_routing`；后处理复用 `experiments.routing_metrics`。
- 源码：接通前 CPU 为 `e27b156`，接通后 GPU 为 `c5e3f54`，均使用独立干净 Git 快照。11 个 CPU PILOT 模块逐字节相同。RRT/A* 未加速，手绘禁区回退未优化，默认策略/参数未改变。
- 配置：苍南 220 m、楠溪江 100/200 m；全部迁入机制显式开启、hybrid、种群 64、2048 次评价；五个 seed 1001–1005，各后端第一 seed 另重复两次，共 42 次串行搜索、30 次独立 seed 运行。CPU/GPU 交替，数值线程固定为 1，库预热在计时外，无 profiler。RTX 4090 cuda:0。
- 输出：`outputs/validation/pilot-batch-20261027/` 下 protocol.json、paired-report.json、completed-rows.json、各次 manifest/log、matrix 独立快照与候选 NPZ，以及三工况共同经验参考。没有覆盖既有有效输出。
- 正确性：42/42 找到可行解，全部准确消耗 2048 次评价，共 86,016 次；阶段合计一致，保存的可行线路全部经过原 CPU 复核。15 组配对的输入哈希、除执行后端/设备外的算法参数、初始化候选坐标/目标/评价序号前缀均完全一致。6 组首 seed 的 12 次复跑哈希全部一致。正式实验期间不改代码、参数或输入。
- 计时：下表取首 seed 三次独立搜索的中位数，包含设备场景建立、CPU 初始化、演化、归档和 CPU 复核；磁盘快照、CPU 问题构建与软件发布不在此时间内，逐次另有记录。所有采样边界的显存均为 2 MiB；四个利用率滚动样本为 4%，其余为 0%，未进行持续独占监控，也不宣称硬件全程独占。

| 工况 | 接通前 CPU（秒） | 接通后 GPU（秒） | GPU 增加时间（秒） | GPU 耗时增加 |
| --- | ---: | ---: | ---: | ---: |
| 苍南 220 m | 4.007 | 9.306 | 5.299 | 132.24% |
| 楠溪江 100 m | 118.597 | 129.500 | 10.903 | 9.19% |
| 楠溪江 200 m | 32.453 | 43.766 | 11.313 | 34.86% |

- 质量：各工况只使用本轮两后端完成前沿构成共同经验参考和固定 min/range，重复结果不增加新参考点；不将它作为连续全局最优。下表为五个独立 seed 的中位数，IGD+ 与 epsilon 均越小越好；胜数是相同 seed 下 GPU 的 IGD+ 更小次数。

| 工况 | CPU IGD+ | GPU IGD+ | GPU IGD+ 变化 | GPU 胜数 | CPU epsilon | GPU epsilon |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 苍南 220 m | 0.094225 | 0.114605 | 变差 21.63% | 2/5 | 0.219691 | 0.230375 |
| 楠溪江 100 m | 0.167989 | 0.155190 | 改善 7.62% | 4/5 | 0.259219 | 0.256899 |
| 楠溪江 200 m | 0.113191 | 0.086404 | 改善 23.66% | 3/5 | 0.364108 | 0.387009 |

- 显存：三工况最大 allocated 分别约 62.8/836.1/839.1 MiB，均在显式预算内；没有静默缩小种群、预算、精度或分辨率。
- 解释：本轮完整 GPU 驱动已可运行，但在此规模没有端到端时间节省，也没有普遍质量不回退的证据。每条线路的接受规则保持，CPU/GPU 随机流及跨线路预算顺序不同，完整搜索轨迹和局部/全局工作量可不同。例：楠溪江 100 m seed1003 的 GPU/CPU 全局调用为 3/2 次，RRT 迭代为 479283/352464，不能把全部时间差归因于 GPU 算术。原 CPU 规划器仍是主要成本，小批次评价、局部串行依赖与设备同步还增加开销；固定候选评价的局部收益不等于完整算法收益。保留可选 GPU 路径和原 CPU 参考，不自动切换默认或继续 T6/T9。
- 软件：正式 API 已知 25 个任务均过期且进程空闲后温和重载，命令/环境保留，健康检查通过。只读真实 Chromium 检查 GPU/双卡参数、CPU 切换与默认机制均通过，零页面错误、零任务/数据写入；证据为 runtime-idle-check.json、runtime-reload.json、runtime-browser.json/png。真实 CUDA Jobs 发布和取消另由前一条集成验证覆盖。
- 助手：已同步执行边界；外部模型评测被自动审批以潜在工作区上下文外发为由拒绝，未绕过。仅报告本地提示/工具边界验证，不声称实模型评测通过。
- Git：边界修复 `4c03a38`，完整驱动 `c5e3f54`；本条与算法总览索引同步本地提交，不推送。原始数据与用户已有坐标修改未纳入提交；本轮有效产物保留，未发现需要删除的过期产物。
- 状态：有效。

## 2026-10-27 固定先验种群筛查组件验收

- 实验名：population-screen-components-20261027。
- 目的：为用户授权的快速扩种群筛查建立受控研究组装，不把规划和局部预算随种群一起放大。
- 入口：`tests/test_routing_population_screen.py`，既有完整驱动 CPU 受控用例。
- 配置：合成路径、CPU/CUDA；两个嵌套种群、独立初始/全局随机流；相同阶段总上限与完整评价预算。
- 结果：新增 4 项参数化测试通过，既有默认驱动用例另通过；阶段上限由多个窗口共享并在评分前截断，默认未设置上限的路径仍可执行。共同种子坐标不变，新增槽位均唯一，初始化和全局候选实际重新评价计费。固定先验只来自旧初始化，最终演化坐标不得进入先验。增加耗尽阶段早退后，直接相关 CPU/CUDA 两项复验通过。
- 实现：账本可选 phase_limits 与完整驱动 Python-only fresh_builder，默认调用保持；固定种子/单塔扰动组装在独立研究模块，不进 API/前端配置，无助手新增能力。
- 输出：pytest 终端。真实六次质量筛查尚未运行，不在本条写结论，也未重跑全仓或旧矩阵。
- Git：基础 `99e2827`；组件、权威规格和索引同步后本地提交，不推送。
- 状态：有效。

## 2026-10-27 固定规划先验的 P64/P256 快速质量筛查

- 实验名：population-screen-nanxi100-20261027。
- 目的：快速验证不增加规划工作、只补充随机个体时，较大种群在相同评价预算下是否提高前沿质量。不修改正式默认，不做大矩阵或参数搜索。
- 源码/入口：干净提交 `54875d6`，`python -m experiments.screen_routing_population --protocol <protocol.json> --output <runs>`。冻结源码目录与完整路径保存在协议中。
- 配置：楠溪江 100 m、cuda:0、float64；P64/P256、每次 E4096、seed1001–1003，共六次串行运行。使用前轮 GPU 运行的初始化坐标构建每个 seed 的共同 64 条种子，不使用最终演化坐标；P256 包含相同前缀及 192 个单塔随机扰动/有限修复个体。每个候选重新评价计费。局部/全局整次额度上限分别 768/64，精英上限不按 P 放大，全局新候选目标固定 10；正式演化算子、试探数、四目标和约束保持。
- 输出：`outputs/validation/population-screen-20261027/` 下 protocol.json、runs/report.json、completed.json、逐次配置/候选 NPZ 和 reference.npy；原初始化文件哈希及历史初始化耗时单列在 bank_provenance。先验生成来自已有实验，本轮不新运行 A*/RRT，时间不代表重新规划的完整任务。
- 正确性：六次均准确完成 4096 次评价，共 24,576 次；全部找到可行解并按既有归档流程 CPU 复核全部可行输出。三个配对的输入哈希、共同 64 个种子坐标前缀一致；初始唯一数确为 64/256，没有靠复制槽位扩容。局部实际用量均为 768，全局未超过 64，新 A*/RRT 调用均为零。过程中不改代码/参数，也未重跑全仓、28 组轨迹或三工况矩阵。
- 质量口径：六次完成前沿构成同一经验参考和 min/range，IGD+、epsilon 均越小越好，不是全局最优。报告三个独立 seed 的中位数。

| 种群 | 实际代数（三个 seed） | IGD+ 中位数 | epsilon 中位数 | 缓存先验后耗时中位数（秒） | 最大本进程 GPU allocated（MiB） |
| --- | --- | ---: | ---: | ---: | ---: |
| 64 | 9 / 9 / 9 | 0.091006 | 0.269274 | 44.927 | 839.1 |
| 256 | 3 / 3 / 3 | 0.104853 | 0.439082 | 49.162 | 858.4 |

- 逐 seed IGD+：1001 为 0.139758→0.152516，1002 为 0.048336→0.059995，1003 为 0.091006→0.104853，P256 为 0/3 胜；epsilon 也为 0/3 胜。中位 IGD+ 变差 15.21%，epsilon 变差 63.06%。新增初始可行个体数从 2/14/6 增至 8/29/19，仍未转化为此预算下的前沿质量收益。
- 时间解释：本轮耗时包含设备建立、随机补齐、演化、归档与 CPU 复核，排除历史规划和当前 CPU 问题构建。P256 中位耗时增加 4.235 秒、9.43%，但两组总评价量相同，不能推断保持相同代数、增加四倍工作量也只需多 9.43%。开始/结束 GPU0 都有约 574 MiB 其他常驻显存、利用率 0%；本进程峰值另计，不宣称全程独占或完整软件提速。
- 结论：在此共同先验、固定总评价量和固定辅助阶段上限下，增大种群未提高质量；实际代数从 9 降至 3。结果只覆盖一个工况/三个 seed，不能否定增大种群并同步增加评价预算的设想，也不能归因于种群规模的普遍效果。保持相近代数的大预算对照尚未做，不在负结果后自动调参或追加组别寻找正收益。
- Git/维护：研究组件 `54875d6`；本记录本地提交，不推送，不改助手/前端能力或生产参数。原始数据和用户已有未提交修改保持，既有有效产物不覆盖；未发现本轮应删除的过期产物。
- 状态：有效。

## 2026-10-27 等代数研究停止逻辑验收

- 实验名：population-generation-stop-components-20261027。
- 目的：纠正将用户「迭代次数不变」误设为「评价预算不变」的实验口径。原 E4096 数据保留为等预算对照，不能替代等代数回答。
- 入口：`tests/test_routing_population_screen.py`、`tests/test_routing_search.py`。
- 配置：CPU/CUDA、两个种群规模，显式完整两代与宽松评价保护上限；原评价预算模式也保留验证。
- 结果：14 passed。新研究参数 max_generations 精确停止在完整目标代数，返回 generation_limit，并且实际评价量低于保护上限；未设置时仍按 evaluation_budget 停止。元数据不再把提前按代数停止写成评价预算用满。
- 实现边界：只增加 Python 研究停止口，不新增 Jobs/前端参数或修改生产默认。两组正式等代数筛查将各自重跑完整九代，不复用原可能部分截断的第九代结果。
- 输出：pytest 终端；正式六次对照尚未运行。
- Git：基础 `6580511`；实现、测试和权威协议同步后本地提交，不推送。
- 状态：有效。

## 2026-10-27 固定完整九代的 P64/P256 质量对照

- 实验名：population-equal-generations-nanxi100-20261027。
- 目的：按用户明确更正的「迭代次数不变、种群正常变大」重新验证。上一轮 E4096 是等评价预算对照，不能用于回答本问题；旧记录作为不同口径的对照保留。
- 源码/入口：干净提交 `082ab2b`，`experiments.screen_routing_population`，协议启用 generations=9；两组都重新运行，不复用旧的可能部分截断的九代结果。
- 配置：楠溪江 100 m、GPU cuda:0、float64，P64/P256、seed1001–1003，共六次串行搜索。每次完整执行九代，评价上限 65536 只作保护；辅助阶段上限、共同初始化坐标、随机填充方式及其独立随机流与上一轮保持，规划工作不增加。
- 输出：`outputs/validation/population-generations-20261027/` 下 protocol.json、runs/report.json、逐次 JSON/NPZ、completed.json 和 reference.npy。数据、先验来源及其历史耗时由协议和逐次 bank_provenance 记录，不覆盖上一轮产物。
- 正确性：六次都完整九代，停止原因均为 generation_limit，全部未触及评价保护上限；实际完整评价总计 51,577 次。三个配对输入与共同种子前缀一致，初始唯一数均为请求的 64/256；全部找到可行解，保存的可行线路逐条经 CPU 精确复核。局部/全局实际评价上限保持 768/64，无新 A*/RRT。未改四目标、约束、算子、试探数或生产默认。
- 质量口径：本轮六次完成前沿构成共同经验参考及统一 min/range；不是全局最优。不跨实验直接比较不同参考下的 IGD+ 数值。下表是三个独立 seed 的中位数，指标越小越好。

| 种群 | 完整代数 | 实际评价次数中位数 | IGD+ 中位数 | epsilon 中位数 | 缓存先验后的耗时中位数（秒） | 最大 GPU allocated（MiB） |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 64 | 9 | 4144 | 0.100179 | 0.262388 | 46.965 | 839.1 |
| 256 | 9 | 12425 | 0.054319 | 0.230848 | 105.077 | 859.1 |

- 逐 seed 评价次数：P64 为 4144/4096/4402，P256 为 12425/11884/14626；均按真实请求计费，不人为配平预算。
- 逐 seed IGD+：1001 为 0.188932→0.182836，1002 为 0.074581→0.037416，1003 为 0.100179→0.054319；P256 为 3/3 胜。epsilon 也为 3/3 胜。IGD+ 中位数改善 45.78%，epsilon 改善 12.02%。
- 时间/资源：评价量中位数约 3.00 倍，缓存后求解耗时约 2.24 倍，增加约 58.11 秒；种群四倍没有造成显存四倍，峰值由约 839.1 增至 859.1 MiB。时间包含设备建立、补齐、演化、归档及 CPU 复核，排除历史规划和 CPU 问题构建；不能当作新完整工程任务的冷启动耗时，也未测大种群 CPU 对照，不声称 CPU/GPU 加速倍率。
- 结论：本工况、三个 seed 下，保持相同完整代数并扩大种群取得一致质量收益，同时自然使用了更多评价和时间，支持用户本次提出的方案。小样本不代表其他工况或全局最优，不自动扩展实验、调整默认或把先前等预算负结果推广到本问题。
- Git/维护：停止逻辑 `082ab2b`；本记录与测试策略同步本地提交，不推送。助手/前端能力未新增；用户已有未提交修改和所有原始数据保持，既有有效产物保留，无应删除的过期产物。
- 状态：有效。

## 2026-10-28 初始化可立塔走廊对照

- 实验名：init-corridor-nanxi100-20261028。
- 目的：检查初始化只要求塔位可立、相邻档长不超过最大档距时，完整搜索是否更快，以及九代后的前沿是否明显变差。演化、全局注入和最终评价仍用严格延伸判断。
- 入口：`experiments.compare_init_corridor`。严格臂 `corridor=False`，走廊臂为初始化默认。
- 配置：楠溪江 100 m、hybrid、cuda:0、float64、种群 256、完整 9 代、评价上限 65536 只作保护。seed 1001–1003，两臂共六次，每次从当前场景重新做 A* 和 RRT，不用上一轮缓存种子。
- 输出：`outputs/validation/init-corridor-20261028/` 下逐次 JSON、帕累托 `npy` 和 `summary.json`。
- 正确性：六次都停在 `generation_limit`，都有非空可行帕累托前沿。IGD+ 与 epsilon 只用这六次前沿合成的经验参考，越小越好，不是全局最优。

| 种子 | 严格初始化秒 | 走廊初始化秒 | 严格 IGD+ | 走廊 IGD+ | 严格 epsilon | 走廊 epsilon | 严格总秒 | 走廊总秒 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1001 | 90.736 | 75.175 | 0.180178 | 0.112984 | 0.298441 | 0.236448 | 866.524 | 896.002 |
| 1002 | 82.131 | 66.700 | 0.051922 | 0.044302 | 0.181996 | 0.210882 | 413.698 | 421.499 |
| 1003 | 76.215 | 73.644 | 0.163248 | 0.148574 | 0.279085 | 0.287391 | 486.584 | 515.112 |

- 初始化时间中位数从 82.131 秒降到 73.644 秒，约快 10.3%，三对都更快。IGD+ 中位数从 0.163248 降到 0.112984，约好 30.8%，三对都更好。epsilon 为 1/3 更好。总搜索时间中位数从 486.584 秒增到 515.112 秒；局部搜索和全局注入仍占大头，走廊没有缩短整次搜索。
- 结论：初始化变快且 IGD+ 没有差过 10% 的门槛，可立塔走廊保留为初始化行为。总耗时没有下降，不把这次结果说成整次算法加速。不改默认种群、代数和机制开关。
- 状态：有效。

## 2026-10-28 隔代可立塔走廊全局注入对照

- 实验名：global-period-nanxi100-20261028。
- 目的：看把全局注入改成与局部搜索相同的 3 代间隔，并且全局 RRT 改用可立塔走廊后，九代总时间是否下降、前沿是否明显变差。
- 入口：`experiments.compare_init_corridor`。对照是同一天已经跑完的每代严格全局注入、初始化走廊臂，输出在 `outputs/validation/init-corridor-20261028/`。本轮输出在 `outputs/validation/global-period-20261028/`。
- 配置：楠溪江 100 m、hybrid、cuda:0、float64、种群 256、完整 9 代、seed 1001–1003。演化交叉和局部搜索仍严格。
- 正确性：三次都停在 `generation_limit`，都有非空可行帕累托前沿。IGD+ 用六次走廊相关前沿合成的经验参考，越小越好，不是全局最优。

| 种子 | 每代严格全局秒 | 隔代走廊全局秒 | 每代总秒 | 隔代总秒 | 每代 IGD+ | 隔代 IGD+ |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1001 | 252.211 | 82.153 | 896.002 | 352.048 | 0.088336 | 0.110007 |
| 1002 | 177.703 | 58.124 | 421.499 | 271.999 | 0.018656 | 0.021614 |
| 1003 | 241.556 | 85.995 | 515.112 | 657.228 | 0.119492 | 0.128382 |

- 全局阶段三对都更快，中位数从 241.556 秒降到 82.153 秒。总时间中位数从 515.112 秒降到 352.048 秒；seed 1003 的局部搜索单次涨到 412 秒，总时间反而更长。IGD+ 三对都变差，中位数从 0.088336 升到 0.110007，约差 24.5%，超过 10% 的保留线。
- 结论：隔代注入能减少全局 RRT 时间，但前沿变差。该改动没有留在默认行为里，全局注入仍是每代严格种线。
- 状态：有效。

## 2026-10-29 标准搜索与 PILOT 的等时间多场景对照

- 实验名：routing-mode-equal-time-20261029。
- 目的：在相近墙钟时间下比较 `standard` 与默认 `pilot_reference`，覆盖直线可通、短距挡障和长距紧档距。
- 入口：当次临时脚本，直接调用 `routing_search`。场景为已准备的苍南、永嘉和楠溪江 1 m 网格。
- 关键配置：种群 48，搜索种子 11，张量演化与张量评价，设备 CPU。塔基半径 3 m，转角 90°。每组先让 PILOT 接近 40 秒，再把标准模式的代数调到相近时间。档距和端点按场景设定，直线障碍比例按建筑与水体采样。
- 输出：`/tmp/routing_scenarios.json`。
- 主要结果：苍南 500 m 档距、直线无建筑水体时，两边都到 2 塔；标准模式多压过 27 对 7。苍南 160 m 档距、直线 55% 穿过建筑或水体，时间同为约 94 秒，标准模式的最少塔数、长度、转角和跨越都更好，压过 125 对 24。永嘉 180 m 档距、直线 94% 穿过建筑或水体，标准模式时间更长（131 秒对 78 秒），四个目标的最小值仍更好，压过 292 对 23。楠溪江 200 m 档距、两端相距 4213 m、下界 21 塔，PILOT 约 49 秒只完成 1 代，最少 23 塔、跨越约 40 m；标准模式约 28 秒、114 代，最少 27 塔、跨越约 344 m，PILOT 压过 40 对 1。
- 结论：短距场景里参考线已经够用，PILOT 每代的全局规划减少了外层代数，等时间下标准模式更好。长距紧档距时，A*/RRT 初始化给出标准变异在同样时间内碰不到的低跨越走廊。一次端点和一个搜索种子，不是全局最优。
- 注意：计时取 `routing_search` 全程，包含当时逐条复核后重算前沿的最终复核，未按 `markdown/ALGORITHMS_MODULE_SUMMARY.md` 只计搜索时间。复核耗时随评价次数增长，对评价更多的一方不利。
- 状态：有效。

## 2026-10-29 选线默认参数第一次校准

- 实验名：routing-tuning-20261029。
- 目的：按 `markdown/ALGORITHMS_MODULE_SUMMARY.md`「选线默认参数校准」，找一套在六类场景都还不错的默认参数。
- 入口：`experiments/tune_routing.py`，manifest 为 `experiments/manifests/routing_tuning.json`。
- 关键配置：每次运行 60 秒搜索时间，CPU，张量演化与张量评价。24 个进程并行，每个进程 1 个数值线程。调参集每类 2 组端点 × 种子 11、12；复验集每类 2 组新端点 × 种子 21、22、23。
- 输出：`outputs/routing_tuning/stage1-tuning`、`stage2-tuning`、`stage1-holdout`，各含 `plan.json`、`runs.jsonl` 与 `summary.json`。
- 主要结果：第一轮调参集上，当前完整 PILOT 的最差倍数最小，为 1.83；去掉局部或全局搜索的三套在 2.36–2.56，PILOT 初始化接标准演化为 3.54，标准模式为 7.18。第二轮以完整 PILOT 为基准逐个改参数，基准仍最好，为 1.43；扩展间隔 8 代为 1.62，变异步长 0.4 为 1.72，扩展间隔 16 代为 1.91，种群 96 为 2.06，变异步长 0.1 为 2.11，种群 24 为 7.55。调参集上的胜者就是现行默认，按落地规则不改 `config/default_config.json`。复验集上排名反过来：标准模式最差倍数 2.28，PILOT 初始化接标准演化 2.70，完整 PILOT 4.19。完整 PILOT 的最差项在短距直线可通场景，平均 IGD+ 0.031，而标准模式只有 0.008。长距紧档距场景则相反，完整 PILOT 为 0.083，标准模式为 0.166。
- 结论：每类只有 2 组端点，最差倍数在调参集与复验集之间不稳定。短距直线可通场景的 IGD+ 本身只有 0.01–0.03，倍数会把很小的绝对差距放大成 4 倍，这一项主导了排序，下限 1e-3 偏小。长场景的单代成本是另一个限制：楠溪江 4–6 km 上，单进程初始化 13–28 秒，加上评价器准备约 5.5 秒，第一代又要 20–45 秒，60 秒内常常一代都跑不完。默认参数保持不变。之后的第二次校准改了口径，见下一条。
- 相关提交：未提交。
- 状态：有效。

## 2026-10-29 选线默认参数第二次校准

- 实验名：routing-tuning-v2-20261029。
- 目的：用户在第一次校准后改了口径：倍数下限从 1e-3 提到 0.02，每类端点从 2 组加到 4 组。按新口径重做两轮调参和复验。
- 入口：`experiments/tune_routing.py`，manifest 为 `experiments/manifests/routing_tuning.json`（`ratio_floor` 为 0.02）。
- 关键配置：每次运行 60 秒搜索时间，CPU，张量演化与张量评价。48 个进程并行，每个进程 1 个数值线程。调参集每类 4 组端点 × 种子 11、12；复验集每类 4 组新端点 × 种子 21、22、23。
- 输出：`outputs/routing_tuning/v2-stage1-tuning`、`v2-stage2-tuning`、`v2-holdout-final`。
- 主要结果：第一轮完整 PILOT 最差倍数 1.58，局部搜索每 9 代一次的那套 1.59，PILOT 初始化接标准演化 1.75，去掉局部与全局搜索 2.03，去掉全局搜索 2.16，标准模式 2.31。第二轮以完整 PILOT 为基准：变异步长 0.4 为 1.30，扩展间隔 8 代 1.35，基准 1.37，扩展间隔 16 代 1.44，种群 96 为 1.47，变异步长 0.1 为 1.79，种群 24 为 1.98。复验集只比胜者与现行默认：变异步长 0.4 为 1.44，现行默认为 2.05。差距主要在中距离，平均 IGD+ 0.186 对 0.402；长距紧档距上现行默认更好，0.079 对 0.122。60 秒内完成代数的中位数：短距直线可通 70–95 代，短距绕障与水体 36–42 代，中距离 3–7 代，长距 0–3 代；复验集的长距端点几乎都在 60 秒内一代未完成。
- 收敛补测：用调参集端点（每类 4 组 × 种子 11、12），以新默认参数一次跑到短距 200 代、中距离 120 代，按逐代评价条数截出前沿，与同端点所有截点的并集前沿比 IGD+。参考前沿主要来自最后几代，数值对后期截点有利。入口为临时脚本，未入库。平均 IGD+ 依次为第 10、20、40、80、120、200 代：短距直线可通 0.019、0.014、0.009、0.007、0.005、0.004；短距水体 0.029、0.022、0.016、0.012、0.010、0.009；短距绕障 0.121、0.098、0.085、0.067、0.055、0.042；中距离 0.306、0.234、0.189、0.123、0.106（只跑到 120 代）。32 个进程并行时，第 40 代的中位耗时是短距直线可通 30 秒、绕障 69 秒、中距离 113 秒，比按 60 秒代数推算的短。
- 结论：过了替换门槛，`mutation_scale` 从 0.2 改为 0.4。`max_generations` 先按短距绕障场景 60 秒的中位数从 683 改为 40；收敛补测显示短距直线可通和水体在 40 代已基本收敛，绕障和中距离在 40 代后仍明显改进，用户定为 80 代。实测 80 代时短场景约 1–2 分钟，中距离约 3 分钟，长距更久，长场景的单代成本需要另行加速。选线、PILOT 与配置测试 359 项通过。端点每类 4 组，结论仍有采样噪声，不是全局最优。
- 相关提交：未提交。
- 状态：有效。

## 2026-10-29 最终复核整批化

- 实验名：routing-archive-batch-validation-20261029。
- 目的：最终 CPU 复核原先每复核一条前沿线路就对全部候选重新提取一次前沿，剖析显示它占总耗时 40%–50%。改为整批复核后重新提取一次，检查发布结果是否不变、耗时降多少。
- 入口：当次临时脚本，在同一进程里分别用旧、新复核函数跑同一组搜索，直接调用 `routing_search`。
- 关键配置：苍南 160 m 档距、直线约 55% 穿过建筑或水体的端点对。种群 48，种子 11，张量演化与张量评价，设备 CPU。PILOT 10 代，标准模式 400 代。
- 输出：只有终端输出，不保存文件。
- 主要结果：两种模式的前沿索引、塔位和目标值逐位一致（PILOT 243 条，标准模式 142 条）。复核耗时 PILOT 从 8.21 秒降到 0.35 秒，标准模式从 7.52 秒降到 0.26 秒。总耗时 PILOT 从 23.8 秒降到 15.5 秒，标准模式从 19.2 秒降到 10.6 秒。选线与 PILOT 测试 322 项通过。
- 相关提交：未提交。
- 状态：有效。

## 2026-10-29 选线只发布合并相似线路后的前沿

- 实验名：routing-front-merge-20261029。
- 目的：网页任务 `routing-1793276773227` 把 254,525 条已评价候选连同逐塔高程全部写进 `routes.json`（723 MB，写出 350 秒），而精确前沿只有 306 条，其中很多几乎相同。按 `markdown/ALGORITHMS_MODULE_SUMMARY.md`「发布前沿」改为只发布前沿，并合并塔数相同、每座塔位都在 10 m 以内的相似线路，检查发布数量、目标覆盖和写出耗时。
- 入口：离线合并检查直接对上述任务的前沿调用 `algorithms.routing.archive.merge_similar_front`；端到端用 `experiments.launch_routing_run` 跑同一任务配置。
- 关键配置：苍南场景、该网页任务的端点与工程参数，PILOT 默认机制，种群 48，种子 123，张量演化与张量评价，CPU 单数值线程；端到端为 40 代。`front_merge_distance_m` 为 10。
- 输出：`/tmp/rprof/out/g40-t1/`，临时目录，不作为正式产物保留。
- 主要结果：上述网页任务的 306 条前沿合并后剩 85 条，塔数 6–12 每档都有保留；新增塔数、总转角和跨越长度的最小值不变，三维长度最小值从 1265.38 m 变为 1265.55 m。端到端 40 代：去重候选 15,464 条，精确前沿 148 条，发布 52 条；写出从约 18.2 秒降到 0.09 秒，`routes.json` 为 135 KB。同一配置下 PyTorch 96 线程与 1 线程的搜索时间分别为 37.9 秒和 39.0 秒，线程数不影响速度。选线输出、提示词与记忆相关测试 159 项通过；全仓仅 `tests/test_base_constraint_cache.py` 中依赖文件时间戳的缓存测试偶发失败，在未改动的 `origin/master` 上同样失败。
- 相关提交：见本条所在提交。
- 状态：有效。

## 2026-10-29 选线净距表每个问题只算一次

- 实验名：routing-clearance-once-20261029。
- 目的：Codex 在小场景上看到 PILOT 混合初始化有大量重复候选，建议优先消除。按调参用的六类场景（种群 48）实测，重复候选每次最多花 0.3 秒，不是瓶颈。真正固定的开销是整幅净距表：一次中距离搜索里，张量评价器、CPU 编译评价器、PILOT 初始化的塔位投影、张量演化的投影打分和邻域半径各对同一掩膜做一次 9000×9000 距离变换，每次约 4.7 秒。用户决定把两张净距表放进 `RoutingProblem` 只算一次，并随基础栅格一起缓存，`context_cache_mib` 从 1024 提到 1536。
- 入口：临时脚本，未入库。分时统计包装 `hybrid.py` 中的 A*、RRT、重采样与 `distance_transform_edt`；前后对照用 `git stash` 在同一提交上分别运行。
- 关键配置：调参集 mid 与 long-tight 各两组端点（楠溪江 9000×9000，无缺高程），默认参数，种子 11，3 代，CPU，张量演化与张量评价，单数值线程，4 个进程并行。
- 输出：`/tmp/before.json`、`/tmp/after.json`，临时文件，不作为正式产物保留。
- 主要结果：四组的帕累托塔位、目标值和评价次数改动前后逐项相同。构建选线问题从约 9.9 秒变为约 14.8 秒（多算一次净距表），搜索从 39.9–49.1 秒降到 14.7–24.0 秒，合计每次省约 20 秒（例如 51.2 → 31.5 秒，59.0 → 38.6 秒）。改前的初始化分时：中长距离进入混合初始化前约 11 秒，混合初始化 7–28 秒，其中净距表 4.8 秒、A* 1.5–15 秒、RRT 多数不到 1 秒、重采样与修复合计不到 0.5 秒。选线、PILOT、配置、助手与发布相关测试 469 项通过，新增净距表与直接并集距离变换逐位相同的测试。
- 相关提交：见本条所在提交。
- 状态：有效。

## 2026-10-29 PILOT A* 改为 numba 编译搜索

- 实验名：routing-astar-numba-20261029。
- 目的：上一条之后，中长距离初始化里 A* 是最大的可变开销。用户决定用 numba 重写搜索循环，算法与排序不变、要求逐位一致，有人工多边形时保留 Python 搜索。
- 入口：临时脚本，未入库。cProfile 拆分 A* 内部耗时；前后对照用 `git stash` 在同一提交上分别运行。
- 关键配置：调参集 mid 第 0、1 组，long-tight 第 0、1、3 组，long-wide 第 1 组；默认参数，种子 11，3 代，CPU，张量演化与张量评价，单数值线程，6 个进程并行。
- 输出：`/tmp/astar_before.json`、`/tmp/astar_after.json`，临时文件，不作为正式产物保留。
- 主要结果：cProfile 下 long-tight 第 3 组的走廊 A*（20、40、60 m 三个尺度）约 30 秒，第一代全局注入的非走廊 20 m A* 约 50 秒；展开约 2.2 万节点、检查约 200 万条边，时间几乎都花在逐边的 `np.linalg.norm`、格心坐标与档距回调上。逐位核对发现 `np.linalg.norm` 经 OpenBLAS 按 FMA 链舍入：普通平方和在 20 万对三维距离里有 49 处末位不同，FMA 链全部一致，numba 的 `contract` 选项复现了它。六组端点改前后帕累托塔位、目标值和评价次数逐项相同；3 代搜索时间：mid 16.4 → 12.5 秒、14.5 → 11.0 秒，long-tight 23.8 → 10.0 秒、19.5 → 10.1 秒、76.1 → 36.1 秒，long-wide 47.3 → 10.5 秒。long-tight 第 3 组剩余耗时主要在 RRT 等其他环节。选线相关测试 471 项通过，新增编译与 Python 两条 A* 路径的逐位对照测试。
- 限制：逐位一致在本机 OpenBLAS（Haswell 内核，带 FMA）上验证；换到 numpy 不用 FMA 的机器，旧 Python 搜索本身的末位舍入就会不同。
- 相关提交：见本条所在提交。
- 状态：有效。

## 2026-10-30 PILOT 种群规模与耗时瓶颈

- 实验名：routing-popsize-scaling-20261030。
- 目的：用户计划增大种群，并希望靠 GPU 并行让耗时不随种群明显增长。测量各阶段耗时随种群的变化，找出不能并行的部分。
- 入口：临时脚本，未入库。读取 `execution["timings"]`，并包装 `EvaluationBudget.evaluate_tensors/evaluate_many` 统计各来源的调用次数与批量。
- 关键配置：调参集 mid 第 0 组与 long-tight 第 0 组；默认参数（PILOT 全机制），种子 11，6 代，种群 48、96、192、384；CPU（单数值线程、8 进程并行）与 `cuda:0`（RTX 4090，串行）各一遍，张量演化与张量评价。
- 输出：`/tmp/popscale_cpu.jsonl`、`/tmp/popscale_gpu.jsonl`，临时文件，不作为正式产物保留。
- 主要结果：总耗时在 CPU 与 GPU 上都约与种群成正比，GPU 不比 CPU 快。long-tight 种群 48 到 384：CPU 16.5 → 112.2 秒，GPU 19.8 → 110.6 秒。GPU 上精英局部搜索从 11.7 秒增至 89.9 秒，占总时长约 80%，比 CPU（5.2 → 38.4 秒）还慢一倍；子代变异修复在 GPU 上基本不随种群变（2.1 → 2.9 秒），CPU 上从 1.9 增至 19.2 秒；排序选择不到 0.2 秒；全局注入 3 到 12 秒；初始化 0.6 到 5.5 秒。种群 384 的 GPU 运行中，局部搜索评价 8656 次全部是单条一批，耗时 58.5 秒；子代评价 29574 条分 493 批，耗时 4.9 秒；全局注入新种子在 CPU 上生成，张量评价平均每批 5.7 条。原因是 `tensor_local_search.refine_population` 逐个精英调用 `vns`，每次只有一条车道，而 `vns` 本身支持多条路线并行。
- 结论：增大种群时首要瓶颈是逐精英串行的局部搜索，其次是全局注入的 CPU 新种子生成。子代生成、评价与排序已经能随 GPU 批量扩展。
- 补注：其他用户的训练任务自 2026-10-29 23:58 起占用两张 GPU（利用率约 90%），本条 GPU 数字是在该负载下测得的，只能作定性参考；CPU 数字不受影响。
- 相关提交：见本条所在提交。
- 状态：有效。

## 2026-10-30 精英局部搜索改为平分额度并行

- 实验名：routing-local-batch-20261030。
- 目的：按上一条结论，用户决定把张量驱动的精英局部搜索改为全部精英并行一次跑 VNS、事先平分额度（口径见 `markdown/PILOT_ROUTING_MIGRATION.md`「张量驱动的精英局部搜索」）。结果不再与旧实现逐位相同，按 60 秒复验门槛确认质量后才保留。
- 入口：`experiments/tune_routing.py`，临时 manifest 只含一个不覆盖任何字段的候选（当前默认），在复验集上分别用旧提交 `f3e49d6`（临时 git 工作树）与新代码运行，合并后用同一参考前沿打分；速度用上一条的临时脚本重跑。
- 关键配置：复验集 6 类 × 端点 100–103 × 种子 21–23，每次 60 秒，CPU，倍数下限 0.02；两边各 40 进程同时运行。速度对照同上一条（mid 第 0 组、long-tight 第 0 组，6 代，种群 48–384）。
- 输出：`/tmp/lb_sequential/`、`/tmp/lb_batched/`、`/tmp/popscale_cpu_batched.jsonl`，临时文件，不作为正式产物保留。
- 主要结果：复验集最差倍数新实现 1.074、旧实现 1.107；平均 IGD+ 新/旧为 mid 0.627/0.696，long-tight 0.051/0.054，long-wide 0.075/0.069，short-detour 0.051/0.053，short-water 0.016/0.019，short-clear 0.009/0.009。60 秒内完成代数的中位数新/旧：short-clear 112.5/72.5，short-detour 68/34.5，short-water 79.5/39，mid 50/30，long-tight 23/18，long-wide 33/24。CPU 种群 384 的 6 代运行：long-tight 局部搜索 38.4 → 11.8 秒、总计 112.2 → 75.6 秒；mid 局部搜索 36.3 → 9.9 秒、总计 105.4 → 81.1 秒。GPU 对照受其他用户任务干扰，未作结论。选线相关测试 473 项通过，替换旧的逐精英额度测试，新增 VNS 车道额度不互借的测试。
- 结论：通过复验门槛，作为默认实现保留。默认 80 代的耗时随之缩短；是否按新速度重定代数另议。
- 相关提交：见本条所在提交。
- 状态：有效。

## 2026-10-30 全局注入的耗时拆分与新种子来源

- 实验名：routing-global-split-20261030。
- 目的：判断全局注入的 CPU 新种子生成是否随种群增长，以及新种子有多少进入种群，作为是否张量化的依据。
- 入口：临时脚本 `/tmp/global_split.py`（包装 `rrt_seed`、`metric_astar`、`sample_route` 与评价计时）和 `/tmp/global_sources.py`（读取 `new_survivor_sources`、`global_sources`），未入库。
- 关键配置：当前默认参数，CPU 张量演化与张量评价，单线程，seed 11。耗时拆分用调参集 short-detour、mid、long-tight 各第 0、1 组端点，6 代，种群 48 与 384。来源统计用调参集六类各 4 组端点，种群 96，短距 40 代、中距离 20 代、长距 10 代。
- 输出：`/tmp/global_split.jsonl`、`/tmp/global_sources.jsonl`，临时文件。
- 主要结果：每次全局注入的新种子数为 `max(global_min_new, ceil(popsize × global_fraction)) // 2`，其中 RRT 条数为 `min(新种子数, max(rrt_seed_min, min(rrt_seed_max, 新种子数 // rrt_population_divisor)))`，其余由重采样填充。默认参数下种群 48、96 每代全部 4、7 条都是 RRT，没有填充；种群 384 每代 10 条 RRT、19 条填充；种群超过约 570 后 RRT 才从 10 条增长，封顶 18 条。6 代合计，种群 48 → 384：新种子生成 0.2–4.7 → 0.7–9.1 秒，其中 RRT 0.15–4.6 → 0.4–8.5 秒，重采样修复 0.03–0.09 → 0.25–0.54 秒，CPU 评价不超过 0.17 秒，A* 锚线约 0.05 秒（缓存后只算一次）。全局阶段其余时间是前沿父代的张量子代，1.0–2.0 → 2.6–4.9 秒。来源统计中，进入种群的新个体里 RRT 种子占 1–9%（每组 4–43 个），RRT 种子存活率约 7–19%；其余主要是普通子代（offspring_encoding），全局阶段的前沿子代也记在这一来源里，未与普通子代分开。
- 结论（续见下一条）：RRT 条数有上下限，种群 96 到约 570 每代固定 10 条，所以 CPU 新种子生成是每代的固定开销，不随种群线性增长；随种群增长的只有填充（每代约 0.1 秒）和已经张量化的前沿子代。全局注入的整体效果有既有证据：第二次校准第一轮去掉全局搜索最差倍数 2.16 对完整 PILOT 1.58，P10 等评价消融三工况中位数都略差，隔代注入 IGD+ 差 24.5%；但这些都是整体移除，没有分开 RRT 种子和前沿子代两部分，也都在本轮加速之前测得。
- 相关提交：见本条所在提交。
- 状态：有效。

## 2026-10-30 PILOT RRT 改为 numba 编译

- 实验名：routing-rrt-numba-20261030。
- 目的：上一条之后，用户决定先用 numba 编译 `rrt_seed` 的 RRT，要求结果逐位相同，只提速（口径见 `markdown/PILOT_ROUTING_MIGRATION.md` A* 与 RRT 两段）。
- 入口：临时脚本 `/tmp/rrt_same.py`（整次搜索对照）、`/tmp/global_split.py`（全局阶段拆分），未入库。旧代码用提交 `5dabcc3` 的临时 git 工作树运行。
- 关键配置：调参集六类各 4 组端点，seed 11，6 代，种群 48 与 384，CPU 张量演化与张量评价，单线程；新旧各 48 次同时运行，numba 缓存预热后的第二次计时。拆分对照沿用上一条的 12 次运行。
- 输出：`/tmp/rrt_old.json`、`/tmp/rrt_new.json`、`/tmp/global_split_new.jsonl`，临时文件。
- 主要结果：48 次整次搜索的帕累托塔位、目标值和评价次数与旧代码逐项相同。RRT 本身快 30–40 倍：mid 第 0 组种群 384 由 8.48 秒降到 0.21 秒，种群 48 由 4.55 秒降到 0.11 秒；新种子生成合计由 0.2–9.1 秒降到 0.05–0.74 秒，剩余主要是重采样填充。全局阶段中位数（种群 384）：long-tight 8.82 → 5.70 秒，mid 6.03 → 4.41 秒，short-detour 3.90 → 3.20 秒；剩余时间主要是前沿父代的张量子代。初始化中位数下降 0.1–0.8 秒。整次 6 代总时间的变化在并行运行噪声内（例如 long-tight 种群 384 为 102.7 → 95.4 秒），因为 CPU 上评价本身占大头。
- 发现：二维 `np.linalg.norm` 与一维 `@` 的舍入是 `fma(y, y, x * x)`，A* 一条里用的 `fastmath={"contract"}` 在二维时让 LLVM 选了另一种融合顺序，20 万组随机向量中约 11% 末位不同；三维恰好一致。改为显式调用 LLVM `fma` 后二维、三维与点积在 20 万组中全部一致。A* 走廊模式只把二维长度与最大档距比较，上述 48 次整次搜索在改前后结果相同。
- 测试：全量 1062 项通过、6 项跳过；唯一失败的 `test_base_constraint_cache.py::test_farmland_buffer_follows_the_file_and_not_the_exclusion` 在改动前的提交上同样失败，与本次无关。新增编译与 Python 两条 RRT 路径在走廊与严格模式下的逐位对照，比较路径、两条随机流的最终状态、节点与延伸检查次数和迭代计数。
- 限制：与 A* 相同，逐位一致在本机 OpenBLAS（带 FMA）上验证。
- 相关提交：见本条所在提交。
- 状态：有效。

## 2026-10-30 PILOT 种群规模的 GPU 耗时复测

- 实验名：routing-popscale-gpu-20261030。
- 目的：GPU 空闲后，复测精英局部搜索并行化与 RRT 编译之后，种群增大时 GPU 上的总耗时，判断能否用大种群换质量而不显著加时。
- 入口：临时脚本 `/tmp/popscale_gpu.py`（逐个种群顺序运行）和 `/tmp/prof_archive.py`（cProfile），未入库。
- 关键配置：调参集 mid 第 0 组用 `cuda:0`、long-tight 第 0 组用 `cuda:1`，两路各一个进程同时运行，其他用户无 GPU 负载；当前默认参数，6 代，seed 11，CPU 部分单线程；种群 48、96、192、384、768、1536、3072，先跑一次种群 48 预热编译缓存。
- 输出：`/tmp/pg_mid.jsonl`、`/tmp/pg_long.jsonl`、`/tmp/prof_archive.out`，临时文件。
- 主要结果：种群 48 → 3072（64 倍），总时间 mid 10.1 → 105.7 秒、long-tight 9.8 → 105.8 秒，评价次数 5261 → 274343。拆开看：演化主循环（排序、子代、局部搜索、全局注入合计）mid 6.9 → 25.0 秒、long-tight 7.3 → 30.7 秒，只涨 3.5–4.2 倍；初始化 0.3–0.4 → 27.6–38.8 秒，近似线性；未计入阶段计时的最终归档 2.0–2.7 → 36.1–52.9 秒，近似线性。显存峰值 1.1 → 1.3 GiB。cProfile（mid 种群 1536）：初始化 23.4 秒中 22.2 秒在 CPU 混合填充的 `sample_route`，主要是 Python 逐格 `project`（19.4 万次、约 213 万次立塔判断）；归档 22.1 秒中 20.2 秒是 `_pareto_indices`，CPU 复核每轮都对全部约 14 万条记录用纯 Python 重求一次前沿，共 23 轮。
- 结论：GPU 上演化主循环已经接近「种群大、时间涨得少」的预期；限制大种群的是两段 CPU 串行代码：初始化填充的逐格投影，以及最终归档反复的全记录前沿提取。两者都与种群成正比，不改变它们，种群 3072 的总时间有约 70% 在这两段。本条只测时间，未比较大种群的求解质量。
- 相关提交：见本条所在提交。
- 状态：有效。

## 2026-10-30 初始化投影编译与归档前沿数组化

- 实验名：routing-projection-archive-20261030。
- 目的：按上一条结论，用户决定先把初始化填充的 CPU 投影和最终归档的前沿提取改成结果逐位相同的快速实现，再做等时间质量对照（口径见 `markdown/PILOT_ROUTING_MIGRATION.md` 投影一段与 `markdown/ALGORITHM_COMMON.md` 的 `feasible_front_indices`）。
- 入口：临时脚本 `/tmp/rrt_same.py`（新旧整次搜索对照，增加节点与延伸检查数比较）与 `/tmp/popscale_gpu.py`，未入库。旧代码用提交 `95ecbbb` 的临时 git 工作树运行。
- 关键配置：逐位对照同 RRT 一条（调参集六类各 4 组端点，种群 48 与 384，CPU，6 代）。GPU 复测同上一条（mid 第 0 组 `cuda:0`、long-tight 第 0 组 `cuda:1`，6 代）。复测中 mid 种群 192、384 与 long-tight 种群 768 的演化时间是其他点的 3 倍左右，当时其他用户占着两张卡的进程在间歇运行；这三个点各重跑两次，两次一致，表中取重跑值。
- 输出：`/tmp/rrt_old.json`、`/tmp/rrt_new.json`、`/tmp/pg2_*.jsonl`、`/tmp/pg3_*.jsonl`，临时文件。
- 主要结果：48 次整次搜索的帕累托塔位、目标值、评价次数、节点检查数和延伸检查数与旧代码逐项相同。GPU 总时间（种群 48、96、192、384、768、1536、3072）：mid 10.0、14.0、17.1、21.2、29.3、35.5、55.2 秒；long-tight 9.5、11.5、14.8、22.4、34.5、44.1、67.4 秒。种群 3072 由 105.7、105.8 秒降到 55.2、67.4 秒，1536 由 54.2、61.5 秒降到 35.5、44.1 秒。种群 3072 时初始化由 27.6、38.8 秒降到 12.2、17.1 秒，归档等未计入阶段的时间由 52.9、36.1 秒降到 20.0、21.5 秒，演化主循环仍为 22.9、28.6 秒。种群放大 64 倍，总时间约增 5.5–7 倍。全量测试 1064 项通过、6 项跳过，唯一失败项与 RRT 一条所记相同，与本次无关；新增编译与 Python 两条投影路径的逐位与计数对照。
- 结论：初始化和归档仍随种群线性增长，但在种群 3072 时合计已降到总时间的一半左右。本条只测时间，下一步按用户决定做 GPU 等时间质量对照。
- 相关提交：见本条所在提交。
- 状态：有效。

## 2026-10-30 大种群 GPU 等时间对照

- 实验名：routing-popsize-gpu-20261030。
- 目的：按 `markdown/ALGORITHMS_MODULE_SUMMARY.md`「大种群 GPU 等时间对照」，判断 GPU 上增大种群能否在相同时间内提高质量。
- 入口：`experiments/tune_routing.py --devices cuda:0,cuda:1 --workers 2`，manifest 为 `experiments/manifests/routing_popsize_gpu.json`，阶段 `popsize`，复验集；干扰拆分用临时脚本 `/tmp/popsize_analyze.py`。
- 关键配置：每次 120 秒搜索时间，张量演化与张量评价，每张卡同一时刻一个进程；复验集六类 × 4 组端点 × 3 个种子，种群 48、384、1536、3072，共 288 次，2026-10-30 03:37 到 08:29。
- 输出：`outputs/routing_tuning/popsize-gpu-holdout/`（`plan.json`、`runs.jsonl`、`summary.json`）。
- 干扰：其他用户的两个 GPU 进程自 05:28 起占满两张卡（各约 3.3 GiB、利用率约 99%）。按每个进程累计墙钟推算，前 110 次在此之前完成，覆盖 short-clear、short-detour 全部 4 组端点与 short-water 第 100 组；其余 178 次（short-water 其余端点、mid、long-tight、long-wide）都在争用下运行。争用对单代 GPU 计算多的大种群更不利。
- 主要结果：全部运行无一缺可行解。全部 288 次的最差倍数：种群 3072 为 1.235，1536 为 1.262，384 为 1.332，48 为 4.823。平均 IGD+（48 / 384 / 1536 / 3072）：mid 0.410 / 0.069 / 0.070 / 0.086，long-tight 0.209 / 0.081 / 0.107 / 0.089，long-wide 0.087 / 0.053 / 0.035 / 0.048，short-detour 0.078 / 0.035 / 0.024 / 0.030，short-water 0.024 / 0.006 / 0.004 / 0.005，short-clear 0.010 / 0.004 / 0.003 / 0.003。只用干扰前完成的 9 组端点重新打分：1536 为 1.078，3072 为 1.133，384 为 1.246，48 为 2.226。120 秒内完成代数中位数（48 / 384 / 1536 / 3072）：long-tight 25.5 / 10.5 / 4.5 / 3.5，mid 39 / 24.5 / 21 / 10，short-detour 97.5 / 62.5 / 31.5 / 15，short-clear 60 / 55.5 / 47.5 / 19。
- 结论：GPU 上种群 48 明显吃亏，最差倍数约为其余三档的 4 倍，mid 与 long-tight 的平均 IGD+ 是 384 档的 2.5–6 倍。384、1536、3072 三档之间差距在 1.08–1.33 倍以内；干扰前的短距场景里 1536 最好，3072 次之。长距场景下大种群 120 秒只跑 3–5 代，且结果受争用影响，1536 与 3072 是否优于 384 尚不能下结论，需在 GPU 空闲时重跑 mid 与两类长距。按协议本条不改 `config/default_config.json`。
- 相关提交：见本条所在提交。
- 状态：有效。

## 2026-10-30 未推送提交审查与远程融合验收

- 实验名：pre-push-review-20261030-a2fba2f。
- 目的：审查 `a2fba2f` 及之前尚未推送的 110 个提交，融合远程更新，修复可复现缺陷后验证整体代码。
- 版本：审查前备份分支 `backup/pre-review-20261030-a2fba2f`；远程新增 `4e072e4`、`ccf65e0`，合并提交 `1dae228` 保留双方历史，不重写已有提交。
- 入口：`conda run -n torch311 pytest -q --durations=10 --junitxml=/tmp/pre-push-review-final.xml`；`PYTHONPATH=.:masking_pipeline conda run -n torch311 pytest -q masking_pipeline/tests`；`npm --prefix frontend run test:problem-snapshot`、`test:routing`、`build`。
- 配置：Python 仅用 torch311；数值线程为 1，MKL 使用 SEQUENTIAL；宿主机两张 RTX 4090，实际执行单 CUDA 和同步双卡测试。前端 Node.js 20.20.2；本次构建通过，但不替代文档要求的 Node.js 22 环境验收。
- 输出：`outputs/validation/pre-push-review-20261030-a2fba2f/pytest-final.xml`、`summary.json`，包含审查版本、代码内容摘要、测试结果与未覆盖范围；本机产物不入 Git。
- 修复：hybrid CPU 种子完整评分保持在 compiled CPU 上下文内，初始化窗口按 seed 目标计；第 0 代扩群只作用于完整 PILOT hybrid，保留旧初始化模式；区分 CPU seed 与扩群后重复槽位，补记扩群耗时。基础退距与永农缓冲缓存加入已加载数组的内容摘要，修复同尺寸同 mtime 改写后误用旧掩膜。两份前端适配器测试改用独立合成数据，不依赖被忽略的历史实验目录。
- 合并：两个文本冲突均人工处理。保留远程 20 km 上限、收藏只读交互、动态地图留白，同时保留本地选线图层、点选隔离和固定真北朝上；同步修正收藏说明中的旧入口和缓存、初始化文档。
- 主要结果：首次完整回归 1068 passed、6 skipped、1 failed，唯一失败为上述缓存失效，已在沙箱内外复现。最终完整回归 1071 passed、6 skipped、0 failed，用时 93.76 秒；分割流水线 18 passed；前端通用测试、选线测试和生产构建全部通过。新增回归先失败后通过，覆盖 CPU 评分边界、旧模式不扩群、CPU/CUDA 扩群及重复槽位一致性、保持原 mtime 的缓存更新。文档代码路径核对无断链，未推送增量中未发现常见私钥或访问令牌格式。
- 验证边界：6 个跳过项为 2 份缺失的历史场景/参考产物，以及 4 个要求隔离 PostgreSQL 的用例。本次未重做浏览器验收、PostgreSQL 故障演练或多 seed 质量/耗时矩阵；测试通过不证明初始化策略在所有场景的质量不退化。沙箱内 TestClient 停住及 NVIDIA 不可用均通过沙箱外复跑排除，不作为代码失败。
- 维护：同步建模、算法迁移、测试策略、前端规格和代码地图；助手能力未新增，远程收藏/场景能力提示随合并保留。未发现应删除的过期项目产物；两个未跟踪原始压缩文件保持，不加入提交。
- 相关提交：合并 `1dae228`；修复、对应权威文档和本记录在本条所在提交中一并保存。
- 状态：有效。

## 2026-10-30 PILOT 张量初始化 48 条 CPU seed 与第 0 代设备扩群对照

- 实验名：routing-init-seed-cap-compare-20261030。
- 目的：验证 tensor/hybrid 初始化改动（CPU 只做 `min(popsize, 48)` 条 A*/RRT/fill seed，第 0 代入口用张量变异批量扩到 `popsize`）在真实场景 CUDA 下的正确性、初始化提速和等代数前沿质量变化；同时审查实现并修正诊断口径。
- 入口：临时脚本 `/tmp/pilot-compare/compare.py`（逐档种群顺序运行并记录诊断与前沿），未入库；旧代码用提交 `ad73a75` 的临时 git 工作树 `/tmp/pilot-before` 运行。
- 关键配置：场景 `cangnan-utm-v2`，起终点与任务 `routing-1793330618079` 相同，两版共用同一份独立场景快照；seed 123，6 代，`cuda:0`，张量演化与张量评价，当前默认参数；种群 384、1536、3072，先跑一次种群 384 预热。质量比较以两版合并前沿为参考前沿。
- 输出：`outputs/pilot-init-cap-compare/`（`task.json`、`rows-before.json`、`rows-after.json`、`fronts-before.npz`、`fronts-after.npz`）。
- 主要结果：初始化时间 0.67 / 6.90 / 18.03 → 0.32 / 0.32 / 0.32 秒（种群 3072 约 56 倍）；fill 尝试 2155 / 25534 / 58630 → 36；初始化评价 398 / 1635 / 3241 → 55。6 代总时间 10.9 / 22.9 / 41.2 → 10.9 / 19.0 / 26.4 秒；6 代总评价数 34734 / 132908 / 247155 → 40004 / 165341 / 342719（+15%～38%，扩群候选含各变异操作中间评价）。扩群后初代唯一条数 151 / 376 / 679（名义 384 / 1536 / 3072），由 `initial_unique_population` 记录。6 代 IGD+（种群 384 / 1536 / 3072）：0.0082 → 0.0451、0.0104 → 0.0077、0.0072 → 0.0044；epsilon 同向（种群 384 0.088 → 0.165，1536 持平，3072 0.111 → 0.054）。同 seed 两次改后运行（含诊断修复后）全部算法数字逐项相同。审查中发现 `initial_gpu_expansion_reuses` 原实现可为负，已修正为与 `evaluated_offspring_reuses` 同口径；修复前后算法结果逐项相同。
- 结论：实现正确，初始化不再随种群增长；本样本下种群 1536、3072 的 6 代质量不差且略好，种群 384 略差。单 seed 单 case、6 代样本，质量结论只作参考，不作统计证明；如需定论按 `routing_popsize_gpu.json` 的完整矩阵重跑。
- 相关提交：见本条所在提交。
- 状态：有效。

## 2026-10-30 选线默认配置改为种群 1536、24 代

- 实验名：routing-default-popsize-1536-gen24-20261030。
- 目的：把「一分钟左右出结果」口径下质量最优的种群与代数定为 `config/default_config.json` 的 `routing` 段默认值，替换原种群 48、80 代。
- 入口：临时脚本（候选配置对比与设备复测，未入库）；分阶段剖析脚本 `/tmp/pilot-compare/profile_stages.py`。
- 关键配置：场景 `cangnan-utm-v2`，起终点与任务 `routing-1793330618079` 相同，同一份独立场景快照；seed 123，张量演化与张量评价；候选 A 为种群 1536 × 24 代，候选 B 为种群 3072 × 12 代；两版合并前沿作参考。
- 主要结果：候选 A 总时间 58.8 秒、IGD+ 0.0016、帕累托 1097 条；候选 B 总时间 46.7 秒、IGD+ 0.0044、帕累托 852 条、epsilon 更小（0.048 对 0.142）。按覆盖口径选 A。设备复测：同一配置 `devices=["cpu"]` 60.1 秒、`cuda:0` 58.8 秒，均满足一分钟口径，故 `devices` 默认值不改。分阶段剖析（种群 384→12288）：初始化恒定 0.03 秒，时间增长来自评价（占约一半）、全局注入填充（新种子数 = `ceil(popsize × global_fraction)`，随种群线性）和子代生成修复三个模块；排序与精英局部搜索不是瓶颈。
- 依据补充：「大种群 GPU 等时间对照」（120 秒）中种群 1536 综合最优（干扰前重打分 1.078，优于 3072 的 1.133）。
- 变更：`routing.popsize` 48 → 1536，`routing.max_generations` 80 → 24；`max_evaluations` 保留，仍是旧任务换算代数的兼容字段，不决定停止。助手提示与插件表单默认值经 `load_default_config()` 动态读取，无需另改。
- 边界：一分钟口径对短距场景成立；长距 mid 约 2–3 分钟、long-tight 约 10 分钟（每代成本随塔数与障碍上升）。质量结论基于单 seed 单 case 候选对比加既有 120 秒对照，非全矩阵证明。
- 相关提交：见本条所在提交。
- 状态：有效。

## 2026-10-30 大场景分割 OOM 修复与批量推理

- 实验名：masking-segment-smooth-tiling-batch-20261030。
- 目的：20 km 场景（卫星图 34906×34906）在 segment 阶段 GPU OOM；定位根因并修复，保证结果不变，同时压低显存与分割时间。
- 根因：`masking_pipeline/segment.py` 的 `majority_smooth()` 把整幅粗掩膜 one-hot 成 (1, 6, 34906, 34906) float32 一次性上 GPU 做 3×3 平均池化，输入加输出约 54 GiB，远超 24 GiB。滑窗推理（每窗口恒定）与 logit 融合（磁盘 memmap）均不是瓶颈。
- 改动：`majority_smooth()` 改为按 512 行分块加 halo 执行同一 one-hot + avg_pool2d + argmax，结果与原实现逐位一致（avg_pool2d 每像素独立，halo 保证窗口完整）；滑窗推理改为批量（默认 batch=4，`--infer-batch-size` 可调），数值与逐窗口路径仅有浮点末位差异。
- 入口：单元测试 `masking_pipeline/tests/test_segment_smooth.py`；端到端 `python masking_pipeline/run.py --lat 27.524 --lon 120.149 --radius-km 10.422 --target-height 18000 --target-width 18000 --output-root outputs/masking-sites --step segment --resume`。
- 主要结果：分块平滑与原实现在 CPU/CUDA 上 7 种尺寸逐位一致；34906×34906 合成掩膜平滑峰值显存 **1232 MiB**（原实现约 54 GiB，必 OOM）。批量一致性（3488×3488 实图，batch=8 对 batch=1）：94/12,166,144 像素类别不同（0.0008%）。推理 batch=4 峰值 1671 MiB；速度 48 → 38 ms/窗口（1.3×），batch≥4 后 GPU 前向（约 19 ms/窗口）饱和，再大增益小。20 km 场景端到端：**1882.5 秒（31.4 分钟）通过**，segment 阶段记录 passed；产物 fine/coarse mask 各 1162 MB，粗分类分布（1/50 抽样）山区 94.9%、field 1.7%、road 1.1%、other 1.0%、water 0.8%、building 0.5%，符合该山区场景。时间构成：滑窗推理约 13 分钟，融合取类、平滑、保存与全尺寸可视化约 18 分钟。
- 边界：批量推理的末位差异在百万分之一像素量级，不改变分类语义；未做双卡并行与可视化降采样（另一张 4090 闲置时可将推理再减半，可视化目前是收尾大头）；`masking_pipeline` 测试 22 项、主仓全量 1075 项通过。
- 相关提交：见本条所在提交。
- 状态：有效。

## 2026-10-30 行政边界只读显示图层与助手评测

- 实验名：admin-boundaries-display-v1。
- 目的：决策地图原本没有任何行政信息。从随仓库的浙江 OSM PBF 提取区县级（admin_level=6）和乡镇/街道级（admin_level=8）边界与名称，作为只读显示图层接入地图、GIS 面板和 PNG 导出；不进建模、优化或报告。永嘉等场景乡镇级缺失如实缺画，不补第三方数据。
- 入口：`masking_pipeline/extract_admin_boundaries.py`（产物 `masking_pipeline/data/regional/admin_boundaries.geojson`）；`GET /api/v1/scenes/{scene_id}/admin-boundaries`；助手评测 `experiments/agent_eval.py --cases`（图层操作 12 条子集）；浏览器走 `http://10.28.0.176:5176`。
- 关键配置：来源 `zhejiang-261020.osm.pbf`，与道路同源；外环由无序 outer ways 链接组装，内环挂洞；EPSG:3857 下按 20 m 简化；标注点用 polylabel 极点。评测模型 `deepseek-flash`，每条重复 2 次。
- 主要结果：提取 924 个 relation，建成 844 个边界（80 个省界边缘断头 relation 跳过并计数）。pytest 全量 1081 passed、6 skipped（既有前端 proj4 守卫失败已由 `759b20a` 修复）；masking 测试 26 项通过；前端构建与 mjs 单测通过。浏览器实测：苍南场景接口返回 7 个要素（区县级 4、乡镇级 2、标注点 1），「莒溪镇」标注显示，GIS 面板开关、两级图例和「非官方界线，仅供空间参考」注记齐全，显隐切换生效。助手评测 24/24：新增「关掉行政边界」「显示区县和乡镇界线」均通过；评测框架本次新增 `snapshot_layers` 用例级图层覆盖（首跑「显示」用例因快照默认开启被判为无需提案，加覆盖后通过）。
- 边界：行政界线是 OSM 社区数据，非官方勘界成果，图例与助手知识均注明仅供空间参考。PNG 导出的名称标注用 canvas 补画（底图无字体），本次未逐张核对导出图。
- 备注：本次改动的 4 个前端/后端文件（`backend/app/api/routes.py`、`frontend/src/api.ts`、`frontend/src/map/map_workspace.tsx`、`frontend/src/styles.css`）在工作区中被一并卷入 `1fcd0e1`，本条所在提交保存其余全部文件。
- 相关提交：见本条所在提交及 `1fcd0e1`。
- 状态：有效。

## 2026-10-30 行政边界与场景删除提交前复核

- 实验名：integration-review-admin-and-delete-20261030。
- 目的：复核本地新增图层与删除功能，纠正残缺行政区域和隐藏图层 PNG 导出，验证同场景并发删除互斥。
- 入口：`masking_pipeline/extract_admin_boundaries.py --output outputs/integration-review-20261030/admin_boundaries.geojson`；`masking_pipeline/tests/test_admin_boundaries.py`；`tests/test_admin_boundaries.py`、`tests/test_scene_delete.py` 和助手回归；Chromium 验收脚本 `outputs/integration-review-20261030/validate_admin_boundary_export.mjs`。
- 关键配置：同一浙江 PBF、原有 20 m 简化容差；不完整外环、内环或缺失 way/node 时整条 relation 跳过。浏览器用独立端口 15189 和合成区域，不访问真实场景或数据库。
- 输出目录：`outputs/integration-review-20261030/`，含重新生成的 GeoJSON、`admin-export.png` 和 `browser-summary.json`；通过核验的 GeoJSON 同步到 `masking_pipeline/data/regional/admin_boundaries.geojson`。
- 主要结果：924 个 relation 保留 841 个，剔除旧产物中残缺的婺源县、山阳镇和江湾镇；所有区域有效，全部标注落在对应区域内部。苍南县、永嘉县、龙港市仍在。新增测试先复现缺节点连成假边、残缺 relation 部分发布和并发删除 500，修复后 8 项边界提取单测与 42 项后端/助手定向测试通过。前端完整快照回归和生产构建通过。真实 Chromium 验证无已加载地图边界时，导出请求自己的 GeoJSON 能绘制边界及名称，图像中有 2871 个亮色像素；导出恢复隐藏状态，显隐切换正常，无地图错误或页面异常。
- 边界：本条不替代后续远程合并后的完整回归；没有运行新的模型在线评测。
- 相关提交：本条所在提交；审查基线 `1e2e1e1`。
- 状态：有效。

## 2026-10-30 远程更新合并与完整回归

- 实验名：integration-review-remote-master-20261030。
- 目的：审查并合并远程 4 个新提交，验证本地场景删除、框选建场与行政边界功能和远程的大图处理、历史案例加载、界面指标及道路通行规则。
- 入口：主仓 `conda run -n torch311 python -m pytest -q`；在 `masking_pipeline/` 运行 `conda run -n torch311 python -m unittest discover -s tests -v`；前端 `npm run test:problem-snapshot`、`npm run test:routing`、`npm run build`；浏览器脚本 `outputs/integration-review-20261030/validate_admin_boundary_export.mjs`；`experiments/agent_eval.py`。
- 关键配置：本地审查基线 `1e2e1e1`，本地修复 `ab2b8e8`，远程 `origin/master=582d8e6`；实际可见两张 RTX 4090，主仓与流水线 GPU 检查均在沙箱外执行；测试使用临时场景和数据库。保留远程的行分块实现并合并本地 CPU/CUDA、显存和不同块高回归。
- 输出目录：`outputs/integration-review-20261030/`；助手首轮 `outputs/agent_eval/integration-review-20261030/`，修正后复测 `outputs/agent_eval/integration-review-20261030-confirmed/`。
- 修复：内部 PNG 裁剪和缩图不再触发通用像素限制，也不修改 Pillow 全局状态；负分类、非整数分类和非法块高明确报错；历史案例加载一次生成已恢复表单、评价键和完整候选池，不在 React 状态更新函数里改外部引用。补齐历史导入与道路距离隐藏的前端文档，并验证类别 3 对建站和进站的不同规则，永农约束仍保持。
- 主要结果：主仓 **1087 passed、6 skipped**（93.83 s），覆盖 CPU、CUDA 与双卡；独立流水线 **33 项全部通过**，34906×34906 掩膜平滑峰值 **976 MiB**；前端快照回归、选线回归和生产构建通过；合并后再次运行 Chromium 导出检查通过，无页面和地图异常。新增 PNG、道路掩膜和删除定向回归 38 项通过。助手首轮 12/13，失败为模型连续漏填 `rationale`，后端正确拒绝提案；明确必填理由并补充道路类别与行政边界入口说明后，59 项助手回归通过，在线 13 个用例各重复两次 **26/26**，历史保存值说明正确，不可用行政图层没有提案。
- 未验证边界：2 个旧版苍南场景回归因 `scenes/cangnan` 缺失跳过；4 个 PostgreSQL 分支因未设置隔离 `TEST_JOB_DATABASE_URL` 跳过。没有把这些项目计为通过。没有重跑完整遥感模型推理、真实 Redis/PostgreSQL 故障恢复或所有历史大场景；在线模型重复通过不代表今后每次输出都确定正确，提案校验与确认流程继续保留。
- 相关提交：本条所在合并提交，父提交 `ab2b8e8` 与 `582d8e6`。
- 状态：有效。

## 2026-10-30 access_policy 运行时导入错误恢复

- 实验名：access-policy-runtime-20261030。
- 目的：定位运行中的服务报 `cannot import name 'access_policy' from 'experiments.constraint_mask'`，验证恢复后的真实场景评价。
- 入口：`outputs/validation/access-policy-runtime-20261030/probe.py`、`outputs/validation/access-policy-runtime-20261030/restart_api.py`；`tests/test_construction_report.py` 和 `tests/test_site_report_api.py`。
- 关键配置：代码 `583e013`，API 使用 `torch311`，监听 8010；场景 `cangnan-utm-v2`，只读评价位姿 `[900, 900, 0]`，建筑尺寸从默认 JSON 读取，不提交优化或编辑地图。
- 输出目录：`outputs/validation/access-policy-runtime-20261030/`，保留重启前日志、请求响应和进程更换记录。
- 主要结果：当前文件包含该函数，全新 Python 可正常导入它及其调用模块；实际服务的同一场景评价返回 500，日志确认导入错误。旧 API 从 17:24 启动，相关源码在 18:04 更新，目录和解释器均正确，故障来自跨版本模块缓存。核对日志中 41 个任务均无活动状态后，保留原进程环境，优雅重启 API 及其内置 worker，未重启前端、未改场景或收藏。相同请求随后返回 200 和完整评价数据，前端代理健康检查正常；30 项相关 pytest 全部通过。
- 边界：没有修改算法或增加导入兜底。内存任务状态随进程重启清空，已完成实验产物和收藏保留；运行指南补充手动合并后也必须重启 Python 服务，并用实际评价验证。助手能力和协议未改变。
- 相关提交：本条所在提交；运行代码 `583e013`。
- 状态：有效。

## 2026-10-31 CAD 用地图层导入验收

- 实验名：cad-import-validation-20261031。
- 目的：验证完整 CAD 的图层分类可进入现有土地利用与建设约束，并保留原农田策略；不从只有行政边界的图纸伪造地物。
- 入口：`experiments/validate_cad_import.py`；`tests/test_cad_tool.py`、`tests/test_cad_landuse.py` 及土地编辑、附件、统一导入和助手回归。
- 关键配置：经用户授权使用本机 `py10`（Python 3.10）；ezdxf 1.4.3、LibreDWG 0.14。独立 20×20、1 m、EPSG:32651 合成场景，四类方形地物；原始 `苍南莒溪镇.dwg` 只读检查，不修改真实场景。
- 输出目录：`outputs/cad-import-validation-20261031-final/`，含合成 DXF、API 生成的分类预览和建设可行性图片、隔离场景及 `summary.json`。
- 主要结果：88 项后端回归通过；前端生产构建和上传请求回归通过。完整 DXF 上传、图层识别、投影预览、应用、建设可行性生成和撤销恢复链路通过；四类各覆盖 16 格，农田允许/禁止策略按现有规则分别生效，撤销后恢复原始用地。块变换、闭合线网、孔洞、无效几何/CRS、过期预览、发布回滚、人工修正优先及重建重投影均有回归覆盖。
- 验证边界：原始 DWG 仅含乡镇边界，不作为完整地物分类样本。合成 DWG 写出工具生成无效句柄，该结果不计为通过；完整分类链路用明确标注的合成 DXF 验证，原始 DWG 转换读取单独记录诊断。浏览器控制通道和 Docker 服务不可用，未完成真实浏览器及容器构建实测。未开展遥感推理、真实完整 CAD 地物准确率评估或正式优化实验。
- 相关提交：本条所在提交；上一阶段附件上传为 `56263b8`。
- 状态：有效。

## 2026-11-20 创建场景配置版本混用恢复验收

- 实验名：scene-runtime-repair-20261120。
- 目的：修复创建“润泽变1”在 `rebuilding_scene` 阶段因 `station_schemes` 字段失败，验证实际服务与当前代码一致。
- 入口：`POST /api/v1/jobs`，插件 `site.build_scene`；`tests/test_project_config.py`、`tests/test_coordinate_scene.py`；局域网 Chromium 场景选择与刷新验收。
- 关键配置：代码基线 `dadf963`，保持 `sync/remote-master-20261022` 分支；Conda `torch311`；纬度 `27.60658`、经度 `120.3955`、边长 `1800 m`、名称“润泽变1”，其余值读取默认 JSON。重试原失败任务 `9ebeca36-065e-4911-951b-931740814e3c` 的原始配置。
- 输出目录：`outputs/dev-servers/diagnostics/runtime-repair-20261120/` 保存重启前日志、22 条任务记录、重试任务结果、数组核验和浏览器证据；实际场景为 `scenes/lat27.606580_lon120.395500_r0.900km_z18_g1800x1800_rb500m_utm_v2/`。
- 主要结果：旧 API 启动于 11 月 2 日 16:33，字段在当天 22:35 加入；旧类读取当前 JSON 精确复现同一异常，新进程读取成功。确认可查询任务均无活动状态后，重启 API、内置 Worker 和前端，不拉取或合并代码。真实重试任务 `c92b44c3-db18-47fd-8f04-b0694b85357c` 在 `6.712 s` 后成功就绪；DEM、用地、障碍、道路 Voronoi 均为 `1800×1800`，DEM 全部有限，需求点为 `[64, 2]`。32 项定向测试通过；浏览器刷新前后两次选择新场景、读取图层均成功，无脚本异常、真实接口失败或 HTTP 错误。
- 验证边界：复用已有遥感与 DEM 输入，没有重新运行完整遥感模型推理或优化；浏览器卫星瓦片使用本地测试图片，不代表外部影像服务可用。切换场景与刷新主动取消旧请求单独记录，不计为网络故障。旧内存任务记录已备份，重启后不再保留在任务接口中；场景、历史实验和收藏未清理。助手能力和协议未改变。
- 相关提交：本条所在提交；验收代码基线 `dadf963`。
- 状态：有效。

## 2026-11-20 选线精确穿格复用验收

- **目的与入口** 检查 CPU 张量评价器对重复有向档段的复用。使用固定种子重放短距和长距任务，运行 `experiments.validate_routing` 独立复核发布线路。回归入口为 `tests/test_routing_tensor_evaluator.py`。
- **配置与输出** CPU 张量评价，短距两代、长距一代，各用两个种子交替运行。本机验收产物包括档段复用对照结果和 `final-cpu-acceptance/verified.json`。
- **结果** 四对 CPU 运行的候选坐标、四项目标、逐项违规、精确前沿索引和评价次数逐对一致。在这些任务上，端到端耗时减少约 22%–43%。独立复核的 111 条发布线路均可行，同一任务两次发布的 `routes.json` 字节一致。软件在 CPU 上复用有向档段，CUDA 仍按原微批逐档穿格。
- **相关提交与状态** 实现随本次软件集成交付。有效。

## 2026-11-20 选线端点预检、局部几何与发布极值验收

- **目的与入口** 通过选线插件和 `experiments.validate_routing` 检查不可达端点的任务结果、几何加速前后的评价一致性及相似线路合并后的发布极值。定向回归见 `tests/test_routing_search.py`、`tests/test_routing_output.py` 和 `tests/test_routing_tensor_evaluator.py`。
- **配置与输出** 端点预检覆盖 24 组实景端点；精确加速配对运行分别使用 CPU 与 CUDA 的两代搜索；极值复核采用两组三代搜索。任务产物、前端提示及复核报告保存在本机验收目录 `four-fixes/`。
- **结果** 预检识别一个不可达终点，其余 23 组端点均有已知可行线路并正常放行。不可达任务按插件协议发布空线路和 `endpoint_unreachable`，评价数及代数均为零。局部几何预筛与 CPU 档段缓存启用后，配对的候选坐标、目标、逐项违规、精确前沿哈希和各阶段评价数一致。两组发布结果都保留了精确前沿的四项目标极值。
- **回归** 当次 Python 全仓 1242 项通过、6 项因缺少历史夹具或隔离测试数据库而跳过。前端选线测试和生产构建通过。浏览器重放确认任务提示可展示、编辑后清除、刷新后恢复。
- **相关提交与状态** 实现随本次软件集成交付。有效。

## 2026-11-21 张量选线默认机制验收

- **目的与配置** 确认默认 `routing.pilot.enabled_mechanisms` 包含已评价少塔子代保留、精英 VNS 塔位保留和走廊代表选择，并验证它们在环境选择和强制探查塔数边界时的行为。
- **入口与输出** 在 `torch311` 环境运行 `tests/test_pilot_integration.py` 的默认配置检查，以及 `tests/test_pilot_tensor_variation.py`、`tests/test_pilot_tensor_driver.py` 和 `tests/test_pilot_tensor_population.py` 中的删塔保留、VNS 可行与塔数边界、稀有走廊代表三个受控用例。前者检查配置，后三项各在 CPU 和 CUDA 上执行，结果输出至 pytest 终端。
- **结果** 七项检查通过。已评价且合格的候选按原塔位进入选择，强制上界探查仍编码。在仅余两条近邻线路的受控走廊中，截断保留其中一条代表。先前的四代 CUDA 发布复核中，启用 VNS 原塔位保留后发布的 178 条线路全部经 CPU 参考评价独立判为可行。
- **相关提交与状态** 实现和默认配置随本次软件集成交付。有效。

## 2026-11-22 软件交付集成验收

- **目的** 验证默认张量选线在有限显存中保持走廊评分，周期性 VNS 遵循任务保存的塔位保留和走廊配置，并与现有结果筛选和导出功能兼容。
- **入口与配置** 使用 torch311 和本机 CUDA 运行全仓 pytest；大种群回归使用 1,024 个体和 64 MiB 工作预算。前端运行 `npm --prefix frontend run build` 和 `npm --prefix frontend run test:routing`，并使用 Chromium 验证选址和选线在宽、窄视口下的筛选导出。
- **结果与输出** pytest 通过 1,278 项、跳过 8 项；前端构建及上述回归通过。软件测试结果输出到终端，前端构建产物位于 `frontend/dist/`。走廊分块、非默认分离间距、保留机制的启停、预检空结果和筛选后的坐标导出都有独立回归覆盖。
- **相关提交与状态** 随本次软件集成提交。有效。

## 2026-11-22 选线 CD-RL 可选机制的软件验收

- **目的与配置** 对比软件基线 `bda3495` 的张量 PILOT 与按需启用的走廊、塔数前瞻策略，保留原有默认机制和历史任务入口。软件配置、CPU 规划、张量演化与 CPU 发布复核贯通；研究实现来源为 `0a2c134`。
- **真实端点** 四类工况、每类两个新的端点和种子组合，种群 1536。GPU 六代八对的平均发布 IGD+ 从 0.06294 降至 0.00419，固定 32,768 项评价账本前缀时为 5 胜 3 负。六代合格几何通道均值从 3.375 变为 3.250。默认 24 代在其中四对上各改善 IGD+ 和 ε，最低塔数分别减少 1、1、2、1 基；最多交付八条、门槛 0.25 时，平均合格几何通道从 1.75 升至 3.25。新策略作为选线高级参数中的显式开关。
- **移植核对** 在 2 张 RTX 4090 上，每对使用同卡，分别重放四个 24 代软件任务。四对共发布 2,161 条线路。账本评价数、32,768 项前缀前沿、CPU 复核数、发布目标向量和用于通道评分的压缩折线与研究实现逐项一致。另在 CPU 上完整重放短距六代一对。四例的搜索至归档实耗均值为旧软件 79.46 秒、研究版 82.06 秒、集成版 81.32 秒；它们是单次工作负载测量。
- **加速与功能回归** 塔数前瞻在主机以 float64 数组批量递推，相邻塔数在同一步读同一张旧值表；走廊 RMS 查询在设备上按显存预算分块。主机单核五次重复的中位数，在 8×5、32×12、128×32 个走廊×塔数状态上，新旧价值表逐值相同，递推微基准分别提速 1.99、3.47、3.89 倍。1×1 时标量版 0.0056 ms、数组版 0.0319 ms。该加速比仅针对递推。软件全仓 pytest 1,280 项通过、8 项跳过；真实 Jobs 开关两路、前端 `test:routing` 和生产构建通过。
- **入口与产物** 研究仓库的 `experiments/audit_routing_deployment.py` 生成配对档案，紧凑证据在 `paper/ci_letters/evidence/cd_rl_deployment_audit.json`，详细数据在该仓库 `outputs/routing-deployment-audit-20261122/`。软件侧配置随任务保存在算法参数中，可在 CPU 或 CUDA 上使用。相关变更随本条提交。状态：有效。

## 2026-11-23 选线交互、历史任务与重复计算核查

- **范围与入口** 核查软件 `master` 的 `ca0727d`。在隔离的 400 × 400 场景用 Chromium 提交真实 Jobs 任务，经 FastAPI、worker 和 `routing.nsga2` 读取结果。实景计时走 `experiments.launch_routing_run`。使用 `torch311`、全仓 pytest、前端 `test:routing` 和生产构建。逐项计数与环境保存在本机 `outputs/validation/routing-software-audit-20261123/summary.json`。
- **交互** 默认 CD-RL 关闭。勾选后，CPU 张量任务实际使用提交的 16 个体、3 代及 CD-RL。界面显示 4 条筛选方案和 7 条完整前沿线路；切换、对比和刷新均未重新提交。普通 CSV 和 JSON 导出均为清单中的 4 条。取消后续 300 代任务后，上一次结果仍可查看。
- **历史兼容与溯源** 旧任务 `routing-1793062752732` 的预算为 768 次评价、每代 48 个体。后端迁移为 16 代，页面回填默认值后重跑为 24 代。另一个早于策略字段的任务 `routing-1793064789311` 保存了张量演化与编译 CPU 评价的组合；补入当前 PILOT 默认策略后，后端拒绝重跑。新跑的两个 GPU 任务，其筛选清单均把临时目录名 `run` 记作实验 ID，正式摘要保留正确任务名。以上三项待修。
- **实景耗时** 苍南 1,800 × 1,800，种子 123，384 个体，3 代，单张 RTX 4090。预热后默认机制与另开 CD-RL 各测一次，快照至任务返回分别耗时 4.854、4.740 秒，搜索至复核、归档为 4.320、4.288 秒。两个输出器分别对 107、127 条重叠线路再次生成 CPU 详细报告，耗时 97、87 毫秒，共同字段逐条一致。默认组 CPU 精确复核使前沿从 211 条变为 209 条；复核收敛后的末次重复前沿提取仅耗 4.9 毫秒。摘要的 `elapsed_s` 截止首批报告，完整前沿写出时间另记在 `three_mode_seconds`。
- **交互与演化微基准** 将全部可见塔基范围投影为 GeoJSON，当次苍南筛选集 54 条、165 基塔用 4.2 毫秒，完整前沿 209 条、597 基塔用 17.3 毫秒。上述历史长线任务 `routing-1793062752732` 的前 100 条共 6,937 基塔，用 167.7 毫秒，均在 Node 中预热一次，再取七次计时的中位数，仅含要素构建。演化驱动每代末两次匹配相同新旧种群；在用实景线路组成的 1,536 行固定批次中，复用第一次匹配的结果逐值一致，两次与一次的 GPU 同步计时中位数分别为 1.436、0.724 毫秒。
- **验证状态** 单卡全仓 1,277 项通过、11 项跳过，另在双卡补跑其中 3 项，均通过。剩余 8 项依赖隔离 PostgreSQL、苍南施工夹具或历史 R3 诊断。前端选线回归和生产构建通过。本次仅记录核查结果。状态：有效。

## 2026-11-23 选线历史重跑与重复计算修复验收

- **目的与入口** 以 `81bed83` 为对照，验证历史迁移、正式发布 ID、地图更新和算法结果等价性。使用隔离 FastAPI、worker、Chromium 检查界面，使用 `RoutingPlugin.run` 对照苍南实景。原始计时、计数及产物对照见本机 `outputs/validation/routing-replay-reuse-20261123/summary.json`。
- **历史回放** 使用 `routing-1793062752732` 和 `routing-1793064789311` 原样保存的算法参数，在隔离 400 × 400 场景经「导入案例」回填并通过 Jobs 接收重跑。分别保留 48 个体、16 代、NumPy/reference 和 64 个体、512 代、tensor/compiled_cpu，两份都恢复 standard。另在同一隔离场景经插件跑完 16 和 512 代，分别得到 2 和 57 条前沿线路。浏览器还验证 CD-RL 开关、两档、选中与对比、CSV/JSON 导出、刷新及取消。完成和刷新均按实验 ID 取单条记录，两个实景清单分别使用 `audit-base` 和 `audit-cd`。
- **地图更新** 使用历史长线前 100 条、6,937 基塔。Node 测量 21 次选中和对比更新，中位耗时 176.02 → 0.032 毫秒，单次坐标投影 353,987 → 0，几何上传 21 → 0 次。计时范围为前端要素构建及样式提交前的调用开销，MapLibre 绘制耗时另计。
- **实景性能与质量** 苍南 1,800 × 1,800，RTX 4090 单卡，种子 123、384 个体、3 代，每种模式预热后重复 3 次。默认组任务总耗时中位数 4.489 → 4.327 秒，两段写出合计 0.334 → 0.254 秒；CD-RL 组分别为 4.781 → 4.581 秒、0.358 → 0.259 秒。详细报告调用分别由 316 → 209 和 346 → 219；两组的种群匹配各 12 → 9 次，前沿提取各 3 → 2 次。CPU 仍分别复核 211 和 219 条，最终前沿为 209 和 219 条，筛选方案为 54 和 72 条。每组的线路 JSON、两个 CSV、分组及推荐占位文件逐字节相同。结果适用于本轮三代工作负载。
- **验证状态** 全仓 pytest 1,282 项通过、8 项跳过，选线张量及双卡专项 20 项通过。前端 `test:routing`、`test:problem-snapshot`、生产构建及隔离 Chromium 验收通过。实现、回归和文档随本条提交。状态：有效。

## 2026-11-23 选线修复独立复核与早期存档兼容边界

- **范围与入口** 复核软件提交 `da27445`，性能对照为 `81bed83`。入口为隔离 Chromium、Jobs 与 worker、`RoutingPlugin.run`、CPU `RouteEvaluator` 及前端 `syncRoutingLayer`。机器计数、逐对耗时、产物 SHA-256 和兼容性反例保存在本机 `outputs/validation/routing-fix-review-da27445/`。
- **历史任务** 两份指定存档在 400 × 400 隔离场景由浏览器提交的原作业跑满 48 个体 × 16 代与 64 个体 × 512 代，策略均恢复为 standard，分别使用 NumPy/reference 和 tensor/compiled_cpu。正式 ID、按 ID 回读、刷新、CSV/JSON 导出及取消均通过。另检查本机 52 份选线配置，其中 9 份更早的验证存档缺少两项后端字段。四个对应版本原本均使用 NumPy 和 CPU 参考评价，现在会迁移为 PILOT 和张量演化、张量评价。旧任务的代数换算正确，此类存档的算法恢复仍待修。
- **地图与产物** 原长线样本 100 条、6,937 基塔，21 次仅切换选中与对比时，单次投影 353,987 → 0，调用耗时中位数 175.59 → 0.027 毫秒，未计入地图绘制。另用真实 MapLibre 在 Chromium 上叠放两条线路，切换后线路和塔点的拾取顺序均随选中项更新，未再次投影或调用 `setData`。两种模式各六份成果文件前后逐字节一致。独立 CPU 复算完整前沿 428 条线路、1,686 个档段，四项目标、可行性和逐档报告一致。
- **性能** 苍南 1,800 × 1,800，种子 123，384 个体、3 代。固定单张 RTX 4090、CPU 亲和性及单线程，两版预热后按平衡顺序每种模式执行 4 对。默认模式任务中位数 4.393 → 4.335 秒，写出 469 → 374 毫秒。CD-RL 模式分别为 4.638 → 4.541 秒和 495 → 389 毫秒。写出在八对中均更快，整项任务在两种模式各四对中均有三对更快。另一次与其他回归并行的三次重复测量中，默认模式任务耗时为 4.682 → 5.114 秒。两段写出时间均已纳入 `elapsed_s`，`task_elapsed_s` 度量插件执行。
- **回归与状态** 单卡全仓加双卡补测累计 1,282 项通过，8 项因隔离数据库或本机历史夹具缺失未运行。前端选线、问题快照回归和生产构建通过。本次记录独立核验结果，状态为有效。

## 2026-11-23 CD-QL 软件部署与有效性验收

- **目的与入口** 将研究提交 `9fd987e` 的 Q-learning 调度通过 `routing.nsga2` Jobs 接入软件，验收新旧开关、历史配置、CPU/CUDA 执行、正式发布产物及相同预算的质量。代码口径见 `markdown/PILOT_ROUTING_MIGRATION.md`。配置和评分程序、压缩评价账本、任务计数与线上检查保存在 `outputs/validation/routing-cdql-deployment-20261123/`。
- **部署与交互** 确认正式 API 本生命周期已接收的两个任务均完成，保留命令和环境平滑重启 API 和内置 worker，API PID 从 3019468 变为 3149921。正式 5176 页面和代理健康通过，CD-QL 与 CD-RL 默认关闭且互斥，API 同时启用返回 422。两份旧配置分别恢复 16、512 代。部署后用正式前端和隔离 worker 跑完 CPU 作业，16 个体、3 代，记录 23 次请求、3 轮回放和 7 条 CPU 复核线路，发布 4 条筛选方案和 7 条完整前沿。刷新、CSV/JSON 下载和取消验证通过。
- **实景配置** 冻结苍南短距绕障和楠溪江长距宽档场景，端点沿用原软件核查 case 0/7，档距 160/500 m，种子 7101/7102。两张 RTX 4090 各负责一个工况，每个工况内相同 GPU、1,536 个体、24 代，默认、CD-RL、CD-QL 各跑一次真实软件 Jobs。整任务计时包含快照、搜索、CPU 归档、报告和发布。等评价比较取前 32,768 项评价账本，等时比较取搜索起算 60 秒内的可行记录，按各自前缀共同参考计分。
- **结果** 实际筛选清单 IGD⁺ 以同端点三组完整发布前沿的联合非支配集为参照。苍南按默认、CD-RL、CD-QL 顺序为 0.04015、0.01013、0.01150，楠溪江为 0.05144、0.00532、0.00786。CD-QL 两工况的筛选方案分别为 407、484 条，最低塔数为 9、9 基；CD-RL 分别为 359、395 条和 8、9 基。等时和等评价前缀的两例 IGD⁺ 均以 CD-RL 较低。楠溪江筛选清单 ε 由 CD-RL 的 0.06871 降至 CD-QL 的 0.04797。任务总耗时分别为 75.09/82.33/78.80 秒和 77.33/85.48/104.35 秒，均为单次测量。
- **独立复核** CD-QL 在两工况均执行 24 轮经验回放。苍南和楠溪江记录 32,414 和 30,210 次活跃请求，其中实得动作重标记 1,477 和 3,940 次。读回快照和完整前沿后独立 CPU 重算 4,082 条线路、47,025 个档段，全部可行，四项目标与发布文件一致。两处工况支持 CD-QL 默认关闭的实验选项。
- **回归与状态** torch311 全仓按文件分三组执行，共 1,286 项通过、8 项因数据库或历史夹具缺失跳过。前端 `test:routing`、生产构建和部署后 Chromium 验收通过。相关提交为本条所在的软件移植提交。状态：有效。

## 2026-11-23 选线正确性复查与边界修复

- **目的与入口** 在 `60c1f98` 复现最早历史配置、非法嵌套参数和 CD-QL 精修配额异常。以 FastAPI 定向断言、torch311 全仓分组回归、隔离 Chromium、CPU 参考复核及正式接口复查验收。结果在 `outputs/validation/routing-correctness-20261123/`。
- **修复** 9 份早期存档恢复为 standard、NumPy/reference/CPU 和 16 代，隔离页面实际重跑其中原样算法配置，24 个体跑满 16 代。不完整的 CD-QL/CD-RL 配置和未知的核心字段由 Jobs 和回填接口以 422 拒绝。CD-RL 与 CD-QL 共用整数配额分配，覆盖预算 8 分出 9、预算 12 分出 8 的两种反例，512 组权重边界的配额之和均与预算相等。
- **结果回归** 隔离 Chromium 验证提交、结果回填、刷新、导出及取消，复跑默认参数的 CD-QL 固定用例后，线路、完整前沿、分组和两份 CSV 与部署版逐字节一致。复核测试在忙碌场景中观测到一次施工可行域图层 409，随后取消及历史重跑均通过。用当前 CPU 参考评价器复算两个实景 CD-QL 产物的 4,082 条线路和 47,025 个档段，全部可行，四项目标一致，发布完整前沿内无被支配项。
- **部署与状态** 共享 API 空闲后平滑重启，PID 从 3149921 变为 3221898。5176 代理健康，旧配置回填结果、非法参数 422 和两个默认关闭的调度开关均经正式接口确认。全仓 1,294 项通过、8 项因 PostgreSQL 或本机历史夹具缺失跳过，前端回归及生产构建通过。修复、回归和记录随本条提交。状态：有效。

## 2026-11-25 CTX-QL 软件接入验收

- **目的与入口** 将研究仓库 `5d2c58a` 记录的 `ctx_ql` 接入 `routing.nsga2` Jobs 和选线高级参数。默认关闭，与 CD-RL、CD-QL 互斥。验收包含前端 `test:routing`、生产构建，以及 `test_contextual_scheduler_jobs_replay_and_publish_cpu_checked_front` 和 `test_contextual_q_learning_credits_actual_merge_and_single_delete`。
- **配置与结果** 合成场景 32 × 32 m、最大档距 10 m、16 个体、4 代。CPU 与 RTX 4090 张量任务分别执行 688 与 643 次评价，各记录 63 个学习样本，分别从 30 与 31 个存活子代估计后继价值。两任务各发布 2 条通过 CPU 复核的非支配线路。按各自保存配置重跑，评价次数和完整线路一致。额外的合档场景验证有合法单删位置时屏蔽合档、真实合档和普通删塔分别获得信用。
- **回归与产物** `torch311` 下配置、Jobs、发布、张量驱动、变异与 VNS 共 96 项通过。验收任务产物由 pytest 写入 `/tmp/ctx-ql-full-verification`。本次验收验证软件接入及复现行为，实景质量对照见研究仓库固定评价次数验收。实现、测试与记录随本条提交。状态：有效。

## 2026-11-27 master 合并后选线边界复核

- **目的与入口** 复核合并提交 `5f8683a` 的选线、既有线路约束和案例保存。在修复前复现四个问题，包括普通另存缺失跨越报告、线路悬停遗漏已保存的跨越指标、400 条相似线路组成一组时前端分组溢出，以及张量评价器关闭后仍持有既有线路距离栅格。修复后定向回归通过，场景右侧和底部边缘的塔位约束与精确 CPU 评价一致，CUDA 初始化前的预算检查计入距离栅格。
- **浏览器与输出** 隔离 FastAPI、Worker 与 Chromium 使用 400 m 场景、16 个体、4 代和 CTX-QL。从页面双击完成既有线路绘制，再提交、另存、重开。完整前沿 21 条，普通另存 14 条，其中 9 条有既有线路交叉；重开后仍保留原约束，实际地图悬停显示 13.0 m 的影响带长度和 1 次平面交叉。最终运行的临时输出位于 `/tmp/routing-merge-map.n5tdXFh3/outputs/`。宽窄窗口筛选案例、走廊切换与真实 MapLibre 选址对比色回归通过。
- **验证与状态** torch311 全仓回归 1,311 项通过、8 项因隔离 PostgreSQL、苍南预处理场景或历史诊断夹具缺失跳过。前端 `test:routing`、`test:problem-snapshot` 和生产构建通过。修复和回归随本条记录提交。有效。

## 2026-11-27 筛选案例与青蓝走廊合并复核

- **目的与入口** 复核合并提交 `fddc3b6` 的筛选案例重开、复位和走廊显示。针对旧选址快照增加回归，修复编辑后缺少原始基线时错误复用当前指标、空坐标被转成 0，以及详情浮窗挡住案例导入按钮。
- **浏览器与输出** 隔离 FastAPI、Worker 和 Chromium 使用 400 m 场景。选址案例保存并重开区分当前精确指标 9.123456789 与原始指标 1.25；缺失基线显示「未提供」，空坐标案例被拒绝且上一份结果保留，详情窗打开时可继续导入。选线使用 16 个体、4 代和 CTX-QL，生成 21 条帕累托线路，普通另存 14 条，其中 9 条含既有线路交叉。实际地图的走廊宽带为青蓝色，重开后可悬停查看跨越报告。输出在 `/tmp/filtered-site-final-audit.QhAxdPJL/verified-outputs/`。
- **回归与状态** torch311 全仓测试 1,311 项通过，8 项因隔离 PostgreSQL、苍南预处理数据或历史诊断夹具缺失跳过。前端回归、生产构建和 Chromium 宽窄窗口测试通过。修复与测试随本条记录提交。有效。

## 2026-11-27 共享前端走廊缺失恢复

- **现象与入口** 在共享 5176 的 Chromium 中打开苍南 182 条已保存选线案例，复现「线路走廊分组参数无效」。Vite 通过 `?import` 返回旧的 `routing_result` 模块，磁盘 JSON 已含全部走廊字段。共享 Vite 当时未监听仓库的 `config/` 目录。
- **修复与验收** 在 `frontend/vite.config.ts` 显式监听 `config/`，前端重新加载后用同一案例验证。182 条分为 6 组，组内数量为 73、12、21、3、62、11，走廊聚焦及返回全图成功，无页面错误。8010 API PID 222557 持续提供服务。隔离 Vite 实例对三次间隔替换后的参数均返回新值，前端生产构建通过。相关提交为本条所在修复。有效。

## 2026-11-27 苍南选线决策辅助交互试点

- **目的和输入** 在同一批线路上试做地图、指标辅助、助手解读三种体验。采用已保存的苍南 182 条案例和一次发布了 261 条筛选线路的苍南任务。冻结原型所用的线路编号、指标与水平几何，供自动结果轮换后复验。
- **浏览器回归** 复用前端走廊算法，每份结果各得 6 组。跨组备选覆盖所有非空走廊，也可只取用户勾选的组。新增塔上限 7 基、跨越上限 100 米时，预览和应用分别保留 18 条与 37 条。检查了不修改全局条件的地图聚焦、零匹配、旧预览失效、撤销和实际对比差值。线路 152 相对线路 11 多 1 基塔、三维长度增加 12.4 米、水平曲折增加 2.1 度，跨越减少 18.5 米。Chromium 在 1440 和 430 像素窗口通过验证。
- **真实模型与回放** 用内部助手已配置的模型，仅发送 7 条合成用例。初轮 6/7，有一次漏掉预期的取舍追问。追问交给软件后每例重复 3 次，模型 19/21 完全匹配，其中 2 次正确提取了跨越上限 12.5 米，但将零匹配当作普通预览。用同一批实际回复回放，由软件根据候选计数显示零匹配，21/21 通过。浏览器里的助手说明采用由指标生成的示意文案。
- **入口和产物** `outputs/validation/cangnan-assist-prototype/route-choice-prototype.html` 是当时的页面入口。相邻目录曾保存浏览器、模型和回放证据。`source/` 保存冻结输入、构建脚本 `build.mjs`、浏览器脚本 `browser.mjs`、真实模型入口 `model_trial.py` 与 `model_trial_guard.py`，以及 `replay.mjs`。模型入口在 torch311 下运行。起始软件版本 `0d965af`。
- **结论和状态** 技术原型验证了可复现的候选缩减、可撤销筛选和量化取舍展示。用户完成时间和短名单质量待真实使用验证。试点只运行了独立原型。根据试用反馈，经用户要求撤下。作废。

## 2026-11-27 苍南辅助决策首屏体验迭代

- **目的和改动** 根据首次试用反馈压缩入口。使用已冻结的苍南 182 条线路，首屏提供一次示例对比和手动选线。示例一键展示线路 11 与 152 的取舍和走向。手动路径先给走廊代表，筛选和完整列表按需展开。
- **入口与验证** 当时的页面入口为 `outputs/validation/cangnan-assist-prototype/route-choice-guided.html`。Chromium 从临时内网地址在 1280 和 390 像素宽度均验证一键可见差值、手动选择两条线路、筛选预览 18 条和撤销恢复到 182 条。记录曾保存在同目录的 `guided-browser-results.json`。基于 `4c70970`。试用者反馈仍难上手，经用户要求撤下。作废。

- **清理对象与原因** 根据试用反馈撤下辅助决策试用。清理 `outputs/validation/cangnan-assist-prototype/` 和 `outputs/validation/cangnan-decision-preview/` 内的试用页、冻结输入、脚本和试验截图，关闭本试点的临时预览端口 5189 和 5190。

## 2026-11-27 苍南选线结果首屏代表线路试用

- **目的、入口和输入** 试用现有选线结果面板的首屏。使用 `outputs/saved-4c3fffac974d4b918085b55f03f7de2e/routes.json` 的 182 条实际线路。在基于 `0231e58` 的隔离前端修改 `RoutingResults`，复用原筛选、走廊分组和地图图层。临时构建位于 `/tmp/routing-result-trial.3IpFET/frontend`，预览与浏览器入口为同级的 `serve.py` 和 `browser.mjs`。
- **结果与验证** 首屏 3 条。881 同时是新增塔最少的方案之一和三维长度最短的方案，427 跨越最短，865 来自另一个走廊。Chromium 在 1340 和 430 像素下检查首屏显示、点击高亮、对比差值、完整列表分页、原塔数滑条以及缩小范围后代表线路更新。将新增塔上限改为 6 基后，首屏所有线路均满足上限。生产构建和实景线路临时内网预览通过。浏览器证据在 `/tmp/routing-result-trial.3IpFET/browser-results.json`。独立试用，有效。

## 2026-11-27 选线慢任务剖析与 CUDA 评价批次对照

- 实验名：routing-batch-probe-20261127。
- 目的：解释同一选线任务耗时数分钟的原因，并在不调整目标、搜索机制、种群和场景的前提下，验证增大 CUDA 评价微批能否作为默认加速。
- 入口：`experiments.launch_routing_run.launch_routing_run` 的临时只读诊断脚本；前端回归 `npm run test:routing`、`npm run test:problem-snapshot` 和生产构建。
- 关键配置：场景与任务 `测试_起点120.191194,27.518098_终点120.211427,27.499590_1795773179666` 相同，seed 123、种群 1536、PILOT 完整机制、tensor 演化/评价、`cuda:0`；为控制耗时将对照缩为 4 代，仅改变 `evaluation_batch_size` 256/1536，顺序运行一次。
- 输出目录：`outputs/validation/routing-batch-probe-20261127/batch-256/`、`batch-1536/`；原慢任务摘要仍在其原输出目录。
- 主要结果：原任务实际请求并执行 `devices=["cpu"]`，24 代共评价 361,952 次、总耗时 326.666 秒；其中搜索与复核 320.665 秒，目标评价累计 155.645 秒，非评价的变异与修复 105.541 秒。评价来源为子代 222,900、精英局部搜索 122,659、全局注入 16,325、初始化 68；上下文与写出合计约 6 秒，结果走廊分组不是主要耗时。CUDA 对照中，微批 256/1536 分别耗时 45.196/42.661 秒，仅相差 5.6%；两次评价数为 72,317/69,217，严格前沿为 153/228，发布线路为 88/134。单次顺序对照不能把差异唯一归因于微批，但足以说明尚未证明结果等价，因此默认微批保持 256，不以这次小幅计时差换取不确定结果。
- 改动：前端任务状态复用现有一秒轮询显示已用时。没有修改优化目标、搜索机制、种群、代数、设备切换规则或默认设备。
- 验证：前端选线回归和通用快照回归通过，生产构建通过；Python 定向测试中张量评价分块一致性通过，`tests/test_routing_config.py` 的 4 个失败来自 Windows 默认 GBK 读取 UTF-8 JSON 的既有测试问题，与本次前端状态和设备保持改动无关。
- 边界：本条只做单场景、单 seed、缩短代数的执行对照，不宣称 CUDA 在所有线路长度上有固定倍数；CPU 规划、最终 CPU 精确复核仍保留。进一步加速应先分别剖析子代修复与 VNS，不通过减少评价、关闭机制或降低种群冒充等质量加速。
- 相关提交：见本条所在提交。
- 状态：有效。

## 2026-11-29 FM-Steer 按长度选线的软件验收

- **实验名与目的** `routing-flow-integration-20261129`。通过软件发布流程验证按长度自动选择、冻结模型推理、共用评价账本及 CPU 复核。
- **入口与关键配置** `experiments.launch_routing_run`，归档任务为 `cangnan-easy.task.json` 和 `unseen-long.task.json`。复用真实场景产品和研究部署实验端点。两组使用 RTX 4090、自动模式、默认长度门槛、种子 7101，工程验收预算为种群 96、2 代。场景与结果目录隔离，原场景数据以只读输入使用。
- **结果** 982.84 m 苍南短线选择原 PILOT，执行 2,875 次评价，复核 44 条前沿线路，快照未加载 RGB。7,276.26 m 长线选择 FM-Steer 并加载全通道冻结权重，两代选择 128 个局部窗口，211 条 FM 候选通过统一工程检查并进入总计 3,727 次的评价账本，最终 CPU 复核了 69 条前沿线路。两组均完成两代并发布线路、完整帕累托前沿及筛选方案。此次验收检查任务选择和发布链路。
- **产物与版本** `outputs/routing-flow-integration-20261129/acceptance.json` 保存摘要、模型及 RGB 输入哈希。验收基于软件提交 `dc17b34` 和本轮改动。八项专用测试包括真实冻结模型的 CPU Jobs 运行，自动模式的选择和数值门槛以及历史兼容。状态 **有效**。

## 2026-11-30 PILOT 活动塔位批处理性能与数值对照

- 实验名：routing-active-width-probe-20261130。
- 目的：评估按批次实际最大塔数裁剪张量计算宽度、批量构造变异与局部搜索提案对优化耗时的影响，并检查候选轨迹与结果是否逐位一致；不改变目标、约束、种群、代数或评价预算。
- 入口：本地一次性验证脚本 `outputs/validation/routing-equivalence-probe.py`；该诊断脚本未纳入代码提交。
- 关键配置：同一线路场景、seed 123、种群 1536、原 PILOT 完整机制；单代 CPU/CUDA 对照及 CPU 24 代对照。
- 输出：复用原慢任务产物；单代哈希和计时由本地验证脚本汇总，未生成新的正式实验产物。
- 主要结果：单代 CPU 从 48.457 秒降至约 25.5 秒，候选轨迹与结果哈希完全一致。单代 CUDA 从 45.774 秒降至 22.549 秒（约 50.7%），候选数、评价数、Pareto 索引及发布索引数量一致，但完整候选轨迹哈希和结果档案哈希不同；因此 CUDA 仅证明单代吞吐改善，未证明逐位结果不变。24 代 CPU 从 326.666 秒降至 291.635 秒（约 10.7%），评价总数及各阶段评价数一致，远未达到耗时减半目标。完整 CUDA 任务未运行。
- 结论与边界：保留本轮实现作为性能实验结果；CUDA 计算宽度变化导致的数值差异需谨慎评估，不宣称质量或最终线路完全等价。端到端 CPU 收益有限，本轮未达到用户提出的至少减半目标；不得将其描述为加速目标已完成。
- 状态：有效（实验数据有效；没有达到端到端加速目标，CUDA 完整轨迹哈希有差异）。
- 相关提交：见本条所在提交。

## 2026-11-30 选线分支合并与发布复核

- **目的与版本** 合并本地 `c248aed` 与团队 `7de67ee`，复核张量候选批量评价、局部塔位检查、FM-Steer、走廊显示和前端打包。实现与回归随本条所在合并提交发布。
- **实景入口与配置** 在 `torch311` 中对 11 月 29 日归档的苍南短线和长线任务分别执行 `experiments.validate_routing --repeat`。两者均使用 RTX 4090、自动模式、种子 7101、种群 96 和两代。结果保存在本机 `/tmp/routing-merge-acceptance.y3wXM0/short/verified.json` 与 `long/verified.json`。
- **复核结果** 982.84 m 短线走原 PILOT，评价 2,875 次，发布 27 条。7,276.26 m 长线走 FM-Steer，评价 3,955 次，发布 52 条；11 月 29 日版本在该任务发布 64 条。两组共 79 条发布线路的硬约束和四项目标均通过 CPU 独立复核；两组各自按相同种子重放，发布线路文件逐字节一致。长线验收从原始 GeoTIFF 重新对齐 RGB，并核对输入和快照哈希。
- **软件回归** 全仓 pytest 1,320 项通过，8 项因缺少独立 PostgreSQL、苍南历史夹具或 R3 诊断输入跳过。选线与工作区快照前端回归通过。Chromium 验证了宽窄屏结果和案例、真实 WebGL 对比色及历史图层更新。补充回归覆盖走廊聚焦时更新密度宽带、拒绝未知 FM 参数及原始影像变化。更新锁测试复现了服务刚启动时的误报，调整子进程关闭锁与重定向输出的先后顺序后通过。
- **构建和依赖** 普通及 CUDA Compose 配置解析通过。前端镜像现带共享默认配置，Node 22 生产构建及 nginx 镜像构建通过。地图依赖固定为 5.24.1，维护者将其列为 GHSA-jrc7-96c5-q579 的 5.x 修复版；npm 公告库仍按 `<=6.4.0` 报一项严重告警。已核对实际安装包的修复实现并验证地图交互。[MapLibre 维护者公告](https://github.com/maplibre/maplibre-gl-js/security/advisories/GHSA-jrc7-96c5-q579)
- **状态** 有效。

## 2026-11-30 选线与选址性能复核

基线为 `c194c3d`。本次用进程内的对照实现测量五处开销，正式代码保持基线版本。Python 使用 `torch311`、单 CPU 线程，前端使用 Node 22。下表为各方案重复实测的中位数，每行只覆盖标明的阶段。

| 阶段与入口 | 同一输入下的对照 | 结果核对 |
| --- | --- | --- |
| 同一长线场景再次保存快照，`snapshot_routing_scene` | 对 9,874 × 9,874 栅格逐波段重投影需 19.95 秒。校验源文件 SHA-256、坐标参考系、仿射变换和尺寸后，复制上次对齐的 RGB，需 2.03 秒。每种方法 3 次 | 保留独立副本，全部快照元数据及文件哈希一致。另测一次处理三个波段的写法，中位数 19.79 秒，三次均有 16,739,442 个通道值改变，排除该方案 |
| 长线首次构建道路控制范围，`problem_from_snapshot` | 每次清空进程内栅格缓存。仅将两种道路退距掩膜的欧氏距离变换改为 512 格分块，向四周多取向上取整的退距。完整上下文构建由 21.32 秒降至 13.14 秒，各 2 次 | 7 个缓存字段逐一核对，所有数组的 SHA-256 和空值状态一致。另核对空掩膜、分块边界和非整数退距 |
| 短线 CPU 搜索与复核，`routing_search` | 种子 7101、种群 1536、4 代。只在整批均不沿相应栅格边界时跳过相邻格查询，12.12 秒降至 11.12 秒，各 4 次 | 每次 95,086 次评价、47,279 条归档候选、117 条前沿、56 条发布线路。候选塔位、目标、违规、评价索引以及前沿和发布索引的合并哈希一致 |
| 前端走廊分组，`groupRoutingCorridors` | 先用相同采样位置附近的线段确定距离上界，随后用投影残差排除无须求欧氏距离的线段。11、44、182 条线路分别从 4.63、122.02、514.66 毫秒降至 1.49、41.05、214.41 毫秒，各 9 次 | 完整分组对象逐项相同，另覆盖空输入、单条线路和反向排列。计时只含分组函数 |
| 选址地形软方差，`SiteModel.evaluate_objectives` | 在固定 DEM 上将全图有限值检查移到批次循环外，每批仍检查采样网格和权重。实景 4,096 × 4,096 裁片上，每批 64 / 256 个站址分别由 89.25 / 139.95 毫秒降至 17.83 / 72.19 毫秒，各 9 次。首次校验另需 69.68 毫秒 | 默认站址尺寸；同批目标值及对位置、角度的梯度逐位一致。在 1,800 × 1,800 完整实景上，每批 64 个站址为 24.48 / 15.89 毫秒 |

- 输入与产物：使用 `routing-flow-integration-20261129` 的苍南短线与长线任务，以及本地保存的 182 条线路。一次性入口 `imagery.py`、`setbacks.py`、`crossings.py`、`corridors.cjs`、`site_dem.py` 及逐次计时保存在本机临时目录 `/tmp/routing-speed-audit.8cI6wq/`。
- 适用范围：影像缓存只改善命中，落地时需将源数据及其附属文件、重采样配置和实现版本纳入失效条件，并原子发布缓存。DEM 单次校验要求评价期间有独占的只读输入或等效的版本校验。各项独立测量，本次未做组合优化或 CUDA 性能对照。
- 回归与状态：选线、道路退距和选址的 6 个 pytest 文件在 CUDA 可用环境中 53 项通过，前端 `npm run test:routing` 通过。相关提交为本条所在提交。状态为有效。

## 2026-11-30 选线与选址加速实施及等价性验收

- **基线与入口** 对照提交 `e12f88f` 与本条所在实现。使用 `experiments.launch_routing_run`、`GuidedSearch.search`、`SiteModel.evaluate_objectives` 和前端 `groupRoutingCorridors`。脚本、各轮计时、候选哈希及完整实景产物保存在本机临时目录 `/tmp/routing-lossless.Zt3qfrly/`。
- **长线首次与重复运行** 同一 RTX 4090 依次运行旧版和新版，各跑冷、热两次，种子 7101、种群 96、两代。7,276 m 长线首次总耗时 48.47 → 43.06 秒。首次发布 RGB 缓存使快照由 19.26 增至 20.90 秒，道路上下文构建由 20.64 降至 13.34 秒。重复任务总耗时 27.41 → 10.35 秒，其中快照由 19.19 降至 2.20 秒。七个基础栅格字段与快照输入逐一核对，RGB 另从源影像独立重投影验算。983 m 短线不使用此影像缓存，三次 GPU 热运行中位数 3.79 → 3.89 秒，未测得提速。
- **CPU 搜索** 苍南短线、种子 7101、种群 1536。独立单线程进程分别运行旧版和新版，四代搜索与复核 12.23 → 11.23 秒，24 代 94.30 → 90.10 秒。24 代两版均评价 244,153 次，归档 172,659 条候选，严格前沿 125 条，发布 46 条。
- **选线等价性** GPU 短线、GPU 长线及其重放、CPU 四代和 24 代的候选坐标、目标、违规、分阶段评价数、评价索引、前沿及发布索引一致。发布线路、完整前沿、两份 CSV、A5 分组、推荐、筛选清单和数据元信息逐字节一致。独立 CPU 重新计算长线 52 条、短线 27 条、CPU 四代 56 条和 24 代 46 条发布记录，四项目标逐位一致，各项硬违规一致且全部可行。
- **选址** DEM 每次校验当前张量的两个极值，覆盖与 NumPy 共享内存后发生的原地更改。实景 4096 × 4096 裁片、每批 64 个站址、9 次中位数，CPU 地形软方差 72.25 → 26.26 毫秒，CUDA 1.78 → 1.44 毫秒；两种设备在两种地图尺寸、两种批量上的目标及 pose 梯度均分别与各自基线逐位一致。两个种子在 CPU 与 CUDA 上各跑完整八代引导搜索，四组各 48 条解的完整记录哈希匹配。
- **前端** 对 11、44、182 条真实线路各交替测 9 次。分组中位数分别为 4.63 → 1.58、122.24 → 43.39、516.99 → 220.70 毫秒。成员、代表、最大距离及顺序随完整分组对象逐项比较一致。
- **回归与边界** 全仓 pytest 1,324 项通过，8 项因依赖独立 PostgreSQL、苍南历史夹具或 R3 诊断输入跳过。前端选线测试和生产构建通过。以上耗时对应本机任务和缓存状态。状态为有效。

## 2026-11-30 FM-Steer 大图显存、影像复用与代数验收

- **目的与入口** `routing-flow-large-20261130`。按相同搜索配置核对整图和分块结果，分别测量影像快照和代数预算。入口为 `experiments.launch_routing_run.snapshot_routing_scene`、`problem_from_snapshot` 及 `algorithms.routing.search.routing_search`。两张图分别用同一张 RTX 4090 做本图内对照，Conda `torch311`，种群 1,536，使用冻结 TETCI v3 权重及当前自动长度策略。大图任务由 Jobs 配置 `e351074e-b17a-452c-95c3-c6124005b354` 复制，改用单 CUDA 设备。
- **同代数一致性** 9,874 × 9,874 栅格，端点直线距离 7,276.26 m，种子 7101，8 代。整图得到 31.76 s、显存峰值 6.555 GiB、110,472 次评价、76,810 个可行候选及 768 个不同的前沿目标向量。强制分块用时 42.27 s，显存峰值 2.293 GiB，下降 65%。各代评价数、各阶段评价数、FM 候选统计、最终前沿目标矩阵和塔位字节哈希一致。CUDA 合成测试还核对了内区、分块接缝、边缘越界、贴片和物理引导梯度。预算足够时自动使用用时更短的整图路径。
- **大图可运行性和影像** 18,000 × 18,000 栅格，端点直线距离 15,827.89 m，最大档距 200 m，种子 123。原 FM 整图预检单独需 16.90 GiB。默认 12 GiB 预算下自动使用分块，全部运行代均执行 FM，最终前沿通过原 CPU 精确复核。冷快照 68.39 s，复用后 6.19 s。原版单独重投影、冷缓存和复用的 RGB 输入 SHA-256 一致。
- **预算取舍** 真实任务的快跑与精修分别完成 8 和 24 代。快跑 213.50 s、显存峰值 5.293 GiB、78,399 次评价、50,588 个可行候选及 473 个不同的前沿目标向量，精修 508.35 s、显存峰值 5.336 GiB、217,194 次评价、152,198 个可行候选及 705 个不同的前沿目标向量。按新增塔数、DEM 三维长度、转角总和、等权跨越长度顺序，各目标独立最小值分别为快跑 79 基、16,887.84 m、0.4962 rad、87.92 m，精修 79 基、16,873.14 m、0.2916 rad、70.29 m。使用 24 代前沿的范围归一化，8 代的 IGD+ 为 0.07122，覆盖率 0.0%。搜索耗时包含 CPU 复核，场景上下文和影像快照另计。前 8 代评价数一致。快跑作为显式初筛入口，精修使用原默认完整代数。
- **产物、版本与状态** 基于软件提交 `c248aed` 与本次改动。`outputs/routing-flow-large-20261130/summary.json` 保存输入哈希、每代评价数、耗时、峰值显存和前沿哈希，同目录保存原任务与两档前沿。选线回归 110 项通过，2 项历史诊断用例按既有条件跳过，前端选线测试及生产构建通过。状态 **有效**。

## 2026-12-01 大图 GPU 选线合并验收

- **目的与版本** 将大图分支 `7754fc7` 合入主线 `3b64ee0`，检查同预算下分块对搜索结果的影响，复核快照、预设和实际发布的线路。
- **入口与产物** 真实任务使用 `python -m experiments.validate_routing`。本地输出目录 `outputs/validation/large-fm-release-20261201/` 保存两档任务的配置、快照、线路和独立复核摘要，以及 `compare.py`、`paired-results.json` 和 `pytest.xml`。
- **影像完整性** 替换正在对齐的参考 GeoTIFF，复现了旧实现继续发布快照的问题。合并后的实现重新检查源数据及附属文件，发现变化后终止该次任务。缓存字节发生变化而文件大小、inode 和修改时间均保留时，实测从源数据重建了正确的独立快照。
- **同预算对照** 在 9,874 × 9,874 的 1 m 栅格上固定同一份输入、RTX 4090、种子 7101、种群 1,536 和 8 代，分别运行整图与分块。两次均执行 114,099 次评价，保存 84,146 条候选、862 个 Pareto 索引。逐候选塔位、四目标和可行性标志、评价索引、前沿和发布索引哈希相同，各阶段评价计数相同。
- **软件回归** `torch311`、双 RTX 4090 和隔离 PostgreSQL 下全仓 1,331 项通过，4 项因缺少苍南历史场景或本地 R3 诊断材料跳过。分割流水线的独立测试入口另通过 33 项。七组前端回归、生产构建、三组 Chromium 页面回归、基于实际插件表单的两档预设点击验证，以及基础、CUDA 和分割 Docker Compose 配置解析均通过。
- **最大场景** 18,000 × 18,000，端点直线距离 15.83 km，单张 RTX 4090、12 GiB 预算、种子 123、种群 1,536。两档输入哈希相同，都自动使用分块。8 代首次对齐用时 277.92 s，其中快照 71.12 s，搜索及内置复核 149.13 s，Pareto 前沿 510 条。24 代复用影像缓存用时 472.41 s，其中快照 8.37 s，搜索及内置复核 380.03 s，Pareto 前沿 1,012 条。上述耗时含结果写出。另行 CPU 复核的发布线路分别为 208 和 306 条，硬约束违规均为零，发布目标值和独立重建的影像哈希均通过核对。状态 **有效**。

## 2026-12-01 新建选线任务默认使用首张 GPU

- 目的与版本：在 `9424553` 基础上调整新任务的执行设备，复核前端表单、插件、CLI 和历史任务使用的设备。
- 入口与配置：`experiments.validate_routing` 读取苍南 1,800 × 1,800 场景的既有接入点及工程约束，任务 JSON 完全省略 `algorithm`。RTX 4090 上使用项目默认的 PILOT 张量演化与张量评价、1,536 个体、24 代以及关闭的 FM-Steer。输出目录为 `outputs/validation/routing-default-gpu-20261201/`。
- 结果：解析后的完整算法配置与网页使用的插件默认配置一致。实跑记录的演化与几何设备均为 `cuda:0`，完成 24 代，用时 50.01 s。独立 CPU 复核 52 条发布线路，硬约束违规为零。回读先前运行两小时的 18,000 × 18,000 场景任务，保留显式 CPU 和原有代数。省略设备的 NumPy + reference/compiled_cpu 配置也按 CPU 解析。
- 回归：全仓 1,329 项通过，8 项因未提供历史资料或独立 PostgreSQL 而跳过。另在隐藏 GPU 时运行选线与 PILOT 测试，362 项通过，66 项跳过。前端选线回归和生产构建通过。状态 **有效**。

## 2026-12-01 默认 GPU 配置的 15.83 km 选线耗时与方案对比

- 目的与版本：用提交 `e60837d` 的新任务默认值测量长线路从启动到结果可查看的用时，比较快跑与精修的方案。入口为 `experiments.validate_routing`，本地产物在 `outputs/validation/routing-long-default-gpu-20261201/`，包括两档配置、快照、线路、独立复核摘要和 `comparison.json`。
- 配置：同一张 RTX 4090 顺序执行两个独立任务。原场景为 18,000 × 18,000 的 1 m 栅格，端点直线距离 15,827.89 m，最大档距 200 m，种子 123，种群 1,536。24 代任务完全省略算法参数，8 代只覆盖代数。两档均使用张量 PILOT，FM-Steer 关闭，输入哈希一致。
- 实测：8 代从快照到线路写出用时 187.20 s，其中搜索和内置复核 136.65 s；24 代用时 384.25 s，其中搜索和内置复核 324.24 s。两档分别产生 220 和 477 条 Pareto 线路，界面筛选方案分别有 59 和 124 条。另外独立 CPU 复核的 109 和 192 条发布线路均通过，硬约束违规为零。
- 方案质量：按新增塔数优先、同塔数时优先三维线长，在已发布线路中，8 代的 `route-064159` 为 80 基、16,950.28 m，24 代的 `route-170175` 为 80 基、16,933.47 m。仅用直线距离与最大档距得到的塔数下限为 79 基。若单独比较完整前沿的最小跨越长度，分别为 89.86 和 56.50 m，取自各档最有利于该目标的线路。两次计时均包含快照、上下文及结果写出。记录针对这一场景和种子。状态 **有效**。

## 2026-12-02 逐塔转角作硬约束的三目标选线

- 目的与版本：以 `6155d67` 的四目标搜索为对照，从第一代起按新增塔数、DEM 三维长度和等权跨越长度重新选线。逐塔转角上限继续判定硬可行性。实现和本条记录随同一提交保存。
- 入口与产物：`outputs/validation/routing-three-objective-20261202/run.py` 调用正式 `routing_search` 和 `write_routing_outputs`，`audit.py` 单独复核，`plot.py` 生成 `工程前沿与走向.png`。每个场景的 `inputs.json` 记录任务、冻结快照和输入 SHA-256，`front.csv` 给出完整前沿，`audit.json` 给出极值、转角、坡度和代表线路。7.90 km 的四目标对照读取已完成的同种子 GPU 基线，15.83 km 的四目标对照用相同设备重新运行。
- 配置：种子 123、种群 1,536、24 代、塔基半径 10 m、最大允许转角 90°，两种模型共用每个场景的输入。15.83 km 场景使用完整 18,000 × 18,000 栅格、200 m 档距、CPU 张量；7.90 km 场景使用完整 9,874 × 9,874 栅格、500 m 档距、RTX 4090 张量。长图两张共享 GPU 各被其他任务占用约 19.4 GiB，完整 GPU 搜索未跑通。长图新旧 CPU 对照均复用评价器缓存的距离场，逐点取最小值，不另外拷贝整图。
- 完整前沿与展示：长图从 411 条减至 44 条，界面筛选从 120 条减至 28 条；另一场景从 972 条减至 366 条，界面筛选从 528 条减至 206 条。实跑的新模型从构建冻结场景上下文到写出及保存验收账本分别为 498.2 s 和 154.0 s，不含输入哈希校验。
- 同一候选池对照：仅对旧搜索账本重新按三目标取前沿，两场景分别为 52 和 256 条。新搜索支配长图旧前沿的全部 52 条；另一场景新搜索支配旧前沿中的 112 条，同时有 98 条新前沿线路被旧候选支配。各自前沿内的非支配性只针对各自搜索过的候选。入口为同目录 `compare.py`，结果为 `paired_fronts.json`。
- 工程取舍：两场景最少塔数分别保持 80 和 18。长图最短线路从 16,902.53 m 降到 16,781.33 m，最小跨越从 57.99 m 降到 57.90 m；另一场景最短线路从 8,073.64 m 降到 8,066.33 m，最小跨越从 870.87 m 增至 885.54 m。每项极值可以来自不同线路。长图逐线路最大转角的中位数从 11.08° 增至 29.76°，另一场景从 30.29° 增至 34.56°。
- 独立复核：逐点支配比较分别检查 74,933 和 287,185 条可行候选，与正式归档的线路编号完全一致。全部 410 条新前沿线路通过 CPU 几何、三目标、坡度、逐塔转角和最大角塔号复核。长图和另一场景中各线路最陡塔位的控制圆最大 DEM 坡度分别为 48.64°–58.26° 和 33.30°–52.62°。本次验收支持工程取舍和模型可行性，未进行塔基整平或现场施工校核。
- 回归：选线、PILOT、既有线路与筛选案例专项 451 项通过，2 项跳过。前端选线测试和生产构建通过。最终全仓 GPU 回归 1,326 项通过、8 项跳过、6 项站址引导搜索测试因可用显存不足而失败。此前同一限制影响过 10 项站址测试，在旧版上复现了这 10 项的相同错误。状态 **有效**。

## 2026-12-02 决策地图三目标选线上线验收

- 软件版本 `432e147`。在原有苍南任务结束后重启本机 API 和内置 worker，验证决策地图上的新任务能按三目标完成搜索、归档和方案对比。更新前已保存的苍南选线记录能从实验目录接口重新打开。
- 入口为决策地图的 `POST /api/v1/jobs`，插件为 `routing.nsga2`。沿用上项实验 7.90 km 场景的起终点和工程约束，最大档距 500 m、塔基半径 10 m、最大转角 90°。算法使用软件默认配置，种群 1,536、24 代、种子 123，使用一张 RTX 4090。
- 产物目录为 `outputs/三目标选线验收-7.90km-20261202-171240/`。从任务创建到成功用时 96.14 秒。完整前沿有 366 条线路，筛选后有 206 条。逐条核对三项目标、可行标记、前沿内的非支配性和最大角塔号，最大转角为 81.43°。用前端的历史结果读取、筛选和对比模块重新打开产物，数量和三个对比指标均一致。状态 **有效**。

## 2026-12-02 决策地图首次展示前的全塔地形微调

- 目的为评估在同一批工程代表线路上逐塔寻找平坦位置的收益和代价。实现随本条提交，搜索源版本为 `432e147`。入口为 `outputs/validation/tower-ground-20261202/replay.py` 与 `verify.py`，产物在同一目录。使用 7.90 km 线上任务的冻结输入、完整三目标前沿与既有 206 个筛选编号，塔基半径 10 m，最大档距 500 m，最大转角 90°。本次候选位移 2/5/10 m、八方向，最多两轮。
- 逐条配对，不重新挑选代表。4,352 个塔位记录中 3,905 个严格改善了至少一个地形指标，全部塔位的坡度和高差均未恶化。205/206 条线路的最陡塔基坡度下降，各线路最陡塔基坡度的中位数从 40.95° 降至 40.61°，超过 40° 的线路从 116 条降至 105 条。全线塔基平均高差的配对降幅中位数为 0.520 m。线长变化的最小值、中位数和最大值为 −16.13、+2.92、+21.84 m，跨越长度为 −14.33、+101.80、+201.79 m。
- 同机从已有筛选清单开始的微调用时 8.00 秒，含移动后的整线复核；不含场景载入、主搜索或最终文件写出。从落盘坐标独立复算全部原线和微调线的工程三目标、硬约束、每塔控制圆坡度和高差，并核对位移上限、编号和端点。原始 DEM 间距约 30.8 m，结论为栅格估算。状态 **有效**。
- 实际地图验收使用提交 `36e877d`。默认 GPU 从提交到任务完成 177.61 秒，首次展示前的地形微调与复核 12.71 秒。主搜索及其复核本次 141.05 秒，上次同配置为 77.97 秒。新自动任务为 `outputs/全塔微调线上验收-20261202-205200/`，已通过地图另存「全塔微调对比（7.90 公里）」。从 API 重新打开并逐点核对筛选档、帕累托档、导入案例和 CSV/JSON 导出的坐标；重新从该任务快照复核全部 206 条。方案 51 的第 16 基塔，最大坡度由 52.62° 降至 43.63°，高差由 21.09 m 降至 20.03 m。产物 `live-verification.json` 与复算入口和筛选编号同目录。

## 2026-12-03 全部新增塔位逐圈寻找平坦地形

- 目的为检验扩大可移动半径能否减少含陡坡塔基的线路，并量化对线路三维长度、跨越长度和耗时的影响。使用 7.90 km 案例的冻结输入和原有 206 个筛选编号，共 4,352 条塔位记录。塔基半径 10 m，最大档距 500 m，最大转角 90°。原始 DEM 的采样间距约 30.8 m，坡度和高差按重采样地形估算。
- 入口为 `outputs/validation/tower-ground-20261203/replay.py` 和 `verify.py`。分别保留 10 m、50 m 和 100 m 三档结果。近圈尝试八个方向，外圈每个半径尝试 24 个方向，每阶段最多两轮，位移均相对原塔位。每档分别运行逐点参考计算和最终分块计算，三个档位的完整线路 JSON 均逐字节一致。下一档继续使用上一档的可行线路。
- 10、50、100 m 三档的线路最陡塔基坡度中位数依次为 40.61°、31.76°、25.81°。含超过 40° 塔基的线路依次为 105、6、0 条。超过 30° 的塔位从 655 个减到 180 个、33 个。100 m 档有 173 条线路所有塔基均不超过 30°，其中 75 条均不超过 25°。线路 4 的最陡塔基为 20.20°，是本批最低；206 条线路中记录的最高塔基坡度为 33.73°。
- 相比 10 m 档，100 m 档另有 3,567 个塔位的最大坡度或高差严格改善，其余塔位两项均持平。每条线路的塔基平均高差降幅中位数为 2.64 m；三维线长增量的中位数为 138.38 m，范围 −19.85 至 +526.26 m；等权跨越长度增量的中位数为 204.52 m，范围 −138.45 至 +712.01 m。线路 51 的第 16 基塔从原位移动 100 m，10 m 档到 100 m 档的坡度从 43.63° 降至 6.53°，高差从 20.03 m 降至 2.14 m。
- `final/` 保存三档正式复算。仅计精修和整线复核，分块计算用时 2.98 / 3.90 / 6.38 秒，100 m 档的逐点参考计算用时 49.14 秒。独立 CPU 复核了全部 206 条原线与精修线的工程约束、目标、逐塔坡度与高差、端点及最大位移。实现与本记录随同一提交保存。
- 使用同一输入哈希和任务配置，通过 `experiments.launch_routing_run` 从快照重跑 24 代，单张 RTX 4090，结果在 `full-current/全塔扩圈100米验收-20261203/`。完整结果写出耗时 124.53 秒，其中地形精修及整线复核 6.69 秒。原前沿 366 条，筛选并精修 206 条；全部线路记录与冻结重放逐项一致。`full-run/` 是修改代码期间启动的中间进程，在计算期混用了两版地形窗口接口，原塔位高差缺失，逐点对比拦截了该次结果，此次中间运行作废。
- `save_case.py` 调用正式另存逻辑按当前场景重评，案例为「全塔扩圈 100 米（7.90 公里）」、编号 `saved-a29c1353efa347bc9c37180d6ed212e7`。在本机服务空闲时更新 API 与内置 worker，`check-map.mjs` 通过局域网网页与前端实际导入模块核对全部线路坐标、塔号及逐塔坡度。选线、PILOT 和筛选案例专项 452 项通过、2 项跳过；前端选线回归和生产构建通过。状态 **有效**。

## 2026-12-03 塔基建筑期望退距作为可选 Pareto 目标

- 目的为检验封顶的最小塔基外缘净距是否能减少识别建筑附近的塔位，核实搜索、精修、筛选、保存、重开与前端导出使用同一目标。入口为 `outputs/validation/building-clearance-20261203/run.py`，同目录的 `audit.py`、`verify_fronts.py`、`verify_replay.py`、`compare.py`、`report.py`、`verify-web.mjs` 分别负责独立逐格复算、前沿和分组、精修重放、配对比较、汇总与网页验收。详细数字和原标注叠图见该目录的 `验收摘要.md` 和 `inspected-towers.png`。软件和本记录随同一提交保存，实验基线版本为 `0b3ee12`。
- 输入沿用 7.90 km 的全塔扩圈任务和 15.83 km 的长线任务，定点、图层、土地利用、DEM 和搜索预算在每个场景内固定，每份输入文件的 SHA-256 随任务保存，长图另外包含永久基本农田掩膜和导入记录。两组均用 PILOT 张量搜索、种群 1,536、24 代；7.90 km 档距上限 500 m，15.83 km 为 200 m。三档比较关闭、50 m 和 100 m 的期望退距。主场景种子 123–127，正式端到端计时使用种子 123，每档单独预热并轮换三次运行顺序。从快照开始计时，一直计到全部筛选代表的塔基地形精修、复核和写出完成。
- 7.90 km 同种子配对，50 m 档五次均改善了展示线路最小净距的中位数。五个配对改善量中位数为 9.18 m。按各次运行的中位数汇总，关闭与 50 m 档的最小净距为 1.21 / 10.12 m，达到 50 m 的塔位比例为 47.4% / 71.4%，最优线路的最小净距为 10.86 / 34.05 m，全部前沿为 272 / 1,151 条，筛选展示为 159 / 733 条。三维长度为 8,564.7 / 8,706.4 m，跨越长度为 1,710.8 / 1,487.4 m，塔数为 20 / 21，最陡塔基为 25.81° / 27.13°。种子 124 和 127 各出现一条全塔达到 50 m 的筛选线路。100 m 档五个种子的最小净距中位数同样均有改善，配对改善量中位数为 9.18 m。
- 7.90 km 单张共享 RTX 4090，关闭、50 m 和 100 m 三档的端到端计时中位数为 145.00、192.28、173.35 秒。50 m 档增加 32.6%，超过默认启用门槛 20%。筛选、精修、结果展示阶段中位数从 8.1 s 增至 55.6 s，其中精修从 6.3 s 增至 32.7 s。GPU 负载有波动，三个档次均保留三次原始时间。默认配置保持关闭，用户可填入正数启用。独立对比同批 256 条线路的封顶距离查询，50 m 档 GPU 由 0.323 降至 0.196 ms，100 m 档由 0.762 降至 0.401 ms，输出逐值一致；这是查询内核的局部计时。
- 15.83 km 的三档质量采用同种子 CPU 张量复算。展示线路最小净距的中位数依次为 55.06、51.52、62.20 m，全塔达到 50 m 的比例为 57.1%、55.1%、59.2%，对应最好线路的最小净距为 96.40、101.65、123.42 m。各档分别有 28、69、152 条展示线路。长图基线本身已有过半线路全部达到 50 m。CPU 计时分三组，各绑定四个独立物理核并轮换配置；关闭、50 m、100 m 的三次端到端计时中位数依次为 426.11、486.45、598.25 秒。两张共享 RTX 4090 上均实测到显存限制；三目标基线在进入评价或生成候选时已因显存不足终止，未取得完整长图 GPU 三档计时。
- 原案例 51 号第 8 基塔和 256 号第 5 基塔的外缘距已识别建筑仅 0.10 m 和 0.24 m。新的 50 m 完整筛选案例为「建筑期望退距 50 米（7.90 公里）」，编号 `saved-66e0e0a0abb04887bfc1233f072f9e67`，含种子 123 的 947 条可行代表。另存「全塔达到 50 米退距（7.90 公里）」，编号 `saved-d6d6c0cd81dd401d93ffd5ec5299417c`，只含种子 127 达标的 4 号线路。独立复算该线路 24 基塔，最近为第 22 基的 62.51 m，线长 10,435.60 m，跨越 1,510.35 m，最陡塔基 28.44°。局域网网页实测重开两份新案例和 206 条线路的历史三目标案例，对比维度、坐标和 CSV 列通过核对。指标只反映已标注的建筑轮廓。
- 独立复核已完成任务的可行性、原始非支配关系、分组阈值，以及逐基精修前后的封顶净距。以独立几何实现对照稀疏、稠密和边界样本，共 40,960 次查询，最大绝对误差 0 m。最终代码重放种子 123 的 947 条精修代表，坐标、逐塔距离、工程指标与可行性全部一致。最终选线、PILOT 与案例筛选专项 468 项通过、2 项跳过。前端选线回归与生产构建通过。全库运行 1,354 项通过、8 项跳过，4 项选址测试受共享 GPU 预留显存限制；空闲显存足够时独立执行覆盖这些用例的 10 项选址 GPU 测试，全部通过。状态 **有效**。

## 2026-12-03 7.90 公里建筑退距线路实看案例

- 为直观比较相同接入点间的绕行代价，通过正式 Jobs API 重新提交 50 m 建筑期望退距任务。使用已验收的种子 124、单张 RTX 4090、种群 1,536、24 代、塔基半径 10 m、最大档距 500 m。输入、任务回执、独立复算和影像叠图在 `outputs/validation/building-clearance-demo-20261203-1146/`。入口为该目录的 `submit.json`（提交到 `POST /api/v1/jobs`）、`show.py` 与 `check-web.mjs`，算法提交为 `279ca25`。
- 从提交到成功用时 153.41 秒，原始前沿 1,215 条，精修筛选代表 809 条，其中 1 条全塔达到 50 m。分别在所有代表、每塔净距至少 25 m、每塔净距至少 50 m 的代表里取三维线长最短者。1、15、23 号线路的塔数为 21、21、29，三维线长为 8,045.89、8,209.53、10,194.04 m，逐格复算最小建筑外缘净距为 1.49、25.21、53.60 m，全部新增塔均通过工程评价。该净距使用场景已识别的建筑像元。
- 网页案例「建筑退距实看（7.90 公里，三条线路对照）」编号为 `saved-f346314f33d0426592edf6f9cb8f994a`。通过实际网页导入模块核对编号、塔数、线长和是否全塔达标。影像叠图 `线路与最近塔位.png` 展示三条走向及其中两条线路的最近塔位。状态 **有效**。
- 网页完整案例「建筑退距 50 米（7.90 公里，完整选线结果）」编号为 `saved-3e88e70271af4aac9f1855fc3297c49b`。复制原任务的展示产物并逐文件核对哈希，保留原始前沿和精修筛选清单。在场景「27.966778, 120.550691」通过实际浏览器「选线 → 文件 → 导入案例」打开。首次展示为 6 组走廊、6 条代表线，各组有 137、6、173、283、196、14 条筛选线路；切换至帕累托解后地图图层加载 1,215 条。回到筛选方案，把建筑退距缺口上限设为 0 m 后，走廊 2 只保留 23 号一条。三份界面截图及读取结果见同一验收目录的 `决策者视图/`。

## 2026-12-03 7.90 公里三目标选线的建筑净距二次筛选

- 目的为检验只用新增塔数、三维线长、跨越长度搜索，再按每基塔到建筑的距离筛选，最终能展示多少种方案。使用相同场景快照、接入点、种子 124、种群 1,536、24 代和单张 RTX 4090。复现版本为 `852d444`。入口和结果位于 `outputs/validation/secondary-clearance-20261203/`。依次运行 `search.py cuda:1`、`screen.py`、`publish.py`；后两步增加 `--guarded` 可复现挪塔守住净距的对照组。实际网页核对入口为 `browser.cjs`。
- 搜索用时 84.45 秒，评价 453,070 次，得到 304,344 条几何不同的可行线路。原三目标前沿的 317 条均与基准的编号、塔坐标及目标值一致。净距以半径 10 m 的塔基外缘到建筑类别像元边缘计算，逐线取新增塔中的最小值。一次建索引用时 0.25 秒，对 6,541,316 个塔位出现位置查距用时 2.52 秒。5、10、25、50 m 门槛在全体可行线路中分别保留 46,954、6,584、2、0 条。在原来已精修的 204 条展示结果上直接筛，仅相应保留 6、0、0、0 条。
- 先在门槛以内的合格线路中提取三目标前沿，再执行软件的曲折系数筛选和走向去重。下表里的“最终展示”在已精修且逐塔复核达标的代表中重新计算三目标前沿，再做走向去重。两组共用同一次搜索及同一批精修起点。保护净距的对照组只允许接受达标的挪塔动作，达到门槛后继续远离建筑不计分。

| 最小净距 | 筛后原始前沿 | 精修起点 | 常规精修后达标 / 最终展示 | 保护净距精修后达标 / 最终前沿 / 最终展示 |
| --- | ---: | ---: | ---: | ---: |
| 5 m | 138 | 93 | 9 / 7 | 93 / 29 / 29 |
| 10 m | 72 | 53 | 0 / 0 | 53 / 26 / 24 |
| 25 m | 2 | 2 | 0 / 0 | 2 / 1 / 1 |
| 50 m | 0 | 0 | 0 / 0 | 0 / 0 / 0 |

- 独立逐格距离算法核对了随机抽取的 3,000 处塔位、各门槛原始前沿的最小净距和每条精修候选的塔位。另从落盘案例读回每条最终前沿的几何，重新评价工程可行性、三个目标、最近塔号和最小净距，逐对检查支配关系。距离只覆盖快照里已经标为建筑的像元。原始可行线路的最高整线最小净距为 27.04 m，该数值是本次搜索的观测值。
- 网页场景为「27.966778, 120.550691」。常规精修「建筑净距筛选 5 米（7.90 公里，三目标）」编号为 `saved-849cf4d4edbb44b2a2330cb2659f0110`。「挪塔保留净距」的 5、10、25 米案例编号分别为 `saved-17bc533c6df14249a98d0171aba0644d`、`saved-d1e21b0e9a36487fbcc17cb42794e59f`、`saved-01ec5566a9aa48fb828a6e4952387a80`。各案例按精修后的三维线长升序编号，编号仅在本案例内有效。10 m 案例默认展示 6 组走廊；1 号线最短，新增 20 基，三维线长 8,297.74 m，跨越 2,272.19 m；10 号线新增 18 基，三维线长 8,692.05 m，跨越 1,744.56 m。25 m 案例只剩 1 条，新增 23 基，线长 9,223.32 m，最近塔基净距 25.31 m。界面截图、逐线路指标 CSV 和筛选计数均在本次输出目录。状态 **有效**。

## 2026-12-02 几何约束下的编译 RRT

- **目的** 确认禁塔、禁跨和既有线路把全局 RRT 整段退出编译后的耗时，并在逐步语义与 Python RRT 一致的前提下把精确几何检查收回编译主循环。
- **入口** `diagnostics/ROUTING_ZONE_SLOWDOWN/run_cases.py`、`diagnostics/ROUTING_ZONE_SLOWDOWN/run_large.py`。苍南任务沿用已保存走廊和走廊旁替代几何，不是当时未落盘的手绘多边形。
- **关键配置** 苍南 1,800 × 1,800，种群 1,536，24 代，种子 123，CPU 16 线程。10 km 图为 10,000 × 10,000，端点直线距离 12,915 m，4 代，其余相同。
- **苍南墙钟** 无约束 87.3 s，仅禁塔 90.4 s，仅禁跨 97.9 s，仅既有线 121.2 s，三项同时 98.8 s。对应全局搜索 26.5 / 30.3 / 27.5 / 31.0 / 34.9 s。修复前同口径为 81.9 / 221.8 / 258.3 / 261.5 / 289.7 s，全局搜索 25 / 160 / 188 / 170 / 222 s。
- **搜索是否被改写** 五组评价次数与修复前逐一相同：177,363、177,363、211,047、140,834、132,362。无约束与仅禁塔的四目标最小值相同。全局 RRT 仍为 2,160 次调用；禁跨精确档距检查 330 次、0.020 s，既有线精确塔基检查 17,855 次、0.48 s，远离走廊的禁塔区精确检查为 0。
- **长线** 无约束 4 代 238.9 s，其中全局搜索 35.7 s、编译内核 9.9 s、3,276,000 次 RRT 迭代，没有成功树，归档中没有可行线路。加上三项替代约束后，初始化停在参考线搜索，约 15 分钟仍未进入第 1 代，该次运行被中止。A* 在存在禁塔区、既有线路或非走廊禁跨时仍走 Python，本次没有改 A*。
- **回归** `tests/test_routing_compiled_rrt.py`、`tests/test_pilot_components.py`、`tests/test_init_corridor.py`、`tests/test_pilot_rrt.py`、`tests/test_pilot_initialization.py` 共 88 项通过。状态 **有效**。

## 2026-12-03 禁跨接触的精确判断

- **目的** 张量评价把禁跨栅格长度大于 0 当作精确复核条件，会漏掉边界相切、顶点接触和端点接触；碰到禁跨多边形的档距还会把整条线路送回完整评价。
- **口径** 包围盒不相交的档距仍跳过。包围盒不能排除的档距使用与 CPU 相同的精确相交，接触即计入 `forbidden_crossing_count`。计数留在该档，不再因此重评整条线路。栅格跨越长度仍只用于第四目标。
- **回归** `tests/test_routing_nocross_contact.py` 覆盖边界相切、顶点接触、端点接触、沿边界行进、完全穿越、完全不相交，以及包围盒重叠但线段不相交。`tests/test_pilot_tensor_geometry.py`、`tests/test_routing_tensor_evaluator.py`、`tests/test_routing_compiled.py`、`tests/test_routing_evaluator.py` 共 45 项通过。只碰禁跨多边形的线路不再增加完整复核次数。状态 **有效**。

## 2026-12-03 带约束的编译 A*

- **目的** 禁立塔、既有线路或严格模式下的禁跨会让 A* 退出编译。先量 10 km 初始化，再把精确判断收进编译搜索，不改网格、代价和访问顺序。
- **入口** `diagnostics/ROUTING_ZONE_SLOWDOWN/probe_astar_init.py`、`probe_astar_after.py`。10 km 图，端点直线距离 12,915 m，替代禁塔、禁跨和既有线，最大档距 200 m。
- **初始化分段** 读入场景后常驻约 5,400 MiB。参考线 5.47 s、8 条，修复 2.88 s、0 条可行、439,228 次塔基检查。绕行导航 0.013 s，没有找到路径。之后的进度句仍停在参考线，是因为 A* 和 RRT 的检查点记在演化阶段。
- **Python A*** 三个尺度的网格节点为 250,000、62,500、27,889。走廊和严格模式展开节点都是 5,624、1,411、531，都没有到达终点。尺度 1 的邻接边检查 387,196 次，节点查询 473,406 次，其中 463,481 次命中已查过的节点，命中率 97.9%。边没有缓存，命中率 0。严格模式尺度 1 另有 387,196 次档距检查，耗时 10.82 s；走廊同一尺度 3.22 s。六个搜索合计约 16.6 s。驻留内存没有高出场景加载。
- **编译对照** 六个搜索的展开节点和节点检查数与 Python 逐一相同，结果都是没有路径。严格模式尺度 1 从 10.82 s 降到 0.20 s，尺度 2 从 1.48 s 降到 0.033 s。这次访问到的节点和档距都被包围盒或中心线下界排除，精确塔基和精确档距暂停都是 0。首次调用含内核编译，走廊尺度 1 为 3.28 s。
- **回归** `tests/test_routing_compiled_astar.py` 对照禁塔、既有线和禁跨下的路径、三维代价、展开节点和节点检查；严格全幅禁跨无路径，走廊仍可跨越。`tests/test_pilot_components.py` 的原编译对照和 `tests/test_init_corridor.py` 通过。状态 **有效**。

## 2026-12-03 10 km 直线 12.9 km 任务为何没有可行线路

- **目的** 解释无约束 4 代、327 万次 RRT 迭代后归档仍无可行线路，是计算没有跑完，还是搜索没有找到能落下的塔位。不改搜索预算、RRT 迭代次数和工程约束。
- **入口与配置** `diagnostics/ROUTING_ZONE_SLOWDOWN/probe_large_feasibility.py`。场景 `scenes/lat27.583775_lon120.426113_r5.000km_z18_g10000x10000_rb500m_utm_v2`，端点 `(9660, 180)` 与 `(1020, 9780)`，直线距离 12,915.48 m。种群 1,536，4 代，种子 123，CPU。最大档距 200 m，塔基半径 50 m。
- **A*** 初始化做了 4 次搜索，4 次都失败，另有 3 次命中缓存。展开节点 13,190，等于 20 m、40 m、60 m 三个走廊尺度再加一次 20 m 搜索。20 m 网格共 250,000 个节点，从起点能走到的只有 5,624 个，最远 2,551.6 m，离终点还剩 11,049.2 m。连通分量计算 0.40 s。
- **参考线** 直线按最大档距布 64 基塔，45 基落在不可建土地上，没有其他硬约束违规。六条侧向曲线分别有 65 到 96 基塔，不可建塔 45 到 78 基。七条原始参考线都不可行。
- **RRT 与初代** 塔数下界 64。每次 RRT 预算是 `120 × 65 = 7,800` 次迭代。初始化 420 次尝试全部用完预算，合计 3,276,000 次迭代，追加成功路径 0。全局注入的 RRT 追加也是 0。初代来源只有填充，48 条，没有 A* 或 RRT 种子。随后扩成 1,536 个槽位，其中不同线路 87 条。塔数上界从 128 放到 129。全部 41,056 次评价的塔数最少 73、中位 103、最多 141，没有一条落在下界 64。
- **违规与可行率** 41,056 次评价全部有不可建塔，中位数 38 基。同时有塔间重叠 33,711 次、转角超限 34,675 次、档距超限 7,134 次。没有无效几何、越界、无效高程或禁跨。第 1 代结束时累计 33,398 次评价，其后三代分别新增 4,044、1,801、1,813 次，可行数始终是 0。归档 1,703 条，可行 0 条。
- **结论** 评价次数与此前 238.9 s 的 4 代运行同为 41,056，搜索跑完了代数。没有可行线路是因为 20 m、200 m 档距的可立塔网格到不了终点，连续 RRT 也在每次 7,800 次迭代内没有接上，填充和后续演化都带着不可建塔。这是搜索能到达的范围，不是单次评价或 A* 没有返回。状态 **有效**。

## 2026-12-03 张量投影与 CPU 投影对既有线路的差异

- **记录** 这项只记账，不改投影，也不并入禁跨语义或 A* 修改。
- **差异** CPU 的 `RunState.project_many` 把禁立塔多边形和既有线路一起交给精确环搜索；环上的候选用 `tower_allowed`，因此塔心落到既有线路中心线的半径内时会移开。张量 `PilotTensorGeometry.project` 在没有禁立塔多边形时直接走 `_project_table`。这张表只按障碍和无效高程的净距选点，不看既有线路。没有禁立塔区时，张量演化不会把塔从既有线路上移开。
- **影响** 两边接受的塔位可以不同，搜索留下的线路也会不同。本次不改这个分支。状态 **有效**。

## 2026-12-03 选线另存快速保存

- **目的** 评价上下文和线路几何未变时，另存筛选方案不再重建场景或重新评价。
- **入口** `experiments/save_routing_workspace.py`。来源是已完成的莒溪镇结果 `outputs/莒溪镇_起点120.076372,27.551803_终点120.199933,27.490414_1796270464979`，场景 `scenes/lat27.524000_lon120.149000_r9.000km_z18_g18000x18000_rb500m_utm_v2`。没有重新运行选线。
- **结果** 快速保存 290 条，顺序与 `filtered_route_ids` 一致，场景版本仍是 `9c9108dd11ab4599b622e081bfe64b04`。日志为 `path=fast_save`：读取 0.250 s，校验 0.014 s，评价 0.000 s，写入 0.213 s，合计 0.481 s。没有调用评价器，案例目录也没有 DEM 或土地栅格。
- **对照** 原另存会重新计算输入哈希并重建选线问题。只对四份输入栅格做 SHA256 就要 2.915 s。同一场景这次优化记录的场景上下文构建是 755.756 s。原路径还要在这段时间里持有场景写锁，因此没有在正在运行的服务上再跑一遍重评。
- **状态** 有效。pytest `tests/test_routing_workspace.py` 21 项通过。

## 2026-12-03 本地与远程选线版本合并验收

- **目的** 核对三项工程目标、可选建筑净距、远程几何加速和普通另存在同一版本中的行为，复核使用者实际看到的路线和指标。
- **入口与配置** `experiments/launch_routing_run.py`，冻结 7.90 km 场景，PILOT 张量搜索，种群 1,536、24 代、种子 124、设备 `cuda:1`、8 个 CPU 线程。分别关闭净距、在三目标搜索后筛选 10 m、使用 50 m 的第四目标。
- **输出目录** `outputs/validation/integrated-routing-20261203/`。三个任务 JSON、`verify_case.py`、`verify_qualified.py`、浏览器操作脚本与导出文件保存在该目录。验收使用独立案例、场景副本和数据库。
- **冻结案例** 关闭时原前沿 317 条、展示 204 条。10 m 筛选保留同一原前沿。独立 CPU 距离计算覆盖 425,201 个不同塔位，与 304,344 条可行路线的 6,541,316 个塔位出现位置对应；6,584 条逐塔达标。对全部达标线路重新评价并逐对判断支配关系，得到 72 条。A5 选出 53 条进行地形精修，再取前沿 26 条，最终去重展示 24 条。26 条均来自原前沿以外。50 m 第四目标的原前沿有 1,215 条，展示 809 条。保存的路线及其精修记录共复核 2,914 条。10 m 任务复跑的全量路线文件和 A5 分组文件分别与第一次输出逐字节一致。
- **界面与回读** 真实浏览器拖动线路 `route-049648` 的第 19 基塔，按拖动前的地图变换计算松开位置。修复前走廊自动重新取景造成 819.14 m 偏差，修复后没有镜头运动，落点误差为 0 m（6.93 m/像素）。确认待评状态，普通另存 24 条，在新案例中重开并导出 CSV 和 JSON。单塔坐标、数量和重新评价后的长度一致。宽窄屏的线路与站址排序、走廊进出和筛选快照回读，以及地图与面板拖动均通过浏览器验收。
- **几何与模块** 既有线路位于栅格右、下外边界时纳入内侧栅格，接触塔基仍由矢量判定。只配置既有线路时，张量投影现在也会精确校验邻近塔位，修复了上文记录的差异。禁跨顶点接触、双卡分片顺序、第四目标两种走廊调度均有回归。净距计算在建模层，候选前沿筛选在算法层，实验层组装、复核和发布。核对了相对远程发生变动的 66 个 Python 文件，变更的建模和算法模块均未反向导入 API、Worker 或实验层。前端地图工作区仍集中管理选址和选线交互状态。
- **回归结果** 在 `torch311` 中收集 1,417 项，1,413 项通过。含私有 PostgreSQL 和实际单卡、双卡选线。10 项选址回归在共享 GPU 自然腾出显存后通过，沿用正式显存预留设置。4 项因早期苍南场景或历史 R3 诊断规则缺失而跳过。前端 7 组测试、生产构建、两套浏览器场景均通过。Vite 对 2.02 MB 的主包给出体积提示。
- **相关提交** 本地父提交 `cc781d9`，远程父提交 `da72a6e`，与本条验收记录一并合并。
- **状态** 有效。

## 2026-12-03 18 km 选线上下文耗时分段

- **目的** 只构建上下文，不跑演化。解释莒溪镇 18 km 任务里 755.8 秒上下文来自哪一段。复用该任务已有快照，不改算法。
- **入口** `diagnostics/ROUTING_CONTEXT_PROFILE/profile_context.py`。16 线程。机器可用内存约 134–137 GiB，没有 cgroup 内存上限；系统 swap 当时已满，被测进程自身 swap 0、主缺页 0。
- **10 km** 场景 `lat27.583775_lon120.426113_r5.000km_z18_g10000x10000_rb500m_utm_v2`，普通道路退距 5 m、高速 30 m。道路 12,307 段，普通道路采样 2,786,958 次。各段墙钟：读入约 0.7 秒，普通道路中心线 2.67 秒，普通道路控制 5.01 秒（其中分块距离变换 4.27 秒、387 次），高速控制 0.99 秒，跨越掩膜 0.18 秒，禁塔掩膜 0.04 秒，全图 `blocked_distance` 12.48 秒（SciPy 一次 12.28 秒，峰值 RSS 5,307 MiB），缺高程距离 0.01 秒。合计约 22 秒。
- **18 km** 场景 `lat27.524000_lon120.149000_r9.000km_z18_g18000x18000_rb500m_utm_v2`，退距 10 m / 50 m。道路 20,712 段，其中高速和匝道为 0，普通道路采样 2,751,434 次，和 10 km 同一量级。读入时页缓存已热，读盘 0。普通道路中心线 2.52 秒，控制范围 10.17 秒（分块距离变换 9.43 秒、1,023 次），跨越掩膜 0.53 秒，禁塔掩膜 0.12 秒。全图 `blocked_distance` 560.95 秒，其中 SciPy 一次调用 556.22 秒，CPU 利用率 1.00，读盘 0，主缺页 0，峰值 RSS 15,262 MiB，调用结束后 RSS 5,992 MiB。缺高程掩膜为空，没有第二次全图距离变换。
- **结论** 755.8 秒里能够单独占到数分钟的只有这一次全图距离变换。道路的 Python 采样、分块退距、读盘和进程换页都在十几秒以内。10 km 到 18 km 的面积比约 3.2，这一次 SciPy 调用的 CPU 时间比约 45。状态 **有效**。

## 2026-12-03 选线全图净距改为分离式精确距离

- **目的** 全图 `blocked_distance` 是 18 km 上下文的主要耗时。用 Felzenszwalb 分离式平方距离变换替换这一次 SciPy 调用，float64 开方后存成 float32。掩膜里没有 True 时仍返回整幅正无穷，不进入该内核。道路采样、分块退距和可立塔判断未改。
- **正确性** `tests/test_routing_clearance.py` 对若干掩膜要求与 `distance_transform_edt(~mask).astype(float32)` 逐格相同。莒溪镇 18 km 的禁塔净距也逐格相同，最大绝对差 0。同进程里这次 SciPy 对照用了 66.0 秒；上一节诊断里同一步是 560.9 秒。
- **耗时** 编译缓存已存在时，64×64 预热 0.25 秒。18 km 首次构建 24.51 秒，构建结束 RSS 5,450 MiB。10 km 同口径构建 9.26 秒，苍南 1,800×1,800 为 0.26 秒。状态 **有效**。

## 2026-12-03 选线上下文两级缓存

- **目的** 基础栅格超过 `context_cache_mib`（1536 MiB）时，内存缓存不保留，下次仍要重算。磁盘缓存只保存派生栅格，DEM 和土地利用仍从当次任务快照读取。搜索期几何查询预算的算法未改。
- **位置** `scenes/<scene_id>/.routing_cache/<键摘要>/`。键包含输入哈希、网格、两种道路退距、距离算法版本和缓存格式。起终点、档距、塔基半径、转角、设备、手绘禁区和既有线路不进入键。磁盘预算 32 GiB，并保留 20 GiB 空闲；写失败只记日志。场景目录删除时缓存随之删除。
- **占用** 18 km 一条约 2.11 GiB（2,268,002,128 字节），10 km 约 668 MiB，苍南约 22 MiB。18 km 没有缺高程场。
- **命中** 新进程、页缓存已热时，18 km 磁盘命中 8.81 秒，读盘 0，RSS 5,269 MiB。对缓存文件做 `POSIX_FADV_DONTNEED` 后，冷读 9.86 秒，读入 2,163 MiB，与缓存文件大小一致。10 km 冷读 3.91 秒、热读 3.65 秒，内存命中 0.0015 秒。苍南内存命中 0.0014 秒。18 km 超过内存预算，同进程再次构建仍走磁盘。
- **回归** `tests/test_routing_context_cache.py` 覆盖重启后复用、改起终点和档距后复用、改退距或土地哈希后失效、损坏后重建、内存预算不足时仍读磁盘、磁盘预算或剩余空间不足时照常构建、占用中的条目不被淘汰、并发构建只算一次，以及关闭缓存时不写磁盘。状态 **有效**。

## 2026-12-03 选线上下文性能与莒溪镇 1536×24 回归

- **入口** `diagnostics/ROUTING_CONTEXT_PROFILE/benchmark_context.py`。只构建上下文。16 线程。随后用原任务配置跑一次完整选线，输出 `outputs/routing-context-cache-juxi-1536x24`。
- **首次构建** 苍南 0.26 秒，10 km 9.26 秒，18 km 24.51 秒。18 km 另写磁盘 4.06 秒。构建结束 RSS 5,450 MiB。诊断里的 SciPy 全图距离峰值是 15,262 MiB。Numba 缓存已在磁盘上时，64×64 预热 0.25 秒；本会话第一次编译该内核约 4.5 秒。
- **缓存命中** 下表的冷读对缓存文件调用了 `POSIX_FADV_DONTNEED`，并用进程读入字节对照文件大小。页缓存已热、读盘为 0 的记为热读。

  | 场景 | 首次构建 | 冷磁盘 | 热磁盘 | 内存 | 缓存大小 | 构建后 RSS |
  | --- | ---: | ---: | ---: | ---: | ---: | ---: |
  | 苍南 1,800 | 0.26 s | 0.046 s | 0.041 s | 0.0014 s | 22 MiB | 740 MiB |
  | 10 km | 9.26 s | 3.91 s | 3.65 s | 0.0015 s | 668 MiB | 2,238 MiB |
  | 18 km | 24.51 s | 9.86 s | 8.81 s | 不保留 | 2.11 GiB | 5,269 MiB |

- **18 km 读法** 上表冷读和热读来自只保留一份上下文的新测量：冷读 9.86 秒、读入 2,163 MiB；热读 8.81 秒、读盘 0。基准脚本里同一次进程连续保留三份上下文时，第三次磁盘读取记成 334 秒，不作为命中耗时。正式任务是新进程，上下文 7.57 秒，`level=disk`，`hit=true`，基础栅格 4,860,000,000 字节。
- **读取方式** 热缓存上只读 `blocked_distance.npy`：`np.load` 0.57 秒，只读 mmap 打开 0.0008 秒、整幅求和 0.29 秒。实现仍用 `np.load`。缓存文件要能在读完后删除，也不能在 Windows 上一直被映射占住。
- **完整回归** 与 `outputs/莒溪镇_起点120.076372,27.551803_终点120.199933,27.490414_1796270464979` 同一场景、端点、退距、种群 1536、24 代、种子 123、CPU 16 线程和原机制列表。总墙钟 952.28 秒降到 209.70 秒。快照 5.14→4.97 秒，上下文 755.76→7.57 秒，搜索及复核 175.06→180.00 秒，写出 5.41→5.23 秒，三档整理 10.90→11.92 秒。评价 282,171 次，可行 240,279，Pareto 705，两边相同。`pareto_solutions.csv` 与 `routes.json` 的 SHA256 相同。
- **未做** 道路中心线仍是原来的 Python 采样，18 km 上约 2.2 秒。分块退距仍用 SciPy，18 km 上约 10 秒。18 km 基础栅格仍放不进 1536 MiB 内存缓存。没有改 RRT、A*、CTX-QL、变异、重采样、搜索预算、工程默认参数、四目标、筛选或快速保存。状态 **有效**。

## 2026-12-03 追合远程场景缓存与选线恢复

- **目的与版本** 首轮合并 `c92bc48` 已通过整套回归，验收期间远程新增 5 个提交。把远端 `02cf6ed` 的精确距离变换、场景磁盘缓存和浏览器实验恢复合入同一版本。
- **入口与配置** 仍用上一条合并验收的 7.90 km 场景、种子 124 和 1,536×24 预算，运行 `experiments/launch_routing_run.py` 的三种建筑净距模式。浏览器连独立 API，数据库回归用独立 PostgreSQL。缓存专项入口是 `tests/test_routing_context_cache.py`。
- **输出目录** `outputs/validation/integrated-routing-20261203/`。三次实跑的全量前沿、筛选线路、前沿 CSV 和 A5 分组共 12 份文件与首轮对应文件逐字节相同。10 m 筛选首次构建，关闭筛选与 50 m 第四目标随后命中同一场景的磁盘缓存。
- **缺陷与回归** 复现并修复了磁盘命中更换土地栅格时仍持有旧建筑索引、坏清单被接受或抛出异常、可选缓存目录不可用导致任务失败、容量核算漏掉文件头和清单的问题。切换快照逐核索引和净距，损坏或无法锁定的缓存从快照重建。不同键并发写入时按完整条目控制同一场景的磁盘占用。缓存、净距、保存专项共 67 项通过。
- **界面与模块** 真实浏览器收到旧任务的 404 后，按实验 ID 恢复正确的筛选结果。拖动第 19 基塔的落点误差为 0 m，普通另存和重新导出均保留 24 条路线及编辑坐标。7 组前端测试、生产构建和宽窄屏回归通过。相对最新远端，变更涉及的 68 个 Python 文件中，建模与算法层的静态导入方向符合模块约定。
- **最终回归** 与普通收集清单逐项对照后，将 10 个显存敏感用例提前。共享 GPU 自然空出 23,652 MiB 时，以同一 pytest 进程运行 1,431 项，1,427 项通过，4 项因早期苍南场景或历史 R3 规则缺失而跳过。单卡与双卡各完成 24 代、179,539 次评价。结果见 `final-pytest-verified.log`，12 份产物的最终校验值见 `release-cases.json`，均在本条输出目录下。
- **相关提交与状态** 父提交为 `c92bc48` 和 `02cf6ed`，验收与补合并一并提交。状态 **有效**。

## 2026-12-03 选线最终方案表按实际建筑净距筛选

- **目的** 检查不同搜索模式、地形精修和历史案例能否按任意米数比较塔基到建筑的实际净距。
- **输入与入口** 复用本日 7.90 km 场景的三份选线快照。塔基控制半径 10 m，三组分别关闭搜索退距、设置 50 m 第四目标、设置 10 m 搜索后门槛。`outputs/validation/routing-table-clearance-20261203/verify_real.py` 以逐格计算独立核对原始、候选和精修坐标。
- **数值结果** 三组分别核对 521、2,024、369 份线路几何，实际净距和逐格复算在 1e-10 m 内一致。搜索后门槛组的 24 条最终方案为 10.04345 至 12.50211 m，要求至少 20 m 时保留 0 条。第四目标组 809 条最终方案中有 120 条达到 20 m。
- **交互与保存** 真实浏览器打开旧案例，逐项核对两档结果。在含 13 条线路的走廊输入下限 10.53 m，保留 7 条。筛选版 CSV、JSON、另存和重新导出的编号、全精度净距一致。宽窄屏用例同时核对小数上下限相等、显示舍入和指标缺失。
- **回归与输出** `torch311` 的选线净距、保存、场景缓存、地形精修和 API 等专项 114 项通过，2 项因本机缺少历史 R3 诊断规则跳过。前端选线测试、生产构建和 6 组浏览器场景通过。验收脚本、日志、导出和截图位于 `outputs/validation/routing-table-clearance-20261203/`。
- **相关提交与状态** 基于 `ffe1f42`，本条随实际净距列提交。状态 **有效**。


## 2026-12-03 既有线路交叉次数参与选线优化

- **目的与入口** 以 `1c0358a` 为基线，比较同一手绘中心线、同一几何、同设备的候选评价，并通过 `experiments.launch_routing_run` 跑完整任务。输出与复现脚本位于 `outputs/validation/routing-crossings-20261203/`。
- **固定候选** 400 m 网格场景沿用原手绘线；7.90 km 场景在原始端点连线的 25% 和 60% 处放置两条固定横向线。各冻结 256 条候选。每个评价器预热五轮，基线与新版在同一进程交替先后顺序计时 22 组，CPU 固定四核，每组 CPU 三次、CUDA 九次。小图的编译 CPU、张量 CPU、RTX 4090 批量中位数分别增加 5.25%、3.14%、1.87%；大图分别增加 1.43%、2.03%、0.96%。两组新目标均与 GEOS 独立复算一致，512 条固定样本均通过快速路径。退化接触、重叠及多次经过同一点另有专门用例。独立运行的 GPU 峰值小图增加 0.001 MiB，大图增加 0.014 MiB。
- **完整任务** 小图 16 个体、4 代，前沿 16→17，地形精修代表 6→7。7.90 km 大图使用 50 m 建筑退距目标、原随机种子、1,536 个体和 24 代，墙钟 179.97→182.18 秒。新旧前沿分别为 1,333 和 1,169 条，零交叉分别为 1,170 和 858 条；精修代表中零交叉分别为 819/908 和 578/752。按各自线路几何复查两场景新版 2,265 份报告和标记，逐条核对精修次数不增加。完整流程耗时是单次墙钟，候选和前沿随目标改变。
- **归档与交互** 对冻结的 304,344 条可行候选按零影响带计算五列目标。七次提取前沿的中位数 0.270 秒，1,173 个前沿行与独立五维支配扫描完全相同。真实浏览器将小图 17 条帕累托方案按次数升序，输入上限 0 后导出与重开均为 3 条。普通案例另存 7 条精修代表，各自的编号、坐标和次数保持一致。
- **回归发现** 磁盘缓存回收在条目时间并列时可能选中自身待发布的临时目录。通过控制临时目录时间复现，回收候选限定为已发布目录；新增回归覆盖该顺序和并发写入。CUDA 2 MiB 工作空间测试在独立进程校验。
- **相关提交与状态** 本条随交叉次数目标、展示和精修约束提交。状态 **有效**。

## 2026-12-03 交叉次数与远程选线界面合并验收

- **版本与目的** 合并交叉次数目标 `07f8382` 与远程 `b9d6520`，核对结果表、走廊详情、筛选存档和地理坐标导出能共同工作。合并中沿用已验证的搜索、评价、精修和归档实现。
- **入口与配置** 使用 `torch311`、双 RTX 4090、独立 UTF-8 PostgreSQL、Node 22 及 Chromium。全仓测试入口为 `tests/`，分割流水线另从 `masking_pipeline/` 运行 unittest。交互验收使用 `frontend/tests/ranking_browser.mjs` 和临时 API。脚本、导出及日志在 `outputs/validation/routing-crossings-20261203/`。
- **回归** pytest 共收集 1,459 项。首轮通过 1,451 项，随后用独立数据库补验四项 PostgreSQL 用例，合计 1,455 项通过。另四项依赖缺失的旧苍南场景或 R3 诊断资料。分割流水线 33 项、前端七组测试、生产构建、选址对比和详情浮窗浏览器验证通过。
- **交互与数据** 10 组结果表浏览器场景覆盖交叉次数、实际建筑净距、旧转角条件恢复与清除，以及含五个优化目标时 400 px 走廊详情的宽度和右对齐。真实界面导出并重开 7 条精修方案和 3 条零交叉线路。用保存的局部坐标经 PyProj 独立复算，两个集合的 33 和 15 个点与 CSV 及 JSON 的六位小数经纬度逐点相符，线路编号、次数和筛选顺序一致。
- **相关提交与状态** 本条随两个版本的合并提交。状态 **有效**。

## 2026-12-03 既有线路避让、选线搜索预算与选址耗时对照

- **目的与版本** 评估交叉次数进入优化后的实际避让效果，分别测量增加种群和代数的收益，并定位选址与选线的耗时差异。选线当前版本为 `e6ed8b4`，旧版使用 `1c0358a`。旧版保留同一既有线影响带代价与塔基避让规则，交叉次数只用于报告。
- **场景与配置** 使用真实地形与地类快照。长线端点直距 7,896.18 m，最大档距 500 m。苍南短线端点直距 835.90 m，最大档距 200 m。各在端点连线 25% 和 60% 处放置两条固定的模拟手绘横向线路。两场景均采用 10 m 塔基控制半径、10 m 既有线影响带半宽、50 m 建筑净距目标，PILOT 张量演化与评价，每次使用一张共享 RTX 4090 和 8 个 CPU 线程。每档都使用种子 123、124、125。长线同时跑旧版默认预算及新版四档，短线跑新版默认和两项翻倍，共 21 次独立选线。
- **入口与口径** `experiments.launch_routing_run` 与 `experiments.launch_site_run` 运行正式流程，复现入口在 `outputs/validation/routing-budget-crossings-20261203/run.py`。同一场景将各档、各种子得到的搜索前沿合并，按塔数、三维长度、三维跨越长度、建筑净距缺口、既有线交叉次数构造五维参考前沿，以其极差归一化计算 IGD+，越低越好。旧版第五列按保存几何复算。表中线路长度、零交叉占比和净距均取**最终方案表中精修后的线路**。时间包括读图、搜索、CPU 精确复核与结果写出。

长线每档三个种子的中位数如下。

| 版本与种群 × 代数 | 完整耗时（s） | 实际评价次数 | 搜索前沿 IGD+ | 最短零交叉线路（m） | 最终表零交叉占比 | 找到零交叉且净距 ≥50 m 的种子数 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 旧版 1,536 × 24 | 228 | 496,473 | 0.0680 | 8,312.3 | 76.9% | 0/3 |
| 新版 1,536 × 24 | 166 | 503,416 | 0.0755 | 8,275.0 | 85.4% | 1/3 |
| 新版 3,072 × 24 | 360 | 879,100 | 0.0485 | 8,227.8 | 82.6% | 0/3 |
| 新版 1,536 × 48 | 320 | 876,927 | 0.0476 | 8,262.5 | 89.4% | 1/3 |
| 新版 3,072 × 48 | 517 | 1,646,011 | 0.0324 | 8,175.6 | 83.4% | 0/3 |

- **长线配对结果** 默认预算下，独立交叉目标使三个种子的最终零交叉占比分别提高 4.52、13.34、6.25 个百分点。新版种群和代数同时翻倍后，相对各自默认预算，最短零交叉线分别缩短 23.6、99.3、217.3 m，IGD+ 分别下降 0.0319、0.0516、0.0287。零交叉占比则分别变化 −1.99、−9.50、+12.33 个百分点。唯一满足零交叉和 50 m 建筑净距的长线由种子 123 在 1,536 × 24 和 1,536 × 48 两档找到，线路长 9,255.24 m，实际最小净距 51.78 m。三次默认预算合并前沿的 IGD+ 为 0.0448，串行耗时合计 559 s。
- **短线配对结果** 种群和代数同时翻倍后，三个种子的最短零交叉线路分别缩短 3.66、4.50、3.16 m。两档都在全部三个种子中找到零交叉且净距至少 50 m 的方案，满足双条件的最短线路分别缩短 2.15、1.56、0.40 m。搜索前沿 IGD+ 中位数从 0.0175 降至 0.0079，最短零交叉线路中位数从 867.49 m 降至 863.12 m，最终表零交叉占比中位数从 90.0% 降至 85.7%。完整耗时中位数从 182 s 增至 585 s。三种子的用时范围分别为 94–288 s 和 559–1,157 s。
- **同图选址耗时** 在同一 9,874 × 9,874 图幅、同一张物理卡和种子 123 下另跑三次引导式选址。场景版本和输入摘要与长线相同，矩形 77 × 51.5 m，全图搜索，3 个目标，8 步 Adam 引导。默认预算 10,000 × 90 首次共 647.75 s，其中 CPU 进站距离场阶段 581.47 s，演化 37.91 s。复用磁盘距离场后共 90.48 s，读场 14.60 s，演化 40.83 s。两次默认预算的完整方案和帕累托方案 CSV 逐字节相同。复用后改为 1,536 × 24，共 47.32 s，演化 2.04 s。默认预算在演化初代及后续各代评价 910,000 个站址，复用时对应的 91 次目标与约束批次用时 11.68 s，90 次环境选择用时 28.66 s。
- **同预算选线耗时** 同卡同种子的 1,536 × 24 长线任务共 144.05 s，搜索与 CPU 复核 105.03 s，结果整理 30.65 s（含地形精修 23.00 s）。初始化、子代、局部搜索和全局搜索分别评价 75、345,488、88,261、28,011 次，共 461,835 次，含中间候选与重复请求。同预算选址正式演化为 38,400 个站址，另外有 Adam 和最终报告。两类候选的单次计算量也不同。独立冷建与磁盘命中的选线上下文分别耗时 14.19 s、3.18 s，十份内存数组的摘要相同。
- **校验与输出** `check.py` 独立用 GEOS 复算 49,588 份原始及精修几何的交点数量和标记坐标，核对精修的交叉次数、建筑净距缺口与前沿支配关系。两版种子 124 的长线结果分别与上次验收的三份主要产物逐字节一致。完整记录、逐种子 CSV、分阶段用时、图及复现脚本保存在 `outputs/validation/routing-budget-crossings-20261203/`，短线结果在其 `short/` 子目录。
- **结论与状态** 长线提高预算有助于缩短零交叉线路并改善五目标前沿。短线上，两项翻倍主要换来数米的改进。长线同时要求零交叉和足够的建筑净距时，保留已有达标方案及不同种子有价值。本次覆盖两组端点、每组三个配对种子，用时取自共享主机。软件默认配置沿用已校准值。本条基于 `e6ed8b4` 单独提交实验记录。状态 **有效**。

## 2026-12-03 选址首次建场与缓存命中的等价加速原型

- **目的与版本** 基于 `0b9ded4`，分别定位首次选址和复用已有距离场的耗时。原型在独立进程内替换接入口投影、缓存校验或环境选择，沿用正式的 `experiments.launch_site_run` 入口。
- **场景与对照** 复用上条 9,874 × 9,874 的地形、地类和道路数据，全图搜索、无进货原点，站址占地 77 × 51.5 m，3 个目标，种群 10,000、90 代、8 步 Adam、种子 123。每项使用一张 RTX 4090 及 8 个固定 CPU 核。两次冷建使用独立空缓存和同一张物理卡。七次缓存命中测试在另一张同型号卡上串行交替，均从新进程启动、读取同一磁盘条目。
- **首次建场** 796,953 个接入口与 6,991 条可接入路段对应 5,571,498,423 个比较组合。原版沿接入口分批穷举。原型用 R 树按接入口周围的包围盒找到候选，再按原 float64 公式算投影和距离，距离相等取最小原始路段编号。只有盒内最近距离严格小于保守的搜索边界时才采纳，其他点走原流程。该场景全部接入口均通过局部检查。正式建场中的整批投影从 417.74 s 降至 1.78 s，进站距离场阶段从 509.66 s 降至 95.16 s，Dijkstra 本身分别为 78.55 s 和 79.98 s。默认搜索的完整任务从 565.72 s 降至 150.96 s，耗时缩短 73.3%。
- **重复选址** 当前缓存读入时会检查全部可达格、重复编号、归属和前驱次序。原型按已存的顺序遍历，以访问标记检查同一组条件，损坏时保留原错误诊断。82,379,380 个可达格在内核预热后的四组交替实测中，校验中位数由 8.61 s 降至 2.10 s。环境选择原型先按约束违反度的第 10,000 小值筛掉严格更差的个体，保留全部同值候选和原行序，再计算非支配等级与拥挤距离。只开环境预筛的两次完整任务中位数为 65.61 s。环境预筛与缓存校验合用的两次中位数为 58.85 s，三次原版对照中位数为 67.51 s，缩短 12.8%。
- **数值核对** 两次冷建的 15 份距离场数组包括接触点与路段编号、进站长度、高差、可达格、前驱、归属和出堆次序，全部与原有大图缓存逐字节相同。9 次完整任务的全部 10,000 个方案及 3 个帕累托方案 CSV 与历史默认结果逐字节相同。核对第 1、45、90 代输入、幸存基因、等级和拥挤距离。另有 108 组 CPU/CUDA 选择对照及 360 组缓存字段扰动与连通方式对照。苍南另一真实场景的 20,485 和 16,510 个接入口也与原投影一致，投影分别由 0.91、0.75 s 降至 0.018、0.015 s。
- **产物与状态** 复现脚本、逐阶段时间和校验摘要位于 `outputs/validation/siting-efficiency-20261203/`。入口为 `run.py`、`warm_pair.py`、`warm_combined.py` 和 `audit.py`。整任务提速倍数取自上述大图、单个种子和固定预算。此条记录原型实验。状态 **有效**。

## 2026-12-04 正式选址加速与优化结果配对验收

- **目的与版本** 以 `2de4936` 的源码快照为对照，将接入口的精确空间索引、距离场缓存前驱校验和选址张量环境选择预筛接入正式流程。实现、回归用例和本条记录随同一提交保存。
- **入口与配置** 新旧两版分别从独立进程调用 `experiments.launch_site_run.launch_site_run`，使用相同场景文件和表单。9,874 × 9,874 大图使用三个目标，1,800 × 1,800 苍南图在一条可接入道路上设置进货原点，使用四个目标。两图均取 77 × 51.5 m 站址、全图搜索、种群 10,000、90 代、8 步 Adam 引导。每个种子的新旧两次使用同一张 RTX 4090 和相同的八个 CPU 核，实际引导、评价和报告批次也相同。种子 123 从各自空的距离场缓存启动，124、125 从新进程读取本版本的磁盘缓存。以下为启动选址到写完结果的耗时，缓存命中取两个种子的中位数。

| 场景与使用方式 | 旧版（s） | 新版（s） | 耗时缩短 |
| --- | ---: | ---: | ---: |
| 大图首次选址 | 567.37 | 141.37 | 75.1% |
| 大图复用缓存 | 71.18 | 61.29 | 13.9% |
| 苍南首次选址 | 24.29 | 17.76 | 26.9% |
| 苍南复用缓存 | 21.08 | 14.95 | 29.1% |

- **优化结果** 六组配对共核对 60,000 行最终方案，全部可行。大图三个种子的帕累托方案数分别为 3、8、12，苍南分别为 464、471、450。每组的完整方案与帕累托 CSV 均逐字节相同，共核对 1,408 行帕累托结果，覆盖站址坐标、朝向、各目标、硬约束和输出行序。
- **耗时来源** 大图首次整任务的距离场阶段从 511.41 s 降至 87.81 s，贡献了总计 426.00 s 节省中的 423.60 s。另用独立 CPU 进程测试同一图幅，读取场景到完成冷建由 741.34 s 降至 115.68 s。单独计算 796,953 个接入口至 6,991 条可接入路段的投影时，穷举为 623.00 s，正式索引为 0.93 s，接触坐标和路段编号完全相同。82,379,380 个可达格的缓存校验经预热后，四次交替测量的中位数由 9.97 s 降至 2.51 s。
- **兼容与回归** 两图冷建的全部 15 和 16 份缓存数组分别逐字节一致。新版直接命中旧版磁盘缓存，重算大图历史 10,000 个站址和苍南小规模实验的 96 个站址，运输指标及全部 23 条帕累托进站路径与旧版一致。苍南的独立 CPU 搜索以 96 × 8 跑三个种子，两类 CSV 也逐字节一致。第 1、45、90 代真实种群的入选基因、目标、违例、名次和拥挤距离逐项相等，另核对了 108 组 CPU/CUDA 选择及 360 组缓存扰动。仓库回归合并显存专项与独立 PostgreSQL 后，按不同用例计 1,458 项通过。两项历史苍南图幅测试和两项历史 R3 规则测试按仓库条件跳过。
- **产物与状态** 入口为 `outputs/validation/siting-upgrade-20261204/replay.py`、`verify.py` 和 `summarize.py`，同目录的 `summary.json` 汇总时间和方案数，`verified-gpu.json` 保存逐对方案及距离场文件的 SHA-256。以上整任务时间取自两张实图、三个种子和本次共享主机。状态 **有效**。

## 2026-12-04 浙江共享电力线导入与选线验收

- **目的与版本** 以 `2b307da` 为基线，验收本条记录所在提交中的数据导入、跨场景选线、案例复现和本机服务切换。验证入口为 `tests/test_shared_power_lines.py`、`experiments/validate_routing.py` 和验收目录中的 `real_acceptance.py`、`browser.mjs`、`history.mjs`、`live_map.mjs`。
- **原始数据与索引** 采用用户提供的 `浙江省电力线.zip`，SHA-256 为 `2be4f6bb55860f81da65d4d58d5f006f5d5978ba320d79e5cc77d25ffbc893ac`。EPSG:4326 折线共 6,464 条源记录、16,224 个分段。其中 6,432 条架空线、32 条电缆，3,636 条电压未知。独立预览含建索引耗时 1.04 秒，发布耗时约 2 毫秒。
- **场景与选线** 以 10 m 检索距离检查 11 个已准备场景，6 个命中架空线。苍南和永嘉均为 0 条。最大命中场景内有 36 条，另有 1 条界外邻线。协作场景内有 3 条。以该场景真实输入、固定测试接入点、种子 123、最大档距 180 m、塔基半径 2 m、影响带半宽 10 m 运行两次小规模标准搜索。每次 16 个体、2 代，发布 2 条可行线路。CPU 复核全部目标和硬约束，两次 `routes.json` 字节一致，交点均追溯到第 859 条源记录。在已有基础栅格上添加这 3 条架空线的实测时间约 42 毫秒。
- **回归与界面** 选线、场景、导入和案例的 176 个后端用例分批通过。CPU 批次通过 163 项，其余 13 项使用 CUDA 验证。首次多卡批次受共享显存不足影响，双卡交点对照在独立进程复跑通过。新增 10 项覆盖多段去重、不同记录重合、空档、界外邻线、排队后更新和快照完整性。前端生产构建、选线与工作区测试通过。浏览器实测上传、确认、隐藏图层、查源记录、打开另存案例及原版与新版切换。
- **发布与产物** 11:06 核对全部 11 个场景及已知 Jobs，确认无排队、执行和取消中的任务后平滑切换本机 API。通过 8010 发布原始 ZIP，再通过 5176 地图代理逐场景复查命中数，并在浏览器确认协作场景显示正式版本。产物目录为 `outputs/validation/shared-power-lines-20261204/`，其中 `coverage.json`、`routing-check.json`、`history.json`、`service-switch.json` 和 `live-published.json` 分别记录场景覆盖、选线复现、归档还原、切换检查和发布结果。状态 **有效**。

### 2026-12-04 · 密集建筑候选复核与楼群禁跨对照

- **目的与入口** 核对自动圈选、用户确认、档段禁跨和塔基避让能在同一场景复现。专项测试为 `tests/test_building_clusters.py`。实景脚本、分场景统计、浏览器检查和配准卫星对照图位于 `outputs/validation/building-clusters-20261204/`，入口为 `scene_coverage.py`、`real_workflow.py`、`imagery.py` 和 `browser.mjs`。
- **识别与耗时** 在 11 个正式场景的已发布栅格上按面积降序生成候选。“协作”23 片、“灵江”36 片、“玉鹤”29 片。协作的 1,800 × 1,800 栅格计算耗时 0.11 s，最大的 18,000 × 18,000 栅格为 6.91 s。合成对照检验密集院落与保留的大孔洞、孤立大屋顶、稀疏一字排房屋、水体和地表高速分隔。人工标注的住宅边界和楼高样本仍缺，识别精确率与召回率待独立标注评价。
- **同端点选线** 在“协作”场景副本查看第 16 片候选。面积 9,584 m²，11 个建筑斑块，覆盖率 49.86%。对照端点为局部米坐标 (859.6, 872.9) 和 (750.1, 1173.6)，均在已标建筑和水体之外。固定种子 123、40 个体、8 代、最大档距 350 m、塔基半径 3 m，通过独立 API 各提交一次任务。确认前的 3 条可行线路均穿越该片，最短 320.0 m。确认后得到 1 条可行线路，长度 347.6 m，新增 1 基塔。逐档、逐塔复核穿越和塔基接触均为零。原任务、重新打开的案例与确认时的几何一致。
- **界面与发布** 115 项后端回归通过，前端工作区与选线测试、生产构建通过。浏览器验证地图点选和定位、对照建筑、全选、撤销、修改参数、刷新重开和历史快照。13:24 核实 11 个场景空闲且当时 API 进程累计接收 0 个 Jobs，再切换 8010 并核对 5176 代理。正式页面实测打开“楼群避让演示 · 确认前”和“楼群避让演示 · 确认后”，两例使用独立快照。正式场景保留用户原有选择。
- **记录与状态** `comparison.json`、`browser.json`、`service-switch.json`、`demo-cases.json` 和 `live-ui.json` 记录实景评价、交互与发布结果。相关提交为本条所在的“按建筑分布生成可复核的楼群禁跨区”，基线为 `40fe94a`。状态 **有效**。

## 收藏线路持久化与既有线路联动验收

| 字段 | 内容 |
| --- | --- |
| 记录日期 | 2026-12-03 |
| 实验名 | 收藏线路持久化与既有线路联动 |
| 目的 | 验证详情卡收藏、永久保存、候选清空保护及手绘既有线路同口径计算 |
| 入口 | `tests/test_route_favorites.py`、`tests/test_favorites_api.py`、`frontend/tests/route_favorites_browser.mjs`；前端 build 与 test:routing |
| 关键配置 | Conda torch311，CPU PyTorch 2.15.0；32×32 确定性 UTM 场景、临时 SQLite；Chrome headless 与 Vite 测试夹具；不运行正式搜索实验 |
| 输出目录 | 无正式算法产物；pytest 和浏览器隔离临时目录在验收后清除 |
| 主要结果 | 新增后台与原选址收藏共 13 passed；新增浏览器回归通过（刷新恢复、清空保护、重复收藏、写入失败保留、场景隔离、旧列表与旧写响应）；前端生产构建通过。后台同时验证 Jobs 与普通另存均使用服务端收藏快照、删除后历史快照不复活，以及收藏与手绘几何的目标/塔基/跨越报告一致。已有选线 test:routing 在透明度断言 1 vs 0.8 处失败，替换为 HEAD 原图层编译结果后仍同样失败；既有线路测试 7 passed、2 skipped（CUDA）、2 failed（边界中心线断言），相关建模代码和旧测试未改动。本次不修改这些既有问题。 |
| 相关提交 | 本条记录所在提交（收藏线路持久化与既有线路计算联动），基线 `02cf6ed` |
| 状态 | 有效 |

过期文件核对：本次没有被替代的权威文档或正式实验产物；仅清除本次生成的临时编译目录、基线核对脚本和 pytest 临时目录，不涉及原始数据及用户未跟踪文件。

## 2026-12-03 选线已有线路重新评价

- **目的** 固定已有杆塔，按当前工程约束重新评价，不搜索、不移动塔位。核对单条编辑、18 km 冷构建、磁盘缓存命中、290 条筛选方案、705 条完整候选、评价后的快速保存和重新读回。
- **入口** `experiments/routing_reevaluation.py`、`plugins/routing_reevaluation_plugin.py`、`experiments/save_routing_workspace.py`。线路来自 `outputs/莒溪镇_起点120.076372,27.551803_终点120.199933,27.490414_1796284618103`，场景 `scenes/lat27.524000_lon120.149000_r9.000km_z18_g18000x18000_rb500m_utm_v2`。没有重新运行选线。评价在场景锁内对当前文件计算 SHA-256，再复用基础栅格缓存，不复制场景矩阵。
- **冷构建** 补上文件哈希之前，同场景直接构建上下文 19.503 秒，`hit=false`，`level=build`，基础栅格 4,860,000,000 字节。该次没有缓存键，没有写入磁盘缓存。
- **正式路径** 新进程内：四份输入哈希 2.652 秒；上下文磁盘命中 5.799 秒，`hit=true`，`level=disk`。同进程再次准备上下文 6.422 秒，仍是磁盘命中。18 km 超过 1536 MiB 内存预算，所以不会留在内存缓存里。
- **评价** 未改几何的第一条线路 0.177 秒，其中非支配 0.165 秒，只调用 `RouteEvaluator` 1 次。四目标和可行性与该线路已保存结果一致：塔数 41，三维长度 14998.861557327335 m，转角和 6.613020215346476 rad，跨越 55.54741836253385 m，可行。移动一个塔位后再评价 0.011 秒，仍是 1 次评价，返回坐标与提交坐标相同。290 条筛选线路 2.826 秒，非支配 0.0007 秒，290 次评价，290 条可行。705 条完整候选 6.638 秒，非支配 0.0019 秒，705 次评价，705 条可行。报告组装含在评价耗时内。一条线路的评价不会带动其余候选。
- **保存与读回** 290 条已评价结果按可信评价直接保存 0.385 秒，`evaluation_path=fast_save`，评价器额外调用 0 次。临时案例读回 290 条，坐标、高程、四目标、可行性和违规量不一致的条数为 0。核对后删除该临时目录，没有改原始优化结果。
- **回归** `tests/test_routing_reevaluation.py` 与 `tests/test_routing_workspace.py` 共 26 项通过。状态 **有效**。

## 2026-12-04 塔位编辑不再清空选线筛选

- **问题** 多轮筛选后移动塔位，地图回到全部候选。`RoutingResults` 用 `bundle`、`portfolio`、`filterSnapshot` 的对象引用作为 `useScopedState` 的来源。`replaceRoute`、`writeRoutes`、删线和改约束都会换这些对象，同一工作区被当成新结果。
- **修复** 筛选、排序和走廊焦点改跟 `resultLoad`。这个计数只在 `loadExperiment` 成功时增加。组件本身也以 `resultLoad` 为 key。共享的 `useScopedState` 未改，选址筛选语义不变。
- **回归** `frontend` 下 `npm run test:routing` 通过。移动塔位、单条或批量重评、改约束、删一条线路都不调用 `setResultLoad`。状态 **有效**。

## 2026-12-04 编辑中的筛选线路保持显示

- **问题** 导入筛选案例后移动塔位，线路从地图消失。`replaceRoute` 删除 `corridor_grouping`，走廊被重新聚类；绕行系数被清空后，该线路不再属于筛选保留集合，聚焦模式下也不会被画出来。
- **修复** 几何编辑保留已保存的走廊分组，编辑和待评价期间冻结进入编辑时的显示线路。评价结束后按原筛选重算；选中线路若已超出条件或不可行，仍画在地图上，并标记「已超出当前筛选条件」。它不计入保留数量、走廊均值和筛选版保存。取消选择后恢复原规则。走廊分组与当前候选对不上时，按这些候选重新分组，不丢掉线路。
- **回归** `npm run test:routing` 通过。状态 **有效**。

## 2026-12-04 画完禁区即可重新评价

- **问题** 禁区已经提交后，「重新评价旧方案」仍禁用，直到按 Esc 退出绘制工具。按钮和 `reviewRoutes` 都把 `pick` 当成未完成草稿。
- **修复** `routingSketchPending` 只在自由绘制仍有笔迹、矩形已点下角点或既有线路还有未提交顶点时拦截。空闲工具可以评价；点击时退出该工具并清掉预览，已提交禁区和既有线路保留。未完成草稿不会被提交。
- **回归** `npm run test:routing` 通过。状态 **有效**。

## 2026-12-04 导入案例不继承旧编辑

- **问题** 成功导入新案例后，绘制工具、塔位编辑和上一轮评价任务仍留在工作区，重新评价按钮会被旧状态锁住。迟到的评价结果也可能写进新案例。
- **修复** 读取成功并确认仍是当前请求后，才退出绘制、结束塔位编辑、清掉评价任务和可信来源，并推进评价请求版本。读取失败或场景未换之前不改当前工作区。新案例自己的工程参数、禁区和筛选快照照常恢复。切换场景时同样作废旧评价请求。
- **回归** `npm run test:routing` 通过。提交 `e76adea`。状态 **有效**。

## 2026-12-04 待评价不用旧工程指标

- **问题** 表格已经显示待评价，筛选、排序、走廊均值和筛选版保存仍读取 `route.objectives` 里上一轮的三维长度、转角、跨越和可行性。
- **修复** `routingMetricValue` 在待评价时只保留当前几何能算出的新增塔数和水平绕行系数。工程指标返回空，不进入筛选和排序。详情逐档只留水平长度。问 AI 的上下文不再带旧可行性、旧目标和违规量。筛选版保存和导出在任一候选仍待评价时拒绝，与普通另存同一句保护。
- **回归** `npm run test:routing` 通过。状态 **有效**。

## 2026-12-04 筛选副本跟随当前线路

- **问题** `replaceRoute` 和 `writeRoutes` 只改候选的 `data`。几何、`metrics`、场景版本和评价任务仍是旧的，保存时还优先沿用快照里的旧场景版本。
- **修复** 同一份 `routingCandidateRecord` 同时写线路、几何和当前有效指标。重新评价成功时把场景版本和评价任务写进筛选快照。保存时用当前结果的场景版本覆盖同名字段，来源实验编号保持不变。待评价的工程指标在副本里为空。
- **回归** `npm run test:routing` 通过。状态 **有效**。

## 2026-12-04 重评任务丢失后释放忙碌状态

- **问题** 重新评价任务返回 404 后轮询停止，但 `reviewJobId` 还在，工作区一直处于忙碌，不能再次评价。
- **修复** 只在任务记录 404 时清掉这次评价请求和任务号，并提示可以重试。线路几何和待评价标记保留。超时和其他服务器错误仍继续轮询。
- **回归** `npm run test:routing` 通过。状态 **有效**。

## 2026-12-04 多条线路分别复用评价

- **问题** 工作区只记住最后一次重评任务。连续改三条线路并分别评价后，保存只能复用最后一条，前两条会再次进入工程评价器。
- **修复** 每条线路记住自己的评价任务。几何改动只使该线路的来源失效，工程约束或场景变化才清空全部来源。保存把这些任务号交给后端，后端只采用几何、场景版本和评价上下文都匹配的报告。缺少的任务只补评对应线路。筛选版另存仍不调用评价器。
- **回归** `npm run test:routing` 通过。`tests/test_routing_workspace.py` 中两份评价都不重评、缺一份只评那一条，通过。状态 **有效**。

## 2026-12-04 编辑线路不再改地图视角

- **问题** 线路对象一换，聚焦效果会按整组范围重新发地图命令，放大到塔位后会被拉回整条走廊。
- **修复** 进入走廊和返回总览仍发聚焦或全览命令。几何变化或走廊编号改了只更新焦点身份，不新发摄像机命令。
- **回归** `npm run test:routing` 通过。状态 **有效**。

## 2026-12-04 恢复工程参数后重算 Pareto

- **问题** 标记待重评时把 `is_pareto` 设成 false。改回原参数只清掉待重评标记，前沿没有回来。
- **修复** 参数回到与原评价一致、且没有几何待评价时，用当前有效目标在候选集合内重算非支配关系。仍有几何待评价或场景已变时，不宣称完整前沿，也不清掉几何待评价。
- **回归** `npm run test:routing` 通过。状态 **有效**。

## 2026-12-04 选线详情卡片间距

- **问题** 「加入对比 / 问 AI」和「拖动塔位 / 添加塔位」贴在一起，逐档指标也紧挨着第二组按钮。
- **修复** 只给选线详情卡片加 `routing-detail-card`。两组按钮间隔 8px，逐档指标上方 14px 并加一条淡分隔线。评价文案和塔位信息、线路目标分开。全局 `.hud-actions` 和 `.scheme-card-content` 未改。
- **回归** `npm run test:routing` 通过。状态 **有效**。

## 2026-12-04 线路列表缺少绕行系数函数

- **问题** 点击走廊或帕累托解后结果面板黑屏。`tortuosityText` 调用 `routeTortuosity`，但 `72f5690` 改指标读取时删了这个导入，函数本身仍在 `routing_result.ts`。
- **修复** 绕行系数列改走 `routingMetricValue`。待评价时仍用当前水平绕行系数，其余工程指标不用过期值。
- **回归** 本轮未运行自动化测试。状态 **有效**。

## 2026-12-04 走廊成员在编辑后保持不变

- **问题** 导入只有一个走廊的筛选案例后，微调塔位并重新评价会出现第二个走廊。分组记录若不能和当前候选逐一对应，每次几何变化都会按新走向重新聚类。
- **修复** 走廊成员在当前结果第一次显示时恢复或生成，之后只随删除线路减少。塔位、重评、约束和筛选不重新聚类；走向偏差仍按当前几何更新。另存时分组只保留这次写入的候选。
- **回归** 本轮未运行自动化测试。状态 **有效**。

## 2026-12-04 楼群、共享电力线与线路重评的合并验收

- **目标与版本** 将本地 `79aa154` 和远端 `efac29b` 的线路重评接到同一套选线约束、目标顺序和案例保存流程。并入本条所在提交。
- **入口与配置** `tests/test_routing_reevaluation.py`、`tests/test_routing_workspace.py`、`tests/test_building_clusters.py`、`tests/test_shared_power_lines.py`。实景验收目录为 `outputs/validation/master-merge-20261204/`，包含 `real_workflow.py`、`review.py`、`browser.mjs` 和 `review_browser.mjs`。两次搜索使用协作场景副本、种子 123、40 个体、8 代及一片已确认楼群。
- **实景结果** 确认前 3 条可行线均穿过候选，最短 320.0 m。确认后 1 条可行线绕行 347.6 m，档段和塔基接触数均为零。按 15 m 建筑期望退距与当前电力线版本重评原直线和移动过塔位的绕行线，返回五个目标、一个不可行方案和一个可行方案。撤销楼群后，同一直线的禁跨违规从 1 降到 0。旧楼群和电力线版本提交均返回 409。浏览器完成预览、确认、撤销、历史案例重开、按当前约束重评、另存和评价复用。详见 `comparison.json`、`review.json`、`browser.json` 和 `review-browser.json`。
- **回归与状态** 完整 pytest、两卡显存专项和独立 PostgreSQL 按不同用例计 1,480 项通过。两项历史苍南数据用例与两项历史 R3 规则用例按条件跳过。前端选线、工作区及生产构建通过。状态 **有效**。

## 2026-12-04 收藏线路与远端选线重评更新合并验收

- **目的与入口** 将 `1191b87` 收藏线路功能与 `origin/master` 的 `efac29b` 合并，保留远端塔位编辑、走廊成员、筛选及可信重评保存逻辑。入口为 `tests/test_route_favorites.py`、`tests/test_routing_reevaluation.py`、`tests/test_routing_workspace.py` 以及前端选线/收藏浏览器测试。
- **配置与输出** Conda `torch311`、CPU、小型确定性场景和临时 SQLite；浏览器使用 Chrome 隔离夹具。无正式搜索产物，验收后清理本次临时目录。
- **实现** 收藏同时进入选线、重新评价及普通另存的服务端快照，保留重评专用参数；前端当前编辑配置包含收藏，并在收藏改变后使旧评价失效。冲突处同时保留收藏按钮与远端详情卡操作、重评入口及错误信息。修正重评回调的 TypeScript 可选字段收窄。
- **结果** 后台三组共 32 passed；选线 `test:routing`、生产构建和收藏浏览器回归通过。额外复核 Jobs 的选线和重评以及普通另存入口均使用服务端收藏快照。相关提交为本条记录所在合并提交；状态 **有效**。
- **过期文件核对** 只清理本次 pytest 临时目录，不涉及用户文件、原始数据或已有实验产物。

## 2026-12-04 收藏线路与楼群禁跨区的联合验收

- **目标与版本** 在已验收的 `0e92585` 上合并远端 `89eb017`。检查同一条线路在搜索、重评、保存及重开时使用的楼群、共享电力线和收藏是否一致。相关提交为本条所在合并提交。
- **配置与入口** 在协作场景副本上运行 `real_workflow.py`、`review.py`、`browser.mjs` 和 `review_browser.mjs`。两次搜索固定种子 123、种群 40、迭代 8 代。对照结果、接口返回、浏览器截图与测试日志位于 `outputs/validation/master-merge-20261204/`。
- **实景复验** 确认第 16 片楼群前，3 条可行线路均穿过该片楼群，最短 320.0 m；确认后得到 1 条 347.6 m 的可行线路，档段和塔基均避开了禁区。存在收藏时，浏览器按当前约束重评 2 条历史线路并另存，重开案例能恢复收藏和全部 5 个目标。显式指定过期的楼群或共享线路版本时，接口返回 409。
- **修复** 收藏只替换任务中的既有线路几何。省略的约束版本继续取场景当前选择，按机器资源补全的计算设备及线程数保持原提交口径。重评返回实际使用的约束和共享线图层。重开时按收藏编号和网格识别同一条收藏，避免前后端投影约 3 纳米的差异误报待重评。
- **回归与状态** 后端按不同用例合计 1,484 项通过。主回归 1,470 项，显存恢复后按原配置运行的 CUDA 专项 10 项，独立 PostgreSQL 另覆盖主回归中跳过的 4 项。缺少旧苍南场景和历史 R3 规则的 4 项按条件跳过。前端生产构建、7 组测试、收藏和面板两组浏览器用例，以及地图预览、重评、另存与重开均通过。助手说明与同步测试 103 项通过。状态 **有效**。

## 2026-12-04 收藏线路在原详情卡内两步删除

| 字段 | 内容 |
| --- | --- |
| 记录日期 | 2026-12-04 |
| 实验名 | 收藏线路原卡收藏与两步删除验收 |
| 目的 | 收藏后不新增弹窗，原卡按钮按「收藏线路 → 删除收藏点 → 确认删除 → 收藏线路」切换 |
| 入口 | `frontend/tests/route_favorites_browser.mjs`，前端 build、test:routing |
| 关键配置 | Chrome 隔离测试页面与模拟 API；直接使用实际收藏操作组件及选线控制器；不运行搜索 |
| 输出目录 | 无正式算法产物；浏览器临时 profile 在测试后清理 |
| 主要结果 | 浏览器回归通过：收藏后不自动选中独立收藏详情；首次删除不写库，支持取消，失败保留收藏和确认状态，成功恢复收藏按钮；原刷新、清空、重复保存及跨场景旧响应回归仍通过。前端生产构建与 test:routing 通过。独立收藏弹窗已移除，候选仍在时点收藏线打开原线路卡；清空候选后收藏列表在左侧内联管理。 |
| 相关提交 | 本条记录所在提交 |
| 状态 | 有效 |

过期文件核对：本次没有被替代的权威文档或待删除的正式产物，浏览器测试临时 profile 已清理。

## 2026-12-04 线路取消收藏按钮文案

- **目的、入口与配置** 将线路详情卡和左侧收藏列表的「删除收藏点」「确认删除」改为「取消收藏」「确认取消」，处理中显示「取消中…」。只修改选线收藏文案、已有测试断言与助手说明，收藏存储和候选保留逻辑不变。
- **验证与输出** `npm --prefix frontend run build` 通过，`git diff --check` 通过；无算法实验或新增产物。
- **相关提交与状态** 本条记录所在提交，状态 **有效**。核对后没有过期文件需要清理。

## 2026-12-04 优化入口自动保存、选址取消与选线参数精简

| 字段 | 内容 |
| --- | --- |
| 记录日期 | 2026-12-04 |
| 实验名 | 选线自动发布土地草稿与优化交互验收 |
| 目的 | 选线开始前自动保存土地修改；选址可取消优化；新界面选线固定 FM 自动选择并移除 CD-RL/CD-QL 控件及执行说明长文本 |
| 入口 | `frontend/tests/route_favorites_browser.mjs`、前端 build/test:routing；`tests/test_v0_plugins.py`、`tests/test_routing_config.py` |
| 关键配置 | Conda torch311，CPU 确定性测试；Chrome 隔离夹具与模拟发布/提交请求；不运行正式优化实验。仅界面新搜索通过 searchTask 规范化模式和机制，通用任务及历史读取保留原契约 |
| 输出目录 | 无正式算法产物；本次 pytest 和浏览器临时目录在验收后清理 |
| 主要结果 | 前端构建、选线测试及浏览器回归通过：保存失败不提交、保存未完成不提前提交、保存成功才启动，以及移除控件/文字与收藏回归。Jobs 取消和配置回归共 35 passed。选址取消调用现有 Jobs API，防止迟到取消响应覆盖其他任务；取消中不提前解锁或清除旧方案。 |
| 相关提交 | 本条记录所在提交 |
| 状态 | 有效 |

过期文件核对：没有被替代的权威文档或正式产物，仅清除本轮 pytest 临时目录及浏览器隔离 profile，保留用户未跟踪文件和原始数据。

## 2026-12-04 线路取消收藏与楼群工作区的发布验收

- **目的与版本** 将本地 `0a010bf` 与 GitHub 的 `a43c66d` 合并。在详情卡接入两步取消收藏，同时保留楼群复核、共享电力线和历史重评使用的约束。相关提交为本条所在合并提交。
- **入口和输出** 在独立工作区使用 Conda `torch311`、Node 22、临时 SQLite 和协作场景副本。浏览器用例为 `frontend/tests/route_favorites_browser.mjs` 及 `outputs/validation/github-master-publish-20261204/` 下的 `unfavorite_browser.mjs`、`browser.mjs` 和 `review_browser.mjs`。该目录保存测试日志、实景截图及对照结果。
- **实景验收** 点选收藏线回到原候选详情卡。首次点「取消收藏」进入确认，退出确认保留收藏，再次确认后移除收藏，候选线路及案例存档均保留。清空候选后仍可从选线栏管理收藏。楼群预览、确认和撤销正常；按当前楼群、共享电力线和收藏重评两条历史线路后，另存与刷新重开保留五个目标。前端生产构建、7 组前端测试和两个浏览器测试入口通过。
- **回归与状态** 完整 pytest、独立 CUDA 显存用例和临时 PostgreSQL 共通过 1,484 个不同用例；两项旧苍南场景用例和两项历史 R3 规则用例按条件跳过。本机模型网关对新增的 `routing_unfavorite_explain` 用例返回了界面上的两个按钮名称，未生成编辑提案。结果见 `suite.xml`、`memory.xml`、`database.log`、`unfavorite-browser.json` 和 `agent/results.tsv`。状态 **有效**。

## 2026-12-04 人工选线修改的持久化

- **目的** 塔位删除、恢复初始几何和整线删除可保存；重新评价成功后把完整线路报告写入实验目录的 `routes_edited.json`，不覆盖原始选线文件。地图、详情、筛选、收藏、导出和另存使用这份最新报告。人工调整不重算 Pareto。
- **入口** `experiments/routing_edited_store.py`、`plugins/routing_reevaluation_plugin.py`、线路详情卡。没有新的优化实验。
- **主要结果** 未运行自动化测试、浏览器测试或构建。等待用户自行验证。状态 **有效**。
- **相关提交** 本条记录所在提交。

## 2026-12-04 本地保存导出与走廊窗口改动审查

- **目的和入口** 检查统一另存、CSV/PNG、全部走廊筛选快照、工程参数默认值与窗口切换。入口为相关 pytest、frontend 的 test:problem-snapshot、test:routing、生产构建及 tests/saved_workspace_browser.mjs；浏览器为 Edge，Vite 使用本地 5187 端口。
- **修正** 概览标题汇总各组保留数；旧全局筛选快照迁移到独立走廊时保留未访问组条件和排序；保存排序对象脱离实时状态；PNG 图例对应走廊颜色和条数；更新过期文件入口断言、Windows UTF-8 测试读取与权威文档、助手知识。
- **验证和产物** 相关后端与配置、助手测试共 74 项通过，两组前端脚本、生产构建、浏览器导入回退/手动拖动/条件迁移/CSV/PNG 用例通过，git diff --check 通过。未运行新的优化实验，无正式算法输出目录。
- **相关提交与状态** 本条记录所在提交。状态 **有效**。既有 hub 模型缓存与历史 .tmp-tower/.tmp-old-map 调试文件不属于本次改动，未删除或纳入发布。

## 2026-12-04 自动保存优化交互与远端共享约束合并

- **目的与入口** 合并 `4786003` 与远端 `9e64cf0`，保留选线土地草稿自动保存、选址取消优化、FM 自动模式及精简控件，同时保留远端楼群、共享电力线、三目标和线路重评实现。
- **配置与输出** torch311 CPU 确定性测试；Chrome 隔离浏览器夹具；不运行正式搜索，无正式算法产物。临时 pytest 目录验收后清理。
- **结果** 前端 build、test:routing、收藏及自动保存浏览器回归通过；`tests/test_route_favorites.py`、`tests/test_routing_config.py`、`tests/test_v0_plugins.py` 共 40 passed。浏览器夹具按新共享电力线范围刷新流程等待数据就绪。土地保存后重新读取楼群状态，需复核时不使用过期快照启动任务。
- **相关提交与状态** 本条记录所在合并提交；状态 **有效**。核对无过期权威文档或正式产物需要清理，仅移除本次临时测试目录。

## 2026-12-04 数据入口命名与选线设备布局

- **目的与实现** 原「准备当前场景数据」只改名为「数据有效性检查」，继续调用原重建任务。选线随机种子控件移除，新界面搜索使用插件默认 seed，历史读取和通用任务保留原 seed。CPU/GPU「计算设备」下拉放在算法参数折叠区外并位于其前。
- **入口与配置** 前端 build、test:routing 和 `frontend/tests/route_favorites_browser.mjs`，Chrome 隔离夹具；不运行正式优化、不改系统设置，无算法产物。
- **结果** 构建、选线测试、浏览器回归通过。核对默认 seed 与历史 seed 分离、随机种子隐藏、设备控件位于折叠区外且在其前；原收藏和自动发布交互仍通过。
- **相关提交与状态** 本条记录所在提交；状态 **有效**。无过期文档或正式产物需删除，测试临时 profile 已由夹具清理。

## 2026-12-04 完整筛选工作区与最新 master 合并验收

- **目的和版本** 合并本地 f5953b9 与远端 bb420f8。保留统一案例/CSV/PNG、全部走廊快照与最后焦点、独立筛选、默认工程约束和右侧窗口锚点，并接入远端土地草稿自动保存、选址取消优化与精简控件。助手说明冲突合并双方有效口径，实验记录保留双方条目。
- **入口与配置** Conda torch311 运行 test_filter_cases、test_project_config、test_routing_config、test_agent_sync、test_routing_agent、test_route_favorites、test_v0_plugins；前端运行 build、test:routing、test:problem-snapshot。Edge 隔离浏览器通过本地 Vite 5187 运行 saved_workspace_browser 与 route_favorites_browser，校验失败保存不启动、成功保存后才启动及导入回退靠右。
- **结果与输出** 后端相关用例 89 passed；前端两组回归、生产构建、两个浏览器入口与差异检查通过。不运行正式优化，无新增算法输出目录。模型缓存及历史临时调试文件未纳入提交。
- **相关提交与状态** 本条记录所在合并提交，状态 **有效**。

## 2026-12-04 设备布局改名与远端候选快照合并验收

- **目的与入口** 合并本地 `7bffc63` 与远端 `2fbc175`，保留数据入口更名、选线隐藏随机种子并使用默认值、CPU/GPU 控件前移，以及远端完整候选快照和走廊筛选更新。
- **验证与输出** 前端 `build`、`test:routing`、`git diff --check` 通过；只解决助手说明和实验记录冲突，无正式算法产物，无需清理过期文件。
- **相关提交与状态** 本条记录所在合并提交；状态 **有效**。

## 2026-12-05 选址框选与重评记录验收

- **目的与入口** 验证优化提交后收起工作栏、框选方案琥珀色高亮、结果面板的重评范围，以及同步单点评价和异步选定方案重评的持久化。入口为 `tests/test_scene_compute.py`、前端 `test:problem-snapshot`、`test:routing`、`build` 和 `frontend/tests/site_review_browser.mjs`。
- **配置与输出** torch311 CPU 隔离场景，两个站址分别走坐标变更和带新禁区的选定重评。Edge 隔离夹具使用本机 Vite 5199。正式结果记录为来源实验内的 `site_poses_edited.json`。验收使用临时目录，无正式算法产物。
- **结果** 浏览器恢复已保存结果，显示正确的待重评数量，框选只高亮和提交选定站址。后端从 artifact 接口读回两条完整记录及各自评价上下文，旧版本请求被拒绝，原始方案表保持原样。前端两组回归与生产构建通过。扩展后端回归 63 项通过，现有选线路线报告对 Pareto 标记的断言失败；Windows 无符号链接权限的目录清理用例被排除。
- **临时文件** `.tmp-pytest-site-review`、`.tmp-site-review-edge`、`frontend/.tmp-site-review-openapi.json` 和 `frontend/.tmp-site-review-generated.ts` 仅为本轮测试或 OpenAPI 生成中间文件，验收后清除。
- **相关提交与状态** 本条记录所在提交。状态 **有效**。

## 2026-12-05 选址待重评弹窗、地图保留和导出验收

- **目的与入口** 核对移动、框选、全部待评和失败重试四条路径，以及 CSV 和正式另存。入口为 `frontend/tests/site_review_browser.mjs`、`test:problem-snapshot`、`test:routing`、`build` 和 torch311 下的 `tests/test_scene_compute.py`、`tests/test_filter_cases.py`、`tests/test_agent_sync.py`。
- **配置与结果** 隔离 Edge 使用本机 Vite 5199 和两候选测试场景。绘制禁区后自动弹窗并将两项标为待评；选择失败项、切换选中方案和成功重评验证了待评与失败颜色、方案保留和配色恢复。CSV 保留待评坐标及空指标，正式另存拦截未完成评价。浏览器、前端两组回归和生产构建通过，后端 29 项通过，覆盖真实评价记录写入和案例读取。
- **输出与提交** 未使用正式场景或产生正式算法输出。浏览器夹具已清除测试配置。相关提交为本条记录所在提交，状态 **有效**。

## 2026-12-05 框选重评完成后清除选择

- **目的与入口** 用 `frontend/tests/site_review_browser.mjs` 和 `test:problem-snapshot` 核对选中方案重评结束时的选择状态。
- **结果** 隔离 Edge 测试通过。失败时保留框选，其他重评入口完成后也保留框选；「重评所选方案」成功并应用结果后，清除本次框选和地图高亮。无正式算法产物。
- **相关提交与状态** 本条记录所在提交，状态 **有效**。

## 2026-12-05 框选重评方案工具栏显隐验收

- **入口与结果** `test:problem-snapshot` 和隔离 Edge 的 `frontend/tests/site_review_browser.mjs` 通过。核对「框选重评方案」入口名称、点击开关、关窗取消高亮，以及绘制禁区自动打开弹窗时入口同步高亮。无正式算法产物。
- **相关提交与状态** 本条记录所在提交，状态 **有效**。

## 2026-12-05 全部待评方案重评结束后关闭弹窗

- **入口与结果** `test:problem-snapshot` 通过。核对「重评全部待评方案」成功应用后关闭弹窗；失败、取消和过期结果保留弹窗。无正式算法产物。
- **相关提交与状态** 本条记录所在提交，状态 **有效**。

## 2026-12-05 框选弹窗按钮合并

- **入口与结果** 隔离 Edge 的 `frontend/tests/site_review_browser.mjs` 复测通过。核对完成框选后按钮显示「清除框选」，选中方案重评成功后恢复「框选重评方案」。首次运行在绘制禁区的夹具步骤未通过。无正式算法产物。
- **相关提交与状态** 本条记录所在提交，状态 **有效**。

## 2026-12-05 待评站址配色统一

- **入口与结果** `test:problem-snapshot` 通过，验证待评填色独立于是否框选。地图用加粗描边标记框选，失败站址保留玫红色。无正式算法产物。
- **相关提交与状态** 本条记录所在提交，状态 **有效**。

## 2026-12-05 待重评与评价失败站址统一为玫红色

- **入口与结果** `test:problem-snapshot` 通过。地图中两种状态共用玫红色填充和描边，框选由描边粗细区分。无正式算法产物。
- **相关提交与状态** 本条记录所在提交，状态 **有效**。

## 2026-12-05 无待评时禁用框选重评

- **入口与结果** `test:problem-snapshot` 通过，隔离 Edge 的 `frontend/tests/site_review_browser.mjs` 复测通过。核对有待评时入口可用，全部评价完成后工具栏置灰，已选框仍可清除。首次运行在绘制禁区的夹具步骤未通过。无正式算法产物。
- **相关提交与状态** 本条记录所在提交，状态 **有效**。

## 2026-12-05 恢复选址左栏重新评价旧方案入口

- **入口与结果** `test:problem-snapshot` 通过。选址左栏和重评弹窗共用全部待评方案重评流程，左栏展开且存在待评方案时显示原按钮。无正式算法产物。
- **相关提交与状态** 本条记录所在提交，状态 **有效**。

## 2026-12-05 恢复选址导出与另存的原评价校验

- **入口与结果** `test:problem-snapshot` 和隔离 Edge 的 `frontend/tests/site_review_browser.mjs` 通过。验证 CSV、PNG 与另存共用评价完整性校验，并在评价完成后生成 CSV。首次浏览器运行因真实下载超时，夹具改为捕获导出 Blob 后复测通过。无正式算法产物。
- **相关提交与状态** 本条记录所在提交，状态 **有效**。

## 2026-12-05 选址重评的状态隔离与案例回读验收

- **目的** 验证公共约束变化后仍能单点评价，失败项计数和重开工作区的归属一致，旧案例与手动站址在真实结果记录中可正确回读。
- **前端入口** `frontend` 的生产构建、`test:problem-snapshot`、`test:routing` 通过。本机 Vite 与隔离 Edge 运行 `frontend/tests/site_review_browser.mjs` 和 `frontend/tests/saved_workspace_browser.mjs` 通过，覆盖带新禁区的单站址请求、跨案例恢复、框选、失败重试、另存与导出校验。
- **后端入口与配置** torch311 下运行 `tests/test_scene_compute.py`、`tests/test_v0_experiments.py`、`tests/test_filter_cases.py`、`tests/test_agent_analysis.py`、`tests/test_routing_reevaluation.py` 和 `tests/test_auto_result_retention.py`。选址使用隔离 CPU 场景，检查即时与后台评价写入的位姿、原始指标、场景归属与拒绝错场景后的文件内容。
- **结果与输出** 56 项通过，2 项在相同环境的 GitHub 基线 `75be5ae` 上也失败。选线测试对第三条线路的 Pareto 标记期望为真，实际为假。自动清理测试在准备目录符号链接时缺少 Windows 权限。验收使用临时目录，无正式算法产物。
- **相关提交与状态** 本条记录所在提交，状态 **有效**。

## 2026-12-05 移除选址地图框选重评

- **目的与入口** 精简重评弹窗，保留全部待评重评和详情卡失败重试。运行前端生产构建、`test:problem-snapshot`、`frontend/tests/site_review_browser.mjs` 与 `frontend/tests/saved_workspace_browser.mjs`。
- **配置与结果** 本机 Vite、隔离 Edge 测试场景。验证编辑栏已移除框选重评，绘制禁区后弹窗只有一个重评操作，坐标修改只评价单站址。失败项重试、地图配色、案例重开、CSV 与 PNG 回归通过。首次界面断言误计了详情卡按钮，限定弹窗范围后通过。验收仅使用临时浏览器配置，无正式实验产物。
- **相关提交与状态** 本条记录所在提交，状态 **有效**。

## 2026-12-05 左栏批量重评入口按公共约束显隐

- **目的与入口** 验证选址与选线的左侧配置栏仅对公共约束或共享场景数据引起的待评提供「重新评价旧方案」。运行前端生产构建、`test:problem-snapshot`、`test:routing` 和 `frontend/tests/site_review_browser.mjs`。
- **配置与结果** 本机 Vite 和隔离 Edge。画禁区后展开选址左栏可以重评旧方案；全部方案评价完成，再移动单个站址并模拟请求失败，详情卡可重试，左栏无批量按钮。选线控件回归确认左栏按钮使用公共约束待评标志。浏览器断言改为等失败状态渲染后读取，复测通过。无正式算法产物。
- **相关提交与状态** 本条记录所在提交，状态 **有效**。

## 2026-12-04 协作小场景选线耗时诊断

- **现场与版本** 以 `9e64cf0` 的正式选线入口复查 Job `5c5d0ef8-8e98-4a85-95c7-a935db8b5ad0`。任务于 16:48:34 提交，约 0.55 秒后已写出场景快照和解析配置。17:32:42 仍在演化，已完成 6/24 代。图幅为 1,800 × 1,800，端点直距 1,424.66 m，PILOT 张量搜索为 1,536 个体、24 代、种子 123、16 个 CPU 线程。快照带有 23 片楼群、48 个边界环、8,806 个边界坐标和 3 条共享架空线。任务启用 CTX-QL、10 m 塔基控制半径和 10 m 建筑净距后筛。
- **实验入口** `outputs/validation/small-routing-slowdown-20261204/probe.py` 对冻结的任务输入校验哈希，调用正式的 `problem_from_snapshot` 与 `routing_search`。在另一张 RTX 4090 上，四组均以 32 个体、4 代、同一随机种子及设备串行运行。场景、端点、工程参数和搜索机制一致，分别切换楼群与共享架空线。下表计时包括搜索及最终 CPU 复核，场景准备另计，各组为 0.50–0.54 秒。

| 楼群数 | 共享架空线数 | 搜索与复核（s） | 正式评价线路数 |
| ---: | ---: | ---: | ---: |
| 0 | 0 | 5.85 | 1,606 |
| 0 | 3 | 10.98 | 1,470 |
| 23 | 0 | 52.76 | 314 |
| 23 | 3 | 76.79 | 579 |

- **原因** 楼群同时进入塔基禁建与档段禁跨。PILOT 修复塔位时在附近逐圈试探，张量预筛把可能触及边界的塔位、档段交给 CPU 精确检查。当前标量检查依次访问楼群多边形。保留三条线时，开启楼群使子代生成与修复从 6.41 s 增至 47.68 s，全局补充候选从 1.74 s 增至 23.18 s，两阶段占新增时间的 95.3%。同一次回放的 958 个定时栈样本中，621 个落在精确塔位投影调用链。四组正式评价次数随可行域与搜索轨迹变化。
- **固定几何复核** `fixed_geometry.py` 在相同端点走廊内给两组输入完全相同的 2,048 个塔位和 2,048 个档段。保留三条共享线时，启用楼群后，塔位转 CPU 精查从 117 个增至 971 个，档段从 0 个增至 1,783 个。CUDA 上三次计时的中位数分别为 19.0 → 178.0 ms、0.49 → 119.6 ms。共享线本身也增加了塔基避让和档段交叉计算。
- **现场预算对照与范围** 沿用现场 1,536 × 24 及全部其余参数，仅在离线副本关闭楼群，搜索于 83.12 s 完成前四代，293.26 s 完成全部 24 代及最终 CPU 复核。约 7 倍的配对值来自上表同卡的 32 × 4 实验。现场观测截至 17:32:42，各项搜索计时均止于复核，结果写入与地形精修另计。产物与核验脚本位于上述目录的 `diagnosis.json`、`verify_evidence.py`。状态 **有效**。

## 2026-12-04 新建场景报错与楼群重建复核

- **目的与配置** 在独立 FastAPI 和 Vite 实例复现坐标建场景、重复提交和重建后的选线行为。使用 `torch311`、Node 22、独立 SQLite 和场景目录，分割用 CPU。主仓回归使用第二张 GPU，正式选线任务继续使用第一张 GPU。
- **现场与复现** 本机 8010 本次启动后接受的 7 个任务中没有 `site.build_scene`，现场报错无法归到具体任务。隔离实例复现了相同空间参数换名导致原始包冲突、重建覆盖已保存名称、表单接受超精度坐标后服务端返回 422，以及编辑参数提交被拒后重试会用错配置。旧版重建一个已确认楼群的 384 米场景后，选择版本消失，也没有待复核提示。
- **真实输入验收** 浏览器以苍南中心 `27.501662, 120.194639` 建立全新 336 米场景，实际下载影像、提取道路、裁剪高程、分割用地并发布，在 41.6 秒后自动打开该场景。地图框选回填偶数边长，定位校验和入队拒绝均在弹窗显示。杭州样点使用默认温州 DEM，任务从 31.19 秒后出现英文裁剪错误改为 0.27 秒内提示覆盖不足。失败场景边长为 128 米，改成 192 米的新请求被拒后，「重试」仍提交原来的 128 米。
- **楼群与数据包** 真实 384 米样区有 3 片候选，确认其中一片再以不同名称重建，四文件 QA 通过且原显示名保留。选线在复核前返回 409，重新确认后提交成功，CPU 小规模选线绑定该禁区并完成。损坏的道路要素、含缺测值或非有限值的高程像元均由数据校验拒绝。
- **入口与结果** `tests/test_coordinate_scene.py`、`tests/test_building_clusters.py`、`masking_pipeline/tests/` 及 `frontend/src/map/` 的回归覆盖上述场景。主仓含独立显存和 PostgreSQL 回归共 1,480 项通过，另有 33 项掩膜流水线用例通过。11 项双 GPU 用例、2 项旧场景用例和 2 项历史规则用例按环境跳过。前端生产构建、地图与选线测试及 Chromium 实测通过。土地发布顺序测试保留耗时日志，直接断言发布先于评分及评分结果，消除按 50 毫秒整值判断产生的偶发误报。
- **产物与状态** 验收脚本、构建日志、JUnit 报告和浏览器结果保存在 `outputs/validation/coordinate-build-20261204/`，汇总为 `verification.json`。相关提交为本条所在提交，状态 **有效**。

## 2026-12-04 协作场景楼群几何查询加速原型

- **目的与入口** 沿用「协作小场景选线耗时诊断」中冻结的任务输入测试按任务建立的空间索引。实验目录为 `outputs/validation/small-routing-slowdown-20261204/indexed-geometry/`。`replay.py` 调正式选线入口，`first_generation.py` 从相同任务配置观察首代结束事件。Conda `torch311`、同一张 RTX 4090、16 个 CPU 线程、种子 123，保留全部 23 片楼群、3 条共享架空线及工程参数。原型只接入离线对照进程。
- **几何口径** `geometry_prototype.py` 为禁落塔几何与禁跨多边形分别建立 STRtree。塔基用已有编译内核判定圆内障碍和高程缺测，再批量对附近原始多边形和既有线求真实距离。档段用原始多边形判精确相交，CPU 补充参考线也复用禁跨索引。孔洞、接触、塔基半径、既有线交叉目标及最终 CPU 复核沿用建模规格。`coverage_guard.py` 在建索引阶段核实栅格预筛覆盖原始禁区，补全漏掉部分的包围盒，并让线路评价的塔基包围盒计入原有距离容差。

| 计时范围 | 原版（s） | 含覆盖检查的原型（s） | 结果对照 |
| --- | ---: | ---: | --- |
| 原端点，1,536 个体，配置 24 代，计入初始化并在第 1 代结束时停止 | 1733.55 | 53.12 / 66.69 | 12,938 条评价记录的有序塔位、目标和约束违反量一致 |
| 原端点，32 个体、4 代，重复两次 | 76.21 / 78.80 | 29.96 / 30.45 | 各评价 579 次，202 条不同线路，双方均有 0 条可行线 |
| 同图另选一段经原评价器确认可行的 450 m 走廊，32 个体、4 代 | 14.63 | 11.34 | 899 条不同线路中 879 条可行，57 条在帕累托前沿，合并相似线路后 16 条代表线路一致 |

- **耗时与范围** 小预算计时包含搜索及最终 CPU 复核，原端点两次中位耗时缩短 61.0%。子代生成与修复从 48.19 s 降至 7.36 s，全局补充候选从 23.29 s 降至 16.12 s。正式配置首代在原版前后各测一次原型，按原型中位耗时计算的速比为 28.94 倍。两种配置分别计时，完整 24 代总耗时及发布后处理仍须单独验收。
- **边界验证** `geometry_check.py` 在 CPU 和 CUDA 与独立标量评价器对照。实景中 2,048 个塔位、2,048 个档段的判定全部一致。160 个待修复塔位中 102 个被移动，输出坐标全部一致。CUDA 的三项批量耗时中位数依次为 192.9 → 8.6 ms、126.4 → 33.7 ms 和 1591.4 → 80.6 ms。另核对 16 个塔基和 15 个档段边界输入，覆盖孔洞、边线与顶点接触、既有线、极窄区及档距阈值。人工构造的极窄多边形在原栅格中完全缺失，原线路评价也会遗漏刚落在距离容差内的一座塔。原型的两项判断与标量公式一致，实景的 23 片楼群经覆盖验证共需补 0 格。
- **回归与状态** `test_prototype.py` 在测试任务中注入原型后运行仓库中 3 组几何与评价用例。单 GPU 环境通过 41 项，双 GPU 专项跳过 1 项。CPU 环境通过 31 项，跳过 11 项 CUDA 用例。`verify.py` 校对各对照输出，汇总为 `verified.json`。基线搜索实现见 `70e971e`，实验记录为本条所在提交，状态 **有效**。

## 2026-12-04 协作选线空间索引正式接入与完整 24 代验收

- **目的与入口** 验证正式求解器在楼群密集的小场景上能否将搜索及最终 CPU 复核耗时至少减半，并核对每次评价和发布结果。实验目录为 `outputs/validation/route-zone-integration-20261204/`。`replay_full.py` 从冻结快照构建任务，调用正式搜索、报告、净距后筛和发布流程。`verify_release.py` 比对两次运行，`confirm_all.py` 汇总验收。几何定义见 `markdown/MODELING_MODULE_SUMMARY.md` 的「经确认的楼群禁跨区」。
- **对照条件** 原版取自 `b0250d1`。原版和新版分别从独立检出在同一张物理 RTX 4090（编号 1）上串行运行。两边使用 Conda `torch311`、16 个 CPU 线程、float64、种子 123 和相同的 CTX-QL 配置。冻结的 1,800 × 1,800 米场景含 23 片楼群和 3 条架空线，原端点直线距离约 1,425 米，最大档距 200 米，塔基半径 10 米，建筑净距后筛 10 米。两个小预算对照分别在物理卡 0 上串行运行，450 米走廊沿用上条实验冻结的局部坐标。

| 场景和预算 | 原版搜索及复核（s） | 新版搜索及复核（s） | 搜索耗时减少 | 原版至发布（s） | 新版至发布（s） |
| --- | ---: | ---: | ---: | ---: | ---: |
| 原端点，1,536 个体、24 代 | 4,387.64 | 807.16 | 81.6% | 4,392.97 | 818.15 |
| 原端点，32 个体、4 代 | 75.55 | 24.79 | 67.2% | 76.27 | 25.50 |
| 同图 450 米走廊，32 个体、4 代 | 14.07 | 12.25 | 12.9% | 18.27 | 14.91 |

- **轨迹与发布** 两版 24 代的 102,270 次评价，按原顺序比对了塔位、目标、各项约束违反量和总违反量的二进制摘要。21,020 条不同线路的归档及首次评价位置一致，其中 18,319 条可行、11 条在帕累托前沿、7 条为发布代表。线路报告、完整前沿、两份 CSV、分组和推荐文件逐字节一致。发布计时从开始复制冻结输入到结果写完并发布，包含上下文、后处理和记录摘要。排队和浏览器渲染在计时区间外。原端点小预算的 579 次评价、202 条不同线路及空前沿也一致。
- **净距复核** 用独立 CPU 公式按原始 1 米建筑栅格复算完整场景全部可行线路，涉及 16,264 个不同塔位。各线路最小建筑净距的最大值为 1.0383 米，两版 10 米后筛均为 0 条。450 米走廊有 879 条可行线、57 条原始前沿线、16 条发布代表。786 条达到 10 米，净距前沿有 53 条，地形微调和分组后最终展示的 4 条方案及塔位一致。该走廊 61 份不同的线路几何另行复算了实际净距。
- **耗时组成** 在完整同卡对照中，初始种群扩展从 770.06 s 降至 50.44 s，子代生成与修复从 2,989.99 s 降至 363.70 s，全局补充搜索从 584.88 s 降至 339.67 s。新版首次构建楼群距离场用时 0.163 s，两棵矢量索引用时约 0.0002 s。PyTorch 峰值显存分配从 280.8 MiB 变为 277.7 MiB。
- **用户原任务复验** 用户提交的任务 `5c5d0ef8-8e98-4a85-95c7-a935db8b5ad0` 在物理卡 0 上完成后，用同一卡回放新版。原任务记录的搜索及复核为 7,858.26 s，新版为 508.88 s，新版至发布为 509.83 s。六份方案文件与用户原件逐字节一致，结果见 `verified-live.json`。
- **几何回归** `geometry_check.py` 用相同的 2,048 个塔位、2,048 个档段和 160 个待修复塔位对照原版与正式实现。CPU 与 CUDA 各自的判定和修复坐标全部一致，其中 102 个塔位发生移动。CUDA 预热后三次计时的中位数分别从 176.3、119.9、1,491.3 ms 降至 6.9、32.9、64.9 ms。新增回归以独立标量公式核对孔洞、相切、重叠和极窄多边形，并覆盖缺少距离场时的既有线、跨任务隔离和双卡候选顺序。
- **回归与状态** 单卡全库通过 1,481 项，双卡专项通过 49 项，临时 PostgreSQL 数据库组通过 8 项。合并各环境后有 1,497 个不同用例通过，4 项旧苍南数据和历史 R3 规则用例按条件跳过。前端 `npm --prefix frontend run test:routing` 通过。实验汇总为 `verified.json`，基线为 `b0250d1`，正式实现为本条所在提交，状态 **有效**。

## 2026-12-04 协作选线楼群耗时复测与档段扩展提前检查

- **目的与入口** 对照当前求解器在同一场景启用楼群前后的耗时，并检验提前检查档段扩展对速度和搜索轨迹的影响。软件版本为 `fbd04da`。入口和产物位于 `outputs/validation/route-zone-headroom-20261204/`，包括 `paired.py`、`screen_audit.py`、`prototype.py` 和 `verify.py`。
- **配对条件** 沿用上条实验的冻结地图、原端点、三条架空线、种子 123 和 CTX-QL。小预算为 32 个体、4 代。在物理 GPU 1（RTX 4090）及 16 个 CPU 线程上串行运行。每种条件先预热一次，再按交错顺序各计时两次，记录从搜索到最终 CPU 复核的中位数。
- **楼群开销** 关闭和开启 23 片楼群分别为 9.25 秒和 23.51 秒，开启时的耗时是关闭时的 2.54 倍。全局补线从 1.80 秒增至 12.13 秒，占增加时间的 72.5%。正式评价次数从 1,470 次降至 579 次。两组各自的重复运行归档一致。此前完整预算为 1,536 个体、24 代，新版两次带楼群回放中，子代生成与塔位修复、全局补线两阶段合计占搜索及复核的 87.1% 和 91.6%。
- **档段精查** 小预算启用楼群后，87,277 次全局搜索的档段扩展因包围盒可能触及禁跨区而进入精查。按相同档距、转角、塔位间距和落塔规则提前检查，78,021 次可直接判无效，与原判断逐条对照时误拒为 0。对剩下的 9,256 次扩展另做离线检查。本场景禁跨与禁落塔多边形集合相同，用 4 个圆覆盖档段并查询已有保守距离场，3,540 次可证明档段远离楼群，逐条对照原始几何时误判为 0。这项距离场检查仅作计数。
- **原型计时** 隔离进程只把现有档段扩展的必要条件移到多边形精查之前，运行相同的小预算搜索。当前求解器和原型的全局补线中位数分别为 12.67 秒和 8.24 秒，减少 35.0%。搜索及复核的中位数分别为 24.83 秒和 20.38 秒，减少 18.0%。其余 9,256 次仍走原有精查。
- **结果与范围** 原端点和同图 450 米走廊分别逐次比对 579 次、1,388 次评价，塔位、目标值、约束违反量和归档摘要全部一致。原端点小预算可行线路为 0，450 米走廊的 879 条可行线路、57 条前沿线路及 16 条代表线路一致。该检查顺序的计时范围为原端点小预算，正式求解器仍使用 `fbd04da` 的检查顺序。核验结果为 `verified.json`，本条所在提交记录实验，状态 **有效**。

## 2026-12-04 协作选线等价加速与独立工作进程验收

- **目的与入口** 在保持搜索预算、塔位修复规则及原始几何判定的条件下，加速带楼群和既有线的小场景。入口及产物在 `outputs/validation/routing-equivalent-20261204/`。`lane.py` 与 `replay.py` 从冻结快照调用正式求解和发布，`compare.py` 逐代比对，`archive_oracle.py` 独立复算归档，`worker_check.py` 通过实际 API 提交和下载。
- **配对条件** 基线为 `fbd04da`，在独立进程中与最终实现交错计时。原端点间距约 1,425 米，1,800 × 1,800 米场景含 23 片楼群和 3 条既有线。完整预算为 1,536 个体、24 代、种子 123、float64、16 个 CPU 线程，在同一块物理 RTX 4090（卡 1）串行运行。小预算为 32 个体、4 代，同卡对照使用卡 0。各条件预热后回放两次。下表给出搜索至 CPU 复核，至发布另含输入快照、建场、净距筛选和文件生成。

| 场景 | 原版搜索及复核，两次（s） | 新版搜索及复核，两次（s） | 中位耗时减少 | 至发布中位耗时，原版 → 新版（s） |
| --- | ---: | ---: | ---: | ---: |
| 原端点，完整预算 | 498.67 / 503.34 | 346.43 / 348.56 | 30.6% | 502.06 → 348.41 |
| 原端点，小预算 | 24.28 / 24.68 | 18.79 / 18.18 | 24.5% | 25.21 → 19.20 |
| 450 米走廊，小预算 | 9.50 / 9.10 | 8.77 / 8.86 | 5.2% | 11.76 → 11.07 |
| 原端点关闭楼群、保留既有线，小预算 | 10.14 / 9.81 | 9.27 / 9.41 | 6.3% | 10.79 → 10.06 |

- **耗时归因** 完整预算下，全局补线从 222.36 秒降至 135.28 秒，子代生成与塔位修复从 235.90 秒降至 178.60 秒。原版全局档段精查 1,471,810 次，正式版本 101,246 次。卡 0 独立分步对照，先提前检查档距、转角及落塔规则时用时 418.79 秒，再加入精确塔位修复优化后为 347.79 秒。回放前 8 个真实修复批次的 256,926 行输入，原修复中位用时 5.71–5.73 秒，仅接入空间索引为 6.83–6.84 秒，按坐标与半径的二进制位去重、精查并按顺序回填后为 0.64 秒。各行塔位逐位一致。卡 0 另测了提前检查加重复塔位复用、仍沿用逐几何扫描的版本，完整任务为 353.10 秒。
- **档段距离下界** 同卡完整预算逐对比较前两项与加入四圆后的搜索及复核耗时，单位为秒。350.64 → 346.43、349.95 → 348.56。保留四圆距离下界。完整任务中全局档段精查从 160,182 次降至 101,246 次。两种禁区相同的场景复用已有距离场，新增常驻内存为 0。两种禁区不同的 1,800 × 1,800 场景按需多用 12.36 MiB，实测额外构建用时 0.052 秒。原端点小预算的前两组增量计时方向不同，补做第三组，三组分别为 18.25 → 18.79、18.82 → 18.18、18.65 → 18.08 秒。
- **轨迹、净距与交叉** 完整 24 代 102,270 次评价的有序塔位、全部目标、各项约束违反量和预算逐一一致。21,020 条不同线路的归档和首次评价位置一致，18,319 条可行、11 条在帕累托前沿、7 条代表线路，六份发布方案文件及输入元数据逐字节一致。独立 CPU 检查了 67,091 个不同塔位和 100,146 个不同有向档段，逐条复算全部 21,020 条线路的可行性与既有线交叉次数。原始建筑栅格复算的最优塔基最小净距为 1.0383 米，10 米后筛通过 0 条。450 米正对照中，1,388 次评价、879 条可行线、57 条前沿线、16 条代表线均一致。786 条达到 10 米，最终展示的 4 条线路一致。三个种子 123、124、125 在 CPU 和单卡各自与原版逐次对照通过。
- **首次运行及资源** 为原版和新版分别使用空的 Numba 缓存，小预算原端点的首次搜索及复核为 35.83 秒和 33.38 秒，每项各测一次。两版完整任务的 PyTorch 峰值分配均为 277.7 MiB。完整任务耗时不含排队和浏览器渲染。
- **软件入口与回归** 在私有 Redis、SQLite、API 与独立工作进程中，通过 HTTP 提交 450 米走廊的经纬度端点。两版各评价 1,307 次，最终表 4 个方案编号和下载的六份结果文件逐字节一致。单卡全库通过 1,487 项，双卡专项通过 55 项，PostgreSQL 组通过 8 项。合并后 1,503 个不同用例通过，4 项数据或历史规则条件跳过。前端 `npm --prefix frontend run test:routing` 通过。核验汇总为 `verified.json`。基线为 `fbd04da`，实现为本条所在提交，状态 **有效**。

## 2026-12-05 协作选线塔位修复复用与批量禁跨判定

- **目的与入口** 缩短带楼群和既有线路的选线任务，并逐次核对搜索轨迹。基线为 `e695c35`。冻结输入、源文件指纹、计时和结果位于 `outputs/validation/routing-projection-reuse-20261204/`。`lane.py` 和 `replay.py` 调用正式搜索与发布，`compare.py` 对照各代评价与文件，`archive_oracle.py` 独立复算归档，`worker_check.py` 经 HTTP 提交和下载。
- **实验条件** 原端点相距约 1,425 米，场景为 1,800 × 1,800 米，含 23 片楼群、3 条既有线路。两版使用 float64、种子 123 和 16 个 CPU 线程。完整预算为 1,536 个体、24 代，小预算为 32 个体、4 代。完整条件在同一块 RTX 4090 上各回放两次，小预算条件也在同卡上各回放两次。计时从输入快照到发布，包含建场、搜索、CPU 复核、净距筛选与文件生成。进程启动、任务排队与浏览器渲染在计时范围之外。

| 工况 | 基线至发布，两次（秒） | 本版至发布，两次（秒） | 中位耗时减少 |
| --- | ---: | ---: | ---: |
| 原端点，完整预算 | 354.44 / 347.98 | 165.25 / 168.62 | 52.5% |
| 原端点，小预算 | 20.72 / 18.69 | 15.27 / 15.26 | 22.5% |
| 450 米走廊，小预算 | 11.77 / 10.91 | 11.16 / 10.00 | 6.7% |
| 原端点关闭楼群、保留既有线，小预算 | 10.00 / 10.18 | 9.45 / 9.84 | 4.4% |

- **耗时归因** 完整预算的搜索及 CPU 复核中位数从 350.21 秒降至 166.02 秒。其中子代生成和塔位修复从 179.69 秒降至 60.80 秒，全局搜索从 136.43 秒降至 84.23 秒。仅加入塔位复用和 CPU 批量修复时，一次完整任务至发布用时 295.46 秒。对 8 批真实塔位的 256,926 次修复请求，各轮从空的任务缓存开始，两次对照的中位数从 0.64 秒降至 0.15 秒，各坐标逐位相同。对 353,283 个归档档段逐批检查，原精确相交用时 4.16 秒，去重并用多边形查询批内档段索引用时 0.17 秒，触及禁区的 7,769 个档段逐项一致。
- **轨迹与几何** 两次完整对照的 102,270 次评价逐代逐行一致，涵盖有序塔位、各项目标、违例和阶段预算。归档首次出现顺序、18,319 条可行线、11 条原始前沿线、7 条代表线及六份发布方案文件均一致。独立复算全部 21,020 条不同线路的硬约束和既有线交叉次数，涉及 67,091 个唯一塔位和 100,146 个唯一有向档段。原端点可行路线中最优最小建筑净距为 1.0383 米，10 米筛选通过 0 条。450 米对照的 879 条可行线中有 786 条达到 10 米，按原规则最终展示 4 条。种子 123、124、125 在 CPU 和 GPU 上分别与同后端基线逐次一致。另一组带孔洞、重叠区域及亚像元窄带的几何中，1,368 次塔位修复的坐标和节点检查数与原逐圈算法一致，6,000 个档段正反向查询均与标量精查一致。
- **首次运行与资源** 使用各自的空 Numba 缓存，在同卡单测原端点小预算，各测一次。首次至发布从 37.14 秒降至 35.24 秒。完整预算下两版 PyTorch 峰值分配均为 277.7 MiB。
- **软件入口与回归** 通过私有 Redis、API 和独立工作进程提交 450 米走廊任务，1,307 次评价、最终表的 4 个方案编号和下载的六份文件均与基线一致。前端 `npm --prefix frontend run test:routing` 通过。首轮全仓回归使用 SQL_ASCII 临时数据库，四个 PostgreSQL 用例读取到字节状态值而失败。改用 UTF-8 后数据库专项 8 项通过，双 GPU 全仓复跑通过 1,510 项。另有 2 项苍南历史数据和 2 项历史 R3 规则测试按条件跳过。计时、文件摘要和复核结果汇总在 `verified.json`。实现为本条所在提交，状态 **有效**。

## 2026-12-05 选线塔位海拔、经纬度与整线绕行系数归档

- **目的与入口** 核对地图点击、编辑复评与后端案例读写是否指向同一线路和同一塔点。基线为 `1e941bc`。验收目录 `outputs/validation/routing-tower-metadata-20261205/` 中的 `verify.py` 用正式搜索及另存入口生成案例，`browser.cjs` 用 Chromium 操作实际地图、详情和文件菜单。
- **场景与条件** 使用协作场景的 1,800 × 1,800 米网格及约 450 米走廊，EPSG:32651，种子 123，CPU 张量后端，32 个体、4 代。同一输入分别读取 12 条发布线路、45 条完整 Pareto 线路、4 条筛选来源线路和各自的微调变体。所有线路的局部塔位、高程及优化目标与基线逐项相等。
- **坐标与海拔** 共核对 278 条点记录，包含不同输出集重复引用的点。用原网格仿射与独立反投影检查经纬度，最大平面差 1.52 × 10⁻⁹ 米。前端 SiteFrame 与后端经纬度最大差 5.69 × 10⁻¹⁴ 度，界面保留七位小数后的最大平面舍入差为 0.00675 米。使用 SciPy 对原 DEM 独立插值，海拔最大差 8.89 × 10⁻¹⁶ 米。按逐档水平距离独立复算 K，最大差 2.23 × 10⁻¹⁶。数值明细见 `verified.json` 与 `browser.json`。
- **真实编辑** 线路 1 的第 1 基塔由东经 120.4391028°、北纬 27.5352362° 移到东经 120.4391887°、北纬 27.5352719°。后端 DEM 海拔由 4.50029675 米变为 4.59203381 米，整线 K 由 1.00684246 变为 1.00692980。普通案例文件、复评任务和新浏览器导入的方案一致。编辑前的案例仍可独立读取。重启隔离 API 后，SQLite 中的复评结果与案例文件逐点一致。在界面按 K 筛选，4 条候选保留 3 条，另存并重开筛选案例。快照、保留线路和地图详情仍使用修改后的坐标、海拔和 K。记录见 `restart.json`。
- **回归与关联** 选线发布、复评、保存、历史数据、筛选、几何评价、插件与助手同步的后端用例共 136 项通过，两个历史 R3 用例因本机没有诊断规则文件而跳过。前端选线测试及生产构建通过。修订随本条记录提交。状态为有效。

## 2026-12-05 塔基地形读数与方案保存核对

- **目的与入口** 验证塔位卡显示当前控制圆的地形，以及拖动、重评、另存后逐塔数据的归属。基线为 `802c147`。验收脚本和输出在 `outputs/validation/routing-tower-flatness-20261205/`，`verify.py` 运行正式选线并独立复算，`browser.cjs` 操作实际地图、卡片和文件菜单。
- **场景与数值** 苍南场景网格为 1,800 × 1,800 米，塔基半径 10 米，CPU 张量搜索使用种子 123、32 个体和 4 代。发布文件含 12 条线路记录，完整前沿文件含 53 条原始、筛选和微调记录。对两份文件共 148 条塔位记录分别枚举与控制圆相交的格子，按原 DEM 极差和独立的全图坡度复算。两项最大差均为零。旧档补读与新报告一致，线路几何、各项目标和可行性与基线逐项一致。同一塔在多个产物中出现时分别计数。
- **显示与编辑** 线路 1 塔位 1 的海拔、高差和最大坡度起初为 4.50 米、0.27 米和 1.5°。拖动后原读数清空，结束编辑后更新为 4.59 米、0.61 米和 2.8°。普通另存后独立读取文件、重新打开浏览器，三项均一致。再按 K 筛选并另存，4 条候选保留 3 条，快照内全部候选及保留线路与普通案例的逐塔数据一致。浏览器通过键盘展开详情，300 像素宽时三项读数同排且无横向溢出。结果见 `verified.json`、`browser.json`、`filtered.json` 和 `tower-card.png`。
- **回归与关联** 后端选线评价、发布、历史兼容、重评、案例与收藏等相关测试合计 149 项通过。两项历史 R3 检查因缺少本地诊断规则而跳过。前端选线、浮层布局测试与生产构建通过。本条与对应实现一同提交。状态为有效。

## 2026-12-05 原生 API 恢复 DWG 可行域导入

- **目的与入口** 在当前服务器复现「未配置 DWG 转换工具」，用苍南场景已保存的《苍南莒溪镇 (1).dwg》先后调用 `cad-files/{id}/inspect` 和 `cad-files/{id}/feasible-preview`。响应、预览图、图纸投影记录与复核数值保存在 `outputs/validation/dwg-converter-20261205/`。
- **运行环境与修复** 8010 端口运行原生 Uvicorn，`torch311` 已安装 ezdxf 1.4.3。API 未配置 `CAD_DWG_CONVERTER`，其搜索路径中缺少可执行文件。按 Docker 构建脚本的 SHA-256 校验 LibreDWG 0.14 源码，编译后安装到服务账号已有的 `$HOME/.local/bin/dwg2dxf`。同一 API 进程对同一附件的图层检查由 HTTP 400 恢复为 200，5176 地图代理也返回 200。
- **图纸与预览** 从图纸的投影记录读出 CGCS2000 三度带、中央经线 120°E，对应 EPSG:4549。按图纸原始投影定义和该 EPSG 代码分别转换全部 4,715 个顶点，场景平面坐标差为 0 米。“苍南分乡镇”图层读出 1 个闭合面。正式接口返回可行域预览和 PNG，选址区内面积为 3,096,877.26 平方米。独立投影裁剪所得轮廓与预览的对称差面积为 0 平方米。验收止于预览，正式场景版本核对一致。转换器仍报告原图部分数据段读取异常，边界完整性须对照原图核实。
- **回归与部署文档** CAD 读取、附件管理及预览应用的 51 项回归通过。安装步骤、容器内版本检查及真实附件验收已纳入 `markdown/LOCAL_RUN_GUIDE.md`。核对了两份 Dockerfile 和 Compose 服务定义，本次在线验收使用原生服务。相关提交为本条所在提交，状态为有效。

## 2026-12-05 移动站址后的精确评价耗时

- **场景与入口** 在 `d286833` 上检查地图移动或旋转站址后的 `pose-objectives` 和 `site-report`。在线计时取自当前服务器既有请求。独立对照在 `torch311` 中运行，脚本、输入说明和明细保存在 `outputs/validation/site-pose-recompute-review-20261205.KogcVM/`。
- **首次评价与缓存命中** 苍南 18,000 × 18,000 网格的一次单站址评价用时 82.122 秒。场景准备占 81.407 秒，其中约束场景 72.942 秒、进站距离场 8.464 秒。位姿评价占 0.715 秒。同场景另一次命中进程缓存的单站址评价为 0.705 秒。一次先打开报告再重算的记录中，两条路径从磁盘分别读取同键距离场，两次读取分别耗时 10.935 秒和 8.166 秒。以上是独立请求记录，各项耗时不能跨请求相加。原始分段见 `observed-service.json` 及运行日志。
- **足迹坡度** 使用该场景实际 1 米 DEM 和存档的 550 × 330 米矩形。先完整校验 DEM，再在同一个旋转足迹内按原有横、纵邻格定义取最大坡度。三个存档站址各测原位、平移、旋转，额外核对贴边和仅一个像元的足迹，11 次结果均与现行实现相等。9 次配对计时中，原坡度计算中位数为 777.0 毫秒，局部计算为 16.9 毫秒。首次 DEM 校验单独记录，局部计时只包括这一个报告指标。见 `slope_probe.py` 和 `slope.json`。
- **通行掩膜** 在苍南 1,800 × 1,800 的隔离场景，使用 77 × 51.5 米矩形和相同的八邻接进站距离场。单线程 CPU 对 3 个编辑后的位姿各做 20 次配对。已有距离场时省略随后不会使用的全图通行掩膜，单站址结果记录的中位数由 13.84 降至 12.65 毫秒。23 个字段全部一致，覆盖可行站址和占用 21 个禁建格的不可行站址。见 `walkable_probe.py` 和 `walkable.json`。
- **结论与关联** 首次等待主要来自准备整幅场景，连续编辑还可消除重复的整图扫描。两项局部对照测量了计算环节，整体提速仍须在完整交互接入后测量。相关提交为本条所在提交，状态为有效。

## 2026-12-05 首次移动站址的全分辨率重算

- **目的与入口** 在苍南 18,000 × 18,000 的 1 m 场景上重放已保存站址的第一次拖动。使用 `pose-objectives` 和 `site-report` 正式接口，脚本及原始响应保存在 `outputs/validation/site-first-reevaluation-20261205/`。其中 `measure.py` 重放请求，`compare.py` 对照完整距离场和接口输出，`live_pose.py` 通过正在使用的地图代理验收。
- **配置** 使用 `saved-e3e575cad0804f1488843af8e988486d` 的 550 × 330 m 建筑、可行域、永久基本农田、道路与水体退距 5 m、高速退距 30 m。进站固定八邻接，无进货原点，高差权重 1。站址从原位向水平方向移动 8.125 m、向栅格上方移动 12.25 m，保留原角度。基线为 `ee505f5`，新旧版分别在独立进程中使用同一土地修订和同一 CPU 线程配置。空缓存新进程同时使用全新的 Numba 编译目录。
- **首个请求** 空缓存由 159.33 秒降至 50.83 秒，其中完整进站距离场构建由 73.47 秒降至 36.97 秒。已有兼容磁盘缓存时由 82.49 秒降至 15.40 秒。若先看施工详情，详情由 33.86 秒降至 12.70 秒，随后首次拖动由 81.62 秒降至 13.34 秒。各组使用本组实际 HTTP 请求的墙钟耗时。
- **一致性** 每组对照中，移动前后各站址的 23 个字段、施工详情和 183 个进站路径点一致。全域 281,530 个接入口中 279,416 个可达，磁盘缓存的 15 个数组共 7,757,541,436 字节，逐字节相同，包括出堆顺序、前驱和距离。见 `verified.json`。
- **在用服务器** 空闲检查核实原服务已接收的 7 项任务均成功，11 个场景均空闲。受限显存首轮验收复现整图有限性检查临时申请 310 MiB 而返回 500，改用浮点极值归约后，独立 CUDA 实例及 5176 地图代理均成功。最终 8010 后端在磁盘命中时，地图首次重算 16.43 秒、再次移动 0.42 秒、施工详情 0.56 秒。与独立 GPU 实例逐项相同。见 `live.json` 和 `live.log`。
- **回归与关联** 25 个相关测试文件共 288 项通过，2 项因缺少旧版预置苍南数据而跳过。验证包含 CPU 和 CUDA、等距接入口、退距边界、禁建与通行规则、版本失效、案例保存与路径回溯。见 `final-tests.log`。相关提交为本条所在提交，状态为有效。

## 2026-12-05 既有电力线自动采用最新发布数据

- **目的与入口** 核对地图、选线、线路重评和普通另存的电力线版本。隔离实例使用 `torch311`、32 × 32 米场景和内置 Worker，测试固定同一路径。验收脚本 `api_check.py`、`browser.cjs` 和结果保存在 `outputs/validation/power-lines-latest-20261205/`。
- **计算** 两份架空线数据先后覆盖同一场景。更新先发布的那一份后，带旧版本的请求自动采用新发布版本，同一线路的交叉次数从 1 变为 2。关联用例检查了先预览后发布、重复确认、旧目录、覆盖范围缩小、电缆参考、任务入队后复现和从旧页面另存。异网格请求仍被拒绝。
- **界面** 在 Chromium 打开「协作」的保存案例，GIS 显示浙江省数据的 3 条架空线。仅在验收浏览器中模拟另一个标签页发布新版，地图的 4 个几何要素同时切换，走廊概览显示旧指标待重评。图层关、开后恢复最新图形。见 `browser.json`。
- **回归与部署** 7 个后端测试文件共 85 项通过。前端选线回归、工作区快照回归及生产构建通过。切换前核实 8010 无在途任务、11 个场景空闲。切换后 8010 和 5176 地图代理返回相同的「协作」图层。见 `api.json` 和 `live.json`。相关提交为本条所在提交，状态为有效。

## 2026-12-05 无 GPU 部署的选址与选线耗时

- **环境与入口** 在 `ad46c9b` 上回放已建场景。Intel Xeon Platinum 8468 每项任务绑定 8 或 16 个物理核，每核使用一个硬件线程。纯 CPU 进程隐藏所有 GPU，GPU 对照使用 16 核和一张 RTX 4090。同一工况两端的场景文件哈希、端点、约束、种子 123 和搜索预算相同。每种硬件配置各跑一次，未计场景原始数据导入、队列等待和浏览器渲染。
- **完整选线** 通过 `experiments.launch_routing_run` 回放冻结的输入快照，使用 PILOT 张量搜索，1,536 个体、24 代。计时包含读取和校验输入、搜索、精确复核、按案例设置筛选、地形精修与写出结果。线路长度列为两端点直距。

| 场景及端点直距 | 8 核纯 CPU | 16 核纯 CPU | 16 核 + RTX 4090 |
| --- | ---: | ---: | ---: |
| 协作，1.42 km，23 片楼群、3 条共享架空线 | 152.34 s | 156.94 s | 168.66 s |
| 7.90 km，两条手绘既有线，建筑期望净距 50 m | 210.93 s | 193.24 s | 139.97 s |

- **选线结果** 两个场景的 8 核和 16 核 CPU 结果中，完整帕累托线路 JSON 和帕累托 CSV 分别逐字节一致。短线在 CPU、GPU 上均没有线路通过 10 m 塔基建筑净距后筛。长线通过各自原有条件后，CPU 展示 739 条、GPU 展示 582 条，逐条核对硬约束并独立复算与既有线的相交。零交叉线路的最短三维长度分别为 8,252.49 m 和 8,270.39 m。零交叉线路中，新塔基外缘到已识别建筑的最小净距，取各端最佳值分别为 43.02 m 和 51.78 m。此案例的 50 m 为优化目标，CPU 有 0 条、GPU 有 1 条同时达到 50 m 并保持零交叉。这是单种子的对照。
- **全量选址的实测部分** 苍南 1,800 × 1,800 栅格、77 × 51.5 m 站址、四个目标，通过 `experiments.launch_site_run` 使用 16 核纯 CPU、10,000 个体、90 代配置和 8 步 Adam。从空距离场缓存开始，2.33 s 备好距离场，30.55 s 完成初始化与引导。从任务开始到第 1 代完成实测 956.41 s（15 分 56 秒），含首次种群排序与这一代的目标评价、选择。此时进程峰值常驻内存为 7.15 GiB。记录首代后结束了该隔离任务，整场 90 代耗时为下述估算。
- **90 代的时间估算** 当前 CPU 选址在 Python 循环内比较候选站址。初始排序处理 10,000 个体，每代再分别排序 20,000 及 10,000 个体，90 代合计 22,548,645,000 对。取 9,874 × 9,874 栅格、三个目标的既有 GPU 搜索在第 1、45、90 代保存的种群，每组分别抽取 800、1,600、2,400 行，各测两次原版 CPU 排序，按实际比较对数折算。三个阶段的每代排序估算分别为 11.1、23.6、22.9 分钟。另取第 45 代未用于拟合的两组 5,000 行，预测 56.10 / 129.26 s，实测 59.76 / 130.75 s。把三次估算的最低、最高速度分别用于 90 代，排序约 16.7～35.4 小时。整次搜索还需目标评价与报告时间，实际耗时取决于 CPU 单核速度和演化过程中可行候选的比例。
- **产物与状态** 入口 `bench.py`、`site_sort_sample.py`、`rank_holdout.py`、`compare.py` 及逐项结果 `verified.json` 都在 `outputs/validation/cpu-deployment-20261205/`。计时使用共享服务器。现有 GPU 全程选址的配对计时见本日志「正式选址加速与优化结果配对验收」。相关提交为本条所在提交，状态为有效。

## 2026-12-05 纯 CPU 全量选址提速与精度配对验收

- **目的与入口** 以 `f4837c5` 为基线，验证同一种子下加速前后的站址搜索轨迹、最终工程指标与总耗时。通过 `experiments.launch_site_run` 启动独立任务，隔离场景和进站距离场缓存。工作目录为 `outputs/validation/siting-cpu-exact-20261205/`，`job.py` 回放真实场景，`oracle.py` 独立复算，`verify.py` 汇总逐代指纹、CSV、Jobs 与测试结果。
- **计时条件** Intel Xeon Platinum 8468，每个任务固定 8 或 16 个物理核，所有选址计时进程均隐藏 GPU。使用 1 m 栅格、77 × 51.5 m 站区、种子 123、10,000 个体、90 代和 8 步 Adam。每组从空的场景距离场缓存启动，8 核组还使用空的 Numba 编译缓存。整任务计时从进入选址到写完结果，含逐代取证。共享服务器上苍南 16 核加速版实测两次，其他表列工况各一次。

| 场景 | 物理核 | 启动至第 1 代完成 | 启动至 90 代结果写完 | 可行站址 / 帕累托站址 |
| --- | ---: | ---: | ---: | ---: |
| 苍南 1,800 × 1,800，四目标，原版 | 16 | 957.30 s | 仅测首代 | — |
| 同一苍南场景，加速后，两次独立运行 | 16 | 34.15 s、30.33 s | 140.09 s、132.16 s | 两次均为 10,000 / 450 |
| 同一苍南场景，加速后 | 8 | 52.42 s | 177.59 s | 10,000 / 450 |
| 9,874 × 9,874，三目标，加速后 | 16 | 85.40 s | 179.81 s | 10,000 / 7 |

- **提速来源** 苍南 16 核首代加速比分别为 28.0 和 31.6。保留旧目标评价器，仅替换排序时，完整 90 代为 431.94 s。只计算参与比较的目标和精确足迹违例后为 200.74 s，再按足迹窗口分批计算软目标后为 140.09 s。三组及最后一次复测的 91 个种群状态和两份最终方案表分别完全相同。
- **独立精度核验** 苍南原版 Python 在默认规模运行到第 1 代，初始化与首代的有序基因、目标向量、违例、层号和拥挤距离均与新版一致。另用编译的全对支配矩阵及原版逐层出队顺序，先与原 Python 函数核对 25 组平局、违例数据，再重放苍南 90 代。91 批共 910,000 个输入候选的基因及每代入选种群的五类数组逐项一致。保留旧足迹评价器的整场对照、8 核对照及大图分批前后对照，完整表和帕累托表各自逐字节相同。原 Python 和新版另测种子 123、124、125 的 256 个体 × 12 代，逐代相同，最终帕累托站址数分别为 34、45、50。
- **550 × 330 m 工程站区** 还原 18,000 × 18,000 米场景的已保存可行域、禁建条件和退距，16 核纯 CPU 用 64 个体 × 4 代、8 步引导对照原版。5 个种群状态及两份 CSV 分别相同，64 个站址可行，4 个位于帕累托前沿。这组用于核对大站区精度，完整默认预算的耗时尚未实测。
- **回归与上线** 隔离的内置 Worker 经正式 Jobs 接口验证无 GPU 时自动使用 CPU，输出与同配置的两份参考 CSV 逐字节一致。全仓回归在双卡及独立 UTF-8 PostgreSQL 上通过 1,537 项，4 项因缺少历史苍南场景或 R3 诊断规则而跳过。切换前确认 8010 没有在途任务、11 个场景空闲。新进程与 5176 地图代理健康检查通过。详见 `verified.json`、`suite.xml` 和 `final-deployment.jsonl`。相关提交为本条所在提交，状态为有效。

## 2026-12-05 CPU 选址的排序耗时与树形非支配排序对照

- **目的与输入** 在版本 `1bfedeb` 核对精确分层的耗时占比，并检查替换分层方法能否保留原站址。使用上一条验收的真实候选和端到端计时。苍南四目标场景保存了初始 10,000 个候选和后续 90 代的每批子代，种子为 123。9,874 米图幅另有第 1、45、90 代各 10,000 个入选站址的快照。
- **整次选址** 16 个物理核从空进站距离场缓存运行。苍南两次运行分别用时 132.16 和 140.09 秒，其中候选目标与约束评价分别为 73.76 和 74.96 秒，排序与筛选为 10.62 和 11.06 秒。9,874 米图幅用时 179.81 秒，其中评价 71.39 秒，排序与筛选 5.04 秒，首次建立进站距离场 48.76 秒。这两组的站区均为 77 × 51.5 米。18 公里图幅、550 × 330 米站区的 74.19 秒对应 64 个候选、4 代的精度对照。
- **回放方法** 工作目录为 `outputs/validation/siting-cpu-exact-20261205/`。入口 `tree_sort_replay.py` 在一个固定物理核上预热 Numba，轮换计时顺序。现有二分分层与树形分层复用相同的约束分组、并列次序和拥挤距离计算。树形试验使用独立的固定种子安排树节点的目标检查顺序，分别检查顺序查层及二分查层。计时只覆盖确定层号的函数。回放另外逐代核对有序位姿参数、目标、约束违反量、层号及拥挤距离，并用 96 组小样本核验层号。[ENS 论文](https://doi.org/10.1109/TEVC.2014.2308305)、[T-ENS 论文](https://doi.org/10.1109/SSCI.2016.7850210)
- **结果** 苍南初始种群和 90 代全部入选种群逐项一致。取三轮计时的中位数，现有实现累计分层 4.18 秒，T-ENS 树内检查配合顺序查层 7.07 秒，配合二分查层 4.39 秒。上述树形用时采用两种节点插入实现中较快的一种。9,874 米图幅三份入选种群的分层时间合计分别为 11.30、71.58、25.39 毫秒，层号与已保存的结果相同。完整选址保留现有排序。
- **产物与状态** 分层回放见 `tree-sort-replay.json` 和 `tree-sort-edge-tracking.json`，整场分项见 `verified.json` 与各任务的 `time.json`。7 项现有排序回归通过。相关软件提交为 `1bfedeb`，状态为有效。

## 2026-12-05 合并选址 CPU 加速与线路工作区更新

- **目的与版本** 合并本地 `064abf9` 和远端 `75be5ae`，核对选址精度、既有电力线约束和人工编辑线路的保存与导出。
- **选址入口与配置** 通过 `experiments/launch_site_run.py` 和隔离的 Jobs API 验收。固定 seed 123、16 个 CPU 核、种群 10,000、90 代、站区 77 × 51.5 m，隐藏 GPU。苍南 1,800 × 1,800 格耗时 97.25 秒，10,000 个可行、450 个前沿方案。9,874 × 9,874 格耗时 178.41 秒，10,000 个可行、7 个前沿方案。两景分别逐代核对初始种群和后续 90 代的位姿、目标、约束违反量、层号与拥挤距离，两份最终 CSV 均与各自参照逐字节相同。
- **线路验收** 混合约束版本的人工报告重开后逐条标记有效性。重评任务丢失时，同时等待的操作均能退出并重试。保存与导出使用点击时的候选、走廊和筛选条件，写出复核后的塔位指标。Chromium 验证归档恢复、中文 CSV、PNG、收藏、排序及宽窄屏交互。
- **入口与结果** 独立 UTF-8 PostgreSQL 与双 GPU 运行 `pytest tests`，1,545 项通过，4 项因缺少旧苍南场景或 R3 诊断规则跳过。单独运行 `pytest masking_pipeline/tests`，33 项通过。前端生产构建及七组前端测试通过。验收脚本、耗时、散列、测试报告和浏览器日志位于 `outputs/validation/github-release-20261205-064abf9/`。相关提交为本次合并提交，状态为有效。

## 2026-12-05 线路删除接口与 OpenAPI 发布复核

- **目的与复现** 对合并提交 `2a6d668` 做服务检查时，`GET /openapi.json` 返回 500。隔离实验中，前端使用的 JSON 删除请求返回 422。路由函数内定义的请求模型在解析延迟类型注解时不可见，FastAPI 把请求体识别成了查询参数。
- **修复与验证** 将请求模型移到 API 模块，与其余请求模型同级。`tests/test_v0_api.py` 通过 HTTP 验证 OpenAPI 中的 JSON 请求结构、删除成功、旧修订冲突与原始线路文件保留。使用 `torch311`、独立 UTF-8 PostgreSQL 及两块 GPU 重跑 `pytest tests`，1,547 项通过，4 项历史数据回归跳过。接口文档列出 65 个路径，项目的 OpenAPI TypeScript 生成器成功读取全部定义。
- **产物与状态** 接口文档、生成器输出、修复前后的复现日志和全仓测试报告位于 `outputs/validation/github-release-20261205-064abf9/openapi/`。相关提交为本条所在提交，状态为有效。

## 2026-12-05 合并远端及选址详情卡重评验证

- **目的与入口** 合并远端 master 的选址、选线更新，将选址批量重评放入站址详情卡，补充选线单线路取消后的重评入口。运行前端 `build`、`test:problem-snapshot`、`test:routing`，以及 `frontend/tests/site_review_browser.mjs`、`frontend/tests/saved_workspace_browser.mjs`。
- **配置与结果** 本机 Vite 和隔离 Edge 的详情卡、重评、失败重试、案例和导出验证通过。torch311 运行 `tests/test_scene_compute.py`、`tests/test_v0_api.py`、`tests/test_v0_experiments.py`、`tests/test_filter_cases.py` 共 41 项通过。无正式算法产物。
- **待处理** 选址请求发出后继续编辑时，已完成请求可能先写入来源实验，界面丢弃过期响应。刷新可能恢复最后一次完成的评价，须继续完善工作区版本与持久化的并发一致性。
- **相关提交与状态** 本条记录记录当前工作区验证，状态 **有效**。

## 2026-12-05 土地分类跨模式重做与绘图工具切换

- **目的与入口** 在同一场景切换选址和选线，验证土地草稿的编辑历史和地图手势。运行前端 `test:problem-snapshot`、`test:routing`、`build`，以及 `test:landuse-browser` 和原有的 `tests/site_review_browser.mjs`。
- **配置与结果** Windows Chrome 使用独立配置、本地 Vite、真实地图工作区和模拟场景接口。两个方向的跨模式重做均恢复原图形。新增土地编辑、确认放弃和刷新后均无法重做旧记录。未完成的禁跨越笔画可直接切到建筑图斑，已完成的禁区保留。点选起点时切到清除建筑后两项起点坐标保持原值。绘制、撤销、重做和切换模式共发出 0 次土地写请求，显式保存发出 1 次批量请求，刷新后两种模式读回同一批图斑。
- **其他验证** 前端测试和构建通过，新增浏览器用例通过独立 TypeScript 检查。塔位编辑、只读状态的土地工具禁用由选线工具栏测试覆盖。助手相关 pytest 共 34 项通过。已补充助手评测题，本机缺少模型服务地址、模型名称和密钥，`experiments.agent_eval` 在读取配置时停止。
- **产物与状态** 前端构建输出位于 `frontend/dist/`，浏览器配置目录为临时产物。基线 `84b791183668`，修复和用例见本条所在提交。状态 **有效**。

## 2026-12-05 苍南实景土地分类交互验收

- **目的与入口** 在本地决策地图首页验证提交 `0e32bdc` 的两处修复。使用独立 Chrome 配置和浏览器鼠标、键盘事件操作页面。Vite 通过现有后端读取已构建的 `cangnan-utm-v2` 场景（EPSG:32651，1800 × 1800 米）和土地分类栅格。
- **结果** 在选址画建筑、撤销、切到选线按 Ctrl+Y，恢复的图斑数量、位置、轮廓和类别与原图一致。反方向和 Ctrl+Shift+Z 也通过。从禁跨越画圈切到建筑后，下一笔仅新增一个建筑图斑，禁跨越区域集合保持原值。从点选起点切到清除建筑后，起点经纬度保持原值。撤销后画一块新图斑会清空以前的重做记录。
- **场景核对** 通过「放弃未保存修改」清理测试草稿，刷新后从后端重新读取已发布图斑。测试期间土地写入请求为 0 次，前后已发布图斑均为 0 个，场景修订均为 `52f57eab26374e4cba1d9ebebe2e51c3`。
- **产物与状态** 入口脚本 `browser-check.mjs`、核对结果 `result.json` 和两张现场截图位于本机 `outputs/validation/landuse-cangnan-20261205/`。状态 **有效**。

## 2026-12-05 移除地图编辑的撤销与重做

- **变更** 在基线 `2377625` 上移除选址、选线地图编辑的撤销与重做按键、逐步草稿历史和最近一次擦除记录。两种模式共用土地草稿。橡皮擦删除单个对象，「放弃未保存修改」把土地草稿整体恢复到上次发布的状态。
- **苍南场景** 在本地 Chrome 中打开 `cangnan-utm-v2`，实测画图、擦除和跨模式切换。Ctrl 或 Command 搭配 Z、Y、Shift+Z 均未拦截，也未改变地图对象。可行域可新增和擦除，从选线点选工具切到建筑工具后只画出建筑图斑。场景搜索框中实际键入的文字可用 Ctrl+Z 撤销、Ctrl+Y 恢复。放弃草稿并刷新后，土地写入请求共 0 次，前后已发布图斑均为 0 个，场景修订均为 `52f57eab26374e4cba1d9ebebe2e51c3`。
- **自动化核对** 前端构建、选址与选线测试及土地编辑、收藏线路浏览器用例通过。模拟接口用例验证擦除已发布农田图斑后可放弃，也可选择保存，保存只发一次批量请求，刷新后保留原有水体图斑。筛选面板的八组浏览器用例通过，含「撤销上一轮」。助手相关 pytest 共 34 项通过，本机缺少模型服务配置，未运行助手的在线回答评测。
- **产物与状态** 实景操作脚本、截图和 `result.json` 位于本机 `outputs/validation/landuse-no-map-undo-20261205/`。状态 **有效**。

## 2026-12-05 助手确认后自动选线

- **目的与入口** 核验从对话指定接入点或沿用地图端点，到提交任务、地图载入方案及反馈空结果的完整过程。模型用例在 `experiments/agent_eval_cases.json`，通过 `experiments/agent_eval.py` 调用项目配置的模型。浏览器连接独立 API、内置 Worker 和生产构建的前端，通过正式 Jobs 接口运行 `routing.nsga2`。验收脚本与报告集中在 `outputs/validation/agent-routing-20261205/`。
- **配置与结果** 使用两幅 320 × 320 m 的合成场景、相同的 WGS84 接入点及 81 m 最大档距。可达场景用 2 个 CPU 线程、64 个个体和 2 代。对话提供两端坐标和沿用地图端点各创建一个任务，各得到 1,036 个可行候选及一条前沿线路。两次均核对任务中的端点与算法参数、地图载入的实验编号及助手显示的线路数。全建筑场景返回 `endpoint_unreachable`，界面指出两端在最大档距内均无可落塔位置。
- **确认与重试** 三条真实模型用例分别覆盖沿用地图、直接给坐标、缺终点追问，全部通过。Chromium 验证拒绝或修改参数使提案失效时任务数均为零，双击确认只发起一次提交。模拟服务返回 409 后端点表单仍为空，用户从原卡重试后提交成功。详见 `model/eval_summary.json` 与 `browser.json`。
- **回归** 使用 `torch311`、独立 UTF-8 PostgreSQL 和两块 GPU 运行 `pytest tests`，1,555 项通过，4 项因缺少历史场景或本机 R3 规则而跳过。`pytest masking_pipeline/tests` 的 33 项通过。前端生产构建与七组前端测试通过。报告见 `suite.xml`、`masking.xml` 和 `final-*.log`。相关提交为本条所在提交，状态为有效。

## 2026-12-05 死代码清理与选址、任务状态公共模块验收

- **基线与目的** 核对本地 `5c45105` 和已抓取的远端 `84b7911`，删除无调用的实现，并将三种选址求解器的固定归一化采样和两种任务仓储的状态转换分别归入公共模块。完整判定在 [架构审查](CODEBASE_ARCHITECTURE_AUDIT.md)，批次见 [清理计划](CODEBASE_CLEANUP_PLAN.md)。
- **数值和接口** `torch311` 运行 `compare.py`。64 × 64 合成场景使用种子 7、11、13，各 8 个样本。每种子 9 个归一化字段、4 个原始目标、无界和限域解码结果逐项一致。各基线清理前后的 10 个插件描述和全部 65 个路径的 OpenAPI 文档分别有相同 SHA-256。
- **回归入口** 在隔离的本地基线副本用双 GPU 和独立 PostgreSQL 运行 `pytest tests`，1,547 项通过，4 项历史场景或 R3 规则用例按条件跳过。单独运行 `pytest masking_pipeline/tests`，33 项通过。远端新版三方合入源码后，91 项接口、状态转换和保存专项通过。七组前端测试、严格未用检查和生产构建在两份副本通过。
- **实际交互** Chromium 验证方案面板、案例重开与布局。远端新增的选址复核验证了失败重试和局部提交。选线净距筛空的浏览器回归在清理前触发指向失效入口的提示，修改后的两份副本均通过。
- **产物与状态** `outputs/validation/architecture-audit-20261205/` 保存对照脚本、数值、散列与回归日志。本条随公共模块清理提交，状态为有效。

## 2026-12-05 退役未挂载的六个前端页面与专用模块

- **目的与基线** 在公共模块清理提交 `f40067d` 后，按使用方确认的留存方式移除六个未挂载文件。删除清单见 [清理计划](CODEBASE_CLEANUP_PLAN.md)，从 Git 历史可恢复原文件。
- **入口与配置** 使用项目锁定依赖和 Node 22，在 `5c45105`、`c6b469d`、`84b7911` 的隔离副本分别应用核心清理，对比删除前后 `npm run build` 产物。删除后逐一运行七组前端非浏览器测试和 TypeScript 的未用声明检查。
- **结果与产物** 三个副本均通过，分别生成的 7 个文件在各自删除前后名称及 SHA-256 完全相同。清除 1,236 行旧源码，保留共享的快照、配置、状态和 CSV 工具。清单在 `outputs/validation/architecture-audit-20261205/*-assets-*.json`。相关提交为本条所在的退役提交，状态为有效。

## 2026-12-05 选线助手与协作分支合并验收

- **版本与入口** 合并含助手和并行清理的本地 `1d15822` 与远端 `84b7911`。在独立检出运行 `pytest tests`、`pytest masking_pipeline/tests`、前端构建和七组前端测试。另通过 Chromium、项目配置的模型以及内置 CPU Worker 验证地图交互。助手的场景、预算和端点沿用本日志同日的「助手确认后自动选线」记录。
- **保存回归** 合并时 20 项选址另存测试收到 HTTP 422。「另存当前实验」携带实验来源时，错误继承了向旧实验写回评价所需的版本校验。请求模型现共享评价输入，各自校验保存目的。已验证新案例原子保存、快速另存、重新评价及失败回滚，向来源写回时缺少版本或方案编号仍被拒绝。修复前后的 65 个公开 API 路径及 OpenAPI 定义一致。
- **结果与产物** 全仓 1,557 项通过，4 项因缺少历史苍南数据或 R3 规则跳过。土地分类 33 项通过。浏览器验证两种方式发起的选线各加载一条线路，全建筑场景给出两端不可达原因，拒绝或提案过期时均无任务。三条真实模型用例通过。浏览器还验证了选址复核的失败与重试。旧页面退役前后七个生产文件逐字节一致。报告在 `outputs/validation/agent-routing-20261205/release/` 的 `final-tests/suite.xml`、`masking.xml`、`browser.json` 和 `model/eval_summary.json`。相关提交为本次合并提交，状态为有效。

## 2026-12-05 本地清理与远端选址复核合并验收

- **目的与基线** 在合并本地 `1d15822` 和远端 `84b7911` 的协作提交 `0c6ef57` 上，补齐普通与快速另存的显式版本核验、选线草稿启动和前端接口声明。
- **复现与修复** 在未经清理的远端提交运行 `pytest tests/test_save_workspace.py`，20 项失败、5 项通过。另存误继承原实验回写校验，显式过期版本在普通及快速保存均可能被接受。分离两类请求的写入规则并核验实际归档版本后，历史保存、版本冲突及局部复核专项 29 项通过。浏览器另复现了提供自动保存回调时被阻止启动的情形，选线按钮与控制器现在读取同一土地发布条件。
- **接口与用户流程** 合并树修复前后的 OpenAPI 均为 65 个路径，文档 SHA-256 一致。使用项目锁定的 `openapi-typescript` 重新生成接口声明。七组前端测试、严格未用检查、生产构建及六次 Chromium 回归通过，包括原实验选址重评、线路收藏、净距筛空、草稿发布失败重试、案例重开和对比布局。助手知识已与确认后启动和草稿自动发布流程核对。
- **回归与产物** 使用 `torch311`、两块 GPU 和独立 PostgreSQL，`pytest -q -rs tests` 有 1,559 项通过。两项旧苍南场景和两项历史 R3 规则用例按条件跳过。`pytest -q -rs masking_pipeline/tests` 有 33 项通过。固定种子的位姿、目标与归一化逐项相同。`outputs/validation/architecture-audit-20261205/verification.json` 及同目录日志保存证据。本条随合并后的回归修复提交，状态为有效。

## 2026-12-05 验收前通过真实助手逐项复核选址、选线和数据管理

- **目的与入口** 在合并提交 `642b299` 的独立工作树和场景副本上，用 Chromium、实际配置的模型、公开 API 及 Worker 复核地图操作、计算结果和出错后的恢复。入口为 `experiments/agent_eval.py`、`pytest tests`、`pytest masking_pipeline/tests`，以及本次产物里的 `short.cjs`、`engineering.py`、`route/oracle.py`。使用 `torch311`、Node 22、两块 GPU 和独立 PostgreSQL。CPU 业务计时禁用 GPU。
- **发现与修复** 流式请求收到普通 JSON 时，适配器读取响应体后再解析，保留文本和工具调用。助手提案校验现拒绝已停用的农田成本设置。选址 CSV 改用地图候选原编号，修正真实苍南案例把「方案 1」导成 0 的问题。重开同一案例后逐行核对 46 个编号及其余各列，补测筛选后次序和不连续编号。三项缺陷均先复现，再用针对性断言验证。
- **实际操作** 浏览器创建苍南 336 米场景至就绪用时 42 秒，另验重命名、删除与越界失败。测试省级既有电力线 ZIP、农田与道路联合导入、DWG/DXF 同图可行域、土地草稿发布和恢复。既有线数据更新后同一条线路的交叉数由 1 变为 2。真实助手完成选址、移动、旋转、局部优化与混合端点选线。短线地图加载 6 条，站址与线路均验证另存重开、CSV 和 PNG 导出及收藏。线路案例刚重开时提示地图尚未就绪，定位完成后默认图层导出成功。原线路重评长度重现，东移一基塔 1 米后状态由可行变为不可行。Worker 中断恢复和软件更新回滚在独立实例实测。
- **工程结果** CPU 选址使用种群 10,000、90 代和种子 123。苍南用时 91.71 秒，边长 9.874 公里场景用时 157.68 秒。18 公里场景首次重算 49.50 秒，热算 0.47 秒。CPU 选线使用种群 1,536、24 代和种子 123。「协作」场景含 23 个已确认楼群，用时 535.94 秒。选一楼群作对照，5/5 条代表线路跨区变为 0/7 条，最短线从 320.02 增至 376.89 米。约 7.9 公里长线用时 280.99 秒，建筑净距 50 米作目标时，1,155 条可行代表线均未达到逐塔 50 米。切换为净距筛选后达标数为零。独立按建筑栅格边界复核 32 个最近塔位，距离误差小于 4 × 10⁻¹⁵ 米。
- **现用服务故障** 旧 API 于 16:29 启动，16:38 合并的代码新增了场景版本校验。后台随后选址时混用旧模块和新代码，实际任务报无法导入 `require_scene_revision`。保存其原始请求，在新进程通过公开 API 以相同场景版本和全部原参数重跑，15.05 秒成功，得到 10,000 个可行站址，Pareto 集 45 个。
- **回归与遗留** 后端 1,563 项通过，两项缺少历史 R3 研究规则跳过。土地分类 33 项及 36 个子用例通过。前端构建、7 组前端测试、7 次 Chromium 页面回归通过。真实助手严格通过 103/106，另外三条均未产生操作，未满足拒绝措辞断言。五条重点原问法另开会话通过 5/5，改述通过 4/5。首次运行 36 次模型调用未返回结果，复跑未重现，根因未确认。楼群识别的现场误圈率、漏圈率仍缺标注。
- **产物与状态** `outputs/validation/preacceptance-20261205/` 内的 `report.md`、`功能验收明细.csv`、`eval/release.tsv`、`import/楼群避让对照.png`、`backend/verified/suite.xml`、`route/geometric-oracle.json` 和 `route/screen.json` 可逐项复核。本条随验收缺陷修复提交，状态为有效。

## 2026-12-05 选线移塔后的不可行原因与恢复重评

- **目的与基线** 在 `1b67359` 上检查移塔后的线路详情。旧版将具体原因放在工程指标之后。用「协作」场景的独立副本，选取一基中间塔、两档线路的真实方案 `route-000139`。最大档距 350 米，塔基控制半径 3 米，最大转角 100°，保留案例中已确认的一片楼群禁跨区。
- **复现与修复** 通过公开重评接口将 1 号塔东移 1 米，线路由可行变为第二档触及禁跨区。Chromium 实际拖动约 0.98 米，点选线路和塔位都能在正文首项看到「第2档（1号塔到终点）的线路触及禁跨区」，地图标红第二档。恢复初始位置时还复现了后台已返回可行、界面仍待评价的问题。恢复操作在同一事件中提交重评，提交时使用的线路清单还留着旧坐标。替换塔位时同步清单后，页面接受恢复后的报告，消除原因与标红，并重新允许加入对比。
- **入口与验证** `routing.reevaluate_routes`、`frontend/tests/route_favorites_browser.mjs`、生产包案例切换和实际地图鼠标操作。新增的恢复回归在修复前失败，修复后通过，另一条待评线路保留原状态。前端七组测试及生产构建通过，后端选线重评、违规明细、禁跨接触、建筑净距和助手专项 48 项通过。
- **产物与状态** `outputs/validation/routing-infeasible-card-20261205/` 内的 `real-routes.json`、`browser.json`、`drag.json`、`before-restore.log` 和 `移塔后的线路和原因.png` 可复核。本条随选线详情与恢复重评修复提交，状态为有效。

## 2026-12-05 现用前端与移塔体验案例

- **目的与入口** 将 `a6e98ca` 的界面发布到本机。运行前端 `npm run build`，先更新资源文件，再切换 `frontend/dist/index.html`。从局域网 5176 端口进入「协作 → 选线 → 文件 → 导入案例」复核。
- **配置与结果** 按场景当前确认的 23 片楼群、350 米最大档距及 3 米塔基控制半径，调用 `routing.reevaluate_routes` 评价同一对接入点间的两个塔位。另存独立案例「移塔体验 · 查看不可行原因」（`saved-f713134a077f4e189460ccb8b18eba0f`）。线路 1 的中间塔较线路 2 向东移动 1 米，只有第 2 档触及禁跨区。实测两条线路在走廊 1，点选线路 1 显示原因，点选线路 2 可加入对比。
- **产物与状态** 浏览器记录和截图在 `outputs/validation/routing-infeasible-card-20261205/现场体验.json` 与 `outputs/validation/routing-infeasible-card-20261205/现场体验.png`。实际网页复核未出现浏览器异常，状态为有效。

## 2026-12-05 选线优化快捷按钮

- **目的与基线** 在 `c663172` 上复核原界面。参数工作栏收起后，标题和方形展开键仍占据地图左侧。将「选线优化」放入顶部快捷栏，与「定位选线区」并排，参数默认收起。
- **入口与配置** 在「协作」场景使用 Chromium 打开「移塔体验 · 查看不可行原因」案例。分别检查 1440 × 900 深色与浅色界面、390 × 844 窄屏，测试鼠标、Enter、空格、参数编辑和模式切换。从主页或按 P 尝试启动选线时，工作栏展开并显示输入提示。
- **结果** 实测两个快捷按钮的高度、圆角、内边距和主题颜色一致。把最大档距改为 347 米后收起，再次展开读到原输入。栏内「收起」将焦点交回快捷按钮。窄屏的结果面板在工具栏下方，打开案例后仍可操作快捷按钮和选址、选线切换。前端生产构建、七组单测以及选址重评、面板、排序、选线收藏和保存工作区的浏览器回归通过。
- **产物与状态** `outputs/validation/routing-optimization-button-20261205/` 保存 `verify.cjs`、`浏览器验证.json`、`旧版收起.png`、`选线案例与快捷栏.png` 和 `窄屏快捷栏.png`。本条随前端改动提交，状态为有效。

## 2026-12-05 选址和选线共用透明参数按钮

- **目的与基线** 在 `0a8384f` 上比较两个模式。选线的快捷按钮位于顶部菜单内，选址的定位按钮悬浮在地图右上角。以选址地图为参照，将两个模式的参数入口与定位按钮放回同一组地图快捷工具。
- **入口与配置** 运行 `frontend/tests/site_review_browser.mjs`、`frontend/tests/saved_workspace_browser.mjs`，并用 Chromium 打开「协作」场景的「移塔体验 · 查看不可行原因」。核对 1440 × 900、1024 × 600、390 × 844 三种窗口、深浅两种主题及键盘操作。
- **结果** 两个模式的设置按钮和左侧参数面板在桌面占用相同位置。设置按钮展开和收起时，按钮与快捷工具容器的背景 alpha 值均为 0，可透过按钮看到底图。修改最大档距、收起、切换模式后返回，输入和两个模式各自的展开状态均保留。走廊详情切回概览时曾因沿用旧高度在测试视口产生滚动条，改为按可见内容贴靠右下角后，连续八次导入、缩放、拖动和切换视图均通过。前端生产构建、七组单测、五组地图浏览器测试及 47 项助手回归通过。
- **产物与状态** `outputs/validation/shared-map-settings-20261205/` 保存 `verify.cjs`、`browser.json`、`选址.png`、`选线与透明按钮.png` 和面板切换日志。本条随共用工作栏与地图快捷按钮提交，状态为有效。

## 2026-12-05 优化参数设置移到地图左侧

- **目的与基线** 从 `013f260` 的「协作」场景开始，将选址和选线的设置按钮放到左侧工作栏上方。原界面在「设置在左、定位在右」的浏览器断言处失败。
- **入口与配置** 用 `frontend/tests/site_review_browser.mjs` 复核两种模式，用 Chromium 在 1440 × 900、1024 × 600、390 × 844 和 320 × 700 视口打开「移塔体验 · 查看不可行原因」案例，检查透明度、点击位置、输入保留和键盘焦点。
- **结果** 1440 像素宽时，设置按钮和参数工作栏距左边缘均为 18 像素，面板在按钮下方留出 12 像素。手机宽度下设置距左边缘 16 像素，其他快捷工具靠右换行。深浅主题和已打开走廊列表均通过点击检查。生产构建、地图和选线单测、工作栏缩放、选址重评与对比、选线案例浏览器回归，以及 15 项助手测试均通过。
- **产物与状态** `outputs/validation/left-map-settings-20261205/` 保存 `verify.cjs`、`browser.json`、`选线参数在左侧.png` 和 `窄屏.png`。本条随设置入口位置调整提交，状态为有效。

## 2026-12-05 选线中断网与刷新恢复

- **目的与基线** 在 `295fd82` 的「协作」场景副本运行选线。Chromium 只断开 Vite 热更新连接后发生整页导航，从显示 2% 的「协作」选线回到「苍南」选址。同一后台任务此时达到 20%，随后成功完成。现场浏览器缺少断线时的客户端记录。
- **入口与配置** `outputs/validation/routing-reload-20261205/exercise.cjs` 驱动独立 Chromium、前端和 API。起点为 (120.440735591, 27.536166883)，终点为 (120.439690622, 27.533434501)，采用 128 个候选、4 代、2 个 CPU 线程、最大档距 350 米。
- **复测** 构建页面离线时记录到 3 次进度请求失败，联网后继续轮询，首次打开至联网后的主文档加载次数为 1。手动刷新恢复原场景、选线模式、起终点、档距和进度。全程仅创建 1 个任务，成功后再次刷新读取同一实验；明确切回选址后刷新仍处于选址。选线回归、选址重评浏览器回归、助手校验和更新脚本测试均通过。
- **现用入口** 切换时 11 个场景均为空闲。局域网 5176 提供已构建页面，8010 保留原进程与任务记录。Chromium 从局域网入口只读回看 19:43 提交、19:52 完成的「协作」任务，正确打开原场景和实验，全程加载一次主文档。
- **产物与状态** `outputs/validation/routing-reload-20261205/` 下的 `dev-original.json`、`dev-repaired.json`、`static-offline.json` 和 `live.json` 保存复现与验收结果。本条随共享前端与选线恢复修复提交，状态为有效。

## 2026-12-05 协作场景 CPU 选线全局采样耗时与等价性对照

- **目的与基线** 复核 `e04ddab` 上任务 `65caa438-52d1-443e-941a-7bff66dd0521` 的首次选线。起终点直线相距 1,140.43 米，Flow 自动选择现有算法。线上用时 346.15 秒，其中全局搜索占 251.56 秒，生成塔位并检查和修复档段占全局搜索中的 115.30 秒，方案排序占 1.65 秒。
- **入口与配置** `outputs/validation/routing-cpu-global-sampling-20261205/` 保存现用任务的场景快照和解析后的参数。`replay.py` 对前三轮全局采样交替计时，各测三次。`run_pair.py` 通过 `full.py` 在同一台服务器上依次运行原版和复用版，各跑一次，使用同一组可用 CPU、16 个计算线程、1,536 个候选、24 代和随机种子 123。两组都用 `OMP_WAIT_POLICY=PASSIVE`、`KMP_BLOCKTIME=0`，保留原场景的 23 个建筑禁跨区和全部线路约束。
- **耗时** 在同一场景内复用完全相同坐标及参数的塔位投影和可落塔判断。474 次固定采样的中位耗时从 0.978 秒降至 0.727 秒，塔位和采样结束时的随机状态逐项一致。完整回放从 193.54 秒降至 178.31 秒，本次少 15.23 秒（7.87%），其中塔位采样从 10.20 秒降至 6.83 秒。线上和离线原版本身耗时不同，整程收益只按这两次离线回放计算。
- **一致性与状态** `verify.py` 校验 29 项。两次回放按顺序对全部 455,405 次评价的塔位、目标值和约束违反量计算了相同摘要。两组与线上均得到 150,978 条不同候选、139,555 条可行候选、75 条 Pareto 线路和 46 条发布方案。六份方案和推荐文件与线上逐字节一致，方案清单除地形精评耗时外所有字段相同。`verification.json` 保存对照结果。本条随工程实验记录提交，复用原型仅在离线回放进程中启用，状态为有效。

## 2026-12-05 选线进度回报反复解析场景配置的定位与修复

- **目的与基线** 复核「协作」原任务 `65caa438-52d1-443e-941a-7bff66dd0521`。原线上用时 346.15 秒，上条离线原版用时 193.54 秒。离线回放直接调用搜索，此轮从任务服务进入计算，单独计量每次进度回调、整条任务读取和进度更新。代码基线为 `cc6f4cc`。
- **入口与配置** `outputs/validation/routing-worker-progress-20261205/measure.py` 通过本地 Worker 线程、SQLite 内存库、真实选线插件和独立冻结快照串行回放修复前、后两个版本。两次使用同一组可用 CPU、16 个计算线程、种群 1,536、24 代、种子 123，保留原端点、23 个楼群禁跨区及共享电力线；两次均沿用现用服务的 OpenMP 等待策略。`io.py` 在同一数据库上将空配置与原任务对照，读取一条记录分别约 0.014 和 3.01 毫秒。
- **原因与修复** 一次搜索有 44,572 个进度检查点。旧服务在每次更新进度前取回整条任务，并重新解析约 118 KiB 的任务配置；数据库的进度更新本身已有 running 状态条件。进度回调耗时 236.37 秒，其中读取及解析占 216.45 秒。修复后沿用每个检查点的条件更新，仅在更新失败时读取任务以处理取消。上报次数保持 44,572，正常上报的整条任务读取降到 0，进度回调共 2.48 秒。
- **耗时与等价性** 两次完整任务耗时 415.64 秒和 170.99 秒，少 244.64 秒（58.86%），其中 233.89 秒来自进度回调。原计时将检查点的等待计入其所在的算法阶段，全局搜索从 289.11 秒降至 54.14 秒。`verify.py` 核验每代评价数、全部 455,405 次评价的塔位坐标、目标和约束违反量的有序摘要，以及 46 条发布线路。两次回放与原线上任务的六份线路、指标和推荐文件逐字节相同；方案清单分别核验源码版本和地形精评耗时后，其余字段一致。
- **使用入口与状态** `api_replay.py` 在独立场景库从正常 Jobs 接口提交原任务并轮询 153 次，从提交到成功为 159.82 秒。原始输入、发布结果和精确复核数量全部对齐。私有 SQLite/PostgreSQL 的进度、取消、终态保护，以及相关 API、CPU 选线和助手共 62 项回归通过。产物在 `outputs/validation/routing-worker-progress-20261205/` 的 `verified.json`、`http-verification.json` 和 `regression.log`。本条随 Worker 修复提交，状态为有效。

## 2026-12-05 常规 CPU 选址的进度上报开销

- **目的与入口** 核对选线任务服务修复 `af378b5` 对常规引导式选址的影响。`outputs/validation/siting-worker-progress-20261205/measure.py` 在私有场景目录和 SQLite 内存任务库中，通过正常的 `site.guided_search` 插件完整重跑苍南。两张图的历史输入与进度取自 `outputs/validation/siting-cpu-exact-20261205/` 下的 `github-merge-064abf9` 和 `github-merge-large-064abf9`。
- **配置与实测** 使用苍南 1,800 × 1,800 米栅格、16 个固定 CPU 核、种子 123、10,000 个候选、90 代及 77 × 51.5 米站区。从任务执行到结果发布共 94.30 秒，包括 90 次代末与 9 次阶段更新；99 次进度回调合计 10.48 毫秒，正常回调读取整条任务记录 0 次。全部 10,000 个可行候选和 450 个前沿站址的两份 CSV 与归档逐字节相同。
- **旧版对照** 将同一组进度依次交给修复前后的真实任务服务，隔离搜索计算，轮换顺序重复十轮，去除首轮后取中位数。苍南与 9,874 × 9,874 米大图各有 99 条进度，对应任务配置分别占 825 和 851 字节。两图旧版均有 99 次整条读取、进度回调累计约 2.75 毫秒；修复版均为 0 次整条读取、累计约 0.90 毫秒。大图使用已保存的完整任务进度回放；分区选址的报告来自各分区，本条计数仅适用于常规引导搜索。
- **产物与状态** `outputs/validation/siting-worker-progress-20261205/verified.json` 保存读写次数、逐轮耗时和两份 CSV 的 SHA-256。本条随实验记录提交，状态为有效。

## 2026-12-05 四类地图区域按场景持久保存

- **目的与配置** 从基线 `5228806` 导出独立源码副本，只加入本次区域改动。使用 `torch311`、Node 22、两个苍南测试场景副本、私有文件 SQLite 和两个独立 Chromium 浏览器上下文。
- **入口** `tests/test_scene_regions.py` 覆盖场景隔离、网格变更、擦除与撤销、并发和任务快照。`tests/test_cad_landuse.py` 验证同批两个 CAD 面和手绘区域共存。`frontend/tests/site_review_browser.mjs` 与 `frontend/tests/route_favorites_browser.mjs` 在历史区域和当前区域不同时检查实际重评请求。
- **实测** 独立源码副本的 168 项后端相关回归和 7 组前端测试全部通过。生产构建成功，重新生成的 OpenAPI TypeScript 文件与提交版本逐字节一致。浏览器实际绘制四类区域，第二个浏览器读到相同几何。切换场景、取消删除、确认删除、撤销和重启 API 后，显示和数据库一致。模拟删除已入库但返回 503 时，界面阻止计算，重试沿用原操作编号，撤销恢复原编号与全部坐标。旧选址与选线案例均保留原快照，重评请求带当前场景区域。
- **产物与状态** `outputs/validation/scene-regions-20261205/` 保存两段浏览器回放脚本、实测 JSON、回归与构建日志。本条随场景区域持久化实现提交。状态为有效。

## 2026-12-05 自动选线实验删塔后的重评保存与点选响应

- **现场与复现** 协作场景线路 220 原有 7 基中间塔，用户删除第 3、4 基后提交 5 基。服务两次在保存阶段返回“实验没有可编辑的线路”。原实验的完整目录有 295 条，线路 220 在发布子集排第 99。两个文件均未保存显示编号。使用原请求和独立副本，在 API 及 Chromium 地图点击中均复现了同一错误。
- **实现与入口** 新自动实验在发布子集、完整目录和地形微调版本中保存统一编号。旧实验读取完整目录恢复编号，已有保存案例保留显式编号，筛选快照使用原编号。后台在产物版本首次用于编辑时构建索引。前端在处理已删除线路前固定编号，重新打开时按当前几何读取塔基报告。入口为 `routing.reevaluate_routes`、`experiments/routing_edited_store.py` 和选线详情卡。
- **精度与响应** 保持最大档距 400 米。单独删第 3 基后新档长 216.17 米，整线可行。两基都删后第 3 档长 484.18 米，这是唯一的违规。两种结果都成功保存，双塔删除的完整报告与独立直接重评逐字段一致。原请求在测试机命中场景磁盘缓存，提交至读到成功用时 0.713 秒。295 条线路的编号索引首次读取中位数 23.07 毫秒，重复读取中位数 0.054 毫秒。
- **浏览器与上线** 在合并场景区域修改的版本上，连续删塔期间未发任务，结束编辑提交一次单线路评价。重新点选五次和重新载入案例均未再提交任务。相同操作的点选至卡片可见中位数，旧版 298.5 毫秒，合并版 301.7 毫秒，各取五次。后端相关回归 91 项通过，2 项依赖本地历史诊断资料而跳过。前端选线测试与生产构建通过。切换前确认全部 11 个场景空闲，本进程接收的 2 个任务均已结束。通过现用 5176 入口复测临时副本，确认前端资源、单线评价、保存和读回成功，原实验文件校验值一致。
- **产物与状态** `outputs/validation/routing-tower-edit-20261205/` 保存 `replay.py`、`browser.cjs`、前后对照 JSON、详情截图及 `live.json`。本条随删塔重评修复提交，基于 `285824c`，状态为有效。

## 2026-12-05 坐标建场景的分阶段耗时

- **目的与配置** 定位冷建场景的等待来源。在基线 `776df72` 的 `torch311` 环境中，从已有数据包复制 336 米和 1,800 米场景到临时目录。沿用原影像、区域 OSM、模型产物及 1 m 网格，在隔离进程中计时。
- **入口与对照** `outputs/validation/scene-build-timing-20261205/measure.py` 调用实际的 `build_scene_from_coordinates`。336 米场景两组共用输入，只切换 OSM 阶段的缓存记录，网格转换和发布仍执行。缓存命中总计 2.967 s，重新扫描道路总计 55.850 s，道路阶段分别占 0.001 s 和 53.244 s。两组的 DEM、土地、禁建掩膜、道路段、道路类型、Voronoi 标签和需求点七份数组的 SHA-256 相同。1,800 米场景复用影像、道路、裁剪高程和分割后重新走完发布用时 6.695 s。各组使用 CPU 计算 Voronoi。
- **历史交叉核对** 100 米场景的两张瓦片在 0.8 s 内下载和拼接，内置 OSM 解析器两遍扫描整省 PBF 用时 28.6 s，分割阶段用时 5.1 s。1,800 米场景的 225 张瓦片耗时 19.5 s，道路 29.1 s，分割 24.7 s。9,000 米楠溪江实测中，4,761 张瓦片下载和拼接合计 259.8 s，分割阶段含模型初始化、推理和预览图耗时 519.1 s，约占 959 s 的完整生成与导入用时的 81%。这些历史数据用于识别各场景的瓶颈。
- **产物与状态** 同目录 `evidence.json` 保存阶段耗时和文件摘要，`historical-stages.json` 保存历史日志拆分。本条随诊断记录提交，状态为有效。

## 2026-12-05 场景道路局部提取验收

- **目的与配置** 用当前浙江区域 PBF 和 100 米、336 米、1,800 米三套已固定的实际影像，按交替顺序比较整省扫描和 osmium 1.14.0 候选裁剪。每个尺寸各三组。执行环境为 `torch311`。
- **结果** 三套场景的道路提取阶段中位数分别由 53.10、53.11、53.37 s 降至 1.13、1.18、1.41 s。GeoJSON 逐字节一致，道路连通性、道路段、类型和 Voronoi 标签一致。旧整省扫描缓存可复用，早期只按较窄边界裁剪的缓存按新窗口重建。入口与摘要为 `outputs/validation/scene-build-acceleration-20261205/road_run.py` 和 `road-verification.json`。本条与道路提取实现一同提交，状态为有效。

## 2026-12-05 大图分割和场景构建的端到端验收

- **目的与配置** 通过实际 `site.build_scene` Jobs 接口对比两版。在私有目录、SQLite 和 `torch311` 中运行，楠溪江 9 公里场景使用同一份已下载的影像、同一份分割权重和同一张 RTX 4090。小场景各做三组，复用影像、高程裁剪和分割输入，只切换新旧道路提取。
- **结果** 100 米、336 米、1,800 米场景的任务耗时中位数分别由 30.20、30.59、32.64 s 降至 1.97、1.98、4.48 s，七份核心数组的 SHA-256 各自相同。9 公里场景从 378.20 s 降至 291.95 s，减少 22.8%。分割阶段从 227.43 s 降至 186.82 s，四文件打包校验阶段从 30.64 s 降至 13.80 s。四份原始数据、原分割掩膜和七份场景核心数组共十二项的 SHA-256 相同。
- **影像和界面** 默认影像源实测 12 张瓦片全部成功，用时 1.72 s，跨场景缓存命中 0。授权源用本地 HTTP 固定瓦片验证，相邻场景复用 2/2 张，瓦片损坏可补取，版本变化隔离。浏览器新建 336 米场景并在选址与选线读到同一份网格和完整图层。按需生成的分割和配准图通过命令行从保存产物重建。
- **回归与产物** 141 项相关测试通过，2 项旧场景条件跳过，另有 27 项道路 GPU 测试通过。场景失败或取消保留已发布输入。场景区域并发写入测试的重试先等待两次原请求结束，避免在锁还持有时重复提交。脚本、逐阶段计时、文件摘要和浏览器结果保存在 `outputs/validation/scene-build-acceleration-20261205/`。本条随分割和构建加速提交，状态为有效。

## 2026-12-05 楠溪 9 公里网页冷构建与任务等待

- **目的与入口** 用真实浏览器和独立 FastAPI 工作队列验证「新建场景」的等待构成。使用与上一条相同的楠溪中心、9,000 × 9,000 米网格和 z18，运行于 `torch311` 和空闲 RTX 4090。模型权重已有本地缓存，卫星影像从默认供应方重新下载，场景目录和影像均无缓存命中。入口与计时位于 `outputs/validation/scene-browser-latency-20261205/` 的 `launch.sh`、`online-browser.mjs` 和 `online-browser-result.json`。
- **网页实测** 从提交到地图切换用时 663.60 秒。4,761 张瓦片均成功。下载阶段 370.28 秒，其中瓦片下载和拼图 364.61 秒，GeoTIFF 写入 4.90 秒。分割 187.69 秒，最终场景生产 60.05 秒，其他主要包含下采样、打包和校验。网页发送 331 次状态查询，中位 4.09 毫秒，第 95 百分位 7.17 毫秒。收到成功状态后 0.44 秒切换场景，到图层元数据返回距后台写入成功约 1.46 秒。之前的 291.95 秒使用已下载影像，旧楠溪迁移记录的 959 秒包含冷下载、原始道路和永农导入。历史网页另有 9,874 米构建，单下载已用 322 秒。一笔 16,030 米构建的下载用了 1,505.3 秒，新任务在它处理期间进入同一队列。
- **修复与质量** 下载限量派发，分割分批报告进度并检查取消。延迟瓦片浏览器复验中，终止后 1.83 秒内显示已终止，后续排队任务成功。重复点击只提交一次取消，模拟任务丢失只发送一次状态查询。固定楠溪影像对照中，原 GeoTIFF 写入中位 21.80 秒，新版 5.59 秒，三波段像素、形状、仿射与 CRS 一致。此次冷下载还与上一条固定影像验收对照了全部 306,040,036 个像素和七份建模核心数组，结果全部一致。
- **回归与状态** Python 96 项测试与 36 项子测试通过，前端回归命令及生产构建通过。逐请求记录、历史日志摘要、写入对照、浏览器取消复验和数组哈希核对均位于上述输出目录。本条随坐标建场景的下载、取消和轮询修复提交，状态为有效。

## 2026-12-05 至 2026-12-06 GitHub 推送前整体验收

- **范围与入口** 对 GitHub `master` 的 `84b7911` 核对本地待发布历史及工作区地图交互改动。使用 `torch311`、本机双 RTX 4090、隔离前端副本和 Chromium，验证日志在 `outputs/validation/github-release-20261205/`。
- **发布前修复** 场景区域 API 从场景文件模块取网格元数据。原 API 导入回归会尝试加载 PyTorch，修复后测试通过。走廊复选框与进入走廊的按钮使用独立控件，详情只显示当前走廊中勾选的线路，返回总览时保留其他走廊的勾选。浏览器回归先复现了控件嵌套，再检验单组与总览的地图显示。
- **验证结果** `pytest -q -rs tests` 通过 1,579 项，含单卡及双卡实际选线，另有 9 项条件跳过。独立 PostgreSQL 14 UTF-8 实例补测数据库的 5 个跳过项，SQLite 与 PostgreSQL 合计 10 项通过。剩余 4 项为旧苍南运输数据及历史选线诊断条件。数据流水线 45 项测试与 36 项子测试通过。六组前端回归、生产构建和 Chromium 交互验证通过，覆盖走廊显示、塔位编辑、地图橡皮擦、历史恢复、收藏线路和面板。
- **记录与状态** Python 完整输出见 `pytest-final.log`，数据库和流水线见 `postgres-tests.log`、`masking-pytest.log`，前端和浏览器见同目录的 `final-frontend-*.log`、`ranking-interaction-final.log` 与 `final-browser-*.log`。本条随发布核验修复提交，状态为有效。

## 2026-12-05 按单塔控制圆高差精修与线路详情验收

- **目的与入口** 验证同一塔基占地内的高差可以指导末端移塔。使用 `experiments/routing_three_mode_output.py` 的 `refine_display_routes` 回放协作选线存档，以正式评价器独立复核所有代表线路，再通过实际地图选线入口打开详情。
- **配置** 沿用线路 220 所在场景的原始地形、禁区、既有线路和建筑退距。塔基半径 10 m，高差改善门槛 0.2 m，最大档距 400 m。原始 DEM 间距约 30.78 m，计算网格为 1 m。
- **结果** 原始目录 295 条，筛选代表 77 条，共 514 个逐塔位置。独立复核确认逐塔圆内高差均保持或降低，端点、塔数、硬约束、已有建筑退距和既有线路交叉保护均符合约定。回放末端微调耗时 3.89 秒。线路 220 的 7 号塔水平移动 95 m，圆内高差由 2.12 m 降至 0.00 m。整线最大高差降至 2 号塔的 0.87 m，移动塔数为 5，三维线长由 1575.19 m 变为 1639.99 m，跨越长度由 507.86 m 变为 612.48 m，既有线路交叉均为 1 次。
- **界面与回归** Chromium 从走廊列表进入线路 220 和线路 3，点击最大塔基高差对应的塔号，读到与报告一致的前后高差、水平位移、控制半径和最大坡度。两次点击均没有触发任务或评价请求。180 项相关后端回归通过，2 项旧诊断测试缺少本地规则而跳过。另查明无 PyTorch 导入 API 的现有测试在改动前的提交 `85bbdf8` 也因 `experiments/scene_store.py` 加载 PyTorch 而失败。前端选线测试及生产构建通过。
- **产物与提交** `outputs/validation/routing-footprint-relief-20261205/` 保留回放脚本、核对数据、浏览器结果和详情卡截图。本条随单塔高差优先微调提交，状态为有效。

## 2026-12-06 楼群与手绘选线禁区联动验收

- **目的与入口** 检查已确认楼群能随手绘区一起读取、定位、擦除和撤销，并核对新选线和重评的实际约束。使用 `tests/test_building_clusters.py`、`tests/test_scene_regions.py` 及选线、另存、收藏、API 配置相关回归，前端入口为 `frontend/tests/site_review_browser.mjs`、`frontend/tests/route_favorites_browser.mjs` 和隔离场景浏览器脚本。
- **配置与产物** 在苍南场景副本的 1 m 网格内放置两片有内部空地的楼群，添加与其中一片重叠的手绘禁跨区。使用独立 API、临时数据库和 Chromium。日志、操作脚本和两张截图位于 `outputs/validation/cluster-regions-20261206/`。
- **结果** 预览时清单只有 1 条手绘区，确认后为 3 条。点击楼群内部空地未命中，确认擦除后为 2 条，Ctrl+Z 后恢复为 3 条，刷新后仍可定位。另一个窗口先删除时，过期确认返回 409 并重载清单。带孔场景的逐项评价核对了塔位、档段和原始建筑。旧任务保留原禁区，新选线和重评采用当前区域。此前已保存的选择文件可以直接读取。
- **验证与提交** 147 项后端回归通过。前端生产构建、选线、站址快照、助手窗口测试和 Chromium 回归通过。本条随楼群接入场景禁区清单提交，状态为有效。

## 2026-12-06 选线约束快照入口回归

- **目的与入口** 核对搜索、固定塔位重评、历史执行和普通另存读取的约束。使用楼群、共享电力线、手绘区域、线路收藏和重评五组 pytest。
- **配置与结果** 临时场景、SQLite 和 CPU。35 项通过，包括排队后更新线路库、删除收藏、擦除楼群、历史快照回放及实际另存读取。任务保存自身收藏的编号，客户端不能指定要忽略的收藏。
- **产物与提交** 临时目录由 pytest 管理，本条随选线约束绑定整理提交。状态为有效。

## 2026-12-06 网格标识与历史记录验收

- **目的与入口** 用相同仿射的整数及小数形式回放历史已确认楼群，再平移 1 m。入口为 `tests/test_scene_version.py`；同时覆盖共享线路、选线重评、另存、CAD 导入、选址保存和地图客户端回归。
- **配置与结果** 临时场景和 SQLite。112 项后端测试通过，前端选址及选线测试和 TypeScript 构建检查通过。仅改变数值写法时，楼群快照和旧标识均可使用；改变网格或数据修订后，旧来源被拒绝。
- **产物与提交** 测试生成于 pytest 临时目录，本条随网格身份统一提交。状态为有效。

## 2026-12-06 选址重评工作区归属回归

- **目的与入口** 将提交、恢复和任务终态处理从地图组件拆出。通过 `frontend/tests/site_review_browser.mjs` 操作实际地图组件，另用 `test:problem-snapshot` 直接调用请求组装和结果合并。
- **配置与结果** 独立 Vite、Chromium、两个测试场景及延迟返回的任务。四组浏览器场景均通过。旧场景的成功响应在切到新场景后到达时，新场景保留原状，可以显式恢复旧任务；单条重试、批量重试、成功后的 CSV 导出及按当前禁区重评通过。前端单元回归和 TypeScript 构建检查通过。
- **产物与提交** 浏览器使用临时配置目录，本条随选址重评生命周期拆分提交。状态为有效。

## 2026-12-06 历史选址案例的已评状态回读

- **目的与入口** 通过 `frontend/src/map/reevaluation.test.mjs` 回读带旧网格标识的案例，核对已评状态和当前场景的重评标记。
- **配置与结果** 同网格别名恢复当前评价标记，实际网格或数据修订变化仍须重评。前端选址回归及 TypeScript 构建检查通过。
- **产物与提交** 回归使用内存样例，本条随历史选址案例兼容修正提交。状态为有效。

## 2026-12-06 收藏线路工程属性的持久化与回读

- **目的与入口** 从线路详情收藏当前方案，核对刷新、清空候选、编辑塔位、重启服务与原实验移走后的属性。后端入口为 `tests/test_route_favorites.py`；界面入口为 `frontend/tests/route_favorites_browser.mjs` 和验收目录的 `accept_favorite.cjs`。
- **配置** 临时 SQLite、真实任务执行器、独立生产构建与 Chromium。另复制“协作”场景与旧收藏库，按来源实验、线路编号与全部有序塔位核对地形微调后的版本。
- **结果** 原收藏恢复 7 基新增塔、8 档、三维线长 2175.62 m、跨越长度 1159.95 m、既有线路交叉 0 次，第 5 基塔的占地内高差最大，为 1.04 m。移开原实验后，新建 API 实例仍可读取完整报告。另将样例塔位移至不可行处，核对更新后的几何、逐档指标与违规原因。旧报告缺失或不完整时仍可读坐标，补全后可重新识别；删除后重新收藏也能隔离旧任务回写。
- **界面与回归** 150 项相关后端测试通过。选址、选线前端回归、TypeScript 检查及生产构建通过。浏览器验证清空候选、只读场景、失败重试与刷新后的回读。确认 11 个场景空闲后切换现用服务，在 5176 页面再次打开同一收藏，对照 7 行逐塔及 8 行逐档指标，页面没有抛出异常，打开详情与刷新均未提交优化任务。
- **产物与提交** `outputs/validation/route-favorite-reports-20261206/` 保留隔离与现用界面的核对结果、截图和切换前的收藏库备份。本条随收藏工程属性提交，状态为有效。

## 2026-12-06 收藏、场景重评和楼群禁区的发布核验

- **范围与入口** 核对 GitHub `master` 的 `1d6f4fb` 至收藏实现 `c35dbdf`。在 `torch311` 使用两张 RTX 4090，分开运行主测试、掩膜流水线和独立 PostgreSQL 14 的任务数据库测试。前端使用 Node.js 22 构建，并在 Chromium 验证走廊、筛选、重评、擦除、对比与收藏。
- **走廊回读** 记录浏览器实际点击的按钮后，发现旧用例点了走廊 1，却按走廊 2 检查。用例改为按界面编号进入走廊并核对标题；两次新浏览器会话均恢复了正确的走廊和各自的筛选条件。
- **回归结果** 主测试 1,583 项通过、9 项条件跳过。独立 PostgreSQL 补测其中 5 项，剩余 4 项依赖旧苍南运输场景和历史 R3 诊断规则。掩膜流水线 45 项及 36 个子测试通过。前端回归与生产构建通过，66 个 API 路径生成的 TypeScript 声明与仓库一致，构建入口、JS 和 CSS 与现用页面内容一致。
- **实景核验** 在现用“协作”场景刷新并展开旧收藏，两次读到同一份报告，含 7 基新增塔、8 档及第 5 基塔的最大高差 1.04 m。另在场景副本使用相同端点、种子 123 和 8 代小预算实跑两次选线。确认楼群前展示的 3 个可行方案都穿过该区，确认后展示的 1 个可行方案绕开该区。独立复核完整档案中含微调版本的 2 条不同可行线路，线路跨区和塔基占地触区均为 0。
- **产物与提交** `outputs/validation/github-release-20261206/` 保留主要测试日志、现用界面回读结果、截图和配准影像对照图。本条随走廊回读验收修正提交。状态为有效。

## 2026-12-06 筛选隐藏站址时同步隐藏进站路线

- **目的与入口** 验证选中站址被地图筛选隐藏时同步隐藏进站黄线，恢复显示后路线重新出现。运行前端 `test:problem-snapshot` 和 TypeScript 构建检查。
- **结果与产物** 前端回归及类型检查通过，包含站址可见、隐藏、切换选线和土地草稿阻止路线的检查。无正式实验产物。
- **相关提交与状态** 本条记录所在提交，状态为有效。

## 2026-12-06 详情卡重评自动接回匹配快照

- **目的与入口** 验证详情卡重评时自动应用匹配的已完成结果、接回运行中任务，并保留其他工作区的快照。运行前端 `test:problem-snapshot`、TypeScript 检查和 `frontend/tests/site_review_browser.mjs`。
- **结果与产物** 前端回归与 Edge 四组场景通过。自动恢复检查覆盖场景、来源案例、网格、版本、约束和全部站址位置；不匹配的记录存留在浏览器，不覆盖当前工作区。无正式实验产物。
- **相关提交与状态** 本条记录所在提交，状态为有效。

## 2026-12-06 恢复原重评记录处理并隐藏左栏按钮

- **目的与入口** 还原批量重评失败或取消后的原有记录保留流程，隐藏左栏恢复操作。运行前端 `test:problem-snapshot`、TypeScript 构建检查和 `frontend/tests/site_review_browser.mjs`。
- **结果与产物** 前端回归与 Edge 四组场景通过。失败后临时记录保留，详情卡提供重试，切换场景不覆盖其他工作区。左栏不显示恢复、查看或放弃操作。无正式实验产物。
- **相关提交与状态** 本条记录所在提交，状态为有效。

## 2026-12-06 重评失败后的直接重试

- **目的与入口** 验证选址重评失败或取消后保留待评状态，清除该次临时恢复记录，并在详情卡重新评价。运行前端 `test:problem-snapshot`、TypeScript 检查和 `frontend/tests/site_review_browser.mjs`。
- **结果与产物** 前端回归和 Edge 四组场景通过。验证失败后显示「重试本方案」，不再显示恢复入口，任务记录从浏览器临时存储移除。无正式实验产物。
- **相关提交与状态** 本条记录所在提交，状态为有效。

## 2026-12-06 选址详情卡重评恢复回归

- **目的与入口** 验证旧快照、部分重叠的批量请求和取消操作。入口为前端 `test:problem-snapshot`、生产构建和 `frontend/tests/site_review_browser.mjs`。
- **配置与结果** 使用两个测试站址，旧任务评价 A，本次请求评价 A、B。旧任务成功后只提交 B，失败后提交 A、B，取消后停止。旧版本与旧区域按当前条件重新提交。Edge 四组地图场景通过，包含在详情卡看到恢复错误后重试成功。无正式实验产物。
- **相关提交与状态** 本条记录所在提交，状态为有效。

## 2026-12-06 选址筛除后的对比复选框

- **目的与入口** 运行前端生产构建和 `frontend/tests/ranking_browser.mjs`，验证区间筛选与地图「只看前十」下的对比操作。
- **配置与结果** Edge 八组页面用例通过。选址宽、窄窗口均验证筛除后无法新勾选、已勾选项仍可移出、清除范围后恢复对比资格。无正式实验产物。
- **相关提交与状态** 本条记录所在提交，状态为有效。

## 2026-12-06 统一选址与选线的对比资格

- **目的与入口** 用 `frontend/tests/ranking_browser.mjs` 和 `frontend/tests/site_review_browser.mjs` 验证区间筛除、不可行与待评价对结果表和详情卡的影响。
- **配置与结果** Edge 八组筛选和四组地图用例通过。覆盖走廊中筛除线路的复选框、清除区间后仍不可行的站址，以及重评失败和待评站址的列表与详情卡。前端生产构建通过。无正式实验产物。
- **相关提交与状态** 本条记录所在提交，状态为有效。

## 2026-12-06 重评期间冻结对比图

- **目的与入口** 使用前端生产构建、`test:problem-snapshot`、`frontend/tests/site_review_browser.mjs` 和 `frontend/tests/ranking_browser.mjs` 验证选址及选线的对比冻结与恢复。
- **配置与结果** 选址地图四组和筛选八组 Edge 用例通过，验证失败时旧折线保留、重评成功后更新和对比控件恢复；选线独立用例验证待重评时折线冻结和完成后的新结果。无正式实验产物。
- **相关提交与状态** 本条记录所在提交，状态为有效。

## 2026-12-06 验证场景区域确认删除后的地图快捷键

- 将开发分支 `a9af6cf` 与主线 `1f7ee70` 的场景区域编辑合并。地图上的手绘可行域、禁区和已确认楼群均保留确认删除流程，清除了区域删除后的快捷键回调和前端恢复记录。
- 本机 Chrome 使用模拟场景运行 `frontend/tests/site_review_browser.mjs`。选址可行域、选址禁区、禁止跨越区、禁止建塔区和已确认楼群删除后，Ctrl 或 Command 搭配 Z、Y、Shift+Z 均未被地图拦截，没有发出额外区域写请求。楼群的禁塔、禁跨规则一起从清单移除；取消删除保留原区域。禁止跨越区写入失败后仍显示，重试复用原操作 ID。
- 选址和选线单元测试、生产构建及三个浏览器夹具的 TypeScript 检查通过。土地分类和收藏线路浏览器用例、筛选面板八组用例通过。场景区域、楼群和内置助手的 47 项 pytest 通过。
- 构建产物在 `frontend/dist/`。本次浏览器写入针对测试夹具，未操作实际场景。状态为有效。

## 2026-12-06 拉取主线后的地图与土地分类回归

- **目的与版本** 本地从 `1f7ee70` 快进到 `bcb49e9` 后复核地图编辑、区域删除及快捷键。两版都把地图上的 Ctrl+P 当作启动优化的 P 键。修复前的选址单测记录到优化调用，选线浏览器用例捕获到工作栏意外展开。
- **入口与配置** 用 `torch311` 运行 `tests/` 和 `masking_pipeline/tests/`，使用独立 PostgreSQL、SQLite 和临时场景。前端运行选址、选线、方案详情单测、TypeScript 检查、生产构建和 Chromium 浏览器用例。键盘对照在拉取版与修正版的生产构建中使用同一模拟场景及真实键盘事件。
- **地图与持久化** 修复后，Ctrl+P 保持选线工作栏收起，单按 P 展开工作栏。选址和选线均保留浏览器的组合键。禁区删除确认、失败重试、收藏属性回读、历史案例和筛选通过。土地分类验收原来会在页面报告结果前结束并误报失败。改为等待页面刷新后的结果后，连续三次验证只保存一个批次，两种模式均读回保留的图斑。
- **结果与产物** 主测试 1588 项通过，4 项因缺少苍南准备场景或历史 R3 诊断资料跳过。掩膜测试 45 项及 36 个子测试通过。前端单测、构建和浏览器回归通过。`outputs/validation/merge-audit-bcb49e9-20261206/` 保留测试日志及生产构建的键盘对照。本条随地图快捷键修正提交。状态为有效。

## 2026-12-06 地图快捷键与选址重评的主线合并验收

- **版本与目的** 合并本地地图快捷键修复 `75d443b` 与远端选址重评更新 `d7f7f54`，检查同一界面中的重评恢复、失败重试和地图键盘操作。
- **入口与配置** 在隔离的 Vite 实例运行 `frontend/tests/site_review_browser.mjs` 的四组场景，以及土地分类、收藏和八组方案筛选浏览器用例。生产构建另用 Chromium 发送真实键盘事件。用 `torch311` 运行助手、场景计算、区域、土地分类批量保存和线路收藏测试。
- **结果与产物** 前端选址、选线回归、生产构建和三个浏览器夹具的 TypeScript 检查通过。全部浏览器场景通过。合并版按 Ctrl+P 保持选线面板收起，单按 P 正常展开。后端相关测试 66 项通过。日志位于 `outputs/validation/merge-push-75d443b-d7f7f54/`。本条随两分支的合并提交，状态为有效。

## 2026-12-06 CTX-QL 默认开启验收

- **目的与版本** 从远端 master 快进到 `1d6903c` 后，将统一默认配置中的 CTX-QL 开启，新选线默认勾选，用户仍可关闭，恢复当前算法默认参数时重新开启；历史任务保留原机制设置。算法逻辑不变。
- **入口与配置** 使用 Conda torch311 运行 `tests/test_routing_config.py`、`tests/test_routing_plugin.py`、`tests/test_project_config.py`、`tests/test_agent_sync.py`；前端运行 `test:routing` 和 `build`。非张量请求省略 pilot 时不继承张量专用调度，显式不兼容配置仍报错。
- **结果与输出** 后端 71 passed、1 skipped（CUDA 不可用），前端选线回归、生产构建及差异检查通过；覆盖默认开启、关闭后提交与历史读取、恢复默认、插件 schema 和 CPU CTX-QL 任务重放及发布复核。首次后端验证受系统临时目录权限影响，改用 `outputs/validation/ctx-ql-default-20261206/` 下的隔离 pytest 临时目录后通过，无正式算法产物，临时数据不纳入提交。本次不作速度对比实验。
- **相关提交与状态** 本条记录所在提交；状态 **有效**。已同步权威文档及助手说明，未发现需删除的过期权威文档或正式产物。

## 2026-12-07 默认上下文塔数调度与场景线路排除验收

- **默认选线调度。** 使用 `torch311`、CPU 和两张 RTX 4090，运行 `tests/test_routing_config.py`、`tests/test_routing_plugin.py` 和 `tests/test_routing_multi_device.py`。复现了 NumPy 请求省略机制列表时继承 `ctx_ql` 导致的参数错误。修正后，张量 PILOT 新任务默认开启，NumPy 使用兼容机制。CPU 和 CUDA 的定种子任务都执行了上下文调度，按保存参数重跑得到各自相同的最终线路。浏览器核对默认勾选、手动关闭和恢复默认。
- **几何与重放。** `tests/test_power_line_exclusions.py` 通过 FastAPI 在两个临时场景验证整条、反向点选跨折点区段、相交排除的合并、只读保护、冲突和重复确认。排除后两端保留独立折线，塔位在缺口内的碰线结果随之更新。整条排除后的新任务保留所选数据集，已排队任务仍按提交时的折线执行。新版 ZIP 及再次发布原 ZIP 均让先前排除保持失效。
- **原始数据及地图。** 读取 `浙江省电力线.zip` 的 6,464 条记录和 16,224 个分段，在两份独立的真实场景网格副本上发布。排除选段后，用原始折线弧长独立核对少了 4,644.81 m。再排除整条，当前场景架空线由 37 条减至 36 条，另一场景仍有 37 条。Chromium 使用前端生产构建和隔离 API，实际点选折线、取消预览、确认、刷新并通过橡皮擦排除整条。点错到电缆会保留终点选择，未确认的预览没有写入。
- **回归与产物。** 主测试使用独立 UTF-8 PostgreSQL 和 SQLite，1,590 项通过，4 项因缺少苍南准备场景或历史 R3 诊断资料跳过。掩膜流水线 45 项及 36 个子测试通过。前端选址、选线、详情卡回归、TypeScript 生产构建通过；68 个 OpenAPI 路径生成的类型与仓库一致。测试日志和地图截图保存在 `outputs/validation/ctx-ql-power-exclusions-20261207/`。本条随默认调度兼容修复与场景排除功能提交。状态为有效。

## 2026-12-07 远程筛选与对比更新合入场景线路排除

- **版本与目的。** 合并本地 `f704ff7` 和远程 `7de9f57`，保留双方历史。两边都启用了 CTX-QL。合并版统一从默认配置读取调度开关，兼容非张量后端省略机制列表和仅传部分 PILOT 参数的任务。远程的筛选及重评对比交互与场景线路排除同时保留。
- **筛选与界面。** Chromium 复现了测试中请求下限 2 实际落在 2.003 的情况。候选值为 1 至 60，第 17 个刻度应保留 58 项。改用相邻候选值之间的阈值验证单端筛除，拖回端点后应恢复 60 项。八种筛选布局、重评期间的对比冻结、四组选址及选线地图回归、已保存走廊筛选的重新载入均通过。选址、选线、排序与详情卡前端回归、生产构建及三个浏览器测试页面的 TypeScript 检查通过。
- **选线与线路。** 用 `torch311` 运行 `tests/`，使用独立 PostgreSQL、SQLite 与两张 RTX 4090。主测试 1,591 项通过，4 项依赖旧苍南运输场景或历史 R3 诊断资料而跳过。苍南正式网格的单卡和双卡用例均跑满 24 代，前沿通过独立可行性复核。掩膜流水线 45 项及 36 个子测试通过。用浙江省原始 ZIP 在独立场景副本复核，排除的选段长 4,644.81 m，排除整条后参与避让的记录从 37 条变成 36 条，另一场景仍为 37 条。
- **产物与提交。** 68 个 OpenAPI 路径生成的前端类型与合并代码一致。测试输出、界面复核和父分支改动对照保存在 `outputs/validation/merge-7de9f57-f704ff7-20261207/`。本条随两条历史的合并提交，状态为有效。

## 2026-12-07 场景、选线报告与任务队列一致性修复

- **场景与选线。** 苍南 1800 × 1800 网格的临时副本用四份原始输入完整重建后，确认排除的一条测试架空线仍被排除，地图和任务来源快照与重建前相同。另用浙江省 ZIP 的 6,464 条记录、16,224 个分段通过实际 API 在两份临时场景验证，裁掉的区段长 4,644.81 米，整条排除后仅操作场景从 37 条降至 36 条。旧评估依据缺少收藏顶点时，前端将有关报告标记待评价。32 × 32 栅格批量重评把两条线路按两个顺序送入前端解析器，排除自身收藏的方案在两次评估中都是可行、交叉 0 次，另一方案均不可行、交叉 1 次。
- **保存与恢复。** `tests/test_route_favorites.py` 和 `tests/test_routing_workspace.py` 覆盖案例发布前后中断、同批收藏事务回滚、重试、恢复期间删除案例以及搬迁输出目录。独立 PostgreSQL 14、Redis 6 和真实 Worker 先完成正常提交，再关闭 Redis，在同一个 Worker 里完成下一项任务。单独断开 Redis 的 SQLite 持久化测试也成功。
- **接口与性能。** 六项既有电力线接口由 FastAPI 生成前端类型，五项地图图片声明 PNG。重新生成的 TypeScript 与仓库文件逐字节一致。在相同 500 个候选、每个 20 个顶点的合成快照上，各运行五次取中位数。1、10、50 条走廊的后端筛选校验分别从 5.37、58.14、324.75 毫秒缩短到 1.44、1.50、1.63 毫秒。该时间只计校验。归档回归同时检查逐走廊计数、顺序以及按实际折线重算绕行系数后的筛选结果。
- **发布核对。** 本轮一次前端构建写入了本机预览服务的静态目录。恢复启动日志对应的入口后，经 5176 读取的 JavaScript 与原发布文件 SHA-256 一致。最终生产构建使用隔离输出目录。
- **回归与提交。** 使用 `torch311`、临时 PostgreSQL 与 SQLite 运行 `pytest -q tests`。同轮 1,597 项通过，4 项因缺少历史资料跳过。另有 10 项引导式选址测试在第一块卡触发 25% 显存预留保护，在空闲的第二块卡按原配置全部通过。苍南单卡、双卡选线均跑满 24 代，前沿通过独立可行性复核。六项修复的联合回归有 146 项通过，掩膜流水线 45 项及 36 个子测试通过。Node 22 的选线、工作区、排序回归与生产构建通过。Chromium 验证收藏持久化、八种筛选布局及重评时的对比冻结。输出在 `outputs/validation/architecture-repairs-20261207/`，本条随修复提交，状态为有效。

## 2026-12-07 高约束选线的自动初始化补搜

**目的与配置。** 将实验分支 `experiment/constrained-route-recovery` 的严格几何搜索接入正式 `routing_search`。在默认 CPU 和 CUDA 选线流程、正式评价账本、CPU 复核与工程代表筛选上验收。原始输入使用历史楼多任务 1796621672056（36 个楼群、曲折上限 1.5）、留出任务 1796619631545（9 个楼群）和常规定位任务 1796623766968。验收脚本核对冻结输入哈希，输出放在 `outputs/validation/production-strict-recovery-20261207/`。

**原规模 GPU。** `acceptance.py` 使用 torch311，在第二张 RTX 4090 重放楼多任务的同型号设备配置、原种群 1,536、24 代、16 个 CPU 线程和 seed 123。常规初始化无合格路线，补搜在 20 米网格未接通，在 10 米网格找到 6 基塔、曲折系数 1.40144 的种子，耗时 0.144 秒。本次共评价 76,914 次，70 条前沿路线通过曲折系数门槛，工程筛选保留 11 条。逐条取最终发布塔位复核，八项硬约束均通过。从搜索至完成输出为 178.94 秒。原归档在另一张 RTX 4090 的不同时段运行，约 370 秒、0 条可行，两次时间差不能单独归因于补搜。

**CPU 和任务接入。** 楼多任务缩小至 48 个体，CPU 单线程跑满 24 代，补搜耗时 0.156 秒，最终保留 7 条，与实验原型的完整前沿文件逐字节相同。常规定位任务用 48 个体跑 8 代，直接跳过补搜，4,655 次评价、53 条代表，与原基线前沿逐字节相同。另一组楼多端点补搜耗时 0.327 秒，结果为 `no_candidate`，主流程继续完成该次设定的一代演化。另经隔离的 FastAPI Jobs、SQLite 队列记录和 Worker 提交 36 区场景，用 48 个体跑一代，状态为 `succeeded`，进度记录出现补搜和找到 6 塔线路的消息，4 条筛选代表逐条复核通过。任务历史配置保持可解析，已有 FM 的 on/auto/off 规则沿用原任务。

**回归与提交。** CPU 环境运行选线、PILOT、项目配置和助手知识回归，575 项通过。双卡测试覆盖单卡和双卡正式选线。走廊分块评分用例为整个进程配置 2 MiB 显存；与其他 GPU 测试同进程时，进入用例前已分配 8.125 MiB，改动前的基线也会触发同一预算保护。用独立进程按原预算运行时，CPU、CUDA 两项均通过。其余用例在双卡环境同轮通过 652 项，合计通过 654 项，两项依赖本地诊断规则的历史检查跳过。本条随正式选线补搜一并提交，状态为有效。

## 2026-12-07 强约束选线的局部绕行修复

**目的与入口。** 在楼群导致全局随机树连续未取得新候选时，把有限的树尝试用于修复已评价线路的局部禁跨冲突。工程对照在 `outputs/validation/local-detour-20261207/` 下，`replay.py` 校验归档输入哈希并调用正式选线和发布入口，`compare.py` 按端点、规模和种子配对。基线冻结为本地提交 `e2a69f8`。使用 36 楼群的新端点 1796633564762、原端点 1796621672056、普通场景 1796623766968 及 9 楼群留出 1796619631545。对每条筛选代表，按最终塔位独立复核硬约束、曲折系数及当前建筑净距筛选。

**局部几何及任务接入。** 新端点首代中的一个真实候选原有 6 档禁跨违规，另有转角超限。修复在两处绕行，中间两塔和它们之间的完整档段原样保留。独立复核八项违规为零，曲折系数 1.48449，修复耗时 0.209 秒。坐标和完整诊断见 `local-geometry-new-case.json`，地图对照见 `local-detour-comparison.png`。第一次测试发现整线受阻的候选占用了早期预算，随后增加局部窗口筛查、跨代释放预算及成功后才替代树尝试的规则。发布候选通过隔离 FastAPI、SQLite 和内置 Worker 重放新端点的 48 个体、8 代选线。任务成功接纳 1 条修复线，替代 8 次树尝试，最终 4 条筛选代表逐条通过复核。

**原规模回放与重复采样。** 同一 36 楼群新端点，固定 seed 123、1,536 个体、24 代、同一组 16 个 CPU 核，计时从正式搜索开始至导出完成。首个集成版本在成功修复后仅从新修复线填充种群，重复候选从基线的 1,132 个升至 12,477 个，全局重采样从 42.93 秒升至 176.02 秒。回归测试复现了原有父代路径丢失的问题。最终版本先取得原有填充路径，再追加成功修复的线路，重复候选降至 764 个，全局重采样为 46.16 秒。局部筛查和修复共耗时 2.55 秒，12 次尝试接纳 9 条合格线路，替代 72 次全局树尝试。含发布的总耗时分别为基线 575.06 秒、中间版本 773.58 秒、最终版本 592.54 秒。最终版本满足硬约束和曲折系数的前沿从 15 条增至 20 条，筛选代表从 3 条增至 4 条，均为 6 塔。代表的最短三维长度从 1772.42 米降至 1763.85 米。四条最终塔位均经独立评价器复核。详细结果见 `comparison-full-v4.json`。

**多场景与设备。** 两组 36 楼群端点用 48 个体、8 代、CPU 单线程和 seed 123、1001、1002 回放。新端点共接纳 11 条修复线，替代 88 次树尝试，旧端点接纳 33 条，替代 264 次。与同组联合参考前沿比较，IGD+ 中位数在新端点从 0.2652 降为 0.2466，旧端点从 0.3596 降为 0.1658。新端点个别种子的代表方案数减少。普通场景三个种子的完整前沿分别与基线逐字节相同。9 楼群留出在该预算下仍无方案，全局树的 256 次尝试全部保留。10 组最终 CPU 回放发布的 167 条代表均按最终塔位独立复核。新端点小规模任务在同核预热后交错计时，基线与最终版本各两次，含发布耗时的中位数分别为 35.39 秒和 41.03 秒。第二张 RTX 4090 同样回放两组端点，分别接纳 2 条、12 条修复线，发布的 3 条、16 条代表均通过独立复核。GPU 计时受到共享负载影响。配对结果及测试条件见 `comparison-v4.json`、`warm-v4.json`、`comparison-cuda-v4.json` 及 `protocol.json`。

**回归与提交。** 冻结代码经隔离 FastAPI、SQLite、Worker 完成选线，记录见 `jobs-v4-host/acceptance.json`。全仓按设备分组，四核进程通过 1,487 项，19 项需要更多 CPU 线程，在正常资源条件下复测全部通过。另有 47 个强制 CUDA 用例在物理显卡上全部通过。CPU 轮按测试条件跳过 114 项。新增回归覆盖修复成功与失败、重采样路径来源、两处冲突的合法中间档段、转角、净距、预算及取消。本条随正式局部绕行修复一并提交，状态为有效。

## 2026-12-07 强约束楼群中的 Flow Matching 势能引导

**目的和输入。** 检验冻结的 TETCI v3 是否能修复实际穿过楼群的档段。对照为提交 `14e4d1f`。使用 36 个生效楼群的新端点 1796633564762、旧端点 1796621672056 和 9 楼群留出场景 1796619631545。固定场景快照、端点、工程参数、影像对齐版本和模型权重。产物保存在 `outputs/validation/fm-zone-20261207/`，其中 `replay.py` 调用正式搜索及发布入口，对每条筛选代表按最终塔位独立复核。最终计算代码快照清单为 `v3-hashes.json`。

**诊断。** 36 楼群新端点直线距离 1,363 米，原短线自动模式跳过模型。48 个体、8 代和种子 123 下，原版手动开启时产生 56 条 FM 提案，几何初筛通过 0 条。对同场景的搜索账本定位发现，原来以整张旋转贴片必须位于图内为条件，141 个满足局部几何条件的候选只余 1 个。有些候选的塔位合法，只有档段穿楼群，原窗口选择漏掉了这类冲突。原采样还可能大幅改变已有绕行走向，末段几米的修正不足以恢复。

**配对修复。** 在两组端点的已合格线路上分别移动一基塔，得到 7 条只剩一档穿楼的受控输入。正式选窗去重后有 6 个窗口。对同样窗口、4 个种子、每窗每种子 8 条提案，各方法共评估 192 条。沿用原模型采样产生 12 条整线合格提案，仅加入势场为 13 条，仅加入原线局部采样为 5 条，两者结合为 38 条（其中新端点 22 条、旧端点 16 条）。该数为跨种子候选数。结果在 `panel-v3-deployed/` 和三个 `panel-v3-prod-*/` 对照目录，示例图 `fm-local-repair.png` 标出了人工扰动的来源。模型权重和各组提案配额相同。

**自然冲突。** 从真实演化中提取的另一组 18 个窗口共测试 576 条提案，沿用原采样有 0 条整线合格，仅原线局部采样有 9 条，叠加势场后有 10 条。合格提案全部来自同一个局部塔基冲突窗口。另用种子 17019 搜索账本选出两处端点各 4 个未经扰动的困难窗口，各方法测试 256 条。加入势场后无禁跨提案从 6 条增至 32 条，两组整线合格数均为 0，剩余违规包括塔基受阻及档距超限。相应逐案指标见 `panel-search-v3*/` 与 `field-official-{guided,unguided}/`。该测试保留了确实无法通过验收的候选。

**原规模正式选线。** 同一物理 RTX 4090、16 个 CPU 线程、36 楼群新端点、种子 123、1,536 个体和 24 代，原版短线效果由关闭 FM 的任务复现。含导出的总时间为 269.17 秒和 259.56 秒。新版 24 代合计挑选 50 个窗口，100 个提案中有 0 个整线合格，修复器计时 5.78 秒。两组均有 17 条满足曲折系数门槛的前沿、3 条发布代表，代表中最短 1,761.24 米，均为 6 塔。`routes.json` 和 `routes_all_pareto.json` 逐字节相同。单次共享机器计时不足以说明加速。见 `comparison-full-v3.json`。

**跨场景与部署路径。** 48 个体、8 代、两组独立种子（123、14471），两处 36 楼群端点的新版各有 1 条 FM 提案通过整线复核并进入下一代，四次合计 4/226。相比原短线关闭 FM，新端点的两组发布代表由 3、6 条变为 3、3 条，旧端点由 16、18 条变为 15、21 条。9 楼群留出在两种子下均未发布方案。见 `paired-v3-final.json`。隔离 FastAPI、SQLite 与真实 Worker 的短线 GPU 自动任务有 1/74 条 FM 提案合格，3 条最终代表通过按最终塔位的独立复核。CPU 自动任务完成常规搜索，快照含原四项数据。见 `jobs-v3/check.json`。

**回归和已知限制。** 最终实现通过 65 项 CUDA / 通用专项（1 项按设备条件跳过），CPU 选线、楼群及配置回归通过 624 项、84 项按条件跳过。助手同步与选线入口 15 项通过，前端选线回归和生产构建通过。逐塔检查显示，旧端点 31 条消除禁跨的困难提案在正式投影后仍有 99 次塔基受阻，落在道路控制范围、水域或单体建筑。67 次的原始栅格净距在相邻四格均为零。见 `tower-origin-earlier.json`。本记录随楼群局部流匹配实现提交。状态为有效。

## 2026-12-07 强约束 FM 的修复顺序与整线复验

**目的和输入。** 对上一条记录的实现 `7cd299a` 继续检查原规模任务中没有合格 FM 提案的原因。原先任何有禁跨的候选都排在仅塔基受阻的候选之前。最终版让两类候选共享每代既有的 96 次几何预检，在各类内先检查剩余离散冲突较少的线路，空余配额互补。推理、模型、工程门槛和最终复核相同。入口及输入见前条，最终计算快照 `outputs/validation/fm-zone-20261207/frozen-v4`。

**36 楼群原规模。** 新端点种子 123，物理 GPU 0、16 个 CPU 线程、1,536 个体、24 代。最终版从 54 个窗口生成 108 条提案，3 条整线合格且进入下一代，修复器合计 5.60 秒。相比旧软件的短线常规搜索，曲折系数门槛以内的前沿从 17 条变为 19 条，两者都发布 3 条代表且均为 6 塔。按最终塔位独立计算，代表中最短线从 1,761.24 米变为 1,767.80 米，跨越长度最小值从 1,126.30 米变为 1,124.58 米。含导出分别为 269.17 秒和 220.22 秒，是共享机器的单次配对。同样参数再次运行并记录修复前后的塔位，3 条分别来自第 2、5、8 代三个原始候选，原来都是一基塔占地与楼群冲突。3 条均保留窗口外原坐标，发布线路和前沿文件与首次运行逐字节一致。见 `comparison-full-ranked.json`、`full-v4-trace/pairs.json` 和 `fm-real-repair.png`。

**小预算和留出。** 48 个体、8 代，两处 36 楼群端点、两种子共产生 236 条禁区 FM 提案，其中 4 条整线合格并进入下一代。四次任务的筛选代表分别为 3、3、16、20 条。9 楼群留出场景的两次任务经自动引导后仍无硬可行前沿，曲折系数筛选前就为空。真实搜索账本的另一项独立核对表明，两类预选公平分配后，选中的窗口集合可能相同，进入模型的次序仍会影响固定种子下的结果。见 `paired-rank-final.json` 和 `rank-probe-comparison.json`。

**额外塔基势场对照。** 对原先塔基净距梯度为零的困难窗口，在模型的局部采样中尝试引向可容纳完整塔基的像元。试验限制搜索半径并用精确塔盘判断，在原采样配额中同时施加两种引导，仍为 0/256 条整线合格。另取旧端点已经绕开楼群的 31 条失败提案，在正式投影后单独搜索可落塔位置，50 米范围内整线合格 0 条，扩大到 150 米后为 3 条，均来自同一父窗和同一种子。两轮额外搜索单线程共 8.32 秒。生产版本保留楼群的塔基和档段势能；独立试验仅作失败归因。结果见 `footprint-comparison.json` 和 `footprint-limit-diagnostic.json`。

**正式入口与回归。** 在隔离 FastAPI、SQLite 和 Worker 中，GPU 短线自动任务 74 个提案有 1 个合格并入选，发布的 3 个代表按最终塔位复核通过。CPU 自动任务按原策略完成。使用冻结的最终代码再跑四组受控对照，每组 192 个候选，结果仍为 12、13、5、38 条整线合格。独立工作树的 CPU 选线、楼群、PILOT 和配置回归 629 项通过、84 项按条件跳过，CUDA 及助手入口专项 85 项通过、1 项按设备条件跳过。前端选线测试和生产构建通过。任务记录见 `jobs-v4/check.json`。

**独立种子原规模复测。** 种子 14471，物理 GPU 1，两版本依次使用相同的 16 线程、1,536 个体和 24 代。旧版 319.62 秒，新版 338.30 秒，均含导出。新版 172 个 FM 候选中 1 条合格并入选，修复器用时 6.94 秒。曲折系数门槛内前沿从 34 条增至 36 条，最终都展示 3 条。代表中最短线从 1,759.34 米变为 1,760.59 米，跨越长度最小值从 1,126.76 米变为 1,125.88 米。两个原规模种子下的全部 106 条原始前沿记录及 12 条最终展示记录，均使用相同冻结代码、输入和工程约束按局部米坐标独立复核，八项违规为零。证据见 `paired-final-full.json`、`quality-full-independent.json` 和 `quality-full-known.json`。两种子计时变化方向相反，本次验证支持局部修复能力，未证实总体加速。本次成果保存于独立实验分支，状态为有效。

## 2026-12-07 新增塔基的水体外缘退距

- **目的与入口**　验证新增塔基控制圆外缘至地图水体的最短水平距离。几何用例在 `tests/test_routing_water_setback.py`；苍南实景验收脚本为 `outputs/validation/tower-water-setback-20261207/verify_shore.py`，调用正式选线及发布入口，结果保存在同目录的 `final/`。
- **边界与工作流**　直岸与岸角均测试不足、等于和超过 5 m。CPU 参考评价、Numba 批量评价、张量评价和节点检查结果一致。退距为零时塔基接触水体仍违规。宽 3 m 的平直河带在不同塔基退距下均记录 3 m 跨越。使用同一场景快照分别以 0、5、2 m 重评外缘净距 2 m 的塔位，结果依次为可行、不可行、可行。违规明细记录塔号、净距和门槛。
- **独立实景验证**　苍南 1800 × 1800 场景含 80,723 个水体像元。将类别 5 矢量化，用 Shapely 在完整水域上独立计算点到水体的距离并减去塔基半径 10 m。种子 20261207 的岸边与全图样本共 1,978 个，其中原可落塔 245 个，新门槛剔除 20 个。参考与编译评价的可行性均与独立计算逐点一致。正式 CPU 选线采用最大档距 115 m、种群 32、4 代、种子 123。发布 32 条线路，逐一复核原始及筛选、地形精修版本中的 79 条塔位记录，最小净距 5.100725957 m。复跑结果见 `final/verification.json`。
- **回归与提交**　选线提交、重评、缓存、发布和单卡张量等联合回归通过 207 项，单卡环境跳过的分片用例随后在双卡上通过。双卡专项共 12 项通过。额外的大规模苍南回归在单卡完成种群 1,536、24 代和 163,484 次评价，前沿经参考评价器复核通过。双卡阶段触发显存保护，退出后两卡各有其他进程占用约 22 GiB 显存，本次未取得满规模双卡结果。单独重建本次提交的代码后，核心 CPU 回归 39 项通过，CUDA 用例按环境跳过，前端选线回归通过。前端选线用例、生产构建及助手的单项模型评测通过，助手结果保存在 `outputs/agent_eval/routing-water-setback-live-20261207/`。本记录随水体退距实现提交，状态为有效。

## 2026-12-07 选线逐塔投资预算与案例往返验收

- **目的与入口**　核对从候选搜索到案例发布使用同一预算。确定性用例在 `tests/test_routing_tower_pricing.py`、`tests/test_routing_terrain_refinement.py`。浏览器通过选线参数面板调用正式重评、另存、案例导入和 CSV 导出。验收产物在 `outputs/validation/tower-investment-20261207/`。
- **计价与优化**　参考、编译 CPU 和张量 CPU/CUDA 评价覆盖四种塔型、零塔直连、塔基边缘坡度、三个阈值取等和缺失 DEM。默认示例为 10 + 39 = 49 万元。相同塔数的线路按预算区分，较多塔也可以更便宜。地形精修拒绝使整线预算从 39 升到 40 万元的联动移动；人工移塔后，两侧邻塔的塔型与总价随几何重算。
- **浏览器验收**　使用独立的 128 × 128 合成场景、FastAPI 和 Worker。第 1 基塔为平地直线塔，第 2 基为海拔 906 m 的覆冰山地转角塔。将山地转角塔单价改为 22.25 万元/基后，预算为 10 + 44.5 = 54.5 万元。重新打开案例，逐塔核对 CSV 中的塔型、覆冰、转角、坡度、海拔、单价和金额。代表线路 1 的 K 为 1.073；多成员走廊用例另核对代表编号及对应 K。原评价、重开评价与导出分别见 `before.json`、`reopened.json` 和 `routes.csv`。
- **回归与提交**　计价、地形微调、跨线复核和案例保存的联合专项共 77 项通过。前端生产构建、选线交互、排序筛选、收藏及已保存工作区浏览器回归通过。助手按默认单价回答 49 万元，记录在 `outputs/agent_eval/routing-tower-investment-20261207/`。CPU 综合回归 665 项通过，85 项跳过，3 项跨水种线、导航及删塔用例失败；在计价前提交 `67d9da9` 的独立检出复现这三项失败。CUDA 综合回归中两个显存预算用例在独立进程复跑通过。本条随逐塔计价实现提交，状态为有效。

## 2026-12-07 方案手动改塔型与钢管塔单价验收

- **目的与入口**　在同一条已生成线路上修改塔型并重算投资。验收使用选线页面、重评服务、案例另存与 CSV 导出。确定性回归见 `tests/test_routing_tower_pricing.py` 和 `tests/test_routing_workspace.py`。
- **结果**　在两基塔合计 49 万元的案例中，第 1 基改为钢管塔、普通直塔、转角塔，整线依次为 59、49、54 万元；恢复自动判定后为 49 万元。钢管塔初值 20 万元/基，改为 27.5 万元/基后整线为 66.5 万元。重新打开另存案例并导出，逐点明细记录了人工指定、单价及金额。独立用例中两基钢管塔分属平地、覆冰山地，按同一单价分别计 27.5 和 55 万元。
- **产物与提交**　浏览器验收和 CSV 见 `outputs/validation/manual-tower-type-20261207/`。集成回归通过 86 项，前端选线交互及生产构建通过。内置助手已验证能说明普通查看模式的入口和默认单价，见 `outputs/agent_eval/routing-manual-steel-20261207-final/`。记录随手动改塔型实现提交，状态为有效。

## 2026-12-07 既有架空线并行退距与交叉验收

- **目的与入口**　在苍南 1800 × 1800 的场景快照加入两条测试中心线，核对并行避让和横跨能否同时成立。脚本 `outputs/validation/parallel-clearance-20261207/verify_parallel.py` 调用正式选线入口 `launch_routing_run`，逐档用 Shapely 独立复算距离。
- **配置与结果**　种子 123，种群 32，4 代，最大档距 200 m，夹角分界 30°，跨越影响带为零。退距为零时共发布 22 条，包含平行间距为 2 m 的直连。改为 5 m 后共发布 25 条，独立检查未发现不足退距的档段，其中 22 条仍与既有线发生平面交叉。两轮任务、线路和对照统计保存在上述脚本同目录。
- **回归**　CPU 参考、编译和 CUDA 张量、候选档段筛查、界外导入、禁跨区重复命中及塔基水体退距等专项 66 项通过；任务配置、工程报告、重新评价、发布及助手同步回归 73 项通过。合入当前工作区后，扩大回归中的 194 项一次通过，另 1 项双卡用例受其他进程占用显存触发保护，在显存释放后按原配置复测通过。前端选线交互测试和生产构建通过。助手评测 1/1，回复核对了反向平行间距不足和正交跨越处垂直净空待校核。
- **相关提交**　与选线并行退距实现同次提交。**状态**　有效。

## 2026-12-07 选址与选线人工调整记录验收

- **目的与入口**　在独立的 128 × 128 合成场景中，通过浏览器、FastAPI、Worker 和 SQLite 检查调整理由能否随方案回看，以及先保存的理由能否收到匹配的评价。确定性回归入口为 `tests/test_adjustments.py`。
- **浏览器结果**　同一手动站址连续顺时针旋转 32°、8°，两轮分别保留各自的理由和起止朝向。给一条两塔线路增加一基塔，先保存理由，重评完成后该条记录的投资预算由 49 万元变为 69 万元。线路另存为案例再打开，原理由及新增塔号仍可查。记录见 `outputs/validation/adjustments-20261207/browser-records.json`。
- **回归与提交**　后端及助手相关专项 131 项通过，前端选线、工作区回归及生产构建通过。用 `experiments/agent_eval.py` 对上述两类记录各查询一次，助手均引用了对应记录，能解释旋转方向和预算增量。结果见 `outputs/agent_eval/adjustments-20261207/`。本条随人工调整记录实现提交，状态为有效。

## 2026-12-07 常规补搜失败后全图寻找合格塔位

- **目的与入口**　在软件分支的正式初始化中接入全图补救，核对原本有方案的任务和上轮四个没有展示方案的任务。以 `358f76d` 为软件基线，冻结对照见研究验证分支的 `897876b`。脚本 `outputs/validation/cascade-release-20261207/acceptance.py` 读取原任务快照并核对输入哈希，不替换搜索组件，调用 `routing_search` 和正式导出器。`verify.py` 复核实际发布的端点、逐塔坐标哈希、硬约束、曲折系数和任务建筑净距。各任务使用 CPU、2 线程、种群 48、8 代、种子 66031。
- **已知有解与受阻的任务**　润泽变初始种群已有解，保留原有 5 条；协作原端点常规补搜成功，保留原有 12 条。两组导出的塔位与原方法逐坐标一致。9 楼群的另一对端点、灵江、协作穿楼端点由原来 0 条分别得到 13、6、9 条。9 楼群开发端点另得 5 条。正式入口七组输出均与各自冻结对照选用的成功方法或无解结果一致。初验发现 1,200 万次档段检查会截断已知有解的 9 楼群任务，根据其实际需要的 2,056 万次调整了额外预算，仍保留独立墙钟和图规模上限。
- **50 m 建筑净距案例**　固定两端直线距离 923.24 m，允许水平总长 1,384.86 m。正式全图补救在 8 m 走廊的末十层均找不到净距合格的塔位，直接跳过无效的档段组合。随后照常跑满 8 代，16 条硬可行的 Pareto 线路均低于曲折系数上限，其中最好的最小建筑净距也只有 22.56 m，最终展示 0 条。独立 2 m 网格找到 151 个单档可以接上终点的合规塔位。再对整个允许区域按 1 m 单元做保守放宽，允许塔心在格内任意移动，忽略禁跨与转角。两种几何计算均得出当前终点附近与外部可能塔位之间至少相距 512.90 m，外部直接接终点也至少 507.03 m，超过最大档距 400 m。去掉旧任务未记录的额外水体退让，两片间仍至少 493.84 m。诊断针对该版地图、固定端点和这些门槛；软件在通用场景中仅报告搜索及预算结果。
- **复核产物**　各轮导出、坐标比较和几何证明保存在 `outputs/validation/cascade-release-20261207/`。其中 `verified.json` 核对七组发布结果，`diagnosis/README.md` 包含固定输入、两种独立推导、逐层数据及断口图。
- **服务与回归**　隔离 HTTP API 向内置 Worker 提交九楼群任务，核对楼群和共享线路版本。任务约 61 秒完成，37 条候选通过筛选，发布的 13 条代表逐条通过参考评价，端点、编号、曲折系数、塔位坐标与直接回放一致。见同目录 `api/verified.json`。配置、初始补搜、走廊及严格复核专项 119 项通过。扩大 CPU 回归 690 项通过、87 项跳过、4 项失败，四项均在父提交以相同断言复现。三项水域夹具沿用旧退距预期，显式恢复零退距可复现原行为；另一项要求对既有线上的塔位免做精确复核，实际拒绝该塔位的结果正确。记录随正式补救实现提交，状态为有效。

## 2026-12-16 电压分档、楼群退距和逐塔覆冰验收

- **目的与配置**　在独立分支 `feature/voltage-routing-engineering`（基线 `1bc648d`）验证工程方给出的两档电压参数。验收入口为 `tests/test_routing_engineering_profiles.py`、`tests/test_routing_highrise_clearance.py`、`tests/test_routing_regional_icing.py` 和隔离浏览器。原始验收数据位于 `outputs/validation/voltage-engineering-20261216/`。本条随功能提交，状态为有效。
- **逐塔计价与退距**　同一条两基塔线路，在 110 kV 档为山地直线塔 45 加平地转角塔 110，共 155 万元，在 220 kV 档为 70 加 150，共 220 万元。覆冰不增加这两档的新线路预算。标量 CPU、编译 CPU、张量 CUDA 和独立 GEOS 对 178 条真实候选、812 档的退距违规判断一致。固定九楼群案例旧前沿中 37 条逐档复核均未达到新档 10 m 门槛。另一个十楼群案例有 53 条硬可行前沿、3 条筛选结果。苍南并行 15 m 案例有 51 条硬可行前沿、7 条筛选结果。各组相同坐标和种子记录见 `clearance/backend_parity.json` 及各组 `audit.json`。这些结果仅适用于冻结数据、端点和各自的搜索预算。
- **覆冰推定**　六套分档表的 36 个海拔分界分别核对略低、恰等和略高三种情况。按同一 50 年重现期、450 m 海拔实测软件的跨河判区，南岸为 10～15 mm，中部为 15～20 mm，河中为待核。温州 14 个地理点及原始 DEM 取样见 `icing/verified.json`。重复构建得到相同图版字节。示意图及工程判读边界见 `icing/acceptance.md`。
- **界面和旧案例**　在 Chromium 中切换两档、保存自定义参数，随后将 73 条历史线路按 220 kV 全部重评另存。73 条线路的全部 XY 坐标和点角色不变，原案例文件 SHA-256 不变。新案例记录了 401 基塔的覆冰信息、83 条楼群退距违规和 73 条线路的边导线净距待核提示。证据见 `ui/artifact-check.json`、`ui/browser-result.json` 和三个界面截图。预览场景「协作」两档价格和退距已恢复工程默认，重现期为此次验收选择的 50 年。
- **回归与实机核对**　选线、助手、工程配置、场景区域与共享线路、收藏和旧案专项累计 594 项通过。两项依赖未随仓库分发的 R3 历史诊断脚本，按测试条件跳过。单卡与双卡分别完成苍南正式测试，各跑 24 代、163484 次评价，最终候选逐条通过参考评价。JUnit 记录为 `routing-first.xml`、`routing-second.xml` 和 `cangnan-cuda.xml`。前端生产构建及选线、收藏、助手、工作面板、场景快照五个回归套件通过。两个已有跨水微型场景在基线也无法满足当前默认退距，验收夹具改为显式声明其水体退距。

## 2026-12-16 可编辑的覆冰建塔成本默认表

- **目的与入口**　在 `feature/voltage-routing-engineering`（基线 `5d3b25b`）验证全局系数编辑、金额换算、选线优化及归档沿用。接口与正式任务入口回归见 `tests/test_icing_pricing_settings.py`，多端评价见 `tests/test_routing_icing_costs.py`。验收产物保存在 `outputs/validation/icing-pricing-20261216/`。本条随本次实现提交，状态为有效。
- **设置与冻结**　每档电压含五种塔型、七个已判冰厚档和一行冰厚待核暂估。浏览器验证 110 kV 山地直线塔参考金额 67.5 万元对应 1.5 倍，输入 61.7 万元后按 61.7/45 的完整精度保存。切换单位、取消、刷新、独立保存 220 kV 以及两人同时编辑同档均有测试。新选线使用那一刻的系数与场景基价；普通重评与收藏沿用原系数。缺表的历史电压任务仍按原基价。
- **优化与跨区**　在固定的两条可行候选中，将 110 kV 平地直线塔第二冰厚档从 1.5 调至 2，投资从 97.5 万元变为 130 万元，另一条维持 110 万元，投资排序随之反转。同一 450 m 测试 DEM、50 年重现期下，跨瓯江北岸、河中和南岸的塔分别按各自测试系数计价，河中标明暂估。无效 DEM 保持预算无效。精修拒绝使当前计价口径下的整线预算上升的移塔。
- **实景核对**　使用 `verify_real_prices.py` 回放上一轮冻结的润泽变十楼群与苍南既有线路场景，对最低冰厚档两种转角塔分别试设系数。在 104 条线路、317 基塔上，独立逐塔公式、参考 CPU、编译 CPU 与 CUDA 的整线投资一致。两种试设系数仅用于验收。结果见 `real-route-prices.json`。
- **浏览器与回归**　Chromium 以 220 kV 将「协作」的 73 条真实历史线路按验收用最低档 1.25 倍另存，核对 401 基塔的坐标和投资、原案例文件哈希。第一条线路从 750 万元变为 937.5 万元。验收副本的全局系数已恢复出厂值，新案例仍保存 1.25 的原始验收快照。详见 `ui/browser-verification.json`、`ui/case-verification.json`。两组不重叠的后端专项分别通过 199 项和 117 项，JUnit 记录在 `settings-routing.xml`、`evaluator-regression.xml`。前端构建与交互回归通过。

## 2026-12-16 工程参数与覆冰计价主线合并验收

- **目的与版本**　以验收服务原版本 `1bc648d` 为基线，复核 `5d3b25b` 和 `0c1fb09`，在 `integration/voltage-acceptance-20261216` 独立验收。首轮测试中开发树的走廊配置发生变化，首次全量报告不作为验收依据。其余并行开发未纳入。下列结论与修正随本条一同提交，状态为有效。
- **复现和修正**　刚打开协作场景即按新规则另存重评，可与后台选址可行性图抢占计算锁并返回 HTTP 409。选线时不再预加载未打开的选址图，提交在短暂占用时最多等待两秒，保留活动任务互斥与锁内版本校验。隔离 Chromium 重放提交返回 202，重评成功。连续重评只保留一个自动电压标记。离线制图统一使用 `data_tools.scene_coordinates.projection`，运行 `python -m data_tools.build_wenzhou_icing_zones` 重建文件与已发布图版 SHA-256 完全相同。
- **回归**　在 `torch311` 中运行 `pytest -q tests`，其中正式苍南实景用例单独运行，合计 1806 项通过，10 项跳过（旧苍南夹具 2、独立 PostgreSQL 6、历史 R3 规则 2）。单卡及双卡各完成 24 代、163484 次评价。另跑 `pytest -q masking_pipeline/tests` 通过 45 项及 36 个子测试。测试用例显式指定新任务的电压和重现期，水域绕行单测单独设零退距以隔离跨越目标，路径测试隔离用户数据库。修正后的提交互斥、任务、坐标专项 30 项和后续案例、保存与计价专项 97 项均通过。前端生产构建和全部 8 组非浏览器测试通过。
- **实景**　`backend_parity.py` 核对 178 条线路、812 档，参考 CPU、编译 CPU、CUDA 评价一致，独立几何判定吻合。`verify_real_prices.py` 核对 104 条线路、317 基塔的逐塔公式与三种评价器。隔离浏览器执行 `ui/browser.mjs` 和 `ui/review-browser.mjs` 检查金额换算、并发编辑、刷新、取消与重评另存。220 kV 历史案例按测试系数 1.25 另存 73 条线路、401 基塔，首条 750 万元变为 937.5 万元，坐标与来源文件不变。新建 110 kV CPU 任务后立即恢复默认表，27 条线路、188 基塔仍使用提交时的测试系数。测试没有修改验收服务的计价表。
- **验收文件**　`outputs/validation/voltage-merge-20261216.ahSUhb/` 中的 `acceptance.xml`、`cangnan.xml`、`masking-final.xml`、`green.xml`、`name-green.xml`、`backend_parity.json`、`real-route-prices.json` 和 `ui/` 保存本轮结果。

## 2026-12-16 楼群退距下的全图补救带状加细

- **目的与入口**　110 kV 楼群退距 10 m 时，灵江、协作穿楼和协作弦线三处任务在全图补救的细层超出图规模上限，没有初始种子。本次在 `feature/voltage-routing-engineering`（基线 `0c1fb09`）加入带状加细，口径见 `markdown/ALGORITHMS_MODULE_SUMMARY.md`，带宽 `routing_global_recovery.corridor_band_m` 取 60 m。探针 `outputs/validation/band-recovery-20261216/check_initial_feasible_voltage.py` 读取原任务快照，按 110 kV、50 年重现期设置电压参数，只运行到初始化补救结束。各任务用 CPU、2 线程、种群 48、种子 66031。确定性回归见 `tests/test_recovery_corridors.py`。
- **默认预算结果**　并行退距统一取 10 m。楼群退距 10 m 时，灵江由预算耗尽变为找到 13 基塔的合规种子，耗时 108 s。两处九楼群任务仍在整体加细层被证明无解。协作穿楼和协作弦线在 2 m 带内找到走廊，但塔位采样都接不出种子，仍为预算耗尽。楼群退距为零时，五个任务都与改动前一样找到种子。灵江和九楼群开发端点原本在 4 m、2 m 层超限即停，现在继续在带内加细，种子塔数分别由 10、12 变为 9、11。
- **加大预算诊断**　图规模上限放宽到 8 亿对、墙钟 600 s 后，协作弦线可整体加细到 1 m，放宽图找不到走廊，证明 10 m 楼群退距下无可行线路。协作穿楼的 2 m 整体图达 14.1 亿对，转入带状加细，1 m 带内找到走廊但接不出种子。此时首版代码把结果报成「无候选」，而带状结论不能证明无解。修正后，一旦转入带状加细即把预算项记为 `corridor_band`，最终结果为预算耗尽。带宽改为 15、25、40 m 时，两处协作任务仍为预算耗尽。楼群退距 15 m 时，灵江在默认预算和加大预算下都是预算耗尽：2 m 整体层仍有走廊，但塔位接不出种子。
- **220 kV 说明**　归档快照的共享电力线只抽取到 10 m 退距范围，按 220 kV 回放并行 15 m 会被快照校验拒绝。这里只把楼群退距设为 15 m 作对照。协作弦线端点距楼群仅 10.17 m，220 kV 下会在搜索前被拒。
- **产物与回归**　各轮输出与补救统计在 `outputs/validation/band-recovery-20261216/runs/`。走廊、全图补救、初始化补救和配置专项 115 项通过。助手说明不涉及补救内部预算项，无需同步。本条随带状加细实现提交，状态为有效。

## 2026-12-16 强约束方向引导试用对照

- 目的与版本　对照验收主线 `9c64cf1` 和独立分支带状加细 `b6a8288`。入口 `experiments/replay_directional_recovery.py` 指定历史输出根目录、案例、种子、输出目录和 `--small`，从冻结快照核对 SHA256，调用正式选线、导出和逐条 CPU 复核。保留原任务算法，固定 110 kV、50 年、10 m 退距、CPU 两线程、48 个体、4 代、种子 66031、关闭 FM。
- 结果　`outputs/validation/directional-20261216/quick/{v0,v1}/` 两组各八例均完成。灵江从 0 到 4 条，另一组楼多和润泽变分别保留 3、7 条，最新楼多、协作穿楼、协作弦线及两个九楼群均无展示结果。同期 `baseline.py` 对最新楼多 2 m 走廊复核，547×1650 对有 295695 对转角无效，仅 7 对通过楼群检查且均超角。带状加细移植专项 77 项通过。状态为有效，脚本与本记录同提交。

## 2026-12-16 方向补救 A，先判转角和长度

- 目的与入口　以前一条回放脚本和同一小规模设置比较 `b6a8288` 与本阶段。输出目录 `outputs/validation/directional-20261216/quick/a/`。
- 结果　楼多首轮预筛 295695 对转角，三层走廊累计档段精查由 2717550 到 1944724，补救 90.2 到 67.9 秒。协作精查 10975043 到 617360，补救 120.0 到 46.8 秒，两例仍未接通。灵江补救 111.3 到 62.6 秒，保持 4 条及最低 1100 万元。耗时为同机回放，受负载影响。新增逐方向穷举与转角先行测试、全图补救测试合计 10 项通过，另核对初始化接入。状态为有效，改动随本条提交。

## 2026-12-16 方向补救 B，粗图分流与备用走廊

- 目的与入口　沿用方向补救 A 的三例小规模端到端回放以及 `tests/test_directional_recovery.py`。粗图复用原始下界，生成左右、宽度和落塔引导，原通道失败后依次在候选带内加细。复用保守禁跨内部栅格排除确定穿障的档段。
- 结果　`outputs/validation/directional-20261216/quick/b/` 灵江 25.3 秒得到种子，4 条最低 1100 万元不变。楼多尝试 5 种偏好仍接不通，协作在备用带用尽 120 秒。新增共享入口、备用通道和保守栅格对照，连同配置、走廊、全图及初始化补救共 82 项通过。本轮为逐项对照，参数尚未标定。状态为有效，改动随本条提交。

## 2026-12-16 方向补救 C，向前预判

- 目的与入口　以 `0af2671` 为对照，复用三例小规模回放，按真实可接出口、转角余量、已行进长度确定塔位扩展顺序，所有原方向均保留。
- 结果　`outputs/validation/directional-20261216/quick/c/` 灵江补救 24.5 秒，展示 4 条，最低 1100 万元；楼多及协作仍无解输出。协作第一次回放进程中止，单独复跑完成。方向与全图补救测试 15 项通过。状态为有效，改动随本条提交。

## 2026-12-16 方向补救 D，双向接塔

- 目的与入口　方向预判后仍未连通时，从两个端点构造独立前缀，按真实相向方向、长度与精确档段相接。复用三例回放与方向测试。
- 结果　`outputs/validation/directional-20261216/quick/d/` 灵江保留 4 条、最低 1100 万元；楼多及协作仍为空。构造的同方向组丢失较长前缀案例由单向 0 条恢复合规线路，左右两端超角均拒绝。方向和全图测试合计 18 项通过。状态为有效，改动随本条提交。

## 2026-12-16 方向补救 E，断点局部回退

- 目的与入口　以 `tests/test_directional_recovery.py` 构造不同的首个受阻塔位，固定端点、已连通的外部塔位、档距和长度约束，局部重采样有限次。额外塔位仍经正常造价和硬约束评价。
- 结果　移动一基、移动两基、增加一基分别接通，插塔也超档距的反例及重复断点仍未接受。方向和全图测试共 22 项通过。状态为有效，实现与记录同提交。

## 2026-12-16 方向补救 F，冻结参数、成对回放与试用验收

- **版本与入口**　验收主线 `9c64cf1`、带状加细 `b6a8288`、方向补救 `cd4320b` 加本条同提交的标定、掩膜复用和断点修正。独立分支 `experiment/directional-corridor-recovery`。产物在该工作区的 `outputs/validation/directional-20261216/`。下文路径相对该目录。使用 `torch311`。回放脚本取自本分支，运行时将 `PYTHONPATH` 指向被测版本。每条任务用同一原始快照，逐文件核验，冻结场景元数据、任务配置和输入哈希。三个版本之间按案例与种子核对输入指纹。
- **独立标定**　`experiments/calibrate_directional_recovery.py` 从 E 阶段配置出发，6 个独立构造的小型通道各重复 3 次，按场景成功次数、耗时中位数和精查次数顺序选参。结果见 `calibration.json`。参数写入默认配置后，在边界修复版复查，单走廊成功 9/18，最多 3 条或 5 条都是 18/18。重复相同的确定性输入只检验稳定性。部分参数用时非常接近，不据此推断其他场景的最优参数。
- **边界修复**　同一任务按步长复用压缩掩膜，逐次与新建掩膜比较。新反例发现可跳层数有余时，终点无法到达却跳过了局部修复。修正后移动最后一基即可接通。极小去重距离曾导致采样分配超过数组上限，现使用几何精度下界和网格点数上限。新增回归见 `tests/test_directional_recovery.py`。边界修复后重跑方向版全部 24 次，结果与修复前 `formal/e/` 的展示记录一致。
- **正式回放**　`experiments/replay_directional_recovery.py` 使用原任务算法、种群 1536、24 代、种子 123、66031、66032，各任务 CPU 两线程，关闭上下文缓存和 FM。110 kV、50 年，楼群与并行退距均为 10 m，曲折系数上限 1.5，全图补救共享 120 秒。共 8 组 × 3 种子 × 3 版，详见 `formal/{v0,v1,final}/`、`compare.py`、`results.csv` 和 `directional-report.html`。按发布清单取地形微调后的实际坐标，独立 CPU 复核全线和端点。三版合计 151 条展示记录全部通过，含重复方案。方向版与带状加细版全部 57 条记录逐条一致，包括塔位坐标、长度、塔数、曲折系数与造价。主线可展示的方案全部保留。

| 任务 | 主线成功次数 | 带状成功次数 | 方向成功次数 | 方向版三次展示条数 | 最低塔价中位数（万元） | 全图补救中位秒数，带状 → 方向 |
| --- | ---: | ---: | ---: | --- | ---: | ---: |
| 楼多原端点 | 0 | 0 | 0 | 0、0、0 | — | 90.7 → 37.6 |
| 协作穿楼快照 | 0 | 0 | 0 | 0、0、0 | — | 120.0 → 68.4 |
| 灵江 | 0 | 3 | 3 | 6、7、7 | 880 | 111.1 → 26.3 |
| 楼多另一组端点 | 3 | 3 | 3 | 3、4、4 | 770 | 未触发 |
| 润泽变 | 3 | 3 | 3 | 5、13、8 | 245 | 未触发 |
| 九楼群 A | 0 | 0 | 0 | 0、0、0 | — | 1.7 → 1.8 |
| 九楼群 B | 0 | 0 | 0 | 0、0、0 | — | 2.2 → 1.8 |
| 协作弦线 | 0 | 0 | 0 | 0、0、0 | — | 41.2 → 26.5 |

- **判断**　楼多原端点、协作穿楼共 6 次方向版回放的可行数和最终曲折系数剔除数均为零。1 m 层仍超图规模，应用报告预算受限。仅把时间改成 240、360 秒，分别约 37、68 秒即结束，两例仍无合格种子。单独的对照诊断将楼群退距置零、保留禁跨，两例都能找到种子，未改变正式规则。含导出与复核的中位总耗时，带状到方向依次为楼多 274.4 → 216.3 秒、协作 314.3 → 258.2 秒、灵江 289.3 → 190.2 秒。同机多任务并发，耗时仅供参考。
- **额外离线诊断**　`baseline.py` 在楼多快照 `1797397520514` 的一个瓶颈抽样 902550 对，7 对档段合规，均无法同时转弯。另用 `portalgraph.py`、`verify_cuts.py`、`verify_margin.py`、`bounds_margin.py` 做方格覆盖，按半对角线加余量缩小塔基与退距并放宽档距，固定端点单独计入。楼多离开起点区的出口塔距起点至多 19.60 m，直接接入后转角超过 90°，只多一基又不满足塔间距，因此前缀至少约 40 m。放宽其余转角等条件后，在长度上限额外增加 2 m 到 1390.38 m 的图上，仍无法在限长内接通。协作快照 `1796619329140` 的跨分区候选共 10902844 对，按 2、1、0.5 m 细分后剩余 201、130、0 对。两项只支持原冻结输入的离线判断，不改变应用状态，不外推到已更新的地类或其他接入点。
- **隔离试用**　仅使用独立前端 15587、后端 18587、独立 SQLite、场景副本及结果目录。用 48 个体、4 代的界面验收任务验证正常提交、取消、重启试用后端后的案例恢复及地图定位。灵江、楼多原端点、协作穿楼历史、楼多另一组端点分别显示 7、0、0、3 条，四个报告入口在 Chromium 中逐一打开并核对。原协作地图的地类版本已经改变，旧楼群直接提交返回 409，另按历史快照恢复独立副本并核对版本后运行。此组试用任务与正式回放分开统计。
- **回归**　初次误用实验线程上限启动全套测试，超过两线程的任务报错。恢复标准环境后 `tests/` 1835 项通过，另有已独立通过的苍南单卡与双卡实算 1 项。10 项跳过，分别缺独立 PostgreSQL 测试地址、旧版苍南场景和历史 R3 诊断规则。掩膜测试 45 项通过。参考评价、编译 CPU 与 CUDA 对 178 条线路、812 档一致，完整既有线路的 220 kV 对照任务发布 7 条。前端选线、问题快照、助手窗口测试及构建通过，仍有构建分块体积警告。核对助手协议，本次没有增改可见字段、工具或目标。
- **验收结论**　成功案例与成本要求通过，但两组指定难例均为 0/3，未达到至少一组包含种子 123 且成功两次的门槛。只保留独立分支与试用，不合入验收主线。状态为有效。

## 2026-12-16 加速补救合入主验收软件与避障折线对照

- **范围**　用户确认保留灵江出线能力。将本地 `master` 从 `9c64cf1` 快进到已验证的 `adb67de`，采用上一条对照中的完整方向补救配置。原两组目标难例未解的结论不变，工程约束、计价和发布规则不变。未增加二次规划求解或新的交互参数。助手仍按 `agent/prompts.py` 的全图补救规则解释，预算中止不能证明无解。状态为有效。
- **合并前对照**　产物位于 `outputs/validation/route-speed-merge-20261216.Is1Akf/`，以下路径相对该目录。`speedcompare.py` 用种子 66031，读取与上轮一致的 110 kV、50 年、10 m 退距历史输入，仅对比全图补救。沿用主线原覆盖范围、只做来向预筛等精简加速时，灵江、楼多、协作都没有合格种子。完整版在灵江用 24.62 秒找到 13 基塔的合格种子，楼多与协作仍未找到。上轮的 111.1 秒是带状加细版的灵江补救中位数。原主线在灵江提前超出图规模预算，未找到合格线路。新增搜索在部分场景会多耗时。
- **测试**　`torch311` 中的选线补救、配置、插件、助手、重评、楼群和既有线路专项在沙箱内卡在接口测试，停止该进程后使用本机隔离测试库重跑，243 项全部通过，见 `preflight-api.xml`。前端生产构建、选线和问题快照测试通过，仍有分块体积提示。合入后从主工作区复跑补救专项 104 项通过，见 `merged.xml`。`experiments/replay_directional_recovery.py` 用 `--small --case ling --seed 66031` 在独立输出目录回放，48 个体、4 代、CPU 两线程、关闭 FM。展示 4 条，最低塔价 1100 万元，输入指纹和各条线路的完整复核记录与试用分支同配置一致，见 `merged/ling/66031/audit.json`。
- **服务切换**　复查 14 个场景的计算状态和已知任务状态均无在途任务，备份收藏和设置数据库后更新 8010、5176。前后场景编号和用户数据表行数一致。通过前端代理实际计算苍南站址指标、解析选线参数和查询覆冰系数，结果逐项相同。独立 Chromium 从主页面进入选线成功，见 `live.json`、`before.json`、`after.json`、`after-merge-ui.log`。试用实例与主验收数据保持隔离。
- **离线避障折线对照**　`guide_only.py` 在冻结快照上只将楼群作为行线障碍，按 1 m 八邻接网格、欧氏边长用 Dijkstra 求路径，简化折线后逐档核对与楼群的实际最小距离。将每个内部折点当作一基塔，由 `plot_guide.py` 调用参考评价器独立复核。楼多、协作穿楼、灵江的示例折线最小楼群距离分别为 10.51、10.68、10.54 m，分别有 55/56、16/17、15/15 个折点无法直接落塔。灵江示例折线水平长度 1094.6 m，另有 1 档违反既有线路约束。合入后小规模回放的线路 `route-000147` 水平长度 1170.6 m、10 基塔，整线复核通过。对照图见 `ling-comparison.png`。该试验不判断其他布塔方式能否接通，没有将示例折线注入正式算法。

## 2026-12-16 曲折系数改为决策筛选

- 目的与版本　从 `35c212e` 建立 `experiment/safe-corridor-siting`。本条同提交取消初始化合格性、局部绕行、FM、微调及展示中的强制长度门槛，原短线搜索范围保留。后续连续求解只在隔离分支试验。
- 入口与配置　torch311 运行初始化、三模式、筛选案例、FM 冲突窗口、输出、局部绕行、交叉计数、平坦度和常规补搜九组 pytest；前端执行 test:routing、build 和 ranking_browser.mjs。独立工作区的 `outputs/validation/safe/` 保存 unit2.log、ui1.log、build1.log。真实端点样本由 `experiments/qualify_safe_corridor.py freeze` 在五个原始快照独立生成，随机种子 123，参考解和端点分别保存在 cases/。
- 结果　114 项通过，缺少本地历史诊断规则的 2 项跳过。前端测试、构建及八种浏览器布局通过，构建仍有大分块警告。浏览器把 60 条调整为 6 条再恢复到 11 条，另存重开后仍保留 11 条，重置恢复 60 条。独立样本有 18 条正式评价通过的参考路线，尚未依据主线失败情况选取验收集。状态为有效。

## 2026-12-16 强约束选线的不限长补搜、连续布塔与决策筛选

- **目的和版本**　在独立工作树 `experiment/safe-corridor-siting` 上验证能否找回已知有解的困难端点。基准为 `35c212e`，接续 `dca9f75`，补救与下述回归用例随本条提交。现用主验收服务未切换。状态为有效。
- **冻结与回放**　以下路径相对本工作树的 `outputs/validation/safe/`。用 `experiments/qualify_safe_corridor.py freeze` 在楼多、协作穿楼、灵江、九楼群 A、润泽变的历史地图上用独立抽样图寻找受阻的端点对，正式评价器逐条确认参考解，参考塔位与仅含端点和输入哈希的清单分开保存。先取 `cases/` 和 `more/` 合并去重后的 30 组，另在 `holdout/` 增补按编号选择的楼多第 11、12 组。后两组基准都没有找到可行线。其余预筛结果见 `reserve/`，未计入正式对照。不同端点会共享底图，有解样本有意偏向大绕行，不代表全省项目的成功概率。
- **配置**　`torch311`，Clarabel 0.11.1 只装到独立工作树的 `outputs/solver/`。以 `experiments/qualify_safe_corridor.py run` 调用 `experiments/replay_directional_recovery.py`。110 kV、50 年、楼群和并行退距 10 m，使用冻结地类及楼群，CPU 两线程，关闭场景缓存及 FM，种群 1536、24 代、种子 123、66031、66032。原全图方向补救限时 120 秒，不限长扩搜、离散与连续布塔共用另 120 秒，预判最多先用 5 秒，按批次协作检查。仅工程和已选建筑筛选通过的有效路线能作为种子，K 参考值为 1.5。
- **对照分组**　原始 8 组历史任务的基准沿用上一轮方向补救工作树的 `outputs/validation/directional-20261216/formal/final/`，逐个核对冻结指纹。其余版本依次为原版只加时、只解除输出限制、增加不限长 A*、增加按来向落塔、增加预判及连续布塔。历史任务保存在 `real_equal/`、`real_visible/`、`real_expanded/`、`real_discrete/`、`real/`，生成端点在 `baseline/` 或 `reserve/`、`equal/`、`visible/`、`expanded2/`、`discrete_vs/`、`final/`。首次 `expanded/` 暴露 PILOT 局部绕行成功时引用已移除变量，已修复并回归，整组排除。追加端点的一次重排复测进程退出，未生成审计结果，两个版本均重跑成功。
- **针对回放发现的问题**　初始只有合规绕行线时，保留原记录，先在原预算补搜短线，已有解时免去追加搜索。地形微调曾使楼多另一组端点的全部短线超过参考值，改为只在最后一条也会消失时，对原始 K 最小的代表限制微调，并保留其他代表的正常微调。对受影响的 33 次共同搜索用最新重跑 `shortened/`、`guarded/`，在进入新阶段前已返回的相同结果供三个版本共用。连续求解曾因先接纳三基塔让九楼群衍生端点的最低塔价中位数升至 330 万元，先比较来向候选的塔数再连续微调后恢复到 220 万元。对实际生成连接序列的三组端点完整复测，见 `ranked_discrete/` 和 `ranked/`。
- **核验**　`experiments/compare_safe_corridor.py --root outputs/validation/safe --previous <上一轮方向版结果目录> --reserve dense-10 dense-11` 生成 `comparison.json` 和 `paired.csv`。40 组 × 3 个种子 × 6 版共 720 对照项，来源为 654 份独立记录。未发现输入指纹不匹配，原先成功任务的成功次数与最低塔价中位数均无回退。`reaudit.py` 用最终实现重新读取每次实际展示的塔位，检查端点、所有硬约束、建筑筛选、目标、K 和坐标摘要。完整试验版的 1885 条展示记录全部通过，坐标摘要各不相同。
- **新端点结果**　原版 32 组中有 31 组展示为 0/3。单纯加时未增加成功次数。只放开展示能让其中 15 组三次均有结果、3 组部分恢复。剩下 13 组原版各次工程可行数均为零，不限长 A* 找回 10 组，加入按来向的落塔连接后再找回 3 组。完整试验版的 32 组均为 3/3。连续布塔在两组真实衍生端点成功移动塔位，但相对离散版未增加成功组数，各组最低塔价中位数也相同。构造的超档距用例中连续移动能补上离散连接。32 组全部种子含发布与复核的墙钟中位数依次为 201.0、218.3、221.2、241.1、232.6、255.3 秒。并行负载不同，不能用作同机独占速度承诺。
- **历史任务**　灵江、楼多另一组端点、润泽变每组均保留 3/3，最低塔价中位数分别从 880、770、245 万元变为 550、770、245 万元。灵江的三次最小 K 均约 1.156。楼多另一组端点保护后的三次最小 K 约为 1.493、1.494、1.497。楼多原端点、协作穿楼旧快照、九楼群 A、九楼群 B 和协作弦线仍为 0/3，没有任何候选连接序列交给连续求解。此次取消限长后，旧的限长内无解证据不能直接外推。楼多与协作的全程中位数约为 401 和 414 秒，追加阶段中位约为 93 和 46 秒。
- **提前结束**　先在 26 组输入只记录预判，均未断言无解。正式完整试验有 72 次预判到时、12 次放宽图连通、36 次未触发。未观察到错误提前终止，也未在这些真实案例上证明预判能省时。各次追加阶段最长 117.2 秒，完整试验单进程峰值约 2560 MiB。封闭禁跨墙测试验证全图断连提前结束并写出空结果，留出口时正常演化并能发布长线。
- **独立试用**　前端 15588、后端 18588 使用独立场景、结果目录和数据库。试用任务采用 48 个体、4 代，验证了任务取消、重载和恢复。六个入口在 Chromium 逐一打开。灵江的保留条数经手动筛选和重置为 11 → 7 → 0 → 11。楼多短线保护案例设为 1.5 后由 3 条变为 1 条，原端点与协作旧快照显示未找到。为避免场景自动结果轮换，楼多绕行使用独立副本。交互报告 `safe-report.html` 中的地图由实际任务坐标生成，逐项数据可下载。试用入口和生成脚本与其他回放产物保留在工作树本地。
- **回归**　最终一次 `torch311` 运行 `pytest -q tests` 通过 1859 项，跳过 10 项。缺少隔离的测试数据库地址 6 项、历史 R3 规则 2 项、旧苍南场景或 P2b 参考 2 项，见 `verified.xml` 和 `verified.log`。另行运行掩膜测试通过 45 项和 36 个子测试。前端选线、排序、问题快照、助手窗口、生产构建及 11 个浏览器场景通过。修复了同时使用全选和上限时的范围错误，恢复没有新摘要的历史空结果的净距提示。构建仍有分块体积警告。内部助手、界面、配置、算法与运行文档同步更新。

## 2026-12-16 五组未出线历史端点的全图连通性复核

- **目的与版本**　在 `experiment/safe-corridor-siting` 的 `4deddca` 上区分未搜到与模型无解。仅离线复核，未改软件、默认参数或主验收服务。状态为有效。
- **输入和入口**　以下路径相对独立工作树 `outputs/validation/feasibility-20261216/`。用 `torch311`、`PYTHONPATH=.:outputs/solver` 和 `experiments/replay_directional_recovery.py` 的历史快照读取入口。`base.py`、`check_results.py` 核对 `../safe/real/` 中 5 组各 3 个种子（123、66031、66032）的输入文件哈希、配置和回放指纹。15 次回放均无工程可行记录，连续求解阶段收到的塔位序列均为空。沿用 110 kV、楼群退距 10 m、塔基半径 10 m、最大档距 400 m、最大转角 90°。全图检查不设 K 上限。
- **避障路径**　`curves.py` 绕开楼群并把超过 400 m 的直段均分。5 组示例折线的楼群净距均合格。楼多、协作穿楼、九楼群 A、九楼群 B、协作弦线分别有 5/5、4/4、5/5、3/3、4/7 个示例落点不合格。协作穿楼起终点直线的最小楼群净距约 10.055 m，均分示例还有既有线冲突。单条示例仅解释为何画出曲线仍可能落不了塔。
- **全图断开检查**　`sample.py` 提供初始分区，`cuts.py` 覆盖图内所有连续塔位，固定端点单独保留。协作用 4 m 方格，其余用 2 m 方格，协作弦线用 `near` 分区。任何从起点侧到终点侧的路线至少要有一档跨越两侧。按方格外接半径加数值余量缩小待检塔基与楼群退距，最大档距相应放大两倍半径的增量。只细分仍可能连接的方格对，子格沿用原分区。协作穿楼、九楼群 A、九楼群 B、协作弦线分别在格边长 0.5、0.125、0.5、2 m 时全部排除。九楼群 B 仅将起点放一侧，第一档就不可达。
- **独立交叉检查**　`independent.py` 用被禁像元角点距离作占地净距上界，直接校验矢量距离，忽略转角、塔间距、总长和既有线平行限制，保留既有线上禁止落塔。上述 4 组在 400 m 及另一次放宽至 500 m 的检查均断开。固定 400 m，单独放宽楼群线距至 5、9.9、9、7 m 仍分别断开，见各组 `*_ind.log`、`*_500.log` 及 `collab_gap4.log`、`nine_a_gap.log`、`nine_b_gap2.log`、`chord_gap2.log`。这些数字是跨侧连接的保守上界。结论限于冻结图界、原端点和对应模型。图中红线由 `bridges.py` 选取，示例两端均通过对应落点检查。
- **楼多找回**　起点侧方格中心取局部米制坐标 `279 < x < 419, 670 < y < 850`。全图检查将唯一出入口定位到一对狭小范围。把该处起点侧样点直接与起点相连，出入口转角超限。12、6、3、1 m 四层实际保留的样点均无跨侧连接。完整 1 m 的 234778 个合法落点中，仅 4 个起点侧样点可形成 102 个跨侧连接。`dsearch.py` 和 `metre.py` 从窄口反查转弯所需的前序塔位，接上已知后段。可复现的 10 基塔顺序为 `[(364.5,805.5),(371.5,786.5),(352.5,778.5),(327.5,792.5),(392.5,1031.5),(354.5,1176.5),(294.5,1305.5),(360.5,1399.5),(420.5,1434.5),(668.5,1619.5)]`。去掉前三基后转角 127.18°，原局部连续模型返回不可行。保留后两次锥规划均求解成功，水平长度从 1490.60 m 降到 1487.55 m，K 从 1.61044 降到 1.60714。两套坐标均经参考与快速评价器复核，违规项全为零。优化后的最小楼群净距 10.0199 m，最小塔心间距 20.0052 m，仅作模型有解证据。该次手工定向复核未改变此前自动回放成绩。
- **产物**　`results.json` 保存坐标、转角、档距、净距、求解状态和断开检查摘要。`maps.py`、`publish.py` 生成独立的 `feasibility.html`，同份页面放在试用前端构建目录，重新构建前端后可用生成脚本恢复。`browser.mjs` 在 Chromium 检查 5 组共 19 个视图、缩放复位、数据下载与窄屏布局。诊断脚本、图件和中间数据保留在工作树本地。

## 2026-12-16 五组历史端点的自动断开检查与窄口补搜验证

- **目的与版本**　在 `experiment/safe-corridor-siting` 的 `084f712` 基础上，核实不提供已知出口、塔位和后半段路线时能否自动找回楼多原端点，同时区分另外四组断开案例。状态为有效。仅作已知难例上的离线验证，未更改现用软件、助手、参数或服务。
- **输入与入口**　路径相对本工作树 `outputs/validation/feasibility-20261216/automatic/`。使用 `torch311`、`PYTHONPATH=.:outputs/solver`，CPU 单线程数值库、两线程 Numba。按上一条历史快照、端点与原工程规则运行 `pipeline.py <案例> <种子>`。5 组统一以 123 回放，楼多追加 66031、66032。三次楼多的种子用于改变终点侧的抽样。脚本仅从归档读取地图与任务输入，不读取已知解坐标。
- **自动检查**　`partition.py` 每 9 m 方格取一个合法的 1 m 样点，利用粗略连通关系提议两侧分区。`verify_cut.py` 从覆盖全图的 4 m 方格开始，沿用上一条独立检查的放宽条件和连续方格细分。限制归侧距离的第一次分区在协作穿楼留下大量未定连接，增加不限制归侧距离的第二种分区后，按同一流程重跑各组。任一覆盖检查完整排除所有跨侧连接方可判定断开。协作穿楼、协作弦线、九楼群 A、九楼群 B 自动确认断开，耗时依次为 12.69、10.98、2.63、2.02 秒。楼多三次均继续补搜。
- **自动补搜**　`automatic.py` 从起点可直达的 1 m 塔位所属连片空地出发，用 3 m 方格排除肯定受阻的档段组合，再逐一检查剩余的 1 m 样点。自动得到 4 个起点侧出口样点及 102 种跨侧连接。`join.py` 在终点侧每个占用的 12 m 方格中独立抽样并保留出口连接，求最短路并剔除冲突边，从出口向起点反查最多 3 基转弯塔，接通后调用原有连续布塔。3 次均在第一档采样尺度找到 9 基塔的线路。未设 K 上限。原 3 次完整回放均无解记录，自动补搜 3 次均有解。连续微调前已通过正式校验，微调后水平长度依次为 1489.38、1490.88、1484.61 m，K 为 1.609、1.611、1.604，模型塔价均为 990 万元。优化后楼群净距仅多出 0.014 至 0.062 m，最近两塔间距约 20 m，最大转角接近 90°，须另行核查工程余量。
- **复核与边界**　`verify.py` 复核原输入哈希、端点、前后 6 条记录的参考和快速评价、全部约束及目标值。预判与补搜合计 15.05、14.82、14.73 秒，含快照装载、连续优化和随搜索的整线复核，不含解释器启动、完整演化及发布。部分任务并行，耗时仅作本机参考。离线脚本针对当前约束和起点窄口设计，不能据此推断其他项目成功率。辅助脚本及结果保留在本地，详见 `checked.json`。`report.py` 输出 `automatic.html`，`browser.mjs` 实测 9 个视图及下载。

## 2026-12-16 强约束选线自动判定断开并从窄口补搜

- **目的与版本**　在独立分支 `experiment/safe-corridor-siting` 的 `5dd62bb` 上，将前两条离线诊断中的全图断开检查和窄口补搜接入正式初始化、连续布塔、演化和结果发布。实现、配置、前端和助手说明、回归用例随本条提交。未切换主验收或试用 API。状态为有效。
- **入口与配置**　以下路径相对试验工作树的 `outputs/validation/outlet-20261216/`。使用 `torch311`、`PYTHONPATH=.:outputs/solver`，运行 `experiments/qualify_safe_corridor.py run`，输入来自相对工作树根目录 `../../outputs` 的历史任务。110 kV、50 年、楼群退距 10 m、塔基半径 10 m、最大档距 400 m、最大转角 90°，不强制 K 上限。CPU 两线程、关闭 FM 和场景缓存，种群 1536、24 代，种子 123、66031、66032。初步回放保存在 `cuts/`、`formal/`，前序塔位角度预筛改用 Numba 后复测 `final_dense/`。楼群距离的临界值修复后重新运行全部八组，以下采用 `certified/`。24 次均与 `../safe/real/` 的对应输入指纹相同。不同任务并行，本机计时仅供比较。
- **限制和顺序**　预判时限从 5 秒提高到 20 秒，以容纳原来未排完的连续方格对，仍计入原追加 120 秒，常规和方向补救优先。先由抽样提议分区，完整检查所有可能跨侧的连续塔位。存在未排除的连接就继续原搜索。窄口试探最多 12 秒，从空地跨出后反查最多 3 基转弯塔。未提供已知塔位、出口或后段线路。
- **楼多原端点**　原版 0/3。本版 3/3，按种子顺序分别保存 8、4、5 条。首次工程可行记录用时 48.22、48.05、48.16 秒，含发布和复算的完整回放分别为 224.61、265.26、259.08 秒。预判和追加补搜合计约 9.7 秒，其中窄口搜索约 5.5 秒。由起点侧 1227 个样点自动找到 4 个能跨出的塔位和 102 个跨侧连接。离散路线已通过整线校验，两个连续优化步骤均成功，所得 9 基塔种子参加演化。三次最低塔基投资均为 990 万元。17 条展示记录坐标摘要均不同，K 为 1.607 至 1.709，保留全部超参考值的代表。最小楼群净距为 10.0034 至 10.0636 m，最大转角接近 90°，最近两塔中心距约 20 m。没有把模拟距离的小数位当作测绘精度或施工余量。调换楼多起终点后用 `reverse.py` 单独复核补搜，3 次均从终点一侧接通并通过两套评价器。
- **工程断开**　协作穿楼旧快照、协作弦线、九楼群 A 在两侧可立塔区域之间没有满足条件的档段，九楼群 B 首档无法接到合法塔位或终点。三种种子均确认同一原因。末次细分边长分别为 0.5、2、0.125、0.5 m，跨侧可疑连接全部排除。12 次均以 `engineering_disconnected` 结束，未演化，用时 1.88 至 12.39 秒。结论只对对应图界、接入点和约束有效。
- **防误判**　`controls.py` 重新评价此前 32 组有解端点种子 123 的 597 条展示线路，再逐组单独运行预判。24 组保留可能连接，另 8 组达到合法落点数上限，均返回未知，无一误报断开。未重跑这 32 组的全部演化。另用 `boundary.py` 在无合法 1 m 样点的小空地内生成 128 组双向连续落点，档距、楼距同时取等号，全数通过原规则复核且预判未断开。未据此推断其他地图的成功率。
- **边界修正**　上述小空地测试曾发现平行线恰好达标仍会被拒。另构造 10 m 的例子，GEOS 返回 9.999999999999998 m。用几何外包框的轴向间隔校正下界，未减小要求退距。单档、批量和整线报告在 10 m 恰好通过，向内移动一个浮点刻度仍被拒，见 `precision-before.log` 和 `precision-verified.log`。
- **独立复核**　灵江、楼多另一组端点和润泽变均保持 3/3，三次最低塔价的中位数依次为 550、770、245 万元，均与原版相同。`reaudit.py certified` 读取筛选清单中的实际微调坐标，通过参考与编译评价器重算所有展示线路。127 条全部通过。`summary.py` 逐个比较，临界值修正前后 24 份任务的展示审计记录一致。`check-client.mjs certified` 用实际前端模块回读 24 份任务，核对筛选线路的坐标摘要和助手反馈。`report.py certified` 生成 `outlet-results.html`，同份放在试用前端静态目录。`browser.mjs` 核对 51 个视图的地图、逐档表、缩放、下载和手机宽度。诊断脚本和回放产物保留在本地。
- **回归**　最终 `pytest -q tests` 通过 1875 项，缺少隔离测试数据库地址 6 项、历史 R3 规则 2 项和苍南场景或 P2b 参考 2 项跳过，见 `allfinal.xml`。前端选线、问题快照、助手窗口和生产构建通过，仍有构建分块体积警告。

## 2026-12-16 强约束补搜和曲折系数筛选的主线集成验证

- **目的与版本**　基线 `master` 为 `35c212e`，选线分支 `experiment/safe-corridor-siting` 为 `108fa3e`，包含曲折系数筛选、全图断开检查、窄口补搜和连续布塔。以下验证在可快进的干净集成工作树执行，部署依赖、测试与使用说明随本条提交。未切换运行中的验收服务，未推送远端。状态为有效。
- **依赖**　试验工作树原先单独安装了 Clarabel，常规 `torch311` 缺少求解器。将 Clarabel 0.11.1 加入本机、API 镜像和 Worker 镜像的依赖，在本机安装该版本及缺失的 CFFI 和 pycparser 后，`pip check` 通过。移除连续模式测试对缺包的跳过。全程 `PYTHONPATH=.`，不借用试验目录。未构建容器镜像。
- **回放**　下文产物位于主工作区 `outputs/validation/safe-merge-20261216.Unm1C1/`。通过 `experiments/qualify_safe_corridor.py run` 读取原始归档，以 CPU 两线程、110 kV、50 年、楼群退距 10 m、1536 个体和 24 代回放 8 组历史任务，关闭 FM 和上下文缓存，种子 123、66031、66032。`compare.py` 对照上一条 `certified/`，24 次的输入指纹、停止原因、演化代数和 127 条展示线路的坐标摘要、投资、长度及 K 均一致。见 `replay/`、`compare.log`。
- **结果**　楼多原端点分别在 48.44、48.00、48.37 秒出现首条可行线路，完整回放分别为 229.35、268.91、258.65 秒，保留 8、4、5 条，最低塔价均 990 万元。4 组断开案例的 12 次任务均在演化前结束，耗时 1.86 至 16.22 秒。灵江、楼多另一组端点和润泽变仍各有 3 次成功。多任务并行，耗时仅作本机参考，模型通过的工程余量限制与上一条相同。
- **回归**　首次在新工作树运行全套测试时缺少苍南场景，双卡实算读取输入失败。补齐此前验证过的真实场景文件后，重新执行 `pytest -q tests`，1875 项通过、10 项跳过。隔离测试数据库地址缺失 6 项、历史 R3 规则缺失 2 项、旧苍南场景或 P2b 参考缺失 2 项。单卡和双卡各完成 24 代、163484 次评价。见 `verified-suite.xml`。前端的选线、筛选排序、问题快照、助手窗口和生产构建通过，保留现有分块体积提示。
- **并行工作兼容性**　另在 `combined/` 叠加未提交的卡口和地形工作，手工衔接塔位微调、任务结果说明和算法文档。移除两处重复声明并让测试按插件实际字段检查卡口门槛和锁定参数，均留在并行工作区。专项 143 项通过、2 项历史规则测试跳过，见 `combo-final.xml`。前端选线、问题快照和构建通过。`checkpoint.py` 验证限制和不限制 K 时卡口塔均保持原位。`combo-real/` 的 48 个体、4 代、种子 123 快速回放中，楼多发布 3 条、灵江 16 条，协作穿楼及九楼群 B 提前确认断开。并行工作未纳入主线提交。

## 2026-12-16 长距离选线卡口（固定两基相邻塔）端到端验收

- **实验名与目的**　`acceptance_checkpoint_long_line`：在 `master` 工作区验证长距离选线可选卡口（固定有序相邻两基塔 `T_a -> T_b`）的完整链路，包括配置门槛、三端方向约束一致性、分段联动搜索、整线精确复核、地形微调锁定、产物字段、人工指定塔型重评及前端构建回归。状态：有效。
- **入口与关键配置**　使用 `torch311` 调用 `experiments/launch_routing_run.py` 的 `launch_routing_run` 与 `experiments/routing_reevaluation.py` 的 `validate_submitted_routes` / `evaluate_submitted_routes`。场景 `lat27.972951_lon120.542876_r3.833km_z18_g7666x7666_rb500m_utm_v2`（7666×7666 m UTM 网格），起终点局部坐标 `(720, 3400)` 至 `(6500, 3400)`（直线距离 `5780.0 m >= 5000.0 m`）；卡口 `T_a = (3840, 3480)`、`T_b = (4340, 3470)`（卡口档长 `500.10 m > max_span_m=400.0 m`），并在卡口档之间叠加 `no_cross_zones` 矩形 `[3950..4230, 3200..3750]`。`devices=["cuda:0"]`、`popsize=32`、`max_generations=20`（按前后段直线距离自动分配为前段 12 代、后段 8 代），关闭 FM。
- **输出目录**　`outputs/routing_acceptance/acceptance_checkpoint_long_line/`
- **主要结果**　总耗时 `72.09 s`。前段 4688 次评价得 107 条帕累托（87 条发布，截断取 32 条代表），后段 1020 次评价得 14 条帕累托（10 条发布）；拼合后整线精确复核 320 组候选全部可行（320/320），发布 148 条帕累托线路，`routing_portfolio_manifest.json` 状态为 `complete`。示例线路 `route-000001` 含 16 基新增塔，固定卡口塔位在索引 `[9, 10]` 且标记 `fixed_checkpoint: true`，卡口档 `checkpoint_exempt: true`（水平 500.10 m、三维 500.11 m、跨越 392.08 m），整线投资 256.0 万元、三维长度 5954.33 m、跨越 2212.62 m、既有线交叉 1 次。`routes_all_pareto.json` 中 104 条经 `TowerTerrainRefiner` 微调的线路均核实两基卡口塔位移为 `0.0 m`。将 `T_a` 指定为 `tower_type_override="steel_pipe"` 后重评通过，仍为可行，整线投资更新为 261.0 万元。
- **回归测试**　`torch311` 下 `pytest -q tests/test_routing_checkpoint.py tests/test_routing_config.py tests/test_routing_evaluator.py tests/test_routing_reevaluation.py tests/test_routing_output.py tests/test_routing_search.py tests/test_agent_sync.py tests/test_routing_plugin.py` 通过 115 项（含 CPU / 编译 CPU / CUDA 张量方向约束三端一致、卡口豁免与计价、跨墙搜索与地形锁定、不可达预检、重评及助手提示同步）；前端 `npm run test:routing` 与 `npm run build` 全部通过。
- **相关 git 提交**　试验基于 `master` 的 `35c212e`，随 2026-12-17 长线路卡口与山地计价联合回归一同提交。

## 2026-12-16 选线山地/平地判定口径更新与 GIS 预览图层验收

- **实验名与目的**　`acceptance_routing_terrain_classification`：将选线山地/平地判定口径由仅看圆形塔基局部坡度（`disk_max_slope`）更新为 DEM 多尺度谷底相对高差与 1 m 语义边界融合（`dem_semantic_fusion`），旧版保留为历史兼容口径；同步验收四端（参考、编译 CPU、PyTorch 张量、地形精修）一致性、后端预览接口缓存及前端选线 GIS 图层面板「山地/平地判定」只读开关。状态：有效。
- **入口与关键配置**　使用 `torch311` 对 `modeling.routing.terrain_classification.classify_dem_semantic_terrain`、`experiments.scene_overlays.terrain_classification_png`（默认 `mountain_slope_deg=15.0`）、`GET /api/v1/scenes/{scene_id}/terrain-classification-overlay`、`RouteEvaluator`、`CompiledRouteEvaluator`、`TensorRouteEvaluator` 与 `TowerTerrainRefiner` 做真场景与一致性验证；另起隔离临时 FastAPI（`SCENE_ROOT=./scenes`、`frontend/dist`）配合无头 Chromium 验证前端交互。
- **输出目录**　无持久实验输出目录（所有验证均在内存与临时隔离目录中运行，未改动 `scenes/` 或用户运行中服务）。
- **主要结果**
  - 真实场景分类与 PNG 缓存：`scenes/cangnan-utm-v2`（1800×1800）分类耗时 `2.550 s`，首次生成 PNG `2.771 s`（`27949 B`，山地占比 `0.717`），命中缓存 `0.00053 s`；`scenes/yongjia-utm-v2`（1800×1800）分类 `2.512 s`，首次 PNG `2.743 s`（`20392 B`，山地占比 `0.516`），命中缓存 `0.00048 s`；`scenes/lat28.246100_lon120.810600_r4.500km_z18_g9000x9000_rb500m-utm-v2`（9000×9000）分类 `17.830 s`，首次 PNG `19.286 s`（`393563 B`，山地占比 `0.839`），命中缓存 `0.00067 s`。
  - 四端一致性：`cangnan-utm-v2` 与 `yongjia-utm-v2` 各 10 条随机 6 塔路线及 `TowerTerrainRefiner` 精修后的塔位经 `RouteEvaluator`、`CompiledRouteEvaluator`、`TensorRouteEvaluator`（`numeric` 与 `evaluate_tensors`）核算，可行性与各项目标值完全一致。
  - 无头 Chromium 端到端实测：默认「选址」下 GIS 图层面板不展示「山地/平地判定」；切换「选线」后可见且默认未勾选；勾选后请求 `terrain-classification-overlay?mountain_slope_deg=15` 返回 `200 image/png` 并展示 `山地 / 平地（透明）` 图例；展开「逐塔投资预算」将「山地坡度分界（°）」改为 `20` 后自动请求 `mountain_slope_deg=20` 返回 `200 image/png`，全程无 `pageerror`。
- **回归测试**　`conda run -n torch311 pytest -q tests` 全量通过 `1890` 项、跳过 `10` 项（含 `tests/test_routing_terrain_classification.py` `6` 项、`tests/test_terrain_classification_overlay.py` 与 `test_construction_feasibility_overlay.py` / `test_shared_power_lines.py` 共 `23` 项、`tests/test_agent_sync.py` / `test_agent.py` / `test_routing_agent.py` 共 `54` 项）；前端 `npm run build` 及 `test:problem-snapshot`、`test:routing`、`test:favorites`、`test:ranking`、`test:scheme-panels`、`test:site-sort`、`test:work-panel`、`test:agent-frame` 全部通过（构建仍有大体积分块提示）。
- **相关 git 提交**　随 2026-12-17 长线路卡口与山地计价联合回归一同提交。

## 2026-12-17 长线路卡口与山地计价联合回归

- **实验名与目的**　`checkpoint_fixes` 验证缺测高程、固定档豁免、卡口保护、必经段断开提示、地图预览失效与收藏恢复。核对已有合规方案是否保持原来的位置、费用和目标值。
- **入口与配置**　使用 `torch311`。隔离目录的 `real.py` 调用 `experiments.launch_routing_run.launch_routing_run`，沿用 `acceptance_checkpoint_long_line` 的 5780 m 起终点、500.10 m 卡口档、禁跨区和浙江省电力线归档。采用 110 kV、50 年重现期、融合地形、32 个体、20 代、单卡 CUDA，关闭 FM。使用 `real-audit.py` 和 `release-audit.py` 逐条重评。
- **输出目录**　`outputs/validation/checkpoint-fixes-20261216.IL8vfZ/`。修复前对照保存在 `outputs/validation/uncommitted-review-20261216.FFsVgy/`。副本使用独立任务和收藏数据库，未修改运行中服务。
- **真实案例**　与其他任务共享显卡时运行 164.92 秒。143 条发布线路及 59 条微调后展示线路均通过精确复核，逐条与修复前记录一致。入口塔改为钢管杆，示例投资从 1395 万元变为 1375 万元，卡口位置不变。该案例 DEM 完整，只用于结果一致性验证。
- **异常路径**　`parity.py` 与 `archive.py` 用圆外缺值影响圆内坡度的样本，验证参考、编译 CPU、张量 CPU 和 CUDA 一致判无效，归档正常结束。13 m 固定档在 10 m 常规档距上限下保留豁免，缺少卡口塔的整线被拒绝。禁跨墙分别切断前后段的用例均保留断开证据。前段已证实断开时不再运行后段。
- **保存与预览**　`binding.py`、`api-probe.py` 和 `api-acceptance.log` 记录原案例保护、工作区及提交线路两条另存路径和收藏数据库重开。原卡口配置缺失、替换或两塔位置不符均被拒绝。启用测试收藏后独立案例按既有线检查出 16 基普通塔冲突，移除临时收藏再另存恢复原结果。`release-preview.log` 记录 Node 模拟地图请求，覆盖输入无效、刷新失败、命中缓存和旧请求晚返回。
- **回归测试**　全量回归见 `final.xml`。其中 10 项选址测试因显存预留后可用量为零失败，空闲时按原配置重跑涉及的 3 个文件，55 项全部通过，见 `release-site-all.xml`。最终修订兼容了旧筛选快照中的附加网格编号和缺失任务，选线、接口及助手专项 218 项全部通过，见 `release.xml`。按用例名合并以上结果并与最终收集列表逐项核对，1912 项中 1902 项通过、10 项跳过、无剩余失败。跳过项包括 6 项独立 PostgreSQL 检查、2 项历史苍南场景检查及 2 项本地历史规则对照，见 `union.json`。前端 8 组脚本与生产构建通过，保留现有大分块提示。
- **相关 git 提交与状态**　基于 `master` 的 `c09a0c8`，与本次长线路卡口、地形计价修复及回归测试一同提交。状态为有效。


## 2026-12-17 山地和平地预览提速与逐像元复核

- **实验名与目的**　`terrain_preview_speed` 检查圆形谷底最小值、插值和语义融合提速后，选线计价地形和界面预览是否保持一致。另测切换坡度、缓存命中及输入变更。
- **入口与配置**　用 `torch311`、默认融合参数和选线 CPU 线程设置，显示长边上限 4096 像素。隔离目录内的 `api-old.py` 在旧提交上运行一次，`api-final.py` 用三个独立的新进程各运行一次。通过 FastAPI TestClient 请求同一只读接口，校验状态码、响应头与 PNG。首次请求包含地形核即时编译，计时不含服务启动、网络和浏览器绘制，未清空操作系统文件缓存。
- **输出目录**　`outputs/validation/terrain-speed-20261217.7FFXpK/`。汇总见 `report.py` 生成的 `comparison.json`。原始输入校验值见 `scene-inputs.json`，旧版逐像元基准压缩保存于 `reference.zip`。复测时从仓库根目录执行该目录的 `prepare.py` 恢复副本。早期按数字子串匹配误选了含相同经度数字的场景，已用完整网格名和数组形状重新确认，正式计时与核对只取唯一匹配的场景。
- **接口耗时**　新版取三次中位数。以北纬 28.246100、东经 120.810600 的 9000 × 9000 场景为首个请求，15° 首次预览由 19.114 秒降至 1.865 秒，改为 20° 由 18.907 秒降至 0.512 秒。相同 15° 请求重复七次，旧版中位数 455.46 毫秒，新版三轮共 21 次的中位数 1.49 毫秒。进程内直接命中 PNG 约 0.31 毫秒。切至其他场景后再返回，重新计算用时 1.145 秒。独立脚本从尚未导入 Numba 开始调用渲染函数用时 2.38 秒。
- **其他图幅**　同一进程已编译地形核，尚未缓存对应场景。苍南和永嘉两张 1800 × 1800 图分别由 2.588 秒和 2.570 秒降至 0.076 秒和 0.069 秒。北纬 27.524000、东经 120.149000 的 18000 × 18000 图由 69.317 秒降至 4.492 秒。上述数据不能直接推算整次选线的加速比。
- **正确性**　`verify-final.py` 对四处实景的五组设置核对 492480000 个 1 m 像元，平地、山地、缺测分类差异为 0，原始和显示 PNG 均逐字节一致。`parity.py` 另核对 150 组随机输入和四组半精度或非本机字节序输入。专项回归 199 项通过，无失败或跳过，见 `regression.xml`。覆盖边界与缺测、浮点阈值、并发请求、保留修改时间的 DEM 覆盖、用地更新、投影裁剪、塔价及 CPU 和 CUDA 评价一致性。
- **相关 git 提交与状态**　基于 `master` 的 `73e6ba6`，与本次地形分类、预览缓存和回归测试一同提交。状态为有效。


## 2026-12-17 选线山地判定的连片谷底复核与分场景设置

- **实验名与目的**　`routing_valley_review` 复核因较远处存在低地而被按山地计价的局部平缓谷底，核对地图、塔价、重评及历史快照的一致性。
- **入口与关键配置**　使用 `torch311` 和默认工程配置，保持原坡度分界和周边高差门槛。对比谷地识别关闭、保守、标准、增强。判定条件见 `markdown/MODELING_MODULE_SUMMARY.md`。各档数值为工程试验参数，尚无现场真值标注。只读实景验证使用 `survey.py`、`trial.py`、`controls.py`、`cost.py`、`measure.py`。本机浏览器验证使用场景副本、隔离数据库和临时端口，未重启在用服务。
- **输出目录**　`outputs/diagnostics/terrain-review-20261217.XzMgLY/`，以上脚本均在该目录。实景统计见 `trial.json` 和 `controls.json`，单塔试算见 `cost.json`。用 `report.py` 生成 `valley-review.html`，`check-report.cjs` 检查四档显示和影像开关。该目录只作本地复核。
- **实景对照**　14 个场景研究区共 565,833,954 个 1 m 像元。关闭识别时分类与历史融合口径逐格相同。标准档只在莒溪镇和楠溪江分别改判 530,189、96,087 平方米，山地占比分别从 96.40% 降至 96.23%、83.65% 降至 83.53%。其他 12 个场景不变。改判中有 361,929 平方米的原地类为山体自然区域，原用地数据没有改变。莒溪镇三个谷地农田样点在保守档改判两个，在标准档与增强档均改判三个。
- **反例与边界**　在两处发生变化的场景，用相对分类网格错开 8 m 的采样点，按原始 DEM 的 16 个方向在半径 30 m、200 m 上的高差筛出对照点。348 个山顶缓台、3,126 个单侧山腰缓地和 1,221,273 个陡坡候选点均未改判。此项只检验几何特征，不能推算真实工程分类准确率。所有档位保留水体和高程缺测规则。
- **计价与性能**　以三个样点的原高程、用地和投影位置截取局部栅格，固定直线塔并采用 50 年覆冰重现期。110 kV 的 A、C 点各由 67.5 万元变为 97.5 万元，B 点由 45 万元变为 65 万元。220 kV 的 A、C 点各由 105 万元变为 150 万元，B 点由 70 万元变为 100 万元。单塔核价没有验证线路可施工性。`speed.json` 记录本机单次生成含投影裁剪的预览耗时。9000² 图首次含编译约 2.25 秒，调档约 0.58–0.62 秒。同进程 18000² 图首次约 4.67 秒，调档约 1.81–1.94 秒。两次相同请求复用 PNG 的进程内耗时均小于 1 毫秒。
- **回归**　`validation-suite.xml` 中 483 项相关测试全部通过，包含 CPU、CUDA、API、重评、收藏和缓存。补充助手用例后 `agent-rerun.xml` 中 54 项通过，与前一组有重叠。`experiments/agent_eval.py` 对两个地形问题的内网模型评测通过，见 `agent-eval/eval_summary.json`。前端 `test:routing`、`test:problem-snapshot`、`test:favorites` 及生产构建通过。清空方案原先会重置地形草稿，已修复。`ui.py` 和 `browser.cjs` 验证输入无效时隐藏旧图、切档、恢复默认、保存后刷新、场景隔离及旧版接口的兼容提示。
- **相关 git 提交与状态**　基于 `master` 的 `3d16fdf`，随连片谷底判定、场景参数及界面一同提交。状态为有效。


## 2026-12-17 选线工程参数与谷地识别推送前回归

- **实验名与目的**　`prepush_terrain` 检查场景地形设置、选线提交、历史重评和线路收藏，复核主线累计改动。
- **入口与关键配置**　`torch311` 双卡环境分别运行 `pytest -q tests` 和 `pytest -q masking_pipeline/tests`。Node 22 运行前端八组测试、生产构建和 Chromium 验收。独立 API 使用临时场景副本与隔离数据库。用 `trial.py`、`controls.py`、`cost.py` 复跑上一条记录的配置及样点。
- **输出目录**　`outputs/validation/prepush-terrain-20261217.cPYxof/` 保留本地脚本、两组 pytest 报告、`recheck-*.log`、`ui-live.log`、`fixtures.log` 与实景统计。两组测试同名模块会导致合并收集失败，分开运行的结果以 `main.xml`、`masking.xml` 为准。
- **定位与修正**　`frontend/tests/route_favorites_browser.tsx` 将工程参数请求误配为计算设备响应，缺少电压、覆冰重现期、并行参数和重评任务配置。复现后按实际接口补齐模拟数据，保留原有断言，增加无电压禁止提交以及地形选项从场景保存到历史重评的检查。没有修改业务代码。
- **回归结果**　主测试 1,925 项通过，10 项跳过（6 项需独立 PostgreSQL、2 项缺历史苍南数据、2 项依赖历史 R3 规则）。掩膜测试 45 项及 36 个子测试通过。前端八组测试、生产构建、收藏测试文件独立类型检查、OpenAPI 类型比对、土地编辑、线路收藏及方案窗口浏览器验收均通过，构建仍提示主包体积较大。独立服务下地形预览、保存、刷新、场景隔离、恢复默认和旧接口兼容通过。
- **实景结果**　14 个场景的 565,833,954 个研究区像元在原门槛且关闭谷地识别时与 `3d16fdf` 一致。标准档共 626,276 平方米由山地改判平地，三个样点和两档电压试算均复现上一条记录，山顶、单侧缓台及陡坡对照点未发生改判。样点来自 DEM，尚无现场真值。
- **相关 git 提交与状态**　基于 `master` 的 `39a6962`，随线路收藏浏览器验收修正一同提交。状态为有效。


## 2026-12-17 直线塔计价与塔位拉直的独立复核

- **实验名与目的**　`turn_cost_review` 区分计价分界改变、原平滑和新拉直对建塔投资的影响，核对不同塔数混批、零概率消融和最终展示成本。基于 `master` 的 `f3795d5` 与并行开发中的拉直算子。状态为有效。
- **入口与输出目录**　使用 `torch311`，本地脚本和数据位于 `outputs/validation/turn-cost-20261217.s5SSJY/`。执行时设 `PYTHONPATH=.:tests`。实景仅使用冻结输入并另写结果。分界适用条件见 `markdown/MODELING_MODULE_SUMMARY.md`。示例 `example.py` 和 `lingjiang.html` 对照灵江种子 66032 的 `route-038919`，`inspect.cjs` 以 Chromium 验证宽窄屏和五种状态。
- **复现与修正**　`mixed.py` 的 3 基塔线路在 10 m 测试档距下，单独拉直从 45 降到 30 万元，混入 4 基塔线路后只能降到 35 万元。旧写入顺序使批内较短线路的终点标志被覆盖。先标内部转角再标各自终点后，两种批次均降到 30 万元，换序和混入零塔路线得到相同塔位。`edge.py` 核对 2.999°、3°、3.001° 的参考、编译和张量计价，以及两份明写 0° 的旧案例。
- **同坐标与单步对照**　`replay.py` 读取上轮 `safe-merge-20261216.Unm1C1` 的楼多两组、灵江和润泽变三次结果，另取 `voltage-engineering-20261216` 中润泽变和苍南两份结果及五份原始归档。按任务电压重评，缺电压的诊断副本统一试用 110 kV、50 年，加上当前地形及覆冰计价。2,500 条中通过硬约束和启用的建筑筛选 1,572 条，跨种子未去重。其中 890 条仅因分界从 0° 改为 3° 而降低预算。固定 3° 后先运行一次原平滑，6 条降价，再运行一次拉直，其中 105 条进一步降价，单条降低 20 至 90 万元。统计针对候选，不代表各场景最低价。灵江示例预算依次为 550、505、460 万元，最后一次真正移动第 2 基塔约 35 m，分别微调后，后两条仍为 505 和 460 万元。
- **成对完整流程**　`paired.py` 使用润泽变、苍南、场景 123、楼多另一组端点与灵江，各运行种子 123、66031、66032。两侧均为 3°、原平滑、CPU 张量两线程、96 个体、8 代、关闭 FM，唯一配置差异为关闭或启用拉直（试验概率 0.3）。使用正式导出及 `experiments/replay_directional_recovery.py` 逐条复核 292 条展示线路。15 对中最低价 13 对持平，灵江种子 123 由 570 降至 525 万元且三维线长增加约 90 m，场景 123 种子 66032 由 155 增至 175 万元，两条最低价路线各一基转角塔，后一条有一基直线塔位于单价高 20 万元的平地。评价次数与随机轨迹可变，缩小种群与代数后的结果不能推断默认规模收益。
- **触发与保留**　`finalists.py` 对关闭拉直的 132 条入选代表从微调前再试拉直，16 条初步降价，5 条微调后仍低于对应原方案，未降低各组最低价。`fronts.py` 另对同组原始前沿上通过筛选的 677 条试探，70 条即时降价，未发现预算低于既有展示最低价的拉直候选。未修改正式筛选、默认触发率或目标顺序。
- **随机流对照**　`rng.py` 在机制保留而概率为零时仍消耗随机数，场景 123 种子 66032 无拉直也从 155 变为 175 万元。修正零概率分支后，`rng_verified.py` 在该案例和灵江种子 123 上对比完全关闭机制的对照，26 条展示线路的坐标哈希、预算、长度与曲折系数逐条相同，评价次数和前沿数量一致。正概率启用后仍会改变搜索轨迹。
- **回归与边界**　`fixed.xml`、`cross.xml`、`rest.xml`、`boundary.xml` 按测试类和用例名去重后 851 项通过，2 项依赖旧版 R3 规则而跳过。拉直混批与零概率测试在修复前分别有 2、3 项失败，修正后 CPU 和 CUDA 全部通过。前端选线测试、类型检查、构建与接口类型比对通过，主包大小仍有告警。本轮只验证共享开发版本，未切换在用服务。


## 2026-12-17 用直线塔允许转角降低整线建塔预算

- **实验名与目的**　`straighten_cost_search` 验证在原有拉直已经开启时，利用直线分界内的横向空间、联动邻塔计价和保留搜索记录能否降低最终展示线路的最低建塔预算。基于 `master` 的 `f3795d5` 及上条已复核的塔位拉直改动，随本次选线更新提交。状态为有效。
- **入口与产物**　`torch311` 环境设置 `PYTHONPATH=.:tests`，本轮隔离目录为 `outputs/validation/turn-saving-20261217.zK2eiM/`。本地 `replay.py` 组装冻结场景，`control.py`、`full.py` 运行正式搜索、导出和 `experiments/replay_directional_recovery.py` 的 `verify`，参数依次为 `off` 或 `on` 及场景键 `other-123 ling-123 1796626066885 1797412684635 regular-123`。最终对照在 `roundtrip/`，关闭侧复用同输入的原对照。`compare.py` 汇总到 `comparison.log`、`compare.json`、`compare.html`，`inspect.cjs` 用 Chromium 在 1240 和 380 像素宽度检查原方案、叠加及补搜后三种状态。
- **比较口径**　五个 110 kV 案例均为 3° 计价、原拉直概率 0.3、CPU 张量两线程、关闭 FM。两侧任务配置只切换新增补搜，20 对补搜前的评价次数、去重候选按顺序拼接的塔位哈希均一致。比较完成地形微调、启用的建筑净距筛选和去重后的最低价，同价选三维线长更短者。两侧共复核 499 条展示结果，核对任务硬约束、建筑门槛、K、逐塔合计和全部目标。多次试算不能累加节省金额。
- **正式规模**　1536 个体、24 代、种子 123。楼多另一组端点从 680 降至 635 万元，7 基塔中转角塔由 5 基减为 4 基，三维线长缩短 16.3 m，跨越量增加 7.0 m。原搜索评价 100,051 次，补搜追加 118 次，耗时 0.507 秒。灵江、苍南、场景 123、润泽变最低价分别维持 525、110、155、225 万元。五组新增阶段用时 0.388 至 2.013 秒，中位数 0.802 秒。此处只统计新增搜索阶段，实际工程全费用与导线净空仍需另行核算。
- **小规模**　96 个体、8 代、种子 123、66031、66032。15 对中 5 对降低，10 对持平。楼多三次均节省 45 万元，其中种子 123 的线长增加 41.5 m。苍南种子 66031 从 110 降至 90 万元，场景 123 种子 66032 从 175 降至 155 万元。新增阶段用时中位数 0.141 秒。结果没有证明任意任务都能降低最低价或达到全局最低价。
- **数值与设备**　`precision.py --before` 在两处新塔位复现经纬度往返后转角越过 3°。采用分界内采样后，`precision.py` 复核 251 条展示线路共 1,312 基塔，未见塔型跳变或超档距。`roundtrip-red.log`、`roundtrip-green.log` 记录专项测试修正前后结果。`consistency.py` 另从五组真实前沿和补搜取得 449 条线路，CPU 参考、编译 CPU、张量 CPU 与 CUDA 的可行性一致，目标满足 `rtol=1e-10, atol=1e-8`。`integrity.py` 核对启用侧每份结果记录的 127 个源码文件哈希。
- **回归**　`verified.xml` 包含 `tests/test_pilot*.py`、`tests/test_routing*.py`、助手、助手同步及线路收藏回归。866 项通过，依赖旧 R3 规则的 2 项跳过。前端选线测试、类型检查与生产构建通过，OpenAPI 重新生成结果一致，主包体积仍有提示。本轮未切换在用服务。

## 2026-12-17 多走廊几何初始化与原 FM-Steer 的独立复核

- **实验名与目的**　`geometry_seed` 检验多偏好走廊和有向布塔能否降低强约束选线的建塔预算，另行判断既有 FM-Steer 对演化结果的增益。基于 `master` 的 `0524245`，几何实现源自试验分支 `experiment/corridor-fm` 的 `fde8e31`，仅纳入几何提议与统一解码器。未接入 Corridor FM，保留原有 FM-Steer 开关与调度。本条随工程接入提交，状态为有效。
- **入口和输出目录**　`torch311` 环境设置 `PYTHONPATH=.:tests`。本地 `outputs/validation/geometry-seed-20261217/` 保留 `paired.py`、`compare_cpu.py`、`more_cpu.py`、`final_cpu.py`、`formal_cpu.py`、`formal_more.py`、`long_finish.py`、`scheduler.py`、`summarize.py`、`audit_final.py`、`view_report.py`、`paired.csv` 和 `comparison.html`。重放已核对文件哈希的冻结输入，只读原场景和快照。CPU 开关对照使用相同任务、种子和两线程，只切换几何初始化及配套补搜。GPU 开关对照冻结同一批几何种子，复核演化前的种群、评价记录塔位哈希和数量，交换执行先后次序。仅纳入成对完成的结果。显存争用中断的对照重新运行，调度单独验证时仅覆盖学习器记分参数。
- **指标**　按正式发布清单中的展示线路计，包括地形微调、建筑净距筛选和去重。使用 `experiments/replay_directional_recovery.py` 的 `verify` 独立检查端点、整线可行性、各目标值和曲折系数，另核对逐塔费用之和与折线自交。最低价并列时取线长较短者。每对用两侧全部展示目标的并集取非支配点作为经验参考集，按并集各目标极差归一化计算 IGD+，只作配对比较。十五组短线来自协作区、楼多和灵江三张底图的可接通端点，不能外推到所有工程。
- **几何开关**　无 FM 的 CPU 正式规模为 1,536 个体、24 代、种子 123。两侧均有 15/15 组出线，建塔最低投资 9 组降低、6 组持平、无增加。均值 535.33 → 465.67 万元，协作·10 从 680 降至 330 万元，灵江从 525 降至 440 万元。两侧展示 400 和 501 条，IGD+ 有 13 组下降，协作·16、楼多原端点上升。楼多原端点最低价 945 → 880 万元，同一最低价口径下线长约增加 19.5 m。几何轮次耗时中位数 3.003 秒，最长 3.226 秒。多进程并行期间，搜索加导出中位数分别约 219 和 231 秒，包含原流程和新增种子带来的后续评价。该组时间不作为独占设备承诺。
- **窄口比价**　96 个体、8 代，种子 123、66031、66032。最初仅保留几何绕行线和补搜短线时，楼多原端点种子 66031 从 945 升到 990 万元。按确认口径保留已有几何线，再限时试一次窄口补搜。复测该次恢复到 945 万元，正式规模用同一种子复测也是两侧各 945 万元。小规模全部 45 对有 30 对降价、15 对持平，未见涨价。按每组最贵的一次比较，10 组下降、5 组持平。IGD+ 有 42 对下降、3 对上升。
- **楼群短线的旧模型**　CUDA 张量 PILOT、96 个体、8 代、种子 123，对比关闭与自动。同组初始条件一致，15 对最低价全部相同，展示线路两侧均为 331 条。自动模式 104 次调用，1,462 条改写中 5 条通过可行性判定，按代累计 5 条入选。12 对展示目标集合相同，协作·10 和协作·11 的 IGD+ 改善，协作·12 退步。另对协作·10 用 1,536 个体、24 代复测，自动模式的 500 条改写中通过 0 条。两侧最低价均为 330 万元，14 条展示线路的目标集合一致。
- **长线的旧模型**　莒溪镇两组无楼群与禁跨区的固定端点，CUDA 张量 PILOT、192 个体、8 代，仍用上述三个种子。常规初始化有合规短线，几何阶段按规则跳过。对照关闭和自动 FM，约 9 km 线路依次为 1507.5 → 1492.5、1467.5 → 1467.5、1457.5 → 1482.5 万元，约 15 km 线路为 2595 → 2595、2565 → 2527.5、2527.5 → 2552.5 万元。平均 2020.00 → 2019.58 万元。IGD+ 各有三次改善和退步。旧模型在部分任务中有收益，样本不足以论证可以删除，亦未证实有稳定的平均收益。长线自动会将塔数调度的学习反馈改为按请求动作记分。在关闭模型的情况下只改记分方式，依次得到 1565、1495、1472.5 和 2595、2557.5、2497.5 万元。与相同记分方式下的模型组比较，启用旧模型后 3 次降价、1 次持平、2 次涨价。各组初始种群及初始评价坐标相同，拆分数据见 `long-credit.json`。
- **连通性对照**　另取五组历史空结果，CPU 初测均未发布方案。三组在全图放宽检查中证明无法在塔区间跨档，一组首档无法接出，均限于各自的地图与工程约束。余下协作旧快照 `1796490571558` 预判未知，CUDA 两侧用 96 个体、8 代、种子 123 复测。自动与关闭两边的初始候选和种群哈希相同，均耗尽补救预算并完成演化，仍未找到方案。自动模式触发 14 个局部目标，28 条改写均未通过可行性检查。不能把这次未找到方案解释为全域无解。
- **配对复核**　上述几何和 FM 对照共有 83 对双侧有方案的记录，复核 3,380 条展示记录，端点、硬约束、曲折系数、逐塔计价与目标值一致，未见自交。数量按各次展示记录累加。空结果与独立记分对照另计。
- **大图与时限**　两条莒溪镇长线按默认规则跳过几何搜索。单独强制调用 `long_geo.py` 时，9 km 线路冷启动耗时 7.56 秒。用 `long_profile.py` 将 18,000 × 18,000 的地形准备分开计时，地形耗时 4.74 和 4.10 秒。两组各三种子，预热后几何轮次在 3.00–3.19 秒，仅 9 km 种子 123 返回一条。底层批运算与第一次准备数据可能超出限时。大图不能依赖几何轮次保证接通。
- **回归和服务**　`verified-one.xml`、`verified-dual.xml` 按用例去重合计 982 项通过，依赖历史 R3 规则的 2 项跳过。`verified-cpu.xml` 无 GPU 复测 882 项通过。隔离 `probe.py` 使用协作区副本，历史楼群绑定与当前版本不一致时返回 409，在副本重新预览并确认 23 个楼群，正式任务新增 5 条几何候选，8 代后发布 12 条路线。现用 8010 切换前 14 个场景均空闲，旧进程启动后无任务提交。只切换后端，通过 8010、5176 核对选线参数解析，前端代理真实位置重评成功。未修改场景数据。
- **现用场景边界**　核对现用服务时，「协作」已有楼群绑定需要重新确认。使用 `cluster_review.py` 对比同参数的旧选择和隔离副本，23 片中 22 片一致。第 16 片由 9,584 平方米扩大为 10,608 平方米。未代用户更改禁区。离线报告标明变更位置，`browser.cjs` 检查了 6 个页签、83 行配对切换、6 行长线拆分和窄屏布局。

## 2026-12-17 几何选线推送前复核与贴边塔位的经纬度往返

- **目的与版本**　复核 `0524245` 的直线塔降价搜索与 `1577ac7` 的几何初始化，验证导出的塔位转回局部坐标后仍可按原工程参数评价。本条随投影舍入修复提交，状态为有效。
- **入口与产物**　`torch311` 下运行 `outputs/validation/prepush-geometry-20261217.GzIgHe/` 内的 `replay.py`、`roundtrip.py`，修复后的新回放及 `audit_prices.py`、测试报告保存在该目录的 `fixed/`。沿用上一条的 `paired.py`、`probe.py` 和校验过哈希的冻结场景。场景副本走正式任务流程，未改现用场景。
- **复现与修正**　灵江 8 条路线共用一基塔，横坐标从 10 m 往返为 9.999999998835847 m，控制半径 10 m，回读时被误判越界。局部坐标直接评价正常。新测试先复现失败，再验证格线、四角和实际偏移。仅在经纬度转回局部坐标时消除整米格线旁的浮点误差。对同一批 42 条展示线、251 基塔复测，塔型、地形、投资与可行性全部一致。真实塔位向外移 1 微米仍判越界，贴边和向内移 1 微米均通过。
- **重新选线**　CPU 两线程、96 个体、8 代、关闭旧 FM。协作·10、楼多原端点、灵江的种子分别为 123、66031、123。得到 9、7、26 条展示路线，最低建塔投资分别为 330、945、440 万元。楼多先得 990 万元几何候选，保留绕行线并经窄口补搜降至 945 万元。三组共 247 基塔通过经纬度往返复核。历史不连通样本 `1796619631545` 仍返回 `engineering_disconnected`，没有发布路线。协作副本的正式任务新增 5 条几何种子并发布 12 条路线。
- **计价对照**　按 0° 和 3° 两种直线塔分界，用种子 20261217 在上述三组新结果中做单塔移位。对 1,047 个合规变化逐个比较局部差价与独立整线重评，106 个变化产生价差，全部一致。
- **自动回归**　修复后以 `pytest -q tests` 单卡运行，再对 `test_routing_multi_device.py`、`test_routing_zone_index.py`、`test_routing_building_clearance.py`、`test_pilot_tensor_driver.py` 和 `test_routing_line_crossings.py` 做双卡复验。`fixed/aggregate.py` 按测试类和用例名汇总，2,001 项中 1,991 项通过，无失败。缺少独立 PostgreSQL 测试库跳过 6 项，缺少旧苍南样本或参照跳过 2 项，缺少历史 R3 规则跳过 2 项。苍南 UTM 正式算例单卡、双卡各完成 24 代和 187,368 次评价。另在无显卡环境复核选线与 PILOT，777 项通过、102 项跳过。单独运行 `pytest -q masking_pipeline/tests`，45 项和 36 个子测试通过。前端 8 组测试、生产构建与后端 OpenAPI 类型比对均通过，保留构建包体积提示。

## 2026-12-17 山地计价的缓坡、宽谷与历史复算

- **目的与版本**　对照 `5ef5d07`，复核缓坡积累高差、宽谷漏判和坡度分界作用范围。新任务按坡度支撑判定，两套综合塔价保持原值。记录随地形修复提交，状态为有效。
- **入口与产物**　`torch311` 下运行 `outputs/diagnostics/terrain-audit-20261217.F2uJFR/` 的 `audit.py`、`scenes.py`、`controls.py`、`measure.py`、`ui.py` 和 `report.py`，结果和浏览器对照页 `terrain-review.html` 留在本机该目录。沿用 `outputs/diagnostics/terrain-review-20261217.XzMgLY/common.py` 读场景。正式场景只读，界面测试使用副本和独立库。
- **合成复现**　分界 15°、高差原值、标准谷地识别。3,000 m 见方的均匀农田缓坡中央 600 m 见方区域，3.2°、5° 的山地占比分别从 59.83%、100% 降至 0%，自然地类也从 100% 降至 0%。谷底两侧突升 60 m，宽 450、600、800 m 时原判定均为 100% 山地，新判定依次为 11.80%、9.85%、8.26%。去掉两边各 30 m 的过渡带后依次为 0%、0.56%、0.95%。单侧山坡、下切、缺测和图外证据另有单测。
- **实景对照**　14 个场景每档 590,840,956 个像元，按原高差门槛逐一比对关闭、保守、标准、增强四档，历史计算与改前逐像元一致。标准档研究范围内有 2,057,139 个山地像元改为平地，未新增山地。逐次提高坡度分界至 20°、30°、80° 或提高高差门槛至 1.5 倍、2 倍，均未新增山地。水体与无效高程规则保持一致。
- **莒溪镇全图**　15° 山地占比从 96.285% 降至 95.655%，农田中的山地占比从 64.161% 降至 58.739%。其中宏观坡度小于 5° 仍计作山地的农田从 347,639 m² 减至 218,829 m²。分界调至 80° 时，苍南、永嘉、莒溪原山地占比依次为 63.585%、46.050%、94.699%，新版均为 0%。全图口径与界面裁剪缩放后的图中占比略有不同。
- **保留与局限**　莒溪和楠溪江用相对判定网格错开 8 m 的样点和原始高程环形剖面抽查。首轮发现小山顶和单侧缓台会漏判，补充近处陡坡支撑后，348 个山顶、3,126 个单侧缓台样点全部保留。半径 30 m 环上高差大于 15 m 的 1,221,273 个原山地样点中仍有 882 个改判，宏观坡度都低于 15°。这些是地形对照样点，缺少现场定额标注，不能据此给出分类准确率。
- **性能和交互**　9,000 和 18,000 像元边长的场景首次预览分别约 2.37 和 4.71 秒，调参约 0.59–0.63 和 1.82–1.88 秒，重复预览后端命中耗时均小于 1 毫秒。Chromium 验证参数校验、预览刷新、保存、恢复默认、历史服务兼容和四组对照图。收藏与历史回放测试确认旧方案沿用原参数，主动升级时提交全部线路另存，原方案未改写。
- **自动回归**　`pytest -q tests` 单卡首轮 1,987 项通过，4 项选址测试受其他任务占用显存影响，达到显存预留门槛。显存可用后原样重跑相关两组，43 项全部通过。双卡补测 80 项通过，苍南单卡和双卡各完成 24 代、187,368 次评价。`aggregate.py` 按测试类和名称去重，合计 2,003 项通过、0 失败。缺独立 PostgreSQL 测试库跳过 6 项，缺历史苍南或 R3 参照各跳过 2 项。另用纯 CPU 验证地形相关用例，137 项通过、4 项需显卡。全套隐藏显卡时 47 项要求 CUDA 的前置条件报错，均已在显卡上通过。`masking_pipeline/tests` 的 45 项和 36 个子测试通过。前端 8 组测试、生产构建及 OpenAPI 类型对照通过，保留依赖弃用和构建包体积提示。

## 2026-12-18 长线路卡口的分段计价、净距和拼合复核

- **目的与版本**　对照 `db6d5df`，验证两基卡口塔价格能否参与搜索，核查建筑净距漏选、塔基预检、衔接方向、拼合冲突和失败提示。记录随本次卡口修复提交，状态为有效。
- **入口与配置**　`torch311` 下运行 `outputs/validation/checkpoint-audit-20261218.LKU7wl/` 内的 `long.py`、`baseline.py`、`audit.py`、`display.py` 与 `fixed.py`，日志、独立快照和结果保留在该目录。只读复制 `outputs/routing_acceptance/acceptance_checkpoint_long_line` 的场景和配套线路。起终点直距 5,780 米，固定档约 500.10 米，普通档上限 400 米，控制半径 10 米，110 kV、50 年、直线塔上限 3°。使用 CUDA、PILOT、种群 32、20 代、种子 123，关闭 FM。
- **造价机制**　从同一实景展示线路中生成 29 组可行对照，仅移动入口前一基塔，保持其他逐塔费用不变。新旧代码各复算 2.9°、3°、3.1° 三种角度。旧版分段价格在三档相同，新版前后段相加在 87 种摆法中均与整线相等。首组把邻塔移动约 0.58 米，接入角从 3.1° 降至 2.9°，前段由 640 降至 595 万元，整线由 1,165 降至 1,120 万元。另用 `angular.py` 检查 512 条合成整线，覆盖不同方向、地形、覆冰及自定义塔价，分段建塔投资求和均与整线一致。用 `review.py` 生成 `checkpoint-review.html`，通过 `check.cjs` 核对全部切换及手机宽度布局。
- **实景搜索**　旧版首次发布 251 条，最低 1,055 万元。该组独立运行目录按两次保留策略轮换，日志和复核记录保留。另用同一提交的隔离副本复跑发布 338 条，最低 1,035 万元。新版发布 384 条，展示 248 条，最低 1,035 万元。上述三次分别约 110、137、131 秒，限时搜索实际评价数不同且有并发测试，不能推断固定降幅或加速比。
- **净距**　另开 15 米建筑净距后筛选。在同一份前段 4,345 条、后段 2,074 条存档上重放旧选取顺序，原先每段取 32 条中分别只有 14 和 17 条达标。先筛后选两段各 32 条全部达标。1,024 组拼合通过复核，发布 266 条，最终展示 49 条。对展示线路普通塔基重新测距，最小 15.097 米。两次新版运行共 650 条发布结果逐条重评与收藏结构检查均通过，297 条展示线路复核塔价、塔型及锁定位置一致，未检出自交。
- **边界与补试**　`tangent.py` 对 500 对相切塔位做投影往返，原通用容差误拒 48 对。固定塔间距单独处理投影误差后全部通过，另 500 对重叠 1 毫米的塔位全部拒绝。`contacts.py` 复核折返、非相邻接触、前后段相交和正常共塔。小型回归覆盖边缘及高程缺失、净距旧顺序零入选、方向约束与补试救回。首轮全因几何冲突失败才补试，不超过首轮实际组合数，未穷举所有候选。
- **自动回归**　终轮开放两张显卡运行 `pytest -q tests`，2,028 项通过，0 失败，耗时 421 秒。缺少独立 PostgreSQL 测试库跳过 6 项，缺少历史苍南及 R3 参照各跳过 2 项。苍南正式算例单卡、双卡各完成 24 代和 187,368 次评价。另运行 `pytest -q masking_pipeline/tests`，45 项及 36 个子测试通过。前端 8 组测试和生产构建通过，保留依赖弃用和构建包体积提示。

## 2026-12-18 楼多约束墙场景选线显存预检与分块复核

- **目的与版本**　排查任务 `09b421df-e483-45d7-b7a0-05ff862fcc69` 在演化阶段的显存预检异常。基线 `3a4b0bb`，记录随本次显存分块修复提交，状态为有效。
- **入口与配置**　`torch311` 下在 `outputs/validation/wall-gpu-20261218.SNTIBH/` 运行 `replay.py before`、`pressure.py reproduce`、`pressure.py fixed`、`final_api.py`、`verify_routes.py` 和 `low_allocator.py`。输入副本、测试日志和结果均保存在该目录，未写入现用场景的历史。楼多场景 1,670 × 1,670 像元、36 处楼群，110 kV，楼群净距和塔基半径各 10 米，最大档距 400 米。保留任务的 CUDA 单卡、每卡预算 12,288 MiB、批量 256、种群 1,536、24 代和种子 123。
- **故障重现**　旧版在空闲显存充足时完成，耗时 258.94 秒，展示 47 条可行线，最低建塔价 835 万元。调塔时对一批 8 条、每条预留 11 个塔位的候选模拟设备仅余 96 MiB，旧版仍要求额外 256.01 MiB，在与现场相同的预检处拒绝。现场日志未记录当时设备空闲量和进程分配量，不能从旧报错区分实际空闲不足与预算耗尽。
- **同批比对**　取两次搜索存档的 185 和 152 条候选，在真实 GPU 上把空闲量读数分别限制为 256、96、24、8、4 MiB。初版分块导致部分跨越长度相差约 2.27 × 10⁻¹³ 米。恢复原批形状求和后，337 条线路在各档的目标、违反量及边界标记与正常显存一致，CPU 复核全部可行。另把测试进程的 CUDA 分配器和评价预算实际限制在 128 MiB，独立评价 185 条候选通过，峰值分配 46.15 MiB，峰值预留 52 MiB。此上限只用于候选评价。
- **完整任务**　用原始配置副本更换实验名，通过独立 Jobs API 提交并取回结果。前 12 次调塔评价模拟设备仅余 96 MiB，逐次与常规显存结果完全一致。完成 24 代、78,857 次评价，耗时 257.3 秒，峰值分配约 383 MiB。对最终 152 条候选重做五档检查和 CPU 可行性复核，全部通过。最终展示 36 条可行线，最低建塔价 835 万元。两次搜索在显存干预前的 3 秒几何补搜中分别接收 13、12 条初始候选，独立运行的方案数会随限时搜索变化。
- **自动回归**　双卡分组运行 `pytest -q tests`。首轮 1 项失败，`preloaded.py` 在基线与修复版均复现，先做一次矩阵乘法会留下 8.125 MiB 的 cuBLAS 分配，超过该测试使用的 2 MiB。仅对走廊分块测试隔离入场前分配后，带预热的 CPU 与 CUDA 用例及相关 314 项复测全部通过。按 `aggregate.py` 合并两组及复测结果，2,033 项通过、0 项仍失败。缺独立数据库跳过 6 项，缺历史苍南及 R3 参照各跳过 2 项。苍南单卡和双卡各完成 24 代、187,368 次评价。

## 2026-12-20 楼多无解场景的双向预检与近似可行参考线

- **目的与版本**　基线 `f2b33ea`。17:12 提交的「楼多」任务跑满 24 代、47,466 次评价、263.62 秒后无可行线。本次验证两点：从出口少的一端预检能否提前证明断开；无工程可行线时能否给出冲突最少的参考线和单端试移线。记录随本次实现提交，状态为有效。
- **入口与产物**　诊断图和报告在 `outputs/diagnostics/zhejiang-route-9aea1f2b/`。验收在 `outputs/validation/route-references-20261220.gu0ZYR/`，包含场景副本、独立 Jobs API 运行 `runs/wall_reference/`、`browser.cjs` 及日志和截图。正式场景只读。
- **关键配置**　楼多 1,670 × 1,670 像元、36 处楼群，110 kV，楼群退距与塔基半径各 10 米，最大档距 400 米，最大转角 90°，种子 123。`routing_references` 限时 20 秒、4 轮采样、800 个图节点、档距试探 1.5 倍、局部步长 24/8/2/0.5 米，最多保留 3 条原位参考线，每端至多 1 条试移线。
- **无解证明**　独立放宽复核检查了 199,504 对内外连接，均被终点附近三处楼群的退距挡住。西南方向的空隙中，可直连终点的 4,767 个样点全部落在道路控制区。两端可直接接出的样点数为起点 343、终点 20。预检先从终点一侧检查，用时 4.66 秒确认断开。
- **完整任务**　任务通过 API 运行完毕，总耗时 17.7 秒，其中预检和初始化 9.41 秒、参考线搜索 5.47 秒（279 次整线评价，未超时）。停止原因为 `engineering_disconnected`，正式方案 0 条。三条原位参考线分别为：第 10 档触及楼群；第 10 基塔落入道路控制区；第 9 档超档 282.6 米并触及楼群。终点试移 153.59 米后整线复核通过，经纬度回读后重评仍可行。试移距离只是本次找到的值，不是最小必需位移。
- **界面**　无头 Chromium 检查了原位参考和条件调整切换、冲突定位、全线定位、隐藏和刷新恢复。验收过程中没有发出收藏或任务写入请求。另行复测确认点选冲突后地图会放大到对应塔位，原截图 `road.png` 显示全图是因为截图时瓦片还没加载完。
- **自动回归**　`pytest -q tests` 2,042 项通过，跳过 10 项（缺少独立数据库、苍南场景和 R3 参照）。参考线、窄口和产物相关的 36 项单独复跑通过。前端选线测试、TypeScript 检查和生产构建通过。

## 2026-12-20 楼多无解场景的楼群与道路退距联合放宽

- **目的与版本**　基线 `a634936`。上一条参考线在楼多上仍有严重冲突，本次验证放宽退距能否得到更有用的方案，以及单项放宽和联合放宽哪种有效。记录随本次实现提交，状态为有效。
- **入口与产物**　`torch311` 下在 `outputs/validation/relax-probe-20261220/` 运行 `run.py`（单档完整选线）、`original_check.py`（按原标准复核）和 `joint.py`（独立 API 端到端），日志为同目录 `*.log`。场景取自 `outputs/validation/route-references-20261220.gu0ZYR/scenes`，收藏库为该目录 `test.db`，正式场景只读。轮换后保留 `keep_both_0m`、`keep_both_5m`、`keep_both_2.5m` 和 `runs/joint_relaxation`。
- **关键配置**　楼多原任务：110 kV，楼群退距与道路退距各 10 米，塔基半径 10 米，最大档距 400 米，CUDA 单卡、24 代、种子 123。`routing_relaxation` 为 `probe_seconds` 35、`step_m` 0.5。
- **单项放宽**　只降楼群退距到 8、6、4 米时全图预检均证明断开，降到 0 米时 203 秒内无可行线。只降道路退距到 5、0 米均证明断开。单项放宽在本场景无效，界面因此只提供联合放宽。
- **联合离线**　两项同为 7.5 米时证明断开，5 米和 2.5 米完整选线分别 365、398 秒仍无可行线。两项同为 0 米时 189 秒得到 16 条可行线，最低 395 万元、4 基塔、约 1.45 公里。0 米档初始化补救约 6 秒即接通，单档快速试探可行。
- **端到端**　独立 API 提交带 `relaxation` 的任务，总耗时 337.6 秒。二分依次试探 0、5、2.5、1、0.5 米：0 米 10.5 秒接通，其余四档各在 35 秒时限内未找到，二分合计 151 秒，上限为 0 米。在 0 米档完整选线 24 代、110,740 次评价，发布 16 条可行线，建塔价 395 至 945 万元。按原 10 米标准复核，16 条均不满足，各有 6 至 10 处问题，其中 2 至 5 处严重，主要是塔基落入道路控制区和档线距楼群不足。最低价方案 6 处、2 处严重。`resolved_config.json` 记录两项为 0 米和原值，`run_summary.json` 记录各档判定且不含逐线复核。
- **结论**　本场景要接通，必须把两项退距都降到 0.5 米以下；限时试探判为未找到的档不等于无解，报出的 0 米是保守上限。放宽方案只供比较代价，按原标准仍有严重冲突，须经工程确认。
- **自动回归**　`tests/test_routing_relaxation.py` 6 项通过。完整 `pytest -q tests` 2,050 项通过、跳过 10 项（缺独立数据库、苍南场景和 R3 参照）。另有 1 项未计入：工作区里另一会话尚未完成的参考线测试 `test_recovery_keeps_a_hard_feasible_route_even_if_the_display_filter_is_stricter`，它用 `not` 判断 numpy 数组而报错，与本次改动无关，也不随本次提交。前端选线测试、TypeScript 检查和生产构建通过。收藏接口接受合法的 `relaxation` 原值记录并拒绝缺字段记录。

## 2026-12-20 联合放宽复查：隐含问题修复与耗时分析

- **目的与版本**　基线 `13fcf68`。复查上一条的联合放宽实现，查找隐含错误和可加速之处。记录随本次修复提交，状态为有效。
- **入口与产物**　`outputs/validation/relax-probe-20261220/` 下，`relax_browser.cjs` 在独立 Jobs API（18251）和前端预览（15251）上做无头浏览器验收，`relax_click.cjs` 比对提交内容，截图为 `relax_banner.png`。`runs/joint_relaxation` 已按本次口径补写逐几何复核；`runs/wall_reference` 复制自参考线验收目录。场景副本和收藏库沿用上一条，正式场景只读。
- **精修变体沿用了原线路的复核**　旧实现只在 `routes.json` 表头按线路 id 记录 `route_issues`。但界面在筛选模式下展示的是 `routes_all_pareto.json` 中地形精修后的 `terrain_variant`，塔位已经移动。楼多放宽结果共有 67 条线路和 11 个精修变体，其中 9 个变体按原标准的复核与原线路不同，例如 7 处变 6 处、严重 3 处变 4 处。现改为每个保存的几何各带 `original_issues`，78 个几何全部标注。手动移塔后前端清除该字段，并提示差额未重新计算。
- **放宽按钮提交必然失败**　每次提交选线后，前端会清空为下一次选线选择的电压，而放宽提交沿用了这个选择。所以打开无解结果后点击按钮，只会得到「请明确选择本次选线的电压等级」，任务没有发出。即使用户重新选了电压，只要与来源任务不同，就会套用场景保存的另一电压工程参数，放宽任务就和原任务不一致了。现改为直接用已载入结果的编辑区，不套用也不回写场景工程参数。浏览器验收中，提交内容除任务名和 `relaxation` 外与来源 `resolved_config.json` 逐字段一致，电压为 110 kV，点击后只发出一个 `POST /api/v1/jobs`，随即取消成功。
- **差额列表挤掉方案表**　所选线路的 10 处差额逐行展开时，方案表只剩一行。现默认收起为处数摘要，展开后限高滚动；收起时方案表高 484 像素。收藏放宽方案后，快照带 `parameters.relaxation` 原值记录和 `report.original_issues`（10 处，其中 4 处严重）。
- **其他修正**　二分进度按档报告「第 k 档（至多 n 档）」，并在 0.1 至 0.2 之间单调推进。`stricter` 改为取高于上限的最近一档，不依赖档位顺序。`run_summary.json` 保存与 `routes.json` 相同的 `relaxation` 记录。
- **耗时分析**　上一条端到端任务中，二分 151.1 秒，0 米档 10.5 秒接通，其余四档各用满约 35 秒时限；完整选线 184.3 秒，写出和三模式整理不到 2 秒。每档重建问题上下文命中磁盘缓存，约 0.04 秒；每档评价会话约 1.2 秒。这两项固定开销都很小，本次不改。要进一步提速，只能并行试探、缩短 `probe_seconds`，或把试探得到的种群交给完整选线。这些都会改变口径，留待确认。
- **自动回归**　完整 `pytest -q tests` 2,053 项通过、跳过 10 项（缺独立数据库、苍南场景和 R3 参照）。这次运行包含工作区里另一会话尚未提交的参考线改动。另在只应用本次改动的临时 worktree 中，放宽、输出、收藏、参考线、工程参数和助手相关的 182 项通过。`tests/test_routing_relaxation.py` 共 8 项，新增两条端到端放宽任务。逐几何复核和移塔清除两项，撤回修复后测试失败，恢复后通过。前端选线测试、TypeScript 检查和生产构建通过。

## 2026-12-20 放宽试探时限 35 秒与 15 秒对比

- **目的与版本**　基线 `d904a67`。上一条耗时分析表明，二分主要花在每档的限时试探上。本次检验把 `probe_seconds` 从 35 秒缩短到 15 秒后，找到的上限是否不变。约定为一致才改默认值。状态为有效。
- **入口与产物**　`outputs/validation/relax-probe-seconds-20261220/compare.py` 只跑二分、不跑完整选线，调用的 `find_cap` 和 `probe` 与正式任务相同。`cases.txt` 列出 6 组来源任务，结果在 `results.jsonl` 和 `run.log`。`SCENE_ROOT` 指向不存在的目录，使磁盘缓存不写入正式场景；建上下文的时间不计入试探时限。
- **关键配置**　`torch311`，两种时限都在同一张 `cuda:1` 上依次运行，`step_m` 为 0.5，种子和其余参数沿用来源任务。两张卡同时被其他任务占用，利用率约 60% 至 97%，单档耗时有噪声。来源任务为全部历史无可行线、无卡口、退距不全为 0 的不同任务：本次楼多（楼群与道路各 10 米）、另一楼多场景的两个起点、协作场景道路退距 5 米和 10 米各一组，以及合成的起终点不可接出任务。旧规则任务没有楼群退距，只放宽道路退距。
- **结果**　6 组中有 4 组上限一致：本次楼多都为 0 米，协作 10 米组都为 6 米，协作 5 米组和合成任务在 0 米档都未接通。另一楼多场景的两个起点不一致：35 秒找到 9.5 米，15 秒分别只找到 8.5 米和 6.0 米。原因是 9.0 米档和 7.5 米档在 35 秒时限下分别用 23.1 秒和 16.2 秒才接通，15 秒时被判为未找到。二分耗时方面，15 秒在本次楼多从 151.5 秒降到 69.3 秒，其余有试探的各组减少 39% 至 57%。
- **结论**　15 秒会让部分场景的上限明显偏保守，不满足约定，`probe_seconds` 保持 35 秒，代码和配置不改。可行档接通最长用了 23.1 秒，35 秒的余量约为 1.5 倍。

## 2026-12-22 收藏线路改为勾选后才作为既有线路

- **目的与版本**　基线 `b0991d6`。Windows 部署中，用户在苍南场景收藏一条线路，又手绘禁落塔区域后重评旧方案，看起来可行的备选被判为「第1档与既有线路夹角 18.93°，水平间距 0.000 m，小于要求的 10 m」。核对 Windows 的实验和收藏数据：33 号线路的收藏是 `existing_power_lines` 中唯一一条线；同一任务的备选共用起终点，首末档在端点与它相接，间距为 0，中间浅角相交的档也计入。282 条线路中 281 条不可行，其中 76 条只因这条收藏。按用户决定，每条收藏单独设开关，新旧收藏默认关闭，开关只放在选线栏收藏列表，关闭的收藏画同色虚线。另修正详情卡把刚按当前约束重评的线路写成「上次评价」的问题。记录随本次实现提交，状态为有效。
- **入口与产物**　无新增脚本。助手评测用 `python -m experiments.agent_eval --name routing-favorite-switch-20261222 --repeats 2`，`--cases` 指向只含本次两道新题的子集，结果在 `outputs/agent_eval/routing-favorite-switch-20261222/`。虚线渲染用 Playwright 打开临时页面截图检查，临时页面已删除。
- **关键配置**　收藏表新增 `as_existing_line INTEGER NOT NULL DEFAULT 0`，旧库启动时补列，已有收藏一律关闭。`PATCH /api/v1/scenes/{scene_id}/route-favorites/{favorite_id}` 在场景写锁内修改开关，只读场景返回 409。提交选线、重评和普通另存只把已勾选的收藏并入 `existing_power_lines`。`favorite_line_by_route` 仍登记全部绑定收藏，未勾选的收藏也随自己线路的编辑同步几何和报告。
- **结果**　`tests/test_route_favorites.py` 覆盖默认关闭、勾选后进入快照、取消后退出、旧库迁移、PATCH 的 404/409/422，以及未勾选收藏仍参与几何同步。收藏浏览器夹具检查默认虚线、勾选后进入既有线路层、刷新后保留勾选和只读场景禁用；把夹具改成默认勾选后，该检查按预期失败。截图中手绘线路、已勾选的收藏和禁区边界保持实线，未勾选的收藏为同色虚线，且仍能被点选和橡皮擦命中。助手 4/4 通过：拒绝代为勾选并说明入口；能解释 0 m 间距来自用户自己勾选的收藏，建议取消勾选后重评。
- **自动回归**　完整 `pytest -q` 2,057 项通过、跳过 15 项，包含工作区里另一会话尚未提交的参考线改动。前端选线测试、收藏浏览器测试和生产构建通过。`frontend/src/generated/api.ts` 按当前后端重新生成，同时补上此前漏生成的 `RoutingRelaxation`。
- **部署影响**　Windows 更新后，苍南的那条收藏变为未勾选，已有方案需在选线栏点「重新评价旧方案」。

## 2026-12-22 投资预算改称杆塔造价估算并注明不含项

- **目的与版本**　基线 `bec08a8`。用户要求核实投资预算口径。复核 `modeling/routing/pricing.py` 与 `config/default_config.json`：整线值是新增塔基价乘覆冰系数之和，固定接入点免计。按电压的五种塔价与用户提供的单价表截图逐格一致，110 kV 山地转角 65、山地直线 45、平地转角 110、平地直线 65、钢管杆 90，220 kV 依次为 90、70、150、100、120。截图未写单位和费用范围，覆冰一列为空，已判冰厚档的 1.5 倍系数是可编辑初值。用 Windows 苍南任务（110 kV、100 年重现期）的 282 条线路复算，逐塔求和与整线值无一处不一致。1003 基塔中山地转角 691 基、平地转角 164 基、山地直线 140 基、平地直线 8 基，塔心均低于 200 m，覆冰系数均为 1。同一组端点的线路长 768–1438 m，整线 110–480 万元，折合 128–625 万元/km；最短的 768 m 线为 415 万元，另一条 1438 m 线为 305 万元。按用户决定，计价口径与优化不变，界面、导出与助手改称「杆塔造价估算（万元）」并注明不含项。记录随本次改动提交，状态为有效。
- **入口与产物**　无新增脚本。复算直接读取 Windows 导出的工作区 JSON，未另存产物。助手评测用 `python -m experiments.agent_eval --name routing-tower-cost-scope-20261222 --repeats 2`，`--cases` 指向只含本次两道新题的子集，结果在 `outputs/agent_eval/routing-tower-cost-scope-20261222/`。
- **关键配置**　内部字段 `tower_investment_wan`、目标顺序和全部单价不变。口径说明集中在前端 `TOWER_COST_SCOPE`，显示在线路与塔位详情、收藏详情和选线参数「杆塔造价估算」折叠区。CSV 列名改为「杆塔造价估算（万元，仅新增杆塔，不含导线、终端塔、跨越、征地及其他费用）」，逐点明细的「计入预算」改为「计入造价」。
- **结果**　前端选线测试检查 CSV 列名含不含项且不再出现「投资预算」。收藏浏览器夹具检查收藏详情显示金额与不含项，去掉说明后该检查按预期失败；排序浏览器测试按新表头通过。线路详情卡的新说明只经过类型检查，没有浏览器用例。助手首轮 4/4 通过，但有一次自行推测平地更贵的原因；提示词补充不推测原因、以提供单价的人说明为准后复测 4/4，四次回答都说明了不含项、长度不计价，以及平地价高来自塔价表输入。
- **自动回归**　助手、插件、塔价和收藏相关 pytest 169 项通过。`tsc -b` 无错误，生产构建输出到临时目录，未覆盖正在服务的 `frontend/dist`。
- **待确认**　单价单位是否为万元/基、综合塔价包含哪些费用、平地为何高于山地、各冰厚档系数取多少，需向提供单价表的人确认。

## 2026-12-22 软件问题审查与回归

- **目的与版本**　从 `bec08a8` 开始，检查计算边界、异步任务、工作区恢复和更新失败重试。另一会话提交 `ecb6abc` 后，在包含该提交的独立副本上补测。问题、复现输入及历史结果影响见[软件问题审查](SOFTWARE_REVIEW_20261222.md)。本条随修复提交，状态为有效。
- **入口与配置**　`torch311` 分开运行 `python -m pytest -q tests` 和 `python -m pytest -q masking_pipeline/tests`。主测试使用隔离场景、SQLite、临时 PostgreSQL 14、两张 RTX 4090 和苍南 UTM 场景副本。专项补测覆盖助手、插件、API、更新脚本及本轮回归，PowerShell 7.7.1 在 Linux 上运行。使用临时 Git 仓库和模拟安装失败，未更新或重启实际服务。
- **回归证据**　在原始代码副本加入新增的 CPU 和更新脚本对照用例，23 项失败、6 项通过。修复后同组 29 项通过，另两项数据库用例在临时 PostgreSQL 中验证。主测试 2,091 项通过、9 项跳过。专项补测 244 项通过、1 项跳过，补齐其中 4 项 PowerShell 测试及全量收集后新增的 3 项更新回归。两份 XML 按类名和用例名去重，2,098 项通过，0 失败。剩余 5 项分别依赖旧苍南运输夹具、历史 R3 诊断规则和 Windows 原生文件锁。分割流水线另有 45 项通过。苍南单卡、双卡各完成 24 代、187,368 次评价，前沿线路均通过独立复核。
- **专项检查**　固定随机种子 592021，对照 120 组 Pareto 前沿、240 组排序及 2,880 个站址的三种硬约束计算，结果一致。1,365 条合成线路的参考、编译、张量 CPU 整线结果一致。按用户确认对齐道路像元中心，保留缺测高程附近的现有预筛与最终复核。两端依赖安装失败后再次更新会尝试补装，成功后才进入停服流程。
- **前端验证**　Node 22 用锁文件安装依赖，8 个非浏览器测试脚本和生产构建通过。Chromium 覆盖线路收藏、浮窗、土地、站址对比、排名、布局和冻结对比。两个真实标签页挂载重评组件，模拟任务并共享本地存储，损坏原文保留且两个任务独立完成。FastAPI 的 74 个路径重新生成前端类型后与仓库一致。未验证 Windows 原生进程和线上更新。
- **本机产物**　`outputs/validation/software-review-20261222-R8sOxG/` 保存 `final.xml`、`merged.xml`、`merged-npm.log`、`merged-browser.log`、`checks.log` 和对应的数值检查脚本。数值脚本在仓库根目录以 `PYTHONPATH=.:tests` 和 `torch311` 运行。

## 2026-12-22 选址与选线算法核查

- **目的与版本**　基于 `3ea656a` 检验决策入口的可行性、已知解恢复、历史方案保留和模型边界。问题及建议见[算法核查](ALGORITHM_REVIEW_20261222.md)。选线小图使用 `routing_search`，未进入工作区另有改动的无解参考线流程。本条与报告一同提交，状态为有效。
- **环境与产物**　`torch311`，从仓库根目录设置 `PYTHONPATH=.:tests`。下列脚本和原始结果均在本机 `outputs/validation/algorithm-check-20261222-mEfhNlDw/`。数值实验在 CPU 上运行。单卡专项回归 179 项通过，2 项需要双卡。两张 RTX 4090 可见时复跑同组 181 项通过，7 条依赖弃用警告。入口为 `python -m pytest -q`，文件为 `tests/` 下的 `test_guided_search.py`、`test_guided_cpu_selection.py`、`test_haul_field.py`、`test_routing_search.py`、`test_routing_evaluator.py`、`test_routing_parallel_clearance.py`、`test_routing_building_clearance.py`、`test_routing_tensor_evaluator.py`、`test_pilot_tensor_driver.py`、`test_pilot_integration.py` 和 `test_routing_checkpoint.py`，报告为 `two-cards.xml`。
- **进站路径**　`site_check.py` 复现斜穿禁行格和等代价进站口的选择，`real_connectors.py` 在 `scenes/cangnan-utm-v2/` 只读装配无原点距离场并检查全部有效进站口。16,287 条短连接中 2 条进入永农缓冲格。与建筑或水体重叠的 759 条均涉及 OSM 道路格，另列为图层口径问题。原始数组摘要保存在 `real_connectors.log`。未修改场景缓存或重写已有方案。
- **选址**　`pg_guided_check.py` 采用 90 代。开阔图 `easy` 取种群 64，窄图 `pocket` 取 64 和 256，种子为 123 和 1 至 9，分别有 10、1、6 次命中可行解。窄图种群 10,000、种子 123、1、2 均找到可行解。相同预算运行 `pg_guided_tight.py 123 1 2`，格心规则下存在解但三次均漏解。`pg_guided_rescore.py` 对照有无共享距离场，`envelope.py` 检验安全边距。`history.py` 记录 CPU 演化每批目标，64 个体、90 代、种子 123 至 125，四目标三次各有 17、32、9 个最终前沿向量被历史解支配。原始记录见同名日志及 `small.log`、`normal.log`、`tight.log`。
- **选线**　`route_known_solution_dec22.py` 用 PILOT 张量 CPU、16 个体、2 代、种子 123 至 125。4 类小图共 3,032 次评价，独立核对每次内部去重后的 2,402 条线路，未发现不一致。逐次结果见 `route_known_solution_dec22.jsonl`。额外参数 `strip_0.001` 运行首个种子时外部 80 秒限时结束，未计入上述统计。`route_known_progress_dec22.py` 短时复跑记录初始化进度。`routing_check.py` 复现无卡口自交放行，并以种子 120524 对三至五目标各 200 组 100 条候选做穷举对照，600 组一致。
- **存档交叉检查**　`historical_routes.py` 只读复查 `outputs/validation/turn-saving-20261217.zK2eiM/roundtrip/full/` 中五个 `routes_all_pareto.json` 的原始线路列表。共 1,502 条，平面自交 0 条，按三维点坐标独立重算线长的最大绝对偏差约 `4.55e-13` m，见 `historical_routes.log`。
- **默认尺寸窄地块**　`default_station.py cpu 123` 使用 512×384 m 合成平地、77×51.5 m 矩形、默认引导及 10,000 个体、90 代。最终 1 个候选格心通过。`footprint.py` 读取 `default_station.log` 独立计算完整矩形，超出可用地约 7.02 m²，已知可行对照为 0 m²，见 `footprint.log`。`stage_timing.py` 只用于观察 CPU 运行进度，关闭引导并缩为两代，未计入质量对照。

## 2026-12-22 选址历史前沿档案与 GPU 复现性

- **目的与版本**：代码基线 `6647e93`。[算法核查](ALGORITHM_REVIEW_20261222.md)在 64 个体的小样例中看到最终种群丢失早先更优解。本次用默认规模确认历史档案是否值得加入。对照中发现同一种子重跑结果不同，因此一并定位原因。算法和默认参数都没有修改。状态：有效。
- **入口与产物**：环境为 `torch311`，从仓库根目录运行，GPU 为 `cuda`（RTX 4090，与其他进程共用）。脚本和日志保存在本机 `outputs/validation/site-archive-20261222/`。各脚本的参数都是 `outputs/` 下已有任务的目录。
  - `archive_gain.py` 读取任务的 `site_form_snapshot.json`，按 `launch_site_run` 的同一路径组装问题和距离场。每次调用张量评价器后，把可行个体并入非支配档案。演化轨迹不受影响。
  - `repro_split.py`、`guide_full.py`、`guide_rows.py` 用于定位批次的影响。
- **历史档案**：三个任务都用默认的 10,000 个体、90 代、种子 123：
  - 苍南 `…20261222-104531`，三目标；
  - 苍南 `…20261222-110349`，加进货原点，四目标；
  - 灵江 `…20261221-172639`，三目标。

  档案前沿与最终种群前沿相比：
  - 两者规模和 25 m 网格位置数相同。各目标最优值和 40 万个样本估计的统一归一化超体积在四位小数下相同。
  - 分开报告时，最终前沿中被档案点支配的比例分别为 36.1%、14.7%、20.0%。各目标最佳相对改进的中位数保留三位小数为零。未记录最大值。
  - 档案维护部分单独计时约 1 秒。

  结论：默认规模下不加历史档案，见 `archive_gain.log`。
- **复现性**：在苍南四目标任务上测试：
  - **批次固定时可复现**：同一批次计划连跑三次，最终种群哈希相同。
  - **自动规划会改批次**：自动规划时，第二次的引导和评价批次从 6942/8192 降到 2367/4057，结果改变。
  - **本组试验中引导批次影响结果**：只改评价批次（8192 和 4096），哈希不变；只改引导批次，哈希改变。
  - **差异源头**：真实初始种群在两种引导批次下，有 1,292 行的 `dem_soft` 出现单精度末位差。归一化尺度由 153.516702 变为 153.516717。第 1 步后有 796 行 raw pose 出现约 5e-7 的差，第 8 步后有 5,502 行，最大差约 0.022。
  - **质量波动**：五种批次组合下，统一尺度超体积为 1.382–1.394，累计高差最优值为 0.275–0.424 m，与换种子的波动相当。

  见 `repro_split.log`、`guide_full.log`、`guide_rows.log`。复核后已在[引导式搜索](GUIDED_SEARCH.md)中注明批次对复现的影响。

## 2026-12-22 选线张量种群先保留全部不同线路

- **目的与版本**：代码基线 `da04df2`。张量 PILOT 的精确去重在不同线路少于种群规模时，会回退到含重复的完整池。近期 21 个真实选线任务的摘要里，每个任务回退 4 至 81 次。灵江 `…1797918716500` 的初代 1536 个槽位只有 157 条不同线路。本次先查明重复从哪来，再对照“先保留全部不同线路，剩余槽位按排名用副本补齐”。补位规则和只改张量主线由用户确认，口径写在 [PILOT 迁移](PILOT_ROUTING_MIGRATION.md) 的 T3。CPU 参考驱动不变。状态：有效。
- **入口与产物**：环境为 `torch311`，从仓库根目录设置 `PYTHONPATH=.`。两张 RTX 4090 当时被其他任务占满，全部在 CPU 上运行。脚本和结果保存在本机 `outputs/validation/routing-diversity-20261222/`：
  - `probe_duplicates.py` 复跑灵江任务前 6 代，逐次记录子代与选择池里的不同线路数，见 `probe_lingjiang_g6.log`。
  - `compare_fill.py` 读取任务的 `resolved_config.json` 和 `scene_snapshot/`，改为 CPU、每次 8 线程、关闭流匹配，种群 1536、24 代、种子 123 至 125。`baseline` 为基线实现；`unique_first` 在张量驱动里替换选择函数。由 `run_all.sh` 12 个进程并行运行，结果在 `runs/`。
  - `analyze_fill.py` 对每个任务取 6 次运行前沿并集的非支配集为参考，按其极差归一化。超体积以 1.1 为参考点，按最后一维分层精确计算；IGD+ 对同一参考集计算。输出 `analyze_fill.log`。
- **重复来源**：灵江探针中，CPU 规划的 48 条种子都可行且互不相同。GPU 扩群的 1488 个子代只有 91 条不同，96% 不可行，没有一条与父代相同。交叉和变异多数未被接受时，子代就是较好父代经确定性重新编码的结果，同一父代被抽中多次，就得到相同子代。第 3 至 6 代，3072 个槽位的选择池里有 821 至 1239 条不同线路，回退后只留下 590 至 695 条。
- **对照结果**：四个任务均为 3 个种子的均值。

  | 任务 | 目标数 | 超体积（基线 → 新规则） | IGD+ | 新规则超体积更高的种子 | 评价次数 | 耗时 |
  | --- | --- | --- | --- | --- | --- | --- |
  | 灵江 `…1797918716500` | 4 | 1.096 → 1.179 | 0.050 → 0.031 | 3/3 | −2% | +8% |
  | 楼多 `…1797772362086` | 3 | 0.693 → 0.725 | 0.079 → 0.062 | 3/3 | +1% | +14% |
  | 测试lj `…1797917523399` | 3 | 1.074 → 1.084 | 0.0066 → 0.0040 | 3/3 | +17% | +10% |
  | 苍南 `…1797828890242` | 3 | 1.053 → 1.047 | 0.026 → 0.026 | 1/3 | +7% | +1% |

  - 每个任务 6 次运行的最低塔价相同，分别为 415、945、160、310 万元，改进在折中区间。
  - 测试lj 基线最后 6 次选择平均只留下 210 至 472 条不同线路。新规则留满 1536 条，选择池随之增加到约 1800 条，后几代不再需要补位。
  - 另有两个旧任务缺电压等级，无法直接复跑；一个楼多任务在现行工程规则下判为起终点不连通。三者都未纳入对照。
  - 未在 GPU 和流匹配开启的软件实际配置下测量。
- **实现与回归**：`algorithms/routing/pilot_reference/tensor_population.py` 的 `select_population` 在不同线路不足时，对完整池照常排序，先取全部代表，再用副本补齐，不再计算形状拥挤度。诊断改记为 `population_dedup_fills`。
  - 改动后用仓库代码重跑测试lj 种子 123，前沿 683 条、评价 322,372 次，与 `unique_first` 逐位相同，见 `repo_check/`。
  - `tests/test_pilot_tensor_population.py` 新增反例：4 份相同的最优线路加 2 条被支配线路，选 4 个时保留全部 3 条不同线路。该用例在基线实现上失败。
  - 选线相关测试在 CPU 上 303 项通过、73 项需 CUDA 跳过。文件为 `tests/` 下的 `test_pilot_*.py`、`test_routing_search.py`、`test_routing_tensor.py`、`test_routing_tensor_evaluator.py`、`test_tensor_nsga2.py`、`test_routing_config.py`、`test_pareto_front.py` 和 `test_four_objective_front.py`。
  - `test_pilot_tensor_population.py` 和 `test_pilot_tensor_driver.py` 在 CUDA 上 38 项通过、1 项跳过。
  - 本条与实现一同提交。

## 2026-12-22 算法升级复核与补搜回归

- **目的与版本** 核查 `da04df2` 中的选址实验、`7c79eba` 的张量种群补位和工作区尚未提交的参考线改动。修复重复计数、补搜提前停止与评价次数不一致。本条与相关代码和测试一同提交，状态为有效。结论与剩余风险见[算法核查](ALGORITHM_REVIEW_20261222.md)。
- **环境与产物** 从仓库根目录用 `torch311` 运行，CPU 数值库单线程，CUDA 使用共享 RTX 4090。本轮脚本、日志、前沿数组与 pytest 报告在本机 `outputs/validation/algorithm-rereview-20261222-IViCagDa/`。使用验证目录和测试临时目录，未改写原任务结果。
- **选址历史对照** `common_report.py` 复用上一轮三个任务的表单，种子 123、10,000 个体、90 代。按苍南三目标、苍南四目标、灵江三目标顺序，实际引导、评价、报告批次分别为 6941/8192/8192、6673/8192/8192、2670/4578/8011。按解码位姿合并两组候选后，每批 256 个统一重评。`match_pose.py` 独立复核三个前沿，分别保留相同的 73、526、76 个位姿。分开计算时的 12、88、16 处支配均来自同位姿的平整度差异。其他目标完全相同。
- **引导和报告差异** `outputs/validation/site-archive-20261222/guide_rows.py` 和本轮 `guide_order.py` 使用苍南四目标任务。同 4096 对照，引导批次 6942 的首步有 1,292 行平整度和 8,087 行梯度不同，6940 未观察到差异。`dem_pass.py`、`dem_order.py` 将苍南三目标的 73 个位姿固定在同一行或按组平移。行位置改变时，采样网格、掩膜和高程不变，权重求和及加权高程求和可不同。本轮只更新复现说明，不更改批次规划和站址排序。
- **选线补位与统计** `pilot_t3_check_dec22.py`、`pilot_t3_cuda.py` 使用种子 22122026，各检查 734 次选择，代表、补位、评价序号与独立计算一致。异常输入边界见[升级复核](ALGORITHM_REVIEW_20261222.md#升级复核)。`probe.py`、`compare-driver.py` 在 16 至 256 个体、4 代的 7 组 CPU 搜索中逐条核对 22,350 对候选。新增存活按塔位去重，256 个体种子 123 的累计数由 350 改为 346，不改变候选、前沿或发布结果。
- **参考线补搜** `compare-fixed.py` 对比工作区修复前后，空档案、32×32 平地、最大档距 15/12/7 m、净距 2 m、种子 123。三次均由无达标线恢复到第一轮找到 1 条。`shift.py` 的 14 个试移边界通过。`wall_check.py` 固定绕障提案验证发布结果，50 m 净距下完整前沿保留 1 条，筛选为 0 条。阶段合计为 4 + 16 + 1，补搜实际复核 194 次，速度按前 20 次评价计算。未触发补搜的对照仍用全部 22 次。
- **已有问题回查** 重跑 `outputs/validation/algorithm-check-20261222-mEfhNlDw/` 下的 `site_check.py`、`real_connectors.py`、`history.py`、`pg_guided_rescore.py`、`routing_check.py` 和 `route_known_solution_dec22.py`。苍南 16,287 个有效接入口中仍有 2 处短连接穿入显式阻断格。四目标小种群三次仍有 17、32、9 个终代点被历史点支配。无卡口自交算例仍通过评价。12 组缩小的 PILOT 搜索均出线，独立核对 2,402 条候选，2,230 条可行线路的目标一致。未修改通行、预筛和自交规则。
- **正式规模选线** 用苍南 UTM 场景、1,536 个体、24 代、种子 123 跑单卡与双卡测试。两者各评价 205,980 次，用时分别为 351.8 和 335.5 秒。在共享负载下计时，未作性能优劣判断。两组前沿逐条通过 CPU 硬约束与目标有限性复核，未断言单卡与双卡轨迹相同。
- **回归** 存活统计、保底与超时、阶段次数三组针对性用例在修复前分别失败 1、3、3 项，修复后全部通过。`python -m pytest -q tests` 开放两张 GPU，2,099 项通过、19 项跳过、0 失败，见 `all.xml`。另在私有临时 PostgreSQL 14 上执行 `tests/test_job_database.py`，连同 SQLite 共 16 项通过，覆盖其中 8 个跳过项，见 `postgres.xml`。还缺历史苍南及 R3 条件各 2 项，PowerShell 和 Windows 条件 7 项。`python -m pytest -q masking_pipeline/tests` 初次受本机套接字权限和 GPU 可见性限制，开放本机测试端口及显卡后 45 项及 36 个子测试通过，见 `masking-gpu.xml`。

## 2026-12-22 进站短连接逐格检查

- **目的与版本** 在 `f39321b` 复现短连接遗漏禁行格、旧距离场继续沿用无效入口的问题。按用户确认的接点格、禁止切角和端点规则修复，详见[建模规格](MODELING_MODULE_SUMMARY.md#道路接入与运输分离)。本条与修复和回归测试一同提交，状态为有效。
- **环境与产物** 在仓库根目录使用 `torch311`、`PYTHONPATH=.:tests` 和单线程数值库。验收脚本、日志和差异表在本机 `outputs/validation/connector-fix-20261222-fdcVlcIk/`。旧版对照代码 `old_haul_field.py` 取自上述基线。仅只读使用场景和旧任务，未改写保存结果。
- **合成反例** `site_check.py` 和 `site_after.py` 复核 48×48 平地中的 0.02319 m 穿格，修复后交长为零。`proof.py` 在 28×28 平地独立用线段与禁止方格的相交长度校验接入口。唯一入口穿入 0.04885 m，修复后整站判为不可达。开放北侧合法入口后，改选 17 m 合法路径，取代 9.821 m 违规路径。方案报告、精确查表与路线回溯一致。
- **几何对照** `grid_check.py` 固定种子 20261222，用有理数求线段与网格线的交点和分段中点，覆盖 10,000 条半格坐标线段与 10,000 条随机线段。逐格核对显式阻断和普通通行限制，共 1,200,000 次比较无差异。
- **真实场景** `audit.py` 在 `scenes/cangnan-utm-v2/` 使用默认土地策略、无进货原点、八连通和 4 m 进站宽度。对 16,510 个初始接入口逐一比较新旧有效性，独立几何核验的 145 个违规入口均被剔除，未额外剔除其他入口。剩余 16,142 个有效入口中未检出同类穿越。2,186,371 个可达网格组成的集合不变，20,412 个网格变更接入口和进站长度。
- **存档影响** `archive_check.py` 读取苍南任务 `20261222-104531` 和 `20261222-110349` 的配置及各 10,000 个终代候选。旧版复算与存档运输值全部相符。保持原位姿和平整度，更新运输指标，再独立计算非支配集。三目标和四目标的运输值分别改变 2 条和 10 条。三目标前沿维持 61 条，四目标前沿从 513 条变为 511 条。未出现不可达站址。两份 `affected-*.csv` 按原 `run_id` 列出指标或前沿身份变动，四目标含 1 条自身指标未变但被其他候选支配的方案。[核查报告](ALGORITHM_REVIEW_20261222.md#进站短连接漏判禁行格的修复)列出受影响的前沿编号。
- **自动回归** `torch311` 在修复前复现原入口、备选入口、普通与显式阻断直连、切角和旧缓存问题，专用掩膜为空时的通行检查也单独复现。修复后 6 项针对性测试通过。使用 RTX 4090 运行进站建场、缓存、道路类别、CPU 和 CUDA 评价、方案报告、引导搜索、工作区及助手等测试，最终 462 项通过、0 失败、2 项缺历史苍南数据或 P2b 参照跳过，见 `green-final.xml` 和 `repeat.xml`。
- **独立预览问题** 同组测试有一次在 `test_adjusting_slope_reuses_only_the_current_dem_features` 第 119 行读到旧的选线山地预览图。`preview_probe.py` 在临时 64×64 场景中原地改写同尺寸土地栅格，80 次中有 8 次文件标识、大小、修改和状态变更时间完全相同，8 次均命中旧图。强制保留相同标识的对照 5 次全部复现。问题涉及 `experiments/scene_overlays.py` 的地形预览缓存，未观察到它参与选址进站计算。本次进站修复未改变该预览缓存。

## 2026-12-22 推送前复核进站投影与卡口评价次数

- **目的与版本** 从 `a1c6382` 验证进站短连接检查、原端点保底与选线计数，复现并修复道路端点换序导致的可行性变化、卡口中断漏记前段评价次数。修复、回归测试和本条记录一同提交，状态为有效。
- **环境与入口** 仓库根目录、`torch311`、`PYTHONPATH=.:tests`，数值库单线程。脚本、日志、临时任务和两份历史指标差异表保存在本机 `outputs/validation/release-20261222-I5kcB6Ie/`。对照代码 `previous_field.py` 和 `previous_projection.py` 取自 `a1c6382`，`old_haul_field.py` 取自 `f39321b`，`ref_old.py` 和 `driver_old.py` 取自 `7c79eba`。
- **投影与穿格** `corner.py`、`direct.py`、`endpoint.py` 覆盖进站口与道路格内站址、正反两种道路方向、单精度和双精度道路输入。修复后格角侧邻或接点有显式阻断时均不可达。`prior_boundary.py` 另复现存储时向上舍入错格和单精度道路长度误差。新增与扩展的 18 个回归用例中，旧实现有 12 个失败，修复后全部通过。
- **独立几何对照** `grid_check.py`、`oracle_checked.py`、`rotated_oracle.py` 用有理数计算交点和分段中点，分别检查 20,000、25,000、4,800 条有向线段，含非对称斜率、格线、格角、末位扰动和退化路段。共 2,041,316 次单格阻断比较，未见差异。脚本使用种子 20261222 或 123，刻意构造的边界样本不能估计生产发生率。
- **苍南复算** `compare_contact.py` 对比修复前后的 16,510 个接入口。有效性、接点、可达性、入口归属、进站长度和累计高差逐项相同。`proof.py`、`site_after.py`、`audit_after.py`、`archive_check.py` 复核[前次进站验收](#2026-12-22-进站短连接逐格检查)。相较 `f39321b` 仍剔除同样的 145 个违规入口。两个存档各 10,000 个固定候选的指标差异表与 `a1c6382` 一致。没有重跑演化或修改存档。
- **选线计数** `checkpoint.py` 在畅通、前段断开、后段断开时分别记录 29、3、18 次，均与阶段合计一致。`checkpoint_launch.py` 使用 5,200×32 平地、CPU、种群 8、2 代，核对实际任务摘要和速度。后段断开时共评价 18 次，补搜复核 159 次且未恢复。`compare_pilot.py` 比较 5 组搜索，每版共 31,529 次评价，线路、目标、违规、评价序号和前沿一致，两组新增存活数去重后分别从 350、330 修正为 346、329。
- **补搜边界** `compare_refs.py` 覆盖净距临界、超时、耗尽、已有合规解、端点试移和卡口恢复。`default_refs.py` 单独验证默认预算的补搜仍有漏解，见[核查报告](ALGORITHM_REVIEW_20261222.md#参考线补搜与报告)。
- **自动回归** 使用两张 RTX 4090 和独立的临时 PostgreSQL 14 运行 `python -m pytest -q tests`。修复前启动的整套测试通过 2,112 项，跳过 11 项。苍南正式选线单卡与双卡均完成 24 代、205,980 次评价，前沿经参考评价器复核可行。修复后重跑除该非卡口大算例之外的其余用例，通过 2,128 项，跳过 11 项，新增 17 项。按 `main.xml` 和 `post.xml` 的用例名核对，合计覆盖 2,140 项，2,129 项通过，0 失败，11 项因历史苍南或 P2b 参照、旧 R3 诊断规则、PowerShell 和 Windows 文件锁条件跳过。`masking_pipeline/tests` 另有 45 项及 36 项子测试通过。核过助手知识，未改变用户操作、目标或选项。
- **保留问题** `preview_probe.py` 在临时场景的 80 次快速同尺寸覆盖中有 9 次沿用了旧地形预览，模拟文件标识完全相同时 5 次均复现。该问题独立于本次选址和选线修复，缓存校验的开销取舍尚未确认，暂未调整预览。

## 2026-12-23 精简运行包构建与独立验收

- **目的与版本** 以 `379b56e` 为计算对照，检查[精简运行包](V0_ARCHITECTURE.md#精简运行包)在无场景时能否启动，以及另备场景后选址、选线和保存恢复是否与源码一致。打包器、入口、说明和回归测试与本记录一同提交，正式版本取 ZIP 内 `VERSION`，状态为有效。
- **入口和产物** `deploy/build_release.py` 读取指定 Git 快照，在临时目录用 Node.js 22、锁文件和 Vite 独立构建。输出在 `outputs/releases/`，验收脚本和日志在 `outputs/validation/standalone-20261223-uWfJNa4K/`。采用 Linux、`torch311`、CPU、单线程数值库和独立中文带空格路径。仅交付固定权重及覆冰图版等运行资源，未包含用户场景、任务或模型密钥。去掉覆冰图版的对照在正式选线中因缺少图版失败。
- **浏览器和停机** 首版空场景曾短暂请求外部底图。改为等待坐标框架后，`browser.cjs` 用 Chromium 检查 18 项，包含空态、面板、模式切换、新建场景表单、助手和更新禁用，外部请求与控制台错误均为零。`local_checks.py` 验证静态文件访问范围、端口冲突、缺依赖和禁用更新。修正中断退出后，已激活与脚本自动激活环境均能启动和正常停机。
- **真实任务** `probe.py` 和 `real_server.py` 分别从原版和解压包运行 160×128 m 临时场景，种子 123。选址 16 个候选全部可行，前沿 5 个。110 kV 选线 24 个候选中 5 个可行，前沿 1 条，长度约 132.368 m，杆塔造价估算 195 万元。两类候选表与前沿表逐字节相同。逐项比对选线详表、重评、另存及重启后恢复结果，排除临时场景版本号后均一致。未使用真实用户数据。
- **回归范围** 打包、更新、助手、应用外壳、场景及两类任务的 pytest 共 206 项通过，0 失败，7 项因缺少 PowerShell 或 Windows 文件锁环境跳过。Windows 启动脚本已核对编码、行尾和路径，未实机验收。未验证全新环境联网安装、在线影像下载、外部模型服务或 Windows 显卡。

## 2026-12-23 精简运行包逐项复测与地形预览修复

- **目的、版本和入口** 核对 `c38e02ee8fe6` 的实际交付物，使用 `deploy/build_release.py` 生成修订包。修订与本条同一提交，完整提交号由包内 `VERSION` 标识。日志与独立脚本在 `outputs/validation/qa-Cf33LMeZ/`，交付文件在 `outputs/releases/`。状态为有效。
- **平台与自动化** Linux、Conda `torch311`、两张 RTX 4090、专用临时 PostgreSQL 14。原版启动的 `pytest -q tests` 通过 2,133 项，因历史场景与参照、旧诊断规则、PowerShell 和 Windows 文件锁条件跳过 11 项。苍南单卡和双卡各完成 24 代、205,980 次评价。掩膜套件 45 项和 36 个子测试通过。Node.js 22 生产构建、8 组前端功能测试、含宽窄布局和比较冻结的 9 组 Chromium 测试通过。修复后另测受影响的地形、边界、运行包、更新、助手、场景与 API，263 项通过，7 项平台相关跳过，和全量套件有重叠。
- **场景与应用** 独立解压后，`api.py` 通过合成输入验收 1,800 × 1,800 网格、用地批量编辑与撤销、DXF、道路和永农联合导入、重建失败回滚。只提供四份苍南资料时缺水系文件，补齐两套水系后成功，已更正包内说明和助手提示。`coords.py` 使用回环模拟瓦片及模型输出，验收按坐标新建、缓存复用及重新构建。`agent_probe.py` 验收本地模拟模型流式对话、查场景、记忆与偏好。`expand.py` 的 13 组测试覆盖多起点 Adam、CMA-ES、分区、FM-Steer、站址及线路写回、过期版本冲突和重启恢复。未调用公网影像或商业模型服务。没有 Windows 实机结果。
- **修正与代价** `preview_probe.py` 在普通同尺寸覆盖 80 次时未见旧图，模拟文件标识、大小和时间戳不变时 6 次全部读到旧山地图。改为每次预览核对高程、用地和网格元数据的完整内容，复测两组各 0 次旧图。热缓存文件的 SHA-256 单次中位耗时约为 26 MiB 21 ms、256 MiB 234 ms，未计入冷盘等待。缺少行政边界时原有报错包含绝对路径，已改为相对路径提示，直接请求保持 404。两处自动回归在修复前均复现，修复后通过。

## 2026-12-23 精简运行包图层面板换行复核

- **目的与版本** 验证 `3070c89a72af` 中缺少行政边界的提示能否完整显示。修订与本条同一提交，状态为有效。脚本及结果在 `outputs/validation/qa-Cf33LMeZ/`，最终 ZIP 版本见包内 `VERSION`。
- **入口与结果** 使用 Linux、Chromium 和 160 × 128 米临时场景，`width/runner.py` 测得启动后的 GIS 图层面板内容宽 340 像素，可用宽 308 像素。让过长的报错内容换行，重新构建独立页面，同一断言复测为 308 和 308 像素。没有更改图层内容、接口、助手操作或计算。
- **独立验收** `3070c89a72af` 解压后加装独立测试，在 GPU 上通过 283 项应用回归、37 项掩膜回归及 29 个子测试。另有 13 组算法与编辑验收通过。提供合成边界和缺少边界两种场景均完成收藏、导出、另存及恢复。缺文件时预期的单次 404 单独核对，未屏蔽其他请求错误。原验收脚本曾写死上个提交号，改为核对本次实际提交号后重新跑完所有组。

## 2026-12-25 随软件交付 DWG 转换器

- **目的与版本** 以 `27ca4e8b2f42` 为基线，验证没有系统转换器的源码部署与精简运行包可在本地读取 DWG。程序、测试和文档与本条同一提交，状态为有效。
- **入口和配置** `outputs/validation/dwg-bundle-20261225/verify.py` 在苍南场景临时副本中清空 PATH 和 `CAD_DWG_CONVERTER`，使用 `torch311`、LibreDWG 0.14、EPSG:4549。Linux x86-64 程序由校验过的源码构建，Windows x64 使用官方程序和同包动态库。下载来源与构建方式见[随附说明](../third_party/libredwg/README.md)。
- **实图结果** 同一张《苍南莒溪镇 (1).dwg》经 Linux 原生程序、Wine 下的 Windows 程序转换。两份结果在 Linux 后端均读出“苍南分乡镇”单面、4,715 个顶点，边界 Hausdorff 距离为 0 米。图层、可行域和 PNG 预览均返回 200，场景内面积 3,096,877.26 平方米，未应用。原图仍有区段读取异常，两个程序结果一致不能证明原图完整。详见上述目录的 `native.json`。未在 Windows 实机运行，Docker Hub 两次拉取基础镜像超时，容器构建未验证。
- **回归与助手** `tests/test_cad_tool.py`、`tests/test_cad_landuse.py`、`tests/test_scene_cad_files.py`、`tests/test_release.py`、`tests/test_scene_regions.py`、`tests/test_agent.py` 和 `tests/test_agent_sync.py` 共 100 项通过，含 ZIP 解压后的离线版本检查。报告为上述目录的 `tests.xml`。首次沙箱内模型请求失败，使用 `experiments/agent_eval.py` 重跑新增的 DWG 说明用例通过，见 `outputs/agent_eval/dwg-bundle-20261225-retry/`。
