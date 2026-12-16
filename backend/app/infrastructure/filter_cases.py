"""Immutable, self-contained decision snapshots; no evaluator or optimizer dependency."""

from __future__ import annotations

from datetime import datetime, timezone
import math
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, model_serializer, model_validator

from backend.app.domain.adjustments import ArchivedAdjustment


class SnapshotModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FilterCandidate(SnapshotModel):
    adjustments: list[ArchivedAdjustment] | None = None
    id: str = Field(min_length=1)
    original_number: int = Field(ge=1)
    metrics: dict[str, FiniteFloat | None]
    geometry: dict[str, Any]
    data: dict[str, Any]


class FilterSort(SnapshotModel):
    key: str = Field(min_length=1)
    direction: Literal["ascending", "descending", "original"]


class FilterStage(FilterSort):
    lower: FiniteFloat
    upper: FiniteFloat
    retained_count: int = Field(ge=0)
    lowerOpen: bool = Field(default=False, description="An open lower bound follows the current minimum. Older snapshots omit this field.")
    upperOpen: bool = Field(default=False, description="An open upper bound follows the current maximum. Older snapshots omit this field.")

    @model_serializer(mode="wrap")
    def serialize_stage(self, handler):
        data = handler(self)
        if not data.get("lowerOpen"):
            data.pop("lowerOpen", None)
        if not data.get("upperOpen"):
            data.pop("upperOpen", None)
        return data


class FilterScope(SnapshotModel):
    candidate_ids: list[str]
    retained_ids: list[str]
    stages: list[FilterStage]
    display_sort: FilterSort | None


class FilterSnapshot(SnapshotModel):
    schema_version: Literal[1]
    problem_type: Literal["site", "routing"]
    scene_name: str = Field(min_length=1)
    source_experiment_id: str | None
    scene_version: dict[str, Any]
    captured_at: datetime
    scope: dict[str, Any]
    context: dict[str, Any]
    candidates: list[FilterCandidate] = Field(min_length=1)
    retained_ids: list[str]
    stages: list[FilterStage]
    display_sort: FilterSort | None
    ranking_scopes: dict[str, FilterScope] | None = None

    @model_validator(mode="after")
    def verify_selection(self) -> "FilterSnapshot":
        ids = [item.id for item in self.candidates]
        if len(set(ids)) != len(ids):
            raise ValueError("候选编号重复")
        numbers = [item.original_number for item in self.candidates]
        if len(set(numbers)) != len(numbers):
            raise ValueError("候选显示编号重复")
        if any(item.data.get("id") != item.id or (
            self.problem_type == "routing" and "number" in item.data and item.data["number"] != item.original_number
        ) for item in self.candidates):
            raise ValueError("候选身份与内部数据编号不一致")
        self.verify_rankings({item.id: item.metrics for item in self.candidates})
        return self

    def verify_rankings(self, metrics: dict[str, dict[str, float | None]]) -> None:
        limit = self.scope.get("max_tortuosity")
        if limit is not None and (self.ranking_scopes is None or type(limit) not in (int, float)
                                  or limit < 1 or limit > sys.float_info.max or not math.isfinite(limit)):
            raise ValueError("走廊曲折系数上限须为不小于 1 的有限数")
        if self.ranking_scopes is None:
            _verify_ranking(list(metrics), metrics, self.stages, self.display_sort, self.retained_ids)
            return
        if self.problem_type != "routing" or self.stages or self.display_sort:
            raise ValueError("走廊独立筛选不能混用全局轮次")
        scopes = self.ranking_scopes.values()
        scoped_ids = [key for scope in scopes for key in scope.candidate_ids]
        if len(scoped_ids) != len(metrics) or set(scoped_ids) != metrics.keys():
            raise ValueError("走廊范围必须完整且不重复地覆盖全部候选")
        for scope in scopes:
            _verify_ranking(scope.candidate_ids, metrics, scope.stages, scope.display_sort, scope.retained_ids, limit)
        if self.retained_ids != [key for scope in scopes for key in scope.retained_ids]:
            raise ValueError("最终保留顺序与各走廊筛选记录不一致")


def _verify_ranking(ids: list[str], metrics: dict[str, dict[str, float | None]], stages: list[FilterStage],
                    display_sort: FilterSort | None, retained_ids: list[str], limit: float | None = None) -> None:
    if not ids:
        raise ValueError("筛选范围必须包含候选")
    if len({stage.key for stage in stages}) != len(stages):
        raise ValueError("筛选指标重复")
    order = {value: index for index, value in enumerate(ids)}

    def sort(items: list[str], rule: FilterSort) -> list[str]:
        def key(item_id: str) -> tuple:
            value = metrics[item_id].get(rule.key)
            return (value is None, 0 if value is None or rule.direction == "original"
                    else value * (-1 if rule.direction == "descending" else 1), order[item_id])
        return sorted(items, key=key)

    active = ids
    for stage in stages:
        lower = float("-inf") if stage.lowerOpen else stage.lower
        upper = float("inf") if stage.upperOpen else stage.upper
        if lower > upper:
            raise ValueError("筛选下界不能大于上界")
        active = [key for key in sort(active, stage)
                  if (value := metrics[key].get(stage.key)) is not None and lower <= value <= upper]
        if len(active) != stage.retained_count:
            raise ValueError("轮次保留数量与候选快照不一致")
    if display_sort:
        active = sort(active, display_sort)
    if limit is not None:
        active = [key for key in active if (k := metrics[key].get("tortuosity_k")) is not None and k <= limit]
    if active != retained_ids:
        raise ValueError("最终保留顺序与筛选记录不一致")


class SaveFilterCaseRequest(SnapshotModel):
    name: str = Field(min_length=1, max_length=200)
    snapshot: FilterSnapshot


def save_filter_case(root: Path, request: SaveFilterCaseRequest) -> str:
    from experiments.case_artifacts import write_documents
    from experiments.filter_case_artifacts import write_filter_artifacts
    snapshot = request.snapshot
    name = request.name.strip()
    if not name or (not snapshot.retained_ids and not snapshot.scope.get("save_all_candidates")):
        raise ValueError("名称和保存方案不能为空")
    case_id = f"saved-{uuid4().hex}"
    root.mkdir(parents=True, exist_ok=True)
    summary = {
        "display_name": name, "algorithm": "filter_snapshot", "is_case": True,
        "case_kind": "filter_result", "problem_type": snapshot.problem_type,
        "scene_name": snapshot.scene_name, "n_solutions": len(snapshot.candidates) if snapshot.scope.get("save_all_candidates") else len(snapshot.retained_ids),
        "retained_count": len(snapshot.retained_ids),
        "candidate_count": len(snapshot.candidates), "source_experiment_id": snapshot.source_experiment_id,
        "saved_at": datetime.now(timezone.utc).isoformat(),
        "data_version": snapshot.scene_version,
    }
    # Publish only after all domain files and the trace are complete.
    with TemporaryDirectory(prefix=".filter-case-", dir=root) as staging:
        folder = Path(staging) / "case"
        folder.mkdir()
        captured = snapshot.model_dump(mode="json")
        for candidate in captured["candidates"]:
            if candidate["adjustments"] is None:
                del candidate["adjustments"]
        if snapshot.problem_type == "routing":
            from experiments.routing_table_metrics import bind_filter_geometry
            from experiments.routing_edited_store import inherit_source_icing_costs
            task = captured["context"].get("task")
            if isinstance(task, dict):
                captured["context"]["task"] = inherit_source_icing_costs(root, snapshot.source_experiment_id, task)
            bind_filter_geometry(captured, root / case_id)
            # Geometry binding updates K. Check the archived metrics against the original selection.
            snapshot.verify_rankings({row["id"]: row["metrics"] for row in captured["candidates"]})
        write_filter_artifacts(folder, captured, summary)
        write_documents(folder, {"filter_snapshot.json": captured})
        folder.rename(root / case_id)
    return case_id
