"""Site pose fields shared by immediate evaluation and queued reevaluation."""

from pydantic import BaseModel, ConfigDict, Field


class PoseRequest(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    x: float
    y: float
    theta: float


class RecordedPoseRequest(PoseRequest):
    adjustment_workspace: str | None = Field(default=None, min_length=1)
    id: str | None = Field(default=None, min_length=1)
    manual: bool = False
    pareto_layer: int = Field(default=1, ge=1, le=3)
    derived_from: str | None = None
    original: PoseRequest | None = None
