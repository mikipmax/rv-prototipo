import json
from pathlib import Path

from hme_bench.models import AcceptanceLimits, EnvironmentPoint, Protocol


APPROVED_FLOWS_LPM = (15.0, 30.0, 60.0)
APPROVED_DURATION_MINUTES = 240


def load_protocol(path: Path) -> Protocol:
    payload = json.loads(path.read_text(encoding="utf-8"))
    flows_lpm = tuple(float(flow) for flow in payload["flows_lpm"])
    duration_minutes = int(payload["duration_minutes"])

    if (
        flows_lpm != APPROVED_FLOWS_LPM
        or duration_minutes != APPROVED_DURATION_MINUTES
    ):
        raise ValueError("approved flows and duration changed")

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

    return Protocol(
        environments=environments,
        flows_lpm=flows_lpm,
        duration_minutes=duration_minutes,
        limits=limits,
    )
