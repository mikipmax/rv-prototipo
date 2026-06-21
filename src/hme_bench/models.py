from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class EnvironmentPoint:
    id: str
    temp_c: float
    rh_min_percent: float
    rh_max_percent: float
    min_inspired_temp_c: Optional[float]


@dataclass(frozen=True)
class AcceptanceLimits:
    humidity_gain_mg_l: float
    max_pressure_pa_at_30_lpm: float
    max_pressure_pa_at_60_lpm: float
    max_co2_percent: float
    max_dead_space_ml: float
    min_retained_performance_percent: float


@dataclass(frozen=True)
class Protocol:
    environments: tuple[EnvironmentPoint, ...]
    flows_lpm: tuple[float, ...]
    duration_minutes: int
    limits: AcceptanceLimits
