import argparse
import csv
import hashlib
import os
import random
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT = SCRIPT_DIR.parent
DEFAULT_MATRIX = SCRIPT_DIR / "cartridge_matrix.csv"
DEFAULT_OUTPUT = ROOT / "data/schedules/cartridge_screening.csv"
HEADERS = [
    "sequence_id", "stage", "sequence", "control_phase", "control_type",
    "unit_id", "variant_id", "replicate", "flow_lpm", "random_seed",
    "prior_seed", "prior_schedule_sha256",
]
SURVIVOR_HEADERS = [
    "unit_id", "variant_id", "replicate", "passed", "run_valid",
    "session_valid", "stage30_schedule_sha256",
]


@dataclass(frozen=True)
class PriorScheduleInfo:
    seed: int
    sha256: str
    units: Dict[str, tuple]


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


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


def validate_prior_schedule(path: Path) -> PriorScheduleInfo:
    digest = _sha256(path)
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != HEADERS:
            raise ValueError("prior schedule has invalid exact headers")
        rows = list(reader)
    if not rows:
        raise ValueError("prior schedule is empty")
    if {row["stage"] for row in rows} != {"30"}:
        raise ValueError("prior schedule must contain only stage 30 rows")
    seeds = {row["random_seed"] for row in rows}
    if len(seeds) != 1:
        raise ValueError("prior schedule must contain one random seed")
    try:
        seed = int(next(iter(seeds)))
    except ValueError as error:
        raise ValueError("prior schedule seed must be an integer") from error
    if any(row["prior_seed"] or row["prior_schedule_sha256"] for row in rows):
        raise ValueError("stage 30 prior schedule fields must be empty")
    if [row["sequence"] for row in rows] != [str(index) for index in range(1, len(rows) + 1)]:
        raise ValueError("prior schedule sequence is invalid")
    if len({row["sequence_id"] for row in rows}) != len(rows):
        raise ValueError("prior schedule sequence IDs must be unique")
    units = {}
    for row in rows:
        if not row["unit_id"]:
            continue
        if row["unit_id"] in units:
            raise ValueError("prior schedule unit IDs must be unique")
        units[row["unit_id"]] = (row["variant_id"], row["replicate"])
    return PriorScheduleInfo(seed=seed, sha256=digest, units=units)


def load_survivors(path: Path, prior: PriorScheduleInfo) -> List[Dict[str, object]]:
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != SURVIVOR_HEADERS:
            raise ValueError("survivors CSV has invalid exact headers")
        rows = list(reader)
    promoted = []
    for row_number, row in enumerate(rows, start=2):
        for field in ("passed", "run_valid", "session_valid"):
            if row[field] not in {"true", "false"}:
                raise ValueError(f"survivors row {row_number} {field} must be exact true/false")
        if row["stage30_schedule_sha256"] != prior.sha256:
            raise ValueError("survivor stage30 schedule SHA-256 mismatch")
        expected = prior.units.get(row["unit_id"])
        if expected != (row["variant_id"], row["replicate"]):
            raise ValueError("survivor unit is not bound to prior stage30 schedule")
        if all(row[field] == "true" for field in ("passed", "run_valid", "session_valid")):
            promoted.append({
                "unit_id": row["unit_id"], "variant_id": row["variant_id"],
                "replicate": row["replicate"],
            })
    if len({row["unit_id"] for row in promoted}) != len(promoted):
        raise ValueError("promoted survivor unit IDs must be unique")
    return promoted


def _control(phase: str, kind: str) -> Dict[str, object]:
    return {
        "control_phase": phase, "control_type": kind, "unit_id": "",
        "variant_id": "", "replicate": "",
    }


def build_schedule(
    stage: int, seed: int, units: List[Dict[str, object]],
    prior_schedule: Optional[PriorScheduleInfo] = None,
) -> List[Dict[str, object]]:
    if stage not in (30, 60):
        raise ValueError("stage must be 30 or 60")
    if stage == 60 and prior_schedule is None:
        raise ValueError("validated prior_schedule artifact is required for stage 60")
    if stage == 60 and seed == prior_schedule.seed:
        raise ValueError("stage 60 seed must be different from prior schedule seed")
    if stage == 30 and prior_schedule is not None:
        raise ValueError("prior_schedule is not accepted for stage 30")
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
            "prior_seed": "" if prior_schedule is None else str(prior_schedule.seed),
            "prior_schedule_sha256": "" if prior_schedule is None else prior_schedule.sha256,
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
    parser.add_argument("--prior-schedule", type=Path)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    if args.stage == 30:
        if args.survivors is not None or args.prior_schedule is not None:
            parser.error("--survivors/--prior-schedule are only valid for stage 60")
        units = load_stage30_units(args.matrix)
        prior = None
    else:
        if args.survivors is None:
            parser.error("--survivors is required for stage 60")
        if args.prior_schedule is None:
            parser.error("--prior-schedule is required for stage 60")
        try:
            prior = validate_prior_schedule(args.prior_schedule)
            units = load_survivors(args.survivors, prior)
            rows = build_schedule(args.stage, args.seed, units, prior)
        except ValueError as error:
            parser.error(str(error))
        write_schedule(args.output, rows)
        return
    write_schedule(args.output, build_schedule(args.stage, args.seed, units, prior))


if __name__ == "__main__":
    main()
