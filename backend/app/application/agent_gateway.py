"""Adapt existing read-only services into the assistant's tool context."""

from __future__ import annotations

from backend.app.domain.plugins import PluginRegistry
from backend.app.infrastructure.experiment_catalog import ExperimentCatalog

from agent.memory import MemoryEntry
from agent.preference.store import defaults_path, load_choices, load_defaults, preference_path
from agent.tools import ToolContext
from agent.workspace import WorkspaceSnapshot


def live_tool_context(
    snapshot: WorkspaceSnapshot,
    catalog: ExperimentCatalog,
    registry: PluginRegistry,
    memory: list[MemoryEntry] | None = None,
    memory_enabled: bool = True,
    adjustments=None,
) -> ToolContext:
    def list_scenes() -> list[dict]:
        from experiments.scene_store import list_scenes as read_scenes

        return read_scenes()

    def list_experiments() -> list[dict]:
        return [
            {
                "id": record.id,
                "name": record.name,
                "algorithm": record.algorithm,
                "modified_at": record.modified_at,
                "summary": record.summary,
            }
            for record in catalog.list_experiments()
        ]

    def get_experiment(experiment_id: str) -> dict:
        return catalog.get_experiment(experiment_id).to_dict()

    def list_plugins() -> list[dict]:
        return [spec.to_dict() for spec in registry.list_specs()]

    def evaluate_pose(x: float, y: float, theta: float) -> dict:
        from experiments.scene_store import scene_directory, scenes_root
        from experiments.site_report import build_site_report

        origin = None
        if snapshot.origin is not None:
            origin = (snapshot.origin.x, snapshot.origin.y)
        constraint_form = {
            "mountain_policy": snapshot.policies.mountain_policy,
            "field_policy": snapshot.policies.field_policy,
            "field_cost": snapshot.policies.field_cost,
            "exclusion_zones": [
                {"points": [[point.x, point.y] for point in region.ring]}
                for region in snapshot.regions
                if region.kind == "exclusion"
            ],
            "feasible_zones": [
                {"points": [[point.x, point.y] for point in region.ring]}
                for region in snapshot.regions
                if region.kind == "feasible"
            ],
        }
        report = build_site_report(
            scene_directory(scenes_root(None), snapshot.scene_name),
            x,
            y,
            theta,
            snapshot.building.width_m,
            snapshot.building.height_m,
            origin,
            constraint_form=constraint_form,
        )
        # The polyline is for the map. The model only needs the measured numbers.
        return {key: value for key, value in report.items() if key != "haul_path"}

    def footprint_terrain(x: float, y: float, theta: float) -> dict:
        from experiments.scene_store import scene_directory, scenes_root
        from experiments.site_report import build_footprint_terrain

        return build_footprint_terrain(
            scene_directory(scenes_root(None), snapshot.scene_name),
            x,
            y,
            theta,
            snapshot.building.width_m,
            snapshot.building.height_m,
        )

    def list_adjustments(experiment_id=None, candidate_id=None, offset=0):
        from backend.app.application.adjustment_history import read_history
        from backend.app.infrastructure.adjustments import AdjustmentRepository
        from backend.app.infrastructure.user_state_database import favorites_db_path
        store = adjustments if adjustments is not None else AdjustmentRepository(favorites_db_path())
        if type(offset) is not int or offset < 0:
            raise ValueError("offset 必须是非负整数")
        if candidate_id and experiment_id is None:
            pose = next((p for p in snapshot.poses if p.id == candidate_id), None)
            experiment_id = (pose.adjustment_workspace if pose else None) or snapshot.experiment_id
        rows = read_history(store, catalog, snapshot.scene_name, snapshot.problem_type, experiment_id, candidate_id)
        batch = []
        for row in rows[offset:offset + 10]:
            # Engineering constraints and full polylines stay in the archive. The conversation needs the changed vertices.
            entry = {key: row[key] for key in ("id", "created_at", "reason", "workspace_id", "source_experiment_id",
                                                "candidate_id", "changes", "metric_changes", "frame_id")}
            entry["coordinate_convention"] = "场景局部米坐标，x 向右，y 向下；站址 theta 单位弧度，角度增加表示顺时针。"
            towers = {change.get("tower_id") for change in row["changes"]}
            for name in ("before", "after"):
                side = row[name]
                geometry = side["geometry"]
                if "points" in geometry:
                    geometry = {"points": [p for p in geometry["points"] if p["id"] in towers]}
                entry[name] = {"scene_revision": side["scene_revision"], "evaluation": side["evaluation"], "geometry": geometry}
            batch.append(entry)
        return {"total": len(rows), "records": batch}

    return ToolContext(
        list_adjustments=list_adjustments,
        snapshot=snapshot,
        list_scenes=list_scenes,
        list_experiments=list_experiments,
        get_experiment=get_experiment,
        list_plugins=list_plugins,
        evaluate_pose=evaluate_pose,
        footprint_terrain=footprint_terrain,
        preference_choices=lambda: load_choices(preference_path()),
        preference_defaults=lambda: load_defaults(defaults_path()),
        memory=tuple(memory or ()),
        memory_enabled=memory_enabled,
    )
