"""Evaluación estricta del bypass HME; exclusivamente para banco."""

from dataclasses import dataclass
import csv
import hashlib
import io
import math
import os
from pathlib import Path
import re
import tempfile
from typing import Iterable


CONDITIONS = ("dry", "wet", "blocked")
FLOWS = (30, 60)
SHA256_RE = re.compile(r"[0-9a-fA-F]{64}\Z")
BYPASS_SEQUENCE_SCHEMA_VERSION = "bypass-sequence-v1"
CANONICAL_BYPASS_OBSERVATIONS = tuple(
    (flow, condition, cycle)
    for flow in FLOWS
    for condition, count in (("dry", 100), ("wet", 20), ("blocked", 20))
    for cycle in range(1, count + 1)
)


def expected_bypass_sequence(seed: int) -> tuple[tuple[int, str, int], ...]:
    """Return the reproducible 280-run permutation for ``seed``.

    Ordering is independent of Python's pseudo-random implementation: each
    canonical observation is keyed by SHA-256 and the tuple is the tie-breaker.
    """
    if type(seed) is not int:
        raise TypeError("seed")

    def ordering_key(item: tuple[int, str, int]) -> tuple[bytes, tuple[int, str, int]]:
        flow, condition, cycle = item
        material = (
            f"{BYPASS_SEQUENCE_SCHEMA_VERSION}|{seed}|{flow}|{condition}|{cycle}"
        ).encode("utf-8")
        return hashlib.sha256(material).digest(), item

    return tuple(sorted(CANONICAL_BYPASS_OBSERVATIONS, key=ordering_key))


def write_bypass_schedule(path: object, configuration_id: str, seed: int) -> str:
    """Atomically write a frozen CSV schedule and return its SHA-256."""
    _required_text("configuration_id", configuration_id)
    sequence = expected_bypass_sequence(seed)
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(
        (
            "schema_version",
            "configuration_id",
            "random_seed",
            "sequence_index",
            "flow_lpm",
            "condition",
            "cycle",
        )
    )
    for index, (flow, condition, cycle) in enumerate(sequence, start=1):
        writer.writerow(
            (
                BYPASS_SEQUENCE_SCHEMA_VERSION,
                configuration_id,
                seed,
                index,
                flow,
                condition,
                cycle,
            )
        )
    payload = buffer.getvalue().encode("utf-8")
    descriptor, temporary_name = tempfile.mkstemp(
        dir=str(destination.parent), prefix=f".{destination.name}.", suffix=".tmp"
    )
    try:
        with os.fdopen(descriptor, "wb") as temporary:
            temporary.write(payload)
            temporary.flush()
            os.fsync(temporary.fileno())
        os.replace(temporary_name, destination)
    except BaseException:
        try:
            os.unlink(temporary_name)
        except FileNotFoundError:
            pass
        raise
    return hashlib.sha256(payload).hexdigest()


def _number(name: str, value: object, *, positive: bool = False) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(name)
    if not math.isfinite(float(value)):
        raise ValueError(name)
    if positive and value <= 0:
        raise ValueError(name)
    if not positive and value < 0:
        raise ValueError(name)


def _required_text(name: str, value: object) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(name)


def _optional_text(name: str, value: object) -> None:
    if not isinstance(value, str):
        raise TypeError(name)


def _sha256(name: str, value: object) -> None:
    if not isinstance(value, str) or SHA256_RE.fullmatch(value) is None:
        raise ValueError(name)


@dataclass(frozen=True)
class BypassProtocol:
    pressure_limits_pa: object
    design_margin_pa: object
    required_cycles: object
    maximum_post_close_leak_lpm: float

    def validate(self) -> None:
        if dict(self.pressure_limits_pa) != {30: 100.0, 60: 200.0}:
            raise ValueError("límites alterados")
        if dict(self.design_margin_pa) != {30: 80.0, 60: 160.0}:
            raise ValueError("márgenes alterados")
        if dict(self.required_cycles) != {"dry": 100, "wet": 20, "blocked": 20}:
            raise ValueError("conteos alterados")
        if self.maximum_post_close_leak_lpm != 0.5:
            raise ValueError("fuga alterada")


BASELINE_PROTOCOL = BypassProtocol(
    {30: 100.0, 60: 200.0},
    {30: 80.0, 60: 160.0},
    {"dry": 100, "wet": 20, "blocked": 20},
    0.5,
)


@dataclass(frozen=True)
class BypassObservation:
    configuration_id: str
    coupon_id: str
    coupon_material: str
    cad_revision: str
    membrane_lot: str
    membrane_material: str
    membrane_thickness_mm: float
    clamp_id: str
    clamp_preload_n: float
    condition: str
    flow_lpm: int
    cycle: int
    random_seed: int
    sequence_index: int
    initial_flow_lpm: float
    opening_pressure_pa: float
    system_pressure_after_open_pa: float
    closing_pressure_pa: float
    post_close_leak_test_pressure_pa: float
    post_close_leak_lpm: float
    stuck: bool
    droplets: bool
    particles: bool
    calibration_valid: bool
    zero_valid: bool
    leak_check_valid: bool
    run_valid: bool
    raw_sha256: str
    calibration_sha256: str
    leak_check_sha256: str
    wetting_water_mass_g: float
    wetting_instrument_id: str
    wetting_instrument_sha256: str
    wetting_duration_s: float
    blocked_plug_id: str
    blocked_verified: bool

    def __post_init__(self) -> None:
        for name in (
            "configuration_id",
            "coupon_id",
            "coupon_material",
            "cad_revision",
            "membrane_lot",
            "membrane_material",
            "clamp_id",
        ):
            _required_text(name, getattr(self, name))
        _number("membrane_thickness_mm", self.membrane_thickness_mm, positive=True)
        _number("clamp_preload_n", self.clamp_preload_n)
        if self.condition not in CONDITIONS:
            raise ValueError("condition")
        if type(self.flow_lpm) is not int or self.flow_lpm not in FLOWS:
            raise ValueError("flow_lpm")
        if type(self.cycle) is not int or self.cycle <= 0:
            raise ValueError("cycle")
        if type(self.random_seed) is not int:
            raise TypeError("random_seed")
        if type(self.sequence_index) is not int or self.sequence_index <= 0:
            raise ValueError("sequence_index")
        for name in (
            "initial_flow_lpm",
            "opening_pressure_pa",
            "system_pressure_after_open_pa",
            "closing_pressure_pa",
            "post_close_leak_test_pressure_pa",
            "post_close_leak_lpm",
        ):
            _number(name, getattr(self, name))
        for name in (
            "stuck",
            "droplets",
            "particles",
            "calibration_valid",
            "zero_valid",
            "leak_check_valid",
            "run_valid",
            "blocked_verified",
        ):
            if type(getattr(self, name)) is not bool:
                raise TypeError(name)
        for name in ("raw_sha256", "calibration_sha256", "leak_check_sha256"):
            _sha256(name, getattr(self, name))
        _number("wetting_water_mass_g", self.wetting_water_mass_g)
        _number("wetting_duration_s", self.wetting_duration_s)
        for name in ("wetting_instrument_id", "wetting_instrument_sha256", "blocked_plug_id"):
            _optional_text(name, getattr(self, name))
        self._validate_condition_evidence()

    def _validate_condition_evidence(self) -> None:
        if self.condition == "wet":
            if self.wetting_water_mass_g <= 0 or self.wetting_duration_s <= 0:
                raise ValueError("wetting controls")
            _required_text("wetting_instrument_id", self.wetting_instrument_id)
            _sha256("wetting_instrument_sha256", self.wetting_instrument_sha256)
        elif any(
            (
                self.wetting_water_mass_g != 0,
                self.wetting_instrument_id != "",
                self.wetting_instrument_sha256 != "",
                self.wetting_duration_s != 0,
            )
        ):
            raise ValueError("wetting controls only valid for wet")

        if self.condition == "blocked":
            _required_text("blocked_plug_id", self.blocked_plug_id)
            if not self.blocked_verified:
                raise ValueError("blocked_verified")
        elif self.blocked_plug_id != "" or self.blocked_verified:
            raise ValueError("blocked controls only valid for blocked")

    @property
    def configuration_identity(self) -> tuple[object, ...]:
        return (
            self.configuration_id,
            self.coupon_id,
            self.coupon_material,
            self.cad_revision,
            self.membrane_lot,
            self.membrane_material,
            self.membrane_thickness_mm,
            self.clamp_id,
            self.clamp_preload_n,
            self.random_seed,
        )


@dataclass(frozen=True)
class BypassResult:
    passed: bool
    observations_evaluated: int
    failures: tuple[str, ...]


def evaluate_configuration(
    rows: Iterable[BypassObservation], protocol: BypassProtocol = BASELINE_PROTOCOL
) -> BypassResult:
    protocol.validate()
    observations = list(rows)
    failures: list[str] = []
    seen: set[tuple[str, int, int]] = set()
    expected = {
        (condition, flow, cycle)
        for flow in FLOWS
        for condition, count in protocol.required_cycles.items()
        for cycle in range(1, count + 1)
    }

    if len({row.configuration_identity for row in observations}) > 1:
        failures.append("campaña mezcla configuraciones")

    sequence = [row.sequence_index for row in observations]
    if len(sequence) != len(set(sequence)):
        failures.append("índice de secuencia duplicado")
    if set(sequence) != set(range(1, len(expected) + 1)):
        failures.append("secuencia exacta requerida: 1..280")

    if len(observations) == len(expected) and (
        len(sequence) != len(set(sequence))
        or set(sequence) != set(range(1, len(expected) + 1))
    ):
        raise ValueError("secuencia exacta requerida: sequence_index 1..280 sin duplicados")

    # The schedule is an input-control gate, not an acceptance criterion.
    # Reject a complete campaign whose indexed observations do not match the
    # permutation frozen from its seed before inspecting any measurements.
    seeds = {row.random_seed for row in observations}
    if (
        len(observations) == len(expected)
        and len(seeds) == 1
        and set(sequence) == set(range(1, len(expected) + 1))
    ):
        indexed = {row.sequence_index: row for row in observations}
        expected_sequence = expected_bypass_sequence(next(iter(seeds)))
        for index, expected_observation in enumerate(expected_sequence, start=1):
            row = indexed[index]
            actual_observation = (row.flow_lpm, row.condition, row.cycle)
            if actual_observation != expected_observation:
                raise ValueError(
                    "secuencia no coincide con permutación esperada "
                    f"en sequence_index {index}: {actual_observation!r} != "
                    f"{expected_observation!r}"
                )

    for row in observations:
        key = (row.condition, row.flow_lpm, row.cycle)
        context = f"{row.condition}/{row.flow_lpm}/ciclo {row.cycle}"
        if key in seen:
            failures.append(f"{context}: duplicado")
        seen.add(key)
        if key not in expected:
            failures.append(f"{context}: extra")
        limit = protocol.pressure_limits_pa[row.flow_lpm]
        checks = (
            (not 0 <= row.opening_pressure_pa < limit, "apertura"),
            (not 0 <= row.system_pressure_after_open_pa < limit, "sistema tras abrir"),
            (not 0 <= row.closing_pressure_pa < row.opening_pressure_pa, "cierre"),
            (not 19.5 <= row.post_close_leak_test_pressure_pa <= 20.5, "presión prueba fuga"),
            (not 0 <= row.post_close_leak_lpm <= protocol.maximum_post_close_leak_lpm, "fuga"),
            (row.initial_flow_lpm != 0, "rampa no inició en cero"),
            (row.stuck, "atasco"),
            (row.droplets, "gotas"),
            (row.particles, "partículas"),
            (not row.calibration_valid, "calibración"),
            (not row.zero_valid, "puesta a cero"),
            (not row.leak_check_valid, "prueba fugas"),
            (not row.run_valid, "corrida"),
        )
        failures.extend(f"{context}: {label}" for failed, label in checks if failed)

    missing = expected - seen
    extras = seen - expected
    if missing or extras or len(observations) != len(expected):
        failures.append(f"cobertura exacta: faltantes {len(missing)}, extras {len(extras)}")
    return BypassResult(not failures, len(observations), tuple(failures))
