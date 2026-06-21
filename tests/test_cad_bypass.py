from __future__ import annotations

from collections import Counter
from pathlib import Path

import pytest

from stl_utils import echo_value, mesh_metrics, render_scad, triangles_from_stl

ROOT = Path(__file__).resolve().parents[1]
SCAD = ROOT / "cad" / "bypass_coupon.scad"
DOC = ROOT / "hardware" / "bypass-validation.md"
TEMPLATE = ROOT / "data" / "templates" / "bypass_results.csv"


@pytest.mark.parametrize("part", ["seat", "clamp"])
def test_each_bypass_part_is_watertight_single_component(tmp_path: Path, part: str) -> None:
    output = tmp_path / f"{part}.stl"
    result = render_scad(SCAD, output, [f'part="{part}"'])
    assert result.returncode == 0, result.stderr
    bbox, volume, incidence, components = mesh_metrics(triangles_from_stl(output))
    assert volume > 0
    assert components == 1
    assert incidence == Counter({2: sum(incidence.values())})
    expected = [echo_value(result.stderr, f"{part}_bbox_{axis}") for axis in "xyz"]
    assert bbox == pytest.approx(expected, abs=0.05)


def test_default_geometry_echoes_port_and_informative_forces(tmp_path: Path) -> None:
    result = render_scad(SCAD, tmp_path / "seat.stl", ['part="seat"'])
    assert result.returncode == 0, result.stderr
    assert echo_value(result.stderr, "port_diameter") == 10
    assert echo_value(result.stderr, "seat_diameter") == 14
    assert echo_value(result.stderr, "seat_thickness") >= 2
    area = echo_value(result.stderr, "port_area_mm2")
    assert area == pytest.approx(78.5398, abs=0.001)
    assert echo_value(result.stderr, "force_at_100pa_n") == pytest.approx(area * 1e-4, rel=1e-4)
    assert echo_value(result.stderr, "force_at_200pa_n") == pytest.approx(area * 2e-4, rel=1e-4)


@pytest.mark.parametrize("invalid", [
    "port_diameter=0", "seat_diameter=11", "seat_thickness=1.9", "wall=0.7",
    "fastener_diameter=0", "fastener_edge_clearance=0.2", "fastener_spacing=12",
    "membrane_thickness=0",
])
def test_invalid_bypass_dimensions_fail_asserts(tmp_path: Path, invalid: str) -> None:
    result = render_scad(SCAD, tmp_path / "invalid.stl", ['part="seat"', invalid])
    assert result.returncode != 0
    assert "ERROR: Assertion" in result.stderr


def test_protocol_documents_every_safety_and_campaign_control() -> None:
    text = DOC.read_text(encoding="utf-8").lower()
    for phrase in (
        "pendiente de ensayo físico", "no aprobado", "no usar en humanos", "sin adhesivo en el flujo",
        "sin sales", "sin nanopartículas", "sin perfumes", "sin aceites", "sin fármacos",
        "100 ciclos", "20 ciclos húmedos", "20 ciclos con vía principal bloqueada", "560",
        "< 100 pa", "< 200 pa", "≤ 80 pa", "≤ 160 pa", "≤ 0,5 l/min", "20 pa",
        "agua purificada", "sha-256", "calibración", "puesta a cero", "prueba de fugas",
        "cad no predice", "sin gotas", "sin partículas", "sin debris",
    ):
        assert phrase in text

def test_csv_template_is_header_only_with_traceability_and_evidence() -> None:
    lines = TEMPLATE.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    fields = set(lines[0].split(","))
    required = {
        "configuration_id", "coupon_lot", "membrane_lot", "membrane_material",
        "membrane_thickness_mm", "clamp_id", "preload_n", "condition", "flow_lpm", "cycle",
        "opening_pressure_pa", "system_pressure_after_open_pa", "closing_pressure_pa",
        "post_close_leak_lpm", "stuck", "droplets", "particles", "calibration_valid",
        "leak_check_valid", "run_valid", "raw_sha256", "evidence_sha256", "passed", "failures",
    }
    assert required <= fields

