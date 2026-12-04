"""Shared power-line datasets and their scene-specific map view."""

from contextlib import contextmanager
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field

from data_tools.shapefile_archive import MAX_ZIP_BYTES, ShapefileImportError
from experiments import power_line_catalog as catalog
from experiments.scene_files import scene_directory, scenes_root
from experiments.scene_lock import scene_write_lock

router = APIRouter()
Distance = Annotated[float, Field(ge=0, allow_inf_nan=False)]


class Confirmation(BaseModel):
    token: str = Field(pattern=r"^[0-9a-f]{32}$")


class Choice(BaseModel):
    dataset_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    reach_m: Distance


@contextmanager
def import_errors():
    try:
        yield
    except catalog.SourceChanged as exc:
        raise HTTPException(409, detail=str(exc)) from exc
    except ShapefileImportError as exc:
        raise HTTPException(exc.status, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(404, detail="共享电力线文件或场景缺失") from exc
    except ValueError as exc:
        raise HTTPException(422, detail=str(exc)) from exc


@router.get("/power-line-datasets")
def list_datasets():
    return {"items": list(catalog.datasets(scenes_root()).values())}


@router.post("/power-line-datasets/preview")
def preview_dataset(file: UploadFile = File(...), scene_id: str = Form(...), name: str = Form(""),
                    dataset_id: str | None = Form(None), reach_m: float = Form(ge=0, allow_inf_nan=False)):
    with import_errors():
        root = scenes_root()
        scene = scene_directory(root, scene_id)
        with scene_write_lock(scene.name, scene.parent, blocking=True):
            frame = catalog.scene_grid(scene)
        return catalog.preview_dataset(root, name, dataset_id, file.filename or "", file.file.read(MAX_ZIP_BYTES + 1),
                                       frame, reach_m)


@router.post("/power-line-datasets/confirm")
def confirm_dataset(payload: Confirmation):
    with import_errors():
        return catalog.publish_dataset(scenes_root(), payload.token)


@router.get("/scenes/{scene_id}/power-lines")
def scene_lines(scene_id: str, reach_m: float = Query(ge=0, allow_inf_nan=False), preview_id: str | None = None):
    with import_errors():
        scene = scene_directory(scenes_root(), scene_id)
        with scene_write_lock(scene.name, scene.parent, blocking=True):
            return catalog.scene_sources(scene, catalog.scene_grid(scene), reach_m, preview_id=preview_id)


@router.put("/scenes/{scene_id}/power-lines/source")
def choose_source(scene_id: str, payload: Choice):
    with import_errors():
        scene = scene_directory(scenes_root(), scene_id)
        return catalog.choose_source(scene, payload.dataset_id, payload.reach_m)
