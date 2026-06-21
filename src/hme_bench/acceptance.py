from hme_bench.models import AcceptanceResult, BenchSample, Protocol


def evaluate_sample(sample: BenchSample, protocol: Protocol) -> AcceptanceResult:
    if sample.flow_lpm not in protocol.flows_lpm:
        raise ValueError(f"unapproved flow_lpm: {sample.flow_lpm:g}")

    environment = next(
        (
            candidate
            for candidate in protocol.environments
            if candidate.id == sample.environment_id
        ),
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
    if sample.retained_performance_percent < limits.min_retained_performance_percent:
        failures.append("retention")

    return AcceptanceResult(passed=not failures, failures=tuple(failures))
