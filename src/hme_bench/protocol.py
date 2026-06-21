import json
import math
from pathlib import Path

from hme_bench.models import AcceptanceLimits, EnvironmentPoint, Protocol


APPROVED_FLOWS_LPM = (15.0, 30.0, 60.0)
APPROVED_DURATION_MINUTES = 240
APPROVED_CAMPAIGN_SETTINGS = {
    "environment_temp_tolerance_c": 0.5,
    "flow_tolerance_lpm": 0.5,
    "retention_reference_flow_lpm": 30.0,
    "max_aggregation_window_seconds": 3600.0,
    "retention_reference_window_seconds": 60.0,
    "flow_dp_source_rate_hz": 20.0,
    "co2_source_rate_hz": 10.0,
    "flow_dp_max_source_gap_seconds": 0.1,
    "co2_max_source_gap_seconds": 0.2,
}
APPROVED_ENVIRONMENTS = (
    {
        "id": "control",
        "temp_c": 22.0,
        "rh_min_percent": 50.0,
        "rh_max_percent": 50.0,
        "min_inspired_temp_c": None,
    },
    {
        "id": "ac_22",
        "temp_c": 22.0,
        "rh_min_percent": 20.0,
        "rh_max_percent": 30.0,
        "min_inspired_temp_c": None,
    },
    {
        "id": "ac_16",
        "temp_c": 16.0,
        "rh_min_percent": 20.0,
        "rh_max_percent": 30.0,
        "min_inspired_temp_c": 20.0,
    },
    {
        "id": "cold_6",
        "temp_c": 6.0,
        "rh_min_percent": 20.0,
        "rh_max_percent": 80.0,
        "min_inspired_temp_c": 14.0,
    },
)
APPROVED_LIMITS = {
    "humidity_gain_mg_l": 5.0,
    "max_pressure_pa_at_30_lpm": 100.0,
    "max_pressure_pa_at_60_lpm": 200.0,
    "max_co2_percent": 1.0,
    "max_dead_space_ml": 50.0,
    "min_retained_performance_percent": 80.0,
}
APPROVED_TOP_LEVEL_KEYS = {
    "environments",
    "flows_lpm",
    "duration_minutes",
    "limits",
    *APPROVED_CAMPAIGN_SETTINGS,
}


def _is_real_number(value: object) -> bool:
    return type(value) in (int, float) and math.isfinite(value)


def _validate_approved_mapping(actual: object, expected: dict, path: str) -> None:
    if not isinstance(actual, dict) or set(actual) != set(expected):
        raise ValueError(f"approved protocol changed at {path}")

    for key, expected_value in expected.items():
        actual_value = actual[key]
        child_path = f"{path}.{key}"
        if _is_real_number(expected_value):
            if (
                not _is_real_number(actual_value)
                or float(actual_value) != float(expected_value)
            ):
                raise ValueError(f"approved protocol changed at {child_path}")
        elif type(actual_value) is not type(expected_value) or actual_value != expected_value:
            raise ValueError(f"approved protocol changed at {child_path}")


def _validate_approved_protocol(payload: object) -> None:
    if not isinstance(payload, dict) or set(payload) != APPROVED_TOP_LEVEL_KEYS:
        raise ValueError("approved protocol changed at root")

    for field, expected in APPROVED_CAMPAIGN_SETTINGS.items():
        actual = payload[field]
        if not _is_real_number(actual) or float(actual) != expected:
            raise ValueError(f"approved protocol changed at {field}")

    duration = payload["duration_minutes"]
    flows = payload["flows_lpm"]
    if (
        type(duration) is not int
        or duration != APPROVED_DURATION_MINUTES
        or not isinstance(flows, list)
        or len(flows) != len(APPROVED_FLOWS_LPM)
        or any(
            not _is_real_number(actual) or float(actual) != expected
            for actual, expected in zip(flows, APPROVED_FLOWS_LPM)
        )
    ):
        raise ValueError("approved flows and duration changed")

    environments = payload["environments"]
    if (
        not isinstance(environments, list)
        or len(environments) != len(APPROVED_ENVIRONMENTS)
    ):
        raise ValueError("approved protocol changed at environments")
    for index, (actual, expected) in enumerate(
        zip(environments, APPROVED_ENVIRONMENTS)
    ):
        _validate_approved_mapping(actual, expected, f"environments[{index}]")

    _validate_approved_mapping(payload["limits"], APPROVED_LIMITS, "limits")



def validate_approved_protocol(protocol: Protocol) -> None:
    """Reject any in-memory protocol that differs from the approved baseline."""
    if type(protocol) is not Protocol:
        raise ValueError("approved protocol changed at root")
    if type(protocol.environments) is not tuple or any(
        type(environment) is not EnvironmentPoint for environment in protocol.environments
    ):
        raise ValueError("approved protocol changed at environments")
    if type(protocol.flows_lpm) is not tuple or type(protocol.limits) is not AcceptanceLimits:
        raise ValueError("approved protocol changed at root")
    payload = {
        "environments": [
            {
                "id": environment.id,
                "temp_c": environment.temp_c,
                "rh_min_percent": environment.rh_min_percent,
                "rh_max_percent": environment.rh_max_percent,
                "min_inspired_temp_c": environment.min_inspired_temp_c,
            }
            for environment in protocol.environments
        ],
        "flows_lpm": list(protocol.flows_lpm),
        "duration_minutes": protocol.duration_minutes,
        "limits": {
            "humidity_gain_mg_l": protocol.limits.humidity_gain_mg_l,
            "max_pressure_pa_at_30_lpm": protocol.limits.max_pressure_pa_at_30_lpm,
            "max_pressure_pa_at_60_lpm": protocol.limits.max_pressure_pa_at_60_lpm,
            "max_co2_percent": protocol.limits.max_co2_percent,
            "max_dead_space_ml": protocol.limits.max_dead_space_ml,
            "min_retained_performance_percent": protocol.limits.min_retained_performance_percent,
        },
        "environment_temp_tolerance_c": protocol.environment_temp_tolerance_c,
        "flow_tolerance_lpm": protocol.flow_tolerance_lpm,
        "retention_reference_flow_lpm": protocol.retention_reference_flow_lpm,
        "max_aggregation_window_seconds": protocol.max_aggregation_window_seconds,
        "retention_reference_window_seconds": protocol.retention_reference_window_seconds,
        "flow_dp_source_rate_hz": protocol.flow_dp_source_rate_hz,
        "co2_source_rate_hz": protocol.co2_source_rate_hz,
        "flow_dp_max_source_gap_seconds": protocol.flow_dp_max_source_gap_seconds,
        "co2_max_source_gap_seconds": protocol.co2_max_source_gap_seconds,
    }
    try:
        _validate_approved_protocol(payload)
    except ValueError as error:
        raise ValueError(f"approved protocol changed: {error}") from error


def load_protocol(path: Path) -> Protocol:
    payload = json.loads(path.read_text(encoding="utf-8"))
    _validate_approved_protocol(payload)

    environments = tuple(
        EnvironmentPoint(
            id=environment["id"],
            temp_c=float(environment["temp_c"]),
            rh_min_percent=float(environment["rh_min_percent"]),
            rh_max_percent=float(environment["rh_max_percent"]),
            min_inspired_temp_c=(
                None
                if environment["min_inspired_temp_c"] is None
                else float(environment["min_inspired_temp_c"])
            ),
        )
        for environment in payload["environments"]
    )
    limits = AcceptanceLimits(
        **{key: float(value) for key, value in payload["limits"].items()}
    )

    protocol = Protocol(
        environments=environments,
        flows_lpm=tuple(float(flow) for flow in payload["flows_lpm"]),
        duration_minutes=payload["duration_minutes"],
        limits=limits,
        environment_temp_tolerance_c=float(payload["environment_temp_tolerance_c"]),
        flow_tolerance_lpm=float(payload["flow_tolerance_lpm"]),
        retention_reference_flow_lpm=float(payload["retention_reference_flow_lpm"]),
        max_aggregation_window_seconds=float(payload["max_aggregation_window_seconds"]),
        retention_reference_window_seconds=float(payload["retention_reference_window_seconds"]),
        flow_dp_source_rate_hz=float(payload["flow_dp_source_rate_hz"]),
        co2_source_rate_hz=float(payload["co2_source_rate_hz"]),
        flow_dp_max_source_gap_seconds=float(payload["flow_dp_max_source_gap_seconds"]),
        co2_max_source_gap_seconds=float(payload["co2_max_source_gap_seconds"]),
    )
    validate_approved_protocol(protocol)
    return protocol
