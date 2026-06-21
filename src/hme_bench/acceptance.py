import math

from hme_bench.models import AcceptanceResult, BenchSample, Protocol
from hme_bench.protocol import validate_approved_protocol


NUMERIC_FIELDS = (
    "flow_lpm",
    "inspired_temp_c",
    "humidity_gain_mg_l",
    "pressure_drop_pa",
    "inspired_co2_percent",
    "dead_space_ml",
    "retained_performance_percent",
)
PHYSICAL_DOMAINS = {
    "inspired_temp_c": (-20, 50),
    "humidity_gain_mg_l": (-100, 100),
    "pressure_drop_pa": (0, 500),
    "inspired_co2_percent": (0, 5),
    "dead_space_ml": (0, 500),
}
BOOLEAN_FIELDS = ("droplets_detected", "particles_above_control")


def _validate_sample(sample: BenchSample) -> None:
    if type(sample.environment_id) is not str:
        raise ValueError("invalid environment_id: expected str")

    for field in NUMERIC_FIELDS:
        value = getattr(sample, field)
        if type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError(f"invalid numeric field: {field}")
        domain = PHYSICAL_DOMAINS.get(field)
        if domain is not None and not domain[0] <= value <= domain[1]:
            raise ValueError(f"out of physical domain: {field}")

    for field in BOOLEAN_FIELDS:
        if type(getattr(sample, field)) is not bool:
            raise ValueError(f"invalid boolean field: {field}")


def _evaluate_sample(
    sample: BenchSample, protocol: Protocol, *, require_retention: bool
) -> AcceptanceResult:
    validate_approved_protocol(protocol)
    _validate_sample(sample)

    if sample.flow_lpm not in protocol.flows_lpm:
        raise ValueError(f"unapproved flow_lpm: {sample.flow_lpm:g}")

    environment = next(
        (candidate for candidate in protocol.environments
         if candidate.id == sample.environment_id),
        None,
    )
    if environment is None:
        raise ValueError(f"unknown environment_id: {sample.environment_id}")

    limits = protocol.limits
    failures = []
    if sample.humidity_gain_mg_l < limits.humidity_gain_mg_l:
        failures.append("humidity")
    if (
        environment.min_inspired_temp_c is not None
        and sample.inspired_temp_c < environment.min_inspired_temp_c
    ):
        failures.append("temperature")

    pressure_limit = (
        limits.max_pressure_pa_at_60_lpm
        if sample.flow_lpm == 60
        else limits.max_pressure_pa_at_30_lpm
    )
    if sample.pressure_drop_pa >= pressure_limit:
        failures.append("pressure")
    if sample.droplets_detected:
        failures.append("droplets")
    if sample.inspired_co2_percent >= limits.max_co2_percent:
        failures.append("co2")
    if sample.dead_space_ml >= limits.max_dead_space_ml:
        failures.append("dead_space")
    if sample.particles_above_control:
        failures.append("particles")
    if (
        require_retention
        and sample.retained_performance_percent
        < limits.min_retained_performance_percent
    ):
        failures.append("retention")

    return AcceptanceResult(passed=not failures, failures=tuple(failures))


def evaluate_sample(sample: BenchSample, protocol: Protocol) -> AcceptanceResult:
    """Evaluate the complete approved campaign, including four-hour retention."""
    return _evaluate_sample(sample, protocol, require_retention=True)


def evaluate_short_screening_sample(
    sample: BenchSample, protocol: Protocol
) -> AcceptanceResult:
    """Evaluate a 20-minute cartridge screen before retention is measurable.

    All sample fields are still type-, finitude-, and domain-validated. The only
    acceptance criterion omitted is four-hour retained performance; callers must
    not use this result as evidence of full-campaign acceptance.
    """
    validate_approved_protocol(protocol)
    _validate_sample(sample)
    if sample.environment_id != "ac_16":
        raise ValueError("short screening requires environment_id ac_16")
    if sample.flow_lpm not in (30, 60):
        raise ValueError("short screening flow_lpm must be 30 or 60")
    return _evaluate_sample(sample, protocol, require_retention=False)
