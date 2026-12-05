"""Persist evaluated site edits beside their source experiment."""

import json
import os
from pathlib import Path

from experiments.experiment_identity import experiment_directory, site_scene_name
from experiments.scene_lock import file_lock
from experiments.scene_version import same_frame_ids


SITE_EDITED_NAME = "site_poses_edited.json"


def _with_original_pose(item: dict, previous: dict) -> dict:
    pose = item["pose"]
    if not (pose.get("manual") or pose.get("derived_from")):
        return item
    prior_pose = previous.get("pose", {})
    original = pose.get("original") or prior_pose.get("original") or {
        axis: prior_pose.get(axis, pose[axis]) for axis in ("x", "y", "theta")
    }
    record = {**item, "pose": {**pose, "original": original}}
    # Only evaluator output at the original pose can serve as its baseline.
    if prior_pose.get("original") == original and previous.get("original_metrics") is not None:
        record["original_metrics"] = previous["original_metrics"]
    elif all(prior_pose.get(axis) == value for axis, value in original.items()):
        record["original_metrics"] = previous["metrics"]
    elif all(pose[axis] == value for axis, value in original.items()):
        record["original_metrics"] = item["metrics"]
    return record


def commit_site_evaluation(
    root: Path, experiment_id: str, form: dict, version: dict, items: list[dict],
) -> None:
    directory = experiment_directory(root, experiment_id)
    if not any((directory / name).is_file() for name in (
        "solutions.csv", "workspace_solutions.json", "filter_snapshot.json",
    )):
        raise ValueError("实验没有选址方案记录。")
    summary = json.loads((directory / "run_summary.json").read_text(encoding="utf-8"))
    if site_scene_name(directory, summary) != form["scene_name"]:
        raise ValueError("实验不属于当前选址场景。")
    metadata_path = directory / "data_metadata.json"
    metadata = json.loads(metadata_path.read_text(encoding="utf-8")) if metadata_path.is_file() else {}
    if metadata:
        source_frame = metadata.get("data_version", {}).get("frame_id") or metadata.get("frame_id")
        if source_frame and not same_frame_ids(source_frame, version["frame_id"], metadata):
            raise ValueError("实验坐标网格已变化，本次评价未保存。")
    path = directory / SITE_EDITED_NAME
    with file_lock(directory.parent / ".site-edit-locks" / f"{directory.name}.lock", blocking=True):
        if not (directory / "run_summary.json").is_file():
            raise ValueError("来源实验已删除，本次评价未保存。")
        saved = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {
            "format": 1, "scene_name": form["scene_name"], "frame_id": version["frame_id"], "records": {},
        }
        if saved["format"] != 1 or saved["scene_name"] != form["scene_name"] or not same_frame_ids(saved["frame_id"], version["frame_id"], metadata):
            raise ValueError("已保存的选址工作区与当前坐标网格不一致。")
        if len({item["id"] for item in items}) != len(items) or any(not item["id"] for item in items):
            raise ValueError("方案编号为空或重复。")
        saved["form"] = form
        for item in items:
            record = _with_original_pose(item, saved["records"].get(item["id"], {}))
            saved["records"][item["id"]] = {**record, "form": form, "data_version": version}
        temporary = path.with_suffix(".tmp")
        try:
            temporary.write_text(json.dumps(saved, ensure_ascii=False, allow_nan=False), encoding="utf-8")
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)
