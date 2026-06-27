"""Pure 0-D effectiveness model for HME design screening (SIMULADO).

Every function is deterministic given its inputs; uncertainty enters only through the
Monte-Carlo sampling of medium properties elsewhere. The model predicts per-breath,
cyclic steady-state behaviour and deliberately does NOT model 4 h retention.
"""

import math

from hme_bench.psychrometrics import absolute_humidity_mg_l

# Dry-air viscosity near room temperature, Pa·s.
AIR_VISCOSITY_PA_S = 1.81e-5


def _positive(value, field):
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f"{field} must be a finite positive number")
    return float(value)


def effectiveness(ntu):
    """Heat/moisture recovery effectiveness from NTU: 1 - exp(-NTU), in [0, 1)."""
    if not math.isfinite(ntu) or ntu < 0:
        raise ValueError("NTU must be a finite non-negative number")
    return 1.0 - math.exp(-ntu)


def ntu(transfer_coeff, area_cm2, thickness_mm, flow_lpm):
    """Lumped NTU: rises with transfer, frontal area and thickness; falls with flow."""
    _positive(transfer_coeff, "transfer_coeff")
    _positive(area_cm2, "area_cm2")
    _positive(thickness_mm, "thickness_mm")
    _positive(flow_lpm, "flow_lpm")
    return transfer_coeff * area_cm2 * thickness_mm / flow_lpm


def inspired_temp_c(ambient_temp_c, exhaled_temp_c, eff):
    """Inspired air temperature after the regenerator recovers stored heat."""
    return ambient_temp_c + eff * (exhaled_temp_c - ambient_temp_c)


def moisture_gain_mg_l(inlet_temp_c, inlet_rh_percent, exhaled_temp_c, exhaled_rh_percent, eff):
    """Absolute-humidity gain (mg/L) the medium returns to inspired air."""
    inlet_ah = absolute_humidity_mg_l(inlet_temp_c, inlet_rh_percent)
    exhaled_ah = absolute_humidity_mg_l(exhaled_temp_c, exhaled_rh_percent)
    return eff * (exhaled_ah - inlet_ah)


def pressure_drop_pa(flow_lpm, area_cm2, thickness_mm, permeability_m2, viscosity_pa_s=AIR_VISCOSITY_PA_S):
    """Darcy pressure drop: ΔP = μ·v·L/k, with v = volumetric flow / frontal area."""
    _positive(flow_lpm, "flow_lpm")
    _positive(area_cm2, "area_cm2")
    _positive(thickness_mm, "thickness_mm")
    _positive(permeability_m2, "permeability_m2")
    _positive(viscosity_pa_s, "viscosity_pa_s")
    velocity_m_s = (flow_lpm / 60_000.0) / (area_cm2 / 10_000.0)
    thickness_m = thickness_mm / 1_000.0
    return viscosity_pa_s * velocity_m_s * thickness_m / permeability_m2


def inspired_co2_percent(dead_space_ml, tidal_volume_ml, exhaled_co2_percent, ambient_co2_percent):
    """Inspired CO2 from rebreathing the apparatus dead space each breath."""
    _positive(tidal_volume_ml, "tidal_volume_ml")
    if not math.isfinite(dead_space_ml) or dead_space_ml < 0:
        raise ValueError("dead_space_ml must be a finite non-negative number")
    rebreathed_fraction = min(dead_space_ml / tidal_volume_ml, 1.0)
    return ambient_co2_percent + rebreathed_fraction * (exhaled_co2_percent - ambient_co2_percent)
