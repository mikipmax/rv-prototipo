"""Read and normalize measurements acquired by the HME bench."""

import csv
from math import isfinite
from pathlib import Path
from typing import Dict, List, Union

from hme_bench.psychrometrics import absolute_humidity_mg_l


SampleValue = Union[float, str]
Sample = Dict[str, SampleValue]

REQUIRED_HEADERS = [
    "timestamp_s",
    "environment_id",
    "flow_lpm",
    "inlet_temp_c",
    "inlet_rh_percent",
    "inspired_temp_c",
    "inspired_rh_percent",
]
NUMERIC_FIELDS = [field for field in REQUIRED_HEADERS if field != "environment_id"]


def _numeric_value(raw_value: str, row_number: int, field: str) -> float:
    try:
        value = float(raw_value)
    except (TypeError, ValueError) as error:
        raise ValueError(
            f"fila {row_number}, campo {field}: valor numérico inválido"
        ) from error

    if not isfinite(value):
        raise ValueError(f"fila {row_number}, campo {field}: el valor debe ser finito")
    return value


def _absolute_humidity(
    temp_c: float, rh_percent: float, row_number: int, rh_field: str
) -> float:
    try:
        return absolute_humidity_mg_l(temp_c, rh_percent)
    except ValueError as error:
        raise ValueError(f"fila {row_number}, campo {rh_field}: {error}") from error


def read_samples(path: Path) -> List[Sample]:
    """Read a CSV run; a valid file containing only its header returns no samples."""
    samples: List[Sample] = []

    with path.open("r", encoding="utf-8", newline="") as csv_file:
        reader = csv.DictReader(csv_file, strict=True)
        if reader.fieldnames != REQUIRED_HEADERS:
            raise ValueError(
                "encabezado CSV inválido: se requieren exactamente "
                + ",".join(REQUIRED_HEADERS)
            )

        for row_number, row in enumerate(reader, start=2):
            if None in row:
                raise ValueError(f"fila {row_number}: contiene columnas adicionales")

            environment_id = row["environment_id"]
            if environment_id is None or not environment_id.strip():
                raise ValueError(
                    f"fila {row_number}, campo environment_id: no puede estar vacío"
                )

            sample: Sample = {"environment_id": environment_id}
            for field in NUMERIC_FIELDS:
                sample[field] = _numeric_value(row[field], row_number, field)

            inlet_temp = float(sample["inlet_temp_c"])
            inlet_rh = float(sample["inlet_rh_percent"])
            inspired_temp = float(sample["inspired_temp_c"])
            inspired_rh = float(sample["inspired_rh_percent"])
            sample["inlet_humidity_mg_l"] = _absolute_humidity(
                inlet_temp, inlet_rh, row_number, "inlet_rh_percent"
            )
            sample["inspired_humidity_mg_l"] = _absolute_humidity(
                inspired_temp, inspired_rh, row_number, "inspired_rh_percent"
            )
            samples.append(sample)

    return samples
