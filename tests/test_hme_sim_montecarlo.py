"""Tests for the Monte-Carlo screening engine (SIMULADO)."""

import pytest

from hme_sim import montecarlo as mc
from hme_sim.properties import MEDIA, APPARATUS_DEAD_SPACE_ML

CRITERIA = mc.Criteria(
    min_humidity_gain_mg_l=5.0, max_pressure_pa_at_30_lpm=100.0,
    max_pressure_pa_at_60_lpm=200.0, max_co2_percent=1.0, max_dead_space_ml=50.0,
)
COLD = mc.Environment(id="cold_6", temp_c=6.0, inlet_rh_percent=30.0, min_inspired_temp_c=14.0)


def _median_sample(medium):
    properties = MEDIA[medium]
    return {
        "thermal_transfer": properties.thermal_transfer.median(),
        "moisture_transfer": properties.moisture_transfer.median(),
        "permeability_m2": properties.permeability_m2.median(),
        "dead_space_ml": APPARATUS_DEAD_SPACE_ML.median(),
    }


def test_evaluate_sample_returns_physical_metrics():
    variant = mc.Variant("V04", "cellulose", thickness_mm=8, frontal_area_cm2=36)
    metrics = mc.evaluate_sample(variant, COLD, _median_sample("cellulose"))
    assert metrics["humidity_gain_mg_l"] > 0
    assert COLD.temp_c < metrics["inspired_temp_c"] < 34.0
    assert metrics["pressure_drop_pa_60"] > metrics["pressure_drop_pa_30"] > 0
    assert 0.04 < metrics["inspired_co2_percent"] < 4.5


def test_meets_criteria_flags_a_failing_humidity_sample():
    metrics = {
        "humidity_gain_mg_l": 1.0, "inspired_temp_c": 20.0,
        "pressure_drop_pa_30": 10.0, "pressure_drop_pa_60": 20.0,
        "inspired_co2_percent": 0.3, "dead_space_ml": 40.0,
    }
    assert mc.meets_criteria(metrics, COLD, CRITERIA) is False
    metrics["humidity_gain_mg_l"] = 6.0
    assert mc.meets_criteria(metrics, COLD, CRITERIA) is True


def test_run_variant_is_deterministic_and_bands_are_ordered():
    variant = mc.Variant("V04", "cellulose", 8, 36)
    first = mc.run_variant(variant, COLD, CRITERIA, samples=400, seed=7)
    second = mc.run_variant(variant, COLD, CRITERIA, samples=400, seed=7)
    assert first.p_pass == second.p_pass
    assert 0.0 <= first.p_pass <= 1.0
    p5, p50, p95 = first.bands["humidity_gain_mg_l"]
    assert p5 <= p50 <= p95


def test_medium_quality_separates_metric_bands_at_equal_geometry():
    # Same geometry, different medium: cellulose recovers more moisture; the spacer is
    # far more permeable so its pressure drop is lower. (In extreme cold every medium
    # clears the lenient >=5 mg/L bar, so the signal lives in the metric magnitude.)
    cellulose = mc.run_variant(mc.Variant("V03", "cellulose", 8, 24), COLD, CRITERIA, samples=400, seed=3)
    spacer = mc.run_variant(mc.Variant("V07", "polyester_spacer", 8, 24), COLD, CRITERIA, samples=400, seed=3)
    assert cellulose.bands["humidity_gain_mg_l"][1] > spacer.bands["humidity_gain_mg_l"][1]
    assert spacer.bands["pressure_drop_pa_60"][1] < cellulose.bands["pressure_drop_pa_60"][1]


def test_robustness_margin_discriminates_constraint_tightness():
    # Both clear every lenient criterion (p_pass ~ 1.0), but a thick/small-area cartridge
    # runs much closer to the 60 L/min pressure limit, so its robustness margin is smaller.
    roomy = mc.run_variant(mc.Variant("V02", "cellulose", 4, 36), COLD, CRITERIA, samples=300, seed=5)
    tight = mc.run_variant(mc.Variant("V03", "cellulose", 8, 24), COLD, CRITERIA, samples=300, seed=5)
    assert roomy.p_pass == tight.p_pass == 1.0
    assert tight.robustness < roomy.robustness


def test_tornado_attributes_each_metric_to_the_right_property():
    variant = mc.Variant("V04", "cellulose", 8, 36)
    result = mc.run_variant(variant, COLD, CRITERIA, samples=50, seed=1)
    swings = mc.tornado_swings(result)
    # Thermal transfer drives inspired temperature; permeability does not.
    assert swings["thermal_transfer"]["inspired_temp_c"] > 0
    assert swings["permeability_m2"]["inspired_temp_c"] == pytest.approx(0.0)
    # Permeability drives pressure drop; thermal transfer does not.
    assert swings["permeability_m2"]["pressure_drop_pa_30"] > 0
    assert swings["thermal_transfer"]["pressure_drop_pa_30"] == pytest.approx(0.0)
