import json
from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from hme_bench.models import AcceptanceLimits, EnvironmentPoint
from hme_bench.protocol import load_protocol


PROTOCOL_PATH = Path("configs/bench_protocol.json")


def test_loads_approved_protocol():
    protocol = load_protocol(PROTOCOL_PATH)

    assert protocol.environments == (
        EnvironmentPoint("control", 22.0, 50.0, 50.0, None),
        EnvironmentPoint("ac_22", 22.0, 20.0, 30.0, None),
        EnvironmentPoint("ac_16", 16.0, 20.0, 30.0, 20.0),
        EnvironmentPoint("cold_6", 6.0, 20.0, 80.0, 14.0),
    )
    assert protocol.flows_lpm == (15.0, 30.0, 60.0)
    assert protocol.duration_minutes == 240
    assert protocol.limits == AcceptanceLimits(
        humidity_gain_mg_l=5.0,
        max_pressure_pa_at_30_lpm=100.0,
        max_pressure_pa_at_60_lpm=200.0,
        max_co2_percent=1.0,
        max_dead_space_ml=50.0,
        min_retained_performance_percent=80.0,
    )


def test_protocol_models_are_frozen():
    protocol = load_protocol(PROTOCOL_PATH)

    with pytest.raises(FrozenInstanceError):
        protocol.duration_minutes = 120


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("flows_lpm", [15, 30]),
        ("duration_minutes", 120),
    ],
)
def test_rejects_changes_to_approved_flows_or_duration(tmp_path, field, value):
    payload = json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))
    payload[field] = value
    changed_path = tmp_path / "changed_protocol.json"
    changed_path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ValueError, match="approved flows and duration changed"):
        load_protocol(changed_path)
