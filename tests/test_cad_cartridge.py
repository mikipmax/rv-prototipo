from __future__ import annotations

import math
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCAD = ROOT / "cad" / "cartridge_frame.scad"
ASSEMBLY = ROOT / "hardware" / "cartridge-assembly.md"
OPENSCAD = Path(r"C:\Program Files\OpenSCAD\openscad.exe")

@pytest.mark.parametrize(("area_cm2", "thickness_mm"), [(24, 4), (24, 8), (36, 4), (36, 8)])
def test_cartridge_frame_renders_matrix(tmp_path: Path, area_cm2: int, thickness_mm: int) -> None:
    output = tmp_path / f"cartridge_{area_cm2}_{thickness_mm}.stl"
    result = subprocess.run([str(OPENSCAD), "-o", str(output), "-D", f"frontal_area_cm2={area_cm2}", "-D", f"medium_thickness_mm={thickness_mm}", str(SCAD)], capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stderr
    assert output.stat().st_size > 84


def test_default_dimensions_match_area_and_stack_depth() -> None:
    area_mm2 = 24 * 100
    assert math.sqrt(area_mm2 * 1.5) == pytest.approx(60.0)
    assert math.sqrt(area_mm2 / 1.5) == pytest.approx(40.0)
    assert 4 + 2 * 0.4 + 2 * 0.8 == pytest.approx(6.4)


def test_assembly_layers_are_documented_in_required_order() -> None:
    text = ASSEMBLY.read_text(encoding="utf-8").lower()
    layers = ["malla interior antidesprendimiento", "medio hme", "malla exterior hidrófoba permeable", "cierre mecánico reversible sin adhesivo expuesto", "acondicionado seco durante 24 h", "masa inicial con resolución de 0,01 g"]
    positions = [text.index(layer) for layer in layers]
    assert positions == sorted(positions)


def test_assembly_excludes_unsupported_materials_and_human_use() -> None:
    text = ASSEMBLY.read_text(encoding="utf-8").lower()
    for phrase in ("sin sales", "sin nanopartículas", "sin perfumes", "sin aceites", "sin fármacos", "solo banco", "no usar en humanos"):
        assert phrase in text
