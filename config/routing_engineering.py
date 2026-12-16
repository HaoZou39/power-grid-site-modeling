"""Validated, versioned engineering defaults for planning new transmission lines."""

import math
from dataclasses import dataclass
from typing import Annotated, Literal, get_args

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, TypeAdapter, model_validator


TowerPriceKind = Literal["flat_straight", "flat_turn", "mountain_straight", "mountain_turn", "steel_pipe"]
ICING_TOWER_TYPES = get_args(TowerPriceKind)


def _all_tower_types(values):
    if set(values) != set(ICING_TOWER_TYPES):
        raise ValueError("覆冰计价表必须完整包含五种塔型。")
    return values


Multiplier = Annotated[float, Field(ge=0, strict=True, allow_inf_nan=False)]
# Seven geographic ice bands followed by an independently configurable provisional rate.
IcingCostMultipliers = Annotated[
    dict[TowerPriceKind, Annotated[list[Multiplier], Field(min_length=8, max_length=8)]],
    AfterValidator(_all_tower_types),
]


def validate_icing_amounts(table, base_prices_wan):
    for kind, rates in table.items():
        if not math.isfinite(base_prices_wan[kind] * max(rates)):
            raise ValueError("覆冰系数与基础塔价相乘超过可计算金额范围。")


class IcingPricingSettings(BaseModel):
    tables: dict[Literal["110", "220"], IcingCostMultipliers]
    base_prices_wan: dict[Literal["110", "220"], dict[TowerPriceKind, float]]


class IcingPricingUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    multipliers: IcingCostMultipliers
    expected_multipliers: IcingCostMultipliers


class EngineeringProfile(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True, allow_inf_nan=False)
    flat_straight_wan: float = Field(ge=0)
    flat_turn_wan: float = Field(ge=0)
    mountain_straight_wan: float = Field(ge=0)
    mountain_turn_wan: float = Field(ge=0)
    steel_pipe_wan: float = Field(ge=0)
    highrise_clearance_m: float = Field(ge=0)
    parallel_line_clearance_m: float = Field(ge=0)

    @model_validator(mode="after")
    def check_tower_prices(self):
        if self.flat_turn_wan <= self.flat_straight_wan or self.mountain_turn_wan <= self.mountain_straight_wan:
            raise ValueError("同地形的转角塔单价须高于直线塔。")
        return self


class SceneEngineeringSettings(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    rules_version: Literal[1]
    icing_return_period_years: Literal[30, 50, 100] | None
    profiles: dict[Literal["110", "220"], EngineeringProfile]


class SceneEngineeringUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    voltage_kv: Literal[110, 220]
    icing_return_period_years: Literal[30, 50, 100]
    profile: EngineeringProfile


def validate_icing_thresholds(table):
    if not isinstance(table, dict) or set(table) != {"south", "central"}:
        raise ValueError("覆冰分档表缺少分区。")
    for periods in table.values():
        if not isinstance(periods, dict) or set(periods) != {"30", "50", "100"}:
            raise ValueError("覆冰分档表须覆盖全部重现期。")
        for limits in periods.values():
            if (not isinstance(limits, list) or len(limits) != 6 or
                    any(type(x) not in (int, float) or not math.isfinite(x) for x in limits) or
                    any(a >= b for a, b in zip(limits, limits[1:]))):
                raise ValueError("覆冰海拔分档须包含六个严格递增的有限数值。")


@dataclass(frozen=True)
class RoutingEngineeringDefaults:
    rules_version: int
    icing_map_version: str
    profiles: dict[str, dict[str, float]]
    icing_thresholds_m: dict[str, dict[str, list[float]]]
    icing_cost_multipliers: dict[str, dict[str, list[float]]]

    def __post_init__(self):
        if self.rules_version != 1 or not self.icing_map_version or set(self.profiles) != {"110", "220"}:
            raise ValueError("选线工程配置版本或电压档位无效。")
        for profile in self.profiles.values():
            EngineeringProfile.model_validate(profile)
        validate_icing_thresholds(self.icing_thresholds_m)
        if set(self.icing_cost_multipliers) != set(self.profiles):
            raise ValueError("两档电压均需配置覆冰计价表。")
        adapter = TypeAdapter(IcingCostMultipliers)
        for voltage, rates in self.icing_cost_multipliers.items():
            table = adapter.validate_python(rates)
            validate_icing_amounts(table, {kind: self.profiles[voltage][f"{kind}_wan"] for kind in table})
