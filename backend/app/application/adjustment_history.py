"""Combine a case's frozen history with rounds recorded in that workspace."""

import json

from backend.app.domain.adjustments import ArchivedAdjustment
from backend.app.infrastructure.experiment_catalog import ExperimentNotFound


def frozen_history(catalog, workspace, scene, mode):
    if not workspace or not workspace.startswith("saved-"):
        return {}
    try:
        path, _ = catalog.resolve_artifact(workspace, "filter_snapshot.json")
        snapshot = json.loads(path.read_text(encoding="utf-8"))
    except (ExperimentNotFound, FileNotFoundError):
        return {}
    if snapshot["scene_name"] != scene or snapshot["problem_type"] != mode:
        return {}
    return {row["id"]: row["adjustments"] for row in snapshot["candidates"] if row.get("adjustments")}


def read_history(repository, catalog, scene, mode, workspace=None, candidate=None):
    frozen = frozen_history(catalog, workspace, scene, mode)
    records = {row["id"]: row for key, rows in frozen.items() if candidate is None or key == candidate for row in rows}
    for row in repository.history(scene, mode, workspace, candidate):
        records[row["id"]] = row
    return sorted(records.values(), key=lambda r: (r["created_at"], r["id"]), reverse=True)


def attach_history(snapshot, repository, catalog):
    parent = snapshot.source_experiment_id
    inherited = frozen_history(catalog, parent, snapshot.scene_name, snapshot.problem_type)
    grouped = {}
    sources = {row.data.get("adjustment_workspace") or parent for row in snapshot.candidates}
    for source in sources - {None}:
        for record in repository.history(snapshot.scene_name, snapshot.problem_type, source):
            if record["workspace_id"] == source:
                grouped.setdefault((source, record["candidate_id"]), []).append(record)
    for row in snapshot.candidates:
        source = row.data.get("adjustment_workspace") or parent
        supplied = [record.model_dump(mode="json") for record in row.adjustments or []]
        existing = inherited.get(row.id, supplied) if source == parent else []
        records = {r["id"]: r for r in [*existing, *grouped.get((source, row.id), [])]}
        if any(r["scene_name"] != snapshot.scene_name or r["problem_type"] != snapshot.problem_type
               or r["candidate_id"] != row.id for r in records.values()):
            raise ValueError("调整历史与案例候选身份不一致")
        row.adjustments = [ArchivedAdjustment.model_validate(r) for r in records.values()] or None
