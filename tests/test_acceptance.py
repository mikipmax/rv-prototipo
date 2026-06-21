from pathlib import Path
from dataclasses import replace

import pytest

from hme_bench.acceptance import evaluate_sample
from hme_bench.models import BenchSample
from hme_bench.protocol import load_protocol


PROTOCOL = load_protocol(Path("configs/bench_protocol.json"))


def valid_sample(**changes):
    values = dict(
        environment_id="ac_16",
        flow_lpm=30,
        inspired_temp_c=21,
        humidity_gain_mg_l=5.5,
        pressure_drop_pa=80,
        inspired_co2_percent=0.7,
        dead_space_ml=40,
        retained_performance_percent=85,
        droplets_detected=False,
        particles_above_control=False,
    )
    values.update(changes)
    return BenchSample(**values)


def test_valid_sample_passes():
    result = evaluate_sample(valid_sample(), PROTOCOL)
    assert result.passed
    assert result.failures == ()


def test_failures_preserve_approved_order():
    result = evaluate_sample(
        valid_sample(droplets_detected=True, inspired_co2_percent=1.2), PROTOCOL
    )
    assert result.failures == ("droplets", "co2")


@pytest.mark.parametrize(
    ("changes", "expected_failure"),
    [
        ({"humidity_gain_mg_l": 4.99}, "humidity"),
        ({"inspired_temp_c": 19.99}, "temperature"),
        ({"environment_id": "cold_6", "inspired_temp_c": 13.99}, "temperature"),
        ({"pressure_drop_pa": 100}, "pressure"),
        ({"flow_lpm": 60, "pressure_drop_pa": 200}, "pressure"),
        ({"inspired_co2_percent": 1}, "co2"),
        ({"dead_space_ml": 50}, "dead_space"),
        ({"particles_above_control": True}, "particles"),
        ({"retained_performance_percent": 79.99}, "retention"),
    ],
)
def test_each_criterion_can_fail_individually(changes, expected_failure):
    result = evaluate_sample(valid_sample(**changes), PROTOCOL)
    assert result.passed is False
    assert result.failures == (expected_failure,)


def test_droplets_can_fail_individually():
    result = evaluate_sample(valid_sample(droplets_detected=True), PROTOCOL)
    assert result.passed is False
    assert result.failures == ("droplets",)


@pytest.mark.parametrize(
    "changes",
    [
        {"humidity_gain_mg_l": 5},
        {"inspired_temp_c": 20},
        {"environment_id": "cold_6", "inspired_temp_c": 14},
        {"pressure_drop_pa": 99.999},
        {"flow_lpm": 60, "pressure_drop_pa": 199.999},
        {"inspired_co2_percent": 0.999},
        {"dead_space_ml": 49.999},
        {"retained_performance_percent": 80},
    ],
)
def test_approved_boundaries_pass(changes):
    assert evaluate_sample(valid_sample(**changes), PROTOCOL).passed


def test_flow_15_uses_30_lpm_pressure_limit():
    assert evaluate_sample(
        valid_sample(flow_lpm=15, pressure_drop_pa=99.999), PROTOCOL
    ).passed
    result = evaluate_sample(valid_sample(flow_lpm=15, pressure_drop_pa=100), PROTOCOL)
    assert result.failures == ("pressure",)


def test_unapproved_flow_has_clear_error():
    with pytest.raises(ValueError, match="unapproved flow_lpm: 45"):
        evaluate_sample(valid_sample(flow_lpm=45), PROTOCOL)


def test_unknown_environment_has_clear_error():
    with pytest.raises(ValueError, match="unknown environment_id: desert"):
        evaluate_sample(valid_sample(environment_id="desert"), PROTOCOL)


def test_all_criteria_fail_in_approved_order():
    result = evaluate_sample(
        valid_sample(
            environment_id="cold_6",
            inspired_temp_c=13,
            humidity_gain_mg_l=4,
            pressure_drop_pa=100,
            droplets_detected=True,
            inspired_co2_percent=1,
            dead_space_ml=50,
            particles_above_control=True,
            retained_performance_percent=79,
        ),
        PROTOCOL,
    )

    assert result.failures == (
        "humidity",
        "temperature",
        "pressure",
        "droplets",
        "co2",
        "dead_space",
        "particles",
        "retention",
    )


@pytest.mark.parametrize(
    "field",
    [
        "flow_lpm",
        "inspired_temp_c",
        "humidity_gain_mg_l",
        "pressure_drop_pa",
        "inspired_co2_percent",
        "dead_space_ml",
        "retained_performance_percent",
    ],
)
@pytest.mark.parametrize(
    "invalid", [float("nan"), float("inf"), float("-inf"), True, "1", None]
)
def test_invalid_numeric_value_is_rejected(field, invalid):
    with pytest.raises(ValueError, match=f"invalid numeric field: {field}"):
        evaluate_sample(valid_sample(**{field: invalid}), PROTOCOL)


@pytest.mark.parametrize("invalid", [None, 1, True])
def test_environment_id_must_be_string(invalid):
    with pytest.raises(ValueError, match="invalid environment_id"):
        evaluate_sample(valid_sample(environment_id=invalid), PROTOCOL)


@pytest.mark.parametrize("field", ["droplets_detected", "particles_above_control"])
@pytest.mark.parametrize("invalid", [0, 1, "false", None])
def test_indicators_must_be_bool(field, invalid):
    with pytest.raises(ValueError, match=f"invalid boolean field: {field}"):
        evaluate_sample(valid_sample(**{field: invalid}), PROTOCOL)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("inspired_temp_c", -20),
        ("inspired_temp_c", 50),
        ("humidity_gain_mg_l", -100),
        ("humidity_gain_mg_l", 100),
        ("pressure_drop_pa", 0),
        ("pressure_drop_pa", 500),
        ("inspired_co2_percent", 0),
        ("inspired_co2_percent", 5),
        ("dead_space_ml", 0),
        ("dead_space_ml", 500),
        ("retained_performance_percent", 0),
        ("retained_performance_percent", 100),
    ],
)
def test_physical_domain_boundaries_are_valid_input(field, value):
    evaluate_sample(valid_sample(**{field: value}), PROTOCOL)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("inspired_temp_c", -20.1),
        ("inspired_temp_c", 50.1),
        ("humidity_gain_mg_l", -100.1),
        ("humidity_gain_mg_l", 100.1),
        ("pressure_drop_pa", -1),
        ("pressure_drop_pa", 501),
        ("inspired_co2_percent", -1),
        ("inspired_co2_percent", 5.1),
        ("dead_space_ml", -1),
        ("dead_space_ml", 501),
    ],
)
def test_out_of_physical_domain_is_rejected(field, value):
    with pytest.raises(ValueError, match=f"out of physical domain: {field}"):
        evaluate_sample(valid_sample(**{field: value}), PROTOCOL)


@pytest.mark.parametrize(("retention", "passed"), [(-1, False), (101, True), (250, True)])
def test_retention_is_finite_but_not_physically_bounded(retention, passed):
    result = evaluate_sample(
        valid_sample(retained_performance_percent=retention), PROTOCOL
    )
    assert result.passed is passed
    assert ("retention" in result.failures) is (not passed)


def test_evaluate_sample_rejects_mutated_protocol_directly():
    mutated = replace(PROTOCOL, limits=replace(PROTOCOL.limits, max_co2_percent=5.0))
    with pytest.raises(ValueError, match="approved protocol changed"):
        evaluate_sample(valid_sample(), mutated)
