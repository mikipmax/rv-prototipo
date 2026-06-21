import csv
import hashlib
import subprocess
import sys
from pathlib import Path

import pytest

from experiments import generate_screening_schedule as scheduler
from hme_bench.acquisition import CAMPAIGN_HEADERS
from hme_bench.protocol import load_protocol
from hme_bench.screening import (
    FINALIZED_HEADERS,
    ScreeningRunContext,
    ScreeningRunInput,
    evaluate_characterization_csv,
    finalize_screening_session,
    read_screening_schedule,
    verify_finalized_session_artifact,
    write_finalized_session,
)

ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = load_protocol(ROOT / "configs/bench_protocol.json")
MATRIX = ROOT / "experiments/cartridge_matrix.csv"
GENERATOR = ROOT / "experiments/generate_screening_schedule.py"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_raw(path, flow, control_type=""):
    header = CAMPAIGN_HEADERS
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=header, lineterminator="\n")
        writer.writeheader()
        for start in range(0, 1200, 60):
            if control_type == "blank":
                inspired_temp, inspired_rh = 16, 25
            else:
                inspired_temp, inspired_rh = 22, 60
            row = {
                "timestamp_s": start + 60, "window_start_s": start,
                "window_end_s": start + 60, "flow_dp_source_sample_count": 1200,
                "co2_source_sample_count": 600, "flow_dp_max_source_gap_s": 0.05,
                "co2_max_source_gap_s": 0.1, "environment_id": "ac_16",
                "flow_lpm": flow, "inlet_temp_c": 16, "inlet_rh_percent": 25,
                "inspired_temp_c": inspired_temp, "inspired_rh_percent": inspired_rh,
                "pressure_drop_pa": 20, "inspired_co2_percent": 0.5,
                "dead_space_ml": 40, "droplets_detected": "false",
                "particles_above_control": "false",
            }
            writer.writerow(row)


def evidence(tmp_path):
    calibration = tmp_path / "calibration.txt"
    leak = tmp_path / "leak.txt"
    calibration.write_text("calibration certificate valid\n", encoding="utf-8")
    leak.write_text("leak check passed\n", encoding="utf-8")
    return calibration, leak


def stage30_schedule(tmp_path):
    rows = scheduler.build_schedule(
        30, 7, scheduler.load_stage30_units(MATRIX)
    )
    path = tmp_path / "stage30.csv"
    scheduler.write_schedule(path, rows)
    return path


def inputs_for_schedule(tmp_path, schedule_path):
    entries = read_screening_schedule(schedule_path)
    calibration, leak = evidence(tmp_path)
    inputs = []
    for entry in entries:
        raw = tmp_path / f"{entry.sequence_id}.csv"
        write_raw(raw, entry.flow_lpm, entry.control_type)
        context = ScreeningRunContext(
            run_id=f"RUN-{entry.sequence_id}", session_id="SESSION-1",
            unit_id=entry.unit_id, variant_id=entry.variant_id,
            replicate=int(entry.replicate) if entry.replicate else 0,
            schedule_sequence=entry.sequence_id,
            schedule_sha256=entry.schedule_sha256, raw_sha256=sha(raw),
            calibration_valid=True, leak_check_valid=True,
            calibration_evidence_path=calibration,
            calibration_evidence_sha256=sha(calibration),
            leak_evidence_path=leak, leak_evidence_sha256=sha(leak),
        )
        inputs.append(ScreeningRunInput(
            schedule_sequence=entry.sequence_id, raw_path=raw, context=context
        ))
    return tuple(inputs)


def finalized_stage30(tmp_path):
    schedule = stage30_schedule(tmp_path)
    inputs = inputs_for_schedule(tmp_path, schedule)
    finalized = finalize_screening_session(schedule, inputs, PROTOCOL)
    artifact = tmp_path / "stage30-finalized.csv"
    write_finalized_session(artifact, finalized)
    return schedule, inputs, artifact, finalized


def test_finalizer_replays_every_schedule_entry_and_zero_units_can_finalize(tmp_path):
    prior = scheduler.PriorScheduleInfo(seed=7, sha256="b" * 64, units={})
    schedule = tmp_path / "stage60-empty.csv"
    scheduler.write_schedule(schedule, scheduler.build_schedule(60, 8, [], prior))
    inputs = inputs_for_schedule(tmp_path, schedule)
    finalized = finalize_screening_session(schedule, inputs, PROTOCOL)
    assert finalized.session_valid
    assert finalized.stage == 60
    assert len(finalized.records) == 4
    assert [row for row in finalized.records if row["unit_id"]] == []


def test_finalizer_rejects_missing_duplicate_and_forged_result(tmp_path):
    schedule = stage30_schedule(tmp_path)
    inputs = inputs_for_schedule(tmp_path, schedule)
    with pytest.raises(ValueError, match="missing|exact"):
        finalize_screening_session(schedule, inputs[:-1], PROTOCOL)
    with pytest.raises(ValueError, match="duplicate"):
        finalize_screening_session(schedule, inputs + (inputs[0],), PROTOCOL)
    with pytest.raises(ValueError, match="ScreeningRunInput"):
        finalize_screening_session(schedule, (object(),), PROTOCOL)


def test_raw_and_evidence_hashes_are_reopened_and_verified(tmp_path):
    schedule = stage30_schedule(tmp_path)
    inputs = inputs_for_schedule(tmp_path, schedule)
    bad_raw = inputs[0].raw_path
    bad_raw.write_text(bad_raw.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="raw SHA-256"):
        finalize_screening_session(schedule, inputs, PROTOCOL)

    inputs = inputs_for_schedule(tmp_path, schedule)
    evidence_path = inputs[0].context.calibration_evidence_path
    evidence_path.write_text("modified\n", encoding="utf-8")
    with pytest.raises(ValueError, match="calibration evidence SHA-256"):
        finalize_screening_session(schedule, inputs, PROTOCOL)


def test_negative_raw_physical_values_are_rejected(tmp_path):
    schedule = stage30_schedule(tmp_path)
    inputs = list(inputs_for_schedule(tmp_path, schedule))
    raw = inputs[0].raw_path
    text = raw.read_text(encoding="utf-8").replace(",20,0.5,40,", ",-1,0.5,40,")
    raw.write_text(text, encoding="utf-8")
    context = inputs[0].context
    inputs[0] = ScreeningRunInput(
        context.schedule_sequence, raw,
        context.__class__(**{**context.__dict__, "raw_sha256": sha(raw)}),
    )
    with pytest.raises(ValueError, match="pressure_drop_pa"):
        finalize_screening_session(schedule, tuple(inputs), PROTOCOL)


def test_finalized_artifact_replays_and_detects_tampering(tmp_path):
    schedule, inputs, artifact, finalized = finalized_stage30(tmp_path)
    verified = verify_finalized_session_artifact(artifact, schedule, PROTOCOL)
    assert verified.records == finalized.records
    rows = list(csv.DictReader(artifact.open(newline="", encoding="utf-8")))
    rows[0]["passed"] = "false"
    with artifact.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FINALIZED_HEADERS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    with pytest.raises(ValueError, match="finalized artifact mismatch"):
        verify_finalized_session_artifact(artifact, schedule, PROTOCOL)


def test_stage60_promotes_only_verified_finalized_stage30(tmp_path):
    schedule, inputs, artifact, finalized = finalized_stage30(tmp_path)
    output = tmp_path / "stage60.csv"
    subprocess.run([
        sys.executable, str(GENERATOR), "--stage", "60", "--seed", "8",
        "--prior-schedule", str(schedule), "--stage30-finalized", str(artifact),
        "--output", str(output),
    ], check=True)
    rows = list(csv.DictReader(output.open(newline="", encoding="utf-8")))
    promoted = [row for row in rows if row["unit_id"]]
    assert len(promoted) == 36
    assert {row["prior_schedule_sha256"] for row in rows} == {sha(schedule)}

    inputs[2].raw_path.write_text(
        inputs[2].raw_path.read_text(encoding="utf-8") + "\n", encoding="utf-8"
    )
    failed = subprocess.run([
        sys.executable, str(GENERATOR), "--stage", "60", "--seed", "9",
        "--prior-schedule", str(schedule), "--stage30-finalized", str(artifact),
        "--output", str(tmp_path / "bad.csv"),
    ], text=True, capture_output=True)
    assert failed.returncode != 0
    assert "SHA-256" in failed.stderr or "mismatch" in failed.stderr


def test_finalized_schema_contains_replay_bundle_fields(tmp_path):
    schedule, _, artifact, _ = finalized_stage30(tmp_path)
    rows = list(csv.DictReader(artifact.open(newline="", encoding="utf-8")))
    assert {row["schema_version"] for row in rows} == {"HME_SCREENING_FINALIZED_V1"}
    assert {
        "schedule_path", "schedule_sha256", "raw_path", "raw_sha256",
        "calibration_evidence_path", "calibration_evidence_sha256",
        "leak_evidence_path", "leak_evidence_sha256", "session_valid",
    } <= set(rows[0])


def test_characterization_public_gate_accepts_cold_environment(tmp_path):
    raw = tmp_path / "cold.csv"
    write_raw(raw, 30)
    text = raw.read_text(encoding="utf-8").replace("ac_16", "cold_6")
    text = text.replace(",16,25,22,60,", ",6,25,16,80,")
    raw.write_text(text, encoding="utf-8")
    calibration, leak = evidence(tmp_path)
    context = ScreeningRunContext(
        run_id="COLD-R1", session_id="CHAR-1", unit_id="U1",
        variant_id="V1", replicate=1, schedule_sequence="COLD-1",
        schedule_sha256="a" * 64, raw_sha256=sha(raw),
        calibration_valid=True, leak_check_valid=True,
        calibration_evidence_path=calibration,
        calibration_evidence_sha256=sha(calibration),
        leak_evidence_path=leak, leak_evidence_sha256=sha(leak),
    )
    result = evaluate_characterization_csv(raw, PROTOCOL, context, "cold_6")
    assert result.passed
    assert result.analysis_start_s == 120
