"""HME design-screening simulation (SIMULADO).

SIMULADO — NO ES EVIDENCIA FÍSICA. This package estimates approximate per-breath
performance to *prioritise which cartridges to prototype*. Its results never feed the
acceptance gate (`hme_bench.finalists`/`acceptance`) and must not be used for clinical
decisions. Dependency direction is one-way: this package may read `hme_bench.protocol`
and `hme_bench.psychrometrics`; the gate never imports `hme_sim`.
"""

SIMULATED_STAMP = (
    "SIMULADO — NO ES EVIDENCIA FÍSICA. No alimenta el gate de aceptación. "
    "No usar para decisiones clínicas."
)
