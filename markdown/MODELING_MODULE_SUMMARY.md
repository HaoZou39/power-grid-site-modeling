# Modeling Module Summary

这个文档保存新仓库建模模块所需的全部信息。新仓库实现 `modeling/` 层时只服从本文档，不直接参考旧代码。

如果本文档信息不足，先补充本文档，再继续实现。

## 建模模块定位

数据层已经输出统一的 1 m 对齐矩阵。建模模块负责把这些数据转成 PyTorch 可微计算所需的张量和 evaluator。

目标公式和硬约束分别是 `modeling/site_model.py` 里的 `SiteObjective`、`SiteConstraint` 子类。`SiteModel` 把它们装在一起。`evaluate_site_objectives` 和 `compute_hard_constraints` 调用默认的 `SiteModel`，调用方不用改。`SiteProblemContext` 仍然只装数据，不是这些类的父类。

人工改建模时，类负责选择，公式文件负责计算：

- `SiteObjective`：一个目标的父类。`DemSoft`、`RoadDistance`、`DemandDistance` 是三个帕累托目标。`ObstacleSoft` 是软重叠惩罚，不参与帕累托比较。
- `SiteConstraint`：一条硬约束的父类。`ObstacleCountConstraint` 用足迹压到的禁止格数量作为 `constraint_violation`。
- `SiteModel`：把一组目标和一条硬约束装在一起。`default_site_model` 是当前搜索使用的那一组。
- `ObjectiveBatch`：一批站址和允许读取的张量。目标子类只从这里取输入。
- `dem_model.py`、`road_model.py`、`demand_model.py`、`obstacle_model.py`：对应公式。改数值定义时改这些文件，类只负责调用。
- `pose.py`：无界 raw pose 到场地内坐标的转换。
- `masks.py`：建筑矩形的软足迹和硬足迹。
- `context.py`：场景数据包，不含计算公式。
- `evaluator.py`：原来的两个函数入口，内部转发给 `SiteModel`。
- `construction_cost.py`：运输量接口。只返回沿路长度、进站长度和进站累计高差，不乘单价，也不把路径选择惩罚合并进指标。它不在 `OBJECTIVE_NAMES` 里。

建模模块不负责读取原始数据，不负责训练 Pareto Set Learning，也不负责实验脚本编排。

## 计算设备

pose 解码、软足迹和四个 soft 目标支持 CPU 与 CUDA，公式、目标顺序、dtype 和梯度含义保持一致；同一次评价的输入必须在同一设备上。设备不一致、NaN/Inf、shape 错误仍明确报错。CPU 上继续用 PyTorch 执行 soft forward/backward 和前期 Adam；“NumPy 后端”指演化算子，不代表把模型改写成 NumPy 或取消梯度引导。

设备解析在实验组装层创建场景张量之前完成。引导搜索默认有 CUDA 时使用张量演化，无 CUDA 时使用 NumPy 演化和 CPU 模型，具体配置以 `markdown/GUIDED_SEARCH.md` 为准。`modeling/numpy_evaluator.py` 组装本次搜索使用的目标、旋转足迹违例和精确进站查询。完整报告仍计算全部软硬指标。

## 变量设置

数据层输入已经是 1 m 对齐矩阵。建模层不再使用 10 m 坐标，也不负责 10 m 到 1 m 的映射。

建模层的站址 pose 使用连续 1 m 坐标：

```python
pose = [x, y, theta]
```

其中：

- `x` 和 `y` 是连续坐标，不要求是整数像素。
- `x` 和 `y` 的空间范围由数据层输出矩阵的 shape 决定。
- `theta` 是矩形站址的朝向角。
- `theta` 的默认范围是 `[-pi, pi]`。

优化变量本身是无界变量：

```python
raw_pose = [raw_x, raw_y, raw_theta]
```

建模层使用 sigmoid reparameterization 将无界变量压到合法范围：

```python
u = sigmoid(raw_pose)
x = xmin + (xmax - xmin) * u_x
y = ymin + (ymax - ymin) * u_y
theta = -pi + 2 * pi * u_theta
```

`x/y` 的合法范围由矩阵大小和矩形安全边距决定：

```python
xmin = safe_margin
xmax = W - 1 - safe_margin
ymin = safe_margin
ymax = H - 1 - safe_margin
```

矩形安全边距用于保证站址矩形旋转后仍在区域内，默认按矩形对角线半长计算：

```python
safe_margin = 0.5 * sqrt(rect_w_m**2 + rect_h_m**2)
```

后续所有可微采样、约束计算和目标函数计算都基于解码后的有界 pose。

## 掩膜函数

建模模块需要单独设置一个掩膜函数文件，用来计算站址矩形 footprint 的 mask。这个文件只负责根据 pose 和矩形尺寸生成掩膜，不负责具体 DEM loss、道路 loss 或需求点 loss。

建议文件：

```text
modeling/
  masks.py
```

掩膜函数输入：

```python
pose = [x, y, theta]
rect_w_m: float
rect_h_m: float
matrix_shape: tuple[int, int]
```

其中 `x` 和 `y` 是连续 1 m 坐标，`theta` 是矩形朝向角。

掩膜函数需要支持两种输出：

1. soft mask
2. hard mask

soft 和 hard 必须是两个独立函数，只是放在同一个 `masks.py` 文件中。不要写成一个函数靠参数切换模式。

建议函数：

```python
compute_soft_footprint(...)
compute_hard_footprint_indices(...)
```

二者职责不同：

- `compute_soft_footprint` 服务 PyTorch 可微训练，返回采样 grid 和 soft weights。
- `compute_hard_footprint_indices` 服务最终评估，返回原始矩阵中的整数像素坐标列表。

### soft mask

soft mask 使用 PyTorch 计算，可微，用于训练 loss。

soft footprint 函数按批量并行设计。输入：

```python
pose_batch.shape == [B, 3]
```

其中 `B` 是候选站址数量。

soft footprint 函数返回：

```python
{
    "grid": torch.Tensor,       # shape: [B, Hwin, Wwin, 2]
    "weights": torch.Tensor,    # shape: [B, Hwin, Wwin]
}
```

各维度含义：

- `B`：候选站址数量。
- `Hwin`：每个候选站址局部采样窗口的高度。
- `Wwin`：每个候选站址局部采样窗口的宽度。
- `grid[..., 2]` 的最后一维表示采样坐标 `(x, y)`。

`grid` 用于 `torch.nn.functional.grid_sample`，坐标应归一化到 `[-1, 1]`。例如：

```python
patch = grid_sample(matrix.expand(B, -1, -1, -1), grid)
```

其中：

```python
matrix.shape == [1, 1, H, W]
patch.shape == [B, 1, Hwin, Wwin]
```

`weights` 是 soft rectangle 权重：

- `weights[b, i, j]` 表示第 `b` 个候选站址的局部窗口中，第 `(i, j)` 个采样点属于矩形 footprint 的程度。
- 矩形内部权重接近 `1`。
- 矩形外部权重接近 `0`。
- 边界附近连续过渡。

计算方式：

1. 以 `(x, y)` 为中心建立局部窗口。
2. 对窗口内坐标计算相对偏移 `dx, dy`。
3. 根据 `theta` 将坐标旋转到矩形局部坐标：

```python
x_rot = cos(theta) * dx + sin(theta) * dy
y_rot = -sin(theta) * dx + cos(theta) * dy
```

4. 用 sigmoid 生成软矩形权重：

```python
weight_x = sigmoid(sharpness * (rect_w_m / 2 - abs(x_rot)))
weight_y = sigmoid(sharpness * (rect_h_m / 2 - abs(y_rot)))
soft_mask = weight_x * weight_y
```

soft mask 的特点：

- 矩形内部权重接近 1。
- 矩形外部权重接近 0。
- 边界附近连续过渡，因此对 `x, y, theta` 可微。
- DEM loss 和 soft obstacle loss 都使用这个 mask。

### hard mask

hard mask 使用 NumPy 计算，不用于反向传播，只用于最终评估。

计算方式：

```python
hard_mask = (abs(x_rot) <= rect_w_m / 2) & (abs(y_rot) <= rect_h_m / 2)
```

hard mask 的用途：

- 计算 hard obstacle count。
- 计算 DEM hard range。
- 生成最终报告和可行性判断。

## DEM loss

DEM loss 用来衡量站址矩形区域内的地形平整程度。足迹内相邻 1 m 格子的最大坡度由 `modeling/slope.py` 单独报告，单位为度，不进入三个目标，也不改变可行性。

`modeling/footprint_terrain.py` 的 `footprint_terrain(dem, landuse, pose, rect_w_m, rect_h_m)` 也是报告：用 hard mask 取出足迹格子，返回格子数、各 landuse 类别占比（键为 `other`、`field`、`building`、`road`、`mountain`、`water`，对应类别 0 到 5，和为 1）、高程最小值、最大值和落差（米），以及同上口径的最大坡度。它只给助手的方案分析用，不进入目标，也不改变可行性。

数据层已经输出 1 m 对齐的 DEM 矩阵，因此 DEM loss 直接在 1 m DEM 矩阵上计算，不再做 10 m 到 1 m 的坐标转换。

DEM loss 分为训练用 soft loss 和评估用 hard loss。DEM loss 函数必须按批量并行设计，而不是只处理单个站址。

DEM soft loss 和 DEM hard loss 必须是两个独立函数，不要写成一个函数靠参数切换模式。

建议函数：

```python
compute_dem_soft_loss(...)
compute_dem_hard_loss(...)
```

二者职责不同：

- `compute_dem_soft_loss` 使用 PyTorch，根据 soft footprint 的 `grid` 和 `weights` 计算可微的 soft 方差。对浮点 DEM 归约最小值与最大值，检查两者均有限；NaN 会传播到极值。每次调用仍检查当前输入，包括与 NumPy 共享存储的 DEM。
- `compute_dem_hard_loss` 使用 hard footprint 的整数像素坐标列表，从原始 DEM 矩阵中取值，计算 hard 方差和 hard 极差。

输入 pose 是一批候选站址：

```python
pose_batch.shape == [B, 3]
```

DEM soft loss 和 DEM hard loss 分别返回自己的结果，不合并到同一个返回字典里。

`compute_dem_soft_loss(...)` 返回：

```python
dem_soft_loss: torch.Tensor  # shape: [B]
```

`compute_dem_hard_loss(...)` 返回：

```python
{
    "dem_hard_var": torch.Tensor,    # shape: [B]
    "dem_hard_range": torch.Tensor,  # shape: [B]
}
```

hard loss 返回字典，是因为 `dem_hard_var` 和 `dem_hard_range` 都属于同一个 hard 评估函数的输出，但语义不同。soft loss 是训练项，单独返回一个 `[B]` 张量。

### DEM soft loss

DEM soft loss 使用 PyTorch 计算，可微，用于训练。

输入：

```python
dem: torch.Tensor          # shape: [1, 1, H, W]
pose_batch: torch.Tensor   # shape: [B, 3], [x, y, theta]
rect_w_m: float
rect_h_m: float
soft_mask: torch.Tensor
```

计算方式：

1. 根据 pose 和局部窗口，从 DEM 矩阵中用双线性采样得到站址附近的 DEM patch。
2. 使用 `masks.py` 生成的 soft rectangle mask 作为权重。
3. 计算 soft mask 内 DEM 值的加权平均。
4. 计算 soft mask 内 DEM 值的加权方差。

公式：

```python
z_mean = sum(soft_mask * z) / sum(soft_mask)
dem_soft_loss = sum(soft_mask * (z - z_mean) ** 2) / sum(soft_mask)
```

其中：

- `z` 是 DEM patch 中采样得到的高程值。
- `soft_mask` 是矩形 footprint 的可微软掩膜。
- `dem_soft_loss` 越小，说明矩形区域内地形越平整。

这个 loss 对 `x, y, theta` 可微，因为：

- DEM patch 通过 PyTorch 双线性采样得到。
- soft mask 对 `x, y, theta` 连续可微。
- 加权方差本身可微。

### DEM hard loss

DEM hard loss 不参与反向传播，只用于最终评估和报告。实现上可以用 hard mask 取出矩形内 DEM 值，再计算 hard 方差和 hard 极差。

输入：

```python
dem: np.ndarray
pose_batch: torch.Tensor | np.ndarray
hard_mask: np.ndarray
```

必须计算两个 hard 指标：

```python
dem_hard_range = max(z_inside_hard_mask) - min(z_inside_hard_mask)
dem_hard_var = var(z_inside_hard_mask)
```

其中 `z_inside_hard_mask` 是 hard rectangle 内的 DEM 值。

用途：

- `dem_hard_range` 用来报告真实高差。
- `dem_hard_var` 用来和训练时的 soft variance 对照。
- hard loss 不用于训练，只用于后验评价。

批量情况下：

```python
dem_hard_var.shape == [B]
dem_hard_range.shape == [B]
```

## 不可建设区域 loss

不可建设区域 loss 用来衡量站址矩形是否覆盖不可建设区域。

不可建设区域来自数据层输出的 `landuse` 和默认 `obstacle_mask`。优化开始前合成两张与 DEM、道路 Voronoi 对齐的 1 m 掩膜，不新增第四个帕累托目标。地形平整度、道路距离、需求点距离的顺序不变。可选的 `max_elevation_m` 只并进建筑占地硬掩膜：足迹内任一格 DEM 严格大于该值，或该格高程不是有限数，则站址不可行；等于阈值仍然可行。未给出或为 `null` 时不增加这道限制。它不写入场景 DEM，也不进入进站通行掩膜、Haul Field 或道路距离缓存。场景 DEM 元数据没有垂直基准，高程单位是米。

土地约束硬掩膜只包含本次按土地类别、手绘禁区和可行域禁止建设的格子，取值为 `0` 或 `1`。建筑足迹硬评价在此之上再并入道路退距：遥感土地利用类别 `3` 与 OSM 道路中心线栅格取并集，用 1 m 栅格距离变换向外扩展 `road_setback_m`（默认 5 m，可配置，必须是有限非负数）。距离小于等于该值的格子禁止建筑 footprint 覆盖。`road_setback_m` 为 0 时没有额外缓冲，道路格子本身仍然禁止建设。这是格子中心距离变换的近似退距，不是连续几何净距，也不估计道路宽度。缓冲在准备一次优化或评价时计算一次，不在每个个体或每次 hard 计数时重算。足迹碰到合并后硬格子或越出图幅则不可行，图内禁止格数仍是 `obstacle_hard_count`，图外违例另计入 `outside_count`。道路退距只进入这份建筑专用硬掩膜，不写回 `problem.obstacle_mask`，因此不改变 Gate、进站可通行格或运输距离场。建筑搜索另外使用包含退距的软掩膜。车辆仍可按原有规则经过退距格。水体退距用同一套距离变换：融合后的土地利用类别 `5` 向外扩展 `water_setback_m`（默认 5 m，可配置，必须是有限非负数）。`0` 只禁止建筑压到水体格子本身。遥感水体和官方水体都已经是类别 5，因此退距对两种来源一起生效。这层缓冲只并入建筑专用硬掩膜，不写入 `problem.obstacle_mask`，也不进入 HaulField。水体格子本身仍是土地硬障碍，新建进站道路不能穿越；距水体 5 m 以内的非水体格子可以按原有通行规则走车。它不是新的优化目标，也不改变 Pareto 支配。软代价掩膜的格子取值在 `0` 到 `1`：禁止类、手绘禁区和可行域以外的格子为 `1`，可建设为 `0`，允许建设但计成本的类别取配置里的代价系数。`obstacle_soft` 仍用下面的重叠公式，采样建筑专用软代价掩膜：土地软代价与道路、水体、高速及匝道退距按最大值合并，退距格为 1。土地软代价和运输通行掩膜保持独立，最终可行性仍由硬评价判断。

默认策略下，农田、建筑、遥感道路、水体都是硬禁止。决策界面默认不按类别禁止山体和农田，能不能建设看坡度和进站条件。侧栏可以把它们改成一律不可建设。建筑、遥感道路、水体保持硬禁止。遥感道路类别 3 只禁止建站：它留在土地约束硬掩膜和建筑硬掩膜里，不进入进站通行掩膜，新建进站道路可以穿过这些格子。农田也可以改成允许建设并计入成本，默认代价系数是 `0.5`。手绘禁区只禁止建站：它并入土地约束硬掩膜和建筑专用硬掩膜，并把软代价掩膜的对应格子设为 `1`，但不进入进站通行掩膜 `problem.obstacle_mask`，新建进站道路可以穿过禁区。只改禁区因此不改变 HaulField，也不进入它的内存或磁盘缓存键。可行域是另一组局部米坐标多边形：没有可行域时，整个选址范围都可搜索；有一个或多个时，这些圈取并集，圈外格子并入土地约束硬掩膜、进站通行掩膜和软代价 `1`，站址落在任一圈内即可。禁区仍然盖住圈内。道路退距和水体退距始终追加到建筑专用硬掩膜，不受山体或农田策略关闭，两者互不影响。正北研究域以外的格子（格子中心落在 `study_domain.ring` 外，定义见 `markdown/DATA_MODULE_SUMMARY.md`「正北研究域」）同样只并入建筑专用硬掩膜和建筑软代价 `1`，不写入 `problem.obstacle_mask`，因此不改变进站可通行格和 HaulField。没有研究域的场景不加这层。一次优化不改写场景里的 `landuse`、原始 `obstacle_mask` 或道路产物。

不可建设区域 loss 分为训练用 soft loss 和评估用 hard loss。两个 loss 必须是两个独立函数，不要写成一个函数靠参数切换模式。

`SiteProblemContext.initialization_feasible_zones` 和 `initialization_exclusion_zones` 保存任务装配传入的原始局部米坐标多边形，仅用于初始化及前期引导的中心点边界检查，补充栅格 `all_touched` 的边缘口径；不改变本节已有硬掩膜、足迹和路径评价。采样流程见 `markdown/GUIDED_SEARCH.md`。

建议函数：

```python
compute_obstacle_soft_loss(...)
compute_obstacle_hard_loss(...)
```

二者职责不同：

- `compute_obstacle_soft_loss` 使用 PyTorch，根据 soft footprint 的 `grid` 和 `weights` 计算可微的 soft overlap。
- `compute_obstacle_hard_loss` 使用 hard footprint 的整数像素坐标列表，从原始 obstacle mask 中取值，统计 hard obstacle count 和 hard obstacle ratio。

不可建设区域 loss 函数必须按批量并行设计。输入 pose 是一批候选站址：

```python
pose_batch.shape == [B, 3]
```

不可建设区域 soft loss 和 hard loss 分别返回自己的结果，不合并到同一个返回字典里。

`compute_obstacle_soft_loss(...)` 返回：

```python
obstacle_soft_loss: torch.Tensor  # shape: [B]
```

`compute_obstacle_hard_loss(...)` 返回：

```python
{
    "obstacle_hard_count": torch.Tensor,   # shape: [B]
    "obstacle_hard_ratio": torch.Tensor,   # shape: [B]
}
```

hard loss 返回字典，是因为 `obstacle_hard_count` 和 `obstacle_hard_ratio` 都属于同一个 hard 评估函数的输出，但语义不同。soft loss 是训练项，单独返回一个 `[B]` 张量。

### obstacle soft loss

obstacle soft loss 使用 PyTorch 计算，可微，用于训练。

输入：

```python
obstacle_mask: torch.Tensor   # shape: [1, 1, H, W]
pose_batch: torch.Tensor      # shape: [B, 3], [x, y, theta]
rect_w_m: float
rect_h_m: float
soft_mask: torch.Tensor       # shape: [B, Hwin, Wwin]
grid: torch.Tensor            # shape: [B, Hwin, Wwin, 2]
```

计算方式：

1. 根据 soft footprint 的 `grid`，从软代价掩膜中用双线性采样得到站址附近的 obstacle patch。
2. 使用 `masks.py` 生成的 soft rectangle mask 作为权重。
3. 计算 soft mask 内不可建设区域的加权覆盖量。

公式：

```python
obstacle_soft_loss = sum(soft_mask * obstacle_values) / sum(soft_mask)
```

其中：

- `obstacle_values` 是 obstacle patch 中采样得到的不可建设区域值。
- `soft_mask` 是矩形 footprint 的可微软掩膜。
- `obstacle_soft_loss` 越小，说明矩形区域覆盖不可建设区域越少。

这个 loss 对 `x, y, theta` 可微，因为：

- obstacle patch 通过 PyTorch 双线性采样得到。
- soft mask 对 `x, y, theta` 连续可微。
- 加权覆盖量本身可微。

### obstacle hard loss

obstacle hard loss 不参与反向传播，只用于最终评估、报告和可行性判断。

输入：

```python
obstacle_mask: np.ndarray
pose_batch: torch.Tensor | np.ndarray
hard_indices: list[np.ndarray]
```

其中 `hard_indices` 来自：

```python
compute_hard_footprint_indices(...)
```

`hard_indices[b]` 是第 `b` 个候选站址矩形覆盖到的整数像素坐标列表：

```python
hard_indices[b].shape == [N_b, 2]  # each row: [row, col]
```

必须计算两个 hard 指标：

```python
obstacle_hard_count = count(obstacle_values_inside_hard_indices > 0)
obstacle_hard_ratio = mean(obstacle_values_inside_hard_indices > 0)
```

其中 `obstacle_values_inside_hard_indices` 是 hard rectangle 覆盖到的硬掩膜值。软代价掩膜不参与可行性判断。

用途：

- `obstacle_hard_count` 用来判断候选站址是否碰到不可建设区域。
- `obstacle_hard_ratio` 用来报告不可建设区域覆盖比例。
- hard loss 不用于训练，只用于后验评价。

批量情况下：

```python
obstacle_hard_count.shape == [B]
obstacle_hard_ratio.shape == [B]
```

可行性判断：

```python
is_feasible = obstacle_hard_count + outside_count == 0
```

`outside_count` 是旋转矩形盖到、但行列超出栅格的 1 m 格子数。四个角点只要有一个越出图幅 `[0, width] × [0, height]`，即使没有格子中心落在图外，也至少计 1。角点比较使用 `2 × float32 epsilon × max(width, height, rect_w_m, rect_h_m)` 米的数值容差，兼容前端贴边坐标转成 float32 后的位置和角度舍入，不把这项容差当成建设退距。`obstacle_hard_count` 仍只数图内禁止格。整栋建筑都落在图外时，足迹函数直接报错，不把它当成零违例。搜索解码会把矩形中心留在安全边距内，所以搜索过程中这项通常是 0；拖动或单点重算的已解码坐标仍走同一条硬约束。

`masks.compute_tensor_hard_footprint` 返回 `TensorHardFootprint`（批量行列、图内覆盖布尔掩膜、图外格数），只计算几何；`obstacle_model.compute_obstacle_tensor_violation` 负责禁止格计数。

`ObstacleCountConstraint.violation` 为演化阶段提供张量化的违例计数，使用 `modeling/masks.py` 的批量硬足迹几何，采用 float64 判断格子中心与角点，计数结果与下述完整硬报告相同，不额外计算 DEM hard 指标。

`ObstacleCountConstraint.metrics` 同时返回 `constraint_violation`，它等于上面的和。算法只读取这个违例。以后增加坡度等硬约束时，继承 `SiteConstraint`，不改搜索父类。演化用的 `violation` 与完整报告的 `metrics` 必须同步维护并验证数值一致。

## 道路 Voronoi 距离 loss

道路建模读取场景的 `road_segments_local.npy` 和 `road_voronoi_1m.npy`，不限定道路供应来源。外部中心线导入后沿用同一套道路距离、道路建筑退距、RoadNetwork 和 HaulField 计算；土地类别 3 仍是独立的遥感道路区域。导入与道路版本切换口径见 `markdown/DATA_MODULE_SUMMARY.md`「外部道路 Shapefile 试验替换」。

进站路径只走进站通行掩膜 `problem.obstacle_mask` 上值为 0 的格子。这张图是土地约束硬掩膜去掉手绘禁区和遥感道路类别 3，可行域以外仍不可走。类别 3 仍禁止建筑足迹。固定八连通，斜步不能穿过障碍角。路径选择使用多源 Dijkstra；每一步的代价为 `水平距离 + access_elevation_weight × 相邻格高程差绝对值`。`access_elevation_weight` 在 `config/default_config.json` 的 `guided_search` 配置中显式设置，只影响选路。选中路径后的 `offroad_haul_m`（水平长度）、`haul_rise_m`（沿途高程变化绝对值之和）和最大局部坡度分别计算、分别报告，不合并为单一目标。权重为 `0` 时只按水平长度选路；提高权重会让搜索更偏好累计高差较小的路线。道路接入点通过投影到实际道路折线段获得连续坐标，不依赖固定间隔插入的道路节点。DEM 按格子高程取值，报告的最大坡度是路径相邻采样点间的局部坡度。

道路 Voronoi 距离 loss 用来衡量候选站址中心点到最近道路的距离。它不使用站址矩形 footprint，而是只基于 pose 的中心坐标 `[x, y]` 计算。`modeling/logistics_cost.py` 计算从指定原点沿道路到站址的路径。`RoadHaulCost` 用直线计算离开道路的长度。`TerrainHaulCost` 保留为单点对照和兼容入口；优化结果、方案报告和地图黄线的权威来源统一为 `HaulField`。这些量分开返回进站长度和进站累计高差，不把高差乘进长度，也不使用单价。没有通路时直接报错。道路线段没有路宽，不读路宽或遥感。方案报告的进站坡度沿 `HaulField` 记录的同一条格子路径计算，不再独立寻路。当前界面和助手的单方案报告把完整山体/农田策略、农田代价与可行域交给 `experiments/constraint_mask.py`，所得通行掩膜必须与同表单搜索的 `problem.obstacle_mask` 逐格相同；请求里的禁区不参与报告寻路。完全不带这些约束字段的旧 `site-report` 客户端继续读取场景静态 `obstacle_mask_1m.npy`；只传一部分字段直接返回 422；内部显式 `obstacle_mask` 调用保持可用，且不得与动态约束同时传入。`modeling/access_path.py` 只留作直线对照测试。坡度警告不改变可行性。决策界面的引导式多目标搜索默认比较脚印平整度、进站长度和进站累计高差，有进货原点时加上沿路长度。需求点距离仍由 `DemandDistance` 计算并写入方案表，默认不参加比较。到道路的直线距离 `road_distance` 仍由 `RoadDistance` 计算并写入方案表，不参加这次支配比较。CMA-ES 仍使用 `dem_soft`、`road_distance`、`demand_distance`。

`modeling/haul_field.py` 在一次优化开始时扩展当前硬掩膜，得到每个格子中心对应的加权最优路径及其长度、高差。固定八连通；正交一步是两格中心距离 1 m，斜向一步是 √2 m，斜步要求两个侧邻都可走且目标格不在道路上，避免从障碍角切过。指定进货原点时同时记录沿路长度。道路网络在建场时只构图一次，并从进货原点只做一次单源最短路预计算；每个 Gate 从这份结果查询沿路长度。只有与原点道路分量连通的 Gate 才能作为多源扩展的种子，不连通的 Gate 不写入零距离，也不标记为 reachable。若所有 Gate 都不可达，直接报告 Gate 总数、可达数和不可达数；若只有部分不可达，则继续建场，无法从可达 Gate 走到的候选由既有 blocked/infeasible 机制处理。道路接触点投影到其连续道路段上。`modeling/construction_cost.py` 的单点对照仍只走四连通，不使用这条进站八连通规则。

距离场同时保存每格 `int8` 前驱方向、`int32` Gate 归属、Gate 格子、道路接触点、接触路段和 Gate 初始化指标。`query_route()` 按 `query_exact()` 的同一 `floor(x/y)` 映射回溯这些数据；站址离格子中心不超过 `0.05 m` 时沿用现有规则，不增加最后一小段，超过时同时把该段计入长度、高差和折线。走不通的格子只标记为不可行，不把哨兵距离写成可行目标。`modeling/haul_model.py` 把格子中心值做双线性插值供前期梯度引导；细粒度比较、方案表、单方案报告和地图黄色折线都以精确查表及其前驱链为准。Voronoi 直线距离不拿来代替进站长度或进站累计高差。

多源 Dijkstra 按 Gate 到道路接触点的初始长度和加权高差，以及后续栅格边的长度和加权高差选路；原点到道路的公共离路间隙只计入报告长度，不参与优先队列排序。累计高差仍按所选路径逐段记录，不是独立最小爬升目标。改变 `access_elevation_weight` 会改变所选路径，必须与距离场缓存键一同变化。

`modeling/tensor_evaluator.py` 为演化阶段准备设备常驻的建筑掩膜与 HaulField 数组，并按传入的 `evaluation_batch_size` 分批计算。引导搜索每次运行规划这个批次，上限和记录见 `markdown/GUIDED_SEARCH.md`。soft 目标复用 `SiteModel` 的目标对象，只评价当前参与 Pareto 比较的目标；约束调用 `ObstacleCountConstraint.violation`。非道路格的进站目标按 floor 索引、可达标记和 5 cm 末段规则批量查表；同格站址与格子中心的高程都按现有格子 DEM 取值，因此末段高差为零。道路格候选仍调用原 `query_exact` 计算连续接触点与道路最短路，保留精确口径。最终完整方案报告仍经 `pose_records`，不会把插值引导值或不可达哨兵值当作精确目标。

`experiments/haul_field_cache.py` 把优化阶段生成的 `HaulField` 数值数组以 `.npy` 和 JSON 清单写入场景目录下的共享缓存，使 Worker 与 API 可以跨进程复用；不使用 pickle。缓存键包含场景绝对路径、DEM/道路/掩膜源文件的 `mtime_ns` 与大小、三个实际输入数组的内容摘要、完整硬约束相关字段、可达道路分量、连通方式、高程惩罚系数和缓存格式版本。接点自身是否合法保存在 `gate_valid`，由新建连接是否穿过永农或高速/匝道地表阻断格决定；原点能否到达合法接点另存 `gate_reachable`，后者必须是前者的子集。改变原点只重算网络可达性，不能重新启用自身非法的接点。共享缓存保存合法性，并按当前输入重建连接阻断掩膜。同一可达 Gate 集复用前驱、Gate 归属和累计高差；距离场另存 `int32` 的 Dijkstra 出堆顺序，换原点时更新道路最短路和 Gate 指标，再按该顺序逐边重放长度加法，保持四连通及八连通的浮点运算次序。原点离路间隙计入 `offroad_haul_m`，不参与 Gate 之间的选路比较；所有 Gate 的这段间隙相同，因此改变间隙不改变所选路径。道路只有一个分量时，无原点与有原点可复用；多个分量时，无原点和各个分量分别缓存。不能用旧 FIFO 层次重放替代当前 Dijkstra，也不能恢复旧选路规则。

缓存清单记录参考原点和连通方式。加载时按保存的出堆顺序遍历，使用每格一个布尔访问标记，核对顺序恰好覆盖全部可达格、根格坐标和归属正确、非根格前驱已经出现且属于同一 Gate，再绑定当前原点。约束、人工土地修正、道路分量、路径配置、源数组或场景重建变化都会产生新键；损坏或不兼容的条目回退到正常构建。缓存按最近使用保留至多 4 份，通常总量控制在 1 GiB；当前正在使用的条目受保护，单条超过 1 GiB 时仍保留，因此该值不是硬磁盘配额。写入采用同目录临时目录后原子发布。并发发布遇到 EEXIST 或 ENOTEMPTY 时，完整校验另一写者的清单、数组和路由重建数据，只有兼容条目才能接受；其他 I/O 错误继续报告。不写实验目录，也不改历史 CSV。

`experiments/site_report.py` 仍在 API 进程内保留容量为 1 的 `HaulField` LRU；内存未命中时先读取上述共享缓存，只有共享缓存也未命中才调用 `build_haul_field()`。显式传入内存掩膜的内部调用继续绕过持久缓存。报告日志分别记录总耗时、内存/磁盘/构建状态、距离场阶段、足迹坡度和 `query_route()` 耗时。

### 大场景的后续瓶颈

道路 Voronoi 的分块 GPU 构建见 `markdown/DATA_MODULE_SUMMARY.md`。以下容量按数组 dtype 估算。9,874 × 9,874 栅格的选址全流程耗时、接入口投影和缓存校验的对照结果见 `markdown/EXPERIMENT_LOG.md`。

1. **道路接入口的精确投影。** 建场时，`modeling/haul_projection.py` 为可接入路段建立一次包围盒索引。在 1 m 栅格上，接入口与包含道路采样点的格子四邻接，因此以接入口中心向各方向外扩 2 m 查询候选。候选的接触坐标和距离按原 float64 线段投影与平方根计算，等距取最小原始路段编号。只有最近距离严格小于扣除浮点误差余量后的查询半宽时才取该结果，其余点分批全量投影。路段退化为点时取起点。单站址的道路格查询继续直接计算投影。
2. **Dijkstra 的 CPU 时间和完整图幅数组。** 多源 Dijkstra 用四叉最小堆，堆内同时存放选路代价和格子编号。按累计代价、全图行优先编号先后出堆，等代价保留原先的前驱。格子数在 int32 范围内时，堆节点与堆位置各预留 4 字节/格，堆优先级预留 8 字节/格。计入三张 float64 代价/指标图、道路/可达/前驱、Gate 归属和 int32 出堆顺序后，合计约 51 字节/格，有原点时约 59 字节/格。8100 万格约 4.13/4.78 GB。DEM、可走掩膜、几何对象和加载/校验的临时量另计。
3. **设备距离场重复与峰值。** `TensorHaulLookup` 的两个/三个 float64 指标约 1.30/1.94 GB，构造时各输入张量与 `torch.stack` 输出会短暂共存；梯度引导另存对应 float32 场，约 0.65/0.97 GB。DEM/硬软掩膜每个 float32 全图约 324 MB，int64 Voronoi 另约 648 MB。优先复用设备数据、避免 stack 临时副本和重复掩膜，再考虑按需瓦片；只降低 `evaluation_batch_size` 不能减少这些常驻场。
4. **缓存、加载和校验。** 不含 DEM/可建设图的距离场全图输出约 27 字节/格（有原点再加 8），9000×9000 约 2.19/2.84 GB，且 Gate 数组另计。共享缓存全量 `np.load`。出堆次序校验使用一个全图布尔数组。单个大场景会超过通常的 1 GiB 缓存预算；应明确可配置容量，并评估 mmap、分块哈希/校验和多进程共享，仍须保留损坏检测与输入寻址。
5. **种群与场景是两种规模。** NSGA-II 的支配矩阵仍为 `O(popsize²)`，与场景像素数无关；足迹评价已经分批。扩大种群时继续关注这两项，不应通过降低场景分辨率、截断道路或减少代数来冒充等价加速。
6. **首次站址重算的退距。** 道路、水体和进站道路的永久基本农田缓冲共用 1 m 格子中心的欧氏距离判定。大图在半径不超过 32 m 时按行扩展离散圆覆盖的区间，直接生成布尔掩膜。更长的退距使用带足够邻域的瓦片距离变换。半径边界包含等距格，图外没有额外的源格。需要连续距离值的调用仍使用完整距离变换。

首次移动站址时，在同一份场景快照上栅格化一次可行域和永久基本农田，分别得到进站通行和建筑占地约束。准备建筑评价张量和取得进站距离场可以同时进行。施工详情与站址重算共用已经验证的进站距离场。任一入口先取得距离场，另一入口可按同一场景文件快照、通行约束、进货原点和高差权重复用。场景发布或通行规则改变后按新输入计算。

OSM 道路线段按原始顶点精度和原有的 0.25 m 采样规则分批栅格化。缓存保留完整距离场，后续站址和施工路径可继续共用。

软评价在 DEM 和建筑代价浮点栅格上对全图最小值、最大值做有限性检查。任意格出现 NaN 或正负无穷都会报错，检查只需保存两个归约结果。

数据层已经输出道路 tool 的标准产物：

```python
road_segments_local: np.ndarray    # shape: [N_seg, 4], each row = [x1, y1, x2, y2]
road_voronoi: np.ndarray           # shape: [H, W], value = nearest seg_id
```

这些输出都已经是左上角原点、x 向右、y 向下、单位为米的局部坐标。建模模块不再做道路经纬度转换，也不再做 EPSG/bbox 坐标变换。

道路距离 loss 按批量并行设计。输入 pose 是一批候选站址：

```python
pose_batch.shape == [B, 3]
```

道路距离只使用：

```python
xy_batch = pose_batch[:, :2]  # shape: [B, 2]
```

`theta` 不参与道路距离计算。

建议函数：

```python
compute_road_distance_loss(...)
```

返回：

```python
road_distance_loss: torch.Tensor  # shape: [B]
```

### 输入

```python
road_segments_local: torch.Tensor   # shape: [N_seg, 4], [x1, y1, x2, y2]
road_voronoi: torch.Tensor          # shape: [H, W], dtype long, nearest seg_id
pose_batch: torch.Tensor            # shape: [B, 3], [x, y, theta]
```

其中：

- `road_voronoi[row, col]` 存该 1 m 像素最近道路线段的 `seg_id`。
- `seg_id in [0, N_seg)`。
- 真实线段几何为 `road_segments_local[seg_id]`。

### 计算方式

对每个候选点 `(x, y)`：

1. Voronoi 标签采样在像元中心。将候选点换成以首个中心为原点的连续索引。最外半格沿用最近一行或一列的标签，只有一行或一列时同样适用。

```python
u = clamp(x - 0.5, 0, W - 1)
v = clamp(y - 0.5, 0, H - 1)
col, row = floor(u), floor(v)
right, bottom = min(col + 1, W - 1), min(row + 1, H - 1)
```

2. 取相邻四个像元中心对应的最近道路线段：

```python
seg00 = road_voronoi[row, col]
seg10 = road_voronoi[row, right]
seg01 = road_voronoi[bottom, col]
seg11 = road_voronoi[bottom, right]
```

3. 对四个 `seg_id` 分别计算候选点到对应道路线段的真实几何距离。几何投影使用原始 `P = [x, y]`，不平移或夹紧候选点。

```python
A = [x1, y1]
B = [x2, y2]
AB = B - A
t = dot(P - A, AB) / dot(AB, AB)
t = clamp(t, 0, 1)
proj = A + t * AB
d = ||P - proj||
```

当最近位置落在线段端点时，点到线段距离会自然退化为点到端点距离，因此道路距离建模不单独维护 endpoint 分支。

4. 按中心索引的小数部分对四个距离做双线性加权。已保存的历史值保持原样，新计算和主动重评使用此公式。

```python
a = u - col
b = v - row

w00 = (1 - a) * (1 - b)
w10 = a * (1 - b)
w01 = (1 - a) * b
w11 = a * b

road_distance_loss = w00 * d00 + w10 * d10 + w01 * d01 + w11 * d11
```

批量情况下：

```python
road_distance_loss.shape == [B]
```

### 可微性说明

道路 Voronoi 距离 loss 是分段可微的：

- `floor(u)`、`floor(v)` 和 `road_voronoi` 查表本身不可微。
- 在同一组相邻像元中心围成的单元内部，四个 `seg_id` 固定。
- 点到线段投影距离和双线性权重都对 `(x, y)` 可微。

因此这个 loss 可以用于训练，但它在跨越 Voronoi label 或栅格边界时会出现分段变化。这一点是道路 Voronoi 方法本身的建模口径，不需要在数据层额外保存距离矩阵。

### hard 评估

道路距离目标本身不设置 hard mask，也不区分 soft/hard 两个函数，因为它是候选中心点到道路几何的距离评价。道路退距只作为建筑足迹硬约束，不改变 `road_distance` 的公式、进站通行规则或目标顺序。

最终报告中可以直接使用：

```python
road_distance_loss: torch.Tensor  # shape: [B]
```

作为道路距离指标。若后续需要完全 NumPy 的后验版本，可以另设 `compute_road_distance_numpy(...)`，但不要和训练用 PyTorch 函数混在一个函数里用参数切换。

## 需求点距离 loss

需求点距离 loss 用来衡量候选站址中心点到需求点集合的加权距离。它不使用站址矩形 footprint，而是只基于 pose 的中心坐标 `[x, y]` 计算。当前需求点由数据模块按数量和 seed 随机生成。以后要换成新能源负荷预测时，只替换这组点和权重，目标名 `demand_distance` 不变。

数据层已经输出需求点 tool 的标准产物：

```python
demand_points: np.ndarray          # shape: [N, 2], each row = [x, y]
demand_weights: np.ndarray | None  # shape: [N] or None
```

需求点坐标已经是左上角原点、x 向右、y 向下、单位为米的局部连续坐标。建模模块不生成需求点，也不做坐标转换。

需求点距离 loss 按批量并行设计。输入 pose 是一批候选站址：

```python
pose_batch.shape == [B, 3]
```

需求点距离只使用：

```python
xy_batch = pose_batch[:, :2]  # shape: [B, 2]
```

`theta` 不参与需求点距离计算。

建议函数：

```python
compute_demand_distance_loss(...)
```

返回：

```python
demand_distance_loss: torch.Tensor  # shape: [B]
```

### 输入

```python
demand_points: torch.Tensor          # shape: [N, 2]
demand_weights: torch.Tensor | None  # shape: [N] or None
pose_batch: torch.Tensor             # shape: [B, 3], [x, y, theta]
```

其中：

- `demand_points[n]` 是第 `n` 个需求点的局部连续坐标 `[x_n, y_n]`。
- 如果 `demand_weights is None`，则默认所有需求点权重相同。
- 如果提供 `demand_weights`，则必须是一维张量，长度为需求点数量 `N`。

### 计算方式

对每个候选点 `P_b = [x_b, y_b]` 和每个需求点 `D_n = [x_n, y_n]`，计算欧氏距离：

```python
d_bn = sqrt((x_b - x_n) ** 2 + (y_b - y_n) ** 2)
```

如果没有显式权重，使用普通平均距离：

```python
demand_distance_loss[b] = mean_n(d_bn)
```

如果有显式权重，使用加权平均距离：

```python
w = demand_weights / sum(demand_weights)
demand_distance_loss[b] = sum_n(w_n * d_bn)
```

批量向量化形式：

```python
diff = xy_batch[:, None, :] - demand_points[None, :, :]  # shape: [B, N, 2]
dist = sqrt(sum(diff ** 2, dim=-1) + eps)                # shape: [B, N]

if demand_weights is None:
    demand_distance_loss = mean(dist, dim=1)              # shape: [B]
else:
    w = demand_weights / sum(demand_weights)              # shape: [N]
    demand_distance_loss = sum(dist * w[None, :], dim=1)  # shape: [B]
```

### 可微性说明

需求点距离 loss 对 `(x, y)` 可微：

- 候选点坐标来自 sigmoid reparameterization 后的连续 pose。
- 欧氏距离对 `(x, y)` 可微。
- 平均或加权平均本身可微。

实现时距离公式应加入很小的 `eps`，避免候选点和需求点完全重合时 `sqrt(0)` 的梯度问题：

```python
dist = sqrt(sum(diff ** 2, dim=-1) + eps)
```

### hard 评估

需求点距离目前不单独设置 hard mask，也不区分 soft/hard 两个函数。原因是需求点距离不是矩形区域覆盖评价，而是候选中心点到需求点集合的距离评价。

最终报告中可以直接使用：

```python
demand_distance_loss: torch.Tensor  # shape: [B]
```

作为需求点距离指标。若后续需要完全 NumPy 的后验版本，可以另设 `compute_demand_distance_numpy(...)`，但不要和训练用 PyTorch 函数混在一个函数里用参数切换。

## 道路接入与运输分离

正式场景必须向 `SiteProblemContext` 和 `build_haul_field` 传入逐段道路类别。进站口、接点和道路距离目标只使用普通路；匝道和高速地表中心线格阻断新建进站路，隧道不阻断地表。沿路运输网络保留全部道路，进货原点允许由用户有意投影到高速；接点使用完整网络边号，避免落到相邻不可接入道路。道路格直接接入和 Gate 到道路短连接使用同一阻断校验，查询和路线回溯保持一致。隧道不增加地表阻断。仅合成测试允许省略类别并视为全部普通路。

从进站口格心或道路格内站址到普通道路投影点的直线，逐个检查经过的 1 m 格子。即使只穿入几厘米也要检查。沿格线行进和端点归属均按 `floor` 映射。线段中途恰好对角穿过网格顶点时，沿用八连通路径的禁止切角规则，两个侧邻也要可走。图外部分沿用现有边界处理。建场和站址直连统一用双精度选择最近路段。接点贴近格线或跨行跨列时未能排除切角的，按输入坐标精确复核所选路段的投影和穿格顺序，避免调换同一路段的两个端点就改变通行判断。舍入误差不能引入额外退距。到达投影点所在格之前，每格必须满足本次进站通行掩膜，不能因叠有道路中心线而跳过。只有投影点所在格沿用已有道路的接入规则，允许与普通地类禁行格重叠。显式阻断掩膜（包括永久基本农田进站缓冲、匝道与高速地表线格）检查整段及两端，接点格也不能豁免。保留现有最近普通路投影，剔除不合法的入口后从其他有效入口选路。没有可达入口的站址仍按不可达处理。旧版距离场不得用于新计算，历史方案不会自动改写。

建筑硬掩膜增加匝道与高速地表段（kind 1、2）中心线距离 `<= modeling.highway_setback_m` 的缓冲，不修改进站路掩膜。计算时扩展网格边界后再裁回，场景外近邻高速也会产生正确的边界退距；远离网格的道路子集允许生成空掩膜。数值只在默认 JSON 中配置。该研究近似从中心线起量，低估从公路用地外缘起量的退距，不作为法规合规证明。普通道路退距沿用土地类别 3 与普通道路中心线的并集。道路类别、产品版本及高速退距参与相关缓存失效。

批量进站查询只把专用的不可达异常转为 blocked；输入非有限值、无效模型状态及一般 ValueError 明确上抛。图外有限坐标按不可达处理。不能把程序错误伪装成没有路径。

三个建筑退距参数沿调用方配置显式传递到上下文；分区搜索与主搜索使用同一 modeling 配置。单点、批量和可建图请求可显式提供高速及匝道退距，它参与评价与缓存身份。可建图底图缓存也按该值区分，不能固定使用默认配置。

道路、水体、高速退距和永农进站缓冲的进程缓存除文件身份、网格和实际退距或进站宽度外，还使用本次已读取输入数组的 SHA-256。同尺寸文件快速改写或保留原 mtime 时，内容变化也必须使缓存失效；摘要直接读取已有数组，不重复读文件、不保留额外整图副本。

## 选线建模规格

规格已确认，按 `markdown/DECISION_REQUIREMENTS.md` 的实施阶段落地。选线与站址使用独立模型，不修改站址的目标顺序或土地策略。

输入使用同一个 1 m UTM 局部网格，x 向右、y 向下；DEM、landuse、独立永农掩膜同 shape，地类含义不变。普通农田（非永农）、山体自然和其他区域允许落塔；建筑、水体、道路控制范围及永农禁止新增塔基覆盖。永农允许导线跨越，不附加跨越目标。

道路控制范围复用现有普通路及高速/匝道地表段的退距规则，隧道中心线不增加地表道路。退距可配置，同一范围用于塔基避让和跨越计算；与建筑、水体取并集后只计一次，不把控制范围解释成实测路宽。塔基半径不再扩大跨越区域。

新增塔基须满足水体最小退距 `water_setback_m`，单位为米，默认值来自 `config/default_config.json` 的 `routing_constraints`。岸线取融合后类别 5 水体在 1 m 网格上的闭合方格并集边界。取塔中心到水体并集的最短水平距离，减去本任务的塔基控制半径，即外缘净距。净距小于设定值时该塔计一次禁落塔违规，等于设定值时达标。违规报告列出塔号、实际水体净距和所需退距。设为零时仍执行原有塔基接触水体即违规的规则。固定接入点豁免塔基检查，导线跨越只累计原水体等地物覆盖的长度。优化、人工调塔后的重评和发布复核使用同一口径。

新导线每一档与手绘、已勾选为既有线路的收藏和导入架空线的每一条有限直线段检查水平退距，含起终点连接档。按两段方向的无向夹角（0–90°，反向平行取 0°）判断。夹角不大于 `parallel_line_angle_deg` 时，两中心线段的最短水平距离须达到 `parallel_line_clearance_m`，恰好达标可行；正退距下浅角相交和共线重叠违规。夹角更大时允许平面交叉，仍按原口径计入跨越目标，交叉处的垂直净空待校核。折线按局部段判断，距离取到实际端点或段内，不延伸至无限直线。退距设为零可关闭此项。判定参数从 `routing_constraints` 读取，导入架空线提取范围同时覆盖该退距。禁跨区或并行退距违规均计入 `forbidden_crossing_count`，每档至多计一次，报告分别给出原因，退距违规列出实测距离和夹角。

起终点是用户指定的固定接入点，不计入新增塔数、不做新增塔基检查；各连接段仍参与长度、跨越及最大档距检查。新增塔数组为 `[N,2]`，允许 N=0。人工禁落塔区域检查整个新增塔基圆，人工禁跨越区域检查所有连接段，二者不套用站址人工区域。

可启用任务字段 `building_clearance_target_m`（有限正数，显式 null 关闭）。启用时在原三列之后追加最小化目标 `building_clearance_deficit_m`。新增塔中心到类别 2 闭合格子并集的最短水平距离减塔基控制半径，下限取零，即塔基外缘净距。线路缺口取各塔 `max(0, 期望值 − 净距)` 的最大值；固定端点与补齐塔位不计。无新增塔或无已标建筑时缺口为零。已标建筑相切或相交仍然判硬违规。达标的距离可截断到期望值。

最终线路报告另存 `min_building_clearance_m`（米），取所有新增塔基外缘到已识别建筑的最小水平净距，保留完整精度。三种搜索模式都报告该值，线路接触建筑取 0，无新增塔或图内无已识别建筑取 null。原始线路、地形精修线路和人工修改后重新评价的线路各按自己的坐标计算。该指标只用于结果比较与筛选。

CPU 参照直接按格边界计算。批量评价把同一行的建筑格位压缩，并用粗块到最近建筑块的距离上下界跳过阈值外的查询，块内仍比较原始格边界。只在任务启用时装配该索引，场景栅格缓存预算允许时相同输入可跨任务复用。

搜索后净距门槛由任务字段 `building_clearance_filter_m` 指定，单位为米。它和 `building_clearance_target_m` 最多填写一个有限正数，均为空时关闭。门槛只参与搜索后的选线，沿用同一塔基外缘净距，等于门槛即达标。没有新增塔或图中没有已标建筑时达标。

逐塔投资预算以万元计，只对新增塔求和。界面、导出和助手统一称「杆塔造价估算（万元）」，内部字段仍为 `tower_investment_wan`。它只是新增杆塔综合塔价之和，不含导线地线、两端接入点的终端塔或构架、跨越措施、征地拆迁、施工运输及其他费用；线路长度单列为目标，不折算费用。批量试移塔位时，地形评分对禁落塔区和既有线使用与编译评价器相同的矢量空间索引，按原几何精确检查控制圆。逐塔金额与整线合计共用 `modeling/routing/pricing.py` 的计价函数，按同一组塔心、水平转角、地形、海拔和覆冰配置计算。固定接入点免计，直连为零。旧版以控制圆最大坡度是否达到分界判山地，新版采用下文「按规划电压计价」中的融合地形。水平偏转角严格超过任务直线分界（弧度舍入容差与转角约束一致）才按转角塔单价。各地形的转角塔贵于直线塔。历史任务在塔中心插值海拔严格超过其覆冰阈值时，该塔单价加倍。缺少坡度或海拔时预算无效，计入 DEM 违规。自动判型的四种单价、人工选用的钢管塔单价与三个分界值写入任务快照，实验初值见 `config/default_config.json` 的 `routing_tower_pricing`。直接构造科研任务时可向 `build_routing_problem` 传入 `tower_pricing`。

自动判型的分界 `straight_turn_limit_deg` 仅用于投资估算，与档段几何可行性使用的最大转角 `max_turn_deg` 分开。参考 [GB 50545—2010 第 9.0.3 条第 5 款](https://www.zlglpt.com/book/book_view.aspx?id=1012)，悬垂直线杆塔兼小角度转角且无需增加塔头尺寸时，规范建议角度不大于 3°。工程应用须核对实际塔型允许转角和设计条件。历史任务使用快照中的分界。

方案中的每基新增塔可手动指定为普通直塔、转角塔或钢管塔，也可恢复按实测转角自动判定。钢管塔主要用于公路中央绿化带，平地与山地共用任务单价 `steel_pipe_wan`，历史版的覆冰加价沿用其海拔阈值。指定直塔或转角塔后按该塔地形取对应单价。塔型修改只影响计价，工程可行性始终按实际塔位和档段计算。人工选择随塔位保存；移动保留该塔的选择，新增塔默认自动判型。

基础目标顺序为 `tower_investment_wan, length_3d_m, crossing_3d_m`。建筑退距作为目标时追加 `building_clearance_deficit_m`；有手绘既有线路或命中导入架空线时最后追加 `existing_line_crossing_count`。批量张量宽度等于任务目标数，为 3、4 或 5。补齐位用有效标记排除。硬几何不要求反向传播，首版以 CPU 为基准。

几何口径：像元是闭合的 1 m 方格，塔基圆与禁格或禁落塔多边形接触即违规；圆必须完整在有效图幅内。新增塔圆之间允许中心距等于 2r。禁跨越多边形接触即违规；跨越长度的零测度接触计零。穿格按线段参数区间精确累计并取并集，不按固定像素间隔采样。

DEM 在像元中心定义连续双线性插值，图内边缘采用相邻边缘像元值，越界输入不夹回图内。接点高程无效时不可行。坡度以 1 m 间距、中心差分（边缘单边差分）计算控制圆覆盖像元的最大值，用于局部坡度报告和历史控制圆口径的地形计价。

近似可行参考线仍由原 CPU 整线报告逐项判定。每处冲突保留原始位置与单位，按塔号、塔对或档号合并同位置的问题。禁跨区接触、楼群实际接触或穿越、塔基压到建筑及其他禁落塔范围都列作严重冲突，只有退距不足时按实测差额报告。道路控制区指规划控制栅格，不把它的宽度当作实测路宽。越界、无效高程、无效几何、卡口缺失或固定档改变的线路不作参考线。没有给定连续距离的禁入位置按一次完整冲突统计，不编造退距或可施工结论。

硬约束分别报告：无效几何、塔基越界、禁落塔相交、无效 DEM、塔间重叠、超档距、超转角、禁跨越相交。可行性要求每项为零。内部约束支配使用无自由权重的违规度：计数型违规直接计数；塔间不足量除以 2r，超档距量除以 D_max，超转角量除以 pi 后累加。它只用于不可行候选的比较，不改变目标值或最终可行性。无效候选的目标值可在内部使用哨兵，但发布产物不得写入 NaN/Inf。


| 目标 | 已确认要求 | 尚待确认的细节 |
| --- | --- | --- |
| 杆塔造价估算 | 按上述地形、转角与覆冰口径累计新增杆塔综合塔价（万元），不含导线、终端塔、跨越、征地及其他费用 | 每条线路随评价保存逐塔明细 |
| 线路长度 | 逐档累加由两端塔位 DEM 高程构成的三维直线长度，单位为米（已确认） | —；首版不做档内地形穿透或净空校核 |

三维线路长度按接点高程计算，导线弧垂、采购余量和损耗另行核算。
| 跨越长度 | 按与总长度相同的三维直线模型，累计水平投影落在建筑、道路控制范围、水体区域内的线段长度，类别等权，重叠部分只计一次（已确认） | 地物相交及边界的实现规则见实施计划 |

DEM 已统一到场景的 1 m 局部网格；1 m 工作分辨率不表示 1 m 实测精度，来源与精度见 `markdown/DATA_MODULE_SUMMARY.md`。三维长度不能混用地图显示坐标与模型米制坐标。

已确认的长度定义：

设第 i 个连接点的局部米制坐标为 `(x_i, y_i)`，对应地面高程为 `z_i = DEM(x_i, y_i)`。起终点与中间塔位共同组成有序连接点序列：

\[
L_{\mathrm{DEM}} = \sum_i \sqrt{(x_{i+1}-x_i)^2 + (y_{i+1}-y_i)^2 + (z_{i+1}-z_i)^2}
\]

水平位移与高差均使用米，不额外添加高差惩罚系数。该目标采用地面高程支撑的塔间空间直线长度近似，首版不包含不同挂线高度、弧垂、档内地形穿透或净空校核，结果明确标记「净空未校核」。

已确认最大档距按水平间距约束，与上述三维长度目标分别计算：

\[
d_i = \sqrt{(x_{i+1}-x_i)^2 + (y_{i+1}-y_i)^2} \leq D_{\max}
\]

`D_max` 使用米，界面名称为「最大档距（m）」，由用户在启动每次选线优化前输入。它属于问题的工程约束参数，必须是有限正数；尚未指定固定默认值，不从原项目的像素总长限制或塔数范围反推。该值参与搜索和最终可行性检查，并随本次任务配置及历史结果保存。超限线路判为不可行，不能由其他目标更优抵消。

在局部水平面计算各中间塔位两条相邻档段的非负转角，直行时为零。转角只参与逐塔硬约束和结果报告。结果保存逐塔角度、全线最大角度（度）和对应的新增塔序号（从 1 起，并列取首塔）。无中间塔时最大角为 0°，塔号为空。累计转角与最大转角均不参与搜索支配、局部改进接受或展示代表的选择。

单处转角设硬上限，界面名称为「最大允许转角（°）」。用户在每次优化前输入，该值随任务配置及历史结果保存；尚未指定固定默认值。每个中间塔位的水平转角均须满足 `theta_i <= theta_max`，不能用较小的总曲折度抵消某处超限。输入以度表示，模型计算时统一换算为弧度。

已确认跨越长度采用三维口径。对每一档，先确定其水平投影落在建筑、道路控制范围、水体并集内的子段，再沿该档由两端 DEM 高程确定的同一条三维直线累计长度。设该档水平长度为 `d_i > 0`、三维长度为 `s_i`，三类地物并集内的水平相交长度为 `a_i`，则该档跨越量为 `s_i * a_i / d_i`，总跨越目标为所有档的该量之和。三类地物每米等权，重叠部分只计一次，不新增地类价格或高差惩罚系数，也不沿子段的 DEM 地表剖面另算长度。塔基控制半径只用于占地检查，不继续膨胀跨越长度的道路范围。

手绘既有输电线路是任务级开放折线，不写入土地利用，也不进入场景栅格缓存。每条线路有唯一编号和至少两个场景内的有限顶点，连续顶点不能重合。塔基硬约束只看中心线：新增塔中心到任一条中心线的最短距离小于或等于该任务的塔基控制半径时，该塔不可行。不另加安全距离，也不把影响带画成禁落塔区。跨越影响距离是中心线每侧的半宽，默认见 `config/default_config.json` 的 `routing.existing_line_crossing_buffer_m`；0 m 时不产生穿越长度。影响带栅格与原跨越掩膜取并集后再走原来的三维穿格公式，因此和建筑、道路、水体重叠的部分在跨越长度目标里只计一次。栅格快速排除须覆盖最右侧与最下侧边界上的中心线。边界上的线路计入相邻内侧栅格，邻近塔位再用矢量中心线距离判断。`existing_line_crossing_length_m` 报告影响带内的三维长度。任务有既有线路时，在三项基础目标和可选建筑退距缺口之后追加最小化目标 `existing_line_crossing_count`。对每个既有线路编号独立求整条候选线路与其中心线的平面交集，每个独立交点计一次，端点接触计入，连续重叠段计一次并标在中点。相邻档、折线分段和重复经过同一点均去重。不同编号在同一点分别计数。影响半宽为零时仍计次。没有既有线路时沿用已有目标名单，两项报告值均为零。批量评价复用任务级线段包围盒，只对接触、重叠及可能重复的交点做整线精确复核。交点坐标仅在输出地图标记时生成。普通另存按当前工程参数重评并生成同口径的跨越报告，筛选版保存原报告。跨越报告不提供电气安全净距校核。

已确认落塔检查采用以塔位为中心的圆形控制范围。各新增塔位在同一次任务中使用统一半径，界面名称为「塔基控制半径（m）」，由用户在每次优化前输入有限正数，并随任务配置及历史结果保存，默认半径由 `config/default_config.json` 的 `routing_constraints.tower_radius_m` 指定。不增加塔基朝向变量。圆形是实际塔基占地的包络近似，输入半径应能覆盖实际塔基；该参数与站址建筑尺寸独立，不能直接用站址建筑尺寸替代。张量路径和 CPU 初始化的立塔判断对障碍格子和无效高程各查一张像素中心净距表：离半径足够远时直接确定圆内有没有这些格子，贴着半径时退回逐格判断。禁立塔区和禁跨区只把可能碰到的点或档段交给原来的精确判断。档距先用包围盒排除不可能相交的禁跨多边形；包围盒碰得到时用精确相交，边界相切、顶点接触和端点接触都算相交，栅格跨越长度为零不能当成不相交。立塔和档段判定与逐格圆检查相同。

每基新增塔用两个指标描述当前塔基的平坦度。塔基高差取与控制圆相交的全部 1 m 栅格中最高与最低 DEM 高程之差（米），最大坡度取这些栅格中最大的地形坡度（度）。两个数值越小，塔基越平坦。控制圆超出 DEM 或覆盖缺值时，两个读数均缺失。坡度梯度所需的相邻格缺值时，仍报告可算出的高差。两项仅在报告和塔位微调阶段计算。接受规则见 `markdown/ALGORITHMS_MODULE_SUMMARY.md` 的「塔位平坦度精修」。它与前述线路水平转角属于不同指标。

已确认以塔基控制圆不发生面积重叠作为最小间距的几何下界。对任意两基新增塔 `i != j`，要求中心水平距离至少为 `2r`，等于 `2r` 的相切情况满足该下界。首版不另设独立的最小档距参数；该几何下界不代表特定工况的工程最小档距。

已确认两端是固定接入点，不计入新增塔数量，也不套用本次新建塔基的控制圆占地检查或新增塔之间的 `2r` 间距规则。端点坐标仍须在场景有效范围内并能取得有效 DEM 高程；首末连接段仍满足最大水平档距，且计入三维总长度和跨越长度。端点角色不免除这些输入与连接约束。

选线类型已实现于 `modeling/routing/types.py`：`RoutingConstraints` 显式校验任务参数；`RoutingFrame` 只接受 1 m WGS84 UTM 网格并与 pyproj 往返。经纬度转回局部米坐标时，仅对与整米格线相差不超过 `sqrt(float64 eps)` 个像元的分量恢复格线值，再校验场景边界，避免投影舍入使恰好贴边的塔基误判越界。直接传入的局部坐标、塔基控制半径和工程判定容差均不变。`Route` 保存独立只读的新增塔位数组；`RouteEvaluation` 保存目标、逐项违规与报告。`RoutingConfig` 默认值唯一来源为 JSON 的 `routing` 段，工程参数没有私设默认值。

`modeling/routing/context.py` 的 `build_routing_problem` 已实现只读上下文：从标准数组组合道路控制范围、跨越并集和禁落塔掩膜；永农只并入后者。输入帧、类别、道路类型和多边形不合法时明确报错。原始数组不被改写，不构建站址运输距离场。既有线路由 `modeling/routing/existing_lines.py` 在读出缓存之后按当前任务叠加，不改缓存里的 DEM、土地利用和基础跨越掩膜。

`modeling/routing/geometry.py` 提供圆-像元方格相交、精确穿格长度、连续 DEM 采样和水平转角；相切判定仅加入与坐标尺度和机器精度相关的舍入容差，不增加工程退距。`evaluator.py` 的 `RouteEvaluator` 是统一入口，支持变长列表与带有效数量的 `[B,K,2]` 批量输入。完整坡度报告仅在 `report=True` 计算，搜索阶段不重复生成报告。同一次报告另写入 `violation_details`：新增塔从 1 编号且不含起终点，档段从起点连接段起按 1 编号。明细使用与 `violations` 相同的判定和容差，不改变汇总值、归一化 `violation` 或可行性；`report=False` 不收集明细。

重复相邻点形成零长度档段，始终计入无效几何。其相邻转角按原 CPU 口径记零，不允许编译后端因负零的 `atan2` 得到额外 pi；无效几何不会因此被接受为可行。该边界同时保护搜索评价与完整产物重建的一致性。

`span_allowed` 和 `extension_allowed` 为规划器提供同口径的几何查询，不计算完整的线路目标。后者接收已经合法的路径前缀，仅检查新节点、当前档距、与已有新增塔的间距、最后一个转角及禁跨区；固定终点通过显式标记免除新增塔基检查。它不重新验证此前路径，也不替代最终完整评价。新增塔仍检查完整控制圆，端点、边界与舍入规则保持上文定义。

米制距离的舍入容差在 `modeling/routing/geometry.py` 的 `DISTANCE_TOL_M` 集中定义，供档距、重叠、初始化分档与下界使用；不新增用户工程超参数。

### 选线加速评价契约

仅需退距掩膜时，按块计算道路与高速的 1 m 欧氏距离变换，块的每侧额外读入向上取整的退距，并保留中心区域。需要完整距离场的入口仍返回完整距离。CPU 张量穿格时，仅当该批没有档段沿相应整数格边时，才跳过对应的相邻格查询。

参考、编译 CPU 与张量后端共用本节的目标、逐项违规与全塔基规则。新增内核先与参考逐项比较再接入搜索，计算使用 float64；CPU/设备间目标比较的绝对误差为 1e-8、相对误差为 1e-10，可行性必须完全一致。临界几何候选按参考复核后再进入选择；发布前所有标记可行线路再次以 CPU 完整复核并用复核指标确定最终前沿。

精确穿格不能改成固定采样。塔基局部窗口、线段网格区间、塔间距离及种群评价按执行预算分块，不构造种群乘整幅影像数组；补齐位不参与索引或计算。人工多边形可继续使用批量精确 CPU 几何，执行元数据须如实标注混合后端。基础栅格只读缓存限定单项和内存上限，身份包含输入哈希、网格和道路退距；端点与人工区域不混入基础缓存，输入变化必须失效。

`compiled_geometry.py` 将精确像元相交、双线性 DEM、塔间距与穿格区间排序编译为无 fastmath 的 CPU 内核。`CompiledRouteEvaluator` 保留 Shapely 人工区域检查，`report=True` 委托原参考报告。它可作为 `compiled_cpu` 后端，搜索仍在发布前使用参考评价器完整复核。

`tensor_types.py` 是建模与算法共用的带有效数量塔位表示，依赖方向不从建模指向算法。`tensor_geometry.py` 在 float64 中分块计算圆形塔基和精确穿格，`TensorRouteEvaluator` 按任务目标顺序批量计算目标值及八项违规。接近舍入阈值或带人工多边形的候选使用参考检查后再选择；来源和回算次数记录在执行摘要。CPU 编译评价与 GPU 评价分别计时，GPU 不因存在设备就被认定更快。

净距表只在 `build_routing_problem` 里算一次，存进 `RoutingProblem`：`blocked_distance` 是像元中心到最近不可立塔像元中心的距离，`missing_distance` 是到最近缺高程像元的距离，单位为格，float32，对应掩膜为空时为 `None`。距离是 Felzenszwalb 分离式平方距离变换的 float64 平方根再存成 float32，与原先 `distance_transform_edt` 的 float32 结果逐格相同；掩膜里没有 True 时不走这张表，仍返回整幅正无穷。CPU 编译评价器、张量评价器和 PILOT 都从这里读取，不再各自重算整幅距离变换。PILOT 需要的「不可立塔或缺高程」净距由 `tower_clearance` 对两张表逐格取小得到，与直接对并集做距离变换逐位相同。禁立塔多边形的净距表随任务变化，仍由张量评价器自建。

基础栅格有两级缓存。磁盘空间回收只选择已发布的条目，正在写入的临时目录由写入方持有。两级缓存只复用派生结果，不代替场景输入。内存级仍是 `experiments/routing_context_cache.py` 的一份只读条目，容量是 `context_cache_mib`；放不下就不保留，设为 0 时内存和磁盘两级都关闭。这个容量继续参与搜索期几何查询预算，磁盘缓存不改变该预算。磁盘级在场景目录 `.routing_cache/<键摘要>/`，只保存 `road_control`、`tower_blocked`、`crossing_mask`、`blocked_distance` 和存在时的 `missing_distance`。DEM、土地利用、道路、永农、起终点、手绘禁区和既有线路不写入该目录；命中磁盘时 DEM 和土地利用仍从本次任务快照读取。键包含输入哈希、网格、两种道路退距、距离算法版本和缓存格式。端点、塔基半径、档距、转角、设备、人工多边形和既有线路不改变键。条目先写入临时目录，校验清单、shape、dtype 和 sha256 后再改名；读入使用完整 `np.load`，不把文件映射保持到删除之后。磁盘预算 32 GB，并保留 20 GB 空闲空间。每个场景依次发布不同缓存键，按完整数组文件和清单的实际字节数核算预算。超预算时按修改时间淘汰未被占用的条目，写入失败只记日志，任务继续用刚算好的数组。建筑索引只随当前只读土地栅格在内存预算内复用，磁盘命中后按该快照的土地栅格按需建立。建筑净距目标和筛选阈值属于任务，与基础栅格缓存独立。场景目录删除时，其中的 `.routing_cache` 一并删除。摘要记录 hit、level（memory、disk 或 build）和基础栅格字节数。

大预算时原 CPU 塔基检查可使用评价器私有的精确坐标 LRU：输入是同一只读问题中的完整 float64 坐标，不量化、不跨问题复用，只缓存既有检查函数的结果。条目数按圆形窗口上界和对象开销估算，以基础栅格之外剩余上下文预算的一半为限，且单评价器不超过固定工作缓存上限；零预算关闭。检查返回的索引只读，数据或工程问题变化建立新评价器。启用前后目标、违规、报告及固定 seed 轨迹须逐位一致。

展示前的塔位精修按同一 1 m DEM 计算控制圆内的最大局部坡度和高差。批量评价按需读取带邻格的地形块，保留边界处的梯度和圆与格子相切的情况。落塔范围、土地掩膜、高程缺失、人工禁落塔区与既有线路检查沿用正式评价口径。

同一评价器还可缓存精确水平跨越长度，键是保留顺序的完整两端坐标；不将反向线段合并，避免改变原函数的舍入顺序。只缓存既有穿格函数的标量结果，三维换算仍在原位置计算。`cache_geometry_checks` 将上述同一工作预算均分给塔基与线段缓存，总额度不增加。

完整 PILOT 的张量驱动使用 `TensorRouteEvaluator.evaluate_tensors(TowerBatch)` 原生入口，返回设备上的 `TensorEvaluationBatch`（objectives `[B,len(objective_names)]`、逐项 violations `[B,8]`、归一化 violation `[B]`）。补齐位置可为哨兵值但有效塔位必须有限，塔数必须为 int64 且位于容量内。模型按已有 evaluation_batch_size 分块；近阈值和人工多边形仍经原参考复核后再返回设备值。CPU 数值记录的转换只发生在明确的批量档案边界；公共违例归一化表达式供标量/张量共用，不另写一套目标或约束。既有 evaluate_many 与报告接口保持。

`modeling/routing/tensor_queries.py` 提供仅检查可行性的批量塔基、档段和完整路径合法性查询，供 PILOT 投影/修复/生成使用；它复用张量像元几何，只返回布尔掩膜。塔位、单档、整路径查询数与 CPU 临界/人工区域回算另记，不冒充完整线路评价次数。整路径检查保留非相邻塔基重叠、水平档距与单处转角，固定端点不检查新增塔基。点轴、塔对轴和路径轴共同限制工作空间，不能只在像元轴分块。

### 导入既有电力线的评价

共享数据集的提取规则见 `markdown/DATA_MODULE_SUMMARY.md`。参与评价的架空线与手绘线并入同一任务几何。塔基到中心线距离、三维跨越掩膜并集和计次目标沿用既有规则。导入几何可在计算网格外，仅影响带进入网格也要计入跨越长度。塔基靠近界外线时使用精确矢量距离。计次按数据集版本内的源记录归并，同一记录的多个分段在同一点相交只计一次，交点报告指向来源。只有电缆或完全没有命中时由手绘线决定是否追加目标。基础栅格缓存独立于共享线路。

### 经确认的楼群禁跨区

新版电压任务逐档检查规划中心线到已确认楼群实体的最短水平距离，含起点、终点和直连。实体接触始终违规；正退距在小于任务门槛时违规，等于门槛通过。若几何库在门槛附近给出的距离小于两几何外包框在某一坐标轴上的分离距离，用该分离距离作为下界修正浮点舍入误差。端点、单档、批量和报告使用同一规则，不扣减要求退距。孔洞内取到实体的最近边界。塔基控制圆仍只检查触及楼群，手绘禁区不附加楼群退距。初始候选、演化、人工重评和导出均对原始几何作正式评价。PILOT 初始走廊允许先生成宽松种子，净距不足的种子在正式评价中标为违规。修复走廊和 Flow 引导可使用扩展后的楼群多边形；RRT 快速放行的四个覆盖圆半径增加任务楼群退距。固定接入点单独不足时在搜索前提示端点、楼群、实测与要求距离。报告标明中心线规划初筛与边导线净距待核。历史任务未记录该值时按零处理。

每次选线提交时固定已确认楼群的编号和局部多边形（含孔洞）。跨线档段接触其区域，或新塔基控制圆触及其区域，均按现有禁跨、禁落塔硬约束评价。手绘区独立计入，自动生成的楼群经确认后进入评价。普通另存按当前已确认区域重新评价，历史任务和筛选案例使用当时版本。

只读选线上下文按需为本次任务建立两棵空间索引。塔基索引收录禁落塔多边形和既有线路中心线，按塔基半径和既定距离容差查原始几何。档段索引收录禁跨多边形，端点及边界接触均算相交。修复塔位时先批量精查圆内障碍格和高程缺测，再对仍可落塔的候选求矢量距离。CPU 补线和设备分片共享本任务的索引，按输入顺序返回结果。最终前沿及报告使用独立标量评价器复核。

批量检查档段时，可以按有向起终点的四个 float64 位型合并相同查询，再按原顺序逐档回填。大量档段共用一组禁跨区时，可将该批档段建成临时索引，由原始多边形查询精确相交。查询方向不改变孔洞、相切和端点接触的判定，同一档触及多个禁区仍只计一次。临时索引随当前分块释放。

禁落塔多边形的距离场只用于快速排除。构建时用原始几何核实栅格覆盖，并给遗漏部分补入保守包围格。包围盒筛选包含原有距离容差和向外舍入。命中预筛的塔位仍按精确距离判断，孔洞内部和亚像元宽的禁区遵循同一规则。任务含既有线路且缺少中心线距离场时，直接查询原始中心线。批量查询按已有工作内存预算分块。

塔位修复按原搜索圈和候选顺序评分。塔位索引按向外舍入的查询方框选出可能影响合法性或净距评分的几何，再按原始多边形和既有线计算距离。对于可能触及禁跨区的档段，将其四等分，用以各段中点为圆心的覆盖圆查询距离下界。仅当四个圆都远离禁跨区时，才能跳过档段相交精查，目标塔位仍单独检查。禁跨多边形集合与禁落塔集合相同时复用距离场，集合不同时按本任务的禁跨多边形单独构建。其余情况由原始多边形判定。

### 按规划电压计价

新版任务按规划电压选择山地、平地的直线塔和转角塔单价，以及钢管杆单价。接入端点不计新增塔造价，人工塔型覆盖与转角分界保持不变。已归档的首版电压任务单独报告覆冰等级。后续计价见下节，旧快照继续使用当时的海拔和价格规则。工程默认值统一由 `config/default_config.json` 提供。

选线计价的山地/平地判定通过 `terrain_classification_mode` 区分口径：

- `dem_semantic_fusion`（新版及按新工程规则升级任务默认）：
  1. **粗网格有效值归一化平滑**：按 `routing_terrain_classification.coarse_step_m`（4 m）下采样 DEM，先对有限高程掩膜做高斯归一化平滑（`smooth_sigma_m`），避免 30 m 原始 DEM 重采样阶梯锯齿与 `NaN` 缺测向外扩散，再求宏观坡度。
  2. **多尺度谷底相对高差**：在 `valley_step_m`（16 m）网格上按 `valley_scales_m` 多个半径提取局部谷底最小值并平滑，计算各尺度相对高差与高差门槛比值的最大值 `E`。原融合口径以高差识别山体基座，新版还要核对下坡方向的实际坡度支撑。
     每个整数半径的圆按行拆成水平弦，半弦长取 `floor(sqrt(r² - dy²))`。各尺度共用一份行区间最小值稀疏表，两段等长的二次幂区间覆盖整条弦，按行取最小值。边界沿用最近像元延拓，缺测点在最小值计算中取正无穷。
  3. **山脚过渡带 1 m 语义边界融合**：水体（类 5）恒为平地（`0`）；在山脚过渡带（`E < foothill_relief_ratio`）内，自然/林地（类 4）在宏观坡度达到 `max(0, mountain_slope_deg - natural_slope_offset_deg)` 且满足局部微高差或核心坡度 `mountain_slope_deg` 时判山地（`1`），非自然类（类 `0/1/2/3`）须达到陡坡 `mountain_slope_deg + non_natural_slope_offset_deg` 才判山地；自然类达到 1、其余非水体达到 `foothill_relief_ratio` 的高差比后进入山体判定。下述新版先核对坡度支撑，两版都允许连片谷底复核。原始 1 m `dem` 非有限格仍记为未知（`2`）。并行按行执行双线性插值和分类，保持先水平后垂直的 float32 运算顺序与阈值比较，禁用浮点快速重排。
  4. **塔心像元取地形**：新增塔计价时按塔心所在 1 m 像元 `pricing_terrain[floor(y), floor(x)]` 判平地/山地（边界 `[0, width] × [0, height]` 贴边夹回最后有效格），消除控制圆在山脚的 10 m 外扩；`tower_radius_m` 控制圆仍检查 DEM 及原始 1 m 坡度完整性。即使缺值在圆外，只要使圆内的坡度无法计算，所有评价器都判为高程无效。有效塔位将局部最大坡度记入报告 `max_slope_deg`。参考、编译 CPU、张量评价器与塔位精修器统一使用此 `pricing_terrain` 口径。
  5. **周边高差门槛**　首档保留近处微地形判断。`terrain_options.relief_factor` 同时乘到后两档高差门槛上，计算各尺度相对高差比值的最大值后再插值。原值保持三档原有判断。模型参数、预设和默认选择均由 `config/default_config.json` 的 `routing_terrain_classification` 定义。
  6. **连片谷底复核**　按 `terrain_options.valley_strength` 选关闭、保守、标准或增强。启用时，在谷底网格取满足坡度、近处相对高差上限且原始高程有效的格子，按上下左右连通面积过滤小块。历史融合口径在水平、竖直和两条对角线上分别检查约 `valley_probe_m` 外两侧平滑高程，至少一对相反方向都达到相对中心的抬升下限。越界或缺测的探点不作证据。将满足条件的掩膜双线性插值到 1 m，权重至少一半且逐格坡度与近处高差仍合格时，跳过山体基座的强制判定，继续按原地类与坡度规则计价。水体、缺测、可行性和施工约束保持原口径。各档的坡度上限、近处高差上限、连片面积下限与两侧抬升下限分别由 `valley_rules` 提供，保守至增强逐步放宽。该判断只使用地形，不能代替现场测量。
  7. **全图坡度与山体支撑**　新版 `terrain_options.method = slope_support` 将坡度分界用于局部判定和多尺度山体判定。沿谷底网格的八个方向分别向下找坡，步长按实际水平距离计算。低于分界的下坡段视为缓坡趋势，扣除这部分自然落差。达到分界的下坡段累计落差，反向抬升抵扣累计值，遇到从沿途最低点回升超过 `foothill_local_relief_m`、缺测或图外则止步。每处累计落差与覆盖该距离的高差门槛比较，中远档应用高差倍数。保留各方向最强证据，并以原多尺度高差比为上限。原高差达标时，塔心宏观坡度达到分界的陡坡保留。若近档高差达到原局部微高差门槛，且近档圆内有达到分界的坡面，也保留山体支撑，避免单个方向漏掉斜向山脊。连片谷底仍按下一条复核。山顶缓台、宽山脊和单侧梯田可由下方陡坡支撑，连续均匀缓坡不会仅因远处更低而进入山体。提高分界不会新增山地。
  8. **宽谷**　新版沿原四对相反方向，从中心分别逐格寻找达到抬升下限的两侧山坡，两侧距离可不同，最远使用最大高差半径。遇到越界、无效高程或比中心低超过本档近处高差上限时停止该侧搜索。仅有一侧、有山脊隔开的远处低谷或缺失证据不能单独证明是谷底。保留连通面积、逐米坡度、近处高差与地类复核，关闭谷地识别时仍检查山体坡度支撑。
  9. **参数与缓存**　改变 DEM、用地、坡度分界、地形选项或计价口径时重新判定。新选线、场景预览和主动升级重评使用新版，沿用场景的三个参数并随任务冻结判定版本。历史融合任务有 `terrain_options` 但无 `method` 时按原高差与固定距离谷底规则复算，缺少整个选项时保持原高差门槛并关闭谷地识别。旧方案与收藏不自动改价，切换判定版本须重评另存。地图和计价共用分类结果。两档电压各自的综合塔价仍用于规划估算，未单列征地补偿，也不表示现场地形定额认定。
- `disk_max_slope`（未记录 `terrain_classification_mode` 的历史实验、收藏与兼容测试保留）：沿用控制圆内 1 m 原始 DEM 最大坡度达到 `mountain_slope_deg` 即判山地的旧口径。

### 可配置的逐塔覆冰计价

新建任务从默认参数设置读取覆冰成本系数。每基新增塔按实际地形、自动或人工塔型取对应基价，按所在分区及重现期确定塔心的冰厚档，再乘该塔型、该冰厚档的系数。最低档使用原价，其余已判定档位的初始系数一致，每格可以独立修改。第八档为冰厚待核，独立设置各塔型暂估系数，初始与较高覆冰档一致。区域不明时采用暂估，DEM 无效时保持原预算无效。固定端点免计。优化、精修、人工重评及报告使用同一份任务计价快照。历史任务保留生成时的计价规则。

### 长线路卡口（固定两基相邻塔）

长距离选线允许设置 1 组可选卡口 `checkpoint = (T_a, T_b)`，要求整条线路按顺序经过固定相邻两基塔 `起点 -> ... -> T_a -> T_b -> ... -> 终点`。

- **长线路门槛**：仅当起终点在局部米坐标下的水平直线距离达到 `routing_constraints.checkpoint_min_line_distance_m`（数值唯一来源为 `config/default_config.json`）时才允许启用卡口。`T_a` 与 `T_b` 均须在场景有效范围内、DEM 高程有限，彼此不重合，且不得与起终点重合。未设置卡口时，任务线格式、搜索和评价行为保持不变。
- **卡口档（`T_a -> T_b`）豁免**：该固定档段豁免最大档距 `max_span_m`、人工禁跨区、楼群退距及既有线并行退距等常规档段硬约束；其三维长度、三维跨越长度与既有线交点次数仍照常计入整线目标与报告。
- **卡口两基塔（`T_a`、`T_b`）约束**：豁免常规禁落塔、道路/高速控制带、水体退距、既有线塔基接触及建筑净距目标/筛选考核；仍检查场景边界、有效 DEM、进出两处的水平转角（不超过 `max_turn_deg`）以及与前后段其余新增塔之间不发生 `2 * tower_radius_m` 重叠。两基固定塔的中心距也必须至少为两倍控制半径，允许相切。提交和复核对这对固定塔的间距使用相同的坐标往返容差，避免纳米级投影误差把相切判为重叠。提交和搜索开始前检查两个控制圆均完整位于图内，圆心高程、圆内高程和计算坡度所需高程均有效。带卡口整线按平面折线检查自交，包含固定档，非相邻档相交或接触、重叠和折返均记作无效几何，相邻档正常共用塔位允许。检查同样适用于精修和人工重评，无卡口任务保持原口径。未连续命中 `(T_a, T_b)` 的线路记为 `invalid_geometry`。带卡口的整线批量评价复用参考评价器的豁免与复核规则，分段仍按配置加速。
- **计价口径**：`T_a`、`T_b` 沿用当前逐塔计价逻辑，按自身地形、进出实际转角、覆冰系数与可选人工塔型覆盖计入整线投资预算。
- **子问题衔接方向**：分段搜索时可为子问题设置 `start_heading` 或 `end_heading`（单位向量）；参考 CPU、编译 CPU 与张量 CUDA 评价器及 `extension_allowed` 均按同一公式检查首档/末档与固定方向的水平偏转角，不超 `max_turn_deg`，保证分段结果拼回整线后卡口转角合规。
