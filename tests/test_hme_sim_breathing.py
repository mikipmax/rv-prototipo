"""Tests for breathing patterns feeding the HME screening model (SIMULADO)."""

import pytest

from hme_sim import breathing


def test_activity_presets_map_to_the_two_bench_flows():
    assert set(breathing.ACTIVITY) == {"baja", "moderada"}
    assert breathing.ACTIVITY["baja"].bench_flow_lpm == 30
    assert breathing.ACTIVITY["moderada"].bench_flow_lpm == 60


def test_minute_ventilation_is_tidal_times_rate():
    pattern = breathing.BreathingPattern(tidal_volume_ml=500, breaths_per_min=14, bench_flow_lpm=30)
    assert breathing.minute_ventilation_l(pattern) == pytest.approx(500 * 14 / 1000.0)


def test_exhaled_air_constants_are_physiological():
    assert 30 <= breathing.EXHALED_TEMP_C <= 37
    assert 80 <= breathing.EXHALED_RH_PERCENT <= 100
    assert 3.5 <= breathing.EXHALED_CO2_PERCENT <= 6.0
    assert breathing.AMBIENT_CO2_PERCENT < 0.1


def test_breathing_pattern_rejects_nonpositive():
    with pytest.raises(ValueError):
        breathing.BreathingPattern(tidal_volume_ml=0, breaths_per_min=14, bench_flow_lpm=30).validate()
