"""Adapter that lists completed output folders and deletes one of them."""

from __future__ import annotations

import json
import mimetypes
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend.app.domain.experiments import ArtifactRecord, ExperimentRecord
from experiments.experiment_identity import ExperimentEditError, experiment_directory, site_scene_name


class ExperimentNotFound(FileNotFoundError):
    """Raised when an experiment or artifact is not in the configured catalog."""


# Run directories written before the rename still say "nsga2"; the files are left as written.
_RENAMED_ALGORITHMS = {"nsga2": "guided_search"}

_KIND_BY_SUFFIX = {
    ".png": "image",
    ".html": "html",
    ".json": "json",
    ".csv": "table",
}
_MEDIA_TYPE_BY_SUFFIX = {
    ".png": "image/png",
    ".html": "text/html",
    ".json": "application/json",
    ".csv": "text/csv",
}


class ExperimentCatalog:
    """Catalog for completed experiment directories.

    Only direct child directories containing ``run_summary.json`` are exposed.
    Artifact names are resolved against the selected directory, so callers
    cannot use this adapter to read arbitrary files outside the configured root.
    Deletion removes one of those completed directories and cannot leave the root.
    """

    def __init__(self, root: str | Path = "outputs", route_favorite_edits=None) -> None:
        self.root = Path(root).expanduser().resolve()
        self.route_favorite_edits = route_favorite_edits

    def list_experiments(self, cases_only: bool = False) -> list[ExperimentRecord]:
        """List only directories with a completed ``run_summary.json``."""
        if not self.root.is_dir():
            return []
        records = []
        for path in sorted(self.root.iterdir(), key=lambda item: item.name):
            if not path.name.startswith(".") and path.is_dir() and (path / "run_summary.json").is_file():
                record = self._read_experiment(path)
                if not cases_only or record.summary.get("is_case") is True or (path / "workspace_solutions.json").is_file() or record.summary.get("algorithm") == "routing_workspace":
                    records.append(record)
        return records

    def get_experiment(self, experiment_id: str) -> ExperimentRecord:
        path = self._completed_directory(experiment_id)
        return self._read_experiment(path)

    def delete_experiment(self, experiment_id: str) -> None:
        """Remove one completed experiment directory under the catalog root."""

        path = self._completed_directory(experiment_id)
        from experiments.routing_edited_store import route_edit_lock

        try:
            with route_edit_lock(path, blocking=True):
                if self.route_favorite_edits is not None:
                    self.route_favorite_edits.finish(path)
                shutil.rmtree(path)
        except FileNotFoundError as exc:
            raise ExperimentNotFound(experiment_id) from exc

    def resolve_artifact(self, experiment_id: str, artifact_id: str) -> tuple[Path, ArtifactRecord]:
        """Resolve an allow-listed artifact without leaving the output root."""
        directory = self._completed_directory(experiment_id)
        experiment = self._read_experiment(directory)
        artifact = next((item for item in experiment.artifacts if item.id == artifact_id), None)
        if artifact is None:
            raise ExperimentNotFound(f"{experiment_id}/{artifact_id}")
        path = directory / artifact.id
        if not path.is_file():
            raise ExperimentNotFound(f"{experiment_id}/{artifact_id}")
        return path, artifact

    def _completed_directory(self, experiment_id: str) -> Path:
        try:
            return experiment_directory(self.root, experiment_id)
        except ExperimentEditError as exc:
            raise ExperimentNotFound(experiment_id) from exc

    def _read_experiment(self, path: Path) -> ExperimentRecord:
        raw_summary = self._read_json(path / "run_summary.json")
        summary = self._public_summary(raw_summary)
        if raw_summary.get("result_origin") != "auto":
            scene = site_scene_name(path, raw_summary)
            if scene:
                summary["scene_name"] = scene
        self._note_manual_routes(path, summary)
        algorithm = self._algorithm_name(path, summary)
        artifacts = [
            self._artifact(file_path)
            for file_path in sorted(path.iterdir(), key=lambda item: item.name)
            if file_path.is_file() and file_path.suffix.lower() in _KIND_BY_SUFFIX
        ]
        summary_path = path / "run_summary.json"
        return ExperimentRecord(
            id=path.name,
            name=summary.get("display_name", path.name),
            algorithm=algorithm,
            summary=summary,
            artifacts=artifacts,
            modified_at=datetime.fromtimestamp(summary_path.stat().st_mtime, timezone.utc).isoformat(),
        )

    @staticmethod
    def _read_json(path: Path) -> dict[str, Any]:
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"invalid experiment summary: {path}") from exc
        if not isinstance(value, dict):
            raise ValueError(f"experiment summary must be an object: {path}")
        return value

    @staticmethod
    def _public_summary(summary: dict[str, Any]) -> dict[str, Any]:
        """Hide retention bookkeeping. Routing identity fields stay in the response."""

        public = {key: value for key, value in summary.items() if key not in {"result_origin", "completed_at"}}
        if summary.get("result_origin") == "auto" and summary.get("problem_type") != "routing":
            public.pop("problem_type", None)
            public.pop("scene_name", None)
        return public

    @staticmethod
    def _note_manual_routes(path: Path, summary: dict[str, Any]) -> None:
        from experiments.routing_edited_store import EditedRoutesError, has_manual_edit
        try:
            edited = has_manual_edit(path)
        except EditedRoutesError:
            edited = True
        if edited:
            summary["has_manual_routes"] = True

    @staticmethod
    def _algorithm_name(path: Path, summary: dict[str, Any]) -> str:
        for key in ("algorithm", "algorithm_name"):
            value = summary.get(key)
            if isinstance(value, str) and value:
                return _RENAMED_ALGORITHMS.get(value, value)
        resolved_config = path / "resolved_config.json"
        if resolved_config.is_file():
            try:
                config = json.loads(resolved_config.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                config = {}
            for section in ("cma_es", "multistart_adam", "vae_like_multihead"):
                value = (
                    config.get(section, {}).get("algorithm_name")
                    if isinstance(config, dict)
                    else None
                )
                if isinstance(value, str) and value:
                    return value
        return "unknown"

    @staticmethod
    def _artifact(path: Path) -> ArtifactRecord:
        suffix = path.suffix.lower()
        return ArtifactRecord(
            id=path.name,
            name=path.name,
            kind=_KIND_BY_SUFFIX[suffix],
            media_type=_MEDIA_TYPE_BY_SUFFIX[suffix],
            size_bytes=path.stat().st_size,
        )


def media_type_for(path: Path) -> str:
    """Return a safe media type for a catalog-validated artifact path."""

    return _MEDIA_TYPE_BY_SUFFIX.get(
        path.suffix.lower(),
        mimetypes.guess_type(path.name)[0] or "application/octet-stream",
    )
