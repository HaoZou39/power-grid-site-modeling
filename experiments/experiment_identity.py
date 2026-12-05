"""Resolve a completed experiment and the scene recorded by a site case."""

import json
from pathlib import Path


class ExperimentEditError(ValueError):
    """The requested experiment edit cannot be applied."""


def experiment_directory(root: Path, experiment_id: str) -> Path:
    if not isinstance(experiment_id, str) or not experiment_id or experiment_id.startswith(".") or "/" in experiment_id or "\\" in experiment_id:
        raise ExperimentEditError("实验编号无效。")
    root = root.expanduser().resolve()
    directory = (root / experiment_id).resolve()
    if directory.parent != root or not (directory / "run_summary.json").is_file():
        raise ExperimentEditError("实验不存在。")
    return directory


def site_scene_name(directory: Path, summary: dict) -> str | None:
    if summary.get("problem_type") == "routing" or summary.get("algorithm") == "routing_workspace":
        return None
    name = summary.get("scene_name")
    if isinstance(name, str) and name:
        return name
    if summary.get("result_origin") == "auto" or not (summary.get("is_case") is True or (directory / "workspace_solutions.json").is_file()):
        return None
    # Older named cases record the scene only at the top level of their saved form or config.
    for filename in ("site_form_snapshot.json", "resolved_config.json"):
        try:
            data = json.loads((directory / filename).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        name = data.get("scene_name") if isinstance(data, dict) else None
        if isinstance(name, str) and name:
            return name
    return None
