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
    environment_temp_tolerance_c: float = 0.5
    flow_tolerance_lpm: float = 0.5
    retention_reference_flow_lpm: float = 30.0
    max_aggregation_window_seconds: float = 3600.0
    retention_reference_window_seconds: float = 60.0
    flow_dp_source_rate_hz: float = 20.0
    co2_source_rate_hz: float = 10.0
    flow_dp_max_source_gap_seconds: float = 0.1
    co2_max_source_gap_seconds: float = 0.2


@dataclass(frozen=True)
class BenchSample:
    environment_id: str
    flow_lpm: float
    inspired_temp_c: float
    humidity_gain_mg_l: float
    pressure_drop_pa: float
    inspired_co2_percent: float
    dead_space_ml: float
    retained_performance_percent: float
    droplets_detected: bool
    particles_above_control: bool


@dataclass(frozen=True)
class AcceptanceResult:
    passed: bool
    failures: tuple[str, ...]


@dataclass(frozen=True)
class CampaignMeasurement:
    timestamp_s: float
    window_start_s: float
    window_end_s: float
    flow_dp_source_sample_count: int
    co2_source_sample_count: int
    flow_dp_max_source_gap_s: float
    co2_max_source_gap_s: float
    environment_id: str
    flow_lpm: float
    inlet_temp_c: float
    inlet_rh_percent: float
    inspired_temp_c: float
    inspired_rh_percent: float
    pressure_drop_pa: float
    inspired_co2_percent: float
    dead_space_ml: float
    droplets_detected: bool
    particles_above_control: bool
    inlet_humidity_mg_l: float
    inspired_humidity_mg_l: float
    humidity_gain_mg_l: float


@dataclass(frozen=True)
class EnvironmentRunResult:
    environment_id: str
    duration_seconds: float
    retained_performance_percent: float
    sample_results: tuple[AcceptanceResult, ...]
    passed: bool
    failures: tuple[str, ...]


@dataclass(frozen=True)
class CampaignResult:
    runs: tuple[EnvironmentRunResult, ...]
    passed: bool
    failures: tuple[str, ...]
