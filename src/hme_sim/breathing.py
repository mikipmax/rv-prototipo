"""Breathing patterns and physiological exhaled-air constants (SIMULADO).

Only low/moderate activity is in scope, consistent with the device's intended use. The
two presets map to the bench flows the protocol exercises (30 and 60 L/min).
"""

import math
from dataclasses import dataclass

# End-tidal exhaled air, literature physiological values (estimates).
EXHALED_TEMP_C = 34.0
EXHALED_RH_PERCENT = 95.0
EXHALED_CO2_PERCENT = 4.5
AMBIENT_CO2_PERCENT = 0.04


@dataclass(frozen=True)
class BreathingPattern:
    tidal_volume_ml: float
    breaths_per_min: float
    bench_flow_lpm: float

    def validate(self):
        for field in ("tidal_volume_ml", "breaths_per_min", "bench_flow_lpm"):
            value = getattr(self, field)
            if not math.isfinite(value) or value <= 0:
                raise ValueError(f"{field} must be a finite positive number")
        return self


def minute_ventilation_l(pattern):
    """Minute ventilation in litres = tidal volume × breathing rate."""
    pattern.validate()
    return pattern.tidal_volume_ml * pattern.breaths_per_min / 1000.0


ACTIVITY = {
    "baja": BreathingPattern(tidal_volume_ml=500, breaths_per_min=14, bench_flow_lpm=30),
    "moderada": BreathingPattern(tidal_volume_ml=800, breaths_per_min=20, bench_flow_lpm=60),
}
