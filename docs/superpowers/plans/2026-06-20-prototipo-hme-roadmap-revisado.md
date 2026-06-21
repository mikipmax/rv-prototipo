# Prototipo HME de banco — Roadmap revisado

> **For agentic workers:** REQUIRED SUB-SKILL: Use `subagent-driven-development` (recommended) or `executing-plans` to implement these plans task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Obtener evidencia reproducible para mascarilla naso-oral híbrida HME sin pruebas humanas.

**Architecture:** Preflight obligatorio y tres subproyectos secuenciales. Cada puerta debe pasar antes de comenzar la siguiente.

**Tech Stack:** Python 3.12, pytest, CSV/JSON, OpenSCAD y Git.

---

## Orden obligatorio

1. [Preflight](2026-06-20-prototipo-hme-preflight.md)
2. [Banco instrumentado y software](2026-06-20-prototipo-hme-01-banco-instrumentado.md)
3. [Cartucho HME y bypass](2026-06-20-prototipo-hme-02-cartucho-bypass.md)
4. [Integración y validación](2026-06-20-prototipo-hme-03-integracion-validacion.md)

El preflight añade instalación editable tras crear `pyproject.toml` y exige comprobar OpenSCAD antes de renderizar. Ninguna puerta autoriza uso humano, compra automática, comercialización ni afirmaciones terapéuticas.
