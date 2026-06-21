# Verificación previa de herramientas

Fecha: 2026-06-20

Estado: `DONE_WITH_CONCERNS`

## Herramientas detectadas

| Herramienta | Resultado | Ruta del ejecutable |
|---|---|---|
| Python | 3.9.13 (no cumple la versión esperada 3.12.x) | `C:\Users\pmax-\AppData\Local\Programs\Python\Python39\python.exe` |
| Git | 2.43.0.windows.1 | `C:\Program Files\Git\cmd\git.exe` |
| OpenSCAD | No disponible en `PATH` | No detectada |

## Restricciones y trabajo diferido

- OpenSCAD no fue instalado ni descargado. Su ausencia bloquea las tareas CAD que dependan de él.
- Python 3.9.13 fue detectado, pero el proyecto espera Python 3.12.x. Se requiere decidir cómo proveer la versión esperada antes de ejecutar el software del banco.
- `python -m pip install -e ".[dev]"` queda diferido hasta el Plan 01, cuando exista `pyproject.toml`.
- No se realizaron pruebas con personas.

Sin compras, sin instalación automática y sin uso humano
