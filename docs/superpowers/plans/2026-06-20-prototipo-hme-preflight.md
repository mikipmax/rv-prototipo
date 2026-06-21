# Preflight del prototipo HME — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `subagent-driven-development` (recommended) or `executing-plans` to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Preparar herramientas y directorios requeridos por los tres planes sin comprar ni instalar software automáticamente.

**Architecture:** Una puerta previa verifica Python, Git y OpenSCAD; crea estructura vacía y detiene ejecución si falta una herramienta.

**Tech Stack:** PowerShell, Python 3.12, Git y OpenSCAD.

---

### Task 1: Verificar herramientas y estructura

**Files:**
- Create: `docs/tooling-preflight.md`

- [ ] **Step 1: Verificar ejecutables**

```powershell
python --version
git --version
Get-Command openscad -ErrorAction Stop
```

Expected: Python 3.12.x, Git disponible y ruta de OpenSCAD. Si falta OpenSCAD, detenerse y solicitar autorización antes de instalar.

- [ ] **Step 2: Crear estructura vacía**

```powershell
New-Item -ItemType Directory -Force src/hme_bench,tests/fixtures,configs,hardware,cad,experiments,data/raw,data/processed,data/templates,reports,scripts
```

Expected: todos los directorios existen dentro del proyecto.

- [ ] **Step 3: Documentar resultado**

`docs/tooling-preflight.md` debe registrar versiones exactas, rutas de ejecutables y confirmar: `Sin compras, sin instalación automática y sin uso humano`.

- [ ] **Step 4: Preparar dependencias después de crear `pyproject.toml` en Plan 01**

```powershell
python -m pip install -e ".[dev]"
python -m pytest tests/test_package.py -v
```

Expected: instalación editable completada; la prueba sigue el ciclo rojo-verde indicado en Plan 01.

- [ ] **Step 5: Confirmar**

```powershell
git add docs/tooling-preflight.md
git commit -m "chore: verificar herramientas del prototipo HME"
```

Expected: commit creado. Ejecutar OpenSCAD en Planes 02 y 03 solo si Step 1 pasó.
