"""Psychrometric calculations used by the HME bench."""

from math import exp


def saturation_vapor_pressure_kpa(temp_c: float) -> float:
    """Return saturation vapor pressure in kPa at ``temp_c``."""
    return 0.61078 * exp((17.2694 * temp_c) / (temp_c + 237.3))


def absolute_humidity_mg_l(temp_c: float, rh_percent: float) -> float:
    """Return absolute humidity in mg/L for temperature and relative humidity."""
    if not 0.0 <= rh_percent <= 100.0:
        raise ValueError("relative humidity must be between 0 and 100 percent")

    saturation_vapor_hpa = saturation_vapor_pressure_kpa(temp_c) * 10.0
    vapor_hpa = saturation_vapor_hpa * (rh_percent / 100.0)
    return 216.7 * vapor_hpa / (temp_c + 273.15)


def humidity_gain_mg_l(inlet_mg_l: float, inspired_mg_l: float) -> float:
    """Return humidity gained between inlet and inspired air in mg/L."""
    return inspired_mg_l - inlet_mg_l
