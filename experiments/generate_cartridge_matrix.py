"""Generate the deterministic HME cartridge experiment matrix."""

import csv
import os
import tempfile
from itertools import product
from pathlib import Path
from typing import TextIO, Union


OUTPUT_PATH = Path(__file__).with_name("cartridge_matrix.csv")
HEADERS = [
    "variant_id",
    "medium",
    "thickness_mm",
    "frontal_area_cm2",
    "replicates",
]
MEDIA = ["cellulose", "polyester_spacer", "hybrid"]
THICKNESSES_MM = [4, 8]
FRONTAL_AREAS_CM2 = [24, 36]


def _write_matrix(handle: TextIO) -> None:
    writer = csv.writer(handle, lineterminator="\n")
    writer.writerow(HEADERS)
    combinations = product(MEDIA, THICKNESSES_MM, FRONTAL_AREAS_CM2)
    for index, (medium, thickness_mm, frontal_area_cm2) in enumerate(
        combinations, start=1
    ):
        writer.writerow([f"V{index:02d}", medium, thickness_mm, frontal_area_cm2, 3])


def generate_matrix(path: Union[str, Path] = OUTPUT_PATH) -> None:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = None

    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="",
            dir=str(destination.parent),
            prefix=f".{destination.name}.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            temporary_path = Path(handle.name)
            _write_matrix(handle)
            handle.flush()
            os.fsync(handle.fileno())

        os.replace(str(temporary_path), str(destination))
        temporary_path = None
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def main() -> None:
    generate_matrix()


if __name__ == "__main__":
    main()
