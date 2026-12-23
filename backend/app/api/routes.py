"""HTTP contract for health, plugins, jobs, and experiment outputs."""

from __future__ import annotations

import asyncio
import logging
import math
from typing import Any, Literal
from urllib.parse import quote

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse, JSONResponse, Response
from config.project_config import load_default_config
from config.routing_task import RoutingParameters
from config.routing_engineering import IcingPricingSettings, IcingPricingUpdate, SceneEngineeringSettings, SceneEngineeringUpdate, SceneTerrainSettings, TerrainMethod, TerrainOptions, ValleyStrength, CURRENT_TERRAIN_METHOD
from backend.app.infrastructure.routing_engineering import IcingPricingChanged

_DEFAULT_MODELING = load_default_config().modeling

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from backend.app.application.service import JobService, release_cuda_cache
from backend.app.application.experiment_save import (
    ActiveSceneJobs, InvalidSaveScene, require_idle_scene, save_routing_case, save_site_case,
)
from backend.app.infrastructure.filter_cases import SaveFilterCaseRequest
from experiments.scene_lock import SceneBusyError
from experiments.power_line_catalog import SourceChanged
from experiments.building_cluster_zones import SelectionChanged
from backend.app.api.conflicts import ConflictResponse, source_changed_error
from backend.app.api.map_images import PNG_RESPONSE, bounded_png, study_domain_png
from backend.app.domain.plugins import PluginError
from backend.app.domain.site_pose import PoseRequest, RecordedPoseRequest
from backend.app.software_update import UpdateRejected, begin_update, read_status
from backend.app.infrastructure.experiment_catalog import (
    ExperimentCatalog,
    ExperimentNotFound,
    media_type_for,
)

logger = logging.getLogger("uvicorn.error")


class FarmlandConfirmRequest(BaseModel):
    token: str = Field(min_length=32, max_length=32)


class CadFileResponse(BaseModel):
    id: str
    source_name: str
    size_bytes: int
    uploaded_at: str
    active: bool = False
    reused: bool = False


class CadFeasiblePreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_crs: str = Field(min_length=1)


class CadPreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_crs: str = Field(min_length=1)
    layer_kinds: dict[str, Literal["field", "building", "road", "water", "ignore"]]


class JobCreateRequest(BaseModel):
    refine_within_scene: bool = False
    plugin_id: str = Field(min_length=1)
    config: dict[str, Any] = Field(default_factory=dict)


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str


class PluginSpecResponse(BaseModel):
    id: str
    version: str
    kind: str
    name: str
    description: str
    config_schema: dict[str, Any]


class PluginCatalogResponse(BaseModel):
    items: list[PluginSpecResponse]


class JobResponse(BaseModel):
    job_id: str
    plugin_id: str
    plugin_version: str
    config: dict[str, Any]
    status: str
    progress: float
    stage: str
    message: str
    result: dict[str, Any] | None = None
    error: dict[str, Any] | None = None
    created_at: str
    updated_at: str


class ArtifactResponse(BaseModel):
    id: str
    name: str
    kind: str
    media_type: str
    size_bytes: int
    url: str


class SceneResponse(BaseModel):
    id: str
    title: str
    ready: bool
    read_only: bool = False
    default: bool = False
    missing: list[str]
    frame: dict[str, Any] | None = None
    source_site_id: str | None = None
    computing: bool = False


class SceneTitleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=80)


class LandusePatchRequest(BaseModel):
    x: float
    y: float
    max_cells: int = Field(default=8000, ge=1)


class LanduseEditRequest(BaseModel):
    class_id: Literal[1, 2, 3, 5]
    points: list[tuple[float, float]] = Field(min_length=3, max_length=2000)


class LanduseEditUpdateRequest(BaseModel):
    points: list[tuple[float, float]] = Field(min_length=3, max_length=2000)


class LanduseBatchItem(BaseModel):
    """Paint overlays keep class_id. class_to_other clears one current class; water_to_other still means water."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, max_length=64, pattern=r"^[0-9A-Za-z_-]+$")
    class_id: Literal[1, 2, 3, 5] | None = None
    operation: Literal["water_to_other", "class_to_other"] | None = None
    target_class_id: Literal[1, 2, 3, 5] | None = None
    points: list[tuple[float, float]] = Field(min_length=3, max_length=2000)

    @model_validator(mode="after")
    def paint_or_class_correction(self) -> "LanduseBatchItem":
        if self.operation == "water_to_other":
            if self.class_id is not None or self.target_class_id is not None:
                raise ValueError("water_to_other must not include class_id")
            return self
        if self.operation == "class_to_other":
            if self.class_id is not None or self.target_class_id is None:
                raise ValueError("class_to_other needs target_class_id and must not include class_id")
            return self
        if self.operation is not None:
            raise ValueError("unsupported land-use operation")
        if self.class_id is None or self.target_class_id is not None:
            raise ValueError("each land-use edit needs class_id or operation class_to_other")
        return self


class LanduseBatchRequest(BaseModel):
    """The complete edit list, in draw order. Later polygons cover earlier ones."""

    model_config = ConfigDict(extra="forbid")

    expected_scene_revision: str = Field(min_length=1, max_length=128)
    items: list[LanduseBatchItem] = Field(max_length=128)

    @model_validator(mode="after")
    def reject_duplicate_or_huge_batches(self) -> "LanduseBatchRequest":
        identities = [item.id for item in self.items]
        if len(identities) != len(set(identities)):
            raise ValueError("land-use edit ids must be unique")
        if sum(len(item.points) for item in self.items) > 8000:
            raise ValueError("land-use batch is limited to 8000 vertices")
        return self


class ZoneRequest(BaseModel):
    points: list[tuple[float, float]] = Field(min_length=3)


class SiteReportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    x: float
    y: float
    theta: float = 0
    rect_w_m: float = Field(default=_DEFAULT_MODELING.rect_w_m, gt=0)
    rect_h_m: float = Field(default=_DEFAULT_MODELING.rect_h_m, gt=0)
    origin_x: float | None = None
    origin_y: float | None = None
    mountain_policy: Literal["blocked", "allowed"] | None = None
    field_policy: Literal["blocked", "allowed", "costly"] | None = None
    field_cost: float | None = Field(default=None, gt=0, le=1)
    exclusion_zones: list[ZoneRequest] | None = None
    feasible_zones: list[ZoneRequest] | None = None
    diagonal_access: bool = True
    road_setback_m: float = Field(default=_DEFAULT_MODELING.road_setback_m, ge=0)
    water_setback_m: float = Field(default=_DEFAULT_MODELING.water_setback_m, ge=0)
    highway_setback_m: float = Field(default=_DEFAULT_MODELING.highway_setback_m, ge=0)
    max_elevation_m: float | None = None

    @field_validator("max_elevation_m", mode="before")
    @classmethod
    def _check_max_elevation(cls, value: object) -> float | None:
        from experiments.constraint_mask import parse_max_elevation

        return parse_max_elevation(value)

    @model_validator(mode="after")
    def validate_constraint_set(self) -> "SiteReportRequest":
        values = (
            self.mountain_policy,
            self.field_policy,
            self.field_cost,
            self.exclusion_zones,
            self.feasible_zones,
        )
        if any(value is not None for value in values) and not all(value is not None for value in values):
            raise ValueError("site-report constraint fields must be supplied together")
        return self


class _SiteEvaluationForm(BaseModel):
    """Site dimensions and constraints used to evaluate the current poses."""

    model_config = ConfigDict(extra="forbid")

    rect_w_m: float = Field(gt=0)
    rect_h_m: float = Field(gt=0)
    mountain_policy: Literal["blocked", "allowed"]
    field_policy: Literal["blocked", "allowed", "costly"]
    field_cost: float = Field(gt=0, le=1)
    exclusion_zones: list[ZoneRequest]
    feasible_zones: list[ZoneRequest]
    include_demand: bool
    diagonal_access: bool = True
    road_setback_m: float = Field(default=_DEFAULT_MODELING.road_setback_m, ge=0)
    water_setback_m: float = Field(default=_DEFAULT_MODELING.water_setback_m, ge=0)
    highway_setback_m: float = Field(default=_DEFAULT_MODELING.highway_setback_m, ge=0)
    max_elevation_m: float | None = None
    origin_x: float | None = None
    origin_y: float | None = None
    expected_revision: str | None = Field(default=None, min_length=1)

    @field_validator("max_elevation_m", mode="before")
    @classmethod
    def _check_max_elevation(cls, value: object) -> float | None:
        from experiments.constraint_mask import parse_max_elevation

        return parse_max_elevation(value)


class PoseObjectivesRequest(_SiteEvaluationForm):
    """The search payload of the current edit plus decoded poses in 1 m local meters."""

    poses: list[RecordedPoseRequest] = Field(min_length=1, max_length=200)
    source_experiment_id: str | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def _check_recording(self) -> "PoseObjectivesRequest":
        if self.source_experiment_id and (not self.expected_revision or any(not pose.id for pose in self.poses)):
            raise ValueError("保存评价需要场景版本和方案编号。")
        return self


class ConstructionFeasibilityRequest(BaseModel):
    """Current workspace rules needed to compose the hard-constraint grid."""

    model_config = ConfigDict(extra="forbid")

    mountain_policy: Literal["blocked", "allowed"]
    field_policy: Literal["blocked", "allowed", "costly"]
    field_cost: float = Field(gt=0, le=1)
    exclusion_zones: list[ZoneRequest]
    feasible_zones: list[ZoneRequest]
    road_setback_m: float = Field(default=_DEFAULT_MODELING.road_setback_m, ge=0)
    water_setback_m: float = Field(default=_DEFAULT_MODELING.water_setback_m, ge=0)
    highway_setback_m: float = Field(default=_DEFAULT_MODELING.highway_setback_m, ge=0)
    max_elevation_m: float | None = None

    @field_validator("max_elevation_m", mode="before")
    @classmethod
    def _check_max_elevation(cls, value: object) -> float | None:
        from experiments.constraint_mask import parse_max_elevation

        return parse_max_elevation(value)


class SavedPoseRequest(PoseRequest):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    id: str = Field(min_length=1, max_length=128)
    manual: bool = False
    pareto_layer: Literal[1, 2, 3] = 1
    derived_from: str | None = None


class SaveExperimentRequest(_SiteEvaluationForm):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    poses: list[SavedPoseRequest] = Field(min_length=1)
    name: str = Field(min_length=1, max_length=120)
    scene_name: str = Field(min_length=1)
    source_experiment_id: str | None = None
    fast_save_source_experiment_id: str | None = None

    @model_validator(mode="after")
    def validate_snapshot(self) -> "SaveExperimentRequest":
        self.name = self.name.strip()
        if not self.name or not self.name.isprintable():
            raise ValueError("实验名称不能为空或包含控制字符。")
        if len({pose.id for pose in self.poses}) != len(self.poses):
            raise ValueError("方案编号不能重复。")
        return self


class SaveRoutingExperimentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    edited_towers: dict[str, list[tuple[float, float]]] = Field(default_factory=dict)
    retained_route_ids: list[str] | None = None
    name: str = Field(min_length=1, max_length=120)
    source_experiment_id: str = Field(min_length=1)
    task: dict[str, Any]
    routes: list[dict[str, Any]] | None = None
    evaluation_job_id: str | None = None
    evaluation_job_ids: list[str] = Field(default_factory=list, max_length=64)

    @model_validator(mode="after")
    def validate_name(self) -> "SaveRoutingExperimentRequest":
        if self.routes is not None and (self.edited_towers or self.retained_route_ids is not None):
            raise ValueError("提交整条线路时不能同时指定待移动塔位或保留编号。")
        self.name = self.name.strip()
        if not self.name or not self.name.isprintable():
            raise ValueError("实验名称不能为空或包含控制字符。")
        return self


class RoutingEditDeleteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    route_id: str = Field(min_length=1)
    expected_edit_revision: int = Field(ge=0)
    scene_name: str = Field(min_length=1)
    frame_id: str = Field(min_length=1)


class ExperimentResponse(BaseModel):
    id: str
    name: str
    algorithm: str
    summary: dict[str, Any]
    artifacts: list[ArtifactResponse]
    modified_at: str


class SoftwareUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    password: str


class SoftwareUpdateAccepted(BaseModel):
    id: str
    message: str


class SoftwareUpdateStatus(BaseModel):
    configured: bool
    updating: bool
    id: str
    result: Literal["succeeded", "rolled_back", "failed"] | None
    message: str
    commit: str


def _artifact_url(experiment_id: str, artifact_id: str) -> str:
    return (
        "/api/v1/experiments/"
        f"{quote(experiment_id, safe='')}/artifacts/{quote(artifact_id, safe='')}"
    )


def router() -> APIRouter:
    """Create the router and keep request handlers thin.

    Handlers translate HTTP data into application calls. They do not contain
    algorithm or persistence logic.
    """
    from backend.app.api.power_lines import router as power_line_router
    api = APIRouter(prefix="/api/v1")
    from backend.app.api.building_clusters import router as building_cluster_router
    api.include_router(power_line_router)
    api.include_router(building_cluster_router)

    def service(request: Request) -> JobService:
        return request.app.state.job_service

    def experiments(request: Request) -> ExperimentCatalog:
        return request.app.state.experiment_catalog

    @api.get("/scene-preview")
    async def scene_preview(lat: float, lon: float, side_length_m: int) -> dict[str, Any]:
        """Return the study-domain frame for a new scene. Does not build or switch scenes."""
        from experiments.scene_files import preview_scene_frame

        try:
            return await asyncio.to_thread(preview_scene_frame, lat, lon, side_length_m)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @api.get("/scenes", response_model=list[SceneResponse])
    async def list_scenes(request: Request) -> list[dict[str, Any]]:
        from experiments.scene_store import list_scenes as read_scenes

        scenes = await asyncio.to_thread(read_scenes)
        active = service(request).repository.active_scene_names()
        from experiments.scene_lock import scene_is_computing
        from experiments.scene_store import scenes_root
        for scene in scenes:
            scene["computing"] = scene["id"] in active or scene_is_computing(scene["id"], scenes_root())
        return scenes

    @api.delete("/scenes/{scene_id}")
    async def delete_scene(scene_id: str, request: Request) -> dict[str, Any]:
        """物理删除场景目录、收藏和持久区域。保留历史实验产物；有任务在跑时拒绝。"""
        import shutil

        from experiments.scene_lock import scene_write_lock

        directory = _scene_directory(scene_id)

        def remove_scene() -> dict[str, Any]:
            from experiments.scene_lock import scene_compute_lock, SceneBusyError
            # This compute probe never waits; concurrent deletions still serialize to 404.
            with scene_write_lock(scene_id, directory.parent, blocking=True):
                if not directory.is_dir():
                    raise HTTPException(status_code=404, detail={"code": "scene_missing", "message": scene_id})
                try:
                    with scene_compute_lock(scene_id, directory.parent):
                        _reject_busy_scene(request, scene_id)
                        shutil.rmtree(directory)
                        (directory.parent / ".catalog" / f"{scene_id}.json").unlink(missing_ok=True)
                        favorites = request.app.state.favorite_point_repository
                        removed = favorites.delete_for_scene(scene_id)
                        request.app.state.route_favorite_repository.delete_for_scene(scene_id)
                        request.app.state.routing_engineering.delete_for_scene(scene_id)
                        regions_removed = request.app.state.scene_regions.delete_for_scene(scene_id)
                        return {"id": scene_id, "deleted": True, "favorites_removed": removed, "regions_removed": regions_removed}
                except SceneBusyError as exc:
                    raise HTTPException(status_code=409, detail={"code": "scene_busy", "message": "场景正在计算，暂不能删除。"}) from exc

        return await asyncio.to_thread(remove_scene)

    @api.patch("/scenes/{scene_id}")
    async def rename_scene_title(scene_id: str, payload: SceneTitleRequest, request: Request) -> dict[str, str]:
        """只改 scene.json 的显示名。目录名仍是场景 id。"""
        from experiments.scene_store import rename_scene

        def update() -> dict[str, str]:
            _scene_directory(scene_id)
            _reject_busy_scene(request, scene_id)
            try:
                return rename_scene(scene_id, payload.title)
            except FileNotFoundError as exc:
                raise HTTPException(status_code=404, detail={"code": "scene_missing", "message": str(exc)}) from exc
            except ValueError as exc:
                raise HTTPException(status_code=422, detail={"code": "scene_title_invalid", "message": str(exc)}) from exc

        return await asyncio.to_thread(update)

    @api.get("/scenes/{scene_id}/landuse-overlay/{layer}", response_class=Response, responses=PNG_RESPONSE)
    async def scene_landuse_overlay(scene_id: str, layer: str) -> Response:
        from experiments.scene_overlays import landuse_overlay_path

        try:
            return await asyncio.to_thread(_read_scene_image, scene_id, lambda: landuse_overlay_path(scene_id, layer))
        except (FileNotFoundError, ValueError) as exc:
            raise HTTPException(
                status_code=404,
                detail={"code": "scene_overlay_missing", "message": str(exc)},
            ) from exc

    @api.get("/scenes/{scene_id}/obstacle-overlay", response_class=Response, responses=PNG_RESPONSE)
    async def scene_obstacle_overlay(scene_id: str) -> Response:
        from experiments.scene_overlays import obstacle_overlay_path

        try:
            return await asyncio.to_thread(_read_scene_image, scene_id, lambda: obstacle_overlay_path(scene_id))
        except (FileNotFoundError, ValueError) as exc:
            raise HTTPException(
                status_code=404,
                detail={"code": "scene_overlay_missing", "message": str(exc)},
            ) from exc

    @api.get("/scenes/{scene_id}/map-layers")
    async def scene_map_layers(scene_id: str) -> dict[str, Any]:
        from experiments.scene_overlays import scene_layer_info

        try:
            return await asyncio.to_thread(scene_layer_info, scene_id)
        except (FileNotFoundError, ValueError) as exc:
            raise HTTPException(
                status_code=404,
                detail={"code": "scene_layers_missing", "message": str(exc)},
            ) from exc

    def _scene_directory(scene_id: str):
        from experiments.scene_store import scene_directory, scenes_root

        try:
            return scene_directory(scenes_root(None), scene_id)
        except ValueError as exc:
            raise HTTPException(
                status_code=404,
                detail={"code": "scene_missing", "message": str(exc)},
            ) from exc

    @api.get("/settings/icing-pricing", response_model=IcingPricingSettings)
    def get_icing_pricing(request: Request):
        return request.app.state.routing_engineering.pricing_settings()

    @api.put("/settings/icing-pricing/{voltage_kv}", response_model=IcingPricingSettings)
    def update_icing_pricing(voltage_kv: Literal["110", "220"], payload: IcingPricingUpdate, request: Request):
        try:
            return request.app.state.routing_engineering.set_pricing(voltage_kv, payload)
        except IcingPricingChanged as exc:
            raise HTTPException(409, detail={"code": "icing_prices_changed", "message": str(exc)}) from exc
        except ValueError as exc:
            raise HTTPException(422, detail={"code": "invalid_icing_prices", "message": str(exc)}) from exc

    def engineering_settings(scene_id: str, request: Request, change=None):
        from experiments.scene_lock import scene_write_lock
        directory = _scene_directory(scene_id)
        with scene_write_lock(scene_id, directory.parent, blocking=True):
            if not directory.is_dir():
                raise HTTPException(status_code=404, detail={"code": "scene_missing", "message": scene_id})
            repository = request.app.state.routing_engineering
            return repository.get(scene_id) if change is None else repository.set(scene_id, change)

    @api.get("/scenes/{scene_id}/routing-engineering", response_model=SceneEngineeringSettings)
    def get_routing_engineering(scene_id: str, request: Request):
        return engineering_settings(scene_id, request)

    @api.put("/scenes/{scene_id}/routing-engineering", response_model=SceneEngineeringSettings)
    def set_routing_engineering(scene_id: str, payload: SceneEngineeringUpdate | SceneTerrainSettings, request: Request):
        return engineering_settings(scene_id, request, payload)

    def _read_scene_image(scene_id: str, path_provider) -> Response:
        from experiments.scene_lock import scene_write_lock
        from experiments.scene_store import scene_frame_info
        from experiments.scene_version import scene_data_version
        directory = _scene_directory(scene_id)
        with scene_write_lock(scene_id, directory.parent, blocking=True):
            content = path_provider().read_bytes()
            version = scene_data_version(directory)
            frame = scene_frame_info(directory)
        content = bounded_png(study_domain_png(content, frame), load_default_config().data.display_max_size_px)
        return Response(content, media_type="image/png", headers={"Cache-Control":"no-store",
            "X-Scene-Revision":version["scene_revision"]})

    def _active_scene_jobs_error(exc: ActiveSceneJobs) -> HTTPException:
        return HTTPException(status_code=409, detail={
            "code": "farmland_scene_busy", "message": str(exc), "job_ids": exc.job_ids,
        })

    def _reject_busy_scene(request: Request, scene_id: str) -> None:
        try:
            require_idle_scene(service(request).repository, scene_id)
        except ActiveSceneJobs as exc:
            raise _active_scene_jobs_error(exc) from exc

    def _change_scene(request: Request, scene_id: str, operation, *args):
        from experiments.scene_lock import scene_write_lock, scene_compute_lock, SceneBusyError
        directory = _scene_directory(scene_id)
        try:
            with scene_compute_lock(scene_id, directory.parent), scene_write_lock(scene_id, directory.parent):
                _reject_busy_scene(request, scene_id)
                from experiments.scene_store import ensure_scene_writable
                ensure_scene_writable(directory)
                result = operation(*args)
                if result is None or isinstance(result, dict):
                    from experiments.scene_version import scene_data_version
                    return {**(result or {}), "scene_revision": scene_data_version(directory)["scene_revision"]}
                return result
        except SceneBusyError as exc:
            raise HTTPException(status_code=409, detail={"code": "scene_busy", "message": "场景正在计算，暂不能修改数据。"}) from exc

    def _compute_scene(request: Request, scene_id: str, operation, *args, **kwargs):
        from experiments.scene_lock import scene_compute_lock, SceneBusyError
        directory = _scene_directory(scene_id)
        try:
            with scene_compute_lock(scene_id, directory.parent):
                _reject_busy_scene(request, scene_id)
                return operation(*args, **kwargs)
        except SceneBusyError as exc:
            raise HTTPException(status_code=409, detail={"code": "scene_busy", "message": "场景正在计算，请稍后重试。"}) from exc

    def _import_error(exc: Exception) -> HTTPException:
        from experiments.protected_farmland import FarmlandImportError
        code = exc.status if isinstance(exc, FarmlandImportError) else 404 if isinstance(exc, FileNotFoundError) else 400 if isinstance(exc, ValueError) else 500
        return HTTPException(status_code=code, detail={"code": "data_import_rejected", "message": str(exc)})

    @api.get("/scenes/{scene_id}/cad-files", response_model=list[CadFileResponse])
    async def scene_cad_files(scene_id: str) -> list[dict[str, Any]]:
        from experiments.scene_cad_files import list_cad_files
        try:
            return await asyncio.to_thread(list_cad_files, _scene_directory(scene_id))
        except (ValueError, OSError, RuntimeError) as exc:
            raise _import_error(exc) from exc

    @api.post("/scenes/{scene_id}/cad-files", response_model=CadFileResponse, status_code=201)
    async def upload_scene_cad(scene_id: str, request: Request, response: Response, file: UploadFile = File(...)) -> dict[str, Any]:
        from experiments.scene_cad_files import MAX_CAD_BYTES, CadNameConflict, add_cad_file
        _reject_busy_scene(request, scene_id)
        payload = bytearray()
        try:
            while block := await file.read(1024 * 1024):
                payload.extend(block)
                if len(payload) > MAX_CAD_BYTES:
                    raise HTTPException(413, detail={"code": "cad_file_too_large", "message": "CAD 文件不能超过 80 MiB"})
            record = await asyncio.to_thread(_change_scene, request, scene_id, add_cad_file,
                                             _scene_directory(scene_id), file.filename or "", bytes(payload))
        except CadNameConflict as exc:
            raise HTTPException(409, detail={"code": "cad_name_conflict", "message": str(exc), "matches": [
                {key: item[key] for key in ("id", "source_name", "size_bytes", "uploaded_at", "active")}
                for item in exc.matches]}) from exc
        except (ValueError, OSError, RuntimeError) as exc:
            raise _import_error(exc) from exc
        finally:
            await file.close()
        if record.get("reused"):
            response.status_code = 200
        return record

    @api.post("/scenes/{scene_id}/cad-files/{cad_id}/replace", response_model=CadFileResponse)
    async def replace_scene_cad(scene_id: str, cad_id: str, request: Request, file: UploadFile = File(...)) -> dict[str, Any]:
        from experiments.scene_cad_files import MAX_CAD_BYTES, replace_cad_file
        _reject_busy_scene(request, scene_id)
        payload = bytearray()
        try:
            while block := await file.read(1024 * 1024):
                payload.extend(block)
                if len(payload) > MAX_CAD_BYTES:
                    raise HTTPException(413, detail={"code": "cad_file_too_large", "message": "CAD 文件不能超过 80 MiB"})
            return await asyncio.to_thread(_change_scene, request, scene_id, replace_cad_file,
                                           _scene_directory(scene_id), cad_id, file.filename or "", bytes(payload))
        except (ValueError, OSError, RuntimeError) as exc:
            raise _import_error(exc) from exc
        finally:
            await file.close()

    @api.delete("/scenes/{scene_id}/cad-files/{cad_id}", status_code=status.HTTP_204_NO_CONTENT)
    async def delete_scene_cad_file(scene_id: str, cad_id: str, request: Request) -> Response:
        from experiments.scene_cad_files import delete_cad_file
        try:
            await asyncio.to_thread(_change_scene, request, scene_id, delete_cad_file, _scene_directory(scene_id), cad_id)
        except (ValueError, OSError, RuntimeError) as exc:
            raise _import_error(exc) from exc
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @api.post("/scenes/{scene_id}/cad-files/{cad_id}/inspect")
    async def inspect_scene_cad(scene_id: str, cad_id: str) -> dict[str, Any]:
        from experiments.cad_landuse import inspect_cad
        try:
            return await asyncio.to_thread(inspect_cad, _scene_directory(scene_id), cad_id)
        except (ValueError, OSError, RuntimeError) as exc:
            raise _import_error(exc) from exc

    @api.post("/scenes/{scene_id}/cad-files/{cad_id}/feasible-preview")
    async def preview_scene_cad_feasible(scene_id: str, cad_id: str, payload: CadFeasiblePreviewRequest) -> dict[str, Any]:
        from experiments.cad_feasible import preview_cad_feasible
        try:
            return await asyncio.to_thread(preview_cad_feasible, _scene_directory(scene_id), cad_id, payload.source_crs)
        except (ValueError, OSError, RuntimeError) as exc:
            raise _import_error(exc) from exc

    @api.post("/scenes/{scene_id}/cad-files/feasible-confirm")
    async def confirm_scene_cad_feasible(scene_id: str, payload: FarmlandConfirmRequest, request: Request) -> dict[str, Any]:
        from experiments.cad_feasible import confirm_cad_feasible
        try:
            return await asyncio.to_thread(_change_scene, request, scene_id, confirm_cad_feasible,
                                           _scene_directory(scene_id), payload.token, request.app.state.scene_regions.apply)
        except (ValueError, OSError, RuntimeError) as exc:
            raise _import_error(exc) from exc

    @api.post("/scenes/{scene_id}/cad-files/{cad_id}/preview")
    async def preview_scene_cad(scene_id: str, cad_id: str, payload: CadPreviewRequest) -> dict[str, Any]:
        from experiments.cad_landuse import preview_cad
        try:
            return await asyncio.to_thread(preview_cad, _scene_directory(scene_id), cad_id, payload.source_crs, payload.layer_kinds)
        except (ValueError, OSError, RuntimeError) as exc:
            raise _import_error(exc) from exc

    @api.get("/scenes/{scene_id}/cad-files/preview/{token}.png", response_class=Response, responses=PNG_RESPONSE)
    async def scene_cad_preview_image(scene_id: str, token: str) -> Response:
        from experiments.cad_landuse import cad_preview_png
        try:
            content, frame = await asyncio.to_thread(cad_preview_png, _scene_directory(scene_id), token)
            content = await asyncio.to_thread(study_domain_png, content, frame)
            content = await asyncio.to_thread(bounded_png, content, load_default_config().data.display_max_size_px)
            return Response(content, media_type="image/png", headers={"Cache-Control": "no-store"})
        except (ValueError, OSError, RuntimeError) as exc:
            raise _import_error(exc) from exc

    @api.post("/scenes/{scene_id}/cad-files/confirm")
    async def confirm_scene_cad(scene_id: str, payload: FarmlandConfirmRequest, request: Request) -> dict[str, Any]:
        from experiments.cad_landuse import confirm_cad
        try:
            return await asyncio.to_thread(_change_scene, request, scene_id, confirm_cad, _scene_directory(scene_id), payload.token)
        except (ValueError, OSError, RuntimeError) as exc:
            raise _import_error(exc) from exc

    @api.delete("/scenes/{scene_id}/cad-landuse")
    async def clear_scene_cad(scene_id: str, request: Request) -> dict[str, Any]:
        from experiments.cad_landuse import clear_cad
        try:
            return await asyncio.to_thread(_change_scene, request, scene_id, clear_cad, _scene_directory(scene_id))
        except (ValueError, OSError, RuntimeError) as exc:
            raise _import_error(exc) from exc

    @api.post("/scenes/{scene_id}/data-import/preview")
    async def preview_scene_import(scene_id: str, request: Request, farmland: UploadFile | None = File(None),
                                   roads: UploadFile | None = File(None), provider: str = Form("")) -> dict[str, Any]:
        from experiments.protected_farmland import MAX_ZIP_BYTES
        from experiments.scene_data_import import preview_scene_data
        _reject_busy_scene(request, scene_id)

        async def upload(file: UploadFile | None):
            if file is None:
                return None
            payload = bytearray()
            while block := await file.read(1024 * 1024):
                payload.extend(block)
                if len(payload) > MAX_ZIP_BYTES:
                    raise HTTPException(413, detail={"code": "data_import_too_large", "message": "压缩包不能超过 80 MB"})
            return (file.filename or "upload.zip", bytes(payload))

        farmland_input, road_input = await upload(farmland), await upload(roads)
        try:
            return await asyncio.to_thread(preview_scene_data, _scene_directory(scene_id), farmland_input, road_input, provider)
        except (ValueError, OSError, RuntimeError) as exc:
            raise _import_error(exc) from exc

    @api.get("/scenes/{scene_id}/data-import/preview/{token}/farmland.png", response_class=Response, responses=PNG_RESPONSE)
    async def preview_scene_farmland(scene_id: str, token: str) -> Response:
        from experiments.scene_data_import import read_preview_overlay
        from experiments.scene_store import scene_frame_info
        directory = _scene_directory(scene_id)
        try:
            content = await asyncio.to_thread(read_preview_overlay, directory, token)
            content = await asyncio.to_thread(study_domain_png, content, await asyncio.to_thread(scene_frame_info, directory))
        except (ValueError, OSError) as exc:
            raise _import_error(exc) from exc
        return Response(content, media_type="image/png", headers={"Cache-Control":"no-store"})

    @api.get("/scenes/{scene_id}/data-import/preview/{token}/roads")
    async def preview_scene_roads(scene_id: str, token: str) -> dict[str, Any]:
        from experiments.scene_data_import import road_preview
        try:
            return await asyncio.to_thread(road_preview, _scene_directory(scene_id), token)
        except (ValueError, OSError) as exc:
            raise _import_error(exc) from exc

    @api.post("/scenes/{scene_id}/data-import/confirm")
    async def confirm_scene_import(scene_id: str, payload: FarmlandConfirmRequest, request: Request) -> dict[str, Any]:
        from experiments.scene_data_import import commit_scene_data
        _reject_busy_scene(request, scene_id)
        try:
            return await asyncio.to_thread(_change_scene, request, scene_id, commit_scene_data, _scene_directory(scene_id), payload.token)
        except (ValueError, OSError, RuntimeError) as exc:
            raise _import_error(exc) from exc

    @api.post("/scenes/{scene_id}/data-import/restore-osm")
    async def restore_scene_osm(scene_id: str, request: Request) -> dict[str, Any]:
        from experiments.scene_data_import import restore_osm_roads
        _reject_busy_scene(request, scene_id)
        try:
            return await asyncio.to_thread(_change_scene, request, scene_id, restore_osm_roads, _scene_directory(scene_id))
        except (ValueError, OSError, RuntimeError) as exc:
            raise _import_error(exc) from exc

    @api.delete("/scenes/{scene_id}/protected-farmland", status_code=status.HTTP_204_NO_CONTENT)
    async def delete_protected_farmland(scene_id: str, request: Request) -> Response:
        from experiments.protected_farmland import FarmlandImportError, delete_layer

        _reject_busy_scene(request, scene_id)
        directory = _scene_directory(scene_id)
        if not directory.is_dir():
            raise HTTPException(
                status_code=404,
                detail={"code": "scene_missing", "message": f"场景 {scene_id} 不存在"},
            )
        try:
            result = await asyncio.to_thread(_change_scene, request, scene_id, delete_layer, directory)
        except FarmlandImportError as exc:
            raise HTTPException(
                status_code=exc.status,
                detail={"code": "farmland_import_rejected", "message": str(exc)},
            ) from exc
        return Response(status_code=status.HTTP_204_NO_CONTENT, headers={"X-Scene-Revision": result["scene_revision"]})

    @api.get("/scenes/{scene_id}/protected-farmland-overlay")
    async def protected_farmland_overlay(scene_id: str) -> Response:
        from experiments.protected_farmland import overlay_file

        try:
            return await asyncio.to_thread(_read_scene_image, scene_id, lambda: overlay_file(_scene_directory(scene_id)))
        except FileNotFoundError as exc:
            raise HTTPException(
                status_code=404,
                detail={"code": "farmland_overlay_missing", "message": str(exc)},
            ) from exc

    @api.get("/scenes/{scene_id}/dem-overlay")
    async def scene_dem_overlay(scene_id: str) -> Response:
        from experiments.scene_overlays import dem_overlay_info

        try:
            image, _ = await asyncio.to_thread(dem_overlay_info, scene_id)
            return await asyncio.to_thread(_read_scene_image, scene_id, lambda: image)
        except (FileNotFoundError, ValueError, OSError) as exc:
            raise HTTPException(
                status_code=404,
                detail={"code": "scene_dem_missing", "message": str(exc)},
            ) from exc

    @api.get("/scenes/{scene_id}/road-segments")
    async def scene_road_segments(scene_id: str) -> dict[str, Any]:
        from experiments.scene_overlays import road_segment_bundle
        try:
            return await asyncio.to_thread(road_segment_bundle, scene_id)
        except (FileNotFoundError, ValueError, OSError) as exc:
            raise HTTPException(status_code=404,
                detail={"code": "scene_roads_missing", "message": str(exc)}) from exc

    @api.get("/scenes/{scene_id}/admin-boundaries")
    async def scene_admin_boundaries(scene_id: str) -> dict[str, Any]:
        from experiments.admin_boundaries import scene_admin_boundaries as load_boundaries
        from experiments.scene_store import scene_frame_info
        frame = await asyncio.to_thread(scene_frame_info, _scene_directory(scene_id))
        if frame is None:
            raise HTTPException(status_code=404,
                detail={"code": "scene_frame_missing", "message": f"场景 {scene_id} 未就绪"})
        try:
            return await asyncio.to_thread(load_boundaries, frame)
        except (ValueError, OSError) as exc:
            message = ("缺少行政边界文件，请补齐 masking_pipeline/data/regional/admin_boundaries.geojson 后刷新。"
                       if isinstance(exc, FileNotFoundError) else "行政边界文件无法读取，请检查文件格式和读取权限。")
            raise HTTPException(status_code=404,
                detail={"code": "admin_boundaries_missing", "message": message}) from exc

    @api.post("/scenes/{scene_id}/landuse-patch")
    async def scene_landuse_patch(scene_id: str, payload: LandusePatchRequest) -> dict[str, Any]:
        import numpy as np

        from experiments.landuse_patch import connected_class_ring
        from experiments.scene_store import scene_directory, scenes_root

        landuse_path = scene_directory(scenes_root(None), scene_id) / "landuse_1m.npy"
        if not landuse_path.is_file():
            raise HTTPException(
                status_code=404,
                detail={"code": "scene_landuse_missing", "message": scene_id},
            )
        landuse = await asyncio.to_thread(np.load, landuse_path)
        try:
            patch = await asyncio.to_thread(connected_class_ring, landuse, payload.x, payload.y, payload.max_cells)
        except ValueError as exc:
            raise HTTPException(
                status_code=422,
                detail={"code": "landuse_patch_rejected", "message": str(exc)},
            ) from exc
        return patch

    @api.get("/scenes/{scene_id}/landuse-edits")
    async def scene_landuse_edits(scene_id: str, response: Response) -> dict[str, Any]:
        from experiments.landuse_edits import landuse_edit_snapshot

        response.headers["Cache-Control"] = "no-store"
        try:
            items, revision = await asyncio.to_thread(landuse_edit_snapshot, scene_id)
        except FileNotFoundError as exc:
            raise HTTPException(
                status_code=404,
                detail={"code": "scene_landuse_missing", "message": str(exc)},
            ) from exc
        except ValueError as exc:
            raise HTTPException(
                status_code=422,
                detail={"code": "landuse_edits_invalid", "message": str(exc)},
            ) from exc
        return {"items": items, "scene_revision": revision}

    @api.post("/scenes/{scene_id}/landuse-edits/batch")
    async def replace_scene_landuse_edits(
        scene_id: str,
        payload: LanduseBatchRequest,
        request: Request,
    ) -> dict[str, Any]:
        from experiments.landuse_edits import LanduseRevisionConflict, replace_landuse_edits

        try:
            return await asyncio.to_thread(
                _change_scene,
                request,
                scene_id,
                replace_landuse_edits,
                scene_id,
                payload.expected_scene_revision,
                [item.model_dump(exclude_none=True) for item in payload.items],
            )
        except LanduseRevisionConflict as exc:
            raise HTTPException(
                status_code=409,
                detail={
                    "code": "landuse_revision_conflict",
                    "message": "土地类型图斑基于过期的场景版本，未写入。",
                    "scene_revision": exc.scene_revision,
                },
            ) from exc
        except FileNotFoundError as exc:
            raise HTTPException(
                status_code=404,
                detail={"code": "scene_landuse_missing", "message": str(exc)},
            ) from exc
        except ValueError as exc:
            raise HTTPException(
                status_code=422,
                detail={"code": "landuse_edit_rejected", "message": str(exc)},
            ) from exc

    @api.delete("/scenes/{scene_id}/landuse-edits")
    async def clear_scene_landuse_edits(scene_id: str, request: Request) -> dict[str, Any]:
        from experiments.landuse_edits import clear_landuse_edits

        try:
            items = await asyncio.to_thread(_change_scene, request, scene_id, clear_landuse_edits, scene_id)
        except FileNotFoundError as exc:
            raise HTTPException(
                status_code=404,
                detail={"code": "scene_landuse_missing", "message": str(exc)},
            ) from exc
        except ValueError as exc:
            raise HTTPException(
                status_code=422,
                detail={"code": "landuse_edits_invalid", "message": str(exc)},
            ) from exc
        return {"items": items}

    @api.post("/scenes/{scene_id}/landuse-edits")
    async def create_scene_landuse_edit(scene_id: str, payload: LanduseEditRequest, request: Request) -> dict[str, Any]:
        from experiments.landuse_edits import create_landuse_edit

        try:
            items = await asyncio.to_thread(
                _change_scene, request, scene_id, create_landuse_edit,
                scene_id,
                payload.class_id,
                payload.points,
            )
        except FileNotFoundError as exc:
            raise HTTPException(
                status_code=404,
                detail={"code": "scene_landuse_missing", "message": str(exc)},
            ) from exc
        except ValueError as exc:
            raise HTTPException(
                status_code=422,
                detail={"code": "landuse_edit_rejected", "message": str(exc)},
            ) from exc
        return {"items": items}

    @api.put("/scenes/{scene_id}/landuse-edits/{edit_id}")
    async def update_scene_landuse_edit(
        scene_id: str,
        edit_id: str,
        payload: LanduseEditUpdateRequest,
        request: Request,
    ) -> dict[str, Any]:
        from experiments.landuse_edits import update_landuse_edit

        try:
            items = await asyncio.to_thread(
                _change_scene, request, scene_id, update_landuse_edit,
                scene_id,
                edit_id,
                payload.points,
            )
        except FileNotFoundError as exc:
            raise HTTPException(
                status_code=404,
                detail={"code": "landuse_edit_missing", "message": str(exc)},
            ) from exc
        except ValueError as exc:
            raise HTTPException(
                status_code=422,
                detail={"code": "landuse_edit_rejected", "message": str(exc)},
            ) from exc
        return {"items": items}

    @api.delete("/scenes/{scene_id}/landuse-edits/{edit_id}")
    async def delete_scene_landuse_edit(scene_id: str, edit_id: str, request: Request) -> dict[str, Any]:
        from experiments.landuse_edits import delete_landuse_edit

        try:
            items = await asyncio.to_thread(_change_scene, request, scene_id, delete_landuse_edit, scene_id, edit_id)
        except FileNotFoundError as exc:
            raise HTTPException(
                status_code=404,
                detail={"code": "landuse_edit_missing", "message": str(exc)},
            ) from exc
        except ValueError as exc:
            raise HTTPException(
                status_code=422,
                detail={"code": "landuse_edit_rejected", "message": str(exc)},
            ) from exc
        return {"items": items}

    @api.post("/scenes/{scene_id}/site-report")
    async def scene_site_report(scene_id: str, payload: SiteReportRequest, request: Request) -> dict[str, Any]:
        from experiments.scene_store import scene_directory, scenes_root
        from experiments.site_report import build_site_report

        directory = scene_directory(scenes_root(None), scene_id)
        if not (directory / "dem_1m.npy").is_file():
            raise HTTPException(status_code=404, detail={"code": "scene_dem_missing", "message": scene_id})
        origin = None
        if payload.origin_x is not None and payload.origin_y is not None:
            origin = (payload.origin_x, payload.origin_y)
        elif payload.origin_x is not None or payload.origin_y is not None:
            raise HTTPException(
                status_code=422,
                detail={"code": "origin_incomplete", "message": "进货原点需要同时给出 x 和 y"},
            )
        constraint_form = None
        if payload.field_policy is not None:
            constraint_form = payload.model_dump(
                include={
                    "mountain_policy",
                    "field_policy",
                    "field_cost",
                    "exclusion_zones",
                    "feasible_zones",
                }
            )
            constraint_form["diagonal_access"] = True
        def report_current_site():
            form = request.app.state.scene_regions.bind(scene_id, "site", constraint_form or {})
            return build_site_report(directory, payload.x, payload.y, payload.theta, payload.rect_w_m,
                                     payload.rect_h_m, origin, constraint_form=form or None)

        try:
            report = await asyncio.to_thread(_compute_scene, request, scene_id, report_current_site)
        except (FileNotFoundError, ValueError) as exc:
            raise HTTPException(
                status_code=422,
                detail={"code": "site_report_rejected", "message": str(exc)},
            ) from exc
        return report

    @api.post("/scenes/{scene_id}/pose-objectives")
    async def scene_pose_objectives(scene_id: str, payload: PoseObjectivesRequest, request: Request) -> dict[str, Any]:
        from experiments.launch_site_run import evaluate_form_poses
        from experiments.scene_version import scene_data_version
        from experiments.site_edited_store import commit_site_evaluation

        submitted = {**payload.model_dump(exclude={"poses", "source_experiment_id", "expected_revision"}), "scene_name": scene_id}
        poses = [(pose.x, pose.y, pose.theta) for pose in payload.poses]

        def evaluate():
            form = request.app.state.scene_regions.bind(scene_id, "site", submitted)
            if not payload.source_experiment_id and not any(p.adjustment_workspace for p in payload.poses):
                return evaluate_form_poses(form, poses)
            version = scene_data_version(_scene_directory(scene_id))
            if payload.expected_revision and version["scene_revision"] != payload.expected_revision:
                raise ValueError("场景版本已变化，请刷新后重新评价。")
            records = evaluate_form_poses(form, poses)
            items = [{"id": pose.id, "pose": pose.model_dump(), "metrics": metrics}
                     for pose, metrics in zip(payload.poses, records, strict=True)]
            if payload.source_experiment_id:
                commit_site_evaluation(experiments(request).root, payload.source_experiment_id, form, version, items)
            request.app.state.adjustments.observe("site", {**form, "source_experiment_id": payload.source_experiment_id}, version, items)
            return records

        try:
            records = await asyncio.to_thread(_compute_scene, request, scene_id, evaluate)
        except (FileNotFoundError, ValueError) as exc:
            raise HTTPException(
                status_code=422,
                detail={"code": "pose_objectives_rejected", "message": str(exc)},
            ) from exc
        except OSError as exc:
            raise HTTPException(500, detail={"code": "pose_objectives_io_error", "message": "无法读取场景或保存选址评价。"}) from exc
        finally:
            try:
                release_cuda_cache()
            except Exception:
                logger.exception("could not release CUDA cache after pose-objectives")
        return {"items": records}

    @api.post("/scenes/{scene_id}/construction-feasibility-overlay", response_class=Response, responses=PNG_RESPONSE)
    async def scene_construction_feasibility_overlay(
        scene_id: str,
        payload: ConstructionFeasibilityRequest,
        request: Request,
    ) -> Response:
        from experiments.scene_overlays import construction_feasibility_png
        from experiments.scene_store import scene_frame_info

        def render():
            form = request.app.state.scene_regions.bind(scene_id, "site", payload.model_dump())
            content = construction_feasibility_png(scene_id, form)
            return content, scene_frame_info(_scene_directory(scene_id))

        try:
            content, frame = await asyncio.to_thread(_compute_scene, request, scene_id, render)
            content = await asyncio.to_thread(
                lambda: bounded_png(study_domain_png(content, frame), load_default_config().data.display_max_size_px))
        except FileNotFoundError as exc:
            raise HTTPException(
                status_code=404,
                detail={"code": "scene_landuse_missing", "message": str(exc)},
            ) from exc
        except (ValueError, OSError) as exc:
            raise HTTPException(
                status_code=422,
                detail={"code": "construction_feasibility_rejected", "message": str(exc)},
            ) from exc
        return Response(
            content=content,
            media_type="image/png",
            headers={"Cache-Control": "no-store"},
        )

    @api.get("/scenes/{scene_id}/terrain-classification-overlay", response_class=Response, responses={
        200: {**PNG_RESPONSE[200], "headers": {"X-Terrain-Mountain-Percent": {
            "description": "山地像元占最终显示图的百分比", "schema": {"type": "number", "minimum": 0, "maximum": 100},
        }}},
    })
    async def scene_terrain_classification_overlay(
        scene_id: str,
        request: Request,
        mountain_slope_deg: float | None = Query(default=None, ge=0.0, le=90.0),
        relief_factor: float | None = Query(default=None, gt=0),
        valley_strength: ValleyStrength | None = None,
        terrain_method: TerrainMethod = CURRENT_TERRAIN_METHOD,
    ) -> Response:
        from experiments.scene_overlays import terrain_classification_preview

        def render():
            supplied = {"mountain_slope_deg": mountain_slope_deg, "relief_factor": relief_factor,
                        "valley_strength": valley_strength}
            if None in supplied.values():
                saved = request.app.state.routing_engineering.get(scene_id)["terrain"]
                supplied = {"mountain_slope_deg": saved["mountain_slope_deg"], **saved["terrain_options"],
                            **{k: v for k, v in supplied.items() if v is not None}}
            supplied["method"] = terrain_method
            slope = supplied.pop("mountain_slope_deg")
            return terrain_classification_preview(
                scene_id, slope, max_size_px=load_default_config().data.display_max_size_px,
                options=TerrainOptions.model_validate(supplied),
            )

        try:
            content, percent = await asyncio.to_thread(_compute_scene, request, scene_id, render)
        except FileNotFoundError as exc:
            raise HTTPException(
                status_code=404,
                detail={"code": "scene_terrain_source_missing", "message": str(exc)},
            ) from exc
        except (ValueError, OSError) as exc:
            raise HTTPException(
                status_code=422,
                detail={"code": "terrain_classification_overlay_rejected", "message": str(exc)},
            ) from exc
        return Response(
            content=content,
            media_type="image/png",
            headers={"Cache-Control": "no-store", "X-Terrain-Mountain-Percent": f"{percent:.6f}"},
        )

    @api.get("/health", response_model=HealthResponse)
    async def health() -> dict[str, str]:
        return {"status": "ok", "service": "site-modeling-api", "version": "0.1.0"}

    @api.get("/plugins", response_model=PluginCatalogResponse)
    async def plugins(request: Request) -> dict[str, Any]:
        items = await asyncio.to_thread(service(request).list_plugins)
        return {"items": items}

    @api.get("/compute-inventory")
    async def compute_inventory(request: Request) -> dict[str, Any]:
        from backend.app.infrastructure.queue import InMemoryTaskQueue
        from experiments.compute_resources import compute_inventory as probe, load_published_inventory
        if isinstance(service(request).queue, InMemoryTaskQueue):
            return await asyncio.to_thread(probe)
        try:
            return load_published_inventory(request.app.state.experiment_catalog.root / "user-state/worker-compute.json")
        except FileNotFoundError as exc:
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, detail={
                "code": "worker_inventory_unavailable", "message": str(exc)}) from exc

    @api.post("/filter-cases", status_code=201)
    async def save_filter_snapshot(payload: SaveFilterCaseRequest, request: Request) -> dict[str, Any]:
        from backend.app.infrastructure.filter_cases import save_filter_case
        from backend.app.application.adjustment_history import attach_history

        try:
            await asyncio.to_thread(attach_history, payload.snapshot, request.app.state.adjustments, experiments(request))
            case_id = await asyncio.to_thread(save_filter_case, experiments(request).root, payload)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail={"code": "filter_save_rejected", "message": str(exc)}) from exc
        except OSError as exc:
            raise HTTPException(status_code=500, detail={"code": "filter_save_failed", "message": "结果目录不可写，无法保存。"}) from exc
        count = len(payload.snapshot.candidates) if payload.snapshot.scope.get("save_all_candidates") else len(payload.snapshot.retained_ids)
        return {"id": case_id, "name": payload.name, "solution_count": count}

    @api.post("/experiments", status_code=201)
    async def save_experiment(payload: SaveExperimentRequest, request: Request) -> dict[str, Any]:
        form = payload.model_dump(exclude={"name", "source_experiment_id", "fast_save_source_experiment_id", "poses"})
        poses = [pose.model_dump() for pose in payload.poses]
        try:
            form = await asyncio.to_thread(request.app.state.scene_regions.bind, form["scene_name"], "site", form)
            experiment_id = await asyncio.to_thread(
                save_site_case, experiments(request), service(request).repository, payload.name, form, poses,
                payload.source_experiment_id, payload.fast_save_source_experiment_id,
            )
        except ActiveSceneJobs as exc:
            raise _active_scene_jobs_error(exc) from exc
        except InvalidSaveScene as exc:
            raise HTTPException(404, detail={"code": "scene_missing", "message": str(exc)}) from exc
        except SceneBusyError as exc:
            raise HTTPException(409, detail={"code": "scene_busy", "message": "场景正在计算，请稍后重试。"}) from exc
        except (FileNotFoundError, ValueError) as exc:
            raise HTTPException(422, detail={"code": "experiment_save_rejected", "message": str(exc)}) from exc
        except OSError as exc:
            raise HTTPException(500, detail={"code": "experiment_save_failed", "message": "结果目录不可写，无法保存。"}) from exc
        return {"id": experiment_id, "name": payload.name, "solution_count": len(poses)}

    @api.post("/routing/resolve-parameters", response_model=RoutingParameters)
    def resolve_routing_parameters(parameters: RoutingParameters) -> RoutingParameters:
        return parameters

    @api.post("/routing-experiments", status_code=201, responses={409: {"model": ConflictResponse}})
    async def save_routing_experiment(payload: SaveRoutingExperimentRequest, request: Request) -> dict[str, Any]:
        try:
            catalog = experiments(request)
            experiment_id, count = await asyncio.to_thread(
                save_routing_case, catalog, service(request).repository, payload.name, payload.task,
                payload.source_experiment_id, scene_regions=request.app.state.scene_regions, favorites=request.app.state.route_favorite_repository,
                edited_towers=payload.edited_towers, retained_route_ids=payload.retained_route_ids,
                routes=payload.routes, evaluation_job_id=payload.evaluation_job_id, evaluation_job_ids=payload.evaluation_job_ids)
        except SelectionChanged as exc:
            raise HTTPException(409, detail={"code": "building_clusters_changed", "message": str(exc)}) from exc
        except SourceChanged as exc:
            raise source_changed_error(exc) from exc
        except ActiveSceneJobs as exc:
            raise _active_scene_jobs_error(exc) from exc
        except (FileNotFoundError, ValueError) as exc:
            raise HTTPException(422, detail={"code": "experiment_save_rejected", "message": str(exc)}) from exc
        except OSError as exc:
            raise HTTPException(500, detail={"code": "experiment_save_failed", "message": "结果目录不可写，无法保存。"}) from exc
        return {"id": experiment_id, "name": payload.name, "solution_count": count}

    @api.get("/experiments", response_model=list[ExperimentResponse])
    async def list_experiments(request: Request, cases_only: bool = False) -> list[dict[str, Any]]:
        catalog = experiments(request)
        records = await asyncio.to_thread(catalog.list_experiments, cases_only)
        return [
            {
                **record.to_dict(),
                "artifacts": [
                    {
                        **artifact.to_dict(),
                        "url": _artifact_url(record.id, artifact.id),
                    }
                    for artifact in record.artifacts
                ],
            }
            for record in records
        ]

    @api.get("/experiments/{experiment_id}", response_model=ExperimentResponse)
    async def get_experiment(experiment_id: str, request: Request) -> dict[str, Any]:
        try:
            record = await asyncio.to_thread(experiments(request).get_experiment, experiment_id)
        except ExperimentNotFound as exc:
            raise HTTPException(
                status_code=404,
                detail={"code": "experiment_not_found", "message": experiment_id},
            ) from exc
        return {
            **record.to_dict(),
            "artifacts": [
                {
                    **artifact.to_dict(),
                    "url": _artifact_url(record.id, artifact.id),
                }
                for artifact in record.artifacts
            ],
        }

    @api.post("/experiments/{experiment_id}/routing-edits/delete")
    async def delete_routing_edit(experiment_id: str, payload: RoutingEditDeleteRequest, request: Request) -> dict[str, Any]:
        from experiments.routing_edited_store import EditedRoutesError, delete_route
        try:
            document = await asyncio.to_thread(
                delete_route, experiments(request).root, experiment_id, scene_name=payload.scene_name,
                frame_id=payload.frame_id, route_id=payload.route_id, expected_revision=payload.expected_edit_revision,
                favorite_edits=request.app.state.route_favorite_repository.edits)
        except EditedRoutesError as exc:
            raise HTTPException(status_code=409, detail={"code": "routing_edit_rejected", "message": str(exc)}) from exc
        return {"workspace_revision": document["workspace_revision"]}

    @api.delete("/experiments/{experiment_id}")
    async def delete_experiment(experiment_id: str, request: Request) -> dict[str, Any]:
        try:
            await asyncio.to_thread(experiments(request).delete_experiment, experiment_id)
        except ExperimentNotFound as exc:
            raise HTTPException(
                status_code=404,
                detail={"code": "experiment_not_found", "message": experiment_id},
            ) from exc
        except OSError as exc:
            raise HTTPException(
                status_code=500,
                detail={"code": "experiment_delete_failed", "message": "结果目录不可写，无法删除。"},
            ) from exc
        return {"id": experiment_id, "deleted": True}

    @api.get("/experiments/{experiment_id}/artifacts/{artifact_id}")
    async def get_artifact(experiment_id: str, artifact_id: str, request: Request, routing_table: bool = False) -> Response:
        try:
            path, artifact = await asyncio.to_thread(
                experiments(request).resolve_artifact, experiment_id, artifact_id
            )
        except ExperimentNotFound as exc:
            raise HTTPException(
                status_code=404,
                detail={"code": "artifact_not_found", "message": artifact_id},
            ) from exc
        if artifact.name in {"solutions.csv", "pareto_solutions.csv", "routes.json", "workspace_solutions.json",
                              "routes_all_pareto.json", "routing_a5_groups.json", "routing_recommendations.json",
                              "routing_portfolio_manifest.json"}:
            from experiments.auto_result_retention import note_displayed_auto_result
            note_displayed_auto_result(experiments(request).root, experiment_id)
        if routing_table and artifact.name in {"routes.json", "routes_all_pareto.json", "filter_snapshot.json", "routes_edited.json"}:
            from experiments.routing_table_metrics import routing_table_artifact
            document = await asyncio.to_thread(routing_table_artifact, path)
            if document is not None:
                return await asyncio.to_thread(JSONResponse, document, headers={"X-Artifact-Kind": artifact.kind})
        return FileResponse(
            path,
            media_type=media_type_for(path),
            headers={"X-Artifact-Kind": artifact.kind,
                     **({"Cache-Control": "no-store"} if artifact.name == "site_poses_edited.json" else {})},
        )

    @api.post("/jobs", status_code=status.HTTP_202_ACCEPTED, response_model=JobResponse,
              responses={409: {"model": ConflictResponse}})
    async def create_job(payload: JobCreateRequest, request: Request) -> dict[str, Any]:
        from experiments.scene_lock import SceneBusyError

        try:
            config = payload.config
            if payload.plugin_id == "routing.nsga2":
                algorithm = config.get("algorithm", {})
                if isinstance(algorithm, dict) and not {"devices", "cpu_threads"} <= algorithm.keys():
                    from config.routing_task import new_routing_task
                    config = new_routing_task(config, await compute_inventory(request))
            record = await asyncio.to_thread(service(request).create_job, payload.plugin_id, config,
                                             refine_within_scene=payload.refine_within_scene)
        except SelectionChanged as exc:
            raise HTTPException(409, detail={"code": "building_clusters_changed", "message": str(exc)}) from exc
        except SourceChanged as exc:
            raise source_changed_error(exc) from exc
        except SceneBusyError as exc:
            raise HTTPException(status_code=409, detail={"code": "scene_busy",
                "message": "场景正被其他计算读取或写入，请稍后再提交。"}) from exc
        except PluginError as exc:
            raise HTTPException(status_code=400, detail={"code": "invalid_plugin_or_config", "message": str(exc)}) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail={"code": "invalid_config", "message": str(exc)}) from exc
        return record.to_dict()

    @api.post("/jobs/{job_id}/cancel", response_model=JobResponse)
    async def cancel_job(job_id: str, request: Request) -> dict[str, Any]:
        try:
            record = await asyncio.to_thread(service(request).cancel_job, job_id)
        except PluginError as exc:
            raise HTTPException(status_code=404, detail={"code": "job_not_found", "message": str(exc)}) from exc
        return record.to_dict()

    @api.get("/jobs/{job_id}", response_model=JobResponse)
    async def get_job(job_id: str, request: Request) -> dict[str, Any]:
        record = await asyncio.to_thread(service(request).get_job, job_id)
        if record is None:
            raise HTTPException(status_code=404, detail={"code": "job_not_found", "message": job_id})
        return record.to_dict()

    @api.get("/jobs/{job_id}/result")
    async def get_result(job_id: str, request: Request) -> dict[str, Any]:
        record = await asyncio.to_thread(service(request).get_job, job_id)
        if record is None:
            raise HTTPException(status_code=404, detail={"code": "job_not_found", "message": job_id})
        if record.result is None:
            raise HTTPException(status_code=409, detail={"code": "result_not_ready", "message": record.status.value})
        return record.result

    @api.get("/software-update", response_model=SoftwareUpdateStatus)
    async def software_update_status() -> dict[str, Any]:
        return await asyncio.to_thread(read_status)

    @api.post("/software-update", status_code=status.HTTP_202_ACCEPTED, response_model=SoftwareUpdateAccepted)
    async def software_update(body: SoftwareUpdateRequest) -> dict[str, str]:
        try:
            return await asyncio.to_thread(begin_update, body.password)
        except UpdateRejected as exc:
            raise HTTPException(status_code=exc.status, detail={"code": exc.code, "message": exc.message}) from exc

    return api
