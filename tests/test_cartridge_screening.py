import csv
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from hme_bench.acceptance import evaluate_sample, evaluate_short_screening_sample
from hme_bench.models import BenchSample
from hme_bench.protocol import load_protocol

ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = load_protocol(ROOT / "configs" / "bench_protocol.json")
TEMPLATE_PATH = ROOT / "data" / "templates" / "cartridge_results.csv"
MATRIX_PATH = ROOT / "experiments" / "cartridge_matrix.csv"
GENERATOR_PATH = ROOT / "experiments" / "generate_screening_schedule.py"
EXPECTED_HEADERS = [
    "run_id", "session_id", "run_order", "random_seed", "raw_sha256",
    "unit_id", "variant_id", "replicate", "control_type", "environment_id",
    "environment_temp_c", "environment_rh_percent", "flow_lpm", "duration_min",
    "inlet_temp_c", "inspired_temp_c", "humidity_gain_mg_l", "pressure_pa",
    "co2_percent", "dead_space_ml", "droplets_detected",
    "particles_above_control", "calibration_valid", "leak_check_valid",
    "run_valid", "passed", "discard_reasons",
]


def valid_sample(**changes):
    values = dict(
        environment_id="ac_16", flow_lpm=30, inspired_temp_c=20,
        humidity_gain_mg_l=5, pressure_drop_pa=99.999,
        inspired_co2_percent=0.999, dead_space_ml=49.999,
        retained_performance_percent=0, droplets_detected=False,
        particles_above_control=False,
    )
    values.update(changes)
    return BenchSample(**values)


def test_short_screen_ignores_only_retention_but_full_acceptance_does_not():
    sample = valid_sample(retained_performance_percent=0)
    assert evaluate_short_screening_sample(sample, PROTOCOL).passed
    assert evaluate_sample(sample, PROTOCOL).failures == ("retention",)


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
def test_short_screen_enforces_each_non_retention_criterion(changes, failure):
    result = evaluate_short_screening_sample(valid_sample(**changes), PROTOCOL)
    assert result.passed is False
    assert result.failures == (failure,)


def test_short_screen_preserves_droplets_before_co2_order():
    result = evaluate_short_screening_sample(
        valid_sample(droplets_detected=True, inspired_co2_percent=1), PROTOCOL
    )
    assert result.failures == ("droplets", "co2")


def test_short_screen_accepts_30_and_60_lpm_safe_boundaries():
    assert evaluate_short_screening_sample(valid_sample(), PROTOCOL).passed
    assert evaluate_short_screening_sample(
        valid_sample(flow_lpm=60, pressure_drop_pa=199.999), PROTOCOL
    ).passed


@pytest.mark.parametrize(("field", "invalid"), [
    ("inspired_temp_c", float("nan")), ("humidity_gain_mg_l", "5"),
    ("pressure_drop_pa", -1), ("inspired_co2_percent", True),
    ("dead_space_ml", None), ("droplets_detected", 0),
    ("particles_above_control", "false"),
])
def test_short_screen_still_validates_types_finitude_and_domains(field, invalid):
    with pytest.raises(ValueError):
        evaluate_short_screening_sample(valid_sample(**{field: invalid}), PROTOCOL)


def test_short_screen_rejects_mutated_protocol():
    mutated = replace(PROTOCOL, limits=replace(PROTOCOL.limits, max_co2_percent=5))
    with pytest.raises(ValueError, match="approved protocol changed"):
        evaluate_short_screening_sample(valid_sample(), mutated)


def test_results_template_has_rich_headers_and_no_fabricated_result():
    with TEMPLATE_PATH.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)
    assert reader.fieldnames == EXPECTED_HEADERS
    assert all(not row["passed"].strip() for row in rows)
    assert all(not row["raw_sha256"].strip() for row in rows)


def generate_schedule(destination: Path, seed: int) -> list[dict[str, str]]:
    subprocess.run(
        [sys.executable, str(GENERATOR_PATH), "--seed", str(seed),
         "--matrix", str(MATRIX_PATH), "--output", str(destination)],
        cwd=str(ROOT), check=True,
    )
    with destination.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def test_schedule_has_36_unique_units_and_three_replicates_per_variant(tmp_path):
    rows = generate_schedule(tmp_path / "schedule.csv", 20260621)
    assert len(rows) == 36
    assert len({row["unit_id"] for row in rows}) == 36
    assert [int(row["run_order"]) for row in rows] == list(range(1, 37))
    assert {row["random_seed"] for row in rows} == {"20260621"}
    for variant_number in range(1, 13):
        variant = f"V{variant_number:02d}"
        assert {row["replicate"] for row in rows if row["variant_id"] == variant} == {"1", "2", "3"}


def test_schedule_is_reproducible_and_seed_changes_order(tmp_path):
    first = generate_schedule(tmp_path / "first.csv", 7)
    repeated = generate_schedule(tmp_path / "repeated.csv", 7)
    different = generate_schedule(tmp_path / "different.csv", 8)
    assert first == repeated
    assert [row["unit_id"] for row in first] != [row["unit_id"] for row in different]
