"""End-to-end integrity and acceptance gate for calibrated HME campaigns."""

import math

from hme_bench.acceptance import evaluate_sample
from hme_bench.models import (
    AcceptanceResult,
    BenchSample,
    CampaignMeasurement,
    CampaignResult,
    EnvironmentRunResult,
    Protocol,
)
from hme_bench.psychrometrics import absolute_humidity_mg_l, humidity_gain_mg_l
from hme_bench.protocol import validate_approved_protocol

NUMERIC_FIELDS = (
    "timestamp_s", "window_start_s", "window_end_s", "flow_lpm",
    "inlet_temp_c", "inlet_rh_percent", "inspired_temp_c",
    "inspired_rh_percent", "pressure_drop_pa", "inspired_co2_percent",
    "dead_space_ml", "flow_dp_max_source_gap_s", "co2_max_source_gap_s", "inlet_humidity_mg_l", "inspired_humidity_mg_l",
    "humidity_gain_mg_l",
)
DOMAINS = {
    "inlet_temp_c": (-20.0, 50.0),
    "inspired_temp_c": (-20.0, 50.0),
    "inlet_rh_percent": (0.0, 100.0),
    "inspired_rh_percent": (0.0, 100.0),
    "pressure_drop_pa": (0.0, 500.0),
    "inspired_co2_percent": (0.0, 5.0),
    "dead_space_ml": (0.0, 500.0),
    "flow_dp_max_source_gap_s": (0.0, float("inf")),
    "co2_max_source_gap_s": (0.0, float("inf")),
}
TIME_TOLERANCE_S = 1e-6
SOURCE_RATE_HZ = 10.0
HUMIDITY_TOLERANCE_MG_L = 1e-6


def _computed_humidity(measurement: CampaignMeasurement) -> tuple[float, float, float]:
    inlet = absolute_humidity_mg_l(
        measurement.inlet_temp_c, measurement.inlet_rh_percent
    )
    inspired = absolute_humidity_mg_l(
        measurement.inspired_temp_c, measurement.inspired_rh_percent
    )
    return inlet, inspired, humidity_gain_mg_l(inlet, inspired)


def _context(measurement: CampaignMeasurement) -> str:
    environment = measurement.environment_id if type(measurement.environment_id) is str else repr(measurement.environment_id)
    timestamp = measurement.timestamp_s
    timestamp_text = f"{timestamp:g}" if type(timestamp) in (int, float) and math.isfinite(timestamp) else repr(timestamp)
    return f"{environment}@{timestamp_text}"


def _validate_measurement(measurement: CampaignMeasurement) -> None:
    context = _context(measurement)
    if type(measurement.environment_id) is not str or not measurement.environment_id:
        raise ValueError(f"{context}: environment_id invalido")
    for field in NUMERIC_FIELDS:
        value = getattr(measurement, field)
        if type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError(f"{context}: {field} debe ser numerico finito")
        domain = DOMAINS.get(field)
        if domain is not None and not domain[0] <= value <= domain[1]:
            raise ValueError(f"{context}: {field} fuera de dominio")
    for count_field in ("flow_dp_source_sample_count", "co2_source_sample_count"):
        if type(getattr(measurement, count_field)) is not int:
            raise ValueError(f"{context}: {count_field} debe ser entero")
    for field in ("droplets_detected", "particles_above_control"):
        if type(getattr(measurement, field)) is not bool:
            raise ValueError(f"{context}: {field} debe ser booleano")

    recomputed = _computed_humidity(measurement)
    cached = (
        measurement.inlet_humidity_mg_l,
        measurement.inspired_humidity_mg_l,
        measurement.humidity_gain_mg_l,
    )
    if any(
        not math.isclose(actual, expected, rel_tol=0.0, abs_tol=HUMIDITY_TOLERANCE_MG_L)
        for actual, expected in zip(cached, recomputed)
    ):
        raise ValueError(f"{context}: humedad cacheada inconsistente")


def to_bench_sample(
    measurement: CampaignMeasurement, target_flow: float, retention: float
) -> BenchSample:
    """Adapt a measurement while recomputing humidity from primary channels."""
    _, _, gain = _computed_humidity(measurement)
    return BenchSample(
        environment_id=measurement.environment_id,
        flow_lpm=target_flow,
        inspired_temp_c=measurement.inspired_temp_c,
        humidity_gain_mg_l=gain,
        pressure_drop_pa=measurement.pressure_drop_pa,
        inspired_co2_percent=measurement.inspired_co2_percent,
        dead_space_ml=measurement.dead_space_ml,
        retained_performance_percent=retention,
        droplets_detected=measurement.droplets_detected,
        particles_above_control=measurement.particles_above_control,
    )


def _snap_flow(flow_lpm: float, protocol: Protocol, context: str) -> float:
    target = min(protocol.flows_lpm, key=lambda candidate: abs(flow_lpm - candidate))
    if abs(flow_lpm - target) > protocol.flow_tolerance_lpm:
        raise ValueError(f"{context}: flujo {flow_lpm:g} fuera de tolerancia")
    return target


def _validate_environment(measurement, environment, protocol) -> None:
    context = _context(measurement)
    if abs(measurement.inlet_temp_c - environment.temp_c) > protocol.environment_temp_tolerance_c:
        raise ValueError(f"{context}: temperatura de entrada no corresponde al ambiente")
    if not environment.rh_min_percent <= measurement.inlet_rh_percent <= environment.rh_max_percent:
        raise ValueError(f"{context}: humedad relativa de entrada no corresponde al ambiente")


def _validate_windows(environment_id, run_measurements, required_duration, protocol):
    previous_end = None
    previous_timestamp = None
    for index, measurement in enumerate(run_measurements):
        context = _context(measurement)
        if measurement.window_start_s >= measurement.window_end_s:
            raise ValueError(f"{context}: ventana debe cumplir inicio < fin")
        window_duration = measurement.window_end_s - measurement.window_start_s
        if window_duration > protocol.max_aggregation_window_seconds + TIME_TOLERANCE_S:
            raise ValueError(
                f"{context}: ventana supera {protocol.max_aggregation_window_seconds:g} s"
            )
        if measurement.flow_dp_max_source_gap_s > protocol.flow_dp_max_source_gap_seconds:
            raise ValueError(
                f"{context}: hueco FLOW/DP supera {protocol.flow_dp_max_source_gap_seconds:g} s"
            )
        if measurement.co2_max_source_gap_s > protocol.co2_max_source_gap_seconds:
            raise ValueError(
                f"{context}: hueco CO2 supera {protocol.co2_max_source_gap_seconds:g} s"
            )
        if not measurement.window_start_s <= measurement.timestamp_s <= measurement.window_end_s:
            raise ValueError(f"{context}: timestamp fuera de ventana")
        if index == 0 and not math.isclose(measurement.window_start_s, 0.0, rel_tol=0.0, abs_tol=TIME_TOLERANCE_S):
            raise ValueError(f"{environment_id}: ventanas deben iniciar en 0")
        if previous_end is not None and not math.isclose(measurement.window_start_s, previous_end, rel_tol=0.0, abs_tol=TIME_TOLERANCE_S):
            raise ValueError(f"{environment_id}: ventanas deben ser continuas sin gap ni overlap")
        if previous_timestamp is not None and measurement.timestamp_s <= previous_timestamp:
            raise ValueError(f"{environment_id}: timestamps deben ser estrictamente crecientes")
        flow_dp_minimum = math.ceil(window_duration * protocol.flow_dp_source_rate_hz)
        co2_minimum = math.ceil(window_duration * protocol.co2_source_rate_hz)
        if measurement.flow_dp_source_sample_count < flow_dp_minimum:
            raise ValueError(f"{context}: conteo FLOW/DP menor que 20 Hz")
        if measurement.co2_source_sample_count < co2_minimum:
            raise ValueError(f"{context}: conteo CO2 menor que 10 Hz")
        previous_end = measurement.window_end_s
        previous_timestamp = measurement.timestamp_s
    duration = run_measurements[-1].window_end_s - run_measurements[0].window_start_s
    if duration < required_duration:
        raise ValueError(f"{environment_id}: duracion continua menor que {required_duration:g} s")
    return duration


def evaluate_environment_run(
    measurements: tuple[CampaignMeasurement, ...], protocol: Protocol,
    environment_id: str,
) -> EnvironmentRunResult:
    """Replay one complete environment run through the approved four-hour gate."""
    validate_approved_protocol(protocol)
    approved = {environment.id: environment for environment in protocol.environments}
    if type(environment_id) is not str or environment_id not in approved:
        raise ValueError("environment_id must identify one approved environment")
    if type(measurements) is not tuple or not measurements:
        raise ValueError("non-empty measurement tuple required")
    for measurement in measurements:
        if type(measurement) is not CampaignMeasurement:
            raise ValueError("CampaignMeasurement required")
        _validate_measurement(measurement)
        if measurement.environment_id != environment_id:
            raise ValueError("measurement environment_id does not match requested run")

    required_duration = protocol.duration_minutes * 60
    duration_seconds = _validate_windows(
        environment_id, measurements, required_duration, protocol
    )
    snapped = []
    for measurement in measurements:
        _validate_environment(measurement, approved[environment_id], protocol)
        snapped.append((measurement, _snap_flow(
            measurement.flow_lpm, protocol, _context(measurement)
        )))
    covered = {target for _, target in snapped}
    missing = [flow for flow in protocol.flows_lpm if flow not in covered]
    if missing:
        raise ValueError(f"{environment_id}: cobertura de flujo faltante {missing[0]:g}")
    reference_flow = protocol.retention_reference_flow_lpm
    if snapped[0][1] != reference_flow or snapped[-1][1] != reference_flow:
        raise ValueError(
            f"{environment_id}: flujo de referencia debe estar en primera y ultima ventana"
        )
    reference_window = protocol.retention_reference_window_seconds
    first_duration = snapped[0][0].window_end_s - snapped[0][0].window_start_s
    last_duration = snapped[-1][0].window_end_s - snapped[-1][0].window_start_s
    if not math.isclose(first_duration, reference_window, rel_tol=0.0, abs_tol=TIME_TOLERANCE_S) or not math.isclose(last_duration, reference_window, rel_tol=0.0, abs_tol=TIME_TOLERANCE_S):
        raise ValueError(
            f"{environment_id}: ventanas de referencia deben durar {reference_window:g} s"
        )
    _, _, initial_gain = _computed_humidity(snapped[0][0])
    _, _, final_gain = _computed_humidity(snapped[-1][0])
    if initial_gain <= 0:
        raise ValueError(f"{environment_id}: ganancia inicial debe ser positiva")
    retention = final_gain / initial_gain * 100.0
    if not math.isfinite(retention):
        raise ValueError(f"{environment_id}: retencion calculada no finita")

    sample_results = []
    run_failures = []
    for measurement, target in snapped:
        raw_result = evaluate_sample(to_bench_sample(measurement, target, retention), protocol)
        sample_failures = tuple(failure for failure in raw_result.failures if failure != "retention")
        result = AcceptanceResult(passed=not sample_failures, failures=sample_failures)
        sample_results.append(result)
        for failure in sample_failures:
            run_failures.append(f"{environment_id}@{measurement.timestamp_s:g}:{failure}")
    if retention < protocol.limits.min_retained_performance_percent:
        run_failures.append(f"{environment_id}:retention")
    return EnvironmentRunResult(
        environment_id=environment_id, duration_seconds=duration_seconds,
        retained_performance_percent=retention, sample_results=tuple(sample_results),
        passed=not run_failures, failures=tuple(run_failures),
    )


def evaluate_campaign(
    measurements: tuple[CampaignMeasurement, ...], protocol: Protocol
) -> CampaignResult:
    """Validate raw integrity and continuous coverage before acceptance."""
    validate_approved_protocol(protocol)
    for measurement in measurements:
        _validate_measurement(measurement)

    approved_ids = tuple(environment.id for environment in protocol.environments)
    observed_ids = tuple(dict.fromkeys(item.environment_id for item in measurements))
    if set(observed_ids) != set(approved_ids) or len(observed_ids) != len(approved_ids):
        raise ValueError("cobertura de ambientes invalida: se requieren exactamente " + ",".join(approved_ids))

    grouped = {environment_id: [] for environment_id in approved_ids}
    for measurement in measurements:
        grouped[measurement.environment_id].append(measurement)
    runs = []
    campaign_failures = []

    for environment_id in approved_ids:
        run = evaluate_environment_run(tuple(grouped[environment_id]), protocol, environment_id)
        runs.append(run)
        campaign_failures.extend(run.failures)
    return CampaignResult(runs=tuple(runs), passed=not campaign_failures, failures=tuple(campaign_failures))
