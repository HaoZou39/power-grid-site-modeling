"""Derived routing rasters on disk. The scene snapshot remains the only engineering input."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import shutil
import uuid
from contextlib import ExitStack, contextmanager
from pathlib import Path

import numpy as np

from experiments.scene_lock import SceneBusyError, file_lock

# One 18 km entry is about 2.3 GB without a missing-DEM field, or 3.6 GB with it.
# 32 GB keeps several setback variants; the reserve stops a write from filling the disk.
DISK_BUDGET_BYTES = 32 * 1024**3
DISK_FREE_RESERVE_BYTES = 20 * 1024**3
FORMAT = 1
ALGORITHM = "felzenszwalb-float32-v1"
DERIVED_FIELDS = ("road_control", "tower_blocked", "crossing_mask", "blocked_distance", "missing_distance")
_LOGGER = logging.getLogger("site-modeling.routing-cache")


def cache_scene(metadata: dict, root: Path | None = None) -> Path | None:
    from experiments.scene_files import scene_directory, scenes_root

    name = metadata.get("scene_id")
    if not isinstance(name, str) or not name:
        return None
    try:
        path = scene_directory(scenes_root(root), name)
    except ValueError:
        return None
    return path if path.is_dir() else None


def entry_digest(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


@contextmanager
def build_lock(scene: Path | None, key: str | None):
    """A missing or unwritable optional cache must not prevent using the snapshot."""
    with ExitStack() as stack:
        locked = False
        if scene is not None and key is not None:
            try:
                stack.enter_context(file_lock(_lock(scene, entry_digest(key) + ".build"), blocking=True, timeout=None))
                locked = True
            except (OSError, SceneBusyError) as exc:
                _LOGGER.warning("选线磁盘缓存锁不可用，将直接使用任务快照 %s (%s)", scene.name, exc)
        yield locked


def load_derived(scene: Path, key: str) -> dict[str, np.ndarray | None] | None:
    entry = _entry(scene, key)
    if not (entry / "manifest.json").is_file():
        return None
    try:
        with file_lock(_lock(scene, entry_digest(key)), blocking=True, timeout=None):
            try:
                loaded = _read_entry(entry, key)
            except (OSError, ValueError, json.JSONDecodeError):
                loaded = None
            if loaded is None:
                shutil.rmtree(entry, ignore_errors=True)
            return loaded
    except (OSError, SceneBusyError) as exc:
        _LOGGER.warning("选线磁盘缓存不可读，将重新构建：%s (%s)", scene.name, exc)
        return None


def save_derived(scene: Path, key: str, rasters: dict) -> None:
    if not scene.is_dir():
        return
    try:
        with file_lock(_lock(scene, "writer"), blocking=True, timeout=None):
            _save(scene, key, rasters)
    except Exception as exc:
        _LOGGER.warning("选线派生栅格未写入磁盘缓存：%s (%s)", scene.name, exc)


def discard_derived(scene: Path, key: str) -> None:
    entry = _entry(scene, key)
    if not entry.exists():
        return
    try:
        with file_lock(_lock(scene, entry_digest(key)), blocking=True, timeout=None):
            shutil.rmtree(entry, ignore_errors=True)
    except (OSError, SceneBusyError) as exc:
        _LOGGER.warning("选线磁盘缓存未能清除：%s (%s)", scene.name, exc)


def _save(scene: Path, key: str, rasters: dict) -> None:
    arrays = {name: rasters.get(name) for name in DERIVED_FIELDS}
    needed = sum(array.nbytes for array in arrays.values() if array is not None)
    if needed > DISK_BUDGET_BYTES:
        _LOGGER.warning("选线派生栅格 %d 字节超过磁盘预算，不写入缓存", needed)
        return
    root = scene / ".routing_cache"
    root.mkdir(exist_ok=True)
    _drop_stale_partials(root)
    if shutil.disk_usage(root).free < needed + DISK_FREE_RESERVE_BYTES:
        _evict(root, needed)
        if shutil.disk_usage(root).free < needed + DISK_FREE_RESERVE_BYTES:
            _LOGGER.warning("磁盘剩余空间不足，选线派生栅格不写入缓存")
            return
    partial = root / f".partial-{uuid.uuid4().hex}"
    with file_lock(_lock(scene, partial.name), blocking=True, timeout=None):
        partial.mkdir()
        try:
            specs = {}
            for name, array in arrays.items():
                if array is None:
                    specs[name] = None
                    continue
                path = partial / f"{name}.npy"
                np.save(path, np.asarray(array), allow_pickle=False)
                _fsync(path)
                specs[name] = {
                    "shape": [int(size) for size in array.shape],
                    "dtype": array.dtype.str,
                    "nbytes": int(array.nbytes),
                    "sha256": _sha256(path),
                }
            manifest = {"format": FORMAT, "algorithm": ALGORITHM, "key": key, "arrays": specs}
            manifest_path = partial / "manifest.json"
            manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, sort_keys=True), encoding="utf-8")
            _fsync(manifest_path)
            _fsync_dir(partial)
            destination = _entry(scene, key)
            with file_lock(_lock(scene, entry_digest(key)), blocking=True, timeout=None):
                if _complete(destination, key):
                    shutil.rmtree(partial)
                    return
                size = sum(path.stat().st_size for path in partial.iterdir())
                if size <= DISK_BUDGET_BYTES:
                    _evict(root, size)
                if size + _usage(root) > DISK_BUDGET_BYTES or shutil.disk_usage(root).free < DISK_FREE_RESERVE_BYTES:
                    _LOGGER.warning("选线磁盘缓存没有足够空间发布完整条目")
                    shutil.rmtree(partial)
                    return
                if destination.exists():
                    shutil.rmtree(destination)
                os.replace(partial, destination)
                _fsync_dir(root)
        except Exception:
            shutil.rmtree(partial, ignore_errors=True)
            raise


def _read_entry(entry: Path, key: str) -> dict[str, np.ndarray | None] | None:
    manifest = json.loads((entry / "manifest.json").read_text(encoding="utf-8"))
    if not isinstance(manifest, dict) or manifest.get("format") != FORMAT or manifest.get("algorithm") != ALGORITHM or manifest.get("key") != key:
        return None
    specs = manifest.get("arrays")
    if not isinstance(specs, dict) or set(specs) != set(DERIVED_FIELDS):
        return None
    loaded: dict[str, np.ndarray | None] = {}
    shape = None
    for name in DERIVED_FIELDS:
        spec = specs[name]
        path = entry / f"{name}.npy"
        if spec is None:
            if name not in ("blocked_distance", "missing_distance") or path.exists():
                return None
            loaded[name] = None
            continue
        if not isinstance(spec, dict) or not path.is_file() or _sha256(path) != spec.get("sha256"):
            return None
        array = np.load(path, allow_pickle=False)
        if [int(size) for size in array.shape] != spec.get("shape") or array.dtype.str != spec.get("dtype"):
            return None
        if int(array.nbytes) != spec.get("nbytes") or isinstance(array, np.memmap):
            return None
        if shape is None:
            shape = array.shape
        elif array.shape != shape:
            return None
        array.setflags(write=False)
        loaded[name] = array
    return loaded


def _evict(root: Path, needed: int) -> None:
    entries = [path for path in root.iterdir()
               if not path.name.startswith(".") and path.is_dir() and (path / "manifest.json").is_file()]
    entries.sort(key=lambda path: path.stat().st_mtime)
    for entry in entries:
        if _usage(root) + needed <= DISK_BUDGET_BYTES:
            return
        try:
            with file_lock(_lock(root.parent, entry.name), blocking=False):
                shutil.rmtree(entry)
        except SceneBusyError:
            continue


def _drop_stale_partials(root: Path) -> None:
    for partial in root.glob(".partial-*"):
        try:
            with file_lock(_lock(root.parent, partial.name), blocking=False):
                shutil.rmtree(partial, ignore_errors=True)
        except SceneBusyError:
            continue


def _complete(entry: Path, key: str) -> bool:
    try:
        manifest = json.loads((entry / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False
    return isinstance(manifest, dict) and manifest.get("format") == FORMAT and manifest.get("algorithm") == ALGORITHM and manifest.get("key") == key


def _usage(root: Path) -> int:
    total = 0
    if not root.is_dir():
        return 0
    for path in root.iterdir():
        if path.name.startswith(".") or not path.is_dir():
            continue
        for child in path.rglob("*"):
            if child.is_file():
                total += child.stat().st_size
    return total


def _entry(scene: Path, key: str) -> Path:
    return scene / ".routing_cache" / entry_digest(key)


def _lock(scene: Path, name: str) -> Path:
    return scene / ".routing_cache" / ".locks" / f"{name}.lock"


def _sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _fsync(path: Path) -> None:
    # Windows 的 fsync 不接受只读句柄。
    with path.open("r+b") as stream:
        os.fsync(stream.fileno())


def _fsync_dir(path: Path) -> None:
    try:
        fd = os.open(path, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)
