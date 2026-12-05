"""Read and edit scene map regions, including reviewed building clusters."""

from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, model_validator

from backend.app.api.favorites_routes import _validate_scene, _writable_scene
from backend.app.infrastructure.scene_regions import RegionConflict
from config.project_config import BuildingClusterConfig
from experiments import building_cluster_zones as clusters
from experiments.scene_files import scene_directory, scene_frame_info, scenes_root
from experiments.scene_lock import SceneBusyError, scene_write_lock

router = APIRouter(prefix="/api/v1/scenes/{scene_id}/regions", tags=["scene regions"])
Identity = Annotated[str, Field(min_length=1, max_length=128)]
ClusterId = Annotated[str, Field(pattern=r"^[0-9a-f]{16}$")]
Point = tuple[FiniteFloat, FiniteFloat]


class RegionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: Identity
    kind: Literal["feasible", "exclusion", "no_cross", "no_tower"]
    points: list[Point] = Field(min_length=3)


class StoredRegion(RegionInput):
    frame_id: str
    geographic_points: list[Point]


class ConfirmedCluster(BaseModel):
    kind: Literal["building_cluster"]
    id: ClusterId
    rings: list[list[Point]]
    area_m2: float
    patches: int
    coverage: float


class ClusterSource(BaseModel):
    frame_id: str | None
    scene_revision: str


class ClusterPinInfo(BaseModel):
    digest: str
    source: ClusterSource
    parameters: BuildingClusterConfig


class ClusterReviewInfo(BaseModel):
    revision: str | None
    needs_review: bool
    defaults: BuildingClusterConfig
    pin: ClusterPinInfo | None


class RegionCatalog(BaseModel):
    regions: list[StoredRegion | ConfirmedCluster]
    building_review: ClusterReviewInfo
    cluster_frame_id: str | None


class RegionUndo(BaseModel):
    operation_id: Identity
    region: StoredRegion


class ClusterErase(BaseModel):
    id: ClusterId
    expected_revision: Identity


class ClusterUndo(BaseModel):
    id: ClusterId
    operation_id: Identity


class RegionEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operation_id: Identity
    frame_id: Identity
    add: list[RegionInput] = Field(default_factory=list)
    remove: list[Identity] = Field(default_factory=list)
    restore: RegionUndo | None = None
    erase_cluster: ClusterErase | None = None
    restore_cluster: ClusterUndo | None = None

    @model_validator(mode="after")
    def single_cluster_operation(self):
        if self.erase_cluster or self.restore_cluster:
            if self.add or self.remove or self.restore or (self.erase_cluster and self.restore_cluster):
                raise ValueError("一次只能删除或恢复一片已确认楼群。")
        return self


def _regions(repository, scene, catalog, frame=None):
    records = repository.list_for_scene(scene.name)
    if not catalog:
        return records
    review = clusters.state(scene, allow_unprepared=True)
    pin = review["pin"]
    if pin:
        frame = frame or scene_frame_info(scene)
        records.extend({"kind": "building_cluster", **zone} for zone in pin["zones"])
        review["pin"] = {key: value for key, value in pin.items() if key != "zones"}
    return {"regions": records, "building_review": review, "cluster_frame_id": frame["frame_id"] if pin and frame else None}


@router.get("", response_model=RegionCatalog | list[StoredRegion])
def list_regions(scene_id: str, request: Request, catalog: bool = False):
    _validate_scene(scene_id)
    scene = scene_directory(scenes_root(), scene_id)
    with scene_write_lock(scene.name, scene.parent, blocking=True):
        return _regions(request.app.state.scene_regions, scene, catalog)


@router.patch("", response_model=RegionCatalog | list[StoredRegion])
def edit_regions(scene_id: str, edit: RegionEdit, request: Request, catalog: bool = False):
    repository = request.app.state.scene_regions
    try:
        with _writable_scene(scene_id):
            scene = scene_directory(scenes_root(), scene_id)
            frame = scene_frame_info(scene)
            if not frame or (frame["frame_id"] != edit.frame_id and edit.frame_id not in frame.get("legacy_frame_ids", [])):
                raise RegionConflict("场景网格已变化，请重新载入场景。")
            if edit.erase_cluster:
                clusters.edit_confirmed(scene, edit.operation_id, edit.erase_cluster.id,
                                        expected_revision=edit.erase_cluster.expected_revision)
            elif edit.restore_cluster:
                clusters.edit_confirmed(scene, edit.operation_id, edit.restore_cluster.id,
                                        undo_operation=edit.restore_cluster.operation_id)
            else:
                repository.apply(scene_id, frame, edit.operation_id, [r.model_dump() for r in edit.add], edit.remove,
                                 edit.restore.model_dump() if edit.restore else None)
            return _regions(repository, scene, catalog, frame)
    except clusters.SelectionChanged as exc:
        raise HTTPException(409, detail={"code": "building_clusters_changed", "message": str(exc)}) from exc
    except (RegionConflict, SceneBusyError) as exc:
        raise HTTPException(409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, detail=str(exc)) from exc
