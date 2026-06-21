from __future__ import annotations

import math
import os
import re
import shutil
import struct
import subprocess
from collections import Counter, defaultdict, deque
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCAD = ROOT / "cad" / "cartridge_frame.scad"
ASSEMBLY = ROOT / "hardware" / "cartridge-assembly.md"


def openscad_bin() -> Path:
    candidates = [
        os.environ.get("OPENSCAD_BIN"),
        shutil.which("openscad"),
        str(Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "OpenSCAD" / "openscad.exe"),
    ]
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return Path(candidate)
    pytest.fail("OpenSCAD ausente: defina OPENSCAD_BIN o instale openscad en PATH/Program Files")


def render(output: Path, *, part: str, area: int = 24, thickness: int = 4, extra: str | None = None) -> subprocess.CompletedProcess[str]:
    args = [str(openscad_bin()), "-o", str(output), "-D", f'part="{part}"', "-D", f"frontal_area_cm2={area}", "-D", f"medium_thickness_mm={thickness}"]
    if extra:
        args += ["-D", extra]
    args.append(str(SCAD))
    return subprocess.run(args, capture_output=True, text=True, timeout=120)


def triangles_from_stl(path: Path) -> list[tuple[tuple[float, float, float], ...]]:
    data = path.read_bytes()
    text_head = data[:80].lstrip().lower()
    triangles: list[tuple[tuple[float, float, float], ...]] = []
    if text_head.startswith(b"solid"):
        vertices = [tuple(map(float, match)) for match in re.findall(rb"vertex\s+([-+0-9.eE]+)\s+([-+0-9.eE]+)\s+([-+0-9.eE]+)", data)]
        assert len(vertices) % 3 == 0
        return [tuple(vertices[i:i + 3]) for i in range(0, len(vertices), 3)]
    assert len(data) >= 84
    count = struct.unpack_from("<I", data, 80)[0]
    assert len(data) >= 84 + count * 50
    for index in range(count):
        values = struct.unpack_from("<12fH", data, 84 + index * 50)
        triangles.append((tuple(values[3:6]), tuple(values[6:9]), tuple(values[9:12])))
    return triangles


def mesh_metrics(triangles):
    assert triangles
    vertices = [vertex for triangle in triangles for vertex in triangle]
    bbox = tuple(max(v[i] for v in vertices) - min(v[i] for v in vertices) for i in range(3))
    volume = abs(sum(
        a[0] * (b[1] * c[2] - b[2] * c[1])
        + a[1] * (b[2] * c[0] - b[0] * c[2])
        + a[2] * (b[0] * c[1] - b[1] * c[0])
        for a, b, c in triangles
    ) / 6.0)
    edge_to_triangles = defaultdict(list)
    for ti, triangle in enumerate(triangles):
        for i in range(3):
            edge = tuple(sorted((triangle[i], triangle[(i + 1) % 3])))
            edge_to_triangles[edge].append(ti)
    incidence = Counter(len(items) for items in edge_to_triangles.values())
    adjacency = defaultdict(set)
    for items in edge_to_triangles.values():
        for left in items:
            adjacency[left].update(right for right in items if right != left)
    seen = set()
    components = 0
    for start in range(len(triangles)):
        if start in seen:
            continue
        components += 1
        queue = deque([start])
        seen.add(start)
        while queue:
            current = queue.popleft()
            for neighbor in adjacency[current]:
                if neighbor not in seen:
                    seen.add(neighbor)
                    queue.append(neighbor)
    return bbox, volume, incidence, components


def echo_value(stderr: str, name: str) -> float:
    match = re.search(rf"{name}\s*=\s*([-+0-9.eE]+)", stderr)
    assert match, stderr
    return float(match.group(1))


@pytest.mark.parametrize(("area_cm2", "thickness_mm"), [(24, 4), (24, 8), (36, 4), (36, 8)])
@pytest.mark.parametrize("part", ["body", "retainer"])
def test_each_manufacturing_part_is_watertight_single_component(tmp_path: Path, area_cm2: int, thickness_mm: int, part: str) -> None:
    output = tmp_path / f"{part}_{area_cm2}_{thickness_mm}.stl"
    result = render(output, part=part, area=area_cm2, thickness=thickness_mm)
    assert result.returncode == 0, result.stderr
    triangles = triangles_from_stl(output)
    bbox, volume, incidence, components = mesh_metrics(triangles)
    assert volume > 0
    assert components == 1
    assert incidence == Counter({2: sum(incidence.values())})
    expected = [echo_value(result.stderr, f"{part}_bbox_{axis}") for axis in "xyz"]
    assert bbox == pytest.approx(expected, abs=0.03)
    effective_area = echo_value(result.stderr, "effective_open_area_cm2")
    assert effective_area == pytest.approx(area_cm2, abs=1e-5)
    chamber_width = echo_value(result.stderr, "chamber_width")
    chamber_height = echo_value(result.stderr, "chamber_height")
    plug_tip_width = echo_value(result.stderr, "plug_tip_width")
    plug_tip_height = echo_value(result.stderr, "plug_tip_height")
    plug_max_width = echo_value(result.stderr, "plug_max_width")
    plug_max_height = echo_value(result.stderr, "plug_max_height")
    interference = echo_value(result.stderr, "retainer_interference_mm")
    lead_clearance = echo_value(result.stderr, "lead_in_clearance_mm")
    assert plug_tip_width == pytest.approx(chamber_width - 2 * lead_clearance, abs=2e-4)
    assert plug_tip_height == pytest.approx(chamber_height - 2 * lead_clearance, abs=2e-4)
    assert plug_max_width == pytest.approx(chamber_width + 2 * interference, abs=2e-4)
    assert plug_max_height == pytest.approx(chamber_height + 2 * interference, abs=2e-4)
    compression = echo_value(result.stderr, "stack_compression_mm")
    stack_gap = echo_value(result.stderr, "stack_gap")
    assert stack_gap == pytest.approx(thickness_mm + 2 * 0.25 - compression, abs=2e-4)


def test_rounded_terminal_opening_has_exact_target_area() -> None:
    radius = 3.0
    for target_cm2 in (24, 36):
        target_mm2 = target_cm2 * 100
        height = math.sqrt((target_mm2 + (4 - math.pi) * radius**2) / 1.5)
        width = 1.5 * height
        actual = width * height - (4 - math.pi) * radius**2
        assert actual == pytest.approx(target_mm2, abs=1e-9)


@pytest.mark.parametrize("invalid", ["wall=1.1", "lip_width=0.5", "retainer_interference_mm=0.04", "retainer_interference_mm=0.21", "lead_in_clearance_mm=-0.01", "mesh_thickness_mm=0", "medium_thickness_mm=0", "stack_compression_mm=-0.01", "stack_compression_mm=0.31", "fixed_lip_thickness_mm=0.5", "retainer_lip_thickness_mm=0.7"])
def test_invalid_manufacturing_parameters_fail_asserts(tmp_path: Path, invalid: str) -> None:
    result = render(tmp_path / "invalid.stl", part="body", extra=invalid)
    assert result.returncode != 0
    assert "ERROR: Assertion" in result.stderr


def test_assembly_layers_are_documented_in_required_order() -> None:
    text = ASSEMBLY.read_text(encoding="utf-8").lower()
    layers = ["labio fijo del cuerpo", "malla interior antidesprendimiento", "medio hme", "malla exterior hidrófoba permeable", "retenedor desmontable"]
    positions = [text.index(layer) for layer in layers]
    assert positions == sorted(positions)


def test_assembly_documents_manufacturing_and_safety_controls() -> None:
    text = ASSEMBLY.read_text(encoding="utf-8").lower()
    for phrase in ("sin sales", "sin nanopartículas", "sin perfumes", "sin aceites", "sin fármacos", "solo banco", "no usar en humanos", "cupón de tolerancia", "ajuste por interferencia reversible", "0,05 / 0,10 / 0,15 mm", "inserción ≤ 30 n", "5–20 n", "20 ciclos", "sin grietas", "sin debris", "petg", "boquilla de 0,4 mm", "altura de capa", "4 perímetros", "compresión objetivo", "retenedor suelto", "retenedor atascado", "fibra atrapada", "masa inicial con resolución de 0,01 g"):
        assert phrase in text
