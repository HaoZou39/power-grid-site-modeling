"""Preflight working allocations without changing search parameters."""

import torch


_MIB = 1024**2


def require_workspace(device, additional_bytes, budget_mib):
    device = torch.device(device)
    if device.type != "cuda":
        return
    free, _ = torch.cuda.mem_get_info(device)
    allocated = torch.cuda.memory_allocated(device)
    remaining = budget_mib * _MIB - allocated
    if free < additional_bytes <= remaining and torch.cuda.memory_reserved(device) > allocated:
        # Only whole idle blocks can be returned. Never assume all reserved bytes are reusable.
        with torch.cuda.device(device):
            torch.cuda.empty_cache()
        free, _ = torch.cuda.mem_get_info(device)
    available = min(free, remaining)
    if additional_bytes > available:
        reason = ("每卡预算余额不足，请检查选线高级参数中的显存预算。"
                  if remaining <= free else "设备空闲显存不足，请等其他任务结束或选择空闲显卡。")
        raise MemoryError(
            f"{device} 选线{reason}本次计算至少需新增 {additional_bytes / _MIB:.2f} MiB，"
            f"设备空闲 {free / _MIB:.2f} MiB，进程已分配 {allocated / _MIB:.2f} MiB，"
            f"每卡预算（gpu_memory_budget_mib）{budget_mib} MiB。"
        )
    return available
