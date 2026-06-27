"""Uncertain medium-property library for HME screening (SIMULADO).

All values are broad literature/datasheet ESTIMATES, not measurements: the bench has not
produced any property yet. Ranges are intentionally wide; the Monte-Carlo and the
sensitivity tornado exist precisely to expose how much this uncertainty matters and what
to measure first. Units:
  - thermal_transfer / moisture_transfer: lumped NTU coefficient [lpm / (cm² · mm)],
    so that NTU = transfer · area_cm2 · thickness_mm / flow_lpm is dimensionless.
  - permeability_m2: Darcy permeability in m².
  - APPARATUS_DEAD_SPACE_ML: apparatus dead space in mL (frame geometry, medium-independent).
"""

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class Range:
    low: float
    high: float
    source: str

    def validate(self):
        for value in (self.low, self.high):
            if not math.isfinite(value):
                raise ValueError("range bounds must be finite")
        if self.low <= 0:
            raise ValueError("range low bound must be positive")
        if self.high < self.low:
            raise ValueError("range high bound must be >= low bound")
        return self

    def median(self):
        return (self.low + self.high) / 2.0

    def sample(self, rng):
        return rng.uniform(self.low, self.high)


@dataclass(frozen=True)
class MediumProperties:
    name: str
    thermal_transfer: Range
    moisture_transfer: Range
    permeability_m2: Range


_LIT = "estimación de literatura — rango amplio, calibrar con banco"

MEDIA = {
    "cellulose": MediumProperties(
        name="cellulose",
        thermal_transfer=Range(0.30, 0.50, _LIT),
        moisture_transfer=Range(0.30, 0.50, _LIT),
        permeability_m2=Range(3e-10, 8e-10, _LIT),
    ),
    "polyester_spacer": MediumProperties(
        name="polyester_spacer",
        thermal_transfer=Range(0.12, 0.22, _LIT),
        moisture_transfer=Range(0.08, 0.16, _LIT),
        permeability_m2=Range(2e-9, 6e-9, _LIT),
    ),
    "hybrid": MediumProperties(
        name="hybrid",
        thermal_transfer=Range(0.22, 0.38, _LIT),
        moisture_transfer=Range(0.20, 0.34, _LIT),
        permeability_m2=Range(8e-10, 2e-9, _LIT),
    ),
}

APPARATUS_DEAD_SPACE_ML = Range(28.0, 46.0, _LIT)


def medium_properties(name):
    if name not in MEDIA:
        raise ValueError(f"unknown medium: {name}")
    return MEDIA[name]
