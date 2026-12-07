"""Shared power-line datasets and their scene-specific map view."""

from contextlib import contextmanager

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field

from backend.app.api.conflicts import ConflictResponse, source_changed_error
from backend.app.api.power_line_responses import (
    PowerDataset, PowerDatasetList, PowerDatasetPreview, PowerExclusionChange, PowerExclusionPreview, ScenePowerLayer,
)
from config.power_line_exclusions import PowerLineSelection
from data_tools.shapefile_archive import MAX_ZIP_BYTES, ShapefileImportError
from experiments import power_line_catalog as catalog
from experiments.scene_files import scene_directory, scenes_root
from experiments.scene_lock import scene_write_lock

router = APIRouter()


class Confirmation(BaseModel):
    token: str = Field(pattern=r"^[0-9a-f]{32}$")


@contextmanager
def import_errors():
    try:
        yield
    except catalog.SourceChanged as exc:
        raise source_changed_error(exc) from exc
    except ShapefileImportError as exc:
        raise HTTPException(exc.status, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(404, detail="共享电力线文件或场景缺失") from exc
    except ValueError as exc:
        raise HTTPException(422, detail=str(exc)) from exc


@router.get("/power-line-datasets", response_model=PowerDatasetList)
def list_datasets():
    return {"items": list(catalog.datasets(scenes_root()).values())}


@router.post("/power-line-datasets/preview", response_model=PowerDatasetPreview)
def preview_dataset(file: UploadFile = File(...), scene_id: str = Form(...), name: str = Form(""),
                    dataset_id: str | None = Form(None), reach_m: float = Form(ge=0, allow_inf_nan=False)):
    with import_errors():
        root = scenes_root()
        scene = scene_directory(root, scene_id)
        with scene_write_lock(scene.name, scene.parent, blocking=True):
            frame = catalog.scene_grid(scene)
        return catalog.preview_dataset(root, name, dataset_id, file.filename or "", file.file.read(MAX_ZIP_BYTES + 1),
                                       frame, reach_m)


@router.post("/power-line-datasets/confirm", response_model=PowerDataset, responses={409: {"model": ConflictResponse}})
def confirm_dataset(payload: Confirmation):
    with import_errors():
        return catalog.publish_dataset(scenes_root(), payload.token)


@router.get("/scenes/{scene_id}/power-lines", response_model=ScenePowerLayer)
def scene_lines(scene_id: str, reach_m: float = Query(ge=0, allow_inf_nan=False)):
    with import_errors():
        scene = scene_directory(scenes_root(), scene_id)
        with scene_write_lock(scene.name, scene.parent, blocking=True):
            return catalog.scene_sources(scene, catalog.scene_grid(scene), reach_m)


def _exclusion(scene_id, selection, apply):
    with import_errors():
        scene = scene_directory(scenes_root(), scene_id)
        with scene_write_lock(scene.name, scene.parent, blocking=True):
            return catalog.edit_scene_exclusion(scene, selection, apply=apply)


@router.post("/scenes/{scene_id}/power-line-exclusions/preview", response_model=PowerExclusionPreview,
             responses={409: {"model": ConflictResponse}})
def preview_exclusion(scene_id: str, selection: PowerLineSelection):
    return _exclusion(scene_id, selection, False)


@router.post("/scenes/{scene_id}/power-line-exclusions", response_model=PowerExclusionChange,
             responses={409: {"model": ConflictResponse}})
def apply_exclusion(scene_id: str, selection: PowerLineSelection):
    return _exclusion(scene_id, selection, True)
