"""Generate the deterministic HME cartridge experiment matrix."""

import csv
from itertools import product
from pathlib import Path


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


def main() -> None:
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_PATH.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(HEADERS)
        combinations = product(MEDIA, THICKNESSES_MM, FRONTAL_AREAS_CM2)
        for index, (medium, thickness_mm, frontal_area_cm2) in enumerate(
            combinations, start=1
        ):
            writer.writerow(
                [f"V{index:02d}", medium, thickness_mm, frontal_area_cm2, 3]
            )


if __name__ == "__main__":
    main()
