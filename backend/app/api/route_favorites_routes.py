from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, StrictBool, TypeAdapter, ValidationError, field_validator, model_validator

from backend.app.api.favorites_routes import _validate_scene, _writable_scene
from backend.app.infrastructure.route_favorites import scene_routing_frame
from experiments.route_favorite_snapshot import archived_favorite_snapshots, favorite_snapshot, same_favorite_points
from config.routing_task import CheckpointSpan, RoutingRelaxation
from config.routing_engineering import IcingCostMultipliers, TerrainOptions, validate_icing_thresholds
from plugins.routing_reevaluation_plugin import SubmittedPoint

router = APIRouter(prefix="/api/v1/scenes/{scene_id}/route-favorites", tags=["route-favorites"])


class GeographicPoint(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lng: float = Field(ge=-180, le=180, allow_inf_nan=False)
    lat: float = Field(ge=-90, le=90, allow_inf_nan=False)


class FavoriteSpan(BaseModel):
    model_config = ConfigDict(extra="allow", allow_inf_nan=False)
    __pydantic_extra__: dict[str, float | None]
    highrise_clearance: dict[str, float | str] | None = None
    checkpoint_exempt: bool | None = None


class FavoriteRouteReport(BaseModel):
    # Report extensions (terrain refinement, building clearances, crossing locations) retain their stored precision.
    model_config = ConfigDict(extra="allow", allow_inf_nan=False)
    id: str = Field(min_length=1)
    number: int | None = Field(default=None, ge=1)
    is_feasible: StrictBool
    is_pareto: StrictBool
    objectives: dict[str, float | None]
    points: list[SubmittedPoint] = Field(min_length=2)
    violations: dict[str, float | None] = Field(default_factory=dict)
    spans: list[FavoriteSpan] = Field(default_factory=list)
    turns_deg: list[float | None] = Field(default_factory=list)
    tower_slopes_deg: list[float | None] = Field(default_factory=list)
    tower_ranges_m: list[float | None] | None = None
    max_turn_deg: float | None = None
    max_turn_tower: int | None = None
    min_building_clearance_m: float | None = None
    existing_line_crossing_length_m: float | None = None
    existing_line_crossing_count: int | None = None

    @model_validator(mode="after")
    def core_metrics(self):
        first = "tower_investment_wan" if "tower_investment_wan" in self.objectives else "tower_count"
        if self.is_feasible and any(self.objectives.get(key) is None for key in (first, "length_3d_m", "crossing_3d_m")):
            raise ValueError("可行线路的工程报告缺少目标值。")
        return self


class FavoriteSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    report: FavoriteRouteReport
    parameters: dict[str, float | str | CheckpointSpan | TerrainOptions | RoutingRelaxation | IcingCostMultipliers | dict[str, dict[str, list[float]]] | None] = Field(default_factory=dict)
    data_version: dict[str, str | None] = Field(default_factory=dict)


    @field_validator("parameters")
    @classmethod
    def check_parameter_types(cls, parameters):
        if parameters.get("terrain_options") is not None and parameters.get("terrain_classification_mode") != "dem_semantic_fusion":
            raise ValueError("收藏线路的地形设置需要融合判定口径。")
        for key, value in parameters.items():
            if value is None:
                continue
            if key == "checkpoint":
                if not isinstance(value, CheckpointSpan):
                    raise ValueError("收藏卡口必须包含入口塔和出口塔。")
            elif key == "relaxation":
                if not isinstance(value, RoutingRelaxation):
                    raise ValueError("收藏线路的放宽条件记录无效。")
            elif key == "terrain_options":
                if not isinstance(value, TerrainOptions):
                    raise ValueError("收藏线路的地形参数无效。")
            elif key == "terrain_classification_mode":
                if value not in ("disk_max_slope", "dem_semantic_fusion"):
                    raise ValueError("收藏线路的山地判定口径无效。")
            elif key == "icing_thresholds_m":
                validate_icing_thresholds(value)
            elif key == "icing_cost_multipliers":
                TypeAdapter(IcingCostMultipliers).validate_python(value)
            elif key == "icing_map_version":
                if not isinstance(value, str) or not value:
                    raise ValueError("覆冰分区图版必须为非空字符串。")
            elif not isinstance(value, float):
                raise ValueError(f"收藏工程参数 {key} 需要数值。")
        return parameters


class RouteFavoriteCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    points: list[GeographicPoint] = Field(min_length=2)
    experiment_id: str | None = None
    route_id: str | None = None
    geometry_hash: str | None = None
    snapshot: FavoriteSnapshot | None = None

    @model_validator(mode="after")
    def distinct_neighbors(self):
        if any(a == b for a, b in zip(self.points, self.points[1:])):
            raise ValueError("线路连续顶点不能重合")
        if (self.experiment_id is None) != (self.route_id is None):
            raise ValueError("收藏来源需要同时提供实验和线路。")
        return self


class RouteFavoriteInfo(BaseModel):
    id: str
    scene_id: str
    points: list[GeographicPoint]
    created_at: str
    updated_at: str | None
    experiment_id: str | None
    route_id: str | None
    geometry_hash: str | None
    as_existing_line: bool


class RouteFavoriteUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    as_existing_line: StrictBool


class RouteFavoriteDetail(RouteFavoriteInfo):
    snapshot: FavoriteSnapshot | None


@router.get("", response_model=list[RouteFavoriteInfo])
def list_favorites(scene_id: str, request: Request):
    _validate_scene(scene_id)
    return request.app.state.route_favorite_repository.list_for_scene(scene_id)


@router.get("/{favorite_id}", response_model=RouteFavoriteDetail, response_model_exclude_unset=True)
def favorite_detail(scene_id: str, favorite_id: str, request: Request):
    _validate_scene(scene_id)
    repository = request.app.state.route_favorite_repository
    record = repository.detail(scene_id, favorite_id)
    if record and record["snapshot"] is None and record["experiment_id"]:
        for archived in archived_favorite_snapshots(request.app.state.experiment_catalog.root, record):
            try:
                snapshot = FavoriteSnapshot.model_validate(archived)
            except ValidationError:
                continue
            record = repository.restore_snapshot(record, snapshot.model_dump(exclude_unset=True))
            break
    if record is None:
        raise HTTPException(404, detail={"code": "favorite_not_found", "message": "收藏线路不存在"})
    return record


@router.post("", status_code=201, response_model=RouteFavoriteInfo)
def create_favorite(scene_id: str, payload: RouteFavoriteCreate, request: Request):
    from experiments.routing_edited_store import geometry_hash

    points = [point.model_dump() for point in payload.points]
    digest, snapshot = payload.geometry_hash, None
    with _writable_scene(scene_id):
        try:
            frame = scene_routing_frame(scene_id)
            for point in payload.points:
                frame.to_local(point.lng, point.lat)
            if payload.snapshot is not None:
                report = payload.snapshot.report.model_dump(exclude_unset=True)
                roles = [p["role"] for p in report["points"]]
                if ((payload.route_id and payload.route_id != report["id"])
                        or roles != ["start", *(["tower"] * (len(points) - 2)), "end"]
                        or not same_favorite_points(report["points"], points, frame)):
                    raise ValueError("线路工程报告的编号或塔位与收藏线路不一致。")
                digest = geometry_hash(report["points"])
                if payload.geometry_hash and payload.geometry_hash != digest:
                    raise ValueError("线路工程报告与提交的几何标识不一致。")
                parameters = payload.snapshot.model_dump(include={"parameters"})["parameters"]
                snapshot = favorite_snapshot(report, parameters, payload.snapshot.data_version)
        except (ValueError, FileNotFoundError) as exc:
            raise HTTPException(422, detail={"code": "invalid_route", "message": str(exc)}) from exc
        return request.app.state.route_favorite_repository.create(
            scene_id, points, experiment_id=payload.experiment_id, route_id=payload.route_id, geometry_hash=digest, snapshot=snapshot)


@router.patch("/{favorite_id}", response_model=RouteFavoriteInfo)
def update_favorite(scene_id: str, favorite_id: str, payload: RouteFavoriteUpdate, request: Request):
    with _writable_scene(scene_id):
        record = request.app.state.route_favorite_repository.set_existing_line(scene_id, favorite_id, payload.as_existing_line)
    if record is None:
        raise HTTPException(404, detail={"code": "favorite_not_found", "message": "收藏线路不存在"})
    return record


@router.delete("/{favorite_id}", status_code=204)
def delete_favorite(scene_id: str, favorite_id: str, request: Request):
    with _writable_scene(scene_id):
        if not request.app.state.route_favorite_repository.delete(scene_id, favorite_id):
            raise HTTPException(404, detail={"code": "favorite_not_found", "message": "收藏线路不存在"})
