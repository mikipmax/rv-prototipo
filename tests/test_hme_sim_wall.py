"""Guard: the acceptance gate must never depend on the simulation (one-way wall)."""

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
GATE_DIR = ROOT / "src/hme_bench"


@pytest.mark.parametrize("source", sorted(GATE_DIR.glob("*.py")), ids=lambda p: p.name)
def test_no_gate_module_imports_the_simulation(source):
    text = source.read_text(encoding="utf-8")
    assert "hme_sim" not in text, f"{source.name} must not reference hme_sim"


def test_simulation_stamp_exists():
    from hme_sim import SIMULATED_STAMP

    assert "SIMULADO" in SIMULATED_STAMP
    assert "NO ES EVIDENCIA" in SIMULATED_STAMP
