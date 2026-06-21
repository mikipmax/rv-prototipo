import pytest

from hme_bench.psychrometrics import absolute_humidity_mg_l, humidity_gain_mg_l


def test_ac_22_at_20_percent_rh():
    assert absolute_humidity_mg_l(22.0, 20.0) == pytest.approx(3.88, abs=0.05)


def test_exhaled_air():
    assert absolute_humidity_mg_l(34.0, 100.0) == pytest.approx(37.52, abs=0.10)


def test_gain():
    assert humidity_gain_mg_l(3.88, 9.0) == pytest.approx(5.12)


@pytest.mark.parametrize("rh_percent", [0.0, 100.0])
def test_relative_humidity_limits_are_valid(rh_percent):
    assert absolute_humidity_mg_l(22.0, rh_percent) >= 0.0


@pytest.mark.parametrize("rh_percent", [-0.01, 100.01])
def test_relative_humidity_outside_limits_raises_value_error(rh_percent):
    with pytest.raises(ValueError, match="relative humidity"):
        absolute_humidity_mg_l(22.0, rh_percent)
