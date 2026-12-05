"""Read and edit the four persistent map regions of a scene."""

from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, FiniteFloat

from backend.app.api.favorites_routes import _validate_scene, _writable_scene
from backend.app.infrastructure.scene_regions import RegionConflict
from experiments.scene_lock import SceneBusyError
from experiments.scene_store import scene_directory, scene_frame_info, scenes_root

router = APIRouter(prefix="/api/v1/scenes/{scene_id}/regions", tags=["scene regions"])
Identity = Annotated[str, Field(min_length=1, max_length=128)]
Point = tuple[FiniteFloat, FiniteFloat]


class RegionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: Identity
    kind: Literal["feasible", "exclusion", "no_cross", "no_tower"]
    points: list[Point] = Field(min_length=3)


class StoredRegion(RegionInput):
    frame_id: str
    geographic_points: list[Point]


class RegionUndo(BaseModel):
    operation_id: Identity
    region: StoredRegion


class RegionEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operation_id: Identity
    frame_id: Identity
    add: list[RegionInput] = Field(default_factory=list)
    remove: list[Identity] = Field(default_factory=list)
    restore: RegionUndo | None = None


@router.get("", response_model=list[StoredRegion])
def list_regions(scene_id: str, request: Request):
    _validate_scene(scene_id)
    return request.app.state.scene_regions.list_for_scene(scene_id)


@router.patch("", response_model=list[StoredRegion])
def edit_regions(scene_id: str, edit: RegionEdit, request: Request):
    repository = request.app.state.scene_regions
    try:
        with _writable_scene(scene_id):
            frame = scene_frame_info(scene_directory(scenes_root(), scene_id))
            if not frame or frame["frame_id"] != edit.frame_id:
                raise RegionConflict("场景网格已变化，请重新载入场景。")
            repository.apply(scene_id, frame, edit.operation_id, [r.model_dump() for r in edit.add], edit.remove,
                             edit.restore.model_dump() if edit.restore else None)
            return repository.list_for_scene(scene_id)
    except (RegionConflict, SceneBusyError) as exc:
        raise HTTPException(409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, detail=str(exc)) from exc
