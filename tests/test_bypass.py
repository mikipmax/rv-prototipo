from __future__ import annotations

from dataclasses import replace
import math

import pytest

from hme_bench.bypass import (
    BASELINE_PROTOCOL,
    BypassObservation,
    BypassProtocol,
    evaluate_configuration,
)


def observation(condition: str = "dry", flow_lpm: int = 30, cycle: int = 1, **changes) -> BypassObservation:
    values = dict(
        configuration_id="cfg-01",
        coupon_lot="coupon-A",
        membrane_lot="mem-A",
        membrane_material="silicone-bench",
        membrane_thickness_mm=0.20,
        clamp_id="clamp-A",
        preload_n=0.25,
        condition=condition,
        flow_lpm=flow_lpm,
        cycle=cycle,
        opening_pressure_pa=79.0 if flow_lpm == 30 else 159.0,
        system_pressure_after_open_pa=75.0 if flow_lpm == 30 else 150.0,
        closing_pressure_pa=10.0,
        post_close_leak_lpm=0.5,
        stuck=False,
        droplets=False,
        particles=False,
        calibration_valid=True,
        leak_check_valid=True,
        run_valid=True,
        raw_sha256="a" * 64,
        evidence_sha256="b" * 64,
    )
    values.update(changes)
    return BypassObservation(**values)


def complete_campaign(**one_change) -> list[BypassObservation]:
    rows = []
    counts = {"dry": 100, "wet": 20, "blocked": 20}
    for flow in (30, 60):
        for condition, count in counts.items():
            for cycle in range(1, count + 1):
                rows.append(observation(condition, flow, cycle))
    if one_change:
        rows[0] = replace(rows[0], **one_change)
    return rows


def test_complete_campaign_passes_all_560_cycles() -> None:
    result = evaluate_configuration(complete_campaign())
    assert result.passed
    assert result.observations_evaluated == 280
    assert result.failures == ()


@pytest.mark.parametrize("missing", [0, 100, 120, 140, 279])
def test_incomplete_campaign_fails(missing: int) -> None:
    rows = complete_campaign()
    result = evaluate_configuration(rows[:missing])
    assert not result.passed
    assert any("cobertura" in failure for failure in result.failures)


def test_duplicate_cycle_fails_even_with_560_rows() -> None:
    rows = complete_campaign()
    rows[-1] = rows[-2]
    result = evaluate_configuration(rows)
    assert not result.passed
    assert any("duplicado" in failure for failure in result.failures)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("opening_pressure_pa", 100.0),
        ("system_pressure_after_open_pa", 100.0),
        ("closing_pressure_pa", 79.0),
        ("post_close_leak_lpm", 0.500001),
        ("stuck", True),
        ("droplets", True),
        ("particles", True),
        ("calibration_valid", False),
        ("leak_check_valid", False),
        ("run_valid", False),
    ],
)
def test_any_failed_cycle_rejects_configuration_with_context(field: str, value: object) -> None:
    result = evaluate_configuration(complete_campaign(**{field: value}))
    assert not result.passed
    assert any("dry/30/ciclo 1" in failure for failure in result.failures)


def test_strict_opening_boundary_and_inclusive_leak_boundary() -> None:
    assert evaluate_configuration(complete_campaign(opening_pressure_pa=99.999)).passed
    assert evaluate_configuration(complete_campaign(post_close_leak_lpm=0.5)).passed
    assert not evaluate_configuration(complete_campaign(opening_pressure_pa=100.0)).passed


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("condition", "humid"),
        ("flow_lpm", 45),
        ("cycle", 0),
        ("membrane_thickness_mm", 0),
        ("opening_pressure_pa", math.nan),
        ("closing_pressure_pa", -1),
        ("post_close_leak_lpm", -0.1),
        ("stuck", 1),
        ("configuration_id", ""),
    ],
)
def test_observation_rejects_invalid_domains_and_types(field: str, value: object) -> None:
    with pytest.raises((TypeError, ValueError)):
        observation(**{field: value})


def test_campaign_cannot_mix_configurations() -> None:
    rows = complete_campaign()
    rows[0] = replace(rows[0], configuration_id="other")
    result = evaluate_configuration(rows)
    assert not result.passed
    assert any("configuraci" in failure for failure in result.failures)


def test_baseline_protocol_is_valid_but_mutated_limits_are_rejected() -> None:
    BASELINE_PROTOCOL.validate()
    with pytest.raises(ValueError):
        replace(BASELINE_PROTOCOL, pressure_limits_pa={30: 100.01, 60: 200.0}).validate()
    with pytest.raises(ValueError):
        replace(BASELINE_PROTOCOL, required_cycles={"dry": 99, "wet": 20, "blocked": 20}).validate()
    with pytest.raises(ValueError):
        BypassProtocol(
            pressure_limits_pa={30: 100.0, 60: 200.0},
            design_margin_pa={30: 80.0, 60: 160.0},
            required_cycles={"dry": 100, "wet": 20, "blocked": 20},
            maximum_post_close_leak_lpm=0.6,
        ).validate()


def test_empty_campaign_fails_without_exception() -> None:
    result = evaluate_configuration([])
    assert not result.passed
    assert result.observations_evaluated == 0

