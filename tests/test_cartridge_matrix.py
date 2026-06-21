import csv
import subprocess
import sys
from itertools import product
from pathlib import Path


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
