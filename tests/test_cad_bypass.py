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


def test_assembly_preview_places_membrane_on_seat_and_clamp_with_configured_compression(tmp_path: Path) -> None:
    result = render_scad(SCAD, tmp_path / "assembly.stl", ['part="assembly"'])
    assert result.returncode == 0, result.stderr
    seat_top = echo_value(result.stderr, "seat_top_z")
    membrane_bottom = echo_value(result.stderr, "membrane_bottom_z")
    membrane_top = echo_value(result.stderr, "membrane_top_z")
    clamp_bottom = echo_value(result.stderr, "clamp_bottom_z")
    compression = echo_value(result.stderr, "membrane_compression_mm")
    assert membrane_bottom == pytest.approx(seat_top)
    assert membrane_top == pytest.approx(seat_top + 0.20)
    assert compression == pytest.approx(0.05)
    assert clamp_bottom == pytest.approx(membrane_top - compression)
    assert seat_top < clamp_bottom < membrane_top


@pytest.mark.parametrize("invalid", [
    "port_diameter=0", "seat_diameter=11", "seat_thickness=1.9", "wall=0.7",
    "fastener_diameter=0", "fastener_edge_clearance=0.2", "fastener_spacing=12",
    "membrane_thickness=0", "membrane_compression_mm=0", "membrane_compression_mm=0.2",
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
    fields = lines[0].split(",")
    required = [
        "configuration_id", "coupon_id", "coupon_material", "cad_revision",
        "membrane_lot", "membrane_material", "membrane_thickness_mm", "clamp_id",
        "clamp_preload_n", "condition", "flow_lpm", "cycle", "random_seed", "sequence_index",
        "initial_flow_lpm",
        "opening_pressure_pa", "system_pressure_after_open_pa", "closing_pressure_pa",
        "post_close_leak_test_pressure_pa", "post_close_leak_lpm", "stuck", "droplets", "particles",
        "calibration_valid", "zero_valid", "leak_check_valid", "run_valid", "raw_sha256",
        "calibration_sha256", "leak_check_sha256", "wetting_water_mass_g",
        "wetting_instrument_id", "wetting_instrument_sha256", "wetting_duration_s",
        "blocked_plug_id", "blocked_verified",
    ]
    assert fields == required
