"""Replay-only gate for cartridge finalist selection and four-hour approval."""

import hashlib
import csv
import json
import os
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Optional, Tuple

from hme_bench.acquisition import read_campaign_measurements
from hme_bench.campaign import evaluate_environment_run
from hme_bench.models import EnvironmentRunResult, Protocol
from hme_bench.screening import (
    ScreeningRunContext, evaluate_characterization_csv,
    verify_finalized_session_artifact,
)

SELECTION_SCHEMA = "HME_FINALIST_SELECTION_V1"
FINAL_SCHEMA = "HME_FINALIST_RESULT_V1"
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
class FinalistSelection:
    variant_id: str
    status: str
    environment_id: Optional[str]
    environment_minima: Tuple[Tuple[str, float], ...]
    evaluations: Tuple[SpotEvaluation, ...]
    inputs: Tuple[FinalistRunInput, ...]
    eligibility: ScreeningEligibilityInput


@dataclass(frozen=True)
class CheckpointSummary:
    run_id: str
    timepoint_min: int
    window_start_s: float
    window_end_s: float
    humidity_gain_mg_l: float
    pressure_drop_pa: float
    inspired_co2_percent: float


@dataclass(frozen=True)
class FinalVariantResult:
    variant_id: str
    environment_id: str
    status: str
    selection_artifact: Path
    runs: Tuple[EnvironmentRunResult, ...]
    inputs: Tuple[FinalistRunInput, ...]
    checkpoints: Tuple[CheckpointSummary, ...]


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
    controls_text = Path(context.controls_evidence_path).read_text(encoding="utf-8").lower()
    if "droplet" not in controls_text or "particle" not in controls_text:
        raise ValueError("controls evidence must explicitly cover droplets and particles")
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
    return evaluate_environment_run(measurements, protocol, context.environment_id)


def _authorized_repeat(second):
    context = second.context
    if not context.repeat_reason:
        raise ValueError("attempt 2 requires predeclared repeat_reason")
    manifest = Path(context.study_manifest_path).read_text(encoding="utf-8")
    if context.repeat_reason not in manifest:
        raise ValueError("repeat_reason was not predeclared in study manifest")
    if context.repeat_authorization_evidence_path is None:
        raise ValueError("attempt 2 requires authorization evidence")
    _verify_file(
        context.repeat_authorization_evidence_path,
        context.repeat_authorization_evidence_sha256,
        "repeat authorization",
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
        try:
            first_result = evaluator(attempts[0], protocol)
        except (ValueError, OSError, csv.Error) as first_error:  # noqa: F821
            if len(attempts) != 2 or attempts[1].context.attempt_id != 2:
                raise ValueError(f"structurally invalid attempt without authorized repeat: {key}: {first_error}") from first_error
            _verify_context(attempts[1].context, attempts[1].context.kind)
            _authorized_repeat(attempts[1])
            resolved.append((attempts[1], evaluator(attempts[1], protocol)))
        else:
            if len(attempts) != 1:
                raise ValueError("cherry-pick forbidden: attempt 1 was structurally valid")
            resolved.append((attempts[0], first_result))
    return tuple(resolved)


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
    resolved = _resolve_attempts(spot_inputs, _evaluate_spot, protocol)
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
    inputs = tuple(FinalistRunInput(_context_from_dict(item)) for item in payload.get("inputs", ()))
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
    resolved = _resolve_attempts(long_inputs, _evaluate_long, protocol)
    if len(resolved) != 3:
        raise ValueError("exactly three four-hour runs required")
    contexts = [item.context for item, _ in resolved]
    selected_units = {(item.context.unit_id, item.context.replicate) for item in selection.inputs}
    actual_units = {(context.unit_id, context.replicate) for context in contexts}
    if actual_units != selected_units or len(actual_units) != 3:
        raise ValueError("long runs require three corresponding selected units")
    if any(context.variant_id != selection.variant_id or context.environment_id != selection.environment_id for context in contexts):
        raise ValueError("long run variant/environment mismatch")
    runs = tuple(result for _, result in resolved)
    checkpoints = []
    for item, _ in resolved:
        measurements = read_campaign_measurements(item.context.raw_path)
        for minute in range(0, 241, 30):
            index = 0 if minute == 0 else minute - 1
            measurement = measurements[index]
            checkpoints.append(CheckpointSummary(
                run_id=item.context.run_id, timepoint_min=minute,
                window_start_s=measurement.window_start_s,
                window_end_s=measurement.window_end_s,
                humidity_gain_mg_l=measurement.humidity_gain_mg_l,
                pressure_drop_pa=measurement.pressure_drop_pa,
                inspired_co2_percent=measurement.inspired_co2_percent,
            ))
    passed = all(run.passed and run.retained_performance_percent >= protocol.limits.min_retained_performance_percent for run in runs)
    return FinalVariantResult(
        variant_id=selection.variant_id, environment_id=selection.environment_id,
        status="APROBADA PARA INTEGRACIÓN" if passed else "DESCARTADA",
        selection_artifact=selection_path, runs=runs,
        inputs=tuple(item for item, _ in resolved),
        checkpoints=tuple(checkpoints),
    )


def _final_payload(result):
    selection_payload = json.loads(result.selection_artifact.read_text(encoding="utf-8"))
    return {
        "schema_version": FINAL_SCHEMA, "variant_id": result.variant_id,
        "environment_id": result.environment_id, "status": result.status,
        "selection_artifact": str(result.selection_artifact.resolve()),
        "eligibility": selection_payload["eligibility"],
        "runs": [asdict(run) for run in result.runs],
        "inputs": [_context_dict(item.context) for item in result.inputs],
        "checkpoints": [asdict(item) for item in result.checkpoints],
    }


def write_final_artifact(path, result):
    if type(result) is not FinalVariantResult:
        raise ValueError("FinalVariantResult required")
    _atomic_json(path, _final_payload(result))


def verify_final_artifact(path, protocol):
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    if payload.get("schema_version") != FINAL_SCHEMA:
        raise ValueError("final schema invalid")
    inputs = tuple(FinalistRunInput(_context_from_dict(item)) for item in payload.get("inputs", ()))
    replayed = finalize_variant(payload["selection_artifact"], inputs, protocol)
    if json.loads(json.dumps(_final_payload(replayed), ensure_ascii=False)) != payload:
        raise ValueError("final artifact semantic mismatch after replay")
    return replayed


def write_final_report(path, final_artifact, protocol):
    result = verify_final_artifact(final_artifact, protocol)
    lines = [
        "# Informe verificado de finalista HME", "",
        f"- Variante: `{result.variant_id}`",
        f"- Ambiente peor congelado: `{result.environment_id}`",
        f"- Estado: **{result.status}**", "",
        "Decisión reconstruida desde artefacto, archivos crudos y evidencias SHA-256.",
        "Solo banco. No usar en humanos.", "",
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
