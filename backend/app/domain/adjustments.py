"""Geometry, evaluation identity and final differences for a human adjustment round."""

from __future__ import annotations

import hashlib
import json
import math
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, model_validator

Name = Annotated[str, Field(min_length=1)]
Problem = Literal["site", "routing"]
SITE_FIELDS = ("rect_w_m", "rect_h_m", "mountain_policy", "field_policy", "field_cost",
               "exclusion_zones", "feasible_zones", "include_demand", "diagonal_access", "road_setback_m",
               "water_setback_m", "highway_setback_m", "max_elevation_m", "origin_x", "origin_y")


class AdjustmentModel(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class SiteGeometry(AdjustmentModel):
    x: FiniteFloat
    y: FiniteFloat
    theta: FiniteFloat


class Vertex(AdjustmentModel):
    id: Name
    role: Literal["start", "tower", "end"]
    x: FiniteFloat
    y: FiniteFloat


class LineGeometry(AdjustmentModel):
    points: list[Vertex] = Field(min_length=2)

    @model_validator(mode="after")
    def validate_vertices(self):
        if ([p.role for p in self.points] != ["start", *(["tower"] * (len(self.points) - 2)), "end"]
                or len({p.id for p in self.points}) != len(self.points)):
            raise ValueError("线路点身份或顺序无效")
        return self


class Evaluation(AdjustmentModel):
    metrics: dict[str, FiniteFloat | None]
    feasible: bool


class AdjustmentSide(AdjustmentModel):
    geometry: SiteGeometry | LineGeometry
    scene_revision: Name
    conditions: dict[str, Any]
    evaluation: Evaluation | None = None


class Grid(BaseModel):
    crs: Name
    transform: tuple[FiniteFloat, FiniteFloat, FiniteFloat, FiniteFloat, FiniteFloat, FiniteFloat]
    width: int = Field(gt=0)
    height: int = Field(gt=0)


class AdjustmentRound(AdjustmentModel):
    grid: Grid
    scene_name: Name
    frame_id: Name
    problem_type: Problem
    workspace_id: Name
    source_experiment_id: Name | None = None
    candidate_id: Name
    before: AdjustmentSide
    after: AdjustmentSide

    @model_validator(mode="after")
    def validate_geometry(self):
        cls = SiteGeometry if self.problem_type == "site" else LineGeometry
        if not all(isinstance(side.geometry, cls) for side in (self.before, self.after)):
            raise ValueError("调整类型与几何不一致")
        return self


class SaveAdjustment(AdjustmentRound):
    id: Name
    reason: str = Field(min_length=1)


class ArchivedAdjustment(SaveAdjustment):
    created_at: Name
    changes: list[dict[str, Any]]
    metric_changes: dict[str, FiniteFloat] | None


def changes(item: AdjustmentRound) -> list[dict]:
    before, after = item.before.geometry, item.after.geometry
    if isinstance(before, SiteGeometry):
        rows = []
        distance = math.hypot(after.x - before.x, after.y - before.y)
        if distance:
            rows.append({"kind": "move_site", "distance_m": distance, "dx_m": after.x - before.x, "dy_m": after.y - before.y})
        rotation = math.degrees(math.remainder(after.theta - before.theta, 2 * math.pi))
        if rotation:
            rows.append({"kind": "rotate_site", "rotation_deg": rotation,
                         "direction": "顺时针" if rotation > 0 else "逆时针"})
        return rows
    if [(p.role, p.x, p.y) for p in before.points] == [(p.role, p.x, p.y) for p in after.points]:
        return []
    if any(before.points[i] != after.points[i] for i in (0, -1)):
        raise ValueError("调整线路时不能更换接入点")
    old = {p.id: (i, p) for i, p in enumerate(before.points) if p.role == "tower"}
    new = {p.id: (i, p) for i, p in enumerate(after.points) if p.role == "tower"}
    rows = []
    for key in dict.fromkeys([*old, *new]):
        a, b = old.get(key), new.get(key)
        if a and b and a[1] == b[1]:
            continue
        row = {"tower_id": key, "before_number": a[0] if a else None, "after_number": b[0] if b else None}
        if a and b:
            row.update(kind="move_tower", distance_m=math.hypot(a[1].x - b[1].x, a[1].y - b[1].y))
        else:
            row["kind"] = "add_tower" if b else "delete_tower"
        rows.append(row)
    return rows


def conditions(problem, form, excluded_line=None, points=None):
    if problem == "site":
        return {key: form.get(key) for key in SITE_FIELDS}
    from experiments.routing_reevaluation import EVALUATION_FIELDS
    fields = {key: form.get(key) for key in EVALUATION_FIELDS}
    fields["tower_overrides"] = (form.get("tower_overrides", []) if points is None else
                                 [[i, p["tower_type_override"]] for i, p in enumerate(points) if p.get("tower_type_override")])
    lines = fields.get("existing_power_lines") or []
    fields["existing_power_lines"] = sorted((line for line in lines if line["id"] != excluded_line), key=lambda line: line["id"])
    return fields


def _canonical(value):
    # JSON from browsers represents an integral float as an integer.
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, dict):
        return {k: _canonical(v) for k, v in value.items() if v is not None}
    if isinstance(value, (list, tuple)):
        return [_canonical(v) for v in value]
    return value


def digest(value):
    raw = json.dumps(_canonical(value), ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()


def evaluation_key(scene, mode, workspace, candidate, frame, revision, settings, geometry):
    if "points" in geometry:
        geometry = [[p["role"], p["x"], p["y"]] for p in geometry["points"]]
    else:
        geometry = {key: geometry[key] for key in ("x", "y", "theta")}
    return digest([scene, mode, workspace, candidate, frame, revision, settings, geometry])


def present_record(record):
    a, b = record["before"], record["after"]
    comparable = a["scene_revision"] == b["scene_revision"] and digest(a["conditions"]) == digest(b["conditions"])
    delta = None
    if comparable and a["evaluation"] and b["evaluation"]:
        left, right = a["evaluation"]["metrics"], b["evaluation"]["metrics"]
        delta = {k: right[k] - v for k, v in left.items() if v is not None and right.get(k) is not None}
    return {**record, "metric_changes": delta}
