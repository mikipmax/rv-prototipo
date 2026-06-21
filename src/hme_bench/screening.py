"""Bound, temporal acceptance pipeline for cartridge screening."""

import csv
import hashlib
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Tuple

from hme_bench.acceptance import evaluate_short_screening_sample
from hme_bench.acquisition import read_campaign_measurements
from hme_bench.campaign import (
    TIME_TOLERANCE_S, _context, _snap_flow, _validate_environment,
    _validate_measurement, to_bench_sample,
)
from hme_bench.models import CampaignMeasurement, Protocol
from hme_bench.protocol import validate_approved_protocol

STABILIZATION_SECONDS = 120.0
REQUIRED_END_SECONDS = 1200.0
MAX_WINDOW_SECONDS = 60.0
SCHEDULE_HEADERS = [
    "sequence_id", "stage", "sequence", "control_phase", "control_type",
    "unit_id", "variant_id", "replicate", "flow_lpm", "random_seed",
    "prior_seed", "prior_schedule_sha256",
]


@dataclass(frozen=True)
class ScreeningRunContext:
    run_id: str
    session_id: str
    unit_id: str
    variant_id: str
    replicate: int
    schedule_sequence: str
    schedule_sha256: str
    raw_sha256: str
    calibration_valid: bool
    leak_check_valid: bool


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
    context: ScreeningRunContext
    calibration_valid: bool
    leak_check_valid: bool


@dataclass(frozen=True)
class ScheduleEntry:
    sequence_id: str
    stage: int
    sequence: int
    control_phase: str
    control_type: str
    unit_id: str
    variant_id: str
    replicate: str
    flow_lpm: float
    random_seed: int
    prior_seed: str
    prior_schedule_sha256: str
    schedule_sha256: str


@dataclass(frozen=True)
class ControlObservation:
    sequence_id: str
    session_id: str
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
    schedule_sha256: str
    session_id: str


def _is_sha256(value):
    return (
        type(value) is str and len(value) == 64
        and all(character in "0123456789abcdefABCDEF" for character in value)
    )


def _validate_context(context):
    if type(context) is not ScreeningRunContext:
        raise ValueError("a typed ScreeningRunContext is required")
    for field in (
        "run_id", "session_id", "unit_id", "variant_id", "schedule_sequence",
    ):
        if type(getattr(context, field)) is not str or not getattr(context, field):
            raise ValueError(f"context {field} must be a non-empty string")
    if type(context.replicate) is not int or context.replicate < 1:
        raise ValueError("context replicate must be a positive integer")
    for field in ("schedule_sha256", "raw_sha256"):
        if not _is_sha256(getattr(context, field)):
            raise ValueError(f"context {field} must be 64 hexadecimal characters")
    for field in ("calibration_valid", "leak_check_valid"):
        if type(getattr(context, field)) is not bool:
            raise ValueError(f"context {field} must be boolean")
        if not getattr(context, field):
            raise ValueError(f"context {field} must be true")


def _append_unique(items, value):
    if value not in items:
        items.append(value)


def _validate_window_sequence(measurements, protocol):
    previous_end = None
    previous_timestamp = None
    boundary_120 = False
    for index, measurement in enumerate(measurements):
        context = _context(measurement)
        start, end = measurement.window_start_s, measurement.window_end_s
        if start >= end:
            raise ValueError(f"{context}: window start must be before end")
        duration = end - start
        if duration > MAX_WINDOW_SECONDS + TIME_TOLERANCE_S:
            raise ValueError(f"{context}: window exceeds 60 s")
        if index == 0 and not math.isclose(start, 0, rel_tol=0, abs_tol=TIME_TOLERANCE_S):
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
        previous_end, previous_timestamp = end, measurement.timestamp_s
    if not boundary_120:
        raise ValueError("screening requires an exact boundary at 120 s")
    if previous_end is None or not math.isclose(
        previous_end, REQUIRED_END_SECONDS, rel_tol=0, abs_tol=TIME_TOLERANCE_S
    ):
        raise ValueError("screening must end exactly 1200 s")


def evaluate_screening_run(
    measurements: Tuple[CampaignMeasurement, ...], protocol: Protocol,
    context: ScreeningRunContext,
) -> ScreeningRunResult:
    validate_approved_protocol(protocol)
    _validate_context(context)
    if type(measurements) is not tuple or not measurements:
        raise ValueError("screening measurements must be a non-empty tuple")
    environment = next(item for item in protocol.environments if item.id == "ac_16")
    targets = []
    for measurement in measurements:
        if type(measurement) is not CampaignMeasurement:
            raise ValueError("measurements must be CampaignMeasurement values")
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

    failures, analysis = [], []
    target = targets[0]
    for measurement in measurements:
        context_text = _context(measurement)
        if measurement.droplets_detected:
            _append_unique(failures, f"{context_text}:droplets")
        if measurement.particles_above_control:
            _append_unique(failures, f"{context_text}:particles")
        if measurement.window_start_s < STABILIZATION_SECONDS - TIME_TOLERANCE_S:
            continue
        analysis.append(measurement)
        result = evaluate_short_screening_sample(
            to_bench_sample(measurement, target_flow=target, retention=0), protocol
        )
        for failure in result.failures:
            _append_unique(failures, f"{context_text}:{failure}")
    if not analysis:
        raise ValueError("screening has no analysis windows")
    return ScreeningRunResult(
        passed=not failures, failures=tuple(failures),
        duration_seconds=REQUIRED_END_SECONDS,
        analysis_start_s=STABILIZATION_SECONDS,
        analysis_end_s=REQUIRED_END_SECONDS,
        source_windows=len(measurements), flow_lpm=target,
        min_inspired_temp_c=min(item.inspired_temp_c for item in analysis),
        min_humidity_gain_mg_l=min(item.humidity_gain_mg_l for item in analysis),
        max_pressure_drop_pa=max(item.pressure_drop_pa for item in analysis),
        max_inspired_co2_percent=max(item.inspired_co2_percent for item in analysis),
        max_dead_space_ml=max(item.dead_space_ml for item in analysis),
        context=context, calibration_valid=context.calibration_valid,
        leak_check_valid=context.leak_check_valid,
    )


def evaluate_screening_csv(path: Path, protocol: Protocol, context: ScreeningRunContext):
    _validate_context(context)
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if actual.lower() != context.raw_sha256.lower():
        raise ValueError("raw SHA-256 mismatch")
    return evaluate_screening_run(read_campaign_measurements(path), protocol, context)


def _validate_schedule_shape(entries):
    if not entries:
        raise ValueError("schedule is empty")
    if len({entry.sequence_id for entry in entries}) != len(entries):
        raise ValueError("schedule sequence IDs must be unique")
    if [entry.sequence for entry in entries] != list(range(1, len(entries) + 1)):
        raise ValueError("schedule sequence must be contiguous")
    if len({entry.stage for entry in entries}) != 1:
        raise ValueError("schedule must contain one stage")
    if len({entry.random_seed for entry in entries}) != 1:
        raise ValueError("schedule must contain one seed")
    if len({entry.flow_lpm for entry in entries}) != 1:
        raise ValueError("schedule must contain one flow")
    if entries[0].control_phase != "pre" or entries[0].control_type != "blank":
        raise ValueError("schedule must begin pre blank")
    if entries[1].control_phase != "pre" or entries[1].control_type != "commercial":
        raise ValueError("schedule must begin pre commercial")
    if entries[-2].control_phase != "post" or entries[-2].control_type != "blank":
        raise ValueError("schedule must end post blank")
    if entries[-1].control_phase != "post" or entries[-1].control_type != "commercial":
        raise ValueError("schedule must end post commercial")
    batch = 0
    for entry in entries[2:-2]:
        if entry.control_type:
            if entry.control_phase != "interleaved" or entry.control_type != "commercial":
                raise ValueError("invalid interleaved control")
            if not 1 <= batch <= 12:
                raise ValueError("interleaved commercial required after each <=12 units")
            batch = 0
        else:
            batch += 1
            if batch > 12:
                raise ValueError("interleaved commercial missing after 12 units")
    if batch:
        raise ValueError("interleaved commercial missing after final unit batch")


def read_screening_schedule(path: Path) -> Tuple[ScheduleEntry, ...]:
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != SCHEDULE_HEADERS:
            raise ValueError("schedule has invalid exact headers")
        rows = list(reader)
    entries = []
    for row in rows:
        try:
            stage, sequence = int(row["stage"]), int(row["sequence"])
            flow, seed = float(row["flow_lpm"]), int(row["random_seed"])
        except ValueError as error:
            raise ValueError("schedule contains invalid numeric fields") from error
        if stage not in (30, 60) or flow != stage:
            raise ValueError("schedule stage/flow binding invalid")
        if bool(row["control_type"]) == bool(row["unit_id"]):
            raise ValueError("schedule row must be exactly control or unit")
        entries.append(ScheduleEntry(
            sequence_id=row["sequence_id"], stage=stage, sequence=sequence,
            control_phase=row["control_phase"], control_type=row["control_type"],
            unit_id=row["unit_id"], variant_id=row["variant_id"],
            replicate=row["replicate"], flow_lpm=flow, random_seed=seed,
            prior_seed=row["prior_seed"],
            prior_schedule_sha256=row["prior_schedule_sha256"],
            schedule_sha256=digest,
        ))
    result = tuple(entries)
    _validate_schedule_shape(result)
    return result


def _validate_control(observation):
    if type(observation) is not ControlObservation:
        raise ValueError("controls must be typed ControlObservation values")
    for field in ("sequence_id", "session_id"):
        if type(getattr(observation, field)) is not str or not getattr(observation, field):
            raise ValueError(f"control {field} is required")
    for field in ("humidity_gain_mg_l", "inspired_temp_c",
                  "inspired_co2_percent", "pressure_drop_pa", "flow_lpm"):
        value = getattr(observation, field)
        if type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError(f"control {field} must be finite")
    for field in ("droplets_detected", "particles_above_control", "run_valid"):
        if type(getattr(observation, field)) is not bool:
            raise ValueError(f"control {field} must be boolean")


def validate_session_controls(observations, schedule_entries, tested_unit_ids):
    if type(schedule_entries) is not tuple or not schedule_entries:
        raise ValueError("typed schedule entries are required")
    _validate_schedule_shape(schedule_entries)
    digest = schedule_entries[0].schedule_sha256
    if not _is_sha256(digest) or any(item.schedule_sha256 != digest for item in schedule_entries):
        raise ValueError("schedule SHA-256 binding invalid")
    scheduled_units = {item.unit_id for item in schedule_entries if item.unit_id}
    if scheduled_units != set(tested_unit_ids):
        raise ValueError("tested unit IDs must exactly match schedule")
    expected = {item.sequence_id: item for item in schedule_entries if item.control_type}
    if type(observations) is not tuple:
        raise ValueError("control observations must be a tuple")
    for item in observations:
        _validate_control(item)
    if len({item.sequence_id for item in observations}) != len(observations):
        raise ValueError("duplicate control observation sequence")
    actual = {item.sequence_id: item for item in observations}
    if set(actual) != set(expected):
        raise ValueError("missing or extra controls; exact schedule binding required")
    sessions = {item.session_id for item in observations}
    if len(sessions) != 1:
        raise ValueError("controls must share one session_id")

    failures = []
    by_kind = {"blank": [], "commercial": []}
    for sequence_id, observation in actual.items():
        entry = expected[sequence_id]
        if (
            observation.phase != entry.control_phase
            or observation.control_type != entry.control_type
            or observation.flow_lpm != entry.flow_lpm
        ):
            raise ValueError("control observation does not match schedule entry")
        by_kind[observation.control_type].append(observation)
        if not observation.run_valid:
            _append_unique(failures, "control_invalid")
        if observation.droplets_detected or observation.particles_above_control:
            _append_unique(failures, "control_safety")

    pressure_limit = 5.0 if schedule_entries[0].flow_lpm == 30 else 10.0
    thresholds = {
        "humidity_gain_mg_l": (0.5, "humidity_drift"),
        "inspired_temp_c": (0.5, "temperature_drift"),
        "inspired_co2_percent": (0.1, "co2_drift"),
        "pressure_drop_pa": (pressure_limit, "pressure_drift"),
    }
    for kind, items in by_kind.items():
        pre = [item for item in items if item.phase == "pre"]
        if len(pre) != 1:
            raise ValueError(f"exactly one pre {kind} control required")
        comparisons = [item for item in items if item.phase != "pre"]
        for item in comparisons:
            for field, (limit, code) in thresholds.items():
                if abs(getattr(item, field) - getattr(pre[0], field)) > limit:
                    _append_unique(failures, code)
    return SessionControlResult(
        passed=not failures, failures=tuple(failures),
        schedule_sha256=digest, session_id=next(iter(sessions)),
    )


def _number(value):
    return f"{value:g}"


def screening_result_to_record(result, session_result):
    if type(result) is not ScreeningRunResult:
        raise ValueError("computed ScreeningRunResult required")
    if type(session_result) is not SessionControlResult:
        raise ValueError("validated SessionControlResult required")
    context = result.context
    if context.schedule_sha256.lower() != session_result.schedule_sha256.lower():
        raise ValueError("schedule SHA-256 binding mismatch")
    if context.session_id != session_result.session_id:
        raise ValueError("session_id binding mismatch")
    failures = list(result.failures)
    for failure in session_result.failures:
        _append_unique(failures, f"session:{failure}")
    passed = result.passed and session_result.passed
    return {
        "run_id": context.run_id, "session_id": context.session_id,
        "unit_id": context.unit_id, "variant_id": context.variant_id,
        "replicate": str(context.replicate),
        "schedule_sequence": context.schedule_sequence,
        "schedule_sha256": context.schedule_sha256.lower(),
        "raw_sha256": context.raw_sha256.lower(),
        "calibration_valid": "true", "leak_check_valid": "true",
        "analysis_start_s": _number(result.analysis_start_s),
        "analysis_end_s": _number(result.analysis_end_s),
        "source_windows": str(result.source_windows),
        "flow_lpm": _number(result.flow_lpm),
        "inspired_temp_c": _number(result.min_inspired_temp_c),
        "humidity_gain_mg_l": _number(result.min_humidity_gain_mg_l),
        "pressure_drop_pa": _number(result.max_pressure_drop_pa),
        "inspired_co2_percent": _number(result.max_inspired_co2_percent),
        "dead_space_ml": _number(result.max_dead_space_ml),
        "passed": "true" if passed else "false",
        "discard_reasons": ";".join(failures),
    }


def finalize_screening_session(schedule_path, run_results, control_observations):
    entries = read_screening_schedule(schedule_path)
    digest = entries[0].schedule_sha256
    if type(run_results) is not tuple:
        raise ValueError("run_results must be a tuple")
    unit_entries = {item.sequence_id: item for item in entries if item.unit_id}
    seen_units, sessions = set(), set()
    for result in run_results:
        if type(result) is not ScreeningRunResult:
            raise ValueError("all runs must be computed ScreeningRunResult values")
        context = result.context
        if context.schedule_sha256.lower() != digest.lower():
            raise ValueError("run schedule SHA-256 mismatch")
        entry = unit_entries.get(context.schedule_sequence)
        if entry is None or (
            context.unit_id, context.variant_id, str(context.replicate)
        ) != (entry.unit_id, entry.variant_id, entry.replicate):
            raise ValueError("run context does not match scheduled unit")
        if context.unit_id in seen_units:
            raise ValueError("duplicate run unit")
        seen_units.add(context.unit_id)
        sessions.add(context.session_id)
    if len(sessions) != 1:
        raise ValueError("all runs must share one session_id")
    session = validate_session_controls(
        control_observations, entries, seen_units
    )
    if session.session_id != next(iter(sessions)):
        raise ValueError("run/control session_id mismatch")
    return tuple(screening_result_to_record(result, session) for result in run_results)
