# Banco instrumentado HME — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `subagent-driven-development` (recommended) or `executing-plans` to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Crear banco respiratorio documentado y software capaz de convertir mediciones calibradas en decisiones automáticas de aceptación.

**Architecture:** Python calcula psicrometría, carga límites desde JSON, normaliza CSV y evalúa cada muestra. Documentación separada define sensores, calibración y perfiles respiratorios; no se energiza ni compra equipo sin autorización.

**Tech Stack:** Python 3.12, pytest, biblioteca estándar, CSV/JSON y Git.

---

## Archivos

- `pyproject.toml`: paquete y pruebas.
- `src/hme_bench/{psychrometrics,models,protocol,acceptance,acquisition}.py`: lógica separada.
- `configs/bench_protocol.json`: condiciones y límites aprobados.
- `hardware/{bom.csv,instrumentation.md,breathing-rig.md}`: banco físico.
- `tests/`: pruebas y fixtures.

### Task 1: Inicializar proyecto reproducible

**Files:**
- Create: `pyproject.toml`
- Create: `src/hme_bench/__init__.py`
- Test: `tests/test_package.py`
- Create: `.gitignore`

- [ ] **Step 1: Inicializar Git**

Run: `git init`  
Expected: repositorio vacío inicializado.

- [ ] **Step 2: Escribir prueba roja**

```python
# tests/test_package.py
def test_package_exposes_version():
    import hme_bench
    assert hme_bench.__version__ == "0.1.0"
```

- [ ] **Step 3: Crear configuración**

```toml
# pyproject.toml
[build-system]
requires = ["setuptools>=75"]
build-backend = "setuptools.build_meta"

[project]
name = "hme-bench"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = []

[project.optional-dependencies]
dev = ["pytest>=8.3"]

[tool.setuptools.packages.find]
where = ["src"]

[tool.pytest.ini_options]
pythonpath = ["src"]
testpaths = ["tests"]
```

- [ ] **Step 4: Verificar rojo**

Run: `python -m pytest tests/test_package.py -v`  
Expected: FAIL porque paquete o versión no existe.

- [ ] **Step 5: Implementar mínimo**

```python
# src/hme_bench/__init__.py
__version__ = "0.1.0"
```

```gitignore
.venv/
__pycache__/
.pytest_cache/
*.pyc
data/raw/*.csv
data/processed/*.csv
reports/*.md
.superpowers/
```

- [ ] **Step 6: Verificar y confirmar**

```powershell
python -m pytest tests/test_package.py -v
git add pyproject.toml src tests .gitignore
git commit -m "chore: inicializar banco HME reproducible"
```

Expected: 1 PASS y commit creado.

### Task 2: Implementar psicrometría

**Files:**
- Create: `src/hme_bench/psychrometrics.py`
- Test: `tests/test_psychrometrics.py`

- [ ] **Step 1: Escribir pruebas**

```python
import pytest
from hme_bench.psychrometrics import absolute_humidity_mg_l, humidity_gain_mg_l


def test_ac_22_at_20_percent_rh():
    assert absolute_humidity_mg_l(22.0, 20.0) == pytest.approx(3.88, abs=0.05)


def test_exhaled_air():
    assert absolute_humidity_mg_l(34.0, 100.0) == pytest.approx(37.52, abs=0.10)


def test_gain():
    assert humidity_gain_mg_l(3.88, 9.0) == pytest.approx(5.12)
```

- [ ] **Step 2: Verificar rojo**

Run: `python -m pytest tests/test_psychrometrics.py -v`  
Expected: FAIL por módulo inexistente.

- [ ] **Step 3: Implementar fórmulas**

```python
from math import exp


def saturation_vapor_pressure_kpa(temp_c: float) -> float:
    return 0.61078 * exp((17.2694 * temp_c) / (temp_c + 237.3))


def absolute_humidity_mg_l(temp_c: float, rh_percent: float) -> float:
    if not 0.0 <= rh_percent <= 100.0:
        raise ValueError("rh_percent must be between 0 and 100")
    vapor_hpa = saturation_vapor_pressure_kpa(temp_c) * 10.0 * rh_percent / 100.0
    return 216.7 * vapor_hpa / (temp_c + 273.15)


def humidity_gain_mg_l(inlet_mg_l: float, inspired_mg_l: float) -> float:
    return inspired_mg_l - inlet_mg_l
```

- [ ] **Step 4: Verificar y confirmar**

```powershell
python -m pytest tests/test_psychrometrics.py -v
git add src/hme_bench/psychrometrics.py tests/test_psychrometrics.py
git commit -m "feat: calcular humedad absoluta del banco"
```

Expected: 3 PASS.

### Task 3: Configurar protocolo aprobado

**Files:**
- Create: `src/hme_bench/models.py`
- Create: `src/hme_bench/protocol.py`
- Create: `configs/bench_protocol.json`
- Test: `tests/test_protocol.py`

- [ ] **Step 1: Escribir prueba de carga**

```python
from pathlib import Path
from hme_bench.protocol import load_protocol


def test_protocol_contains_approved_environments():
    protocol = load_protocol(Path("configs/bench_protocol.json"))
    assert [e.id for e in protocol.environments] == ["control", "ac_22", "ac_16", "cold_6"]
    assert protocol.limits.humidity_gain_mg_l == 5.0
    assert protocol.limits.max_co2_percent == 1.0
```

- [ ] **Step 2: Verificar rojo**

Run: `python -m pytest tests/test_protocol.py -v`  
Expected: FAIL por módulos inexistentes.

- [ ] **Step 3: Crear modelos**

```python
from dataclasses import dataclass


@dataclass(frozen=True)
class EnvironmentPoint:
    id: str
    temp_c: float
    rh_min_percent: float
    rh_max_percent: float
    min_inspired_temp_c: float | None


@dataclass(frozen=True)
class AcceptanceLimits:
    humidity_gain_mg_l: float
    max_pressure_pa_at_30_lpm: float
    max_pressure_pa_at_60_lpm: float
    max_co2_percent: float
    max_dead_space_ml: float
    min_retained_performance_percent: float


@dataclass(frozen=True)
class Protocol:
    environments: tuple[EnvironmentPoint, ...]
    flows_lpm: tuple[float, ...]
    duration_minutes: int
    limits: AcceptanceLimits
```

- [ ] **Step 4: Crear JSON exacto**

```json
{
  "environments": [
    {"id":"control","temp_c":22,"rh_min_percent":50,"rh_max_percent":50,"min_inspired_temp_c":null},
    {"id":"ac_22","temp_c":22,"rh_min_percent":20,"rh_max_percent":30,"min_inspired_temp_c":null},
    {"id":"ac_16","temp_c":16,"rh_min_percent":20,"rh_max_percent":30,"min_inspired_temp_c":20},
    {"id":"cold_6","temp_c":6,"rh_min_percent":20,"rh_max_percent":80,"min_inspired_temp_c":14}
  ],
  "flows_lpm":[15,30,60],
  "duration_minutes":240,
  "limits":{
    "humidity_gain_mg_l":5,
    "max_pressure_pa_at_30_lpm":100,
    "max_pressure_pa_at_60_lpm":200,
    "max_co2_percent":1,
    "max_dead_space_ml":50,
    "min_retained_performance_percent":80
  }
}
```

- [ ] **Step 5: Implementar cargador**

```python
import json
from pathlib import Path
from hme_bench.models import AcceptanceLimits, EnvironmentPoint, Protocol


def load_protocol(path: Path) -> Protocol:
    raw = json.loads(path.read_text(encoding="utf-8"))
    environments = tuple(EnvironmentPoint(**item) for item in raw["environments"])
    limits = AcceptanceLimits(**raw["limits"])
    flows = tuple(float(v) for v in raw["flows_lpm"])
    if flows != (15.0, 30.0, 60.0) or int(raw["duration_minutes"]) != 240:
        raise ValueError("approved flows and duration changed")
    return Protocol(environments, flows, 240, limits)
```

- [ ] **Step 6: Verificar y confirmar**

```powershell
python -m pytest tests/test_protocol.py -v
git add src/hme_bench/models.py src/hme_bench/protocol.py configs tests/test_protocol.py
git commit -m "feat: definir protocolo ambiental HME"
```

Expected: PASS.

### Task 4: Automatizar aceptación

**Files:**
- Modify: `src/hme_bench/models.py`
- Create: `src/hme_bench/acceptance.py`
- Test: `tests/test_acceptance.py`

- [ ] **Step 1: Añadir modelos de resultado**

```python
@dataclass(frozen=True)
class BenchSample:
    environment_id: str
    flow_lpm: float
    inspired_temp_c: float
    humidity_gain_mg_l: float
    pressure_drop_pa: float
    inspired_co2_percent: float
    dead_space_ml: float
    retained_performance_percent: float
    droplets_detected: bool
    particles_above_control: bool


@dataclass(frozen=True)
class AcceptanceResult:
    passed: bool
    failures: tuple[str, ...]
```

- [ ] **Step 2: Escribir pruebas**

```python
from pathlib import Path
from hme_bench.acceptance import evaluate_sample
from hme_bench.models import BenchSample
from hme_bench.protocol import load_protocol


def valid_sample(**changes):
    values = dict(environment_id="ac_16", flow_lpm=30, inspired_temp_c=21,
        humidity_gain_mg_l=5.5, pressure_drop_pa=80, inspired_co2_percent=0.7,
        dead_space_ml=40, retained_performance_percent=85,
        droplets_detected=False, particles_above_control=False)
    values.update(changes)
    return BenchSample(**values)


def test_valid_sample_passes():
    protocol = load_protocol(Path("configs/bench_protocol.json"))
    assert evaluate_sample(valid_sample(), protocol).passed


def test_droplets_and_co2_discard_sample():
    protocol = load_protocol(Path("configs/bench_protocol.json"))
    result = evaluate_sample(valid_sample(droplets_detected=True, inspired_co2_percent=1.2), protocol)
    assert result.failures == ("droplets", "co2")
```

- [ ] **Step 3: Verificar rojo**

Run: `python -m pytest tests/test_acceptance.py -v`  
Expected: FAIL por función inexistente.

- [ ] **Step 4: Implementar evaluación**

```python
from hme_bench.models import AcceptanceResult, BenchSample, Protocol


def evaluate_sample(sample: BenchSample, protocol: Protocol) -> AcceptanceResult:
    limits = protocol.limits
    env = next(e for e in protocol.environments if e.id == sample.environment_id)
    failures = []
    if sample.humidity_gain_mg_l < limits.humidity_gain_mg_l: failures.append("humidity")
    if env.min_inspired_temp_c is not None and sample.inspired_temp_c < env.min_inspired_temp_c: failures.append("temperature")
    p_limit = limits.max_pressure_pa_at_60_lpm if sample.flow_lpm == 60 else limits.max_pressure_pa_at_30_lpm
    if sample.pressure_drop_pa >= p_limit: failures.append("pressure")
    if sample.droplets_detected: failures.append("droplets")
    if sample.inspired_co2_percent >= limits.max_co2_percent: failures.append("co2")
    if sample.dead_space_ml >= limits.max_dead_space_ml: failures.append("dead_space")
    if sample.particles_above_control: failures.append("particles")
    if sample.retained_performance_percent < limits.min_retained_performance_percent: failures.append("retention")
    return AcceptanceResult(not failures, tuple(failures))
```

- [ ] **Step 5: Verificar y confirmar**

```powershell
python -m pytest tests/test_acceptance.py -v
git add src/hme_bench/models.py src/hme_bench/acceptance.py tests/test_acceptance.py
git commit -m "feat: automatizar descarte de variantes HME"
```

Expected: 2 PASS.

### Task 5: Documentar banco físico

**Files:**
- Create: `hardware/bom.csv`
- Create: `hardware/instrumentation.md`
- Create: `hardware/breathing-rig.md`

- [ ] **Step 1: Crear BOM funcional sin compras**

```csv
id,qty,function,minimum_spec,calibration_evidence
FLOW-01,1,flujo bidireccional,-100 a 100 L/min; error <=2%,comparación con patrón
DP-01,1,presión diferencial,-500 a 500 Pa; error <=1 Pa,cero por corrida
TRH-IN-01,1,TRH entrada,-20 a 50 C; error <=0.3 C y <=2% HR,sal saturada y termómetro patrón
TRH-MASK-01,1,TRH inspirada,-20 a 50 C; error <=0.3 C y <=2% HR,misma calibración
CO2-01,1,CO2 inspirado,0 a 5%; respuesta <=1 s,gas cero y patrón certificado
MASS-01,1,masa cartucho,0 a 500 g; resolución <=0.01 g,pesas patrón
PART-01,1,partículas,contador óptico o filtro gravimétrico,blanco por sesión
LUNG-01,1,simulador,0.3 a 1.5 L/ciclo; 8 a 30 rpm,verificación volumétrica
ENV-01,1,recinto,6 a 22 C; 20 a 80% HR,registro independiente
EXH-01,1,exhalación,34 +/-1 C; 95 a 100% HR,TRH de referencia
```

- [ ] **Step 2: Documentar cadena**

```text
recinto -> TRH-IN -> mascarilla/cabezal -> TRH-MASK -> pulmón
                              |-> FLOW, DP, CO2 y PART
pulmón -> EXH -> mascarilla/cabezal durante exhalación
```

Registrar flujo, presión y CO₂ a 10 Hz o más. Registrar TRH a máxima frecuencia soportada y documentar tiempo de respuesta.

- [ ] **Step 3: Documentar perfiles**

```text
Reposo: 0.5 L, 12 ciclos/min, I:E 1:2.
Moderado: 1.0 L, 20 ciclos/min, I:E 1:1.5.
Presión: flujos constantes 15, 30 y 60 L/min.
Exhalación: 34 +/-1 C, 95–100% HR.
```

- [ ] **Step 4: Verificar y confirmar**

```powershell
(Import-Csv hardware/bom.csv).Count
rg -n "Reposo|Moderado|15, 30 y 60" hardware/breathing-rig.md
git add hardware
git commit -m "docs: especificar banco respiratorio HME"
```

Expected: 10 filas y tres perfiles encontrados.

### Task 6: Ingerir mediciones

**Files:**
- Create: `src/hme_bench/acquisition.py`
- Create: `tests/fixtures/sample_run.csv`
- Test: `tests/test_acquisition.py`

- [ ] **Step 1: Crear fixture y prueba**

```csv
timestamp_s,environment_id,flow_lpm,inlet_temp_c,inlet_rh_percent,inspired_temp_c,inspired_rh_percent
0.0,ac_16,30.0,16.0,25.0,21.0,50.0
0.1,ac_16,30.1,16.0,25.1,21.1,50.2
```

```python
from pathlib import Path
from hme_bench.acquisition import read_samples


def test_read_samples_converts_absolute_humidity():
    rows = read_samples(Path("tests/fixtures/sample_run.csv"))
    assert len(rows) == 2
    assert rows[0]["inspired_humidity_mg_l"] > rows[0]["inlet_humidity_mg_l"]
```

- [ ] **Step 2: Verificar rojo**

Run: `python -m pytest tests/test_acquisition.py -v`  
Expected: FAIL por función inexistente.

- [ ] **Step 3: Implementar lector**

```python
import csv
from pathlib import Path
from hme_bench.psychrometrics import absolute_humidity_mg_l


def read_samples(path: Path) -> list[dict[str, float | str]]:
    output = []
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            parsed = {"environment_id": row["environment_id"]}
            parsed.update({k: float(v) for k, v in row.items() if k != "environment_id"})
            parsed["inlet_humidity_mg_l"] = absolute_humidity_mg_l(parsed["inlet_temp_c"], parsed["inlet_rh_percent"])
            parsed["inspired_humidity_mg_l"] = absolute_humidity_mg_l(parsed["inspired_temp_c"], parsed["inspired_rh_percent"])
            output.append(parsed)
    return output
```

- [ ] **Step 4: Verificar puerta 01**

```powershell
python -m pytest -v
git add src/hme_bench/acquisition.py tests
git commit -m "feat: normalizar mediciones del banco HME"
git status --short
```

Expected: todas las pruebas PASS y árbol limpio. No iniciar Plan 02 sin calibraciones documentadas.
