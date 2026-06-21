import csv
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from hme_bench.acceptance import evaluate_sample, evaluate_short_screening_sample
from hme_bench.models import BenchSample, CampaignMeasurement
from hme_bench.protocol import load_protocol
from hme_bench.psychrometrics import absolute_humidity_mg_l
from experiments import generate_screening_schedule as scheduler
from hme_bench.screening import (
    ControlObservation,
    evaluate_screening_run,
    screening_result_to_record,
    validate_session_controls,
)

ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = load_protocol(ROOT / "configs" / "bench_protocol.json")
TEMPLATE_PATH = ROOT / "data/templates/cartridge_results.csv"
GENERATOR = ROOT / "experiments/generate_screening_schedule.py"
MATRIX = ROOT / "experiments/cartridge_matrix.csv"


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


def test_short_gate_ignores_only_retention_and_rejects_other_contexts():
    assert evaluate_short_screening_sample(sample(), PROTOCOL).passed
    assert evaluate_sample(sample(), PROTOCOL).failures == ("retention",)
    with pytest.raises(ValueError, match="ac_16"):
        evaluate_short_screening_sample(sample(environment_id="control", inspired_temp_c=0), PROTOCOL)
    with pytest.raises(ValueError, match="30 or 60"):
        evaluate_short_screening_sample(sample(flow_lpm=15, inspired_temp_c=0), PROTOCOL)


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
def test_short_gate_enforces_non_retention_criteria(changes, failure):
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


def run(flow=30):
    return tuple(measurement(start, flow) for start in range(0, 1200, 60))


def replace_channel(item, **changes):
    changed = replace(item, **changes)
    inlet = absolute_humidity_mg_l(changed.inlet_temp_c, changed.inlet_rh_percent)
    inspired = absolute_humidity_mg_l(changed.inspired_temp_c, changed.inspired_rh_percent)
    return replace(changed, inlet_humidity_mg_l=inlet, inspired_humidity_mg_l=inspired,
                   humidity_gain_mg_l=inspired - inlet)


def test_temporal_run_passes_and_derives_summary_record():
    result = evaluate_screening_run(run(), PROTOCOL)
    assert result.passed
    assert result.analysis_start_s == 120
    assert result.analysis_end_s == 1200
    assert result.source_windows == 20
    record = screening_result_to_record(
        result, raw_sha256="a" * 64,
        session_controls=validate_session_controls(controls(), expected_interleaved=3),
    )
    assert record["passed"] == "true"
    assert record["discard_reasons"] == ""
    assert record["pressure_drop_pa"] == "80"


def test_numeric_stabilization_transient_ignored_but_safety_is_not():
    numeric = (replace_channel(run()[0], inspired_temp_c=0),) + run()[1:]
    assert evaluate_screening_run(numeric, PROTOCOL).passed
    unsafe = (replace(run()[0], droplets_detected=True),) + run()[1:]
    result = evaluate_screening_run(unsafe, PROTOCOL)
    assert not result.passed
    assert any("droplets" in failure for failure in result.failures)


@pytest.mark.parametrize(("mutation", "message"), [
    (lambda rows: rows[:-1], "1200"),
    (lambda rows: (replace(rows[0], window_end_s=61),) + rows[1:], "60 s"),
    (lambda rows: rows[:2] + (replace(rows[2], flow_dp_source_sample_count=1199),) + rows[3:], "FLOW/DP"),
    (lambda rows: rows[:2] + (replace(rows[2], co2_max_source_gap_s=0.201),) + rows[3:], "CO2"),
    (lambda rows: rows[:2] + (replace(rows[2], environment_id="control"),) + rows[3:], "ac_16"),
    (lambda rows: rows[:2] + (replace(rows[2], flow_lpm=15),) + rows[3:], "30 or 60"),
    (lambda rows: rows[:2] + (replace(rows[2], humidity_gain_mg_l=999),) + rows[3:], "cache"),
])
def test_temporal_run_rejects_invalid_integrity(mutation, message):
    with pytest.raises(ValueError, match=message):
        evaluate_screening_run(mutation(run()), PROTOCOL)


def test_late_failure_is_not_hidden_by_other_windows():
    rows = list(run(60))
    rows[15] = replace(rows[15], pressure_drop_pa=200)
    result = evaluate_screening_run(tuple(rows), PROTOCOL)
    assert not result.passed
    assert any("pressure" in failure and "@960" in failure for failure in result.failures)


def control(identifier, phase, kind, flow=30, **changes):
    values = dict(
        observation_id=identifier, phase=phase, control_type=kind, flow_lpm=flow,
        humidity_gain_mg_l=5, inspired_temp_c=20, inspired_co2_percent=0.5,
        pressure_drop_pa=20, droplets_detected=False,
        particles_above_control=False, run_valid=True,
    )
    values.update(changes)
    return ControlObservation(**values)


def controls(flow=30):
    return (
        control("pre-b", "pre", "blank", flow),
        control("pre-c", "pre", "commercial", flow),
        control("i1", "interleaved", "commercial", flow),
        control("i2", "interleaved", "commercial", flow),
        control("i3", "interleaved", "commercial", flow),
        control("post-b", "post", "blank", flow),
        control("post-c", "post", "commercial", flow),
    )


def test_session_controls_require_complete_set_and_thresholds():
    assert validate_session_controls(controls(), expected_interleaved=3).passed
    drift = list(controls())
    drift[-1] = replace(drift[-1], pressure_drop_pa=25.01)
    result = validate_session_controls(tuple(drift), expected_interleaved=3)
    assert not result.passed
    assert "pressure_drift" in result.failures
    with pytest.raises(ValueError, match="interleaved"):
        validate_session_controls(controls()[:-3] + controls()[-2:], expected_interleaved=3)


def test_any_invalid_or_unsafe_control_invalidates_session():
    bad = list(controls(60))
    bad[2] = replace(bad[2], droplets_detected=True)
    assert not validate_session_controls(tuple(bad), expected_interleaved=3).passed


def test_invalid_control_session_can_never_emit_pass_record():
    result = evaluate_screening_run(run(), PROTOCOL)
    bad = list(controls())
    bad[0] = replace(bad[0], run_valid=False)
    session = validate_session_controls(tuple(bad), expected_interleaved=3)
    record = screening_result_to_record(
        result, raw_sha256="b" * 64, session_controls=session
    )
    assert record["passed"] == "false"
    assert record["validity"] == "invalid_session"
    assert "session:control_invalid" in record["discard_reasons"]


def generate(tmp_path, stage, seed, survivors=None, prior_seed=1):
    output = tmp_path / f"s{stage}-{seed}.csv"
    command = [sys.executable, str(GENERATOR), "--stage", str(stage), "--seed", str(seed), "--output", str(output)]
    if survivors is not None:
        command += ["--survivors", str(survivors)]
    if stage == 60 and prior_seed is not None:
        command += ["--prior-seed", str(prior_seed)]
    subprocess.run(command, cwd=tmp_path, check=True)
    with output.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def test_stage30_schedule_controls_positions_coverage_and_reproducibility(tmp_path):
    first = generate(tmp_path, 30, 7)
    same = generate(tmp_path, 30, 7)
    other = generate(tmp_path, 30, 8)
    units = [row for row in first if not row["control_type"]]
    assert len(units) == 36 and len({row["unit_id"] for row in units}) == 36
    assert first == same
    assert [r["unit_id"] for r in units] != [r["unit_id"] for r in other if not r["control_type"]]
    assert [(r["control_phase"], r["control_type"]) for r in first[:2]] == [("pre", "blank"), ("pre", "commercial")]
    assert [(r["control_phase"], r["control_type"]) for r in first[-2:]] == [("post", "blank"), ("post", "commercial")]
    assert sum(r["control_phase"] == "interleaved" for r in first) == 3
    assert len({r["sequence_id"] for r in first}) == len(first)


def test_stage60_seed_must_be_present_and_different_in_function():
    with pytest.raises(ValueError, match="prior_seed.*required"):
        scheduler.build_schedule(60, 7, [], prior_seed=None)
    with pytest.raises(ValueError, match="different"):
        scheduler.build_schedule(60, 7, [], prior_seed=7)
    assert scheduler.build_schedule(60, 7, [], prior_seed=6)


def test_stage60_cli_requires_prior_seed_and_rejects_equal(tmp_path):
    survivors = tmp_path / "survivors.csv"
    survivors.write_text("unit_id,variant_id,replicate,passed\\n", encoding="utf-8")
    base = [
        sys.executable, str(GENERATOR), "--stage", "60", "--seed", "7",
        "--survivors", str(survivors), "--output", str(tmp_path / "out.csv"),
    ]
    missing = subprocess.run(base, cwd=tmp_path, text=True, capture_output=True)
    assert missing.returncode != 0
    assert "prior-seed" in missing.stderr
    equal = subprocess.run(base + ["--prior-seed", "7"], cwd=tmp_path, text=True, capture_output=True)
    assert equal.returncode != 0
    assert "different" in equal.stderr


def test_stage60_uses_only_survivors_and_zero_is_clear(tmp_path):
    survivors = tmp_path / "survivors.csv"
    survivors.write_text("unit_id,variant_id,replicate,passed\nV01-R1,V01,1,true\nV02-R2,V02,2,false\n", encoding="utf-8")
    rows = generate(tmp_path, 60, 99, survivors)
    assert [r["unit_id"] for r in rows if not r["control_type"]] == ["V01-R1"]
    empty = tmp_path / "empty.csv"
    empty.write_text("unit_id,variant_id,replicate,passed\n", encoding="utf-8")
    controls_only = generate(tmp_path, 60, 100, empty)
    assert all(r["control_type"] for r in controls_only)
    assert len(controls_only) == 4


def test_template_is_empty_and_outputs_are_derived_fields():
    with TEMPLATE_PATH.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        assert list(reader) == []
        assert {"analysis_start_s", "analysis_end_s", "source_windows", "raw_sha256",
                "pressure_drop_pa", "inspired_co2_percent", "passed", "discard_reasons"} <= set(reader.fieldnames)
