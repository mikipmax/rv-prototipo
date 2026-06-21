from __future__ import annotations

import os
import re
import shutil
import struct
import subprocess
from collections import Counter, defaultdict, deque
from pathlib import Path

import pytest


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


def render_scad(scad: Path, output: Path, definitions: list[str]) -> subprocess.CompletedProcess[str]:
    args = [str(openscad_bin()), "-o", str(output)]
    for definition in definitions:
        args += ["-D", definition]
    args.append(str(scad))
    return subprocess.run(args, capture_output=True, text=True, timeout=120)


def triangles_from_stl(path: Path) -> list[tuple[tuple[float, float, float], ...]]:
    data = path.read_bytes()
    triangles: list[tuple[tuple[float, float, float], ...]] = []
    if data[:80].lstrip().lower().startswith(b"solid"):
        vertices = [tuple(map(float, m)) for m in re.findall(rb"vertex\s+([-+0-9.eE]+)\s+([-+0-9.eE]+)\s+([-+0-9.eE]+)", data)]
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
        for index in range(3):
            edge_to_triangles[tuple(sorted((triangle[index], triangle[(index + 1) % 3])))].append(ti)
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

