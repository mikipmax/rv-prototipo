"""Replayable provenance pipeline for cartridge screening."""

import csv
import hashlib
import math
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Tuple

from hme_bench.acceptance import evaluate_sample, evaluate_short_screening_sample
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
SCHEMA_VERSION = "HME_SCREENING_FINALIZED_V1"
SCHEDULE_HEADERS = [
    "sequence_id", "stage", "sequence", "control_phase", "control_type",
    "unit_id", "variant_id", "replicate", "flow_lpm", "random_seed",
    "prior_seed", "prior_schedule_sha256",
]
FINALIZED_HEADERS = [
    "schema_version", "schedule_path", "schedule_sha256", "stage",
    "random_seed", "prior_seed", "prior_schedule_sha256", "sequence_id",
    "run_id", "session_id", "control_phase", "control_type", "unit_id",
    "variant_id", "replicate", "flow_lpm", "raw_path", "raw_sha256",
    "calibration_valid", "calibration_evidence_path",
    "calibration_evidence_sha256", "leak_check_valid", "leak_evidence_path",
    "leak_evidence_sha256", "analysis_start_s", "analysis_end_s",
    "source_windows", "inspired_temp_c", "humidity_gain_mg_l",
    "pressure_drop_pa", "inspired_co2_percent", "dead_space_ml",
    "passed", "failures", "session_valid", "session_failures",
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
    calibration_evidence_path: Path
    calibration_evidence_sha256: str
    leak_evidence_path: Path
    leak_evidence_sha256: str


@dataclass(frozen=True)
class ScreeningRunInput:
    schedule_sequence: str
    raw_path: Path
    context: ScreeningRunContext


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
class _ControlObservation:
    sequence_id: str
    phase: str
    control_type: str
    humidity_gain_mg_l: float
    inspired_temp_c: float
    inspired_co2_percent: float
    pressure_drop_pa: float
    droplets_or_particles: bool


@dataclass(frozen=True)
class _SessionResult:
    passed: bool
    failures: Tuple[str, ...]


@dataclass(frozen=True)
class FinalizedSession:
    schedule_path: str
    schedule_sha256: str
    stage: int
    random_seed: int
    prior_seed: str
    prior_schedule_sha256: str
    session_id: str
    session_valid: bool
    session_failures: Tuple[str, ...]
    records: Tuple[Dict[str, str], ...]


def _sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _is_sha256(value):
    return (
        type(value) is str and len(value) == 64
        and all(character in "0123456789abcdefABCDEF" for character in value)
    )


def _verify_evidence(path, expected, label):
    candidate = Path(path)
    if not candidate.is_file():
        raise ValueError(f"{label} evidence file does not exist")
    if candidate.stat().st_size <= 0:
        raise ValueError(f"{label} evidence file is empty")
    actual = _sha256(candidate)
    if not _is_sha256(expected) or actual.lower() != expected.lower():
        raise ValueError(f"{label} evidence SHA-256 mismatch")


def _validate_context(context, verify_evidence=True):
    if type(context) is not ScreeningRunContext:
        raise ValueError("typed ScreeningRunContext required")
    for field in ("run_id", "session_id", "schedule_sequence"):
        if type(getattr(context, field)) is not str or not getattr(context, field):
            raise ValueError(f"context {field} must be non-empty")
    for field in ("unit_id", "variant_id"):
        if type(getattr(context, field)) is not str:
            raise ValueError(f"context {field} must be a string")
    if type(context.replicate) is not int or context.replicate < 0:
        raise ValueError("context replicate must be a non-negative integer")
    for field in (
        "schedule_sha256", "raw_sha256", "calibration_evidence_sha256",
        "leak_evidence_sha256",
    ):
        if not _is_sha256(getattr(context, field)):
            raise ValueError(f"context {field} must be 64 hexadecimal characters")
    for field in ("calibration_valid", "leak_check_valid"):
        if type(getattr(context, field)) is not bool:
            raise ValueError(f"context {field} must be boolean")
        if not getattr(context, field):
            raise ValueError(f"context {field} must be true")
    if verify_evidence:
        _verify_evidence(
            context.calibration_evidence_path,
            context.calibration_evidence_sha256, "calibration",
        )
        _verify_evidence(
            context.leak_evidence_path, context.leak_evidence_sha256, "leak",
        )


def _append_unique(items, value):
    if value not in items:
        items.append(value)


def _validate_windows(measurements, protocol):
    previous_end = None
    previous_timestamp = None
    boundary = False
    for index, item in enumerate(measurements):
        context = _context(item)
        start, end = item.window_start_s, item.window_end_s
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
        if previous_timestamp is not None and item.timestamp_s <= previous_timestamp:
            raise ValueError("screening timestamps must increase")
        if not start <= item.timestamp_s <= end:
            raise ValueError(f"{context}: timestamp outside window")
        if item.flow_dp_max_source_gap_s > protocol.flow_dp_max_source_gap_seconds:
            raise ValueError(f"{context}: FLOW/DP gap exceeds limit")
        if item.co2_max_source_gap_s > protocol.co2_max_source_gap_seconds:
            raise ValueError(f"{context}: CO2 gap exceeds limit")
        if item.flow_dp_source_sample_count < math.ceil(
            duration * protocol.flow_dp_source_rate_hz
        ):
            raise ValueError(f"{context}: FLOW/DP count below 20 Hz")
        if item.co2_source_sample_count < math.ceil(
            duration * protocol.co2_source_rate_hz
        ):
            raise ValueError(f"{context}: CO2 count below 10 Hz")
        boundary = boundary or math.isclose(
            end, STABILIZATION_SECONDS, rel_tol=0, abs_tol=TIME_TOLERANCE_S
        )
        previous_end, previous_timestamp = end, item.timestamp_s
    if not boundary:
        raise ValueError("exact boundary at 120 s required")
    if previous_end is None or not math.isclose(
        previous_end, REQUIRED_END_SECONDS, rel_tol=0, abs_tol=TIME_TOLERANCE_S
    ):
        raise ValueError("screening must end exactly 1200 s")


def _evaluate_measurements(measurements, protocol, context, candidate, environment_id="ac_16", required_flow_lpm=None):
    validate_approved_protocol(protocol)
    _validate_context(context)
    if type(measurements) is not tuple or not measurements:
        raise ValueError("non-empty measurement tuple required")
    if environment_id not in {"ac_22", "ac_16", "cold_6"}:
        raise ValueError("characterization environment must be ac_22, ac_16, or cold_6")
    environment = next(item for item in protocol.environments if item.id == environment_id)
    targets = []
    for item in measurements:
        if type(item) is not CampaignMeasurement:
            raise ValueError("CampaignMeasurement required")
        _validate_measurement(item)
        if item.environment_id != environment_id:
            raise ValueError("screening environment does not match requested environment")
        _validate_environment(item, environment, protocol)
        target = _snap_flow(item.flow_lpm, protocol, _context(item))
        if target not in (30, 60):
            raise ValueError("screening flow must be 30 or 60")
        targets.append(target)
    if len(set(targets)) != 1:
        raise ValueError("one target flow required")
    if required_flow_lpm is not None and targets[0] != required_flow_lpm:
        raise ValueError(f"characterization flow must be {required_flow_lpm:g} L/min")
    _validate_windows(measurements, protocol)

    failures, analysis = [], []
    target = targets[0]
    for item in measurements:
        label = _context(item)
        if item.droplets_detected:
            _append_unique(failures, f"{label}:droplets")
        if item.particles_above_control:
            _append_unique(failures, f"{label}:particles")
        if item.window_start_s < STABILIZATION_SECONDS - TIME_TOLERANCE_S:
            continue
        analysis.append(item)
        if candidate:
            if environment_id == "ac_16":
                result = evaluate_short_screening_sample(
                    to_bench_sample(item, target, 0), protocol
                )
            else:
                result = evaluate_sample(to_bench_sample(item, target, 100), protocol)
            for failure in result.failures:
                _append_unique(failures, f"{label}:{failure}")
    return ScreeningRunResult(
        passed=not failures, failures=tuple(failures),
        duration_seconds=1200, analysis_start_s=120, analysis_end_s=1200,
        source_windows=len(measurements), flow_lpm=target,
        min_inspired_temp_c=min(item.inspired_temp_c for item in analysis),
        min_humidity_gain_mg_l=min(item.humidity_gain_mg_l for item in analysis),
        max_pressure_drop_pa=max(item.pressure_drop_pa for item in analysis),
        max_inspired_co2_percent=max(item.inspired_co2_percent for item in analysis),
        max_dead_space_ml=max(item.dead_space_ml for item in analysis),
        context=context,
    )


def evaluate_screening_run(measurements, protocol, context):
    """Direct candidate evaluation; finalization never accepts this result."""
    return _evaluate_measurements(measurements, protocol, context, candidate=True)


def evaluate_screening_csv(path, protocol, context):
    _validate_context(context)
    actual = _sha256(path)
    if actual.lower() != context.raw_sha256.lower():
        raise ValueError("raw SHA-256 mismatch")
    return _evaluate_measurements(
        read_campaign_measurements(Path(path)), protocol, context, candidate=True
    )


def evaluate_characterization_run(measurements, protocol, context, environment_id, required_flow_lpm=None):
    """Evaluate a traceable 20-minute spot characterization in one cold/dry environment."""
    return _evaluate_measurements(
        measurements, protocol, context, candidate=True, environment_id=environment_id,
        required_flow_lpm=required_flow_lpm,
    )


def evaluate_characterization_csv(path, protocol, context, environment_id, required_flow_lpm=None):
    """Hash-check and replay a spot-characterization CSV."""
    _validate_context(context)
    actual = _sha256(path)
    if actual.lower() != context.raw_sha256.lower():
        raise ValueError("raw SHA-256 mismatch")
    return evaluate_characterization_run(
        read_campaign_measurements(Path(path)), protocol, context, environment_id,
        required_flow_lpm=required_flow_lpm,
    )


def _evaluate_input(run_input, protocol, candidate):
    if type(run_input) is not ScreeningRunInput:
        raise ValueError("every manifest item must be ScreeningRunInput")
    if run_input.schedule_sequence != run_input.context.schedule_sequence:
        raise ValueError("input/context schedule sequence mismatch")
    _validate_context(run_input.context)
    actual = _sha256(run_input.raw_path)
    if actual.lower() != run_input.context.raw_sha256.lower():
        raise ValueError("raw SHA-256 mismatch")
    return _evaluate_measurements(
        read_campaign_measurements(Path(run_input.raw_path)),
        protocol, run_input.context, candidate,
    )


def _validate_schedule_shape(entries):
    if len(entries) < 4:
        raise ValueError("schedule below minimum four control entries")
    if len({item.sequence_id for item in entries}) != len(entries):
        raise ValueError("duplicate schedule sequence")
    unit_ids = [item.unit_id for item in entries if item.unit_id]
    if len(unit_ids) != len(set(unit_ids)):
        raise ValueError("duplicate nonempty unit_id")
    if [item.sequence for item in entries] != list(range(1, len(entries) + 1)):
        raise ValueError("schedule sequence must be contiguous")
    stages = {item.stage for item in entries}
    seeds = {item.random_seed for item in entries}
    flows = {item.flow_lpm for item in entries}
    if len(stages) != 1 or len(seeds) != 1 or len(flows) != 1:
        raise ValueError("schedule stage/seed/flow must be constant")
    stage = entries[0].stage
    if (stage, entries[0].flow_lpm) not in {(30, 30), (60, 60)}:
        raise ValueError("schedule stage/flow semantics invalid")
    if stage == 30:
        if any(item.prior_seed or item.prior_schedule_sha256 for item in entries):
            raise ValueError("stage30 prior fields must be empty")
        if len(unit_ids) != 36:
            raise ValueError("stage30 requires exactly 36 unique units")
    else:
        prior_seeds = {item.prior_seed for item in entries}
        prior_hashes = {item.prior_schedule_sha256 for item in entries}
        if (
            len(prior_seeds) != 1 or not next(iter(prior_seeds))
            or len(prior_hashes) != 1
            or not _is_sha256(next(iter(prior_hashes)))
        ):
            raise ValueError("stage60 prior seed/hash must be present and constant")
    expected_edges = [
        ("pre", "blank"), ("pre", "commercial"),
        ("post", "blank"), ("post", "commercial"),
    ]
    actual_edges = [
        (entries[0].control_phase, entries[0].control_type),
        (entries[1].control_phase, entries[1].control_type),
        (entries[-2].control_phase, entries[-2].control_type),
        (entries[-1].control_phase, entries[-1].control_type),
    ]
    if actual_edges != expected_edges:
        raise ValueError("schedule pre/post controls invalid")
    batch = 0
    for item in entries[2:-2]:
        if item.control_type:
            if (
                item.control_phase != "interleaved"
                or item.control_type != "commercial"
                or not 1 <= batch <= 12
            ):
                raise ValueError("interleaved commercial layout invalid")
            batch = 0
        else:
            batch += 1
            if batch > 12:
                raise ValueError("missing interleaved commercial after 12 units")
    if batch:
        raise ValueError("missing interleaved commercial after final units")


def read_screening_schedule(path):
    path = Path(path)
    digest = _sha256(path)
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != SCHEDULE_HEADERS:
            raise ValueError("schedule exact headers invalid")
        rows = list(reader)
    entries = []
    for row in rows:
        try:
            stage = int(row["stage"])
            sequence = int(row["sequence"])
            flow = float(row["flow_lpm"])
            seed = int(row["random_seed"])
        except ValueError as error:
            raise ValueError("schedule numeric field invalid") from error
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


def _validate_controls(observations, entries):
    expected = [item for item in entries if item.control_type]
    if len(observations) != len(expected):
        raise ValueError("control observations must exactly match schedule")
    by_sequence = {item.sequence_id: item for item in observations}
    if len(by_sequence) != len(observations):
        raise ValueError("duplicate control observation")
    for entry in expected:
        item = by_sequence.get(entry.sequence_id)
        if (
            item is None or item.phase != entry.control_phase
            or item.control_type != entry.control_type
        ):
            raise ValueError("control observation/schedule mismatch")
    failures = []
    pressure_limit = 5 if entries[0].flow_lpm == 30 else 10
    thresholds = {
        "humidity_gain_mg_l": (0.5, "humidity_drift"),
        "inspired_temp_c": (0.5, "temperature_drift"),
        "inspired_co2_percent": (0.1, "co2_drift"),
        "pressure_drop_pa": (pressure_limit, "pressure_drift"),
    }
    for kind in ("blank", "commercial"):
        items = [item for item in observations if item.control_type == kind]
        pre = [item for item in items if item.phase == "pre"]
        if len(pre) != 1:
            raise ValueError(f"exactly one pre {kind} required")
        for item in items:
            if item.phase == "pre":
                continue
            for field, (limit, code) in thresholds.items():
                if abs(getattr(item, field) - getattr(pre[0], field)) > limit:
                    _append_unique(failures, code)
    if any(item.droplets_or_particles for item in observations):
        _append_unique(failures, "control_safety")
    return _SessionResult(not failures, tuple(failures))


def _number(value):
    return f"{value:g}"


def finalize_screening_session(schedule_path, run_inputs, protocol):
    """Replay every scheduled raw/evidence bundle; constructed results are rejected."""
    schedule_path = Path(schedule_path).resolve()
    entries = read_screening_schedule(schedule_path)
    if type(run_inputs) is not tuple:
        raise ValueError("run manifest must be a tuple of ScreeningRunInput")
    for item in run_inputs:
        if type(item) is not ScreeningRunInput:
            raise ValueError("every manifest item must be ScreeningRunInput")
    sequences = [item.schedule_sequence for item in run_inputs]
    if len(sequences) != len(set(sequences)):
        raise ValueError("duplicate manifest schedule sequence")
    expected = [item.sequence_id for item in entries]
    if set(sequences) != set(expected) or len(sequences) != len(expected):
        raise ValueError("manifest missing/extra entries; exact schedule required")
    run_ids = [item.context.run_id for item in run_inputs]
    if len(run_ids) != len(set(run_ids)):
        raise ValueError("duplicate control or unit run_id")
    by_sequence = {item.schedule_sequence: item for item in run_inputs}
    sessions = {item.context.session_id for item in run_inputs}
    if len(sessions) != 1:
        raise ValueError("all inputs must share one session_id")
    digest = entries[0].schedule_sha256
    results = []
    control_observations = []
    input_order = []
    for entry in entries:
        run_input = by_sequence[entry.sequence_id]
        context = run_input.context
        if context.schedule_sha256.lower() != digest.lower():
            raise ValueError("context schedule SHA-256 mismatch")
        if (
            context.unit_id, context.variant_id, str(context.replicate)
        ) != (
            entry.unit_id, entry.variant_id,
            entry.replicate if entry.replicate else "0",
        ):
            raise ValueError("context identity does not match schedule")
        result = _evaluate_input(run_input, protocol, candidate=not bool(entry.control_type))
        if result.flow_lpm != entry.flow_lpm:
            raise ValueError("raw flow does not match schedule flow")
        results.append(result)
        input_order.append(run_input)
        if entry.control_type:
            control_observations.append(_ControlObservation(
                sequence_id=entry.sequence_id, phase=entry.control_phase,
                control_type=entry.control_type,
                humidity_gain_mg_l=result.min_humidity_gain_mg_l,
                inspired_temp_c=result.min_inspired_temp_c,
                inspired_co2_percent=result.max_inspired_co2_percent,
                pressure_drop_pa=result.max_pressure_drop_pa,
                droplets_or_particles=not result.passed,
            ))
    session = _validate_controls(tuple(control_observations), entries)
    records = []
    session_id = next(iter(sessions))
    for entry, run_input, result in zip(entries, input_order, results):
        context = result.context
        passed = result.passed and session.passed
        records.append({
            "schema_version": SCHEMA_VERSION,
            "schedule_path": str(schedule_path),
            "schedule_sha256": digest,
            "stage": str(entry.stage), "random_seed": str(entry.random_seed),
            "prior_seed": entry.prior_seed,
            "prior_schedule_sha256": entry.prior_schedule_sha256,
            "sequence_id": entry.sequence_id, "run_id": context.run_id,
            "session_id": session_id, "control_phase": entry.control_phase,
            "control_type": entry.control_type, "unit_id": entry.unit_id,
            "variant_id": entry.variant_id, "replicate": entry.replicate,
            "flow_lpm": _number(result.flow_lpm),
            "raw_path": str(Path(run_input.raw_path).resolve()),
            "raw_sha256": context.raw_sha256.lower(),
            "calibration_valid": "true",
            "calibration_evidence_path": str(Path(context.calibration_evidence_path).resolve()),
            "calibration_evidence_sha256": context.calibration_evidence_sha256.lower(),
            "leak_check_valid": "true",
            "leak_evidence_path": str(Path(context.leak_evidence_path).resolve()),
            "leak_evidence_sha256": context.leak_evidence_sha256.lower(),
            "analysis_start_s": _number(result.analysis_start_s),
            "analysis_end_s": _number(result.analysis_end_s),
            "source_windows": str(result.source_windows),
            "inspired_temp_c": _number(result.min_inspired_temp_c),
            "humidity_gain_mg_l": _number(result.min_humidity_gain_mg_l),
            "pressure_drop_pa": _number(result.max_pressure_drop_pa),
            "inspired_co2_percent": _number(result.max_inspired_co2_percent),
            "dead_space_ml": _number(result.max_dead_space_ml),
            "passed": "true" if passed else "false",
            "failures": ";".join(result.failures),
            "session_valid": "true" if session.passed else "false",
            "session_failures": ";".join(session.failures),
        })
    first = entries[0]
    return FinalizedSession(
        schedule_path=str(schedule_path), schedule_sha256=digest,
        stage=first.stage, random_seed=first.random_seed,
        prior_seed=first.prior_seed,
        prior_schedule_sha256=first.prior_schedule_sha256,
        session_id=session_id, session_valid=session.passed,
        session_failures=session.failures, records=tuple(records),
    )


def write_finalized_session(path, finalized):
    if type(finalized) is not FinalizedSession:
        raise ValueError("FinalizedSession required")
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary_name = None
    try:
        with tempfile.NamedTemporaryFile(
            "w", newline="", encoding="utf-8", dir=destination.parent,
            prefix=f".{destination.name}.", suffix=".tmp", delete=False,
        ) as handle:
            temporary_name = handle.name
            writer = csv.DictWriter(handle, fieldnames=FINALIZED_HEADERS, lineterminator="\n")
            writer.writeheader()
            writer.writerows(finalized.records)
        os.replace(temporary_name, destination)
    except BaseException:
        if temporary_name is not None:
            Path(temporary_name).unlink(missing_ok=True)
        raise


def _literal_bool(value, field):
    if value not in {"true", "false"}:
        raise ValueError(f"finalized {field} must be exact true/false")
    return value == "true"


def verify_finalized_session_artifact(finalized_path, schedule_path, protocol):
    finalized_path = Path(finalized_path)
    with finalized_path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != FINALIZED_HEADERS:
            raise ValueError("finalized artifact exact headers invalid")
        stored = list(reader)
    if not stored or any(row["schema_version"] != SCHEMA_VERSION for row in stored):
        raise ValueError("finalized artifact schema_version invalid")
    resolved_schedule = str(Path(schedule_path).resolve())
    if any(row["schedule_path"] != resolved_schedule for row in stored):
        raise ValueError("finalized artifact schedule path mismatch")
    inputs = []
    for row in stored:
        context = ScreeningRunContext(
            run_id=row["run_id"], session_id=row["session_id"],
            unit_id=row["unit_id"], variant_id=row["variant_id"],
            replicate=int(row["replicate"]) if row["replicate"] else 0,
            schedule_sequence=row["sequence_id"],
            schedule_sha256=row["schedule_sha256"],
            raw_sha256=row["raw_sha256"],
            calibration_valid=_literal_bool(row["calibration_valid"], "calibration_valid"),
            leak_check_valid=_literal_bool(row["leak_check_valid"], "leak_check_valid"),
            calibration_evidence_path=Path(row["calibration_evidence_path"]),
            calibration_evidence_sha256=row["calibration_evidence_sha256"],
            leak_evidence_path=Path(row["leak_evidence_path"]),
            leak_evidence_sha256=row["leak_evidence_sha256"],
        )
        inputs.append(ScreeningRunInput(
            schedule_sequence=row["sequence_id"],
            raw_path=Path(row["raw_path"]), context=context,
        ))
    replayed = finalize_screening_session(
        Path(schedule_path), tuple(inputs), protocol
    )
    if list(replayed.records) != stored:
        raise ValueError("finalized artifact mismatch after replay")
    return replayed
