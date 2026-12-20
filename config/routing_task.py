"""Routing task schemas shared by plugins, CLI and experiments."""

from copy import deepcopy
from dataclasses import asdict, fields
from typing import Annotated, Literal, get_type_hints

from config.routing_engineering import IcingCostMultipliers, SceneTerrainSettings, TerrainOptions, validate_icing_amounts, validate_icing_thresholds

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, create_model, model_serializer, model_validator

from config.power_line_exclusions import PowerLineExclusion
from config.project_config import (PilotRoutingConfig, RoutingConfig, RoutingFlowMatchingConfig, TowerPricing,
                                   load_default_config, parse_pilot_config)

_DEFAULTS = load_default_config()
_TYPES = get_type_hints(RoutingConfig)
FAVORITE_LINE_PREFIX = "favorite-route:"


def _pilot_parameters(value):
    # Saved tasks predate newly added research parameters; resolve them from JSON.
    if isinstance(value, dict):
        missing_initialization_mode = "initialization_mode" not in value
        defaults = asdict(_DEFAULTS.routing.pilot)
        value = {**defaults, **value}
        if missing_initialization_mode:
            # Historical pilot tasks used the legacy reference initializer.
            value["initialization_mode"] = "legacy"
        if isinstance(value.get("core"), dict):
            value["core"] = {**defaults["core"], **value["core"]}
            value["core"].pop("smooth_margin", None)  # Only historical searches targeted cumulative turn.
    return parse_pilot_config(value)


def _migrate_saved_parameters(cls, value):
    if not isinstance(value, dict):
        return value
    if "max_generations" not in value:
        evaluations, population = value.get("max_evaluations"), value.get("popsize")
        if type(evaluations) is int and type(population) is int and population > 0:
            value = {**value, "max_generations": -(-evaluations // population)}
    saved_backends = {"evolution_backend", "evaluation_backend"} <= value.keys()
    earliest_format = value.get("algorithm_name") == "routing_nsga2" and "popsize" in value
    if ("max_evaluations" in value and (saved_backends or earliest_format)
            and "search_strategy" not in value and "pilot" not in value):
        value = {"evolution_backend": "numpy", "evaluation_backend": "reference",
                 "devices": ["cpu"], **value, "search_strategy": "standard"}
    if ("devices" not in value and value.get("evolution_backend") == "numpy"
            and value.get("evaluation_backend") in ("reference", "compiled_cpu")):
        value = {**value, "devices": ["cpu"]}
    if "cpu_threads" not in value:
        value = {**value, "cpu_threads": _DEFAULTS.routing.cpu_threads}
    if value.get("search_strategy") == "standard" and "pilot" not in value:
        value = {**value, "pilot": {**asdict(_DEFAULTS.routing.pilot),
                                   "enabled_mechanisms": [], "initialization_mode": "legacy"}}
    elif (value.get("evolution_backend", _DEFAULTS.routing.evolution_backend) != "tensor"
          or value.get("evaluation_backend", _DEFAULTS.routing.evaluation_backend) != "tensor"):
        pilot = value.get("pilot", {})
        if isinstance(pilot, dict) and "enabled_mechanisms" not in pilot:
            defaults = _DEFAULTS.routing.pilot.without_tensor_schedulers()
            value = {**value, "pilot": {**pilot, "enabled_mechanisms": defaults.enabled_mechanisms}
                     if "pilot" in value else defaults}
    return value


def _validate_parameters(self):
    RoutingConfig(**self.model_dump())
    return self


def _flow_parameters(value):
    if isinstance(value, dict):
        defaults = asdict(_DEFAULTS.routing.flow_matching)
        unknown = value.keys() - defaults.keys()
        if unknown:
            raise ValueError(f"unknown routing.flow_matching fields: {sorted(unknown)}")
        return RoutingFlowMatchingConfig(**{**defaults, **value})
    return value


_TYPES["flow_matching"] = Annotated[RoutingFlowMatchingConfig, BeforeValidator(_flow_parameters)]
_TYPES["pilot"] = Annotated[PilotRoutingConfig, BeforeValidator(_pilot_parameters)]
RoutingParameters = create_model("RoutingParameters", __config__=ConfigDict(extra="forbid", strict=True), __validators__={
    "_migrate_saved_parameters": model_validator(mode="before")(_migrate_saved_parameters),
    "_validate_parameters": model_validator(mode="after")(_validate_parameters),
}, **{
    field.name: (_TYPES[field.name], Field(default=getattr(_DEFAULTS.routing, field.name)))
    for field in fields(RoutingConfig)
})


def new_routing_task(config: dict, inventory: dict) -> dict:
    """Resolve omitted resources once, when creating a new task on this worker."""
    algorithm = config.get("algorithm", {})
    if not isinstance(algorithm, dict):
        raise ValueError("选线算法配置须为对象。")
    parsed = RoutingParameters.model_validate({"devices": ["cpu"], **algorithm})
    resources = {}
    if "devices" not in algorithm:
        gpus = inventory["gpus"] if inventory["cuda"] else []
        tensor = parsed.evolution_backend == "tensor" and parsed.evaluation_backend == "tensor"
        resources["devices"] = [f"cuda:{gpus[0]['index']}" if tensor and gpus else "cpu"]
    if "cpu_threads" not in algorithm:
        resources["cpu_threads"] = min(parsed.cpu_threads, inventory["available_cpus"])
    return {**config, "algorithm": {**algorithm, **resources}}


def _voltage_engineering_fields(config: dict, scene_settings: dict | None = None) -> dict:
    defaults = _DEFAULTS.routing_engineering
    voltage = config.get("voltage_kv")
    if type(voltage) is not int or str(voltage) not in defaults.profiles:
        raise ValueError("请明确选择规划线路电压等级（110 或 220 kV）。")
    if config.get("engineering_rules_version", defaults.rules_version) != defaults.rules_version:
        raise ValueError("新选线任务须使用当前工程规则。")
    settings = scene_settings or {}
    period = config.get("icing_return_period_years", settings.get("icing_return_period_years"))
    if type(period) is not int or period not in (30, 50, 100):
        raise ValueError("请明确选择覆冰重现期（30、50 或 100 年）。")
    profile = settings.get("profiles", defaults.profiles)[str(voltage)]
    return {**asdict(_DEFAULTS.routing_tower_pricing), **profile, **config, "engineering_rules_version": defaults.rules_version,
            "icing_return_period_years": period, "icing_map_version": defaults.icing_map_version,
            "icing_thresholds_m": deepcopy(defaults.icing_thresholds_m)}


def resolve_new_engineering(config: dict, scene_settings: dict | None = None) -> dict:
    """Freeze the server's current ice rates for a new run or an explicit case upgrade."""
    resolved = _voltage_engineering_fields(config, scene_settings)
    tables = (scene_settings or {}).get("icing_cost_multipliers", _DEFAULTS.routing_engineering.icing_cost_multipliers)
    resolved["icing_cost_multipliers"] = deepcopy(tables[str(resolved["voltage_kv"])])
    if "terrain_classification_mode" not in resolved:
        resolved["terrain_classification_mode"] = "dem_semantic_fusion"
    if resolved["terrain_classification_mode"] == "dem_semantic_fusion":
        terrain = (scene_settings or {}).get("terrain") or SceneTerrainSettings.defaults().model_dump()
        if "mountain_slope_deg" not in config:
            resolved["mountain_slope_deg"] = terrain["mountain_slope_deg"]
        options = resolved.get("terrain_options")
        if options is None:
            options = terrain["terrain_options"]
        resolved["terrain_options"] = TerrainOptions.model_validate(options).current().model_dump()
    return resolved


class ConnectionPoint(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    lng: float = Field(ge=-180, le=180, title="经度")
    lat: float = Field(ge=-90, le=90, title="纬度")


class CheckpointSpan(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    entry: ConnectionPoint = Field(title="卡口入口塔")
    exit: ConnectionPoint = Field(title="卡口出口塔")

    @model_validator(mode="after")
    def distinct_towers(self):
        if self.entry == self.exit:
            raise ValueError("卡口两基固定塔不能重合。")
        return self


class ExistingPowerLine(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    id: str = Field(min_length=1, title="既有线路编号")
    points: list[tuple[float, float]] = Field(min_length=2, title="局部米坐标顶点")

    @model_validator(mode="after")
    def segments(self):
        import numpy as np
        points = np.asarray(self.points, dtype=float)
        if points.ndim != 2 or points.shape[1] != 2 or not np.isfinite(points).all():
            raise ValueError("existing power line requires finite [x, y] vertices")
        if np.any(np.linalg.norm(np.diff(points, axis=0), axis=1) <= 0):
            raise ValueError("existing power line has a zero-length segment")
        return self


class PowerLinePin(BaseModel):
    model_config = ConfigDict(extra="forbid")
    frame_id: str = Field(pattern=r"^[0-9a-f]{64}$")
    versions: dict[Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")], Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]]
    line_source: str | None
    exclusions: list[PowerLineExclusion] = Field(default_factory=list)

    @model_serializer(mode="wrap")
    def serialize_pin(self, serialize):
        data = serialize(self)
        if not self.exclusions:
            data.pop("exclusions", None)  # Preserve the wire format of existing task snapshots.
        return data

    @model_validator(mode="after")
    def known_source(self):
        if not self.versions or (self.line_source is not None and self.line_source not in self.versions):
            raise ValueError("电力线任务版本与所选来源不一致")
        if any(self.versions.get(rule.dataset_id) != rule.version for rule in self.exclusions):
            raise ValueError("场景排除与电力线任务版本不一致")
        return self


class BuildingClusterZone(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    id: str = Field(pattern=r"^[0-9a-f]{16}$")
    rings: list[list[tuple[float, float]]] = Field(min_length=1)
    area_m2: float = Field(gt=0)
    patches: int = Field(ge=2)
    coverage: float = Field(gt=0, le=1)

    def polygon(self):
        from shapely.geometry import Polygon
        return Polygon(self.rings[0], self.rings[1:])

    @model_validator(mode="after")
    def valid_polygon(self):
        polygon = self.polygon()
        if not polygon.is_valid or polygon.area <= 0:
            raise ValueError("楼群边界必须为面积大于零的有效多边形。")
        return self


class BuildingClusterPin(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    source: dict[str, str | None]
    parameters: dict[str, float | int]
    zones: list[BuildingClusterZone] = Field(min_length=1)


class RoutingRelaxation(BaseModel):
    """Search the largest common cap on highrise and road setbacks at which a quick probe connects.

    The worker records the source task's values here and writes the cap it used into the two setback fields.
    """
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    source_experiment_id: str = Field(min_length=1)
    original_highrise_clearance_m: float | None = Field(default=None, ge=0, strict=True)
    original_road_setback_m: float | None = Field(default=None, ge=0, strict=True)


class RoutingRunConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    engineering_rules_version: Literal[0, 1] = 0
    voltage_kv: Literal[110, 220] | None = None
    icing_return_period_years: Literal[30, 50, 100] | None = None
    icing_map_version: str | None = None
    icing_thresholds_m: dict[str, dict[str, list[Annotated[float, Field(strict=True)]]]] | None = None
    icing_cost_multipliers: IcingCostMultipliers | None = None
    highrise_clearance_m: float = Field(default=0, ge=0, strict=True)
    scene_name: str = Field(default=_DEFAULTS.default_scene, min_length=1, title="场景")
    experiment_name: str = Field(min_length=1, title="实验名称")
    overwrite_existing: bool = False
    start: ConnectionPoint
    end: ConnectionPoint
    checkpoint: CheckpointSpan | None = Field(default=None, title="长线路卡口（固定两基相邻塔）")
    max_span_m: float = Field(default=_DEFAULTS.routing_constraints.max_span_m, gt=0, strict=True, title="最大档距（m）")
    tower_radius_m: float = Field(default=_DEFAULTS.routing_constraints.tower_radius_m, gt=0, strict=True, title="塔基控制半径（m）")
    max_turn_deg: float = Field(default=_DEFAULTS.routing_constraints.max_turn_deg, ge=0, le=180, strict=True, title="最大允许转角（°）")
    building_clearance_target_m: float | None = Field(default=_DEFAULTS.routing_building_clearance_target_m,
        gt=0, strict=True, title="建筑期望退距（m）")
    building_clearance_filter_m: float | None = Field(default=_DEFAULTS.routing_building_clearance_filter_m,
        gt=0, strict=True, title="搜索后的建筑净距门槛（m）")
    road_setback_m: float = Field(default=_DEFAULTS.routing_constraints.road_setback_m, ge=0, title="普通道路控制距离（m）")
    highway_setback_m: float = Field(default=_DEFAULTS.routing_constraints.highway_setback_m, ge=0, title="高速及匝道控制距离（m）")
    water_setback_m: float = Field(default=_DEFAULTS.routing_constraints.water_setback_m, ge=0, strict=True, title="塔基外缘距水体（m）")
    parallel_line_clearance_m: float = Field(default=_DEFAULTS.routing_constraints.parallel_line_clearance_m, ge=0, allow_inf_nan=False, strict=True, title="既有线路并行退距（m）")
    parallel_line_angle_deg: float = Field(default=_DEFAULTS.routing_constraints.parallel_line_angle_deg, ge=0, le=90, strict=True, title="并行判定夹角（°）")
    flat_straight_wan: float = Field(default=_DEFAULTS.routing_tower_pricing.flat_straight_wan, strict=True, title="平地直线塔（万元/基）")
    flat_turn_wan: float = Field(default=_DEFAULTS.routing_tower_pricing.flat_turn_wan, strict=True, title="平地转角塔（万元/基）")
    mountain_straight_wan: float = Field(default=_DEFAULTS.routing_tower_pricing.mountain_straight_wan, strict=True, title="山地直线塔（万元/基）")
    mountain_turn_wan: float = Field(default=_DEFAULTS.routing_tower_pricing.mountain_turn_wan, strict=True, title="山地转角塔（万元/基）")
    steel_pipe_wan: float = Field(default=_DEFAULTS.routing_tower_pricing.steel_pipe_wan, ge=0, strict=True, title="钢管塔（万元/基）")
    straight_turn_limit_deg: float = Field(default=_DEFAULTS.routing_tower_pricing.straight_turn_limit_deg, strict=True, title="直线塔转角分界（°）")
    mountain_slope_deg: float = Field(default=_DEFAULTS.routing_tower_pricing.mountain_slope_deg, strict=True, title="山地坡度分界（°）")
    terrain_options: TerrainOptions | None = None
    terrain_classification_mode: Literal["disk_max_slope", "dem_semantic_fusion"] = "disk_max_slope"
    icing_elevation_m: float = Field(default=_DEFAULTS.routing_tower_pricing.icing_elevation_m, strict=True, title="覆冰海拔分界（m）")
    algorithm: RoutingParameters = Field(default_factory=RoutingParameters, title="算法配置")
    no_tower_zones: list[list[tuple[float, float]]] = Field(default_factory=list, title="禁止落塔区域（局部米坐标）")
    no_cross_zones: list[list[tuple[float, float]]] = Field(default_factory=list, title="禁止跨越区域（局部米坐标）")
    building_cluster_zones: BuildingClusterPin | None = Field(default=None, title="已确认楼群禁跨区")
    shared_power_lines: PowerLinePin | None = Field(default=None, title="共享电力线版本")
    existing_power_lines: list[ExistingPowerLine] = Field(default_factory=list, title="既有输电线路（局部米坐标）")
    existing_line_crossing_buffer_m: float = Field(
        default=_DEFAULTS.routing.existing_line_crossing_buffer_m, ge=0, strict=True,
        title="既有线路跨越影响距离（m）")
    relaxation: RoutingRelaxation | None = Field(default=None, title="楼群与道路退距联合放宽探索")

    @model_validator(mode="before")
    @classmethod
    def resolve_versioned_profile(cls, value):
        if not isinstance(value, dict):
            return value
        if value.get("voltage_kv") is None and not value.get("engineering_rules_version"):
            if any(value.get(k) is not None for k in ("icing_return_period_years", "icing_map_version", "icing_thresholds_m", "icing_cost_multipliers")) or value.get("highrise_clearance_m", 0) != 0:
                raise ValueError("新版工程参数须指定规划电压。")
            return value
        resolved = _voltage_engineering_fields(value)
        # A worker reads the table frozen at submission, including after a defaults update.
        for key in ("icing_map_version", "icing_thresholds_m"):
            if key in value:
                resolved[key] = value[key]
        if not resolved["icing_map_version"]:
            raise ValueError("缺少覆冰分区图版本。")
        validate_icing_thresholds(resolved["icing_thresholds_m"])
        return resolved

    @model_serializer(mode="wrap")
    def historical_wire_format(self, serialize):
        data = serialize(self)
        if self.icing_cost_multipliers is None:
            data.pop("icing_cost_multipliers", None)  # Preserve historical evaluation digests.
        if self.terrain_options is None:
            data.pop("terrain_options", None)
        if self.terrain_classification_mode == "disk_max_slope":
            data.pop("terrain_classification_mode", None)
        if self.checkpoint is None:
            data.pop("checkpoint", None)
        if self.relaxation is None:
            data.pop("relaxation", None)
        if self.engineering_rules_version == 0:
            for key in ("engineering_rules_version", "voltage_kv", "highrise_clearance_m",
                        "icing_return_period_years", "icing_map_version", "icing_thresholds_m"):
                data.pop(key, None)
        return data

    @property
    def power_line_reach_m(self) -> float:
        return max(self.tower_radius_m, self.existing_line_crossing_buffer_m, self.parallel_line_clearance_m)

    @property
    def tower_pricing(self) -> TowerPricing:
        return TowerPricing(**{f.name: getattr(self, f.name) for f in fields(TowerPricing)})

    @model_validator(mode="after")
    def validate_task(self):
        if self.terrain_options is not None and self.terrain_classification_mode != "dem_semantic_fusion":
            raise ValueError("仅融合地形计价支持谷地和周边高差设置。")
        pricing = self.tower_pricing  # Validate the four prices and angular thresholds together.
        if self.icing_cost_multipliers is not None:
            prices = {kind: getattr(pricing, f"{kind}_wan") for kind in self.icing_cost_multipliers}
            validate_icing_amounts(self.icing_cost_multipliers, prices)
        for value in (self.scene_name, self.experiment_name):
            if value.strip() in {"", ".", ".."} or "/" in value or "\\" in value:
                raise ValueError("scene and experiment names must be single directory names")
        if self.building_clearance_target_m is not None and self.building_clearance_filter_m is not None:
            raise ValueError("建筑净距只能选择搜索目标或搜索后筛选中的一项。")
        if self.start == self.end:
            raise ValueError("start and end must be different connection points")
        if self.checkpoint is not None and any(
            point in (self.start, self.end) for point in (self.checkpoint.entry, self.checkpoint.exit)
        ):
            raise ValueError("卡口两基固定塔不能与起终点重合。")
        from shapely.geometry import Polygon
        for ring in [*self.no_tower_zones, *self.no_cross_zones]:
            if len(ring) < 3:
                raise ValueError("region requires at least three points")
            polygon = Polygon(ring)
            if not polygon.is_valid or polygon.area <= 0:
                raise ValueError("region must be a valid polygon with positive area")
        identities = [line.id for line in self.existing_power_lines]
        if len(identities) != len(set(identities)):
            raise ValueError("existing power line ids must be unique")
        if self.relaxation is not None:
            if self.checkpoint is not None:
                raise ValueError("放宽探索暂不支持长线路卡口任务。")
            if not max(self.relaxation_originals):
                raise ValueError("楼群退距和道路退距都为 0，没有可放宽的距离。")
        return self

    @property
    def relaxation_originals(self) -> tuple[float, float]:
        """Source (highrise_clearance_m, road_setback_m); a replayed relaxed task keeps its recorded originals."""
        r = self.relaxation
        highrise = r.original_highrise_clearance_m if r and r.original_highrise_clearance_m is not None else self.highrise_clearance_m
        road = r.original_road_setback_m if r and r.original_road_setback_m is not None else self.road_setback_m
        return highrise, road


