import argparse
import csv
import os
import random
import tempfile
from pathlib import Path
from typing import Dict, Iterable, List

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT = SCRIPT_DIR.parent
DEFAULT_MATRIX = SCRIPT_DIR / "cartridge_matrix.csv"
DEFAULT_OUTPUT = ROOT / "data/schedules/cartridge_screening.csv"
HEADERS = [
    "sequence_id", "stage", "sequence", "control_phase", "control_type",
    "unit_id", "variant_id", "replicate", "flow_lpm", "random_seed", "prior_seed",
]


def load_stage30_units(matrix_path: Path) -> List[Dict[str, object]]:
    with matrix_path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    if len(rows) != 12 or len({row["variant_id"] for row in rows}) != 12:
        raise ValueError("matrix must contain 12 unique variants")
    units = []
    for row in rows:
        if int(row["replicates"]) != 3:
            raise ValueError("each variant must have exactly three replicates")
        for replicate in range(1, 4):
            units.append({
                "unit_id": f"{row['variant_id']}-R{replicate}",
                "variant_id": row["variant_id"],
                "replicate": str(replicate),
            })
    return units


def load_survivors(path: Path) -> List[Dict[str, object]]:
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        required = {"unit_id", "variant_id", "replicate"}
        if reader.fieldnames is None or not required <= set(reader.fieldnames):
            raise ValueError("survivors CSV requires unit_id,variant_id,replicate")
        rows = []
        for row in reader:
            if "passed" in row and row["passed"].strip().lower() not in {"true", "1", "yes"}:
                continue
            rows.append({field: row[field] for field in required})
    if len({row["unit_id"] for row in rows}) != len(rows):
        raise ValueError("survivor unit IDs must be unique")
    return rows


def _control(phase: str, kind: str) -> Dict[str, object]:
    return {
        "control_phase": phase, "control_type": kind, "unit_id": "",
        "variant_id": "", "replicate": "",
    }


def build_schedule(
    stage: int, seed: int, units: List[Dict[str, object]], prior_seed=None
) -> List[Dict[str, object]]:
    if stage not in (30, 60):
        raise ValueError("stage must be 30 or 60")
    if stage == 60 and prior_seed is None:
        raise ValueError("prior_seed is required for stage 60")
    if stage == 60 and seed == prior_seed:
        raise ValueError("stage 60 seed must be different from prior_seed")
    if stage == 30 and prior_seed is not None:
        raise ValueError("prior_seed is not accepted for stage 30")
    randomized = [dict(unit) for unit in units]
    random.Random(seed).shuffle(randomized)
    rows = [_control("pre", "blank"), _control("pre", "commercial")]
    for start in range(0, len(randomized), 12):
        rows.extend(randomized[start:start + 12])
        rows.append(_control("interleaved", "commercial"))
    rows.extend([_control("post", "blank"), _control("post", "commercial")])
    for sequence, row in enumerate(rows, start=1):
        row.setdefault("control_phase", "")
        row.setdefault("control_type", "")
        row.update({
            "sequence_id": f"S{stage}-{sequence:03d}", "stage": str(stage),
            "sequence": str(sequence), "flow_lpm": str(stage),
            "random_seed": str(seed),
            "prior_seed": "" if prior_seed is None else str(prior_seed),
        })
    return rows


def _write(handle, rows: Iterable[Dict[str, object]]) -> None:
    writer = csv.DictWriter(handle, fieldnames=HEADERS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


def write_schedule(destination: Path, rows: Iterable[Dict[str, object]]) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary_name = None
    try:
        with tempfile.NamedTemporaryFile(
            "w", newline="", encoding="utf-8", dir=destination.parent,
            prefix=f".{destination.name}.", suffix=".tmp", delete=False,
        ) as handle:
            temporary_name = handle.name
            _write(handle, rows)
        os.replace(temporary_name, destination)
    except BaseException:
        if temporary_name is not None:
            Path(temporary_name).unlink(missing_ok=True)
        raise


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate staged cartridge screening schedule")
    parser.add_argument("--stage", required=True, type=int, choices=(30, 60))
    parser.add_argument("--seed", required=True, type=int)
    parser.add_argument("--matrix", type=Path, default=DEFAULT_MATRIX)
    parser.add_argument("--survivors", type=Path)
    parser.add_argument("--prior-seed", type=int)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    if args.stage == 30:
        if args.survivors is not None:
            parser.error("--survivors is only valid for stage 60")
        if args.prior_seed is not None:
            parser.error("--prior-seed is not accepted for stage 30")
        units = load_stage30_units(args.matrix)
    else:
        if args.survivors is None:
            parser.error("--survivors is required for stage 60")
        if args.prior_seed is None:
            parser.error("--prior-seed is required for stage 60")
        if args.prior_seed == args.seed:
            parser.error("--prior-seed must be different from --seed")
        units = load_survivors(args.survivors)
    write_schedule(
        args.output, build_schedule(args.stage, args.seed, units, args.prior_seed)
    )


if __name__ == "__main__":
    main()
