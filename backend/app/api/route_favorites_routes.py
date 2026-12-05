from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.app.api.favorites_routes import _validate_scene, _writable_scene
from backend.app.infrastructure.route_favorites import scene_routing_frame

router = APIRouter(prefix="/api/v1/scenes/{scene_id}/route-favorites", tags=["route-favorites"])


class GeographicPoint(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lng: float = Field(ge=-180, le=180, allow_inf_nan=False)
    lat: float = Field(ge=-90, le=90, allow_inf_nan=False)


class RouteFavoriteCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    points: list[GeographicPoint] = Field(min_length=2)
    experiment_id: str | None = None
    route_id: str | None = None
    geometry_hash: str | None = None

    @model_validator(mode="after")
    def distinct_neighbors(self):
        if any(a == b for a, b in zip(self.points, self.points[1:])):
            raise ValueError("线路连续顶点不能重合")
        if (self.experiment_id is None) != (self.route_id is None):
            raise ValueError("收藏来源需要同时提供实验和线路。")
        return self


@router.get("")
def list_favorites(scene_id: str, request: Request):
    _validate_scene(scene_id)
    return request.app.state.route_favorite_repository.list_for_scene(scene_id)


@router.post("", status_code=201)
def create_favorite(scene_id: str, payload: RouteFavoriteCreate, request: Request):
    with _writable_scene(scene_id):
        try:
            frame = scene_routing_frame(scene_id)
            for point in payload.points:
                frame.to_local(point.lng, point.lat)
        except (ValueError, FileNotFoundError) as exc:
            raise HTTPException(422, detail={"code": "invalid_route", "message": str(exc)}) from exc
        return request.app.state.route_favorite_repository.create(
            scene_id, [point.model_dump() for point in payload.points], experiment_id=payload.experiment_id,
            route_id=payload.route_id, geometry_hash=payload.geometry_hash)


@router.delete("/{favorite_id}", status_code=204)
def delete_favorite(scene_id: str, favorite_id: str, request: Request):
    with _writable_scene(scene_id):
        if not request.app.state.route_favorite_repository.delete(scene_id, favorite_id):
            raise HTTPException(404, detail={"code": "favorite_not_found", "message": "收藏线路不存在"})
