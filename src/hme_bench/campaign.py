"""End-to-end integrity and acceptance gate for calibrated HME campaigns."""

import math
from collections import OrderedDict

from hme_bench.acceptance import evaluate_sample
from hme_bench.models import (
    BenchSample,
    CampaignMeasurement,
    CampaignResult,
    EnvironmentRunResult,
    Protocol,
)


def to_bench_sample(
    measurement: CampaignMeasurement, target_flow: float, retention: float
) -> BenchSample:
    """Adapt a raw typed measurement to the established acceptance API."""
    return BenchSample(
        environment_id=measurement.environment_id,
        flow_lpm=target_flow,
        inspired_temp_c=measurement.inspired_temp_c,
        humidity_gain_mg_l=measurement.humidity_gain_mg_l,
        pressure_drop_pa=measurement.pressure_drop_pa,
        inspired_co2_percent=measurement.inspired_co2_percent,
        dead_space_ml=measurement.dead_space_ml,
        retained_performance_percent=retention,
        droplets_detected=measurement.droplets_detected,
        particles_above_control=measurement.particles_above_control,
    )


def _snap_flow(flow_lpm: float, protocol: Protocol, environment_id: str, timestamp: float) -> float:
    target = min(protocol.flows_lpm, key=lambda candidate: abs(flow_lpm - candidate))
    if abs(flow_lpm - target) > protocol.flow_tolerance_lpm:
        raise ValueError(
            f"{environment_id}@{timestamp:g}: flujo {flow_lpm:g} fuera de tolerancia"
        )
    return target


def _validate_environment_measurement(
    measurement: CampaignMeasurement, environment, protocol: Protocol
) -> None:
    context = f"{measurement.environment_id}@{measurement.timestamp_s:g}"
    if abs(measurement.inlet_temp_c - environment.temp_c) > protocol.environment_temp_tolerance_c:
        raise ValueError(f"{context}: temperatura de entrada no corresponde al ambiente")
    if not environment.rh_min_percent <= measurement.inlet_rh_percent <= environment.rh_max_percent:
        raise ValueError(f"{context}: humedad relativa de entrada no corresponde al ambiente")


def evaluate_campaign(
    measurements: tuple[CampaignMeasurement, ...], protocol: Protocol
) -> CampaignResult:
    """Validate campaign integrity, calculate retention, and evaluate every sample."""
    approved_ids = tuple(environment.id for environment in protocol.environments)
    observed_ids = tuple(dict.fromkeys(item.environment_id for item in measurements))
    if set(observed_ids) != set(approved_ids) or len(observed_ids) != len(approved_ids):
        raise ValueError(
            "cobertura de ambientes invalida: se requieren exactamente "
            + ",".join(approved_ids)
        )

    grouped = OrderedDict((environment_id, []) for environment_id in observed_ids)
    for measurement in measurements:
        grouped[measurement.environment_id].append(measurement)

    environments = {environment.id: environment for environment in protocol.environments}
    runs = []
    campaign_failures = []
    required_duration = protocol.duration_minutes * 60

    for environment_id, run_measurements in grouped.items():
        environment = environments[environment_id]
        previous_timestamp = None
        snapped = []
        for measurement in run_measurements:
            if previous_timestamp is not None and measurement.timestamp_s <= previous_timestamp:
                raise ValueError(
                    f"{environment_id}: timestamps deben ser estrictamente crecientes"
                )
            previous_timestamp = measurement.timestamp_s
            _validate_environment_measurement(measurement, environment, protocol)
            snapped.append(
                (measurement, _snap_flow(
                    measurement.flow_lpm, protocol, environment_id, measurement.timestamp_s
                ))
            )

        covered = {target for _, target in snapped}
        missing = [flow for flow in protocol.flows_lpm if flow not in covered]
        if missing:
            raise ValueError(
                f"{environment_id}: cobertura de flujo faltante {missing[0]:g}"
            )

        reference = [
            measurement for measurement, target in snapped
            if target == protocol.retention_reference_flow_lpm
        ]
        if len(reference) < 2:
            raise ValueError(f"{environment_id}: faltan mediciones del flujo de referencia")
        duration_seconds = reference[-1].timestamp_s - reference[0].timestamp_s
        if duration_seconds < required_duration:
            raise ValueError(
                f"{environment_id}: duracion de referencia menor que {required_duration:g} s"
            )
        initial_gain = reference[0].humidity_gain_mg_l
        if not math.isfinite(initial_gain) or initial_gain <= 0:
            raise ValueError(f"{environment_id}: ganancia inicial debe ser positiva")
        retention = reference[-1].humidity_gain_mg_l / initial_gain * 100.0
        if not math.isfinite(retention) or not 0.0 <= retention <= 100.0:
            raise ValueError(f"{environment_id}: retencion calculada fuera de 0..100")

        sample_results = []
        run_failures = []
        for measurement, target in snapped:
            result = evaluate_sample(
                to_bench_sample(measurement, target_flow=target, retention=retention),
                protocol,
            )
            sample_results.append(result)
            for failure in result.failures:
                contextual = f"{environment_id}@{measurement.timestamp_s:g}:{failure}"
                run_failures.append(contextual)
                campaign_failures.append(contextual)

        runs.append(
            EnvironmentRunResult(
                environment_id=environment_id,
                duration_seconds=duration_seconds,
                retained_performance_percent=retention,
                sample_results=tuple(sample_results),
                passed=not run_failures,
                failures=tuple(run_failures),
            )
        )

    return CampaignResult(
        runs=tuple(runs),
        passed=not campaign_failures,
        failures=tuple(campaign_failures),
    )
