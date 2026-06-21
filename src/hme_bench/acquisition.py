"""Read and normalize measurements acquired by the HME bench."""

import csv
from math import isfinite
from pathlib import Path
from typing import Dict, Iterator, List, Optional, Union

from hme_bench.models import CampaignMeasurement
from hme_bench.psychrometrics import absolute_humidity_mg_l, humidity_gain_mg_l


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


def _numeric_value(raw_value: Optional[str], row_number: int, field: str) -> float:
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
        value = absolute_humidity_mg_l(temp_c, rh_percent)
    except (ArithmeticError, ValueError) as error:
        raise ValueError(f"fila {row_number}, campo {rh_field}: {error}") from error
    if not isfinite(value):
        raise ValueError(
            f"fila {row_number}, campo {rh_field}: humedad absoluta no finita"
        )
    return value


def _validate_temperature(value: float, row_number: int, field: str) -> None:
    if not -20.0 <= value <= 50.0:
        raise ValueError(
            f"fila {row_number}, campo {field}: debe estar entre -20 y 50 C"
        )


def _csv_rows(reader: csv.DictReader) -> Iterator[Dict[str, Optional[str]]]:
    try:
        yield from reader
    except csv.Error as error:
        raise ValueError(
            f"CSV invalido cerca de la linea {reader.line_num}: {error}"
        ) from error


def read_samples(path: Path) -> List[Sample]:
    """Read a CSV run; a valid file containing only its header returns no samples."""
    samples: List[Sample] = []

    with path.open("r", encoding="utf-8-sig", newline="") as csv_file:
        reader = csv.DictReader(csv_file, strict=True)
        try:
            fieldnames = reader.fieldnames
        except csv.Error as error:
            raise ValueError(
                f"CSV invalido cerca de la linea {reader.line_num}: {error}"
            ) from error
        if fieldnames != REQUIRED_HEADERS:
            raise ValueError(
                "encabezado CSV inválido: se requieren exactamente "
                + ",".join(REQUIRED_HEADERS)
            )

        for row_number, row in enumerate(_csv_rows(reader), start=2):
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
            _validate_temperature(inlet_temp, row_number, "inlet_temp_c")
            _validate_temperature(inspired_temp, row_number, "inspired_temp_c")
            sample["inlet_humidity_mg_l"] = _absolute_humidity(
                inlet_temp, inlet_rh, row_number, "inlet_rh_percent"
            )
            sample["inspired_humidity_mg_l"] = _absolute_humidity(
                inspired_temp, inspired_rh, row_number, "inspired_rh_percent"
            )
            samples.append(sample)

    return samples


CAMPAIGN_HEADERS = [
    "timestamp_s",
    "window_start_s",
    "window_end_s",
    "flow_dp_source_sample_count",
    "co2_source_sample_count",
    "flow_dp_max_source_gap_s",
    "co2_max_source_gap_s",
    "environment_id",
    "flow_lpm",
    "inlet_temp_c",
    "inlet_rh_percent",
    "inspired_temp_c",
    "inspired_rh_percent",
    "pressure_drop_pa",
    "inspired_co2_percent",
    "dead_space_ml",
    "droplets_detected",
    "particles_above_control",
]
CAMPAIGN_NUMERIC_FIELDS = [
    field for field in CAMPAIGN_HEADERS
    if field not in {"flow_dp_source_sample_count", "co2_source_sample_count", "environment_id", "droplets_detected", "particles_above_control"}
]


def _integer_value(raw_value: Optional[str], row_number: int, field: str) -> int:
    if type(raw_value) is not str or not raw_value.isdigit():
        raise ValueError(f"fila {row_number}, campo {field}: se requiere entero")
    return int(raw_value)


def _boolean_value(raw_value: Optional[str], row_number: int, field: str) -> bool:
    if type(raw_value) is not str or raw_value.lower() not in {"true", "false"}:
        raise ValueError(
            f"fila {row_number}, campo {field}: se requiere true o false"
        )
    return raw_value.lower() == "true"


def read_campaign_measurements(path: Path) -> tuple[CampaignMeasurement, ...]:
    """Read a calibrated full-campaign CSV into immutable typed measurements."""
    measurements = []
    with path.open("r", encoding="utf-8-sig", newline="") as csv_file:
        reader = csv.DictReader(csv_file, strict=True)
        try:
            fieldnames = reader.fieldnames
        except csv.Error as error:
            raise ValueError(
                f"CSV invalido cerca de la linea {reader.line_num}: {error}"
            ) from error
        if fieldnames != CAMPAIGN_HEADERS:
            raise ValueError(
                "encabezado CSV invalido: se requieren exactamente "
                + ",".join(CAMPAIGN_HEADERS)
            )

        for row_number, row in enumerate(_csv_rows(reader), start=2):
            if None in row:
                raise ValueError(f"fila {row_number}: contiene columnas adicionales")
            environment_id = row["environment_id"]
            if environment_id is None or not environment_id.strip():
                raise ValueError(
                    f"fila {row_number}, campo environment_id: no puede estar vacio"
                )
            values = {
                field: _numeric_value(row[field], row_number, field)
                for field in CAMPAIGN_NUMERIC_FIELDS
            }
            for gap_field in ("flow_dp_max_source_gap_s", "co2_max_source_gap_s"):
                if values[gap_field] < 0:
                    raise ValueError(
                        f"fila {row_number}, campo {gap_field}: debe ser >= 0"
                    )
            _validate_temperature(values["inlet_temp_c"], row_number, "inlet_temp_c")
            _validate_temperature(
                values["inspired_temp_c"], row_number, "inspired_temp_c"
            )
            inlet_humidity = _absolute_humidity(
                values["inlet_temp_c"],
                values["inlet_rh_percent"],
                row_number,
                "inlet_rh_percent",
            )
            inspired_humidity = _absolute_humidity(
                values["inspired_temp_c"],
                values["inspired_rh_percent"],
                row_number,
                "inspired_rh_percent",
            )
            measurements.append(
                CampaignMeasurement(
                    timestamp_s=values["timestamp_s"],
                    window_start_s=values["window_start_s"],
                    window_end_s=values["window_end_s"],
                    flow_dp_source_sample_count=_integer_value(
                        row["flow_dp_source_sample_count"], row_number,
                        "flow_dp_source_sample_count"
                    ),
                    co2_source_sample_count=_integer_value(
                        row["co2_source_sample_count"], row_number,
                        "co2_source_sample_count"
                    ),
                    flow_dp_max_source_gap_s=values["flow_dp_max_source_gap_s"],
                    co2_max_source_gap_s=values["co2_max_source_gap_s"],
                    environment_id=environment_id,
                    flow_lpm=values["flow_lpm"],
                    inlet_temp_c=values["inlet_temp_c"],
                    inlet_rh_percent=values["inlet_rh_percent"],
                    inspired_temp_c=values["inspired_temp_c"],
                    inspired_rh_percent=values["inspired_rh_percent"],
                    pressure_drop_pa=values["pressure_drop_pa"],
                    inspired_co2_percent=values["inspired_co2_percent"],
                    dead_space_ml=values["dead_space_ml"],
                    droplets_detected=_boolean_value(
                        row["droplets_detected"], row_number, "droplets_detected"
                    ),
                    particles_above_control=_boolean_value(
                        row["particles_above_control"],
                        row_number,
                        "particles_above_control",
                    ),
                    inlet_humidity_mg_l=inlet_humidity,
                    inspired_humidity_mg_l=inspired_humidity,
                    humidity_gain_mg_l=humidity_gain_mg_l(
                        inlet_humidity, inspired_humidity
                    ),
                )
            )
    return tuple(measurements)
