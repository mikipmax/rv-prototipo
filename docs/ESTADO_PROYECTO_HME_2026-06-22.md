# Estado y traspaso del proyecto HME

Fecha de corte: 2026-06-22  
Objetivo: prototipo discreto naso-oral pasivo para acondicionar aire frío/seco en personas con rinitis inducida por frío.  
Estado clínico: investigación y banco preclínico. **No es dispositivo médico aprobado, no se ha probado en humanos y no debe usarse en personas.**

## Punto exacto de Git

- Repositorio raíz actual: `C:\Proyectos MCK\RV`
- Rama principal: `main`, commit `80a9d1b`
- Rama de trabajo: `feature/prototipo-hme-banco`
- HEAD de código: `6370ad9` (`fix: preservar continuidad e historial de ensayos HME`)
- Commit de handoff: el HEAD que contiene este archivo (`docs: registrar estado y pendientes del proyecto HME`).
- Worktree actual: `C:\Proyectos MCK\RV\.worktrees\prototipo-hme-banco`
- Ambas áreas de trabajo estaban limpias al crear este documento.
- No hay remoto Git configurado. Para mover el proyecto hay que copiar también `.git` o crear un `git bundle`.

Este documento pertenece a la rama `feature/prototipo-hme-banco`. El agente de la siguiente sesión debe continuar en esa rama, no en `main`.

## Cómo llevarlo a otra PC

Opción recomendada desde esta PC:

```powershell
cd 'C:\Proyectos MCK\RV'
git bundle create RV-hme-2026-06-22.bundle --all
```

Copiar el archivo bundle a la otra PC y ejecutar:

```powershell
git clone .\RV-hme-2026-06-22.bundle RV
cd .\RV
git switch feature/prototipo-hme-banco
python -m pytest -q
```

Alternativa: copiar la carpeta completa `RV`, incluyendo la carpeta oculta `.git`. No copiar únicamente `.worktrees`, porque el worktree contiene metadatos con rutas locales de esta PC.

## Entorno usado

- Windows / PowerShell.
- Python `3.9.13`, aceptado para el prototipo.
- OpenSCAD `2021.01`, instalado en `C:\Program Files\OpenSCAD\openscad.exe`.
- Git `2.43.0.windows.1`.
- El proyecto exige Python `>=3.9`.
- `pyproject.toml` exige `setuptools>=64` para instalación editable. En esta PC la instalación editable quedó diferida por tooling local antiguo; las pruebas funcionan con `pythonpath=src` configurado en pytest.
- CodeGraph no fue inicializado por decisión del usuario.

En otra PC:

```powershell
winget install --id OpenSCAD.OpenSCAD --exact
python -m pytest -q
& 'C:\Program Files\OpenSCAD\openscad.exe' --version
```

## Verificación fresca del corte

Ejecutada sobre el código `6370ad9`; el único commit posterior es este documento:

```text
406 passed in 74.84s
python -m compileall -q src tests: PASS
git diff --check: PASS
git status --porcelain: limpio
OpenSCAD version 2021.01
```

## Diseño aprobado

- Cobertura naso-oral discreta; nariz y boca.
- Cuerpo textil reutilizable y cartucho HME central reemplazable.
- Bypass mecánico pasivo.
- Sin batería, calentador, depósito de agua, sales, nanopartículas, perfumes ni fármacos.
- Uso previsto: actividad baja/moderada.
- Condiciones de banco:
  - aire acondicionado: `16–22 °C`, `20–30 % HR`;
  - frío exterior: mínimo `6 °C`;
  - control: `22 °C`, `50 % HR`.
- Criterios provisionales:
  - ganancia de humedad `>=5 mg/L`;
  - aire inspirado `>=20 °C` desde ambiente de `16 °C`;
  - aire inspirado `>=14 °C` desde ambiente de `6 °C`;
  - presión `<100 Pa` a `30 L/min` y `<200 Pa` a `60 L/min`;
  - CO2 inspirado `<1 %`;
  - espacio muerto `<50 mL`;
  - retención de desempeño `>=80 %` tras 4 h;
  - sin gotas ni partículas por encima del control.

Especificación aprobada: `docs/superpowers/specs/2026-06-20-mascarilla-hme-rinitis-frio-diseno.md`.

## Trabajo terminado

### Plan 01: banco instrumentado y software

Terminado y auditado.

- Psicrometría y humedad absoluta.
- Protocolo ambiental inmutable y validado contra baseline.
- Evaluación fail-closed de muestras.
- Ingesta CSV estricta, BOM UTF-8, errores contextuales y rangos físicos.
- Campañas de cuatro ambientes, cuatro horas, ventanas continuas y trazabilidad separada:
  - FLOW/DP `>=20 Hz`, gap `<=0.1 s`;
  - CO2 `>=10 Hz`, gap `<=0.2 s`.
- Retención calculada desde raw, no suministrada manualmente.
- Documentación completa del banco, cabezal, fugas, DP, CO2, partículas y calibración.
- BOM ampliado con cabezal y medidor de bajo caudal para leak-check.

Código principal:

- `src/hme_bench/psychrometrics.py`
- `src/hme_bench/protocol.py`
- `src/hme_bench/acceptance.py`
- `src/hme_bench/acquisition.py`
- `src/hme_bench/campaign.py`
- `hardware/instrumentation.md`
- `hardware/breathing-rig.md`
- `hardware/bom.csv`

### Plan 02, tarea 1: matriz de cartuchos

Terminada.

- 12 variantes: 3 medios x 2 espesores x 2 áreas.
- 3 réplicas por variante, 36 unidades físicas previstas.
- Generación determinista y escritura atómica.

Archivos:

- `experiments/cartridge_matrix.csv`
- `experiments/generate_cartridge_matrix.py`
- `experiments/generate_screening_schedule.py`

### Plan 02, tarea 2: marco CAD

Terminada a nivel CAD/documental.

- Cuerpo y retenedor desmontable.
- Áreas libres reales de 24 y 36 cm².
- Espesores de medio de 4 y 8 mm.
- Interferencia reversible, lead-in y compresión controlada.
- STL body/retainer verificados como manifold/watertight por pruebas.
- Cupón físico de interferencia y fuerza sigue pendiente.

Archivos:

- `cad/cartridge_frame.scad`
- `hardware/cartridge-assembly.md`
- `tests/test_cad_cartridge.py`

### Plan 02, tarea 3: cribado corto

Software, agenda y protocolo terminados; ejecución física pendiente.

- Gate exacto `ac_16`, 30/60 L/min.
- Corridas de 20 min con estabilización y peor ventana.
- Agenda reproducible stage30/stage60.
- Controles pre/intercalados/post y replay de raw/evidencias.
- Stage60 solo promueve desde artefacto stage30 verificado.
- Ningún dato físico fue inventado.

Archivos:

- `src/hme_bench/screening.py`
- `hardware/cartridge-screening.md`
- `data/templates/cartridge_results.csv`

### Plan 02, tarea 4: bypass

CAD, protocolo y evaluador terminados; 280 ciclos físicos pendientes.

- Cupón con asiento, clamp y membrana física externa al STL.
- 100 ciclos secos, 20 mojados y 20 con vía principal bloqueada por cada flujo 30/60 L/min: 280 ciclos totales por configuración.
- Límites estrictos de apertura/presión, resellado, fuga a `20±0.5 Pa`, cero, trazabilidad wet/blocked y SHA-256.
- Orden de los 280 casos congelado por permutación SHA-256 determinista.
- CAD seat/clamp manifold.

Archivos:

- `cad/bypass_coupon.scad`
- `src/hme_bench/bypass.py`
- `hardware/bypass-validation.md`
- `data/templates/bypass_results.csv`

### Plan 02, tarea 5: finalistas de cuatro horas

Gate de software **cerrado** (2026-06-22). Las cuatro observaciones de la auditoría
sobre `6370ad9` quedaron corregidas con TDD y revisadas (ver "Cierre de la tarea 5").
El cierre es **solo de software**: el ensayo físico de cuatro horas sigue pendiente.

Ya existe:

- replay obligatorio de elegibilidad stage30 y stage60;
- caracterización a 30 L/min en `ac_22`, `ac_16`, `cold_6`;
- selección determinista del peor ambiente;
- 3 unidades físicas independientes;
- parser `HME_RAW_V1` plain/gzip para FLOW/DP, CO2, TRH y gotas/partículas;
- decisión desde raw canónico conservador, no desde agregado manual;
- 240 ventanas exactas de 60 s;
- baseline `[0,60]` y cierre `[14340,14400]`;
- espacio muerto desde evidencia metrológica + incertidumbre;
- masa preservada como evidencia no decisoria;
- continuidad global entre ventanas;
- historial completo de intentos y artifacts V2.

Archivos:

- `src/hme_bench/finalists.py`
- `hardware/cartridge-four-hour.md`
- `data/templates/cartridge_four_hour_results.csv`
- `reports/cartridge-finalists.md`

## Cierre de la tarea 5 (2026-06-22)

La auditoría de calidad sobre `6370ad9` había dejado cuatro problemas abiertos. Quedaron
resueltos en `src/hme_bench/finalists.py` con TDD (test que falla primero, luego código mínimo):

1. **Controles con replay semántico.** Schema estructurado `HME_CONTROLS_V1` (loader
   `_load_controls_evidence`, usado en `_verify_context`): ligado por hash a run / sesión /
   ambiente / agenda (study manifest) / calibración / fuga / cero, con observaciones
   pre/inter/post (exige ≥1 intercalado), umbrales de deriva reusando los de `screening.py`
   y bloqueo por gotas/partículas. Cualquier deriva, binding o estructura inválida hace
   fallar la sesión (fail-closed). Los `raw_sha256`/`zero_sha256` son procedencia declarativa
   bajo el enfoque de evidencia estructurada (no re-parseo de raw separados).

2. **Autorización de repetición estructurada.** `HME_REPEAT_AUTH_V1`
   (`_authorized_repeat(first, second)`): liga intento original, repetición, identidad
   lógica, causa (predeclarada en el manifest), hash del manifest y timestamps **tz-aware
   UTC** (un timestamp naive se rechaza limpio, no crashea). Ambos intentos deben compartir
   `variant_id`, `kind`, unidad, réplica, ambiente y study manifest.

3. **Selección congelada en el artefacto final.** `finalize_variant`/`_final_payload`
   guardan ruta resuelta + SHA-256 de bytes + digest canónico + payload mínimo de la
   selección; `verify_final_artifact` re-verifica los bytes del archivo de selección antes
   de reusarlo, así que ya no se puede reabrir lo que exista después en la ruta.

4. **Reporte humano con custodia completa.** `write_final_report` se genera solo desde el
   artifact final verificado e incluye hashes artifact/selección/elegibilidad, 3 unidades,
   historial de intentos, 27 checkpoints (humedad/temperatura/presión/CO2), custodia de
   espacio muerto y masa, gotas/partículas y rutas+hashes de crudos/evidencias.
   `CheckpointSummary` ganó temperatura inlet/inspirada para el dato real del reporte.

Verificación fresca (solo `src/hme_bench/finalists.py` y `tests/test_finalists.py` tocados):

```text
python -m pytest tests/test_finalists.py tests/test_cartridge_four_hour_docs.py -q : 35 passed
python -m pytest -q : 410 passed
python -m compileall -q src tests : PASS
git diff --check : PASS (solo avisos benignos de CRLF por SMB)
```

Revisiones independientes (requisitos + calidad): los cuatro requisitos cumplen y **no
quedan issues Critical/Important**. Un hallazgo Important (TypeError por timestamp naive)
fue corregido en el mismo pase. **Plan 02 tarea 5 cerrado desde software.**

Pendientes Minor (no bloquean, anotados para otra sesión):

- `original_run_id` en la autorización de repetición es prácticamente tautológico porque
  ambos intentos comparten `run_id`; forzar `run_id` distinto entre intentos obligaría a
  regenerar la metadata de los canales crudos de cuatro horas. No hecho.
- Endurecimiento opcional: pasar los controles de hashes declarativos a re-parseo de
  archivos crudos separados (como `finalize_screening_session`). Decisión del usuario.

El trabajo físico y Plan 03 siguen BLOQUEADOS (ver más abajo): el verde de las pruebas
demuestra coherencia de software/CAD, no eficacia ni seguridad en personas.

## Trabajo físico pendiente

No se ha comprado, fabricado, montado ni ensayado hardware.

- No existen 36 cartuchos físicos.
- No se ejecutó cribado stage30/stage60.
- No se ejecutaron los 280 ciclos del bypass.
- No se ejecutaron ensayos de cuatro horas.
- No hay cartucho finalista.
- El bypass no está aprobado físicamente.
- `reports/cartridge-finalists.md` declara correctamente `0 finalistas` y `Plan 03 BLOQUEADO`.

Antes de cualquier ensayo físico se requieren autorización de compra/fabricación, instrumentos calibrados, leak-check, control de partículas, recinto ambiental y evidencia de cero/calibración. Nunca probar en humanos durante estas fases.

## Plan 03

No iniciado. Documento: `docs/superpowers/plans/2026-06-20-prototipo-hme-03-integracion-validacion.md`.

Solo iniciar cuando existan simultáneamente:

- cartucho con 3 réplicas aprobadas por evidencia física replay-verificada;
- bypass con 280 ciclos físicos aprobados;
- calibraciones y controles válidos;
- decisión explícita de continuar con integración.

## Commits importantes

- `e17e0f3`: cierre auditado de Plan 01.
- `001882c`: matriz de cartuchos atómica.
- `4fdc38e`: retención mecánica controlada del marco.
- `e3f9230`: cribado con replay de evidencia.
- `87ae775`: secuencia determinista del bypass.
- `5d0a964`: trazabilidad completa del bypass.
- `5bbf04d`: primera puerta de finalistas desde evidencia.
- `b8d3bf7`: validación de señales crudas.
- `aed2e3b`: espacio muerto metrológico.
- `6370ad9`: continuidad cruda e historial de intentos; HEAD del corte.

## Regla de seguridad para continuar

Las pruebas verdes demuestran coherencia del software y CAD, no eficacia clínica ni seguridad en personas. Mantener lenguaje de `PENDIENTE`, `NO APROBADO` y `Plan 03 BLOQUEADO` hasta obtener evidencia física real y revisada.
