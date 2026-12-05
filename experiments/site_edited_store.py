"""Persist evaluated site edits beside their source experiment."""

import json
import os
from pathlib import Path

from experiments.routing_edited_store import experiment_directory
from experiments.scene_lock import file_lock


SITE_EDITED_NAME = "site_poses_edited.json"


def commit_site_evaluation(
    root: Path, experiment_id: str, form: dict, version: dict, items: list[dict],
) -> None:
    directory = experiment_directory(root, experiment_id)
    if not any((directory / name).is_file() for name in (
        "solutions.csv", "workspace_solutions.json", "filter_snapshot.json",
    )):
        raise ValueError("实验没有选址方案记录。")
    summary = json.loads((directory / "run_summary.json").read_text(encoding="utf-8"))
    if summary.get("problem_type") == "routing" or summary.get("scene_name") != form["scene_name"]:
        raise ValueError("实验不属于当前选址场景。")
    metadata_path = directory / "data_metadata.json"
    if metadata_path.is_file():
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        source_frame = metadata.get("data_version", {}).get("frame_id") or metadata.get("frame_id")
        if source_frame and source_frame != version["frame_id"]:
            raise ValueError("实验坐标网格已变化，本次评价未保存。")
    path = directory / SITE_EDITED_NAME
    with file_lock(directory.parent / ".site-edit-locks" / f"{directory.name}.lock", blocking=True):
        if not (directory / "run_summary.json").is_file():
            raise ValueError("来源实验已删除，本次评价未保存。")
        saved = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {
            "format": 1, "scene_name": form["scene_name"], "frame_id": version["frame_id"], "records": {},
        }
        if saved["format"] != 1 or saved["scene_name"] != form["scene_name"] or saved["frame_id"] != version["frame_id"]:
            raise ValueError("已保存的选址工作区与当前坐标网格不一致。")
        if len({item["id"] for item in items}) != len(items) or any(not item["id"] for item in items):
            raise ValueError("方案编号为空或重复。")
        saved["form"] = form
        saved["records"].update({item["id"]: {**item, "form": form, "data_version": version} for item in items})
        temporary = path.with_suffix(".tmp")
        try:
            temporary.write_text(json.dumps(saved, ensure_ascii=False, allow_nan=False), encoding="utf-8")
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)
