"""Adapter that lists completed output folders and deletes one of them."""

from __future__ import annotations

import json
import mimetypes
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend.app.domain.experiments import ArtifactRecord, ExperimentRecord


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

    def __init__(self, root: str | Path = "outputs") -> None:
        self.root = Path(root).expanduser().resolve()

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
        shutil.rmtree(path)

    def resolve_artifact(self, experiment_id: str, artifact_id: str) -> tuple[Path, ArtifactRecord]:
        """Resolve an allow-listed artifact without leaving the output root."""
        experiment = self.get_experiment(experiment_id)
        artifact = next((item for item in experiment.artifacts if item.id == artifact_id), None)
        if artifact is None:
            raise ExperimentNotFound(f"{experiment_id}/{artifact_id}")
        path = self._experiment_path(experiment_id) / artifact.id
        if not path.is_file():
            raise ExperimentNotFound(f"{experiment_id}/{artifact_id}")
        return path, artifact

    def _experiment_path(self, experiment_id: str) -> Path:
        if not experiment_id or experiment_id.startswith(".") or "/" in experiment_id or "\\" in experiment_id:
            raise ExperimentNotFound(experiment_id)
        candidate = (self.root / experiment_id).resolve()
        if candidate.parent != self.root:
            raise ExperimentNotFound(experiment_id)
        return candidate

    def _completed_directory(self, experiment_id: str) -> Path:
        path = self._experiment_path(experiment_id)
        if not path.is_dir() or not (path / "run_summary.json").is_file():
            raise ExperimentNotFound(experiment_id)
        return path

    def _read_experiment(self, path: Path) -> ExperimentRecord:
        raw_summary = self._read_json(path / "run_summary.json")
        summary = self._public_summary(raw_summary)
        self._fill_site_case_scene(path, raw_summary, summary)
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
    def _fill_site_case_scene(path: Path, raw: dict[str, Any], public: dict[str, Any]) -> None:
        """Older site cases may omit scene_name. Use only an explicit top-level id from the saved config, without rewriting the directory."""

        if isinstance(public.get("scene_name"), str) and public["scene_name"]:
            return
        if raw.get("problem_type") == "routing" or raw.get("algorithm") == "routing_workspace":
            return
        if raw.get("result_origin") == "auto":
            return
        if raw.get("is_case") is not True and not (path / "workspace_solutions.json").is_file():
            return
        for name in ("site_form_snapshot.json", "resolved_config.json"):
            found = ExperimentCatalog._scene_name_in_file(path / name)
            if found:
                public["scene_name"] = found
                return

    @staticmethod
    def _scene_name_in_file(path: Path) -> str | None:
        if not path.is_file():
            return None
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        if not isinstance(payload, dict):
            return None
        scene_name = payload.get("scene_name")
        if isinstance(scene_name, str) and scene_name:
            return scene_name
        return None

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
