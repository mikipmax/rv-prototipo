import argparse
import csv
import os
import random
import tempfile
from pathlib import Path
from typing import Iterable


HEADERS = ["run_order", "random_seed", "unit_id", "variant_id", "replicate"]


def load_units(matrix_path: Path) -> list[dict[str, object]]:
    with matrix_path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))

    if len(rows) != 12 or len({row["variant_id"] for row in rows}) != 12:
        raise ValueError("matrix must contain 12 unique variants")

    units = []
    for row in rows:
        replicates = int(row["replicates"])
        if replicates != 3:
            raise ValueError("each variant must specify exactly three replicates")
        for replicate in range(1, replicates + 1):
            units.append({
                "unit_id": f"{row['variant_id']}-R{replicate}",
                "variant_id": row["variant_id"],
                "replicate": replicate,
            })
    return units


def shuffled_schedule(matrix_path: Path, seed: int) -> list[dict[str, object]]:
    units = load_units(matrix_path)
    random.Random(seed).shuffle(units)
    return [
        {"run_order": order, "random_seed": seed, **unit}
        for order, unit in enumerate(units, start=1)
    ]


def _write_schedule(handle, rows: Iterable[dict[str, object]]) -> None:
    writer = csv.DictWriter(handle, fieldnames=HEADERS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


def write_schedule(destination: Path, rows: Iterable[dict[str, object]]) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary_name = None
    try:
        with tempfile.NamedTemporaryFile(
            "w", newline="", encoding="utf-8", dir=destination.parent,
            prefix=f".{destination.name}.", suffix=".tmp", delete=False,
        ) as handle:
            temporary_name = handle.name
            _write_schedule(handle, rows)
        os.replace(temporary_name, destination)
    except BaseException:
        if temporary_name is not None:
            Path(temporary_name).unlink(missing_ok=True)
        raise


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate randomized cartridge screening order")
    parser.add_argument("--seed", required=True, type=int)
    parser.add_argument("--matrix", type=Path, default=Path("experiments/cartridge_matrix.csv"))
    parser.add_argument("--output", type=Path, default=Path("data/schedules/cartridge_screening.csv"))
    args = parser.parse_args()
    write_schedule(args.output, shuffled_schedule(args.matrix, args.seed))


if __name__ == "__main__":
    main()
