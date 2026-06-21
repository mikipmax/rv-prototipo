import csv
import subprocess
import sys
from itertools import product
from pathlib import Path

import pytest

from experiments import generate_cartridge_matrix as generator


ROOT = Path(__file__).resolve().parents[1]
MATRIX_PATH = ROOT / "experiments" / "cartridge_matrix.csv"
GENERATOR_PATH = ROOT / "experiments" / "generate_cartridge_matrix.py"
HEADERS = [
    "variant_id",
    "medium",
    "thickness_mm",
    "frontal_area_cm2",
    "replicates",
]
MEDIA = ["cellulose", "polyester_spacer", "hybrid"]
THICKNESSES = [4, 8]
AREAS = [24, 36]


def read_matrix():
    with MATRIX_PATH.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        return reader.fieldnames, list(reader)


def run_generator() -> None:
    subprocess.run([sys.executable, str(GENERATOR_PATH)], cwd=str(ROOT), check=True)


def test_cartridge_matrix_has_exact_headers() -> None:
    headers, _ = read_matrix()
    assert headers == HEADERS


def test_cartridge_matrix_has_exact_cartesian_product_in_stable_order() -> None:
    _, rows = read_matrix()
    expected_combinations = list(product(MEDIA, THICKNESSES, AREAS))

    assert len(rows) == 12
    assert [row["variant_id"] for row in rows] == [f"V{index:02d}" for index in range(1, 13)]
    assert len({row["variant_id"] for row in rows}) == 12
    assert [
        (row["medium"], int(row["thickness_mm"]), int(row["frontal_area_cm2"]))
        for row in rows
    ] == expected_combinations
    assert {row["replicates"] for row in rows} == {"3"}


def test_generator_is_byte_deterministic() -> None:
    run_generator()
    first = MATRIX_PATH.read_bytes()
    run_generator()
    second = MATRIX_PATH.read_bytes()

    assert first == second


def test_failed_generation_preserves_destination_and_removes_temporary_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    destination = tmp_path / "matrix.csv"
    previous = (
        b"variant_id,medium,thickness_mm,frontal_area_cm2,replicates\n"
        b"SENTINEL,cellulose,4,24,3\n"
    )
    destination.write_bytes(previous)

    def fail_during_write(handle) -> None:
        handle.write("partial output\n")
        raise RuntimeError("simulated write failure")

    monkeypatch.setattr(generator, "_write_matrix", fail_during_write)

    with pytest.raises(RuntimeError, match="simulated write failure"):
        generator.generate_matrix(destination)

    assert destination.read_bytes() == previous
    assert list(tmp_path.iterdir()) == [destination]
