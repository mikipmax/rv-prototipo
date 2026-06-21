# Integración y validación de mascarilla HME — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `subagent-driven-development` (recommended) or `executing-plans` to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Integrar cartucho y bypass aprobados en una mascarilla naso-oral de banco y producir comparación final de cuatro horas.

**Architecture:** Un adaptador rígido de banco representa la interfaz naso-oral; un cuerpo textil desmontable porta cartucho y dos bypass laterales. La integración se acepta por volumen, fuga, retirada, humedad, temperatura, presión, CO₂, gotas, partículas y estabilidad.

**Tech Stack:** OpenSCAD, banco del Plan 01, componentes aprobados en Plan 02, Python/pytest, CSV/Markdown y Git.

---

### Task 1: Crear adaptador naso-oral de banco

**Files:**
- Create: `cad/mask_adapter.scad`
- Create: `hardware/mask-integration.md`
- Create: `data/templates/mask_fit_results.csv`

- [ ] **Step 1: Crear adaptador paramétrico**

```scad
// cad/mask_adapter.scad
outer_w = 100;
outer_h = 75;
plate = 3;
port_d = 22;
difference() {
  cube([outer_w, outer_h, plate], center=true);
  cylinder(d=port_d, h=plate+2, center=true, $fn=64);
}
```

- [ ] **Step 2: Crear plantilla**

```csv
mask_id,cartridge_variant,dead_space_ml,leak_percent_30_lpm,leak_percent_60_lpm,removal_time_s,passed
M01,V01,,,,,
```

- [ ] **Step 3: Documentar montaje**

`hardware/mask-integration.md` debe fijar:

1. Cartucho centrado frente a nariz y boca.
2. Dos bypass laterales físicamente independientes.
3. Volumen por desplazamiento de agua solo en réplica sellada sin electrónica.
4. Objetivo de volumen menor de 50 mL.
5. Fuga por diferencia entre flujo suministrado y recuperado a 30 y 60 L/min.
6. Retirada con una mano en menos de dos segundos sobre cabezal.
7. Cuerpo textil reutilizable; cartucho de un solo uso inicial.
8. Prohibición de uso humano.

- [ ] **Step 4: Renderizar y revisar**

```powershell
openscad -o reports/mask_adapter.stl cad/mask_adapter.scad
rg -n "dos bypass|50 mL|dos segundos|uso humano" hardware/mask-integration.md
```

Expected: STL válido y cuatro controles encontrados.

- [ ] **Step 5: Confirmar**

```powershell
git add cad/mask_adapter.scad hardware/mask-integration.md data/templates/mask_fit_results.csv
git commit -m "feat: integrar interfaz naso-oral de banco"
```

### Task 2: Automatizar informe por variante

**Files:**
- Create: `src/hme_bench/report.py`
- Create: `scripts/run_protocol.py`
- Test: `tests/test_report.py`

- [ ] **Step 1: Escribir prueba roja**

```python
from hme_bench.models import AcceptanceResult
from hme_bench.report import render_summary


def test_report_names_failures():
    text = render_summary("M01", AcceptanceResult(False, ("pressure", "co2")))
    assert "M01" in text
    assert "DESCARTADA" in text
    assert "pressure, co2" in text
```

- [ ] **Step 2: Verificar rojo**

Run: `python -m pytest tests/test_report.py -v`  
Expected: FAIL por módulo inexistente.

- [ ] **Step 3: Implementar informe**

```python
from hme_bench.models import AcceptanceResult


def render_summary(variant_id: str, result: AcceptanceResult) -> str:
    status = "APROBADA PARA REVISIÓN" if result.passed else "DESCARTADA"
    failures = "ninguna" if result.passed else ", ".join(result.failures)
    return f"# Variante {variant_id}\n\nEstado: **{status}**\n\nFallos: {failures}\n"
```

```python
# scripts/run_protocol.py
import argparse
from pathlib import Path
from hme_bench.models import AcceptanceResult
from hme_bench.report import render_summary


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("variant_id")
    parser.add_argument("--passed", action="store_true")
    parser.add_argument("--failure", action="append", default=[])
    args = parser.parse_args()
    result = AcceptanceResult(args.passed, tuple(args.failure))
    Path("reports").mkdir(exist_ok=True)
    Path(f"reports/{args.variant_id}.md").write_text(
        render_summary(args.variant_id, result), encoding="utf-8")


if __name__ == "__main__":
    main()
```

- [ ] **Step 4: Verificar y confirmar**

```powershell
python -m pytest tests/test_report.py -v
python scripts/run_protocol.py M01 --failure pressure --failure co2
rg -n "DESCARTADA|pressure, co2" reports/M01.md
git add src/hme_bench/report.py scripts/run_protocol.py tests/test_report.py
git commit -m "feat: generar informe de aceptación HME"
```

Expected: PASS e informe con ambos fallos.

### Task 3: Validar forma, fuga y fallos

**Files:**
- Create: `hardware/mask-failure-tests.md`
- Generate: `reports/mask-fit-comparison.md`

- [ ] **Step 1: Ejecutar tres réplicas de integración**

Por cada mascarilla registrar volumen, fugas a 30/60 L/min y retirada, usando la plantilla. Ninguna réplica puede superar 50 mL ni dos segundos.

- [ ] **Step 2: Probar fallos**

`hardware/mask-failure-tests.md` debe ordenar:

1. Cartucho seco nominal.
2. Cartucho saturado con agua destilada hasta masa final de prueba de cuatro horas.
3. Obstrucción del 50% del área frontal.
4. Obstrucción completa.
5. Fuga intencional en puente nasal.
6. Veinte ciclos de retirada y reinstalación.

En estados 2–4, cada bypass debe abrir antes de exceder 100 Pa a 30 L/min o 200 Pa a 60 L/min.

- [ ] **Step 3: Crear comparación**

`reports/mask-fit-comparison.md` debe contener una fila por réplica y columnas: volumen, fuga 30, fuga 60, retirada, bypass seco, bypass mojado, bypass obstruido y resultado.

- [ ] **Step 4: Revisar y confirmar**

```powershell
rg -n "50%|completa|Veinte ciclos|100 Pa|200 Pa" hardware/mask-failure-tests.md
git add hardware/mask-failure-tests.md reports/mask-fit-comparison.md
git commit -m "test: validar fallos de mascarilla HME"
```

Expected: cinco controles encontrados; cualquier fallo descarta integración.

### Task 4: Ejecutar protocolo ambiental integral

**Files:**
- Create: `docs/final-bench-protocol.md`
- Generate: `data/raw/*.csv`
- Generate: `data/processed/*.csv`
- Generate: `reports/final-comparison.md`

- [ ] **Step 1: Congelar orden de corrida**

`docs/final-bench-protocol.md` debe ordenar:

1. Calibración y blancos.
2. Control sin mascarilla.
3. HME comercial.
4. Prototipo a 22 °C/50% HR.
5. Prototipo a 22 °C/20–30% HR.
6. Prototipo a 16 °C/20–30% HR.
7. Prototipo a 6 °C con HR registrada.
8. Cuatro horas en peor ambiente observado.
9. Cartucho mojado y obstruido.
10. Repetición completa con tres cartuchos físicos.

- [ ] **Step 2: Ejecutar y preservar datos**

Cada corrida usa nombre `YYYYMMDD_HHMM_environment_mask_replicate.csv`. No sobrescribir `data/raw`. Normalizar a `data/processed` mediante `read_samples`.

- [ ] **Step 3: Generar comparación**

`reports/final-comparison.md` debe incluir por variante: ganancia mg/L, temperatura inspirada, presión 30/60, CO₂, volumen, gotas, partículas, rendimiento a cuatro horas, bypass y estado. Cualquier fallo produce `DESCARTADA`.

- [ ] **Step 4: Verificar criterios**

```powershell
rg -n "22 °C/20–30%|16 °C/20–30%|6 °C|Cuatro horas|tres cartuchos" docs/final-bench-protocol.md
rg -n "5 mg/L|100 Pa|200 Pa|1%|50 mL|DESCARTADA" reports/final-comparison.md
```

Expected: cinco ambientes/repeticiones y seis criterios encontrados.

- [ ] **Step 5: Confirmar**

```powershell
git add docs/final-bench-protocol.md data/processed reports/final-comparison.md
git commit -m "test: ejecutar validación ambiental HME"
```

### Task 5: Cerrar expediente sin autorizar humanos

**Files:**
- Create: `docs/safety-gate.md`
- Create: `docs/bench-handoff.md`

- [ ] **Step 1: Crear puerta de seguridad**

`docs/safety-gate.md` debe contener casillas para humedad, temperatura, presión, CO₂, volumen, partículas, gotas, cuatro horas, bypass, retirada y tres réplicas. Debe terminar exactamente:

```text
Este resultado autoriza únicamente revisión médica, ética y regulatoria.
No autoriza uso humano, comercialización ni afirmaciones terapéuticas.
```

- [ ] **Step 2: Crear handoff**

`docs/bench-handoff.md` debe enlazar especificación, tres planes, BOM, calibraciones, datos crudos, datos procesados, informes, CAD y registro de desviaciones.

- [ ] **Step 3: Ejecutar auditoría final**

```powershell
python -m pytest -v
rg -n "No autoriza uso humano" docs/safety-gate.md
rg -n "especificación|BOM|datos crudos|informes|CAD|desviaciones" docs/bench-handoff.md
git status --short
```

Expected: todas las pruebas PASS, frase de seguridad presente, seis enlaces documentales y solo artefactos de datos deliberadamente no versionados.

- [ ] **Step 4: Confirmar entrega**

```powershell
git add docs hardware configs cad experiments src tests scripts data/templates reports
git commit -m "docs: cerrar expediente de prototipo HME de banco"
git status --short
```

Expected: commit creado y árbol limpio.

## Puerta posterior

Si y solo si todo pasa, abrir proyecto separado para análisis regulatorio, biocompatibilidad y protocolo clínico con revisión por otorrinolaringología o alergología. Este plan termina antes de cualquier prueba humana.
