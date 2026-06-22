from __future__ import annotations

import csv
from pathlib import Path

from hme_bench.finalists import validate_placeholder_report


ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = ROOT / "hardware/cartridge-four-hour.md"
REPORT = ROOT / "reports/cartridge-finalists.md"
TEMPLATE = ROOT / "data/templates/cartridge_four_hour_results.csv"

EXPECTED_HEADERS = [
    "schema_version",
    "run_id",
    "unit_id",
    "variant_id",
    "replicate",
    "kind",
    "environment_id",
    "attempt_id",
    "repeat_reason",
    "repeat_authorization_evidence_path",
    "repeat_authorization_evidence_sha256",
    "study_manifest_path",
    "study_manifest_sha256",
    "git_commit",
    "protocol_config_sha256",
    "raw_schema_version",
    "flow_dp_sample_rate_hz",
    "co2_sample_rate_hz",
    "trh_sample_rate_hz",
    "droplets_particles_sample_rate_hz",
    "stage30_artifact_path",
    "stage30_artifact_sha256",
    "stage30_schedule_path",
    "stage30_schedule_sha256",
    "stage60_artifact_path",
    "stage60_artifact_sha256",
    "stage60_schedule_path",
    "stage60_schedule_sha256",
    "raw_path",
    "raw_sha256",
    "flow_dp_raw_path",
    "flow_dp_raw_sha256",
    "co2_raw_path",
    "co2_raw_sha256",
    "trh_raw_path",
    "trh_raw_sha256",
    "droplet_particle_evidence_path",
    "droplet_particle_evidence_sha256",
    "dead_space_evidence_path",
    "dead_space_evidence_sha256",
    "dead_space_calibration_evidence_path",
    "dead_space_calibration_evidence_sha256",
    "dead_space_method",
    "measured_dead_space_ml",
    "expanded_uncertainty_ml",
    "dead_space_upper_bound_ml",
    "mass_evidence_path",
    "mass_evidence_sha256",
    "initial_mass_g",
    "final_mass_g",
    "mass_timepoint_count",
    "calibration_evidence_path",
    "calibration_evidence_sha256",
    "leak_evidence_path",
    "leak_evidence_sha256",
    "controls_evidence_path",
    "controls_evidence_sha256",
    "timepoint_min",
    "mass_g",
    "inlet_temp_c",
    "inlet_rh_percent",
    "inspired_temp_c",
    "inspired_rh_percent",
    "humidity_gain_mg_l",
    "pressure_drop_pa",
    "inspired_co2_percent",
    "dead_space_ml",
    "droplets_detected",
    "particles_above_control",
    "retained_performance_percent",
    "derived_valid",
    "passed",
    "failures",
]


def test_protocol_freezes_traceable_four_hour_gate() -> None:
    text = PROTOCOL.read_text(encoding="utf-8")
    for required in (
        "stage30",
        "stage60",
        "replay",
        "tres réplicas independientes",
        "ac_22",
        "ac_16",
        "cold_6",
        "cada 30 minutos",
        "0, 30, 60, 90, 120, 150, 180, 210 y 240",
        "[0, 60 s]",
        "[14340, 14400 s]",
        "20 Hz",
        "10 Hz",
        "80 %",
        "DESCARTADA",
        "APROBADA PARA INTEGRACIÓN",
        "NO USAR EN HUMANOS",
    ):
        assert required in text


def test_protocol_contains_every_safety_limit_and_worst_case_rule() -> None:
    text = PROTOCOL.read_text(encoding="utf-8")
    for required in (
        "≥ 5 mg/L",
        "≥ 20 °C",
        "≥ 14 °C",
        "< 100 Pa",
        "< 200 Pa",
        "< 1 %",
        "< 50 mL",
        "cold_6 > ac_16 > ac_22",
        "final / inicial",
        "máximo una repetición",
    ):
        assert required in text


def test_current_report_cannot_imply_a_physical_approval() -> None:
    text = REPORT.read_text(encoding="utf-8")
    for required in (
        "PENDIENTE DE ENSAYO FÍSICO",
        "0 finalistas",
        "bypass no aprobado físicamente",
        "Plan 03 BLOQUEADO",
        "DESCARTADA",
        "APROBADA PARA INTEGRACIÓN",
    ):
        assert required in text

    current = text.split("## Resultados actuales", 1)[1].split("## Criterios", 1)[0]
    assert "APROBADA PARA INTEGRACIÓN" not in current
    assert "| APROBADA" not in current
    assert "PASS" not in current
    assert validate_placeholder_report(REPORT)


def test_results_template_has_exact_header_and_no_fake_rows() -> None:
    with TEMPLATE.open(newline="", encoding="utf-8") as handle:
        reader = csv.reader(handle)
        rows = list(reader)
    assert rows == [EXPECTED_HEADERS]
