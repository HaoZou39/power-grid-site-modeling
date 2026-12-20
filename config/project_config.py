from __future__ import annotations

import json
import math
import re
from dataclasses import asdict, dataclass, fields, replace
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

from config.routing_engineering import RoutingEngineeringDefaults

# API 镜像不装 PyTorch，只读配置时不能导入它。
if TYPE_CHECKING:
    import torch


@dataclass(frozen=True)
class BuildingClusterConfig:
    cell_m: int
    gap_m: float
    min_patches: int
    min_patch_m2: float
    min_coverage: float
    min_neighborhood_coverage: float

    def __post_init__(self):
        if type(self.cell_m) is not int or self.cell_m < 1 or type(self.min_patches) is not int or self.min_patches < 2:
            raise ValueError("building cluster cell and patch counts must be positive integers (at least two patches)")
        if (not 0 < self.gap_m <= 100 or not 0 < self.min_coverage <= 1 or not 0 < self.min_neighborhood_coverage <= 1
                or not math.isfinite(self.min_patch_m2) or self.min_patch_m2 <= 0):
            raise ValueError("invalid building cluster gap, coverage or minimum patch area")


@dataclass(frozen=True)
class DataConfig:
    building_clusters: BuildingClusterConfig
    dem_path: Path
    landuse_path: Path
    osm_roads_path: Path
    reference_geotiff_path: Path
    display_max_size_px: int
    target_grid: dict[str, Any]
    road_kind_rules: dict[str, Any]
    road_import_clip_buffer_m: float
    road_import_excluded_classes: tuple[str, ...]
    output_dir: Path
    landuse_input_resolution_m: float
    target_resolution_m: float
    obstacle_classes: tuple[int, ...]
    road_dp_tolerance_m: float
    road_resolution_m: float
    road_voronoi_backend: str
    road_voronoi_device: str
    road_voronoi_chunk_points: int
    road_voronoi_segment_tile: int
    n_demand_points: int
    demand_seed: int
    demand_on_buildable_only: bool
    # Total width of a new access road. Permanent farmland is dilated by half of this.
    protected_farmland_access_width_m: float

# 建模与算法参数的取值只写在 default_config.json，这里只定义字段和类型。
# JSON 缺字段或多字段时，构造 dataclass 直接 TypeError。
DEFAULT_CONFIG_PATH = Path(__file__).with_name("default_config.json")

# modeling.device 同时是所有插件表单的默认设备，所以只接受 CMA-ES 和 Adam 也能用的 CUDA 写法。
# 引导搜索的请求另外接受 auto 和 cpu。插件表单与运行入口共用这两条规则。
CUDA_DEVICE_PATTERN = r"^cuda(:\d+)?$"
GUIDED_SEARCH_DEVICE_PATTERN = r"^(auto|cpu|cuda(:\d+)?)$"


@dataclass(frozen=True)
class ModelingConfig:
    rect_w_m: float
    rect_h_m: float
    station_schemes: dict[str, dict[str, list[float]]]
    soft_mask_sharpness: float
    device: str
    objective_scales: dict[str, float]
    highway_setback_m: float
    road_setback_m: float
    water_setback_m: float


@dataclass(frozen=True)
class CMAESConfig:
    algorithm_name: str
    seed: int
    popsize: int
    sigma0: float
    max_iters: int
    restarts_per_weight: int


@dataclass(frozen=True)
class GuidedSearchConfig:
    algorithm_name: str
    evolution_backend: str
    seed: int
    popsize: int
    evaluation_batch_size: int
    initialization: str
    generations: int
    sigma0: float
    guide_steps: int
    guide_lr: float
    guide_obstacle_penalty: float
    guide_batch_size: int
    refine_sigma: float
    anneal_last_generations: int
    anneal_sigma_end: float
    adaptive_sigma: bool
    sigma_shrink: float
    sigma_patience: int
    sigma_floor: float
    include_demand: bool
    diagonal_access: bool
    access_elevation_weight: float


@dataclass(frozen=True)
class PilotCoreConfig:
    global_fraction: float
    global_min_new: int
    stagnation_limit: int
    bispace_samples: int
    corridor_separation_factor: float
    local_search_interval: int
    local_fraction: float
    local_min_elites: int
    sparse_fraction: float
    sparse_min_elites: int
    local_include_rest: bool
    shorten_margin: float
    smooth_max_points: int
    smooth_previous_fraction: float
    smooth_next_fraction: float
    smooth_clearance_bias: float
    straighten_probability: float
    straighten_max_points: int
    straighten_cost_search: bool
    straighten_cost_routes: int
    straighten_cost_passes: int
    straighten_cost_trials: int
    straighten_along_samples: int
    straighten_side_samples: int
    straighten_corner_angles_deg: list[int]
    vns_exhaustive_min_tries: int
    vns_fast_min_tries: int
    vns_fast_try_factor: float
    vns_fast_points: int
    vns_exhaustive_sigma: float
    vns_fast_sigma: float
    vns_clearance_bias: float
    mutation_probability: float
    mutation_tries: int
    mutation_min_fraction: float
    mutation_clearance_bias: float
    crossover_probability: float
    crossover_max_pairs: int
    parent_retries: int
    fill_attempt_factor: int
    fill_min_attempts: int
    astar_scales: list[int]
    reference_max_step: float
    radius_base: float
    radius_clearance_factor: float
    radius_min: float
    radius_max: float
    radius_empty: float
    projection_min_radius: int
    sanitize_radius: int
    resample_radius: int
    cv_tolerance: float
    dominance_tolerance: float
    weak_tolerance: float
    crowding_tolerance: float

    def __post_init__(self):
        for field in fields(self):
            value = getattr(self, field.name)
            if field.type == "bool":
                if type(value) is not bool:
                    raise ValueError(f"pilot.core.{field.name} must be a boolean")
                continue
            if field.type == "list[int]":
                if not isinstance(value, list) or not value or any(type(v) is not int or v < 1 for v in value):
                    raise ValueError(f"pilot.core.{field.name} requires positive integer scales")
                continue
            minimum_ok = value >= 0 if isinstance(value, (int, float)) and ("probability" in field.name or field.name.endswith("_bias")) else isinstance(value, (int, float)) and value > 0
            if (isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value)
                    or not minimum_ok or (field.type == "int" and type(value) is not int)):
                raise ValueError(f"pilot.core.{field.name} has an invalid numeric value")
            if ("probability" in field.name or "fraction" in field.name or field.name.endswith("_bias")) and value > 1:
                raise ValueError(f"pilot.core.{field.name} must be at most one")
        if self.bispace_samples < 2:
            raise ValueError("pilot.core.bispace_samples requires at least two shape samples")
        if any(angle > 180 for angle in self.straighten_corner_angles_deg):
            raise ValueError("pilot.core.straighten_corner_angles_deg must be in [1, 180]")
        if self.radius_min > self.radius_max:
            raise ValueError("PILOT neighborhood radius limits are reversed")


@dataclass(frozen=True)
class PilotLookaheadConfig:
    history_decay: float
    discount: float
    exploration: float
    horizon: int
    micro_samples: int
    observation_limit: int
    front_limit: int
    incubation_limit: int
    shorten_limit: int
    core_gap: float
    qualified_gap: float
    incubation_gap: float
    weight_low: float
    weight_high: float

    def __post_init__(self):
        for field in fields(self):
            value = getattr(self, field.name)
            if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
                raise ValueError(f"pilot.lookahead.{field.name} must be finite and positive")
            if field.type == "int" and type(value) is not int:
                raise ValueError(f"pilot.lookahead.{field.name} must be an integer")
        if not (self.history_decay <= 1 and self.discount < 1 and self.micro_samples >= 2
                and self.core_gap < self.qualified_gap <= self.incubation_gap and self.weight_low <= self.weight_high):
            raise ValueError("invalid pilot.lookahead discount, shape samples, quality gates or quota weights")


@dataclass(frozen=True)
class PilotQLearningConfig:
    discount: float
    refinement_weight: float
    min_learning_rate: float
    replay_learning_rate: float
    replay_sweeps: int
    replay_capacity: int
    variation_exploration: float
    refinement_exploration: float
    observation_limit: int
    front_limit: int
    incubation_limit: int
    shorten_limit: int
    incubation_gap: float
    qualified_gap: float
    weight_low: float
    weight_high: float

    def __post_init__(self):
        for field in fields(self):
            value = getattr(self, field.name)
            if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
                raise ValueError(f"pilot.q_learning.{field.name} must be finite and nonnegative")
            if field.type == "int" and (type(value) is not int or (value == 0 and field.name != "replay_sweeps")):
                raise ValueError(f"invalid pilot.q_learning.{field.name}")
        if not (self.discount < 1 and self.refinement_weight <= 1 and 0 < self.min_learning_rate <= 1
                and 0 < self.replay_learning_rate <= 1 and 0 < self.qualified_gap <= self.incubation_gap
                and 0 < self.weight_low <= self.weight_high):
            raise ValueError("invalid pilot.q_learning discount, weights, learning rates or quality gates")


@dataclass(frozen=True)
class PilotContextualQLearningConfig:
    exploration: float
    ridge: float
    prior_value: float
    history_decay: float
    discount: float
    shorten_limit: int
    merge_pair_limit: int

    def __post_init__(self):
        for name in ("exploration", "ridge", "prior_value", "history_decay", "discount"):
            value = getattr(self, name)
            if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
                raise ValueError(f"pilot.contextual_q_learning.{name} must be finite and nonnegative")
        if not (self.ridge > 0 and self.prior_value <= 1 and 0 < self.history_decay <= 1 and self.discount < 1):
            raise ValueError("invalid pilot.contextual_q_learning prior, ridge or discount")
        for name in ("shorten_limit", "merge_pair_limit"):
            value = getattr(self, name)
            if type(value) is not int or value < 1:
                raise ValueError(f"pilot.contextual_q_learning.{name} must be a positive integer")


PILOT_CORRIDOR_SCHEDULERS = frozenset({"cd_rl", "cd_ql", "ctx_ql"})


def _parse_pilot_profile(value, profile_type, name):
    if not isinstance(value, dict):
        return value
    expected = {field.name for field in fields(profile_type)}
    actual = value.keys()
    if actual != expected:
        raise ValueError(f"pilot.{name} fields mismatch: missing={sorted(expected - actual)}, extra={sorted(actual - expected)}")
    return profile_type(**value)


@dataclass(frozen=True)
class PilotRoutingConfig:
    core: PilotCoreConfig
    enabled_mechanisms: list[str]
    initialization_mode: Literal["legacy", "pruned", "balanced", "bounded", "hybrid"]
    initialization_budget_factor: int
    local_budget_factor: int
    global_budget_factor: int
    rrt_goal_bias: float
    rrt_min_step_ratio: float
    rrt_iterations_per_span: int
    rrt_seed_min: int
    rrt_seed_max: int
    rrt_population_divisor: int
    rrt_attempt_factor: int
    rrt_min_attempts: int
    rrt_free_sample_attempts: int
    lookahead: PilotLookaheadConfig | None = None
    q_learning: PilotQLearningConfig | None = None
    contextual_q_learning: PilotContextualQLearningConfig | None = None

    def without_tensor_schedulers(self) -> PilotRoutingConfig:
        mechanisms = [m for m in self.enabled_mechanisms if m not in PILOT_CORRIDOR_SCHEDULERS]
        return replace(self, enabled_mechanisms=mechanisms) if mechanisms != self.enabled_mechanisms else self

    def __post_init__(self):
        object.__setattr__(self, "lookahead", _parse_pilot_profile(self.lookahead, PilotLookaheadConfig, "lookahead"))
        if self.lookahead is not None and not isinstance(self.lookahead, PilotLookaheadConfig):
            raise ValueError("pilot.lookahead requires a policy profile")
        object.__setattr__(self, "q_learning", _parse_pilot_profile(self.q_learning, PilotQLearningConfig, "q_learning"))
        if self.q_learning is not None and not isinstance(self.q_learning, PilotQLearningConfig):
            raise ValueError("pilot.q_learning requires a policy profile")
        contextual = _parse_pilot_profile(self.contextual_q_learning, PilotContextualQLearningConfig, "contextual_q_learning")
        if contextual is not None and not isinstance(contextual, PilotContextualQLearningConfig):
            raise ValueError("pilot.contextual_q_learning requires a policy profile")
        object.__setattr__(self, "contextual_q_learning", contextual)
        object.__setattr__(self, "core", _parse_pilot_profile(self.core, PilotCoreConfig, "core"))
        if not isinstance(self.core, PilotCoreConfig):
            raise ValueError("pilot.core requires a PilotCoreConfig")
        if self.initialization_mode not in {"legacy", "pruned", "balanced", "bounded", "hybrid"}:
            raise ValueError("unknown PILOT initialization mode")
        known_mechanisms = PILOT_CORRIDOR_SCHEDULERS | {
            "rrt", "cpu_driver", "astar", "nearby_crossover", "distinct_parents", "path_mutation", "shorten",
            "preserve_shortens", "smooth", "straighten", "elite_local_search", "preserve_vns", "corridor_bispace",
            "global_injection", "population_dedup",
        }
        if (not isinstance(self.enabled_mechanisms, list) or any(type(item) is not str or item not in known_mechanisms for item in self.enabled_mechanisms)
                or len(set(self.enabled_mechanisms)) != len(self.enabled_mechanisms)):
            raise ValueError("pilot.enabled_mechanisms contains an unimplemented mechanism")
        for name in ("initialization_budget_factor", "local_budget_factor", "global_budget_factor",
                     "rrt_iterations_per_span", "rrt_seed_min", "rrt_seed_max", "rrt_population_divisor",
                     "rrt_attempt_factor", "rrt_min_attempts", "rrt_free_sample_attempts"):
            if type(getattr(self, name)) is not int or getattr(self, name) < 1:
                raise ValueError(f"pilot.{name} must be a positive integer")
        if any(isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value)
               for value in (self.rrt_goal_bias, self.rrt_min_step_ratio)):
            raise ValueError("PILOT RRT probabilities and step ratios must be finite numbers")
        if not 0 <= self.rrt_goal_bias <= 1 or not 0 < self.rrt_min_step_ratio <= 1:
            raise ValueError("PILOT RRT requires a goal probability and a positive step ratio at most one")
        if self.rrt_seed_min > self.rrt_seed_max:
            raise ValueError("pilot RRT seed limits are reversed")


def parse_pilot_config(value):
    if isinstance(value, dict):
        if (set(value) | {"lookahead", "q_learning", "contextual_q_learning"}) != {f.name for f in fields(PilotRoutingConfig)}:
            raise ValueError("pilot configuration fields mismatch")
        return PilotRoutingConfig(**value)
    return value


@dataclass(frozen=True)
class RoutingFlowMatchingConfig:
    mode: Literal["off", "auto", "on"]
    min_length_m: float
    n_targets: int
    num_samples: int
    ode_steps: int
    steer_start_step: int
    polish_steps: int
    projection_radius_m: float

    def __post_init__(self):
        if self.mode not in ("off", "auto", "on"):
            raise ValueError("routing.flow_matching.mode must be off, auto or on")
        for name in ("min_length_m", "projection_radius_m"):
            value = getattr(self, name)
            if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
                raise ValueError(f"routing.flow_matching.{name} must be finite and positive")
        for name in ("n_targets", "num_samples", "ode_steps", "steer_start_step", "polish_steps"):
            value = getattr(self, name)
            minimum = 0 if name in ("steer_start_step", "polish_steps") else 1
            if type(value) is not int or value < minimum:
                raise ValueError(f"invalid routing.flow_matching.{name}")
        if self.steer_start_step >= self.ode_steps:
            raise ValueError("FM steering must start before the last ODE step")


@dataclass(frozen=True)
class RoutingConfig:
    algorithm_name: str
    search_strategy: Literal["standard", "pilot_reference"]
    pilot: PilotRoutingConfig
    evolution_backend: Literal["numpy", "tensor"]
    evaluation_backend: Literal["reference", "compiled_cpu", "tensor"]
    devices: list[str]
    cpu_threads: int
    evaluation_batch_size: int
    gpu_memory_budget_mib: int
    context_cache_mib: int
    seed: int
    popsize: int
    max_generations: int
    max_evaluations: int
    reference_count: int
    mutation_scale: float
    expansion_interval: int
    expansion_step: int
    repair_attempts: int
    navigation_step_m: int
    front_merge_distance_m: float
    existing_line_crossing_buffer_m: float
    flow_matching: RoutingFlowMatchingConfig | None = None

    def __post_init__(self) -> None:
        flow = self.flow_matching
        if isinstance(flow, dict):
            if flow.keys() != {field.name for field in fields(RoutingFlowMatchingConfig)}:
                raise ValueError("routing.flow_matching configuration fields mismatch")
            flow = RoutingFlowMatchingConfig(**flow)
            object.__setattr__(self, "flow_matching", flow)
        if flow is not None and not isinstance(flow, RoutingFlowMatchingConfig):
            raise ValueError("routing.flow_matching requires a policy profile")
        if flow is not None and flow.mode != "off" and (
            self.search_strategy != "pilot_reference"
            or self.evolution_backend != "tensor" or self.evaluation_backend != "tensor"
        ):
            raise ValueError("FM-Steer requires PILOT tensor evolution and evaluation")
        object.__setattr__(self, "pilot", parse_pilot_config(self.pilot))
        if not isinstance(self.pilot, PilotRoutingConfig):
            raise ValueError("routing.pilot must contain a PilotRoutingConfig")
        if self.search_strategy not in {"standard", "pilot_reference"}:
            raise ValueError("routing.search_strategy must be standard or pilot_reference")
        if flow is not None and flow.mode != "off" and self.pilot.contextual_q_learning is None:
            raise ValueError("FM-Steer requires a contextual Q-learning profile")
        schedulers = PILOT_CORRIDOR_SCHEDULERS.intersection(self.pilot.enabled_mechanisms)
        if len(schedulers) > 1:
            raise ValueError(f"PILOT schedulers are mutually exclusive: {', '.join(sorted(schedulers))}")
        if "cd_rl" in self.pilot.enabled_mechanisms:
            if self.evolution_backend != "tensor" or self.pilot.lookahead is None:
                raise ValueError("cd_rl requires tensor routing and a lookahead policy profile")
        if "cd_ql" in self.pilot.enabled_mechanisms:
            if self.evolution_backend != "tensor" or self.evaluation_backend != "tensor" or self.pilot.q_learning is None:
                raise ValueError("cd_ql requires tensor evolution and evaluation and a q_learning policy profile")
        if "ctx_ql" in schedulers:
            if self.evolution_backend != "tensor" or self.evaluation_backend != "tensor" or self.pilot.contextual_q_learning is None:
                raise ValueError("ctx_ql requires tensor evolution and evaluation and a contextual_q_learning policy profile")
        if self.pilot.enabled_mechanisms and self.search_strategy != "pilot_reference":
            raise ValueError("PILOT mechanisms require the pilot_reference strategy")
        if self.pilot.initialization_mode != "legacy" and self.search_strategy != "pilot_reference":
            raise ValueError("PILOT initialization modes require the pilot_reference strategy")
        if self.search_strategy == "pilot_reference":
            cpu = self.evolution_backend == "numpy" and self.devices == ["cpu"] and self.evaluation_backend in {"reference", "compiled_cpu"}
            tensor = self.evolution_backend == "tensor" and self.evaluation_backend == "tensor"
            if not (cpu or tensor):
                raise ValueError("pilot_reference requires NumPy/reference or compiled_cpu on CPU, or tensor evolution and evaluation")
        if self.algorithm_name != "routing_nsga2":
            raise ValueError("routing.algorithm_name must be routing_nsga2")
        if self.evolution_backend not in {"numpy", "tensor"}:
            raise ValueError("routing.evolution_backend must be numpy or tensor")
        if self.evaluation_backend not in {"reference", "compiled_cpu", "tensor"}:
            raise ValueError("routing.evaluation_backend must be reference, compiled_cpu or tensor")
        if (not isinstance(self.devices, list) or not self.devices or len(set(self.devices)) != len(self.devices)
                or any(not isinstance(d, str) or not re.fullmatch(r"cpu|cuda:[0-9]+", d) for d in self.devices)
                or ("cpu" in self.devices and len(self.devices) > 1)):
            raise ValueError("routing.devices requires cpu alone or distinct cuda device names")
        for name in ("seed", "popsize", "max_generations", "max_evaluations", "reference_count", "expansion_interval",
                     "expansion_step", "repair_attempts", "navigation_step_m", "evaluation_batch_size",
                     "gpu_memory_budget_mib", "context_cache_mib", "cpu_threads"):
            value = getattr(self, name)
            minimum = 0 if name in {"seed", "context_cache_mib"} else 1
            if type(value) is not int or value < minimum:
                raise ValueError(f"routing.{name} must be an integer >= {minimum}")
        if self.popsize < 4 or self.max_generations < 1:
            raise ValueError("routing requires popsize >= 4 and at least one generation")
        if isinstance(self.mutation_scale, bool) or not math.isfinite(self.mutation_scale) or not 0 < self.mutation_scale <= 1:
            raise ValueError("routing.mutation_scale must be in (0, 1]")
        if isinstance(self.front_merge_distance_m, bool) or not math.isfinite(self.front_merge_distance_m) or self.front_merge_distance_m < 0:
            raise ValueError("routing.front_merge_distance_m must be a finite number >= 0")
        if (isinstance(self.existing_line_crossing_buffer_m, bool) or not isinstance(self.existing_line_crossing_buffer_m, (int, float))
                or not math.isfinite(self.existing_line_crossing_buffer_m) or self.existing_line_crossing_buffer_m < 0):
            raise ValueError("routing.existing_line_crossing_buffer_m must be a finite number >= 0")


@dataclass(frozen=True)
class RoutingRecoveryConfig:
    steps_m: list[float]
    max_seconds: float
    max_cells_per_scale: int
    max_expansions: int
    max_span_checks: int
    max_route_towers: int

    def __post_init__(self) -> None:
        if not isinstance(self.steps_m, (list, tuple)) or not self.steps_m or any(
            type(step) not in (int, float) or not math.isfinite(step) or step <= 0 for step in self.steps_m
        ):
            raise ValueError("routing_recovery.steps_m requires positive finite grid steps")
        if type(self.max_seconds) not in (int, float) or not math.isfinite(self.max_seconds) or self.max_seconds <= 0:
            raise ValueError("routing_recovery.max_seconds must be finite and positive")
        for name in ("max_cells_per_scale", "max_expansions", "max_span_checks", "max_route_towers"):
            value = getattr(self, name)
            if type(value) is not int or value < 1:
                raise ValueError(f"routing_recovery.{name} must be a positive integer")


@dataclass(frozen=True)
class RoutingGlobalRecoveryConfig:
    """Extra CPU search budget after ordinary initialization recovery is exhausted."""

    enabled: bool
    grid_steps_m: list[float]
    max_seconds: float
    max_grid_cells: int
    max_raster_cells: int
    max_graph_pairs: int
    corridor_band_m: float
    corridor_limit: int
    distinct_distance_m: float
    duplicate_fraction: float
    guidance_strength: float
    lookahead_layers: int
    probe_width: int
    bidirectional: bool
    join_width: int
    local_repair: bool
    local_repair_seconds: float
    max_landings: int
    sampling_windows: list[list[float]]
    sampling_jitter_fraction: float
    nearest_landing_fraction: float
    sampling_seed: int
    heading_bins: int
    max_layer_jump: int
    max_span_checks: int
    max_route_towers: int

    def __post_init__(self):
        def positive(value):
            return type(value) in (int, float) and math.isfinite(value) and value > 0

        if type(self.enabled) is not bool:
            raise ValueError("routing_global_recovery.enabled must be boolean")
        if not positive(self.max_seconds):
            raise ValueError("routing_global_recovery.max_seconds must be positive and finite")
        if not positive(self.corridor_band_m):
            raise ValueError("routing_global_recovery.corridor_band_m must be positive and finite")
        if type(self.corridor_limit) is not int or not 1 <= self.corridor_limit <= 5:
            raise ValueError("routing_global_recovery.corridor_limit must be an integer in [1, 5]")
        if type(self.lookahead_layers) is not int or self.lookahead_layers not in (0, 1, 2):
            raise ValueError("routing_global_recovery.lookahead_layers must be 0, 1 or 2")
        if type(self.probe_width) is not int or self.probe_width < 1:
            raise ValueError("routing_global_recovery.probe_width must be a positive integer")
        if type(self.bidirectional) is not bool:
            raise ValueError("routing_global_recovery.bidirectional must be boolean")
        if type(self.join_width) is not int or not 1 <= self.join_width <= 256:
            raise ValueError("routing_global_recovery.join_width must be an integer in [1, 256]")
        if type(self.local_repair) is not bool or not positive(self.local_repair_seconds):
            raise ValueError("routing_global_recovery requires a boolean local_repair and positive local_repair_seconds")
        if not positive(self.distinct_distance_m) or not positive(self.guidance_strength):
            raise ValueError("routing_global_recovery requires positive separation and guidance strength")
        if not positive(self.duplicate_fraction) or self.duplicate_fraction > 1:
            raise ValueError("routing_global_recovery.duplicate_fraction must be in (0, 1]")
        steps = self.grid_steps_m
        if (not isinstance(steps, list) or not steps or not all(positive(s) for s in steps)
                or any(s != 2 * finer for s, finer in zip(steps, steps[1:]))):
            raise ValueError("routing_global_recovery.grid_steps_m must contain successive positive half-steps")
        windows = self.sampling_windows
        if (not isinstance(windows, list) or not windows
                or not all(isinstance(w, list) and len(w) == 2 and all(positive(v) for v in w) for w in windows)):
            raise ValueError("routing_global_recovery.sampling_windows requires positive radius/step pairs")
        for name in ("max_grid_cells", "max_raster_cells", "max_graph_pairs", "max_landings", "heading_bins",
                     "max_layer_jump", "max_span_checks", "max_route_towers"):
            value = getattr(self, name)
            if type(value) is not int or value < 1:
                raise ValueError(f"routing_global_recovery.{name} must be a positive integer")
        if type(self.sampling_seed) is not int or self.sampling_seed < 0:
            raise ValueError("routing_global_recovery.sampling_seed must be a nonnegative integer")
        for name, limit in (("sampling_jitter_fraction", 0.5), ("nearest_landing_fraction", 1.0)):
            value = getattr(self, name)
            if type(value) not in (float, int) or not 0 <= value <= limit:
                raise ValueError(f"routing_global_recovery.{name} must be in [0, {limit}]")


@dataclass(frozen=True)
class RoutingGeometrySeedConfig:
    enabled: bool
    max_seconds: float
    seconds_per_guide: float
    edge_probes: int
    penalty: float
    noise: float
    graph_nodes: int
    weights: list[list[float]]

    def __post_init__(self):
        def nonnegative(value):
            return type(value) in (float, int) and math.isfinite(value) and value >= 0

        if (type(self.enabled) is not bool or type(self.graph_nodes) is not int or self.graph_nodes < 3
                or type(self.edge_probes) is not int or self.edge_probes < 1
                or not all(nonnegative(v) and v > 0 for v in (self.max_seconds, self.seconds_per_guide))
                or not nonnegative(self.penalty) or not nonnegative(self.noise)):
            raise ValueError("invalid routing_geometry_seed limits")
        if (not isinstance(self.weights, list) or len(self.weights) < 2
                or any(not isinstance(w, list) or len(w) != 4 or not all(map(nonnegative, w))
                       or not math.isclose(sum(w), 1.) for w in self.weights)):
            raise ValueError("routing_geometry_seed.weights requires four unit-sum weights per row")


@dataclass(frozen=True)
class RoutingTubeDecoderConfig:
    half_widths_m: list[float]
    steps_m: list[int]
    max_nodes: int
    guide_points: int
    pocket_radius_m: float
    pocket_nodes: int
    seed: int

    def __post_init__(self):
        if not self.half_widths_m or any(type(w) not in (int, float) or not math.isfinite(w) or w <= 0
                                         for w in self.half_widths_m):
            raise ValueError("tube widths must be positive and finite")
        if not self.steps_m or any(type(s) is not int or s < 1 for s in self.steps_m):
            raise ValueError("tube steps must be positive integers")
        if (sorted(set(self.half_widths_m)) != self.half_widths_m
                or sorted(set(self.steps_m), reverse=True) != self.steps_m):
            raise ValueError("tube widths must increase and sampling steps decrease")
        if (type(self.max_nodes) is not int or self.max_nodes < 3
                or type(self.guide_points) is not int or self.guide_points < 2
                or type(self.pocket_nodes) is not int or self.pocket_nodes < 1
                or type(self.pocket_radius_m) not in (int, float) or not math.isfinite(self.pocket_radius_m)
                or self.pocket_radius_m <= 0
                or type(self.seed) is not int or self.seed < 0):
            raise ValueError("invalid tube sampling limits or seed")


@dataclass(frozen=True)
class RoutingSafeCorridorConfig:
    mode: str
    precheck: str
    max_seconds: float
    precheck_seconds: float
    partition_step_m: int
    cover_step_m: int
    outlet_step_m: int
    prefix_towers: int
    landing_steps_m: list[float]
    max_nodes: int
    max_chains: int
    neighborhood_m: float
    length_tolerance_m: float

    def __post_init__(self):
        if self.mode not in ("off", "expanded", "discrete", "continuous"):
            raise ValueError("invalid routing_safe_corridor.mode")
        if self.precheck not in ("off", "observe", "stop"):
            raise ValueError("invalid routing_safe_corridor.precheck")
        for key in ("max_nodes", "max_chains", "partition_step_m", "cover_step_m", "outlet_step_m", "prefix_towers"):
            if type(getattr(self, key)) is not int or getattr(self, key) < 1:
                raise ValueError(f"routing_safe_corridor.{key} must be a positive integer")
        if not isinstance(self.landing_steps_m, list) or not self.landing_steps_m:
            raise ValueError("routing_safe_corridor.landing_steps_m requires grid steps")
        values = (self.max_seconds, self.precheck_seconds, self.neighborhood_m,
                  self.length_tolerance_m, *self.landing_steps_m)
        if any(type(x) not in (int, float) or not math.isfinite(x) or x <= 0 for x in values):
            raise ValueError("routing_safe_corridor limits and steps must be positive and finite")
        if any(a <= b for a, b in zip(self.landing_steps_m, self.landing_steps_m[1:])):
            raise ValueError("routing_safe_corridor.landing_steps_m must decrease")


@dataclass(frozen=True)
class RoutingReferencesConfig:
    max_seconds: float
    sampling_rounds: int
    max_routes: int
    archive_size: int
    graph_nodes: int
    sample_cells: int
    span_factor: float
    refine_steps_m: list[float]

    def __post_init__(self):
        for key in ("sampling_rounds", "max_routes", "archive_size", "graph_nodes", "sample_cells"):
            if type(getattr(self, key)) is not int or getattr(self, key) <= 0:
                raise ValueError(f"routing_references.{key} must be a positive integer")
        if not isinstance(self.refine_steps_m, list) or not self.refine_steps_m:
            raise ValueError("routing_references.refine_steps_m requires search steps")
        for value in (self.max_seconds, self.span_factor, *self.refine_steps_m):
            if type(value) not in (float, int) or not math.isfinite(value) or value <= 0:
                raise ValueError("routing_references limits must be finite and positive")
        if self.span_factor < 1 or self.graph_nodes > self.sample_cells:
            raise ValueError("invalid routing_references sampling limits")


@dataclass(frozen=True)
class RoutingRelaxationConfig:
    probe_seconds: float
    step_m: float

    def __post_init__(self):
        for value in (self.probe_seconds, self.step_m):
            if type(value) not in (float, int) or not math.isfinite(value) or value <= 0:
                raise ValueError("routing_relaxation limits must be finite and positive")


@dataclass(frozen=True)
class RoutingDetourConfig:
    enabled: bool
    failed_rrt_attempts: int
    max_attempts_per_generation: int
    max_attempts_per_run: int
    max_window_spans: int
    max_seconds_per_attempt: float
    candidate_scan_limit: int

    def __post_init__(self) -> None:
        if type(self.enabled) is not bool:
            raise ValueError("routing_detour.enabled must be boolean")
        for name in ("failed_rrt_attempts", "max_attempts_per_generation", "max_attempts_per_run",
                     "max_window_spans", "candidate_scan_limit"):
            value = getattr(self, name)
            if type(value) is not int or value < 1:
                raise ValueError(f"routing_detour.{name} must be a positive integer")
        seconds = self.max_seconds_per_attempt
        if type(seconds) not in (float, int) or not math.isfinite(seconds) or seconds <= 0:
            raise ValueError("routing_detour.max_seconds_per_attempt must be finite and positive")


@dataclass(frozen=True)
class RoutingResultConfig:
    """结果筛选与精修参数。初始化补搜也使用发布端的曲折系数门槛。"""

    max_tortuosity: float
    checkpoint_segment_candidates: int
    building_clearance_merge_tolerance_m: float
    terrain_range_tolerance_m: float
    terrain_step_m: list[float]
    terrain_directions: int
    terrain_expansion_stages_m: list[list[float]]
    terrain_expansion_directions: int
    terrain_passes: int
    terrain_cache_sites: int
    corridor_max_groups: int
    corridor_sample_points: int
    corridor_similarity_percentile: float
    corridor_similarity_m: float
    corridor_visual_padding_m: float

    def __post_init__(self) -> None:
        tolerance = self.building_clearance_merge_tolerance_m
        if type(tolerance) not in (int, float) or not math.isfinite(tolerance) or tolerance < 0:
            raise ValueError("building clearance merge tolerance must be finite and nonnegative")
        relief = self.terrain_range_tolerance_m
        if type(relief) not in (int, float) or not math.isfinite(relief) or relief < 0:
            raise ValueError("routing_result.terrain_range_tolerance_m must be finite and nonnegative")
        if not isinstance(self.terrain_expansion_stages_m, list):
            raise ValueError("routing_result.terrain_expansion_stages_m requires a list of stages")
        previous = 0.
        for stage in [self.terrain_step_m, *self.terrain_expansion_stages_m]:
            if not isinstance(stage, list) or not stage:
                raise ValueError("each terrain stage requires at least one distance")
            for distance in stage:
                if type(distance) not in (int, float) or not math.isfinite(distance) or distance <= previous:
                    raise ValueError("terrain distances must increase across all stages")
                previous = distance
        for name, minimum in (("checkpoint_segment_candidates", 1), ("terrain_directions", 3), ("terrain_expansion_directions", 3), ("terrain_passes", 1), ("terrain_cache_sites", 0)):
            if type(getattr(self, name)) is not int or getattr(self, name) < minimum:
                raise ValueError(f"routing_result.{name} must be an integer >= {minimum}")
        if isinstance(self.max_tortuosity, bool) or not isinstance(self.max_tortuosity, (int, float)) or not math.isfinite(self.max_tortuosity) or self.max_tortuosity <= 0:
            raise ValueError("routing_result.max_tortuosity must be a finite number > 0")
        if isinstance(self.corridor_max_groups, bool) or not isinstance(self.corridor_max_groups, int) or self.corridor_max_groups < 1:
            raise ValueError("routing_result.corridor_max_groups must be an integer >= 1")
        if isinstance(self.corridor_sample_points, bool) or not isinstance(self.corridor_sample_points, int) or self.corridor_sample_points < 2:
            raise ValueError("routing_result.corridor_sample_points must be an integer >= 2")
        if (isinstance(self.corridor_similarity_percentile, bool)
                or not isinstance(self.corridor_similarity_percentile, (int, float))
                or not math.isfinite(self.corridor_similarity_percentile)
                or not 0 < self.corridor_similarity_percentile <= 1):
            raise ValueError("routing_result.corridor_similarity_percentile must be in (0, 1]")
        if (isinstance(self.corridor_similarity_m, bool) or not isinstance(self.corridor_similarity_m, (int, float))
                or not math.isfinite(self.corridor_similarity_m) or self.corridor_similarity_m <= 0):
            raise ValueError("routing_result.corridor_similarity_m must be a finite number > 0")
        if isinstance(self.corridor_visual_padding_m, bool) or not isinstance(self.corridor_visual_padding_m, (int, float)) or not math.isfinite(self.corridor_visual_padding_m) or self.corridor_visual_padding_m <= 0:
            raise ValueError("routing_result.corridor_visual_padding_m must be a finite number > 0")


@dataclass(frozen=True)
class AlgorithmCommonConfig:
    normalization_samples: int
    normalization_scale_percentile: float
    normalization_seed: int
    weight_grid_step: float
    min_weight: float
    obstacle_penalty_scale: float
    scalarization_eps: float
    weiszfeld_max_iters: int
    weiszfeld_tol: float
    weiszfeld_eps: float


@dataclass(frozen=True)
class MultiStartAdamConfig:
    algorithm_name: str
    seed: int
    starts_per_weight: int
    max_steps: int
    learning_rate: float
    init_eps: float


@dataclass(frozen=True)
class VAELikeMultiheadConfig:
    algorithm_name: str
    training_seed: int
    sampling_seed: int
    hidden_dim: int
    backbone_depth: int
    n_heads: int
    samples_per_head: int
    preference_batch_size: int
    total_steps: int
    learning_rate: float
    sigma_eps: float
    tau_start: float
    tau_end: float
    mu_tau_start: float
    mu_tau_end: float
    mu_weight_start: float
    mu_weight_end: float
    entropy_weight_start: float
    entropy_weight_end: float
    diversity_weight: float
    diversity_bandwidth: float
    max_grad_norm: float
    eval_samples_per_head: int
    checkpoint_interval: int
    validation_preferences_path: Path
    validation_interval: int


@dataclass(frozen=True)
class TowerPricing:
    flat_straight_wan: float
    flat_turn_wan: float
    mountain_straight_wan: float
    mountain_turn_wan: float
    steel_pipe_wan: float
    straight_turn_limit_deg: float
    mountain_slope_deg: float
    icing_elevation_m: float

    def __post_init__(self):
        if any(type(v) not in (int, float) or not math.isfinite(v) for v in vars(self).values()):
            raise ValueError("逐塔计价参数必须为有限数值。")
        if self.steel_pipe_wan < 0:
            raise ValueError("钢管塔单价须非负。")
        if not (0 <= self.flat_straight_wan < self.flat_turn_wan and
                0 <= self.mountain_straight_wan < self.mountain_turn_wan):
            raise ValueError("塔型单价须非负，同地形的转角塔单价须高于直线塔。")
        if not 0 <= self.straight_turn_limit_deg <= 180 or not 0 <= self.mountain_slope_deg <= 90:
            raise ValueError("转角分界须在 0–180° 内，坡度分界须在 0–90° 内。")

    @property
    def unit_prices(self):
        return tuple(map(float, (self.flat_straight_wan, self.flat_turn_wan, self.mountain_straight_wan, self.mountain_turn_wan)))


@dataclass(frozen=True)
class ValleyRule:
    max_slope_deg: float
    max_relief_m: float
    min_area_m2: float
    min_rise_m: float

    def __post_init__(self):
        if any(type(v) not in (int, float) or not math.isfinite(v) or v <= 0 for v in vars(self).values()) or self.max_slope_deg > 90:
            raise ValueError("invalid valley slope, relief, area or rise threshold")


@dataclass(frozen=True)
class RoutingTerrainClassificationConfig:
    coarse_step_m: int
    smooth_sigma_m: float
    valley_step_m: int
    valley_scales_m: list[list[float]]
    relief_factors: list[float]
    default_valley_strength: str
    valley_probe_m: float
    valley_rules: dict[str, ValleyRule]
    foothill_relief_ratio: float
    natural_slope_offset_deg: float
    non_natural_slope_offset_deg: float
    foothill_local_relief_m: float

    def __post_init__(self) -> None:
        if type(self.coarse_step_m) is not int or self.coarse_step_m < 1:
            raise ValueError("routing_terrain_classification.coarse_step_m must be a positive integer")
        if type(self.valley_step_m) is not int or self.valley_step_m < self.coarse_step_m:
            raise ValueError("routing_terrain_classification.valley_step_m must be an integer >= coarse_step_m")
        for name in ("valley_probe_m", "smooth_sigma_m", "foothill_relief_ratio", "natural_slope_offset_deg",
                     "non_natural_slope_offset_deg", "foothill_local_relief_m"):
            value = getattr(self, name)
            positive_only = name in ("valley_probe_m", "smooth_sigma_m", "foothill_relief_ratio")
            if (type(value) not in (int, float) or not math.isfinite(value)
                    or (value <= 0 if positive_only else value < 0)):
                raise ValueError(f"routing_terrain_classification.{name} has an invalid numeric value")
        if (not self.relief_factors or self.relief_factors[0] != 1 or
                not all(type(v) in (float, int) and math.isfinite(v) for v in self.relief_factors)
                or self.relief_factors != sorted(set(self.relief_factors))):
            raise ValueError("relief factors must increase from one")
        levels = ("conservative", "standard", "enhanced")
        if set(self.valley_rules) != set(levels):
            raise ValueError("expected the three valley profiles")
        rules = {k: v if isinstance(v, ValleyRule) else ValleyRule(**v) for k, v in self.valley_rules.items()}
        object.__setattr__(self, "valley_rules", rules)
        for a, b in zip(levels, levels[1:]):
            left, right = rules[a], rules[b]
            if (left.max_slope_deg > right.max_slope_deg or left.max_relief_m > right.max_relief_m
                    or left.min_area_m2 < right.min_area_m2 or left.min_rise_m < right.min_rise_m):
                raise ValueError("stronger valley profiles must not tighten thresholds")
        if self.default_valley_strength not in ("off", *levels):
            raise ValueError("unknown valley strength")
        if self.foothill_relief_ratio < 1.0:
            raise ValueError("routing_terrain_classification.foothill_relief_ratio must be >= 1.0")
        if (not isinstance(self.valley_scales_m, list) or not self.valley_scales_m
                or any(not isinstance(pair, list) or len(pair) != 2
                       or any(type(v) not in (int, float) or not math.isfinite(v) or v <= 0 for v in pair)
                       for pair in self.valley_scales_m)):
            raise ValueError("routing_terrain_classification.valley_scales_m requires positive [radius_m, relief_m] pairs")


@dataclass(frozen=True)
class RoutingConstraintsConfig:
    max_span_m: float
    tower_radius_m: float
    max_turn_deg: float
    road_setback_m: float
    highway_setback_m: float
    water_setback_m: float
    parallel_line_clearance_m: float
    parallel_line_angle_deg: float
    checkpoint_min_line_distance_m: float

    def __post_init__(self) -> None:
        for name in self.__dataclass_fields__:
            value = getattr(self, name)
            if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
                raise ValueError(f"routing_constraints.{name} must be finite and nonnegative")
        if self.parallel_line_angle_deg > 90:
            raise ValueError("parallel_line_angle_deg must be in [0, 90]")
        if self.max_span_m == 0 or self.tower_radius_m == 0 or self.max_turn_deg > 180 or self.checkpoint_min_line_distance_m == 0:
            raise ValueError("routing_constraints requires positive span/radius/checkpoint distance and turn <= 180")


@dataclass(frozen=True)
class ProjectConfig:
    routing_engineering: RoutingEngineeringDefaults
    default_scene: str
    data: DataConfig
    modeling: ModelingConfig
    common: AlgorithmCommonConfig
    cma_es: CMAESConfig
    guided_search: GuidedSearchConfig
    routing: RoutingConfig
    routing_tower_pricing: TowerPricing
    routing_terrain_classification: RoutingTerrainClassificationConfig
    routing_constraints: RoutingConstraintsConfig
    routing_building_clearance_target_m: float | None
    routing_building_clearance_filter_m: float | None
    routing_recovery: RoutingRecoveryConfig
    routing_global_recovery: RoutingGlobalRecoveryConfig
    routing_geometry_seed: RoutingGeometrySeedConfig
    routing_tube_decoder: RoutingTubeDecoderConfig
    routing_safe_corridor: RoutingSafeCorridorConfig
    routing_references: RoutingReferencesConfig
    routing_relaxation: RoutingRelaxationConfig
    routing_detour: RoutingDetourConfig
    routing_result: RoutingResultConfig
    multistart_adam: MultiStartAdamConfig
    vae_like_multihead: VAELikeMultiheadConfig
    experiment_name: str
    routing_quick_generations: int


def _to_path(value: str | Path) -> Path:
    return value if isinstance(value, Path) else Path(value)


def load_project_config(path: str | Path) -> ProjectConfig:
    cfg_path = _to_path(path)
    if not cfg_path.exists():
        raise FileNotFoundError(cfg_path)
    raw = json.loads(cfg_path.read_text(encoding="utf-8-sig"))
    expected = {field.name for field in fields(ProjectConfig)}
    if not isinstance(raw, dict) or set(raw) != expected:
        actual = set(raw) if isinstance(raw, dict) else set()
        raise ValueError(f"project config fields mismatch: missing={sorted(expected - actual)}, extra={sorted(actual - expected)}")
    scene_name = raw["default_scene"]
    if not isinstance(scene_name,str) or not scene_name.strip() or scene_name in {".",".."} or "/" in scene_name or "\\" in scene_name:
        raise ValueError("default_scene must be a single scene name")
    data_raw = dict(raw["data"])
    data_raw["building_clusters"] = BuildingClusterConfig(**data_raw["building_clusters"])
    if "display_max_size_px" in data_raw and (
        type(data_raw["display_max_size_px"]) is not int or data_raw["display_max_size_px"] <= 0
    ):
        raise ValueError("data.display_max_size_px must be a positive integer")
    grid = data_raw.get("target_grid")
    if not isinstance(grid, dict) or set(grid) != {"crs", "transform", "width", "height"}:
        raise ValueError("data.target_grid must explicitly contain crs, transform, width and height")
    if not re.fullmatch(r"EPSG:(326|327)(0[1-9]|[1-5][0-9]|60)", str(grid["crs"])):
        raise ValueError("data.target_grid must use WGS84 UTM")
    transform = grid["transform"]
    if not isinstance(transform, list) or len(transform) != 6 or not all(type(v) in (int,float) and math.isfinite(v) for v in transform):
        raise ValueError("data.target_grid transform must contain six finite numbers")
    if transform[:2] != [1,0] or transform[3:5] != [0,-1]:
        raise ValueError("data.target_grid must be an unrotated 1 m grid")
    if any(type(grid[key]) is not int or grid[key] <= 0 for key in ("width", "height")):
        raise ValueError("data.target_grid dimensions must be positive integers")
    for key in ("dem_path", "landuse_path", "osm_roads_path", "reference_geotiff_path", "output_dir"):
        data_raw[key] = Path(data_raw[key])
    data_raw["obstacle_classes"] = tuple(int(x) for x in data_raw["obstacle_classes"])
    data_raw["road_import_excluded_classes"] = tuple(data_raw["road_import_excluded_classes"])
    vae_raw = dict(raw["vae_like_multihead"])
    vae_raw["validation_preferences_path"] = Path(vae_raw["validation_preferences_path"])
    modeling = ModelingConfig(**raw["modeling"])
    if not re.fullmatch(CUDA_DEVICE_PATTERN, modeling.device):
        raise ValueError(f"modeling.device must be cuda or cuda:<index>, got {modeling.device!r}")
    if raw["routing"].get("flow_matching") is None:
        raise ValueError("project routing.flow_matching requires a policy profile")
    for field in ("routing_building_clearance_target_m", "routing_building_clearance_filter_m"):
        value = raw[field]
        if value is not None and (type(value) not in (int, float) or not math.isfinite(value) or value <= 0):
            raise ValueError(f"{field} must be null or a finite positive number")
    if raw["routing_building_clearance_target_m"] is not None and raw["routing_building_clearance_filter_m"] is not None:
        raise ValueError("routing building clearance modes are mutually exclusive")
    quick = raw["routing_quick_generations"]
    if type(quick) is not int or not 1 <= quick < raw["routing"]["max_generations"]:
        raise ValueError("routing_quick_generations must be positive and below the default generation count")
    return ProjectConfig(
        routing_engineering=RoutingEngineeringDefaults(**raw['routing_engineering']),
        routing_quick_generations=quick,
        default_scene=raw["default_scene"],
        data=DataConfig(**data_raw),
        modeling=modeling,
        common=AlgorithmCommonConfig(**raw["common"]),
        cma_es=CMAESConfig(**raw["cma_es"]),
        guided_search=GuidedSearchConfig(**raw["guided_search"]),
        routing=RoutingConfig(**raw["routing"]),
        routing_tower_pricing=TowerPricing(**raw["routing_tower_pricing"]),
        routing_terrain_classification=RoutingTerrainClassificationConfig(**raw["routing_terrain_classification"]),
        routing_constraints=RoutingConstraintsConfig(**raw["routing_constraints"]),
        routing_building_clearance_target_m=raw["routing_building_clearance_target_m"],
        routing_building_clearance_filter_m=raw["routing_building_clearance_filter_m"],
        routing_recovery=RoutingRecoveryConfig(**raw["routing_recovery"]),
        routing_global_recovery=RoutingGlobalRecoveryConfig(**raw["routing_global_recovery"]),
        routing_geometry_seed=RoutingGeometrySeedConfig(**raw["routing_geometry_seed"]),
        routing_tube_decoder=RoutingTubeDecoderConfig(**raw["routing_tube_decoder"]),
        routing_safe_corridor=RoutingSafeCorridorConfig(**raw["routing_safe_corridor"]),
        routing_references=RoutingReferencesConfig(**raw["routing_references"]),
        routing_relaxation=RoutingRelaxationConfig(**raw["routing_relaxation"]),
        routing_detour=RoutingDetourConfig(**raw["routing_detour"]),
        routing_result=RoutingResultConfig(**raw["routing_result"]),
        multistart_adam=MultiStartAdamConfig(**raw["multistart_adam"]),
        vae_like_multihead=VAELikeMultiheadConfig(**vae_raw),
        experiment_name=raw["experiment_name"],
    )


@lru_cache(maxsize=1)
def load_default_config() -> ProjectConfig:
    """表单默认值、助手说明和测试共用的那一份默认参数。"""

    return load_project_config(DEFAULT_CONFIG_PATH)


def save_config(config: ProjectConfig, path: str | Path) -> None:
    out = _to_path(path)
    out.parent.mkdir(parents=True, exist_ok=True)

    def convert(obj: Any) -> Any:
        if isinstance(obj, Path):
            return str(obj)
        if isinstance(obj, tuple):
            return list(obj)
        if isinstance(obj, dict):
            return {k: convert(v) for k, v in obj.items()}
        if isinstance(obj, list):
            return [convert(v) for v in obj]
        return obj

    out.write_text(json.dumps(convert(asdict(config)), indent=2), encoding="utf-8")


def validate_cuda_device(device: str) -> torch.device:
    import torch

    if not re.fullmatch(CUDA_DEVICE_PATTERN, device):
        raise ValueError(f"device must be cuda or cuda:<index>, got {device!r}")
    if not torch.cuda.is_available():
        raise RuntimeError("CUDA is required but torch.cuda.is_available() is False")
    if torch.cuda.device_count() < 1:
        raise RuntimeError("CUDA is required but no CUDA devices are visible")
    return torch.device(device)


def resolve_guided_search_device(device: str = "auto") -> torch.device:
    """Prefer CUDA for guided search, using CPU when CUDA is unavailable."""
    import torch

    if not re.fullmatch(GUIDED_SEARCH_DEVICE_PATTERN, device):
        raise ValueError(f"guided search device must be auto, cpu, or cuda[:index], got {device!r}")
    if device == "cpu":
        return torch.device("cpu")
    target = torch.device("cuda" if device == "auto" else device)
    if not torch.cuda.is_available() or torch.cuda.device_count() == 0:
        return torch.device("cpu")
    if target.index is not None and target.index >= torch.cuda.device_count():
        raise ValueError(f"CUDA device index is out of range: {target.index}")
    return target
