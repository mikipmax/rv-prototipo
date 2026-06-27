"""Tests for the 0-D HME design-screening model (SIMULADO, never feeds the gate)."""

import math

import pytest

from hme_bench.psychrometrics import absolute_humidity_mg_l
from hme_sim import model


def test_effectiveness_spans_zero_to_one_and_is_monotonic():
    assert model.effectiveness(0.0) == 0.0
    assert model.effectiveness(20.0) == pytest.approx(1.0, abs=1e-6)
    assert model.effectiveness(1.0) < model.effectiveness(2.0) < 1.0
    with pytest.raises(ValueError):
        model.effectiveness(-0.1)


def test_ntu_scales_with_geometry_and_inversely_with_flow():
    base = model.ntu(transfer_coeff=0.01, area_cm2=24, thickness_mm=4, flow_lpm=30)
    assert base > 0
    assert model.ntu(0.01, 48, 4, 30) == pytest.approx(2 * base)
    assert model.ntu(0.01, 24, 8, 30) == pytest.approx(2 * base)
    assert model.ntu(0.01, 24, 4, 60) == pytest.approx(base / 2)


def test_inspired_temperature_interpolates_by_effectiveness():
    assert model.inspired_temp_c(6.0, 34.0, 0.0) == pytest.approx(6.0)
    assert model.inspired_temp_c(6.0, 34.0, 1.0) == pytest.approx(34.0)
    assert model.inspired_temp_c(6.0, 34.0, 0.5) == pytest.approx(20.0)


def test_moisture_gain_is_zero_at_zero_effectiveness_and_full_at_one():
    inlet = (16.0, 25.0)
    exhaled = (34.0, 95.0)
    assert model.moisture_gain_mg_l(*inlet, *exhaled, 0.0) == pytest.approx(0.0)
    full = absolute_humidity_mg_l(*exhaled) - absolute_humidity_mg_l(*inlet)
    assert model.moisture_gain_mg_l(*inlet, *exhaled, 1.0) == pytest.approx(full)
    assert full > 0


def test_pressure_drop_follows_darcy_scaling():
    base = model.pressure_drop_pa(flow_lpm=30, area_cm2=24, thickness_mm=4, permeability_m2=1e-9)
    assert base > 0
    assert model.pressure_drop_pa(60, 24, 4, 1e-9) == pytest.approx(2 * base)
    assert model.pressure_drop_pa(30, 24, 8, 1e-9) == pytest.approx(2 * base)
    assert model.pressure_drop_pa(30, 48, 4, 1e-9) == pytest.approx(base / 2)
    assert model.pressure_drop_pa(30, 24, 4, 2e-9) == pytest.approx(base / 2)


def test_inspired_co2_is_monotonic_in_dead_space():
    none = model.inspired_co2_percent(dead_space_ml=0, tidal_volume_ml=500, exhaled_co2_percent=4.5, ambient_co2_percent=0.04)
    assert none == pytest.approx(0.04)
    some = model.inspired_co2_percent(40, 500, 4.5, 0.04)
    more = model.inspired_co2_percent(80, 500, 4.5, 0.04)
    assert 0.04 < some < more < 4.5
