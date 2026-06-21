# Cribado corto de cartuchos HME

> **PENDIENTE DE ENSAYO FÍSICO.** Protocolo solo para banco instrumentado. No usar en personas ni como evidencia clínica.

## Unidades y aleatorización

Se comparan 12 variantes por triplicado: **36 cartuchos físicos** independientes, con IDs V01-R1 a V12-R3. Los controles no cuentan entre los 36. Antes de ver resultados se registra una semilla y se congela el orden aleatorio reproducible:

    python experiments/generate_screening_schedule.py --seed 20260621 --output data/schedules/cartridge_screening.csv

El CSV conserva semilla, orden e ID. Cambiar la semilla después de observar mediciones invalida la sesión.

## Controles y sesión válida

Cada sesión incluye blanco sin medio y HME comercial de referencia, antes y después si hace falta medir deriva. Los controles evalúan deriva y validez de sesión; no declaran aprobada una variante.

Calibraciones y leak-check deben ser válidos. Cada archivo crudo se conserva inmutable en data/raw/ y su SHA-256 se registra. Sin hash, con fuga, calibración inválida, ambiente fuera de rango o registro incompleto, la corrida es inválida y se repite; nunca se marca PASS.

## Etapa 1: 30 L/min

Cada unidad corre **20 min** en ac_16 a 30 L/min, ambiente real 16 ± 0.5 °C y RH 20–30 %. Descarte inmediato por:

- gotas;
- partículas sobre control;
- presión >= **100 Pa**;
- CO₂ >= 1 %;
- ganancia de humedad < 5 mg/L;
- temperatura inspirada < 20 °C;
- espacio muerto >= 50 mL;
- corrida, calibración o leak-check inválidos.

evaluate_short_screening_sample valida protocolo, tipos, finitud, dominios y todos esos criterios; omite únicamente retención de cuatro horas. No equivale a aceptación completa.

## Etapa 2: 60 L/min

Solo supervivientes repiten 20 min a 60 L/min. Presión < **200 Pa**; los demás criterios permanecen. Las **tres réplicas** independientes deben pasar ambos caudales. Un fallo descarta la variante; no se promedian fallos.

Usar data/templates/cartridge_results.csv. passed y discard_reasons se llenan solo tras validar hash y corrida. La plantilla no contiene resultados simulados. Superar el cribado solo permite avanzar a cuatro horas.
