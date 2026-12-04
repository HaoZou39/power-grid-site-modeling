"""Map review of dense building groups."""

from contextlib import contextmanager
from typing import Annotated

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from experiments import building_cluster_zones as clusters
from experiments.scene_files import scene_directory, scenes_root
from experiments.scene_lock import scene_write_lock

router = APIRouter(prefix="/scenes/{scene_id}/building-clusters")


class Preview(BaseModel):
    gap_m: float | None = Field(default=None, gt=0, le=100)
    min_coverage: float | None = Field(default=None, gt=0, le=1)


class Selection(BaseModel):
    generation: str = Field(pattern=r"^[0-9a-f]{64}$")
    expected_revision: Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")] | None
    ids: list[Annotated[str, Field(pattern=r"^[0-9a-f]{16}$")]]


@contextmanager
def locked_scene(scene_id):
    try:
        scene = scene_directory(scenes_root(), scene_id)
        if not scene.is_dir():
            raise FileNotFoundError(scene)
        with scene_write_lock(scene.name, scene.parent, blocking=True):
            yield scene
    except FileNotFoundError as exc:
        raise HTTPException(404, detail="场景或楼群分析所需数据缺失") from exc
    except clusters.SelectionChanged as exc:
        raise HTTPException(409, detail={"code": "building_clusters_changed", "message": str(exc)}) from exc
    except ValueError as exc:
        raise HTTPException(422, detail=str(exc)) from exc


@router.get("")
def cluster_state(scene_id: str):
    with locked_scene(scene_id) as scene:
        return clusters.state(scene)


@router.post("/preview")
def cluster_preview(scene_id: str, payload: Preview):
    with locked_scene(scene_id) as scene:
        return clusters.preview(scene, **payload.model_dump())


@router.put("/selection")
def cluster_selection(scene_id: str, payload: Selection):
    with locked_scene(scene_id) as scene:
        return clusters.publish(scene, payload.generation, payload.expected_revision, payload.ids)
