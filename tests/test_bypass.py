from __future__ import annotations

from dataclasses import replace
import hashlib
import math

import pytest

from hme_bench.bypass import (
    BASELINE_PROTOCOL,
    BypassObservation,
    BypassProtocol,
    evaluate_configuration,
    expected_bypass_sequence,
    write_bypass_schedule,
)


def observation(condition: str = "dry", flow_lpm: int = 30, cycle: int = 1, **changes) -> BypassObservation:
    wet = condition == "wet"
    blocked = condition == "blocked"
    values = dict(
        configuration_id="cfg-01",
        coupon_id="coupon-A",
        coupon_material="petg-bench",
        cad_revision="rev-a",
        membrane_lot="mem-A",
        membrane_material="silicone-bench",
        membrane_thickness_mm=0.20,
        clamp_id="clamp-A",
        clamp_preload_n=0.25,
        condition=condition,
        flow_lpm=flow_lpm,
        cycle=cycle,
        random_seed=20260621,
        sequence_index=1,
        initial_flow_lpm=0.0,
        opening_pressure_pa=79.0 if flow_lpm == 30 else 159.0,
        system_pressure_after_open_pa=75.0 if flow_lpm == 30 else 150.0,
        closing_pressure_pa=10.0,
        post_close_leak_test_pressure_pa=20.0,
        post_close_leak_lpm=0.5,
        stuck=False,
        droplets=False,
        particles=False,
        calibration_valid=True,
        zero_valid=True,
        leak_check_valid=True,
        run_valid=True,
        raw_sha256="a" * 64,
        calibration_sha256="b" * 64,
        leak_check_sha256="c" * 64,
        wetting_water_mass_g=0.25 if wet else 0.0,
        wetting_instrument_id="balance-01" if wet else "",
        wetting_instrument_sha256="d" * 64 if wet else "",
        wetting_duration_s=60.0 if wet else 0.0,
        blocked_plug_id="plug-01" if blocked else "",
        blocked_verified=blocked,
    )
    values.update(changes)
    return BypassObservation(**values)


def complete_campaign(**one_change) -> list[BypassObservation]:
    rows = [
        observation(condition, flow, cycle, sequence_index=index)
        for index, (flow, condition, cycle) in enumerate(
            expected_bypass_sequence(20260621), start=1
        )
    ]
    if one_change:
        target = next(
            index
            for index, row in enumerate(rows)
            if (row.flow_lpm, row.condition, row.cycle) == (30, "dry", 1)
        )
        rows[target] = replace(rows[target], **one_change)
    return rows


def test_complete_campaign_passes_exactly_280_observations() -> None:
    result = evaluate_configuration(complete_campaign())
    assert result.passed
    assert result.observations_evaluated == 280
    assert result.failures == ()


@pytest.mark.parametrize("kept", [0, 100, 120, 140, 279])
def test_incomplete_campaign_fails(kept: int) -> None:
    result = evaluate_configuration(complete_campaign()[:kept])
    assert not result.passed
    assert any("cobertura" in failure for failure in result.failures)


def test_duplicate_cycle_and_sequence_fail() -> None:
    rows = complete_campaign()
    rows[-1] = rows[-2]
    with pytest.raises(ValueError, match="secuencia"):
        evaluate_configuration(rows)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("opening_pressure_pa", 100.0),
        ("system_pressure_after_open_pa", 100.0),
        ("closing_pressure_pa", 79.0),
        ("post_close_leak_test_pressure_pa", 19.499),
        ("post_close_leak_test_pressure_pa", 20.501),
        ("post_close_leak_lpm", 0.500001),
        ("stuck", True),
        ("droplets", True),
        ("particles", True),
        ("calibration_valid", False),
        ("zero_valid", False),
        ("leak_check_valid", False),
        ("run_valid", False),
        ("initial_flow_lpm", 0.001),
    ],
)
def test_any_failed_observation_rejects_configuration_with_context(field: str, value: object) -> None:
    result = evaluate_configuration(complete_campaign(**{field: value}))
    assert not result.passed
    assert any("dry/30/ciclo 1" in failure for failure in result.failures)


def test_strict_pressure_and_inclusive_leak_boundaries() -> None:
    assert evaluate_configuration(complete_campaign(opening_pressure_pa=99.999)).passed
    assert evaluate_configuration(complete_campaign(post_close_leak_lpm=0.5)).passed
    assert evaluate_configuration(complete_campaign(post_close_leak_test_pressure_pa=19.5)).passed
    assert evaluate_configuration(complete_campaign(post_close_leak_test_pressure_pa=20.5)).passed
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
        ("random_seed", True),
        ("sequence_index", 1.0),
        ("raw_sha256", "not-a-hash"),
        ("calibration_sha256", "A" * 63),
        ("leak_check_sha256", "g" * 64),
    ],
)
def test_observation_rejects_invalid_domains_and_types(field: str, value: object) -> None:
    with pytest.raises((TypeError, ValueError)):
        observation(**{field: value})


@pytest.mark.parametrize(
    "change",
    [
        {"coupon_id": "other"},
        {"coupon_material": "other"},
        {"cad_revision": "other"},
        {"membrane_lot": "other"},
        {"membrane_material": "other"},
        {"membrane_thickness_mm": 0.3},
        {"clamp_id": "other"},
        {"clamp_preload_n": 0.4},
        {"random_seed": 7},
    ],
)
def test_campaign_cannot_mix_any_configuration_identity(change: dict[str, object]) -> None:
    rows = complete_campaign()
    rows[0] = replace(rows[0], **change)
    result = evaluate_configuration(rows)
    assert not result.passed
    assert any("mezcla configuraciones" in failure for failure in result.failures)


@pytest.mark.parametrize(
    "change",
    [
        {"wetting_water_mass_g": 0.1},
        {"wetting_instrument_id": "balance-01"},
        {"wetting_instrument_sha256": "d" * 64},
        {"wetting_duration_s": 10.0},
        {"blocked_plug_id": "plug-01"},
        {"blocked_verified": True},
    ],
)
def test_dry_observation_rejects_wet_or_blocked_controls(change: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        observation(**change)


@pytest.mark.parametrize(
    "change",
    [
        {"wetting_water_mass_g": 0.0},
        {"wetting_instrument_id": ""},
        {"wetting_instrument_sha256": ""},
        {"wetting_duration_s": 0.0},
    ],
)
def test_wet_observation_requires_complete_wetting_evidence(change: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        observation("wet", **change)


@pytest.mark.parametrize("change", [{"blocked_plug_id": ""}, {"blocked_verified": False}])
def test_blocked_observation_requires_verified_plug(change: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        observation("blocked", **change)


def test_sequence_must_be_unique_exact_range_one_to_280() -> None:
    rows = complete_campaign()
    rows[0] = replace(rows[0], sequence_index=281)
    with pytest.raises(ValueError, match="secuencia"):
        evaluate_configuration(rows)


def test_grouped_canonical_campaign_is_rejected_before_criteria() -> None:
    rows: list[BypassObservation] = []
    for flow in (30, 60):
        for condition, count in {"dry": 100, "wet": 20, "blocked": 20}.items():
            for cycle in range(1, count + 1):
                rows.append(observation(condition, flow, cycle, sequence_index=len(rows) + 1))
    with pytest.raises(ValueError, match="permutación esperada"):
        evaluate_configuration(rows)


def test_swapping_two_rows_is_rejected_before_criteria() -> None:
    rows = complete_campaign()
    rows[0], rows[1] = (
        replace(rows[0], sequence_index=2),
        replace(rows[1], sequence_index=1),
    )
    with pytest.raises(ValueError, match="permutación esperada"):
        evaluate_configuration(rows)


def test_expected_sequence_is_stable_and_seed_specific() -> None:
    first = expected_bypass_sequence(20260621)
    assert first == expected_bypass_sequence(20260621)
    assert first != expected_bypass_sequence(20260622)
    assert len(first) == len(set(first)) == 280


def test_schedule_writer_is_atomic_manifest_with_verifiable_sha256(tmp_path) -> None:
    path = tmp_path / "bypass_schedule.csv"
    digest = write_bypass_schedule(path, "cfg-01", 20260621)
    payload = path.read_bytes()
    assert digest == hashlib.sha256(payload).hexdigest()
    lines = payload.decode("utf-8").splitlines()
    assert lines[0] == "schema_version,configuration_id,random_seed,sequence_index,flow_lpm,condition,cycle"
    assert len(lines) == 281
    assert not list(tmp_path.glob("*.tmp"))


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
