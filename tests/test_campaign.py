from dataclasses import replace
from pathlib import Path

import pytest

from hme_bench.acquisition import read_campaign_measurements
from hme_bench.campaign import evaluate_campaign, to_bench_sample
from hme_bench.protocol import load_protocol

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

def test_complete_calibrated_campaign_passes_end_to_end():
    result = evaluate_campaign(measurements(), PROTOCOL)
    assert result.passed
    assert result.failures == ()
    assert tuple(run.environment_id for run in result.runs) == ("control", "ac_22", "ac_16", "cold_6")
    assert all(run.duration_seconds == 14400 for run in result.runs)
    assert all(run.retained_performance_percent == pytest.approx(100) for run in result.runs)
    assert all(len(run.sample_results) == 4 for run in result.runs)

def test_adapter_maps_measurement_and_calculated_values():
    measurement = measurements()[0]
    sample = to_bench_sample(measurement, target_flow=30.0, retention=91.0)
    assert sample.environment_id == measurement.environment_id
    assert sample.flow_lpm == 30.0
    assert sample.humidity_gain_mg_l == measurement.humidity_gain_mg_l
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
    items = replace_one(measurements(), lambda item: item.environment_id == "ac_16", **changes)
    with pytest.raises(ValueError, match=message):
        evaluate_campaign(items, PROTOCOL)

def test_requires_strictly_increasing_timestamps_per_environment():
    items = replace_one(measurements(), lambda item: item.environment_id == "ac_16" and item.timestamp_s == 3600, timestamp_s=0)
    with pytest.raises(ValueError, match="timestamps"):
        evaluate_campaign(items, PROTOCOL)

def test_rejects_flow_outside_snap_tolerance():
    items = replace_one(measurements(), lambda item: item.environment_id == "ac_16", flow_lpm=30.51)
    with pytest.raises(ValueError, match="flujo"):
        evaluate_campaign(items, PROTOCOL)

def test_requires_each_target_flow_in_each_run():
    items = replace_one(measurements(), lambda item: item.environment_id == "ac_16" and item.flow_lpm == 15, flow_lpm=30)
    with pytest.raises(ValueError, match="cobertura.*15"):
        evaluate_campaign(items, PROTOCOL)

def test_requires_four_hour_reference_flow_duration():
    items = replace_one(measurements(), lambda item: item.environment_id == "ac_16" and item.timestamp_s == 14400, timestamp_s=14399)
    with pytest.raises(ValueError, match="duracion"):
        evaluate_campaign(items, PROTOCOL)

def test_requires_positive_initial_reference_gain():
    items = measurements()
    first = next(item for item in items if item.environment_id == "ac_16")
    items = replace_one(items, lambda item: item is first, inspired_humidity_mg_l=first.inlet_humidity_mg_l, humidity_gain_mg_l=0)
    with pytest.raises(ValueError, match="ganancia inicial"):
        evaluate_campaign(items, PROTOCOL)

def test_retention_above_one_hundred_is_valid_and_can_pass():
    items = measurements()
    final = next(item for item in items if item.environment_id == "ac_16" and item.timestamp_s == 14400)
    items = replace_one(items, lambda item: item is final, inspired_humidity_mg_l=final.inspired_humidity_mg_l + 1, humidity_gain_mg_l=final.humidity_gain_mg_l + 1)
    result = evaluate_campaign(items, PROTOCOL)
    run = next(run for run in result.runs if run.environment_id == "ac_16")
    assert run.retained_performance_percent > 100
    assert result.passed


def test_negative_retention_is_a_contextual_criterion_failure():
    items = measurements()
    final = next(item for item in items if item.environment_id == "ac_16" and item.timestamp_s == 14400)
    negative_gain = -1.0
    items = replace_one(items, lambda item: item is final, inspired_humidity_mg_l=final.inlet_humidity_mg_l + negative_gain, humidity_gain_mg_l=negative_gain)
    result = evaluate_campaign(items, PROTOCOL)
    run = next(run for run in result.runs if run.environment_id == "ac_16")
    assert run.retained_performance_percent < 0
    assert result.passed is False
    assert "ac_16@14400:retention" in result.failures


@pytest.mark.parametrize(("changes", "code"), [({"pressure_drop_pa": 100}, "pressure"), ({"inspired_co2_percent": 1}, "co2")])
def test_real_criterion_failure_returns_contextual_failed_result(changes, code):
    items = replace_one(measurements(), lambda item: item.environment_id == "ac_16" and item.flow_lpm == 30, **changes)
    result = evaluate_campaign(items, PROTOCOL)
    assert result.passed is False
    assert any(f"ac_16@0:{code}" == failure for failure in result.failures)
    ac_run = next(run for run in result.runs if run.environment_id == "ac_16")
    assert f"ac_16@0:{code}" in ac_run.failures

def test_retention_is_calculated_from_reference_measurements():
    items = measurements()
    final = next(item for item in items if item.environment_id == "ac_16" and item.timestamp_s == 14400)
    initial = next(item for item in items if item.environment_id == "ac_16" and item.timestamp_s == 0)
    new_gain = initial.humidity_gain_mg_l * 0.9
    items = replace_one(items, lambda item: item is final, inspired_humidity_mg_l=final.inlet_humidity_mg_l + new_gain, humidity_gain_mg_l=new_gain)
    result = evaluate_campaign(items, PROTOCOL)
    run = next(run for run in result.runs if run.environment_id == "ac_16")
    assert run.retained_performance_percent == pytest.approx(90)
