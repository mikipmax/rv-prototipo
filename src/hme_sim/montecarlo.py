"""Monte-Carlo screening engine (SIMULADO).

For each variant × environment it samples the uncertain medium properties, runs the 0-D
model, and reports the probability of meeting every applicable criterion, percentile bands
per metric, and a one-at-a-time (tornado) sensitivity that ranks which property to measure
first. Deterministic given (seed, variant, environment). Retention at 4 h is NOT modelled.
"""

import hashlib
import math
import random
from dataclasses import dataclass
from typing import Optional

from hme_sim import model
from hme_sim.breathing import (
    AMBIENT_CO2_PERCENT, EXHALED_CO2_PERCENT, EXHALED_RH_PERCENT, EXHALED_TEMP_C,
)
from hme_sim.properties import APPARATUS_DEAD_SPACE_ML, medium_properties

# Reference flow for temperature/humidity recovery (protocol retention reference) and the
# rebreathing tidal volume (low activity is the worst case for dead-space CO2).
REFERENCE_FLOW_LPM = 30.0
REBREATHING_TIDAL_ML = 500.0

PROPERTY_NAMES = ("thermal_transfer", "moisture_transfer", "permeability_m2", "dead_space_ml")
METRIC_NAMES = (
    "humidity_gain_mg_l", "inspired_temp_c", "pressure_drop_pa_30",
    "pressure_drop_pa_60", "inspired_co2_percent", "dead_space_ml",
)


@dataclass(frozen=True)
class Criteria:
    min_humidity_gain_mg_l: float
    max_pressure_pa_at_30_lpm: float
    max_pressure_pa_at_60_lpm: float
    max_co2_percent: float
    max_dead_space_ml: float


@dataclass(frozen=True)
class Environment:
    id: str
    temp_c: float
    inlet_rh_percent: float
    min_inspired_temp_c: Optional[float]


@dataclass(frozen=True)
class Variant:
    variant_id: str
    medium: str
    thickness_mm: float
    frontal_area_cm2: float


@dataclass(frozen=True)
class VariantResult:
    variant_id: str
    environment_id: str
    medium: str
    thickness_mm: float
    frontal_area_cm2: float
    samples: int
    p_pass: float
    robustness: float
    binding_constraint: str
    bands: dict
    tornado: dict


def evaluate_sample(variant, environment, sample):
    eff_t = model.effectiveness(model.ntu(
        sample["thermal_transfer"], variant.frontal_area_cm2, variant.thickness_mm, REFERENCE_FLOW_LPM,
    ))
    eff_w = model.effectiveness(model.ntu(
        sample["moisture_transfer"], variant.frontal_area_cm2, variant.thickness_mm, REFERENCE_FLOW_LPM,
    ))
    return {
        "humidity_gain_mg_l": model.moisture_gain_mg_l(
            environment.temp_c, environment.inlet_rh_percent,
            EXHALED_TEMP_C, EXHALED_RH_PERCENT, eff_w,
        ),
        "inspired_temp_c": model.inspired_temp_c(environment.temp_c, EXHALED_TEMP_C, eff_t),
        "pressure_drop_pa_30": model.pressure_drop_pa(
            30.0, variant.frontal_area_cm2, variant.thickness_mm, sample["permeability_m2"],
        ),
        "pressure_drop_pa_60": model.pressure_drop_pa(
            60.0, variant.frontal_area_cm2, variant.thickness_mm, sample["permeability_m2"],
        ),
        "inspired_co2_percent": model.inspired_co2_percent(
            sample["dead_space_ml"], REBREATHING_TIDAL_ML, EXHALED_CO2_PERCENT, AMBIENT_CO2_PERCENT,
        ),
        "dead_space_ml": sample["dead_space_ml"],
    }


def meets_criteria(metrics, environment, criteria):
    if metrics["humidity_gain_mg_l"] < criteria.min_humidity_gain_mg_l:
        return False
    if environment.min_inspired_temp_c is not None and metrics["inspired_temp_c"] < environment.min_inspired_temp_c:
        return False
    if metrics["pressure_drop_pa_30"] > criteria.max_pressure_pa_at_30_lpm:
        return False
    if metrics["pressure_drop_pa_60"] > criteria.max_pressure_pa_at_60_lpm:
        return False
    if metrics["inspired_co2_percent"] >= criteria.max_co2_percent:
        return False
    if metrics["dead_space_ml"] >= criteria.max_dead_space_ml:
        return False
    return True


def _rng(seed, variant_id, environment_id):
    key = f"{seed}|{variant_id}|{environment_id}".encode("utf-8")
    return random.Random(int.from_bytes(hashlib.sha256(key).digest()[:8], "big"))


def _percentile(sorted_values, q):
    if len(sorted_values) == 1:
        return sorted_values[0]
    position = (len(sorted_values) - 1) * q / 100.0
    low = math.floor(position)
    high = math.ceil(position)
    if low == high:
        return sorted_values[int(low)]
    return sorted_values[int(low)] + (sorted_values[int(high)] - sorted_values[int(low)]) * (position - low)


def _median_sample(medium):
    properties = medium_properties(medium)
    return {
        "thermal_transfer": properties.thermal_transfer.median(),
        "moisture_transfer": properties.moisture_transfer.median(),
        "permeability_m2": properties.permeability_m2.median(),
        "dead_space_ml": APPARATUS_DEAD_SPACE_ML.median(),
    }


def _property_range(medium, name):
    properties = medium_properties(medium)
    if name == "dead_space_ml":
        return APPARATUS_DEAD_SPACE_ML
    return getattr(properties, name)


def _tornado(variant, environment):
    """One-at-a-time swing of each metric when one property goes low→high (others median)."""
    base = _median_sample(variant.medium)
    swings = {}
    for name in PROPERTY_NAMES:
        span = _property_range(variant.medium, name)
        low_sample = dict(base, **{name: span.low})
        high_sample = dict(base, **{name: span.high})
        low_metrics = evaluate_sample(variant, environment, low_sample)
        high_metrics = evaluate_sample(variant, environment, high_sample)
        swings[name] = {
            metric: (low_metrics[metric], high_metrics[metric]) for metric in METRIC_NAMES
        }
    return swings


def _robustness(bands, environment, criteria):
    """Worst normalised headroom to any VARIANT-dependent criterion, and which one binds.

    Positive = comfortably inside every limit; near zero = a constraint is binding;
    negative = likely fails. Discriminates designs even when p_pass saturates at 1.0.
    Dead space and CO2 are apparatus-level (variant-independent) and are reported
    separately, not used to rank variants.
    """
    margins = [
        ((bands["humidity_gain_mg_l"][0] - criteria.min_humidity_gain_mg_l) / criteria.min_humidity_gain_mg_l, "humedad"),
        ((criteria.max_pressure_pa_at_30_lpm - bands["pressure_drop_pa_30"][2]) / criteria.max_pressure_pa_at_30_lpm, "ΔP@30"),
        ((criteria.max_pressure_pa_at_60_lpm - bands["pressure_drop_pa_60"][2]) / criteria.max_pressure_pa_at_60_lpm, "ΔP@60"),
    ]
    if environment.min_inspired_temp_c is not None:
        margins.append(
            ((bands["inspired_temp_c"][0] - environment.min_inspired_temp_c) / environment.min_inspired_temp_c, "temp_inspirada")
        )
    return min(margins, key=lambda item: item[0])


def run_variant(variant, environment, criteria, samples, seed):
    if samples < 1:
        raise ValueError("samples must be >= 1")
    properties = medium_properties(variant.medium)
    rng = _rng(seed, variant.variant_id, environment.id)
    collected = {metric: [] for metric in METRIC_NAMES}
    passes = 0
    for _ in range(samples):
        sample = {
            "thermal_transfer": properties.thermal_transfer.sample(rng),
            "moisture_transfer": properties.moisture_transfer.sample(rng),
            "permeability_m2": properties.permeability_m2.sample(rng),
            "dead_space_ml": APPARATUS_DEAD_SPACE_ML.sample(rng),
        }
        metrics = evaluate_sample(variant, environment, sample)
        if meets_criteria(metrics, environment, criteria):
            passes += 1
        for metric in METRIC_NAMES:
            collected[metric].append(metrics[metric])
    bands = {}
    for metric in METRIC_NAMES:
        ordered = sorted(collected[metric])
        bands[metric] = (
            _percentile(ordered, 5), _percentile(ordered, 50), _percentile(ordered, 95),
        )
    robustness, binding = _robustness(bands, environment, criteria)
    return VariantResult(
        variant_id=variant.variant_id, environment_id=environment.id, medium=variant.medium,
        thickness_mm=variant.thickness_mm, frontal_area_cm2=variant.frontal_area_cm2,
        samples=samples, p_pass=passes / samples,
        robustness=robustness, binding_constraint=binding, bands=bands,
        tornado=_tornado(variant, environment),
    )


def tornado_swings(result):
    """Absolute metric swing per property, derived from the tornado low/high values."""
    return {
        name: {metric: abs(high - low) for metric, (low, high) in metrics.items()}
        for name, metrics in result.tornado.items()
    }
