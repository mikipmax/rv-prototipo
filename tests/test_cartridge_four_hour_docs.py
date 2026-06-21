from __future__ import annotations

import csv
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = ROOT / "hardware/cartridge-four-hour.md"
REPORT = ROOT / "reports/cartridge-finalists.md"
TEMPLATE = ROOT / "data/templates/cartridge_four_hour_results.csv"

EXPECTED_HEADERS = [
    "schema_version",
    "variant_id",
    "replicate",
    "environment_id",
    "time_min",
    "flow_lpm",
    "block_id",
    "control_id",
    "schedule_path",
    "schedule_sha256",
    "flow_dp_raw_path",
    "flow_dp_raw_sha256",
    "co2_raw_path",
    "co2_raw_sha256",
    "trh_raw_path",
    "trh_raw_sha256",
    "calibration_evidence_path",
    "calibration_evidence_sha256",
    "zero_evidence_path",
    "zero_evidence_sha256",
    "leak_evidence_path",
    "leak_evidence_sha256",
    "flow_dp_source_rate_hz",
    "co2_source_rate_hz",
    "trh_source_rate_hz",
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
    "run_valid",
    "session_valid",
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


def test_results_template_has_exact_header_and_no_fake_rows() -> None:
    with TEMPLATE.open(newline="", encoding="utf-8") as handle:
        reader = csv.reader(handle)
        rows = list(reader)
    assert rows == [EXPECTED_HEADERS]
