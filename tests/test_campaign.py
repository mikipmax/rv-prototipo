from dataclasses import replace
from pathlib import Path

import pytest

from hme_bench.acquisition import read_campaign_measurements
from hme_bench.campaign import evaluate_campaign, evaluate_environment_run, to_bench_sample
from hme_bench.protocol import load_protocol
from hme_bench.psychrometrics import absolute_humidity_mg_l

FIXTURE = Path(__file__).parent / "fixtures" / "sample_campaign.csv"
PROTOCOL = load_protocol(Path("configs/bench_protocol.json"))

def measurements():
    return read_campaign_measurements(FIXTURE)

def replace_one(items, predicate, **changes):
    changed = False
    result = []
    for item in items:
        if not changed and predicate(item):
            item = replace(item, **changes)
            changed = True
        result.append(item)
    assert changed
    return tuple(result)

def replace_channels(item, **changes):
    changed = replace(item, **changes)
    inlet = absolute_humidity_mg_l(changed.inlet_temp_c, changed.inlet_rh_percent)
    inspired = absolute_humidity_mg_l(changed.inspired_temp_c, changed.inspired_rh_percent)
    return replace(
        changed,
        inlet_humidity_mg_l=inlet,
        inspired_humidity_mg_l=inspired,
        humidity_gain_mg_l=inspired - inlet,
    )


def replace_one_channels(items, predicate, **changes):
    changed = False
    result = []
    for item in items:
        if not changed and predicate(item):
            item = replace_channels(item, **changes)
            changed = True
        result.append(item)
    assert changed
    return tuple(result)


def test_complete_calibrated_campaign_passes_end_to_end():
    result = evaluate_campaign(measurements(), PROTOCOL)
    assert result.passed
    assert result.failures == ()
    assert tuple(run.environment_id for run in result.runs) == ("control", "ac_22", "ac_16", "cold_6")
    assert all(run.duration_seconds == 14400 for run in result.runs)
    assert all(run.retained_performance_percent == pytest.approx(100) for run in result.runs)
    assert all(len(run.sample_results) == 6 for run in result.runs)


def test_public_single_environment_gate_matches_campaign_run():
    items = tuple(item for item in measurements() if item.environment_id == "ac_16")
    direct = evaluate_environment_run(items, PROTOCOL, "ac_16")
    campaign = evaluate_campaign(measurements(), PROTOCOL)
    assert direct == next(run for run in campaign.runs if run.environment_id == "ac_16")


def test_single_environment_gate_rejects_mixed_or_wrong_environment():
    items = tuple(item for item in measurements() if item.environment_id == "ac_16")
    with pytest.raises(ValueError, match="environment_id"):
        evaluate_environment_run(items, PROTOCOL, "cold_6")

def test_adapter_maps_measurement_and_calculated_values():
    measurement = measurements()[0]
    sample = to_bench_sample(measurement, target_flow=30.0, retention=91.0)
    assert sample.environment_id == measurement.environment_id
    assert sample.flow_lpm == 30.0
    assert sample.humidity_gain_mg_l == pytest.approx(measurement.humidity_gain_mg_l)
    tampered = replace(measurement, humidity_gain_mg_l=999)
    safe_sample = to_bench_sample(tampered, target_flow=30.0, retention=91.0)
    assert safe_sample.humidity_gain_mg_l == pytest.approx(measurement.humidity_gain_mg_l)
    assert sample.retained_performance_percent == 91.0

@pytest.mark.parametrize("environment_id", ["control", "extra"])
def test_requires_exact_approved_environments(environment_id):
    items = measurements()
    if environment_id == "control":
        items = tuple(item for item in items if item.environment_id != environment_id)
    else:
        items += (replace(items[0], environment_id=environment_id, timestamp_s=20000),)
    with pytest.raises(ValueError, match="ambientes"):
        evaluate_campaign(items, PROTOCOL)

@pytest.mark.parametrize(("changes", "message"), [({"inlet_temp_c": 16.6}, "temperatura"), ({"inlet_rh_percent": 31}, "humedad relativa")])
def test_rejects_mislabeled_environment_conditions(changes, message):
    items = replace_one_channels(measurements(), lambda item: item.environment_id == "ac_16", **changes)
    with pytest.raises(ValueError, match=message):
        evaluate_campaign(items, PROTOCOL)

def test_requires_strictly_increasing_timestamps_per_environment():
    items = replace_one(measurements(), lambda item: item.environment_id == "ac_16" and item.timestamp_s == 3660, timestamp_s=60)
    with pytest.raises(ValueError, match="timestamps"):
        evaluate_campaign(items, PROTOCOL)

def test_rejects_flow_outside_snap_tolerance():
    items = replace_one(measurements(), lambda item: item.environment_id == "ac_16", flow_lpm=30.51)
    with pytest.raises(ValueError, match="flujo"):
        evaluate_campaign(items, PROTOCOL)

def test_requires_each_target_flow_in_each_run():
    items = tuple(replace(item, flow_lpm=30) if item.environment_id == "ac_16" and item.flow_lpm == 15 else item for item in measurements())
    with pytest.raises(ValueError, match="cobertura.*15"):
        evaluate_campaign(items, PROTOCOL)

def test_requires_four_hour_reference_flow_duration():
    items = tuple(
        replace(item, window_end_s=14337, timestamp_s=14337) if item.environment_id == "ac_16" and item.timestamp_s == 14340
        else replace(item, window_start_s=14337, window_end_s=14397, timestamp_s=14397) if item.environment_id == "ac_16" and item.timestamp_s == 14400
        else item for item in measurements()
    )
    with pytest.raises(ValueError, match="duracion"):
        evaluate_campaign(items, PROTOCOL)

def test_requires_positive_initial_reference_gain():
    items = measurements()
    first = next(item for item in items if item.environment_id == "ac_16")
    items = replace_one_channels(items, lambda item: item is first, inspired_temp_c=first.inlet_temp_c, inspired_rh_percent=first.inlet_rh_percent)
    with pytest.raises(ValueError, match="ganancia inicial"):
        evaluate_campaign(items, PROTOCOL)

def test_retention_above_one_hundred_is_valid_and_can_pass():
    items = measurements()
    final = next(item for item in items if item.environment_id == "ac_16" and item.timestamp_s == 14400)
    items = replace_one_channels(items, lambda item: item is final, inspired_rh_percent=final.inspired_rh_percent + 1)
    result = evaluate_campaign(items, PROTOCOL)
    run = next(run for run in result.runs if run.environment_id == "ac_16")
    assert run.retained_performance_percent > 100
    assert result.passed


def test_negative_retention_is_a_contextual_criterion_failure():
    items = measurements()
    final = next(item for item in items if item.environment_id == "ac_16" and item.timestamp_s == 14400)
    negative_gain = -1.0
    items = replace_one_channels(items, lambda item: item is final, inspired_rh_percent=0)
    result = evaluate_campaign(items, PROTOCOL)
    run = next(run for run in result.runs if run.environment_id == "ac_16")
    assert run.retained_performance_percent < 0
    assert result.passed is False
    assert "ac_16:retention" in result.failures
    assert sum(failure.endswith(":retention") for failure in result.failures) == 1
    assert all("retention" not in sample.failures for sample in run.sample_results)


@pytest.mark.parametrize(("changes", "code"), [({"pressure_drop_pa": 100}, "pressure"), ({"inspired_co2_percent": 1}, "co2")])
def test_real_criterion_failure_returns_contextual_failed_result(changes, code):
    items = replace_one(measurements(), lambda item: item.environment_id == "ac_16" and item.flow_lpm == 30, **changes)
    result = evaluate_campaign(items, PROTOCOL)
    assert result.passed is False
    assert any(f"ac_16@60:{code}" == failure for failure in result.failures)
    ac_run = next(run for run in result.runs if run.environment_id == "ac_16")
    assert f"ac_16@60:{code}" in ac_run.failures

def test_retention_is_calculated_from_reference_measurements():
    items = measurements()
    final = next(item for item in items if item.environment_id == "ac_16" and item.timestamp_s == 14400)
    initial = next(item for item in items if item.environment_id == "ac_16" and item.timestamp_s == 60)
    new_gain = initial.humidity_gain_mg_l * 0.9
    target_ah = final.inlet_humidity_mg_l + new_gain
    saturation_ah = absolute_humidity_mg_l(final.inspired_temp_c, 100)
    target_rh = target_ah / saturation_ah * 100
    items = replace_one_channels(items, lambda item: item is final, inspired_rh_percent=target_rh)
    result = evaluate_campaign(items, PROTOCOL)
    run = next(run for run in result.runs if run.environment_id == "ac_16")
    assert run.retained_performance_percent == pytest.approx(90)


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"timestamp_s": float("nan")}, "timestamp_s"),
        ({"flow_lpm": float("nan")}, "flow_lpm"),
        ({"inlet_humidity_mg_l": float("nan")}, "inlet_humidity_mg_l"),
        ({"pressure_drop_pa": -1}, "pressure_drop_pa"),
        ({"droplets_detected": 0}, "droplets_detected"),
    ],
)
def test_campaign_revalidates_direct_measurements(changes, field):
    items = replace_one(measurements(), lambda item: item.environment_id == "ac_16", **changes)
    with pytest.raises(ValueError, match=field):
        evaluate_campaign(items, PROTOCOL)


@pytest.mark.parametrize(
    "changes",
    [
        {"inlet_humidity_mg_l": 99},
        {"inspired_humidity_mg_l": 99},
        {"humidity_gain_mg_l": 99},
    ],
)
def test_campaign_rejects_tampered_humidity_cache(changes):
    items = replace_one(measurements(), lambda item: item.environment_id == "ac_16", **changes)
    with pytest.raises(ValueError, match="humedad.*inconsistente"):
        evaluate_campaign(items, PROTOCOL)


@pytest.mark.parametrize(
    ("predicate", "changes", "message"),
    [
        (lambda item: item.timestamp_s == 60, {"window_start_s": 0.1}, "iniciar en 0"),
        (lambda item: item.timestamp_s == 3660, {"window_start_s": 61}, "continuas"),
        (lambda item: item.timestamp_s == 60, {"window_end_s": 61, "flow_dp_source_sample_count": 1220, "co2_source_sample_count": 610}, "continuas"),
        (lambda item: item.timestamp_s == 3660, {"co2_source_sample_count": 599}, "conteo CO2"),
        (lambda item: item.timestamp_s == 60, {"timestamp_s": 61}, "timestamp fuera"),
        (lambda item: item.timestamp_s == 60, {"window_end_s": 0}, "inicio < fin"),
    ],
)
def test_campaign_requires_continuous_ten_hz_windows(predicate, changes, message):
    items = replace_one(
        measurements(),
        lambda item: item.environment_id == "ac_16" and predicate(item),
        **changes,
    )
    with pytest.raises(ValueError, match=message):
        evaluate_campaign(items, PROTOCOL)


def test_campaign_runs_follow_protocol_order_not_input_order():
    items = measurements()
    reordered = tuple(item for environment in ("cold_6", "ac_16", "ac_22", "control") for item in items if item.environment_id == environment)
    result = evaluate_campaign(reordered, PROTOCOL)
    assert tuple(run.environment_id for run in result.runs) == tuple(
        environment.id for environment in PROTOCOL.environments
    )


def test_retention_reference_must_anchor_first_and_last_windows():
    items = measurements()
    pattern = {60: 30, 3660: 30, 7260: 15, 10860: 60, 14340: 15, 14400: 60}
    changed = tuple(
        replace(item, flow_lpm=pattern[item.timestamp_s])
        if item.environment_id == "ac_16" else item
        for item in items
    )
    with pytest.raises(ValueError, match="referencia.*primera.*ultima"):
        evaluate_campaign(changed, PROTOCOL)


def test_campaign_rejects_directly_mutated_protocol():
    mutated_limits = replace(PROTOCOL.limits, max_co2_percent=5.0)
    mutated = replace(PROTOCOL, limits=mutated_limits)
    with pytest.raises(ValueError, match="approved protocol changed"):
        evaluate_campaign(measurements(), mutated)


def test_rejects_aggregation_window_over_one_hour():
    items = replace_one(
        measurements(),
        lambda item: item.environment_id == "ac_16" and item.timestamp_s == 3660,
        window_end_s=3661,
    )
    with pytest.raises(ValueError, match="3600"):
        evaluate_campaign(items, PROTOCOL)


@pytest.mark.parametrize("edge", ["first", "last"])
def test_retention_reference_windows_must_be_exactly_sixty_seconds(edge):
    items = measurements()
    if edge == "first":
        items = tuple(
            replace(item, window_end_s=59, timestamp_s=59) if item.environment_id == "ac_16" and item.timestamp_s == 60
            else replace(item, window_start_s=59) if item.environment_id == "ac_16" and item.timestamp_s == 3660
            else item for item in items
        )
    else:
        items = tuple(
            replace(item, window_end_s=14339, timestamp_s=14339) if item.environment_id == "ac_16" and item.timestamp_s == 14340
            else replace(item, window_start_s=14339, flow_dp_source_sample_count=1220, co2_source_sample_count=610) if item.environment_id == "ac_16" and item.timestamp_s == 14400
            else item for item in items
        )
    with pytest.raises(ValueError, match="60"):
        evaluate_campaign(items, PROTOCOL)


@pytest.mark.parametrize("gap", [0.2001, -0.1, float("nan")])
def test_campaign_rejects_invalid_or_excessive_source_gap(gap):
    items = replace_one(
        measurements(), lambda item: item.environment_id == "ac_16", co2_max_source_gap_s=gap
    )
    with pytest.raises(ValueError, match="co2_max_source_gap_s|hueco CO2"):
        evaluate_campaign(items, PROTOCOL)


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("flow_dp_source_sample_count", 1199, "FLOW/DP"),
        ("co2_source_sample_count", 599, "CO2"),
        ("flow_dp_max_source_gap_s", 0.1001, "FLOW/DP"),
        ("co2_max_source_gap_s", 0.2001, "CO2"),
        ("flow_dp_max_source_gap_s", float("nan"), "flow_dp_max_source_gap_s"),
    ],
)
def test_campaign_validates_each_source_channel(field, value, message):
    items = replace_one(measurements(), lambda item: item.environment_id == "ac_16", **{field: value})
    with pytest.raises(ValueError, match=message):
        evaluate_campaign(items, PROTOCOL)
