"""Tests for the uncertain medium-property library (SIMULADO, literature ranges)."""

import random

import pytest

from hme_sim import properties


def test_range_validates_and_samples_within_bounds():
    rng = random.Random(1)
    span = properties.Range(low=2.0, high=4.0, source="lit")
    span.validate()
    assert span.median() == pytest.approx(3.0)
    for _ in range(50):
        assert 2.0 <= span.sample(rng) <= 4.0
    for bad in (properties.Range(4.0, 2.0, "x"), properties.Range(0.0, 1.0, "x"), properties.Range(1.0, float("inf"), "x")):
        with pytest.raises(ValueError):
            bad.validate()


def test_library_covers_exactly_the_matrix_media_with_valid_ranges():
    assert set(properties.MEDIA) == {"cellulose", "polyester_spacer", "hybrid"}
    for medium in properties.MEDIA.values():
        for span in (medium.thermal_transfer, medium.moisture_transfer, medium.permeability_m2):
            span.validate()
    properties.APPARATUS_DEAD_SPACE_ML.validate()


def test_medium_lookup_rejects_unknown():
    assert properties.medium_properties("hybrid").name == "hybrid"
    with pytest.raises(ValueError):
        properties.medium_properties("graphene")


def test_relative_physics_ordering_is_encoded():
    cellulose = properties.MEDIA["cellulose"]
    spacer = properties.MEDIA["polyester_spacer"]
    # Cellulose sorbs/holds moisture better than a flow spacer.
    assert cellulose.moisture_transfer.median() > spacer.moisture_transfer.median()
    # A spacer is far more permeable (lower pressure drop) than dense cellulose.
    assert spacer.permeability_m2.median() > cellulose.permeability_m2.median()
