import csv
import hashlib
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from experiments import generate_screening_schedule as scheduler
from hme_bench.acceptance import evaluate_sample, evaluate_short_screening_sample
from hme_bench.acquisition import CAMPAIGN_HEADERS
from hme_bench.models import BenchSample, CampaignMeasurement
from hme_bench.protocol import load_protocol
from hme_bench.psychrometrics import absolute_humidity_mg_l
from hme_bench.screening import (
    ControlObservation,
    ScreeningRunContext,
    evaluate_screening_csv,
    evaluate_screening_run,
    finalize_screening_session,
    read_screening_schedule,
    screening_result_to_record,
    validate_session_controls,
)

ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = load_protocol(ROOT / "configs/bench_protocol.json")
GENERATOR = ROOT / "experiments/generate_screening_schedule.py"
MATRIX = ROOT / "experiments/cartridge_matrix.csv"
TEMPLATE = ROOT / "data/templates/cartridge_results.csv"


def sample(**changes):
    values = dict(
        environment_id="ac_16", flow_lpm=30, inspired_temp_c=20,
        humidity_gain_mg_l=5, pressure_drop_pa=99.999,
        inspired_co2_percent=0.999, dead_space_ml=49.999,
        retained_performance_percent=0, droplets_detected=False,
        particles_above_control=False,
    )
    values.update(changes)
    return BenchSample(**values)


def context(**changes):
    values = dict(
        run_id="RUN-1", session_id="SESSION-1", unit_id="V01-R1",
        variant_id="V01", replicate=1, schedule_sequence="S30-003",
        schedule_sha256="b" * 64, raw_sha256="a" * 64,
        calibration_valid=True, leak_check_valid=True,
    )
    values.update(changes)
    return ScreeningRunContext(**values)


def test_short_gate_is_exact_context_and_ignores_only_retention():
    assert evaluate_short_screening_sample(sample(), PROTOCOL).passed
    assert evaluate_sample(sample(), PROTOCOL).failures == ("retention",)
    with pytest.raises(ValueError, match="ac_16"):
        evaluate_short_screening_sample(sample(environment_id="control"), PROTOCOL)
    with pytest.raises(ValueError, match="30 or 60"):
        evaluate_short_screening_sample(sample(flow_lpm=15), PROTOCOL)


@pytest.mark.parametrize(("changes", "failure"), [
    ({"humidity_gain_mg_l": 4.999}, "humidity"),
    ({"inspired_temp_c": 19.999}, "temperature"),
    ({"pressure_drop_pa": 100}, "pressure"),
    ({"flow_lpm": 60, "pressure_drop_pa": 200}, "pressure"),
    ({"inspired_co2_percent": 1}, "co2"),
    ({"dead_space_ml": 50}, "dead_space"),
    ({"droplets_detected": True}, "droplets"),
    ({"particles_above_control": True}, "particles"),
])
def test_short_gate_enforces_every_other_criterion(changes, failure):
    assert evaluate_short_screening_sample(sample(**changes), PROTOCOL).failures == (failure,)


def measurement(start, flow=30, **changes):
    end = start + 60
    values = dict(
        timestamp_s=end, window_start_s=start, window_end_s=end,
        flow_dp_source_sample_count=1200, co2_source_sample_count=600,
        flow_dp_max_source_gap_s=0.05, co2_max_source_gap_s=0.1,
        environment_id="ac_16", flow_lpm=flow, inlet_temp_c=16,
        inlet_rh_percent=25, inspired_temp_c=22, inspired_rh_percent=60,
        pressure_drop_pa=80, inspired_co2_percent=0.7, dead_space_ml=40,
        droplets_detected=False, particles_above_control=False,
    )
    values.update(changes)
    inlet = absolute_humidity_mg_l(values["inlet_temp_c"], values["inlet_rh_percent"])
    inspired = absolute_humidity_mg_l(values["inspired_temp_c"], values["inspired_rh_percent"])
    values.update(inlet_humidity_mg_l=inlet, inspired_humidity_mg_l=inspired,
                  humidity_gain_mg_l=inspired - inlet)
    return CampaignMeasurement(**values)


def run(flow=30, end=1200):
    return tuple(measurement(start, flow) for start in range(0, end, 60))


def replace_channels(item, **changes):
    changed = replace(item, **changes)
    inlet = absolute_humidity_mg_l(changed.inlet_temp_c, changed.inlet_rh_percent)
    inspired = absolute_humidity_mg_l(changed.inspired_temp_c, changed.inspired_rh_percent)
    return replace(changed, inlet_humidity_mg_l=inlet,
                   inspired_humidity_mg_l=inspired,
                   humidity_gain_mg_l=inspired - inlet)


def test_run_requires_valid_context_and_exact_1200_seconds():
    result = evaluate_screening_run(run(), PROTOCOL, context())
    assert result.passed and result.context == context()
    assert result.calibration_valid and result.leak_check_valid
    with pytest.raises(ValueError, match="exactly 1200"):
        evaluate_screening_run(run(end=1260), PROTOCOL, context())
    with pytest.raises(ValueError, match="calibration"):
        evaluate_screening_run(run(), PROTOCOL, context(calibration_valid=False))
    with pytest.raises(ValueError, match="boolean"):
        evaluate_screening_run(run(), PROTOCOL, context(leak_check_valid=1))
    with pytest.raises(ValueError, match="64 hexadecimal"):
        evaluate_screening_run(run(), PROTOCOL, context(raw_sha256="manual"))


def test_stabilization_ignores_numeric_not_safety_and_late_failure_survives():
    numeric = (replace_channels(run()[0], inspired_temp_c=0),) + run()[1:]
    assert evaluate_screening_run(numeric, PROTOCOL, context()).passed
    unsafe = (replace(run()[0], droplets_detected=True),) + run()[1:]
    assert not evaluate_screening_run(unsafe, PROTOCOL, context()).passed
    late = list(run(60))
    late[15] = replace(late[15], pressure_drop_pa=200)
    result = evaluate_screening_run(tuple(late), PROTOCOL, context())
    assert any("@960:pressure" in item for item in result.failures)


def write_raw(path, rows):
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=CAMPAIGN_HEADERS, lineterminator="\n")
        writer.writeheader()
        for item in rows:
            writer.writerow({field: str(getattr(item, field)).lower()
                             if field in {"droplets_detected", "particles_above_control"}
                             else getattr(item, field)
                             for field in CAMPAIGN_HEADERS})


def test_evaluate_csv_computes_raw_hash_and_rejects_mismatch(tmp_path):
    raw = tmp_path / "raw.csv"
    write_raw(raw, run())
    digest = hashlib.sha256(raw.read_bytes()).hexdigest()
    result = evaluate_screening_csv(raw, PROTOCOL, context(raw_sha256=digest))
    assert result.context.raw_sha256 == digest
    with pytest.raises(ValueError, match="raw SHA-256 mismatch"):
        evaluate_screening_csv(raw, PROTOCOL, context(raw_sha256="a" * 64))


def make_stage30(tmp_path, seed=7, units=None):
    rows = scheduler.build_schedule(
        30, seed,
        units if units is not None else scheduler.load_stage30_units(MATRIX),
    )
    path = tmp_path / "stage30.csv"
    scheduler.write_schedule(path, rows)
    return path


def read_rows(path):
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def stage60_command(tmp_path, prior, survivors, seed=8):
    return [
        sys.executable, str(GENERATOR), "--stage", "60", "--seed", str(seed),
        "--prior-schedule", str(prior), "--survivors", str(survivors),
        "--output", str(tmp_path / "stage60.csv"),
    ]


def survivors_file(path, digest, rows):
    headers = [
        "unit_id", "variant_id", "replicate", "passed", "run_valid",
        "session_valid", "stage30_schedule_sha256",
    ]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=headers, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({
                "unit_id": row.get("unit_id", "V01-R1"),
                "variant_id": row.get("variant_id", "V01"),
                "replicate": row.get("replicate", "1"),
                "passed": row.get("passed", "true"),
                "run_valid": row.get("run_valid", "true"),
                "session_valid": row.get("session_valid", "true"),
                "stage30_schedule_sha256": row.get("stage30_schedule_sha256", digest),
            })


def test_stage60_is_derived_from_prior_artifact_and_exact_survivor_schema(tmp_path):
    prior = make_stage30(tmp_path)
    digest = hashlib.sha256(prior.read_bytes()).hexdigest()
    survivors = tmp_path / "survivors.csv"
    survivors_file(survivors, digest, [{}, {"unit_id": "V02-R1", "variant_id": "V02", "run_valid": "false"}])
    subprocess.run(stage60_command(tmp_path, prior, survivors), check=True)
    rows = read_rows(tmp_path / "stage60.csv")
    units = [row for row in rows if row["unit_id"]]
    assert [row["unit_id"] for row in units] == ["V01-R1"]
    assert {row["prior_seed"] for row in rows} == {"7"}
    assert {row["prior_schedule_sha256"] for row in rows} == {digest}


@pytest.mark.parametrize("case", ["missing_passed", "hash_mismatch", "equal_seed"])
def test_stage60_rejects_untrusted_promotion_inputs(tmp_path, case):
    prior = make_stage30(tmp_path)
    digest = hashlib.sha256(prior.read_bytes()).hexdigest()
    survivors = tmp_path / "survivors.csv"
    if case == "missing_passed":
        survivors.write_text("unit_id,variant_id,replicate\nV01-R1,V01,1\n", encoding="utf-8")
    else:
        survivors_file(survivors, digest, [{
            "stage30_schedule_sha256": "c" * 64 if case == "hash_mismatch" else digest
        }])
    seed = 7 if case == "equal_seed" else 8
    completed = subprocess.run(stage60_command(tmp_path, prior, survivors, seed), text=True, capture_output=True)
    assert completed.returncode != 0


def test_modified_prior_schedule_breaks_survivor_binding(tmp_path):
    prior = make_stage30(tmp_path)
    original = hashlib.sha256(prior.read_bytes()).hexdigest()
    survivors = tmp_path / "survivors.csv"
    survivors_file(survivors, original, [{}])
    prior.write_text(prior.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    completed = subprocess.run(stage60_command(tmp_path, prior, survivors), text=True, capture_output=True)
    assert completed.returncode != 0
    assert "SHA-256" in completed.stderr


def one_unit_schedule(tmp_path):
    prior = make_stage30(tmp_path, units=[
        {"unit_id": "V01-R1", "variant_id": "V01", "replicate": "1"}
    ])
    return prior, read_screening_schedule(prior)


def control_observations(entries, session_id="SESSION-1"):
    values = []
    for entry in entries:
        if not entry.control_type:
            continue
        values.append(ControlObservation(
            sequence_id=entry.sequence_id, session_id=session_id,
            phase=entry.control_phase, control_type=entry.control_type,
            flow_lpm=entry.flow_lpm, humidity_gain_mg_l=5,
            inspired_temp_c=20, inspired_co2_percent=0.5,
            pressure_drop_pa=20, droplets_detected=False,
            particles_above_control=False, run_valid=True,
        ))
    return tuple(values)


def test_controls_are_derived_from_schedule_not_caller_counts(tmp_path):
    _, entries = one_unit_schedule(tmp_path)
    observations = control_observations(entries)
    result = validate_session_controls(observations, entries, {"V01-R1"})
    assert result.passed
    assert result.schedule_sha256 == entries[0].schedule_sha256
    assert result.session_id == "SESSION-1"
    interleaved = next(item for item in observations if item.phase == "interleaved")
    with pytest.raises(ValueError, match="missing|exact"):
        validate_session_controls(
            tuple(item for item in observations if item is not interleaved),
            entries, {"V01-R1"},
        )
    with pytest.raises(ValueError, match="tested"):
        validate_session_controls(observations, entries, set())


def test_finalize_binds_runs_controls_schedule_and_derives_record(tmp_path):
    schedule_path, entries = one_unit_schedule(tmp_path)
    digest = entries[0].schedule_sha256
    unit_entry = next(item for item in entries if item.unit_id)
    ctx = context(
        schedule_sha256=digest, schedule_sequence=unit_entry.sequence_id,
        unit_id=unit_entry.unit_id, variant_id=unit_entry.variant_id,
        replicate=int(unit_entry.replicate),
    )
    result = evaluate_screening_run(run(), PROTOCOL, ctx)
    records = finalize_screening_session(
        schedule_path, (result,), control_observations(entries)
    )
    assert records[0]["passed"] == "true"
    assert records[0]["raw_sha256"] == ctx.raw_sha256
    assert records[0]["calibration_valid"] == "true"
    assert records[0]["leak_check_valid"] == "true"
    with pytest.raises(ValueError, match="schedule SHA-256"):
        finalize_screening_session(
            schedule_path, (replace(result, context=replace(ctx, schedule_sha256="c" * 64)),),
            control_observations(entries),
        )


def test_record_requires_bound_session_result(tmp_path):
    _, entries = one_unit_schedule(tmp_path)
    session = validate_session_controls(
        control_observations(entries), entries, {"V01-R1"}
    )
    unit = next(item for item in entries if item.unit_id)
    result = evaluate_screening_run(
        run(), PROTOCOL,
        context(schedule_sha256=unit.schedule_sha256, schedule_sequence=unit.sequence_id),
    )
    record = screening_result_to_record(result, session)
    assert record["session_id"] == "SESSION-1"
    assert record["schedule_sha256"] == unit.schedule_sha256


def test_template_has_derived_context_fields_and_no_rows():
    with TEMPLATE.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        assert list(reader) == []
        assert {
            "run_id", "session_id", "schedule_sequence", "schedule_sha256",
            "raw_sha256", "calibration_valid", "leak_check_valid", "passed",
            "discard_reasons", "analysis_start_s", "analysis_end_s",
        } <= set(reader.fieldnames)
