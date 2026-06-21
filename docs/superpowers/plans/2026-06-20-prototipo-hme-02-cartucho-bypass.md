# Cartucho HME y bypass — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `subagent-driven-development` (recommended) or `executing-plans` to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Comparar 12 cartuchos pasivos y validar un bypass que mantenga presión segura en seco, mojado y obstruido.

**Architecture:** Un marco paramétrico aloja tres familias de medio HME en dos espesores y dos áreas. Cada variante se prueba primero 20 minutos; solo supervivientes pasan a cuatro horas. El bypass se valida aparte antes de integrar ambos.

**Tech Stack:** OpenSCAD, CSV, banco aprobado en Plan 01 y Git.

---

### Task 1: Crear matriz experimental

**Files:**
- Create: `experiments/generate_cartridge_matrix.py`
- Create: `experiments/cartridge_matrix.csv`
- Test: `tests/test_cartridge_matrix.py`

- [ ] **Step 1: Escribir prueba roja**

```python
import csv
from pathlib import Path


def test_matrix_has_12_unique_variants_and_three_replicates():
    rows = list(csv.DictReader(Path("experiments/cartridge_matrix.csv").open(encoding="utf-8")))
    assert len(rows) == 12
    assert len({row["variant_id"] for row in rows}) == 12
    assert {row["replicates"] for row in rows} == {"3"}
```

- [ ] **Step 2: Verificar rojo**

Run: `python -m pytest tests/test_cartridge_matrix.py -v`  
Expected: FAIL porque CSV no existe.

- [ ] **Step 3: Implementar generador**

```python
import csv
from itertools import product
from pathlib import Path


def main() -> None:
    Path("experiments").mkdir(exist_ok=True)
    with Path("experiments/cartridge_matrix.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["variant_id", "medium", "thickness_mm", "frontal_area_cm2", "replicates"])
        values = product(["cellulose", "polyester_spacer", "hybrid"], [4, 8], [24, 36])
        for index, (medium, thickness, area) in enumerate(values, start=1):
            writer.writerow([f"V{index:02d}", medium, thickness, area, 3])


if __name__ == "__main__":
    main()
```

- [ ] **Step 4: Generar, verificar y confirmar**

```powershell
python experiments/generate_cartridge_matrix.py
python -m pytest tests/test_cartridge_matrix.py -v
git add experiments tests/test_cartridge_matrix.py
git commit -m "feat: definir matriz de cartuchos HME"
```

Expected: PASS y 12 variantes.

### Task 2: Diseñar marco de cartucho

**Files:**
- Create: `cad/cartridge_frame.scad`
- Create: `hardware/cartridge-assembly.md`

- [ ] **Step 1: Crear marco paramétrico**

```scad
// cad/cartridge_frame.scad
width = 60;
height = 40;
depth = 8;
wall = 1.5;

difference() {
  cube([width, height, depth], center=true);
  cube([width - 2*wall, height - 2*wall, depth + 1], center=true);
}
```

- [ ] **Step 2: Documentar ensamblaje exacto**

`hardware/cartridge-assembly.md` debe exigir, en este orden:

1. Malla interior antidesprendimiento.
2. Medio HME sin sales, nanopartículas, perfumes, aceites ni fármacos.
3. Malla exterior hidrófoba permeable.
4. Cierre mecánico reversible para banco, sin adhesivo expuesto al flujo.
5. Acondicionamiento seco 24 h en recipiente cerrado; desecante separado físicamente.
6. Masa inicial con resolución de 0.01 g.

- [ ] **Step 3: Renderizar y revisar**

```powershell
openscad -o reports/cartridge_frame.stl cad/cartridge_frame.scad
rg -n "Malla interior|sin sales|24 h|0.01 g" hardware/cartridge-assembly.md
```

Expected: STL válido y cuatro controles encontrados.

- [ ] **Step 4: Confirmar**

```powershell
git add cad/cartridge_frame.scad hardware/cartridge-assembly.md
git commit -m "feat: diseñar marco de cartucho HME"
```

### Task 3: Cribado corto de cartuchos

**Files:**
- Create: `hardware/cartridge-screening.md`
- Create: `data/templates/cartridge_results.csv`

- [ ] **Step 1: Crear plantilla**

```csv
run_id,variant_id,replicate,environment_id,flow_lpm,duration_min,temp_out_c,humidity_gain_mg_l,pressure_pa,co2_percent,droplets,particles_above_control,passed
R001,V01,1,ac_16,30,20,,,,,,,
```

- [ ] **Step 2: Documentar protocolo corto**

`hardware/cartridge-screening.md` debe fijar:

1. Blanco sin medio y HME comercial por sesión.
2. Orden aleatorio de 36 cartuchos físicos.
3. Corridas de 20 min en `ac_16` a 30 L/min.
4. Descarte inmediato por gotas, partículas, presión >=100 Pa, CO₂ >=1%, humedad <5 mg/L o temperatura <20 °C.
5. Repetición a 60 L/min solo para supervivientes; presión debe ser <200 Pa.
6. Las tres réplicas deben pasar.

- [ ] **Step 3: Verificar documentación**

```powershell
rg -n "36 cartuchos|20 min|100 Pa|200 Pa|tres réplicas" hardware/cartridge-screening.md
```

Expected: cinco coincidencias.

- [ ] **Step 4: Ejecutar sin uso humano y confirmar datos**

Registrar archivos inmutables en `data/raw/`. Evaluar con `hme_bench.acceptance`. Confirmar:

```powershell
git add hardware/cartridge-screening.md data/templates/cartridge_results.csv
git commit -m "test: definir cribado corto de cartuchos"
```

### Task 4: Diseñar y validar bypass

**Files:**
- Create: `cad/bypass_coupon.scad`
- Create: `hardware/bypass-validation.md`
- Create: `data/templates/bypass_results.csv`

- [ ] **Step 1: Crear cupón**

```scad
// cad/bypass_coupon.scad
seat_diameter = 14;
port_diameter = 10;
thickness = 2;
difference() {
  cylinder(d=seat_diameter, h=thickness, $fn=64);
  translate([0,0,-0.5]) cylinder(d=port_diameter, h=thickness+1, $fn=64);
}
```

- [ ] **Step 2: Crear plantilla**

```csv
coupon_id,condition,flow_lpm,opening_pressure_pa,system_pressure_after_open_pa,cycles,passed
B01,dry,30,,,,
B01,wet,30,,,,
B01,blocked,30,,,,
B01,dry,60,,,,
B01,wet,60,,,,
B01,blocked,60,,,,
```

- [ ] **Step 3: Documentar criterio**

`hardware/bypass-validation.md` exige 100 ciclos secos, 20 mojados y 20 bloqueados. Debe abrir siempre antes de alcanzar 100 Pa a 30 L/min o 200 Pa a 60 L/min y volver a cerrar sin atasco.

- [ ] **Step 4: Renderizar y revisar**

```powershell
openscad -o reports/bypass_coupon.stl cad/bypass_coupon.scad
rg -n "100 ciclos|20 mojados|20 bloqueados|100 Pa|200 Pa" hardware/bypass-validation.md
```

Expected: STL válido y cinco controles encontrados.

- [ ] **Step 5: Ejecutar banco y confirmar**

```powershell
git add cad/bypass_coupon.scad hardware/bypass-validation.md data/templates/bypass_results.csv
git commit -m "test: validar bypass mecánico HME"
```

### Task 5: Validación de cuatro horas del cartucho ganador

**Files:**
- Create: `hardware/cartridge-four-hour.md`
- Generate: `reports/cartridge-finalists.md`

- [ ] **Step 1: Congelar protocolo**

Probar cada finalista, tres réplicas, en `ac_22`, `ac_16` y `cold_6`; luego cuatro horas en el ambiente con menor ganancia de humedad. Registrar masa, TRH, presión, CO₂, gotas y partículas al inicio y cada 30 minutos.

- [ ] **Step 2: Aplicar puerta**

El informe debe marcar `DESCARTADA` si cualquier réplica pierde más de 20% del rendimiento, supera presión/CO₂ o emite gotas/partículas. Solo `APROBADA PARA INTEGRACIÓN` pasa a Plan 03.

- [ ] **Step 3: Verificar cobertura y confirmar**

```powershell
rg -n "ac_22|ac_16|cold_6|cada 30 minutos|DESCARTADA|APROBADA PARA INTEGRACIÓN" hardware/cartridge-four-hour.md reports/cartridge-finalists.md
git add hardware/cartridge-four-hour.md reports/cartridge-finalists.md
git commit -m "test: seleccionar cartucho HME finalista"
git status --short
```

Expected: seis requisitos encontrados y árbol limpio. No iniciar Plan 03 sin finalista y bypass aprobados.
