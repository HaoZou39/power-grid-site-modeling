"""Worker CPU quota and CUDA inventory, plus one thread-pool setting per routing job."""

from __future__ import annotations

import ctypes
import json
import math
import os
import sys
import threading
from contextlib import contextmanager
from pathlib import Path

from config.project_config import load_default_config

# Numba's ceiling is fixed at import. The others follow the active job size.
_CEILING_ENV = "NUMBA_NUM_THREADS"
_RUNTIME_ENV = ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS",
                "NUMEXPR_NUM_THREADS", "VECLIB_MAXIMUM_THREADS")
_NATIVE = (
    ("libgomp", "omp_set_num_threads"),
    ("libiomp", "omp_set_num_threads"),
    ("libomp", "omp_set_num_threads"),
    ("mkl", "mkl_set_num_threads"),
    ("openblas", "openblas_set_num_threads"),
)
_DEFAULT_THREADS = load_default_config().routing.cpu_threads
_LOCK = threading.Lock()
_INVENTORY = None
_INTEROP_READY = False


def parse_cpu_max(text: str) -> float | None:
    quota, period = text.split()
    if quota == "max":
        return None
    return int(quota) / int(period)


def parse_cfs_quota(quota: int, period: int) -> float | None:
    if quota < 0 or period <= 0:
        return None
    return quota / period


def cgroup_cpu_quota() -> float | None:
    directories = []
    try:
        for line in Path("/proc/self/cgroup").read_text(encoding="utf-8").splitlines():
            parts = line.split(":", 2)
            if len(parts) == 3 and parts[0] == "0" and parts[2] not in {"", "/"}:
                directories.append(Path("/sys/fs/cgroup") / parts[2].lstrip("/"))
    except OSError:
        pass
    directories.append(Path("/sys/fs/cgroup"))
    for directory in directories:
        cpu_max = directory / "cpu.max"
        if cpu_max.is_file():
            return parse_cpu_max(cpu_max.read_text(encoding="utf-8"))
        quota, period = directory / "cpu.cfs_quota_us", directory / "cpu.cfs_period_us"
        if quota.is_file() and period.is_file():
            return parse_cfs_quota(int(quota.read_text(encoding="utf-8")), int(period.read_text(encoding="utf-8")))
    return None


def logical_cpu_count() -> int:
    return os.cpu_count() or 1


def available_cpu_count() -> int:
    affinity = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else logical_cpu_count()
    quota = cgroup_cpu_quota()
    if quota is None:
        return max(1, affinity)
    return max(1, min(affinity, math.floor(quota)))


def install_default_thread_env() -> None:
    """Cap a fresh process before numerical libraries create their pools."""
    available = available_cpu_count()
    os.environ.setdefault(_CEILING_ENV, str(available))
    default = str(min(_DEFAULT_THREADS, available))
    for key in _RUNTIME_ENV:
        os.environ.setdefault(key, default)


def _probe_gpus() -> tuple[bool, list[dict]]:
    try:
        import torch
    except Exception:
        return False, []
    if not torch.cuda.is_available():
        return False, []
    gpus = []
    for index in range(torch.cuda.device_count()):
        props = torch.cuda.get_device_properties(index)
        gpus.append({"index": index, "name": props.name,
                     "total_memory_mib": int(props.total_memory // (1024 * 1024))})
    return True, gpus


def compute_inventory() -> dict:
    """Cached description of this process. CUDA is initialized on the first call only."""
    global _INVENTORY
    with _LOCK:
        if _INVENTORY is None:
            cuda, gpus = _probe_gpus()
            quota = cgroup_cpu_quota()
            _INVENTORY = {"logical_cpus": logical_cpu_count(), "available_cpus": available_cpu_count(),
                          "cpu_quota": quota, "cuda": cuda, "gpus": gpus}
        return dict(_INVENTORY, gpus=[dict(gpu) for gpu in _INVENTORY["gpus"]])


def load_published_inventory(path: Path) -> dict:
    if not path.is_file():
        raise FileNotFoundError("独立 Worker 尚未报告计算设备。")
    return json.loads(path.read_text(encoding="utf-8"))


def publish_worker_inventory(path: Path) -> dict:
    install_default_thread_env()
    inventory = compute_inventory()
    apply_cpu_threads(min(_DEFAULT_THREADS, inventory["available_cpus"]))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(inventory, ensure_ascii=False), encoding="utf-8")
    return inventory


def require_routing_resources(devices: list[str], cpu_threads: int) -> None:
    inventory = compute_inventory()
    if type(cpu_threads) is not int or cpu_threads < 1 or cpu_threads > inventory["available_cpus"]:
        raise ValueError(f"CPU计算线程数须为 1 到 {inventory['available_cpus']} 的整数。")
    present = {"cpu", *(f"cuda:{gpu['index']}" for gpu in inventory["gpus"])}
    missing = [device for device in devices if device not in present]
    if missing:
        raise ValueError("当前计算环境没有设备 " + "、".join(missing) + "，请重新选择计算设备后再运行。")


def _loaded_library_paths() -> list[str]:
    try:
        lines = Path("/proc/self/maps").read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    found = []
    for line in lines:
        parts = line.split()
        if len(parts) < 6 or not parts[-1].startswith("/"):
            continue
        path = parts[-1]
        if path not in found and any(name in path for name, _ in _NATIVE):
            found.append(path)
    return found


def _bind(path: str):
    mode = getattr(os, "RTLD_NOLOAD", 0)
    return ctypes.CDLL(path, mode=mode)


def _call_first(path: str, symbols: tuple[str, ...], *args):
    library = _bind(path)
    for symbol in symbols:
        try:
            function = getattr(library, symbol)
        except AttributeError:
            continue
        function(*args)
        return function
    return None


def _set_loaded_threads(count: int) -> None:
    value = ctypes.c_int(count)
    for path in _loaded_library_paths():
        if "openblas" in path:
            symbols = ("openblas_set_num_threads", "scipy_openblas_set_num_threads64_", "scipy_openblas_set_num_threads_64_")
        elif "mkl" in path:
            symbols = ("mkl_set_num_threads",)
        else:
            symbols = ("omp_set_num_threads",)
        try:
            _call_first(path, symbols, value)
        except OSError:
            continue


def apply_cpu_threads(count: int) -> None:
    if type(count) is not int or count < 1:
        raise ValueError("CPU计算线程数须为不小于 1 的整数。")
    text = str(count)
    for key in _RUNTIME_ENV:
        os.environ[key] = text
    # Numba's thread query can reset an already initialized PyTorch pool, so it runs first.
    import numba
    try:
        numba.set_num_threads(count)
    except ValueError as exc:
        raise ValueError(f"CPU计算线程数不能超过当前进程的 Numba 上限 {numba.config.NUMBA_NUM_THREADS}。") from exc
    _set_loaded_threads(count)
    import torch
    torch.set_num_threads(count)
    global _INTEROP_READY
    if not _INTEROP_READY:
        try:
            torch.set_num_interop_threads(1)
        except RuntimeError:
            pass
        _INTEROP_READY = True


def _library_threads(path: str, symbols: tuple[str, ...]) -> int | None:
    try:
        function = _call_first(path, symbols)
    except OSError:
        return None
    if function is None:
        return None
    try:
        return int(function())
    except (OSError, AttributeError):
        return None


def thread_report() -> dict:
    report = {}
    torch = sys.modules.get("torch")
    torch_threads = None
    if torch is not None and torch is not True:
        torch_threads = int(torch.get_num_threads())
        report["cpu_threads"] = torch_threads
        report["torch_interop_threads"] = int(torch.get_num_interop_threads())
    numba = sys.modules.get("numba")
    if numba is not None:
        report["numba_threads"] = int(numba.get_num_threads())
        if torch_threads is not None and int(torch.get_num_threads()) != torch_threads:
            torch.set_num_threads(torch_threads)
    readers = (("openblas", "openblas_threads", ("openblas_get_num_threads", "scipy_openblas_get_num_threads64_", "scipy_openblas_get_num_threads_64_")),
               ("mkl", "mkl_threads", ("mkl_get_max_threads",)),
               ("libgomp", "omp_threads", ("omp_get_max_threads",)),
               ("libiomp", "omp_threads", ("omp_get_max_threads",)),
               ("libomp", "omp_threads", ("omp_get_max_threads",)))
    for path in _loaded_library_paths():
        for needle, key, symbols in readers:
            if needle in path and key not in report:
                count = _library_threads(path, symbols)
                if count is not None:
                    report[key] = count
    return report


@contextmanager
def cpu_thread_scope(count: int):
    """Apply a routing job's thread count once, then restore the previous pools."""
    previous_env = {key: os.environ.get(key) for key in _RUNTIME_ENV}
    previous = thread_report().get("cpu_threads", min(_DEFAULT_THREADS, available_cpu_count()))
    apply_cpu_threads(count)
    try:
        yield thread_report()
    finally:
        apply_cpu_threads(previous)
        for key, value in previous_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
