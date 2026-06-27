"""Tests for the screening orchestrator and its SIMULADO outputs."""

from pathlib import Path

from hme_bench.protocol import load_protocol
from hme_sim import screen

ROOT = Path(__file__).resolve().parents[1]
MATRIX = ROOT / "experiments/cartridge_matrix.csv"
PROTOCOL = ROOT / "configs/bench_protocol.json"


def test_load_variants_reads_the_full_matrix():
    variants = screen.load_variants(MATRIX)
    assert len(variants) == 12
    assert variants[0].variant_id == "V01"
    assert variants[0].medium == "cellulose"
    assert variants[0].thickness_mm == 4
    assert variants[0].frontal_area_cm2 == 24


def test_criteria_and_environments_come_from_the_protocol():
    protocol = load_protocol(PROTOCOL)
    criteria = screen.build_criteria(protocol)
    assert criteria.min_humidity_gain_mg_l == 5.0
    assert criteria.max_dead_space_ml == 50.0
    environments = screen.build_environments(protocol)
    assert [environment.id for environment in environments] == ["ac_22", "ac_16", "cold_6"]


def test_screen_is_deterministic_over_all_variants_and_environments():
    first = screen.screen(MATRIX, PROTOCOL, samples=80, seed=11)
    second = screen.screen(MATRIX, PROTOCOL, samples=80, seed=11)
    assert len(first) == 12 * 3
    assert [result.p_pass for result in first] == [result.p_pass for result in second]


def test_ranking_orders_by_worst_environment_robustness_and_discriminates():
    results = screen.screen(MATRIX, PROTOCOL, samples=80, seed=11)
    ranking = screen.rank(results)
    assert len(ranking) == 12
    worst_values = [entry["min_robustness"] for entry in ranking]
    assert worst_values == sorted(worst_values, reverse=True)
    # The ranking must actually discriminate, not collapse to a single tied value.
    assert len(set(round(value, 4) for value in worst_values)) > 1


def test_report_and_csv_are_stamped_simulated(tmp_path):
    results = screen.screen(MATRIX, PROTOCOL, samples=80, seed=11)
    ranking = screen.rank(results)
    report = tmp_path / "screening-SIMULADO.md"
    csv_path = tmp_path / "screening-SIMULADO.csv"
    screen.write_report(report, csv_path, ranking, results, samples=80, seed=11)
    report_text = report.read_text(encoding="utf-8")
    assert "SIMULADO" in report_text
    assert "NO ES EVIDENCIA" in report_text
    # Scope honesty: retention is explicitly not modelled.
    assert "retención" in report_text.lower()
    # Ranking and a "what to measure first" sensitivity section are present.
    assert "V0" in report_text
    assert "medir primero" in report_text.lower()
    csv_lines = csv_path.read_text(encoding="utf-8").splitlines()
    assert csv_lines[0].startswith("# SIMULADO")
    assert csv_lines[1].startswith("variant_id,")
    assert len([line for line in csv_lines if line and not line.startswith("#")]) == 1 + 12 * 3
