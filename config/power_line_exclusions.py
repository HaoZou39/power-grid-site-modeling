"""Source identities and vertex positions for scene-local power-line exclusions."""
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, model_validator

PositiveId = Annotated[int, Field(strict=True, ge=1)]


class PowerLineTarget(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    dataset_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    version: str = Field(pattern=r"^[0-9a-f]{64}$")
    record_id: PositiveId


class PowerLineExclusion(PowerLineTarget):
    publication_order: int = Field(ge=0)
    part: PositiveId | None = None
    # A position is an original edge index plus a fraction along that edge.
    interval: tuple[float, float] | None = None

    @model_validator(mode="after")
    def valid_interval(self):
        if (self.part is None) != (self.interval is None):
            raise ValueError("区段排除需同时给出源分段和区间")
        if self.interval is not None and not 0 <= self.interval[0] < self.interval[1]:
            raise ValueError("排除区间须有两个不同且有序的位置")
        return self


class PowerLineSelection(PowerLineTarget):
    frame_id: str = Field(pattern=r"^[0-9a-f]{64}$")
    revision: str = Field(pattern=r"^[0-9a-f]{64}$")
    reach_m: float = Field(ge=0)
    part: PositiveId | None = None
    points: tuple[tuple[float, float], tuple[float, float]] | None = None

    @model_validator(mode="after")
    def two_points_on_one_part(self):
        if (self.points is None) != (self.part is None):
            raise ValueError("请选择同一连续线路上的两个位置")
        return self
