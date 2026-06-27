"""Replay-only gate for cartridge finalist selection and four-hour approval."""

import hashlib
import csv
import datetime
import gzip
import math
import json
import os
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Optional, Tuple

from hme_bench.acquisition import read_campaign_measurements
from hme_bench.campaign import evaluate_environment_run
from hme_bench.models import (
    AcceptanceResult, CampaignMeasurement, EnvironmentRunResult, Protocol,
)
from hme_bench.psychrometrics import absolute_humidity_mg_l
from hme_bench.screening import (
    ScreeningRunContext, evaluate_characterization_csv,
    verify_finalized_session_artifact,
)

SELECTION_SCHEMA = "HME_FINALIST_SELECTION_V2"
FINAL_SCHEMA = "HME_FINALIST_RESULT_V2"
TIE_ORDER = ("cold_6", "ac_16", "ac_22")
ROOT = Path(__file__).resolve().parents[2]
PROTOCOL_CONFIG = ROOT / "configs/bench_protocol.json"


@dataclass(frozen=True)
class FinalistRunContext:
    run_id: str
    unit_id: str
    variant_id: str
    replicate: int
    environment_id: str
    attempt_id: int
    kind: str
    raw_path: Path
    raw_sha256: str
    calibration_evidence_path: Path
    calibration_evidence_sha256: str
    leak_evidence_path: Path
    leak_evidence_sha256: str
    controls_evidence_path: Path
    controls_evidence_sha256: str
    study_manifest_path: Path
    study_manifest_sha256: str
    protocol_config_sha256: str
    git_commit: str
    repeat_reason: str = ""
    repeat_authorization_evidence_path: Optional[Path] = None
    repeat_authorization_evidence_sha256: str = ""
    flow_dp_raw_path: Optional[Path] = None
    flow_dp_raw_sha256: str = ""
    co2_raw_path: Optional[Path] = None
    co2_raw_sha256: str = ""
    trh_raw_path: Optional[Path] = None
    trh_raw_sha256: str = ""
    droplet_particle_evidence_path: Optional[Path] = None
    droplet_particle_evidence_sha256: str = ""
    dead_space_evidence_path: Optional[Path] = None
    dead_space_evidence_sha256: str = ""
    dead_space_calibration_evidence_path: Optional[Path] = None
    dead_space_calibration_evidence_sha256: str = ""
    mass_evidence_path: Optional[Path] = None
    mass_evidence_sha256: str = ""


@dataclass(frozen=True)
class ScreeningEligibilityInput:
    stage30_artifact_path: Path
    stage30_artifact_sha256: str
    stage30_schedule_path: Path
    stage30_schedule_sha256: str
    stage60_artifact_path: Path
    stage60_artifact_sha256: str
    stage60_schedule_path: Path
    stage60_schedule_sha256: str


@dataclass(frozen=True)
class FinalistRunInput:
    context: FinalistRunContext


@dataclass(frozen=True)
class SpotEvaluation:
    run_id: str
    unit_id: str
    replicate: int
    environment_id: str
    input_digest: str
    min_humidity_gain_mg_l: float
    passed: bool
    failures: Tuple[str, ...]


@dataclass(frozen=True)
class AttemptRecord:
    attempt_id: int
    input: FinalistRunInput
    context_digest: str
    structurally_valid: bool
    outcome: str
    failures: Tuple[str, ...]


@dataclass(frozen=True)
class AttemptDecision:
    unit_id: str
    replicate: int
    environment_id: str
    selected_attempt_id: int
    attempts: Tuple[AttemptRecord, ...]


@dataclass(frozen=True)
class _AttemptResolution:
    selected_input: FinalistRunInput
    result: object
    decision: AttemptDecision


@dataclass(frozen=True)
class FinalistSelection:
    variant_id: str
    status: str
    environment_id: Optional[str]
    environment_minima: Tuple[Tuple[str, float], ...]
    evaluations: Tuple[SpotEvaluation, ...]
    inputs: Tuple[FinalistRunInput, ...]
    attempt_history: Tuple[AttemptDecision, ...]
    eligibility: ScreeningEligibilityInput


@dataclass(frozen=True)
class CheckpointSummary:
    run_id: str
    timepoint_min: int
    window_start_s: float
    window_end_s: float
    humidity_gain_mg_l: float
    inlet_temp_c: float
    inspired_temp_c: float
    pressure_drop_pa: float
    inspired_co2_percent: float


@dataclass(frozen=True)
class RawWindowSummary:
    channel: str
    window_start_s: float
    window_end_s: float
    sample_count: int
    max_gap_s: float
    values: Tuple[Tuple[str, object], ...]


RAW_SCHEMA = "HME_RAW_V1"
RAW_HEADERS = {
    "flow_dp": ("timestamp_s", "flow_lpm", "pressure_drop_pa"),
    "co2": ("timestamp_s", "inspired_co2_percent"),
    "trh": ("timestamp_s", "inlet_temp_c", "inlet_rh_percent", "inspired_temp_c", "inspired_rh_percent"),
    "droplets_particles": ("timestamp_s", "droplets_detected", "particles_above_control"),
}
RAW_FIXED_RATES = {"flow_dp": 20.0, "co2": 10.0}


@dataclass(frozen=True)
class FinalVariantResult:
    variant_id: str
    environment_id: str
    status: str
    selection_artifact: Path
    selection_sha256: str
    selection_canonical_digest: str
    selection_minimal: dict
    runs: Tuple[EnvironmentRunResult, ...]
    inputs: Tuple[FinalistRunInput, ...]
    attempt_history: Tuple[AttemptDecision, ...]
    checkpoints: Tuple[CheckpointSummary, ...]
    canonical_raw_digests: Tuple[Tuple[str, str], ...]
    custody_summaries: Tuple["CustodySummary", ...]


@dataclass(frozen=True)
class _LongReplay:
    run: EnvironmentRunResult
    canonical: Tuple[CampaignMeasurement, ...]
    canonical_digest: str
    custody: "CustodySummary"


@dataclass(frozen=True)
class CustodySummary:
    run_id: str
    dead_space_upper_bound_ml: float
    dead_space_evidence_sha256: str
    initial_mass_g: float
    final_mass_g: float
    mass_timepoint_count: int
    mass_evidence_sha256: str


def _sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _is_hash(value):
    return type(value) is str and len(value) == 64 and all(c in "0123456789abcdefABCDEF" for c in value)


def _verify_file(path, expected, label):
    path = Path(path)
    if not path.is_file() or path.stat().st_size == 0:
        raise ValueError(f"{label} evidence missing or empty")
    if not _is_hash(expected) or _sha256(path).lower() != expected.lower():
        raise ValueError(f"{label} SHA-256 mismatch")


def _finite_number(value, field, minimum=None, maximum=None, strict_positive=False):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError(f"{field} must be a finite number")
    number = float(value)
    if strict_positive and number <= 0:
        raise ValueError(f"{field} must be > 0")
    if minimum is not None and number < minimum:
        raise ValueError(f"{field} below allowed domain")
    if maximum is not None and number > maximum:
        raise ValueError(f"{field} above allowed domain")
    return number


def _load_dead_space_evidence(context):
    payload = json.loads(Path(context.dead_space_evidence_path).read_text(encoding="utf-8"))
    expected = {
        "schema", "run_id", "unit", "method", "instrument_id",
        "measured_dead_space_ml", "expanded_uncertainty_ml", "calibration_sha256",
    }
    if type(payload) is not dict or set(payload) != expected:
        raise ValueError("dead-space evidence exact schema invalid")
    if payload["schema"] != "HME_DEAD_SPACE_V1" or payload["run_id"] != context.run_id:
        raise ValueError("dead-space schema/run_id mismatch")
    if payload["unit"] != "mL":
        raise ValueError("dead-space unit must be mL")
    if payload["method"] not in {"gas_displacement", "volumetric_fixture"}:
        raise ValueError("dead-space method not allowed")
    if type(payload["instrument_id"]) is not str or not payload["instrument_id"].strip():
        raise ValueError("dead-space instrument_id required")
    measured = _finite_number(payload["measured_dead_space_ml"], "measured_dead_space_ml", minimum=0)
    uncertainty = _finite_number(payload["expanded_uncertainty_ml"], "expanded_uncertainty_ml", minimum=0, maximum=5)
    if not _is_hash(payload["calibration_sha256"]) or payload["calibration_sha256"].lower() != context.dead_space_calibration_evidence_sha256.lower():
        raise ValueError("dead-space calibration_sha256 mismatch")
    return measured + uncertainty


def _load_mass_evidence(context):
    payload = json.loads(Path(context.mass_evidence_path).read_text(encoding="utf-8"))
    expected = {
        "schema", "run_id", "unit", "instrument_id", "initial_mass_g",
        "final_mass_g", "timepoint_count", "timepoints", "calibration_sha256",
    }
    if type(payload) is not dict or set(payload) != expected:
        raise ValueError("mass evidence exact schema invalid")
    if payload["schema"] != "HME_MASS_V1" or payload["run_id"] != context.run_id:
        raise ValueError("mass schema/run_id mismatch")
    if payload["unit"] != "g":
        raise ValueError("mass unit must be g")
    if type(payload["instrument_id"]) is not str or not payload["instrument_id"].strip():
        raise ValueError("mass instrument_id required")
    if not _is_hash(payload["calibration_sha256"]) or payload["calibration_sha256"].lower() != context.calibration_evidence_sha256.lower():
        raise ValueError("mass calibration_sha256 mismatch")
    if type(payload["timepoint_count"]) is not int or payload["timepoint_count"] != 9:
        raise ValueError("mass timepoint_count must be 9")
    points = payload["timepoints"]
    if type(points) is not list or len(points) != 9:
        raise ValueError("mass evidence requires nine timepoints")
    expected_minutes = list(range(0, 241, 30))
    masses = []
    for point, minute in zip(points, expected_minutes):
        if type(point) is not dict or set(point) != {"time_min", "mass_g"} or point["time_min"] != minute:
            raise ValueError("mass timepoints must be exactly 0..240 each 30 min")
        masses.append(_finite_number(point["mass_g"], "mass_g", strict_positive=True))
    initial = _finite_number(payload["initial_mass_g"], "initial_mass_g", strict_positive=True)
    final = _finite_number(payload["final_mass_g"], "final_mass_g", strict_positive=True)
    if initial != masses[0] or final != masses[-1]:
        raise ValueError("mass initial/final must match timepoint series")
    return initial, final, len(masses)


CONTROLS_SCHEMA = "HME_CONTROLS_V1"
CONTROLS_EXPECTED = {
    "schema", "run_id", "session_id", "environment_id", "schedule_sha256",
    "calibration_sha256", "leak_sha256", "zero_sha256", "controls",
}
CONTROL_OBSERVATION_KEYS = {
    "phase", "control_type", "raw_sha256", "humidity_gain_mg_l",
    "inspired_temp_c", "inspired_co2_percent", "pressure_drop_pa",
    "droplets_or_particles",
}
CONTROLS_DRIFT_THRESHOLDS = {
    "humidity_gain_mg_l": (0.5, "humidity"),
    "inspired_temp_c": (0.5, "temperature"),
    "inspired_co2_percent": (0.1, "co2"),
    "pressure_drop_pa": (5.0, "pressure"),
}


def _load_controls_evidence(context):
    """Replay the structured control session bound to this run; raise on any gap."""
    payload = json.loads(Path(context.controls_evidence_path).read_text(encoding="utf-8"))
    if type(payload) is not dict or set(payload) != CONTROLS_EXPECTED:
        raise ValueError("controls evidence exact schema invalid")
    if payload["schema"] != CONTROLS_SCHEMA:
        raise ValueError("controls evidence schema/version mismatch")
    if payload["run_id"] != context.run_id or payload["environment_id"] != context.environment_id:
        raise ValueError("controls evidence run_id/environment binding mismatch")
    if type(payload["session_id"]) is not str or not payload["session_id"].strip():
        raise ValueError("controls evidence session_id required")
    for field, expected in (
        ("schedule_sha256", context.study_manifest_sha256),
        ("calibration_sha256", context.calibration_evidence_sha256),
        ("leak_sha256", context.leak_evidence_sha256),
    ):
        if not _is_hash(payload[field]) or payload[field].lower() != expected.lower():
            raise ValueError(f"controls evidence {field} binding mismatch")
    # Under the structured-evidence approach, zero_sha256 and each observation's
    # raw_sha256 are declarative provenance (validated as hashes, not re-parsed):
    # the control session is summarized here rather than replayed from raw files.
    if not _is_hash(payload["zero_sha256"]):
        raise ValueError("controls evidence zero_sha256 invalid")
    observations = payload["controls"]
    if type(observations) is not list or not observations:
        raise ValueError("controls evidence requires observations")
    for observation in observations:
        if type(observation) is not dict or set(observation) != CONTROL_OBSERVATION_KEYS:
            raise ValueError("controls observation exact schema invalid")
        if observation["phase"] not in {"pre", "interleaved", "post"}:
            raise ValueError("controls observation phase invalid")
        if observation["control_type"] not in {"blank", "commercial"}:
            raise ValueError("controls observation control_type invalid")
        if observation["phase"] == "interleaved" and observation["control_type"] != "commercial":
            raise ValueError("controls interleaved observation must be commercial")
        if not _is_hash(observation["raw_sha256"]):
            raise ValueError("controls observation raw_sha256 invalid")
        if type(observation["droplets_or_particles"]) is not bool:
            raise ValueError("controls observation droplets_or_particles must be boolean")
        for field in CONTROLS_DRIFT_THRESHOLDS:
            _finite_number(observation[field], f"controls {field}")
    for control_type in ("blank", "commercial"):
        items = [item for item in observations if item["control_type"] == control_type]
        pre = [item for item in items if item["phase"] == "pre"]
        post = [item for item in items if item["phase"] == "post"]
        if len(pre) != 1 or len(post) != 1:
            raise ValueError(f"controls evidence requires one pre and one post {control_type}")
        baseline = pre[0]
        for item in items:
            if item is baseline:
                continue
            for field, (limit, code) in CONTROLS_DRIFT_THRESHOLDS.items():
                if abs(item[field] - baseline[field]) > limit:
                    raise ValueError(f"controls {code} drift exceeds threshold")
    if not any(item["phase"] == "interleaved" for item in observations):
        raise ValueError("controls evidence requires at least one interleaved commercial control")
    if any(item["droplets_or_particles"] for item in observations):
        raise ValueError("controls evidence reports a control safety violation")


def _open_raw_text(path):
    path = Path(path)
    if path.suffix.lower() == ".gz":
        return gzip.open(path, "rt", encoding="utf-8", newline="")
    return path.open("r", encoding="utf-8", newline="")


def _raw_number(value, field):
    try:
        number = float(value)
    except (TypeError, ValueError) as error:
        raise ValueError(f"raw {field} must be numeric") from error
    if not math.isfinite(number):
        raise ValueError(f"raw {field} must be finite")
    return number


def parse_raw_channel(path, expected_channel, expected_run_id, duration_s=14400):
    """Stream and validate one HME_RAW_V1 channel; return per-minute summaries."""
    if expected_channel not in RAW_HEADERS:
        raise ValueError("unknown raw channel")
    with _open_raw_text(path) as handle:
        metadata_line = handle.readline().rstrip("\r\n")
        if not metadata_line.startswith("# "):
            raise ValueError("raw metadata line missing")
        metadata = {}
        for part in metadata_line[2:].split(","):
            if "=" not in part:
                raise ValueError("raw metadata malformed")
            key, value = part.split("=", 1)
            if key in metadata:
                raise ValueError("raw metadata duplicate key")
            metadata[key] = value
        if set(metadata) != {"schema", "channel", "run_id", "sample_rate_hz", "duration_s"}:
            raise ValueError("raw metadata keys invalid")
        if metadata["schema"] != RAW_SCHEMA or metadata["channel"] != expected_channel:
            raise ValueError("raw schema/channel mismatch")
        if metadata["run_id"] != expected_run_id:
            raise ValueError("raw run_id mismatch")
        rate = _raw_number(metadata["sample_rate_hz"], "sample_rate_hz")
        declared_duration = _raw_number(metadata["duration_s"], "duration_s")
        if declared_duration != duration_s:
            raise ValueError("raw duration_s mismatch")
        if expected_channel in RAW_FIXED_RATES and rate != RAW_FIXED_RATES[expected_channel]:
            raise ValueError("raw sample_rate_hz mismatch")
        if expected_channel == "trh" and rate < 1:
            raise ValueError("TRH sample_rate_hz must be >= 1")
        if expected_channel == "droplets_particles" and rate < 1 / 60:
            raise ValueError("droplets/particles sample_rate_hz too low")
        reader = csv.DictReader(handle, strict=True)
        if tuple(reader.fieldnames or ()) != RAW_HEADERS[expected_channel]:
            raise ValueError("raw channel header mismatch")
        allowed_gap = {
            "flow_dp": 0.1,
            "co2": 0.2,
            "trh": 2 / rate,
            "droplets_particles": 60.1,
        }[expected_channel]
        windows = [{"count": 0, "first": None, "last": None, "gap": 0.0, "sums": {}, "max": {}, "any": {}, "special": {}} for _ in range(int(duration_s // 60))]
        previous = None
        for row in reader:
            if None in row:
                raise ValueError("raw row has extra columns")
            timestamp = _raw_number(row["timestamp_s"], "timestamp_s")
            if not 0 <= timestamp < duration_s:
                raise ValueError("raw timestamp outside declared duration")
            if previous is not None and timestamp <= previous:
                raise ValueError("raw timestamps must be strictly increasing")
            global_gap = 0.0 if previous is None else timestamp - previous
            if global_gap > allowed_gap + 1e-9:
                raise ValueError(f"raw {expected_channel} timestamp gap exceeds limit")
            index = int(timestamp // 60)
            window = windows[index]
            window["gap"] = max(window["gap"], global_gap)
            window["first"] = timestamp if window["first"] is None else window["first"]
            window["last"] = timestamp
            window["count"] += 1
            parsed_values = {}
            for field in RAW_HEADERS[expected_channel][1:]:
                if expected_channel == "droplets_particles":
                    if row[field] not in {"true", "false"}:
                        raise ValueError(f"raw {field} requires strict true/false")
                    window["any"][field] = window["any"].get(field, False) or row[field] == "true"
                    continue
                value = _raw_number(row[field], field)
                domains = {
                    "flow_lpm": (0, float("inf")), "pressure_drop_pa": (0, 500),
                    "inspired_co2_percent": (0, 5), "inlet_temp_c": (-20, 50),
                    "inspired_temp_c": (-20, 50), "inlet_rh_percent": (0, 100),
                    "inspired_rh_percent": (0, 100),
                }
                low, high = domains[field]
                if not low <= value <= high:
                    raise ValueError(f"raw {field} outside physical domain")
                parsed_values[field] = value
                window["sums"][field] = window["sums"].get(field, 0.0) + value
                window["max"][field] = max(window["max"].get(field, value), value)
            if expected_channel == "trh":
                inlet_ah = absolute_humidity_mg_l(
                    parsed_values["inlet_temp_c"], parsed_values["inlet_rh_percent"]
                )
                inspired_ah = absolute_humidity_mg_l(
                    parsed_values["inspired_temp_c"], parsed_values["inspired_rh_percent"]
                )
                special = window["special"]
                if "max_inlet_ah" not in special or inlet_ah > special["max_inlet_ah"]:
                    special.update({
                        "max_inlet_ah": inlet_ah,
                        "max_inlet_ah_temp_c": parsed_values["inlet_temp_c"],
                        "max_inlet_ah_rh_percent": parsed_values["inlet_rh_percent"],
                    })
                if "min_inspired_ah" not in special or inspired_ah < special["min_inspired_ah"]:
                    special.update({
                        "min_inspired_ah": inspired_ah,
                        "min_inspired_ah_temp_c": parsed_values["inspired_temp_c"],
                        "min_inspired_ah_rh_percent": parsed_values["inspired_rh_percent"],
                    })
                for field in ("inlet_temp_c", "inlet_rh_percent"):
                    special[f"min_{field}"] = min(special.get(f"min_{field}", parsed_values[field]), parsed_values[field])
                    special[f"max_{field}"] = max(special.get(f"max_{field}", parsed_values[field]), parsed_values[field])
                special["min_inspired_temp_c"] = min(
                    special.get("min_inspired_temp_c", parsed_values["inspired_temp_c"]),
                    parsed_values["inspired_temp_c"],
                )
            previous = timestamp
    minimum = math.ceil(rate * 60 - 1e-9)
    summaries = []
    for index, window in enumerate(windows):
        start, end = index * 60.0, (index + 1) * 60.0
        if window["count"] < minimum:
            raise ValueError(f"raw {expected_channel} sample count below declared rate in window {index}")
        edge_gap = max(window["first"] - start, end - window["last"], window["gap"])
        if edge_gap > allowed_gap + 1e-9:
            raise ValueError(f"raw {expected_channel} timestamp gap exceeds limit in window {index}")
        values = {}
        for field, total in window["sums"].items():
            values[f"mean_{field}"] = total / window["count"]
            values[f"max_{field}"] = window["max"][field]
        values.update({f"any_{field}": value for field, value in window["any"].items()})
        values.update(window["special"])
        summaries.append(RawWindowSummary(
            channel=expected_channel, window_start_s=start, window_end_s=end,
            sample_count=window["count"], max_gap_s=edge_gap,
            values=tuple(sorted(values.items())),
        ))
    return tuple(summaries)


def _verify_context(context, expected_kind):
    if type(context) is not FinalistRunContext:
        raise ValueError("typed FinalistRunContext required")
    for field in ("run_id", "unit_id", "variant_id", "environment_id", "git_commit"):
        if type(getattr(context, field)) is not str or not getattr(context, field):
            raise ValueError(f"context {field} must be non-empty")
    if context.kind != expected_kind:
        raise ValueError(f"context kind must be {expected_kind}")
    if context.environment_id not in TIE_ORDER:
        raise ValueError("unapproved finalist environment")
    if type(context.replicate) is not int or context.replicate not in (1, 2, 3):
        raise ValueError("replicate must be 1, 2, or 3")
    if type(context.attempt_id) is not int or context.attempt_id not in (1, 2):
        raise ValueError("attempt_id must be 1 or 2")
    if not all(c in "0123456789abcdefABCDEF" for c in context.git_commit) or not 7 <= len(context.git_commit) <= 64:
        raise ValueError("git_commit must be hexadecimal")
    _verify_file(context.raw_path, context.raw_sha256, "raw")
    _verify_file(context.calibration_evidence_path, context.calibration_evidence_sha256, "calibration")
    _verify_file(context.leak_evidence_path, context.leak_evidence_sha256, "leak")
    _verify_file(context.controls_evidence_path, context.controls_evidence_sha256, "controls")
    _load_controls_evidence(context)
    _verify_file(context.study_manifest_path, context.study_manifest_sha256, "study manifest")
    _verify_file(PROTOCOL_CONFIG, context.protocol_config_sha256, "protocol config")
    if context.attempt_id == 1 and (context.repeat_reason or context.repeat_authorization_evidence_path or context.repeat_authorization_evidence_sha256):
        raise ValueError("attempt 1 cannot contain repeat authorization")
    if expected_kind == "four_hour":
        channel_fields = (
            (context.flow_dp_raw_path, context.flow_dp_raw_sha256, "FLOW/DP raw"),
            (context.co2_raw_path, context.co2_raw_sha256, "CO2 raw"),
            (context.trh_raw_path, context.trh_raw_sha256, "TRH raw"),
            (context.droplet_particle_evidence_path, context.droplet_particle_evidence_sha256, "droplet/particle"),
        )
        paths = [Path(path).resolve() for path, _, _ in channel_fields if path is not None]
        if len(paths) != 4 or len(set(paths)) != 4 or Path(context.raw_path).resolve() in paths:
            raise ValueError("four-hour raw/evidence files must be present, distinct, and separate from aggregate CSV")
        for path, expected, label in channel_fields:
            _verify_file(path, expected, label)
        for path, expected, label in (
            (context.dead_space_evidence_path, context.dead_space_evidence_sha256, "dead-space"),
            (context.dead_space_calibration_evidence_path, context.dead_space_calibration_evidence_sha256, "dead-space calibration"),
            (context.mass_evidence_path, context.mass_evidence_sha256, "mass"),
        ):
            _verify_file(path, expected, label)


def _screening_context(context):
    return ScreeningRunContext(
        run_id=context.run_id, session_id="finalist-characterization",
        unit_id=context.unit_id, variant_id=context.variant_id,
        replicate=context.replicate, schedule_sequence=context.run_id,
        schedule_sha256=context.study_manifest_sha256,
        raw_sha256=context.raw_sha256, calibration_valid=True,
        leak_check_valid=True,
        calibration_evidence_path=context.calibration_evidence_path,
        calibration_evidence_sha256=context.calibration_evidence_sha256,
        leak_evidence_path=context.leak_evidence_path,
        leak_evidence_sha256=context.leak_evidence_sha256,
    )


def _evaluate_spot(item, protocol):
    context = item.context
    _verify_context(context, "spot")
    return evaluate_characterization_csv(
        context.raw_path, protocol, _screening_context(context), context.environment_id,
        required_flow_lpm=30,
    )


def _evaluate_long(item, protocol):
    context = item.context
    _verify_context(context, "four_hour")
    measurements = read_campaign_measurements(context.raw_path)
    if len(measurements) != 240:
        raise ValueError("four-hour aggregate must contain exactly 240 one-minute windows")
    for index, measurement in enumerate(measurements):
        if measurement.window_start_s != index * 60 or measurement.window_end_s != (index + 1) * 60:
            raise ValueError("four-hour aggregate requires exact contiguous 60 s windows")
    dead_space_upper = _load_dead_space_evidence(context)
    initial_mass, final_mass, mass_count = _load_mass_evidence(context)
    channels = {
        "flow_dp": parse_raw_channel(context.flow_dp_raw_path, "flow_dp", context.run_id),
        "co2": parse_raw_channel(context.co2_raw_path, "co2", context.run_id),
        "trh": parse_raw_channel(context.trh_raw_path, "trh", context.run_id),
        "droplets_particles": parse_raw_channel(
            context.droplet_particle_evidence_path, "droplets_particles", context.run_id
        ),
    }
    environment = next(candidate for candidate in protocol.environments if candidate.id == context.environment_id)
    canonical = []
    raw_failures = []
    audit_failures = []
    for index, measurement in enumerate(measurements):
        flow = dict(channels["flow_dp"][index].values)
        co2 = dict(channels["co2"][index].values)
        trh = dict(channels["trh"][index].values)
        safety = dict(channels["droplets_particles"][index].values)
        if abs(measurement.flow_lpm - flow["mean_flow_lpm"]) > protocol.flow_tolerance_lpm:
            raise ValueError("aggregate flow does not reconcile with FLOW/DP raw")
        raw_pressure = flow["max_pressure_drop_pa"]
        if measurement.pressure_drop_pa < raw_pressure or measurement.pressure_drop_pa - raw_pressure > 1:
            raise ValueError("aggregate pressure understates or differs from FLOW/DP raw")
        raw_co2 = co2["max_inspired_co2_percent"]
        if measurement.inspired_co2_percent < raw_co2 or measurement.inspired_co2_percent - raw_co2 > 0.05:
            raise ValueError("aggregate CO2 understates or differs from raw")
        tolerances = {
            "inlet_temp_c": 0.3, "inspired_temp_c": 0.3,
            "inlet_rh_percent": 2, "inspired_rh_percent": 2,
        }
        for field, tolerance in tolerances.items():
            if abs(getattr(measurement, field) - trh[f"mean_{field}"]) > tolerance:
                audit_failures.append(
                    f"{context.environment_id}@{index * 60:g}:aggregate_{field}_conflict"
                )
        raw_gain = absolute_humidity_mg_l(
            trh["mean_inspired_temp_c"], trh["mean_inspired_rh_percent"]
        ) - absolute_humidity_mg_l(
            trh["mean_inlet_temp_c"], trh["mean_inlet_rh_percent"]
        )
        if abs(measurement.humidity_gain_mg_l - raw_gain) > 1.0:
            audit_failures.append(
                f"{context.environment_id}@{index * 60:g}:aggregate_humidity_conflict"
            )
        if measurement.droplets_detected != safety["any_droplets_detected"]:
            raise ValueError("aggregate droplets flag does not reconcile with raw")
        if measurement.particles_above_control != safety["any_particles_above_control"]:
            raise ValueError("aggregate particles flag does not reconcile with raw")
        flow_summary = channels["flow_dp"][index]
        co2_summary = channels["co2"][index]
        if measurement.flow_dp_source_sample_count > flow_summary.sample_count or measurement.flow_dp_max_source_gap_s < flow_summary.max_gap_s - 1e-9:
            raise ValueError("aggregate FLOW/DP count/gap is not conservative")
        if measurement.co2_source_sample_count > co2_summary.sample_count or measurement.co2_max_source_gap_s < co2_summary.max_gap_s - 1e-9:
            raise ValueError("aggregate CO2 count/gap is not conservative")
        if (
            trh["min_inlet_temp_c"] < environment.temp_c - protocol.environment_temp_tolerance_c
            or trh["max_inlet_temp_c"] > environment.temp_c + protocol.environment_temp_tolerance_c
            or trh["min_inlet_rh_percent"] < environment.rh_min_percent
            or trh["max_inlet_rh_percent"] > environment.rh_max_percent
        ):
            raw_failures.append(f"{context.environment_id}@{index * 60:g}:raw_inlet_environment")
        if (
            environment.min_inspired_temp_c is not None
            and trh["min_inspired_temp_c"] < environment.min_inspired_temp_c
        ):
            raw_failures.append(f"{context.environment_id}@{index * 60:g}:temperature")
        inlet_humidity = trh["max_inlet_ah"]
        inspired_humidity = trh["min_inspired_ah"]
        canonical.append(CampaignMeasurement(
            timestamp_s=(index + 1) * 60.0,
            window_start_s=index * 60.0,
            window_end_s=(index + 1) * 60.0,
            flow_dp_source_sample_count=flow_summary.sample_count,
            co2_source_sample_count=co2_summary.sample_count,
            flow_dp_max_source_gap_s=flow_summary.max_gap_s,
            co2_max_source_gap_s=co2_summary.max_gap_s,
            environment_id=context.environment_id,
            flow_lpm=flow["mean_flow_lpm"],
            inlet_temp_c=trh["max_inlet_ah_temp_c"],
            inlet_rh_percent=trh["max_inlet_ah_rh_percent"],
            inspired_temp_c=trh["min_inspired_ah_temp_c"],
            inspired_rh_percent=trh["min_inspired_ah_rh_percent"],
            pressure_drop_pa=raw_pressure,
            inspired_co2_percent=raw_co2,
            dead_space_ml=dead_space_upper,
            droplets_detected=safety["any_droplets_detected"],
            particles_above_control=safety["any_particles_above_control"],
            inlet_humidity_mg_l=inlet_humidity,
            inspired_humidity_mg_l=inspired_humidity,
            humidity_gain_mg_l=inspired_humidity - inlet_humidity,
        ))
    canonical_tuple = tuple(canonical)
    inlet_invalid = any(failure.endswith("raw_inlet_environment") for failure in raw_failures)
    if inlet_invalid:
        initial_gain = canonical_tuple[0].humidity_gain_mg_l
        retention = (
            canonical_tuple[-1].humidity_gain_mg_l / initial_gain * 100
            if initial_gain > 0 else 0.0
        )
        run = EnvironmentRunResult(
            environment_id=context.environment_id, duration_seconds=14400,
            retained_performance_percent=retention, sample_results=(),
            passed=False, failures=tuple(dict.fromkeys(raw_failures)),
        )
    else:
        run = evaluate_environment_run(canonical_tuple, protocol, context.environment_id)
    decision_failures = (*raw_failures, *audit_failures)
    if decision_failures:
        combined = tuple(dict.fromkeys((*run.failures, *decision_failures)))
        run = EnvironmentRunResult(
            environment_id=run.environment_id,
            duration_seconds=run.duration_seconds,
            retained_performance_percent=run.retained_performance_percent,
            sample_results=run.sample_results,
            passed=False,
            failures=combined,
        )
    canonical_payload = json.dumps(
        [asdict(item) for item in canonical_tuple], sort_keys=True,
        separators=(",", ":"), ensure_ascii=False,
    ).encode("utf-8")
    return _LongReplay(
        run=run, canonical=canonical_tuple,
        canonical_digest=hashlib.sha256(canonical_payload).hexdigest(),
        custody=CustodySummary(
            run_id=context.run_id,
            dead_space_upper_bound_ml=dead_space_upper,
            dead_space_evidence_sha256=context.dead_space_evidence_sha256.lower(),
            initial_mass_g=initial_mass, final_mass_g=final_mass,
            mass_timepoint_count=mass_count,
            mass_evidence_sha256=context.mass_evidence_sha256.lower(),
        ),
    )


REPEAT_AUTH_SCHEMA = "HME_REPEAT_AUTH_V1"
REPEAT_AUTH_EXPECTED = {
    "schema", "original_attempt_id", "repeat_attempt_id", "unit_id",
    "replicate", "environment_id", "variant_id", "kind",
    "study_manifest_sha256", "cause", "original_run_id",
    "original_timestamp_utc", "authorized_timestamp_utc",
}


def _parse_timestamp(value, field):
    if type(value) is not str or not value:
        raise ValueError(f"repeat authorization {field} must be a timestamp")
    try:
        parsed = datetime.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise ValueError(f"repeat authorization {field} is not ISO-8601") from error
    # Require an explicit offset so ordering never mixes naive/aware datetimes
    # (a naive value would otherwise raise TypeError and escape the fail-closed gate).
    if parsed.tzinfo is None:
        raise ValueError(f"repeat authorization {field} must be timezone-aware UTC")
    return parsed.astimezone(datetime.timezone.utc)


def _authorized_repeat(first, second):
    """Require structured authorization bound to the original attempt and identity."""
    first_ctx, second_ctx = first.context, second.context
    for field in ("unit_id", "replicate", "environment_id", "variant_id", "kind"):
        if getattr(first_ctx, field) != getattr(second_ctx, field):
            raise ValueError(f"repeat authorization {field} differs between attempts")
    if first_ctx.study_manifest_sha256.lower() != second_ctx.study_manifest_sha256.lower():
        raise ValueError("repeat authorization study manifest differs between attempts")
    if not second_ctx.repeat_reason:
        raise ValueError("repeat authorization requires predeclared repeat_reason")
    manifest = Path(second_ctx.study_manifest_path).read_text(encoding="utf-8")
    if second_ctx.repeat_reason not in manifest:
        raise ValueError("repeat authorization cause not predeclared in study manifest")
    if second_ctx.repeat_authorization_evidence_path is None:
        raise ValueError("repeat authorization evidence required")
    _verify_file(
        second_ctx.repeat_authorization_evidence_path,
        second_ctx.repeat_authorization_evidence_sha256,
        "repeat authorization",
    )
    payload = json.loads(
        Path(second_ctx.repeat_authorization_evidence_path).read_text(encoding="utf-8")
    )
    if type(payload) is not dict or set(payload) != REPEAT_AUTH_EXPECTED:
        raise ValueError("repeat authorization exact schema invalid")
    if payload["schema"] != REPEAT_AUTH_SCHEMA:
        raise ValueError("repeat authorization schema/version mismatch")
    if (
        payload["original_attempt_id"] != first_ctx.attempt_id
        or payload["repeat_attempt_id"] != second_ctx.attempt_id
    ):
        raise ValueError("repeat authorization attempt identity mismatch")
    if payload["original_run_id"] != first_ctx.run_id:
        raise ValueError("repeat authorization original run mismatch")
    for field in ("unit_id", "replicate", "environment_id", "variant_id", "kind"):
        if payload[field] != getattr(second_ctx, field):
            raise ValueError(f"repeat authorization {field} binding mismatch")
    if (
        not _is_hash(payload["study_manifest_sha256"])
        or payload["study_manifest_sha256"].lower() != second_ctx.study_manifest_sha256.lower()
    ):
        raise ValueError("repeat authorization study manifest hash mismatch")
    if payload["cause"] != second_ctx.repeat_reason:
        raise ValueError("repeat authorization cause does not match repeat_reason")
    original_time = _parse_timestamp(payload["original_timestamp_utc"], "original_timestamp_utc")
    authorized_time = _parse_timestamp(payload["authorized_timestamp_utc"], "authorized_timestamp_utc")
    if authorized_time < original_time:
        raise ValueError("repeat authorization timestamp precedes original attempt")


def _attempt_record(item, result=None, error=None):
    context_payload = json.dumps(
        _context_dict(item.context), sort_keys=True, separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    if error is not None:
        valid = False
        outcome = "STRUCTURALLY_INVALID"
        failures = (str(error),)
    else:
        valid = True
        decision_result = result.run if isinstance(result, _LongReplay) else result
        outcome = "PASSED" if decision_result.passed else "FAILED"
        failures = tuple(decision_result.failures)
    return AttemptRecord(
        attempt_id=item.context.attempt_id,
        input=item,
        context_digest=hashlib.sha256(context_payload).hexdigest(),
        structurally_valid=valid,
        outcome=outcome,
        failures=failures,
    )


def _resolve_attempts(inputs, evaluator, protocol):
    if type(inputs) is not tuple or not inputs:
        raise ValueError("non-empty tuple of FinalistRunInput required")
    groups = {}
    for item in inputs:
        if type(item) is not FinalistRunInput:
            raise ValueError("FinalistRunInput required")
        key = (item.context.unit_id, item.context.replicate, item.context.environment_id)
        groups.setdefault(key, []).append(item)
    resolved = []
    for key, attempts in groups.items():
        attempts.sort(key=lambda item: item.context.attempt_id)
        if len(attempts) > 2 or attempts[0].context.attempt_id != 1:
            raise ValueError("logical run requires attempt 1 and at most attempt 2")
        records = []
        try:
            first_result = evaluator(attempts[0], protocol)
        except (ValueError, OSError, csv.Error) as first_error:  # noqa: F821
            records.append(_attempt_record(attempts[0], error=first_error))
        else:
            records.append(_attempt_record(attempts[0], result=first_result))

        second_result = None
        if len(attempts) == 2:
            if attempts[1].context.attempt_id != 2:
                raise ValueError("logical run attempt 2 identity invalid")
            try:
                _verify_context(attempts[1].context, attempts[1].context.kind)
                _authorized_repeat(attempts[0], attempts[1])
                second_result = evaluator(attempts[1], protocol)
            except (ValueError, OSError, csv.Error) as second_error:
                records.append(_attempt_record(attempts[1], error=second_error))
                raise ValueError(
                    f"authorized repeat is structurally invalid: {key}: {second_error}"
                ) from second_error
            records.append(_attempt_record(attempts[1], result=second_result))

        if records[0].structurally_valid:
            if len(attempts) != 1:
                raise ValueError("cherry-pick forbidden: attempt 1 was structurally valid")
            selected_input, selected_result = attempts[0], first_result
        else:
            if len(attempts) != 2:
                first_error = records[0].failures[0]
                raise ValueError(
                    f"structurally invalid attempt without authorized repeat: {key}: {first_error}"
                )
            selected_input, selected_result = attempts[1], second_result
        decision = AttemptDecision(
            unit_id=key[0], replicate=key[1], environment_id=key[2],
            selected_attempt_id=selected_input.context.attempt_id,
            attempts=tuple(records),
        )
        resolved.append(_AttemptResolution(selected_input, selected_result, decision))
    return tuple(resolved)


def _validate_independent_inputs(resolved, *, long_run):
    contexts = [item.context for item, _ in resolved]
    run_ids = [context.run_id for context in contexts]
    aggregate_paths = [str(Path(context.raw_path).resolve()) for context in contexts]
    aggregate_hashes = [context.raw_sha256.lower() for context in contexts]
    if len(set(run_ids)) != len(run_ids):
        raise ValueError("independent runs require unique run_id values")
    if len(set(aggregate_paths)) != len(aggregate_paths) or len(set(aggregate_hashes)) != len(aggregate_hashes):
        raise ValueError("independent runs require unique aggregate raw paths and SHA-256 values")
    if long_run:
        for path_field, hash_field, label in (
            ("flow_dp_raw_path", "flow_dp_raw_sha256", "FLOW/DP"),
            ("co2_raw_path", "co2_raw_sha256", "CO2"),
            ("trh_raw_path", "trh_raw_sha256", "TRH"),
            ("droplet_particle_evidence_path", "droplet_particle_evidence_sha256", "droplets/particles"),
            ("dead_space_evidence_path", "dead_space_evidence_sha256", "dead-space evidence"),
            ("mass_evidence_path", "mass_evidence_sha256", "mass evidence"),
        ):
            paths = [str(Path(getattr(context, path_field)).resolve()) for context in contexts]
            hashes = [getattr(context, hash_field).lower() for context in contexts]
            if len(set(paths)) != len(paths) or len(set(hashes)) != len(hashes):
                raise ValueError(f"independent long runs require unique {label} paths and SHA-256 values")


def _identity_records(inputs):
    return [{
        "run_id": item.context.run_id,
        "unit_id": item.context.unit_id,
        "replicate": item.context.replicate,
        "aggregate_raw_path": str(Path(item.context.raw_path).resolve()),
        "aggregate_raw_sha256": item.context.raw_sha256.lower(),
    } for item in inputs]


def _attempt_record_payload(record):
    context = _context_dict(record.input.context)
    evidence_hashes = {
        key: value.lower() if isinstance(value, str) else value
        for key, value in context.items()
        if key.endswith("_sha256")
    }
    return {
        "attempt_id": record.attempt_id,
        "context": context,
        "context_digest": record.context_digest,
        "input_identity": _identity_records((record.input,))[0],
        "evidence_hashes": evidence_hashes,
        "structurally_valid": record.structurally_valid,
        "outcome": record.outcome,
        "failures": list(record.failures),
        "repeat_reason": record.input.context.repeat_reason,
        "repeat_authorization": {
            "path": (
                str(record.input.context.repeat_authorization_evidence_path.resolve())
                if record.input.context.repeat_authorization_evidence_path is not None
                else None
            ),
            "sha256": record.input.context.repeat_authorization_evidence_sha256.lower(),
        },
    }


def _attempt_history_payload(history):
    return [{
        "unit_id": decision.unit_id,
        "replicate": decision.replicate,
        "environment_id": decision.environment_id,
        "selected_attempt_id": decision.selected_attempt_id,
        "attempts": [
            _attempt_record_payload(record) for record in decision.attempts
        ],
    } for decision in history]


def _inputs_from_attempt_history_payload(payload):
    if type(payload) is not list or not payload:
        raise ValueError("attempt_history is mandatory")
    inputs = []
    for decision in payload:
        if type(decision) is not dict or type(decision.get("attempts")) is not list:
            raise ValueError("attempt_history decision invalid")
        for record in decision["attempts"]:
            if type(record) is not dict or type(record.get("context")) is not dict:
                raise ValueError("attempt_history record invalid")
            inputs.append(FinalistRunInput(_context_from_dict(record["context"])))
    return tuple(inputs)


def _verify_eligibility(eligibility, protocol, variant_id):
    if type(eligibility) is not ScreeningEligibilityInput:
        raise ValueError("ScreeningEligibilityInput is mandatory")
    bundles = (
        (30, eligibility.stage30_artifact_path, eligibility.stage30_artifact_sha256,
         eligibility.stage30_schedule_path, eligibility.stage30_schedule_sha256),
        (60, eligibility.stage60_artifact_path, eligibility.stage60_artifact_sha256,
         eligibility.stage60_schedule_path, eligibility.stage60_schedule_sha256),
    )
    stage_units = []
    for stage, artifact, artifact_hash, schedule, schedule_hash in bundles:
        _verify_file(artifact, artifact_hash, f"stage{stage} finalized artifact")
        _verify_file(schedule, schedule_hash, f"stage{stage} schedule")
        verified = verify_finalized_session_artifact(artifact, schedule, protocol)
        if verified.stage != stage or not verified.session_valid:
            raise ValueError(f"stage{stage} eligibility session invalid")
        rows = [row for row in verified.records if row["variant_id"] == variant_id]
        identities = {(row["unit_id"], int(row["replicate"])) for row in rows}
        if len(rows) != 3 or len(identities) != 3 or {replicate for _, replicate in identities} != {1, 2, 3}:
            raise ValueError(f"stage{stage} requires exactly three distinct eligible units")
        if any(row["passed"] != "true" or row["session_valid"] != "true" for row in rows):
            raise ValueError(f"stage{stage} eligibility contains failed unit")
        stage_units.append(identities)
    if stage_units[0] != stage_units[1]:
        raise ValueError("stage30/stage60 eligible units do not match")
    return stage_units[0]


def select_worst_environment(spot_inputs, protocol, eligibility):
    """Replay exactly 3 units x 3 environments and freeze conservative worst case."""
    if type(spot_inputs) is not tuple or not spot_inputs:
        raise ValueError("non-empty tuple of spot inputs required")
    preliminary_variants = {item.context.variant_id for item in spot_inputs if type(item) is FinalistRunInput}
    if len(preliminary_variants) != 1:
        raise ValueError("one variant required")
    eligible_units = _verify_eligibility(eligibility, protocol, next(iter(preliminary_variants)))
    resolutions = _resolve_attempts(spot_inputs, _evaluate_spot, protocol)
    resolved = tuple(
        (resolution.selected_input, resolution.result)
        for resolution in resolutions
    )
    _validate_independent_inputs(resolved, long_run=False)
    if len(resolved) != 9:
        raise ValueError("exactly 3 replicates x 3 environments required")
    contexts = [item.context for item, _ in resolved]
    variants = {context.variant_id for context in contexts}
    units = {context.unit_id for context in contexts}
    replicates = {context.replicate for context in contexts}
    if len(variants) != 1 or len(units) != 3 or replicates != {1, 2, 3}:
        raise ValueError("exactly three distinct unit IDs and replicates required")
    if {(context.unit_id, context.replicate) for context in contexts} != eligible_units:
        raise ValueError("spot unit IDs must exactly match stage30/stage60 eligibility")
    # Do not depend on lexical unit order: each replicate maps to one unit.
    identity = {(c.replicate, c.unit_id) for c in contexts}
    if len(identity) != 3 or any(sum(c.replicate == r and c.environment_id == e for c in contexts) != 1 for r in replicates for e in TIE_ORDER):
        raise ValueError("exactly three distinct units require one spot run per replicate and environment")
    evaluations = tuple(SpotEvaluation(
        run_id=item.context.run_id, unit_id=item.context.unit_id,
        replicate=item.context.replicate, environment_id=item.context.environment_id,
        input_digest=hashlib.sha256(json.dumps(
            _context_dict(item.context), sort_keys=True, separators=(",", ":")
        ).encode("utf-8")).hexdigest(),
        min_humidity_gain_mg_l=result.min_humidity_gain_mg_l,
        passed=result.passed, failures=result.failures,
    ) for item, result in resolved)
    minima = tuple((environment, min(
        result.min_humidity_gain_mg_l for item, result in resolved
        if item.context.environment_id == environment
    )) for environment in TIE_ORDER)
    all_pass = all(evaluation.passed for evaluation in evaluations)
    worst = min(TIE_ORDER, key=lambda environment: (dict(minima)[environment], TIE_ORDER.index(environment))) if all_pass else None
    return FinalistSelection(
        variant_id=next(iter(variants)),
        status="APTA PARA ENSAYO LARGO" if all_pass else "DESCARTADA",
        environment_id=worst, environment_minima=minima,
        evaluations=evaluations,
        inputs=tuple(item for item, _ in resolved),
        attempt_history=tuple(resolution.decision for resolution in resolutions),
        eligibility=eligibility,
    )


def _context_dict(context):
    data = asdict(context)
    for key, value in tuple(data.items()):
        if isinstance(value, Path):
            data[key] = str(value.resolve())
    return data


def _context_from_dict(data):
    values = dict(data)
    for field in (
        "raw_path", "calibration_evidence_path", "leak_evidence_path",
        "controls_evidence_path", "study_manifest_path",
        "repeat_authorization_evidence_path",
        "flow_dp_raw_path", "co2_raw_path", "trh_raw_path",
        "droplet_particle_evidence_path",
        "dead_space_evidence_path", "dead_space_calibration_evidence_path",
        "mass_evidence_path",
    ):
        if values.get(field) is not None:
            values[field] = Path(values[field])
    return FinalistRunContext(**values)


def _eligibility_dict(eligibility):
    return {key: str(value.resolve()) if isinstance(value, Path) else value
            for key, value in asdict(eligibility).items()}


def _eligibility_from_dict(data):
    values = dict(data)
    for field in (
        "stage30_artifact_path", "stage30_schedule_path",
        "stage60_artifact_path", "stage60_schedule_path",
    ):
        values[field] = Path(values[field])
    return ScreeningEligibilityInput(**values)


def _selection_payload(selection):
    return {
        "schema_version": SELECTION_SCHEMA,
        "variant_id": selection.variant_id, "status": selection.status,
        "environment_id": selection.environment_id,
        "environment_minima": [list(item) for item in selection.environment_minima],
        "evaluations": [{**asdict(item), "failures": list(item.failures)} for item in selection.evaluations],
        "inputs": [_context_dict(item.context) for item in selection.inputs],
        "input_identities": _identity_records(selection.inputs),
        "attempt_history": _attempt_history_payload(selection.attempt_history),
        "eligibility": _eligibility_dict(selection.eligibility),
    }


def _atomic_json(path, payload):
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    name = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=destination.parent, prefix=f".{destination.name}.", suffix=".tmp", delete=False) as handle:
            name = handle.name
            json.dump(payload, handle, ensure_ascii=False, sort_keys=True, indent=2)
            handle.write("\n")
        os.replace(name, destination)
    except BaseException:
        if name:
            Path(name).unlink(missing_ok=True)
        raise


def write_selection_artifact(path, selection):
    if type(selection) is not FinalistSelection:
        raise ValueError("FinalistSelection required")
    _atomic_json(path, _selection_payload(selection))


def verify_selection_artifact(path, protocol):
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    if payload.get("schema_version") != SELECTION_SCHEMA:
        raise ValueError("selection schema invalid")
    inputs = _inputs_from_attempt_history_payload(payload.get("attempt_history"))
    replayed = select_worst_environment(
        inputs, protocol, _eligibility_from_dict(payload.get("eligibility", {}))
    )
    if _selection_payload(replayed) != payload:
        raise ValueError("selection artifact semantic mismatch after replay")
    return replayed


def finalize_variant(selection_artifact, long_inputs, protocol):
    selection_path = Path(selection_artifact).resolve()
    selection = verify_selection_artifact(selection_path, protocol)
    if selection.status != "APTA PARA ENSAYO LARGO" or selection.environment_id is None:
        raise ValueError("discarded characterization cannot enter long test")
    selection_sha256 = _sha256(selection_path)
    selection_canonical = json.dumps(
        _selection_payload(selection), sort_keys=True, separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    selection_canonical_digest = hashlib.sha256(selection_canonical).hexdigest()
    selection_minimal = {
        "schema_version": SELECTION_SCHEMA,
        "variant_id": selection.variant_id,
        "status": selection.status,
        "environment_id": selection.environment_id,
        "eligibility": _eligibility_dict(selection.eligibility),
    }
    resolutions = _resolve_attempts(long_inputs, _evaluate_long, protocol)
    resolved = tuple(
        (resolution.selected_input, resolution.result)
        for resolution in resolutions
    )
    _validate_independent_inputs(resolved, long_run=True)
    if len(resolved) != 3:
        raise ValueError("exactly three four-hour runs required")
    contexts = [item.context for item, _ in resolved]
    selected_units = {(item.context.unit_id, item.context.replicate) for item in selection.inputs}
    actual_units = {(context.unit_id, context.replicate) for context in contexts}
    if actual_units != selected_units or len(actual_units) != 3:
        raise ValueError("long runs require three corresponding selected units")
    if any(context.variant_id != selection.variant_id or context.environment_id != selection.environment_id for context in contexts):
        raise ValueError("long run variant/environment mismatch")
    runs = tuple(replay.run for _, replay in resolved)
    checkpoints = []
    for item, replay in resolved:
        measurements = replay.canonical
        for minute in range(0, 241, 30):
            index = 0 if minute == 0 else minute - 1
            measurement = measurements[index]
            checkpoints.append(CheckpointSummary(
                run_id=item.context.run_id, timepoint_min=minute,
                window_start_s=measurement.window_start_s,
                window_end_s=measurement.window_end_s,
                humidity_gain_mg_l=measurement.humidity_gain_mg_l,
                inlet_temp_c=measurement.inlet_temp_c,
                inspired_temp_c=measurement.inspired_temp_c,
                pressure_drop_pa=measurement.pressure_drop_pa,
                inspired_co2_percent=measurement.inspired_co2_percent,
            ))
    passed = all(run.passed and run.retained_performance_percent >= protocol.limits.min_retained_performance_percent for run in runs)
    return FinalVariantResult(
        variant_id=selection.variant_id, environment_id=selection.environment_id,
        status="APROBADA PARA INTEGRACIÓN" if passed else "DESCARTADA",
        selection_artifact=selection_path, selection_sha256=selection_sha256,
        selection_canonical_digest=selection_canonical_digest,
        selection_minimal=selection_minimal, runs=runs,
        inputs=tuple(item for item, _ in resolved),
        attempt_history=tuple(resolution.decision for resolution in resolutions),
        checkpoints=tuple(checkpoints),
        canonical_raw_digests=tuple(
            (item.context.run_id, replay.canonical_digest) for item, replay in resolved
        ),
        custody_summaries=tuple(replay.custody for _, replay in resolved),
    )


def _final_payload(result):
    return {
        "schema_version": FINAL_SCHEMA, "variant_id": result.variant_id,
        "environment_id": result.environment_id, "status": result.status,
        "selection": {
            "path": str(result.selection_artifact.resolve()),
            "sha256": result.selection_sha256,
            "canonical_digest": result.selection_canonical_digest,
            "minimal": result.selection_minimal,
        },
        "eligibility": result.selection_minimal["eligibility"],
        "runs": [asdict(run) for run in result.runs],
        "inputs": [_context_dict(item.context) for item in result.inputs],
        "input_identities": _identity_records(result.inputs),
        "attempt_history": _attempt_history_payload(result.attempt_history),
        "checkpoints": [asdict(item) for item in result.checkpoints],
        "canonical_raw_digests": [list(item) for item in result.canonical_raw_digests],
        "custody_summaries": [asdict(item) for item in result.custody_summaries],
    }


def write_final_artifact(path, result):
    if type(result) is not FinalVariantResult:
        raise ValueError("FinalVariantResult required")
    _atomic_json(path, _final_payload(result))


def verify_final_artifact(path, protocol):
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    if payload.get("schema_version") != FINAL_SCHEMA:
        raise ValueError("final schema invalid")
    selection = payload.get("selection")
    if type(selection) is not dict or set(selection) != {"path", "sha256", "canonical_digest", "minimal"}:
        raise ValueError("final artifact selection custody missing or malformed")
    _verify_file(selection["path"], selection["sha256"], "selection")
    inputs = _inputs_from_attempt_history_payload(payload.get("attempt_history"))
    replayed = finalize_variant(selection["path"], inputs, protocol)
    if json.loads(json.dumps(_final_payload(replayed), ensure_ascii=False)) != payload:
        raise ValueError("final artifact semantic mismatch after replay")
    return replayed


def write_final_report(path, final_artifact, protocol):
    """Emit a human custody report rebuilt only from the verified final artifact."""
    result = verify_final_artifact(final_artifact, protocol)
    artifact_path = Path(final_artifact).resolve()
    payload = json.loads(artifact_path.read_text(encoding="utf-8"))
    eligibility = result.selection_minimal["eligibility"]
    contexts = [item.context for item in result.inputs]
    custody = {item.run_id: item for item in result.custody_summaries}
    raw_digests = dict(result.canonical_raw_digests)

    lines = [
        "# Informe verificado de finalista HME",
        "",
        "> Reconstruido íntegramente desde el artefacto final verificado por replay.",
        "> Banco preclínico. **NO USAR EN HUMANOS.**",
        "",
        "## Identidad y estado",
        f"- Variante: `{result.variant_id}`",
        f"- Ambiente peor congelado: `{result.environment_id}`",
        f"- Estado: **{result.status}**",
        f"- Réplicas físicas independientes: {len(result.inputs)}",
        "",
        "## Custodia de artefactos (SHA-256)",
        f"- Artefacto final: `{_sha256(artifact_path)}`",
        f"- Selección (bytes): `{result.selection_sha256}`",
        f"- Selección (digest canónico): `{result.selection_canonical_digest}`",
        f"- Ruta de selección congelada: `{payload['selection']['path']}`",
        f"- Elegibilidad stage30 artefacto: `{eligibility['stage30_artifact_sha256']}`",
        f"- Elegibilidad stage30 agenda: `{eligibility['stage30_schedule_sha256']}`",
        f"- Elegibilidad stage60 artefacto: `{eligibility['stage60_artifact_sha256']}`",
        f"- Elegibilidad stage60 agenda: `{eligibility['stage60_schedule_sha256']}`",
        "",
        "## Unidades físicas y desempeño",
        "| Réplica | unit_id | run_id | Retención % | Corrida válida |",
        "| --- | --- | --- | --- | --- |",
    ]
    for run, context in zip(result.runs, contexts):
        lines.append(
            f"| {context.replicate} | `{context.unit_id}` | `{context.run_id}` | "
            f"{run.retained_performance_percent:.2f} | {'sí' if run.passed else 'no'} |"
        )

    lines += ["", "## Procedencia cruda por corrida (rutas y SHA-256)"]
    for context in contexts:
        lines += [
            f"### `{context.run_id}` (`{context.unit_id}`, réplica {context.replicate})",
            f"- Agregado: `{Path(context.raw_path).resolve()}` — `{context.raw_sha256.lower()}`",
            f"- Digest canónico crudo: `{raw_digests.get(context.run_id, '')}`",
            f"- FLOW/DP: `{Path(context.flow_dp_raw_path).resolve()}` — `{context.flow_dp_raw_sha256.lower()}`",
            f"- CO2: `{Path(context.co2_raw_path).resolve()}` — `{context.co2_raw_sha256.lower()}`",
            f"- TRH: `{Path(context.trh_raw_path).resolve()}` — `{context.trh_raw_sha256.lower()}`",
            f"- Gotas/Partículas: `{Path(context.droplet_particle_evidence_path).resolve()}` — `{context.droplet_particle_evidence_sha256.lower()}`",
            f"- Calibración: `{context.calibration_evidence_sha256.lower()}` · Fuga: `{context.leak_evidence_sha256.lower()}` · Controles: `{context.controls_evidence_sha256.lower()}`",
        ]

    lines += ["", "## Historial de intentos"]
    for decision in result.attempt_history:
        lines.append(
            f"- `{decision.unit_id}` / réplica {decision.replicate} / "
            f"{decision.environment_id}: intento seleccionado {decision.selected_attempt_id}"
        )
        for record in decision.attempts:
            lines.append(
                f"  - Intento {record.attempt_id}: {record.outcome} · "
                f"válido={'sí' if record.structurally_valid else 'no'} · "
                f"digest `{record.context_digest}`"
                + (f" · fallas: {', '.join(record.failures)}" if record.failures else "")
            )

    lines += [
        "",
        f"## Checkpoints metrológicos ({len(result.checkpoints)} = 9 por réplica × 3)",
        "| run_id | min | ventana s | Humedad mg/L | Temperatura inlet→insp °C | Presión Pa | CO2 % |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for checkpoint in result.checkpoints:
        lines.append(
            f"| `{checkpoint.run_id}` | {checkpoint.timepoint_min} | "
            f"[{checkpoint.window_start_s:g}, {checkpoint.window_end_s:g}] | "
            f"{checkpoint.humidity_gain_mg_l:.3f} | "
            f"{checkpoint.inlet_temp_c:.2f}→{checkpoint.inspired_temp_c:.2f} | "
            f"{checkpoint.pressure_drop_pa:.2f} | {checkpoint.inspired_co2_percent:.3f} |"
        )

    lines += [
        "",
        "## Custodia metrológica de espacio muerto y masa",
        "| run_id | Espacio muerto sup. mL | Evidencia espacio muerto | Masa inicial g | Masa final g | Puntos masa | Evidencia masa |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for context in contexts:
        summary = custody[context.run_id]
        lines.append(
            f"| `{summary.run_id}` | {summary.dead_space_upper_bound_ml:.3f} | "
            f"`{summary.dead_space_evidence_sha256}` | {summary.initial_mass_g:.3f} | "
            f"{summary.final_mass_g:.3f} | {summary.mass_timepoint_count} | "
            f"`{summary.mass_evidence_sha256}` |"
        )

    droplet_failures = sorted({
        failure for run in result.runs for failure in run.failures if "droplet" in failure
    })
    particle_failures = sorted({
        failure for run in result.runs for failure in run.failures if "particle" in failure
    })
    lines += [
        "",
        "## Seguridad (gotas y partículas)",
        "- Gotas detectadas: " + ("ninguna corrida las reporta" if not droplet_failures else ", ".join(droplet_failures)),
        "- Partículas por encima del control: "
        + ("ninguna corrida las reporta" if not particle_failures else ", ".join(particle_failures)),
        "",
        "## Advertencia",
        "Las pruebas verdes demuestran coherencia de software/CAD, no eficacia clínica ni",
        "seguridad en personas. Banco preclínico. **NO USAR EN HUMANOS.**",
        "",
    ]
    Path(path).write_text("\n".join(lines), encoding="utf-8")


def validate_placeholder_report(path):
    """Validate current no-data report without constructing a physical result."""
    text = Path(path).read_text(encoding="utf-8")
    required = (
        "PENDIENTE DE ENSAYO FÍSICO", "0 finalistas",
        "Plan 03 BLOQUEADO", "NO EXISTE",
    )
    if any(item not in text for item in required):
        raise ValueError("placeholder report is not the approved no-data state")
    current = text.split("## Resultados actuales", 1)[-1].split("## Criterios", 1)[0]
    if "APROBADA PARA INTEGRACIÓN" in current or "| APROBADA" in current:
        raise ValueError("placeholder report implies an unsupported approval")
    return True
