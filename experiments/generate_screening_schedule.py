import argparse
import csv
import hashlib
import os
import random
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT = SCRIPT_DIR.parent
sys.path.insert(0, str(ROOT / "src"))

from hme_bench.protocol import load_protocol
from hme_bench.screening import (
    read_screening_schedule,
    verify_finalized_session_artifact,
)

DEFAULT_MATRIX = SCRIPT_DIR / "cartridge_matrix.csv"
DEFAULT_OUTPUT = ROOT / "data/schedules/cartridge_screening.csv"
DEFAULT_PROTOCOL = ROOT / "configs/bench_protocol.json"
HEADERS = [
    "sequence_id", "stage", "sequence", "control_phase", "control_type",
    "unit_id", "variant_id", "replicate", "flow_lpm", "random_seed",
    "prior_seed", "prior_schedule_sha256",
]


@dataclass(frozen=True)
class PriorScheduleInfo:
    seed: int
    sha256: str
    units: Dict[str, tuple]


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
                "variant_id": row["variant_id"], "replicate": str(replicate),
            })
    return units


def validate_prior_schedule(path: Path) -> PriorScheduleInfo:
    entries = read_screening_schedule(path)
    if entries[0].stage != 30:
        raise ValueError("prior schedule must be verified stage30")
    units = {
        item.unit_id: (item.variant_id, item.replicate)
        for item in entries if item.unit_id
    }
    return PriorScheduleInfo(
        seed=entries[0].random_seed,
        sha256=entries[0].schedule_sha256,
        units=units,
    )


def load_verified_survivors(
    finalized_path: Path, prior_path: Path, protocol
) -> List[Dict[str, object]]:
    finalized = verify_finalized_session_artifact(
        finalized_path, prior_path, protocol
    )
    if finalized.stage != 30:
        raise ValueError("stage30 finalized artifact required")
    promoted = []
    for row in finalized.records:
        if not row["unit_id"]:
            continue
        if row["passed"] == "true" and row["session_valid"] == "true":
            promoted.append({
                "unit_id": row["unit_id"], "variant_id": row["variant_id"],
                "replicate": row["replicate"],
            })
    if len({item["unit_id"] for item in promoted}) != len(promoted):
        raise ValueError("verified finalized artifact has duplicate units")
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
        raise ValueError("verified prior schedule artifact required for stage60")
    if stage == 60 and seed == prior_schedule.seed:
        raise ValueError("stage60 seed must differ from prior schedule seed")
    if stage == 30 and prior_schedule is not None:
        raise ValueError("prior schedule not accepted for stage30")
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
            "prior_schedule_sha256": (
                "" if prior_schedule is None else prior_schedule.sha256
            ),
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
    parser = argparse.ArgumentParser(description="Generate replay-bound screening schedule")
    parser.add_argument("--stage", required=True, type=int, choices=(30, 60))
    parser.add_argument("--seed", required=True, type=int)
    parser.add_argument("--matrix", type=Path, default=DEFAULT_MATRIX)
    parser.add_argument("--prior-schedule", type=Path)
    parser.add_argument("--stage30-finalized", type=Path)
    parser.add_argument("--protocol", type=Path, default=DEFAULT_PROTOCOL)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    try:
        if args.stage == 30:
            if args.prior_schedule is not None or args.stage30_finalized is not None:
                parser.error("prior/finalized options are only valid for stage60")
            units = load_stage30_units(args.matrix)
            prior = None
        else:
            if args.prior_schedule is None:
                parser.error("--prior-schedule is required for stage60")
            if args.stage30_finalized is None:
                parser.error("--stage30-finalized is required for stage60")
            protocol = load_protocol(args.protocol)
            prior = validate_prior_schedule(args.prior_schedule)
            units = load_verified_survivors(
                args.stage30_finalized, args.prior_schedule, protocol
            )
        rows = build_schedule(args.stage, args.seed, units, prior)
        write_schedule(args.output, rows)
    except ValueError as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
