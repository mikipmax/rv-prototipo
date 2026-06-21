"""Temporal integrity and acceptance gates for 20-minute cartridge screening."""

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Tuple

from hme_bench.acceptance import evaluate_short_screening_sample
from hme_bench.acquisition import read_campaign_measurements
from hme_bench.campaign import (
    TIME_TOLERANCE_S,
    _context,
    _snap_flow,
    _validate_environment,
    _validate_measurement,
    to_bench_sample,
)
from hme_bench.models import CampaignMeasurement, Protocol
from hme_bench.protocol import validate_approved_protocol

STABILIZATION_SECONDS = 120.0
REQUIRED_END_SECONDS = 1200.0
MAX_WINDOW_SECONDS = 60.0


@dataclass(frozen=True)
class ScreeningRunResult:
    passed: bool
    failures: Tuple[str, ...]
    duration_seconds: float
    analysis_start_s: float
    analysis_end_s: float
    source_windows: int
    flow_lpm: float
    min_inspired_temp_c: float
    min_humidity_gain_mg_l: float
    max_pressure_drop_pa: float
    max_inspired_co2_percent: float
    max_dead_space_ml: float


@dataclass(frozen=True)
class ControlObservation:
    observation_id: str
    phase: str
    control_type: str
    flow_lpm: float
    humidity_gain_mg_l: float
    inspired_temp_c: float
    inspired_co2_percent: float
    pressure_drop_pa: float
    droplets_detected: bool
    particles_above_control: bool
    run_valid: bool


@dataclass(frozen=True)
class SessionControlResult:
    passed: bool
    failures: Tuple[str, ...]


def _append_unique(items, value):
    if value not in items:
        items.append(value)


def _validate_window_sequence(measurements, protocol):
    previous_end = None
    previous_timestamp = None
    boundary_120 = False
    for index, measurement in enumerate(measurements):
        context = _context(measurement)
        start = measurement.window_start_s
        end = measurement.window_end_s
        if start >= end:
            raise ValueError(f"{context}: window start must be before end")
        duration = end - start
        if duration > MAX_WINDOW_SECONDS + TIME_TOLERANCE_S:
            raise ValueError(f"{context}: window exceeds 60 s")
        if index == 0 and not math.isclose(start, 0, abs_tol=TIME_TOLERANCE_S):
            raise ValueError("screening windows must start at 0")
        if previous_end is not None and not math.isclose(
            start, previous_end, rel_tol=0, abs_tol=TIME_TOLERANCE_S
        ):
            raise ValueError("screening windows must be continuous")
        if previous_timestamp is not None and measurement.timestamp_s <= previous_timestamp:
            raise ValueError("screening timestamps must be strictly increasing")
        if not start <= measurement.timestamp_s <= end:
            raise ValueError(f"{context}: timestamp outside window")
        if measurement.flow_dp_max_source_gap_s > protocol.flow_dp_max_source_gap_seconds:
            raise ValueError(f"{context}: FLOW/DP gap exceeds limit")
        if measurement.co2_max_source_gap_s > protocol.co2_max_source_gap_seconds:
            raise ValueError(f"{context}: CO2 gap exceeds limit")
        if measurement.flow_dp_source_sample_count < math.ceil(
            duration * protocol.flow_dp_source_rate_hz
        ):
            raise ValueError(f"{context}: FLOW/DP count below 20 Hz")
        if measurement.co2_source_sample_count < math.ceil(
            duration * protocol.co2_source_rate_hz
        ):
            raise ValueError(f"{context}: CO2 count below 10 Hz")
        boundary_120 = boundary_120 or math.isclose(
            end, STABILIZATION_SECONDS, rel_tol=0, abs_tol=TIME_TOLERANCE_S
        )
        previous_end = end
        previous_timestamp = measurement.timestamp_s
    if not boundary_120:
        raise ValueError("screening requires an exact window boundary at 120 s")
    if previous_end is None or previous_end < REQUIRED_END_SECONDS - TIME_TOLERANCE_S:
        raise ValueError("screening requires continuous coverage through at least 1200 s")


def evaluate_screening_run(
    measurements: Tuple[CampaignMeasurement, ...], protocol: Protocol
) -> ScreeningRunResult:
    """Revalidate typed raw windows; never accepts caller-provided summaries."""
    validate_approved_protocol(protocol)
    if type(measurements) is not tuple or not measurements:
        raise ValueError("screening measurements must be a non-empty tuple")

    environment = next(item for item in protocol.environments if item.id == "ac_16")
    targets = []
    for measurement in measurements:
        if type(measurement) is not CampaignMeasurement:
            raise ValueError("screening measurements must be CampaignMeasurement values")
        _validate_measurement(measurement)
        if measurement.environment_id != "ac_16":
            raise ValueError("screening requires only environment ac_16")
        _validate_environment(measurement, environment, protocol)
        target = _snap_flow(measurement.flow_lpm, protocol, _context(measurement))
        if target not in (30, 60):
            raise ValueError("screening target flow must be 30 or 60")
        targets.append(target)
    if len(set(targets)) != 1:
        raise ValueError("screening run must use one target flow")

    _validate_window_sequence(measurements, protocol)
    failures = []
    analysis = []
    target = targets[0]
    for measurement in measurements:
        context = _context(measurement)
        if measurement.droplets_detected:
            _append_unique(failures, f"{context}:droplets")
        if measurement.particles_above_control:
            _append_unique(failures, f"{context}:particles")
        if measurement.window_start_s + TIME_TOLERANCE_S < STABILIZATION_SECONDS:
            continue
        analysis.append(measurement)
        result = evaluate_short_screening_sample(
            to_bench_sample(measurement, target_flow=target, retention=0), protocol
        )
        for failure in result.failures:
            _append_unique(failures, f"{context}:{failure}")

    if not analysis:
        raise ValueError("screening has no analysis windows after 120 s")
    return ScreeningRunResult(
        passed=not failures,
        failures=tuple(failures),
        duration_seconds=measurements[-1].window_end_s,
        analysis_start_s=STABILIZATION_SECONDS,
        analysis_end_s=min(measurements[-1].window_end_s, REQUIRED_END_SECONDS),
        source_windows=len(measurements),
        flow_lpm=target,
        min_inspired_temp_c=min(item.inspired_temp_c for item in analysis),
        min_humidity_gain_mg_l=min(item.humidity_gain_mg_l for item in analysis),
        max_pressure_drop_pa=max(item.pressure_drop_pa for item in analysis),
        max_inspired_co2_percent=max(item.inspired_co2_percent for item in analysis),
        max_dead_space_ml=max(item.dead_space_ml for item in analysis),
    )


def evaluate_screening_csv(path: Path, protocol: Protocol) -> ScreeningRunResult:
    return evaluate_screening_run(read_campaign_measurements(path), protocol)


def _number(value):
    return f"{value:g}"


def screening_result_to_record(
    result: ScreeningRunResult, *, raw_sha256: str,
    session_controls: SessionControlResult,
) -> Dict[str, str]:
    """Derive the record; an invalid control session can never emit PASS."""
    if type(session_controls) is not SessionControlResult:
        raise ValueError("session_controls must be a validated SessionControlResult")
    if (
        type(raw_sha256) is not str
        or len(raw_sha256) != 64
        or any(character not in "0123456789abcdefABCDEF" for character in raw_sha256)
    ):
        raise ValueError("raw_sha256 must contain 64 hexadecimal characters")
    combined_failures = list(result.failures)
    for failure in session_controls.failures:
        _append_unique(combined_failures, f"session:{failure}")
    passed = result.passed and session_controls.passed
    return {
        "analysis_start_s": _number(result.analysis_start_s),
        "analysis_end_s": _number(result.analysis_end_s),
        "source_windows": str(result.source_windows),
        "raw_sha256": raw_sha256.lower(),
        "validity": "valid" if session_controls.passed else "invalid_session",
        "flow_lpm": _number(result.flow_lpm),
        "inspired_temp_c": _number(result.min_inspired_temp_c),
        "humidity_gain_mg_l": _number(result.min_humidity_gain_mg_l),
        "pressure_drop_pa": _number(result.max_pressure_drop_pa),
        "inspired_co2_percent": _number(result.max_inspired_co2_percent),
        "dead_space_ml": _number(result.max_dead_space_ml),
        "passed": "true" if passed else "false",
        "discard_reasons": ";".join(combined_failures),
    }


def _validate_control_value(observation):
    if type(observation) is not ControlObservation:
        raise ValueError("controls must be typed ControlObservation values")
    if observation.phase not in {"pre", "interleaved", "post"}:
        raise ValueError("invalid control phase")
    if observation.control_type not in {"blank", "commercial"}:
        raise ValueError("invalid control type")
    if observation.flow_lpm not in (30, 60):
        raise ValueError("control flow must be 30 or 60")
    for field in (
        "humidity_gain_mg_l", "inspired_temp_c", "inspired_co2_percent",
        "pressure_drop_pa",
    ):
        value = getattr(observation, field)
        if type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError(f"control {field} must be finite")
    for field in ("droplets_detected", "particles_above_control", "run_valid"):
        if type(getattr(observation, field)) is not bool:
            raise ValueError(f"control {field} must be boolean")


def validate_session_controls(
    observations: Tuple[ControlObservation, ...], *, expected_interleaved: int
) -> SessionControlResult:
    """Validate pre/post blank+commercial and periodic commercial drift."""
    if type(observations) is not tuple or not observations:
        raise ValueError("session controls are required")
    if type(expected_interleaved) is not int or expected_interleaved < 0:
        raise ValueError("expected_interleaved must be a non-negative integer")
    for observation in observations:
        _validate_control_value(observation)
    if len({item.observation_id for item in observations}) != len(observations):
        raise ValueError("control observation IDs must be unique")
    flows = {item.flow_lpm for item in observations}
    if len(flows) != 1:
        raise ValueError("controls must use one flow")

    def select(phase, kind):
        return [item for item in observations if item.phase == phase and item.control_type == kind]

    for phase in ("pre", "post"):
        for kind in ("blank", "commercial"):
            if len(select(phase, kind)) != 1:
                raise ValueError(f"requires one {phase} {kind} control")
    interleaved = select("interleaved", "commercial")
    if len(interleaved) != expected_interleaved:
        raise ValueError("incorrect interleaved commercial control count")
    if select("interleaved", "blank"):
        raise ValueError("blank controls are only pre and post")

    failures = []
    for item in observations:
        if not item.run_valid:
            _append_unique(failures, "control_invalid")
        if item.droplets_detected or item.particles_above_control:
            _append_unique(failures, "control_safety")

    pressure_limit = 5.0 if next(iter(flows)) == 30 else 10.0
    thresholds = {
        "humidity_gain_mg_l": (0.5, "humidity_drift"),
        "inspired_temp_c": (0.5, "temperature_drift"),
        "inspired_co2_percent": (0.1, "co2_drift"),
        "pressure_drop_pa": (pressure_limit, "pressure_drift"),
    }
    for kind in ("blank", "commercial"):
        baseline = select("pre", kind)[0]
        comparisons = select("post", kind)
        if kind == "commercial":
            comparisons = interleaved + comparisons
        for item in comparisons:
            for field, (limit, code) in thresholds.items():
                if abs(getattr(item, field) - getattr(baseline, field)) > limit:
                    _append_unique(failures, code)
    return SessionControlResult(passed=not failures, failures=tuple(failures))
