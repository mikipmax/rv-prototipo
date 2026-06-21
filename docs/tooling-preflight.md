# Verificación previa de herramientas

Fecha: 2026-06-20

Estado: `DONE_WITH_CONCERNS`

## Herramientas detectadas

| Herramienta | Resultado | Ruta del ejecutable |
|---|---|---|
| Python | 3.9.13 (aceptado por decisión del usuario para el Plan 01) | `C:\Users\pmax-\AppData\Local\Programs\Python\Python39\python.exe` |
| Git | 2.43.0.windows.1 | `C:\Program Files\Git\cmd\git.exe` |
| OpenSCAD | No disponible en `PATH` | No detectada |

## Restricciones y trabajo diferido

- OpenSCAD no fue instalado ni descargado. Su ausencia bloquea las tareas CAD que dependan de él.
- Python 3.9.13 fue aceptado por decisión del usuario para el Plan 01. El paquete declara compatibilidad real con Python `>=3.9`; una actualización solo se evaluará si una dependencia futura la exige.
- `pyproject.toml` ya existe y declara `setuptools>=64`, mínimo usado por este proyecto para instalación editable mediante PEP 660.
- La instalación editable no se ejecutó: el entorno dispone de `setuptools 58.1.0`, que no implementa el hook `build_editable`, y tampoco tiene instalado `wheel`. La validación sin aislamiento falla al preparar metadatos con `invalid command 'bdist_wheel'`; con aislamiento requeriría obtener una versión compatible desde una fuente externa no disponible.
- No se descargaron ni instalaron dependencias. Mientras persista esta limitación, las pruebas usan `pythonpath = ["src"]` definido en `pyproject.toml`.
- No se realizaron pruebas con personas.

Sin compras, sin instalación automática y sin uso humano
