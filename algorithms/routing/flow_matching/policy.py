"""Resolve the requested local rewrite strategy from task inputs."""

from dataclasses import dataclass, replace
from math import dist


@dataclass(frozen=True)
class FlowSelection:
    mode: str
    selected: str
    reason: str
    endpoint_distance_m: float
    min_length_m: float

    @property
    def enabled(self):
        return self.selected == "fm_steer"

    def skipped(self, reason):
        return replace(self, selected="existing", reason=reason)


def select_flow(config, start, end, *, has_building_clusters=False):
    profile = config.flow_matching
    if profile is None or profile.mode == "off":
        return None
    length = dist(start, end)
    decision = FlowSelection(profile.mode, "fm_steer", "manual", length, profile.min_length_m)
    if profile.mode == "on":
        return decision
    if length < profile.min_length_m and not has_building_clusters:
        return decision.skipped("below_length_threshold")
    if not config.devices[0].startswith("cuda:"):
        return decision.skipped("cuda_required_for_auto")
    if length < profile.min_length_m:
        return replace(decision, reason="pending_cluster_conflict")
    return replace(decision, reason="length_threshold_met")
