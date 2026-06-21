import json
from dataclasses import FrozenInstanceError, replace
from pathlib import Path

import pytest

from hme_bench.models import AcceptanceLimits, EnvironmentPoint, Protocol
from hme_bench.protocol import load_protocol, validate_approved_protocol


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
    assert protocol.environment_temp_tolerance_c == 0.5
    assert protocol.flow_tolerance_lpm == 0.5
    assert protocol.retention_reference_flow_lpm == 30.0
    assert protocol.max_aggregation_window_seconds == 3600.0
    assert protocol.retention_reference_window_seconds == 60.0
    assert protocol.flow_dp_source_rate_hz == 20.0
    assert protocol.co2_source_rate_hz == 10.0
    assert protocol.flow_dp_max_source_gap_seconds == 0.1
    assert protocol.co2_max_source_gap_seconds == 0.2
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
        ("duration_minutes", 240.9),
    ],
)
def test_rejects_changes_to_approved_flows_or_duration(tmp_path, field, value):
    payload = json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))
    payload[field] = value
    changed_path = tmp_path / "changed_protocol.json"
    changed_path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ValueError, match="approved flows and duration changed"):
        load_protocol(changed_path)

@pytest.mark.parametrize(
    "field",
    [
        "humidity_gain_mg_l",
        "max_pressure_pa_at_30_lpm",
        "max_pressure_pa_at_60_lpm",
        "max_co2_percent",
        "max_dead_space_ml",
        "min_retained_performance_percent",
    ],
)
def test_rejects_changes_to_approved_limits(tmp_path, field):
    payload = json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))
    payload["limits"][field] = 99
    changed_path = tmp_path / "changed_protocol.json"
    changed_path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ValueError, match="approved protocol changed at limits"):
        load_protocol(changed_path)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("id", "changed"),
        ("temp_c", 99),
        ("rh_min_percent", 99),
        ("rh_max_percent", 99),
        ("min_inspired_temp_c", 99),
    ],
)
def test_rejects_changes_to_approved_environment_fields(tmp_path, field, value):
    payload = json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))
    payload["environments"][0][field] = value
    changed_path = tmp_path / "changed_protocol.json"
    changed_path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ValueError, match="approved protocol changed at environments"):
        load_protocol(changed_path)


def test_rejects_changes_to_approved_environment_order(tmp_path):
    payload = json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))
    payload["environments"].reverse()
    changed_path = tmp_path / "changed_protocol.json"
    changed_path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ValueError, match="approved protocol changed at environments"):
        load_protocol(changed_path)


@pytest.mark.parametrize("flows", [["15", 30, 60], [True, 30, 60]])
def test_rejects_non_numeric_or_boolean_flows(tmp_path, flows):
    payload = json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))
    payload["flows_lpm"] = flows
    changed_path = tmp_path / "changed_protocol.json"
    changed_path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ValueError, match="approved flows and duration changed"):
        load_protocol(changed_path)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("environment_temp_tolerance_c", True),
        ("environment_temp_tolerance_c", float("nan")),
        ("environment_temp_tolerance_c", 0.6),
        ("flow_tolerance_lpm", "0.5"),
        ("flow_tolerance_lpm", float("inf")),
        ("retention_reference_flow_lpm", 15),
        ("max_aggregation_window_seconds", 3601),
        ("retention_reference_window_seconds", 61),
        ("flow_dp_source_rate_hz", 19),
        ("co2_source_rate_hz", 9),
        ("flow_dp_max_source_gap_seconds", 0.2),
        ("co2_max_source_gap_seconds", 0.3),
    ],
)
def test_rejects_invalid_or_changed_campaign_settings(tmp_path, field, value):
    payload = json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))
    payload[field] = value
    changed_path = tmp_path / "changed_protocol.json"
    changed_path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ValueError, match=f"approved protocol changed at {field}"):
        load_protocol(changed_path)


def test_protocol_constructor_remains_backward_compatible():
    loaded = load_protocol(PROTOCOL_PATH)
    legacy = Protocol(
        loaded.environments, loaded.flows_lpm, loaded.duration_minutes, loaded.limits
    )
    keyword_legacy = Protocol(
        environments=loaded.environments,
        flows_lpm=loaded.flows_lpm,
        duration_minutes=loaded.duration_minutes,
        limits=loaded.limits,
    )
    for protocol in (legacy, keyword_legacy):
        assert protocol.environment_temp_tolerance_c == 0.5
        assert protocol.flow_tolerance_lpm == 0.5
        assert protocol.retention_reference_flow_lpm == 30.0
        assert protocol.max_aggregation_window_seconds == 3600.0
        assert protocol.retention_reference_window_seconds == 60.0
        assert protocol.flow_dp_source_rate_hz == 20.0
        assert protocol.co2_source_rate_hz == 10.0
        assert protocol.flow_dp_max_source_gap_seconds == 0.1
        assert protocol.co2_max_source_gap_seconds == 0.2


@pytest.mark.parametrize(
    "mutator",
    [
        lambda p: replace(p, flows_lpm=(15.0, 60.0, 30.0)),
        lambda p: replace(p, duration_minutes=239),
        lambda p: replace(p, environment_temp_tolerance_c=0.6),
        lambda p: replace(p, flow_tolerance_lpm=0.6),
        lambda p: replace(p, retention_reference_flow_lpm=15.0),
        lambda p: replace(p, max_aggregation_window_seconds=3601.0),
        lambda p: replace(p, retention_reference_window_seconds=61.0),
        lambda p: replace(p, flow_dp_source_rate_hz=19.0),
        lambda p: replace(p, co2_source_rate_hz=9.0),
        lambda p: replace(p, flow_dp_max_source_gap_seconds=0.2),
        lambda p: replace(p, co2_max_source_gap_seconds=0.3),
        lambda p: replace(p, environments=(replace(p.environments[0], temp_c=21.0),) + p.environments[1:]),
        lambda p: replace(p, limits=replace(p.limits, max_co2_percent=5.0)),
    ],
)
def test_public_validator_rejects_direct_protocol_mutations(mutator):
    protocol = load_protocol(PROTOCOL_PATH)
    with pytest.raises(ValueError, match="approved protocol changed"):
        validate_approved_protocol(mutator(protocol))


def test_public_validator_accepts_approved_and_legacy_protocol():
    loaded = load_protocol(PROTOCOL_PATH)
    legacy = Protocol(loaded.environments, loaded.flows_lpm, loaded.duration_minutes, loaded.limits)
    validate_approved_protocol(loaded)
    validate_approved_protocol(legacy)
