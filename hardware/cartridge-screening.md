# Cribado corto de cartuchos HME

> **PENDIENTE DE ENSAYO FÍSICO.** Solo banco instrumentado. Sin uso humano ni datos simulados.

## Agenda y promoción ligadas por SHA-256

Etapa 30 L/min, 12 variantes x tres unidades = **36 cartuchos físicos**:

    python experiments/generate_screening_schedule.py --stage 30 --seed 20260621 --output data/schedules/stage30.csv

Cada etapa inicia blank+commercial, intercala commercial tras cada bloque de hasta 12 unidades y termina blank+commercial. Todos los sequence_id son únicos.

Etapa 60 L/min exige artefacto stage30, no un número escrito manualmente:

    python experiments/generate_screening_schedule.py --stage 60 --seed 20260622 --prior-schedule data/schedules/stage30.csv --survivors data/derived/stage30_survivors.csv --output data/schedules/stage60.csv

El CSV de supervivientes exige exactamente: unit_id, variant_id, replicate, passed, run_valid, session_valid y stage30_schedule_sha256. Los tres booleanos solo admiten true/false exactos; únicamente tres true promueven. El hash debe coincidir con el artefacto stage30 actual. Modificarlo, omitir columnas, inventar unidades o reutilizar la semilla se rechaza. Stage60 registra prior_seed y prior_schedule_sha256. Cero supervivientes produce solo controles pre/post.

## Contexto obligatorio de cada raw

ScreeningRunContext enlaza run_id, session_id, unidad, variante, réplica, sequence_id, SHA-256 de agenda y raw, calibration_valid y leak_check_valid. evaluate_screening_csv calcula el hash real del archivo y rechaza discrepancia. Calibración o leak-check falsos/no booleanos impiden evaluar.

Cada raw conserva ventanas contiguas de máximo 60 s, exactamente desde t=0 hasta t=1200 s, con frontera exacta en 120 s. Exige FLOW/DP >=20 Hz, CO₂ >=10 Hz, gaps <=0.1/0.2 s, timestamps ordenados, caches de humedad recalculables, ac_16 real 16 ±0.5 °C/RH20–30 y un único caudal 30 o 60.

Los primeros 120 s excluyen transitorios numéricos, pero gotas/partículas siempre fallan. De 120 a 1200 se aplica peor caso, nunca promedio.

## Criterios y controles

A 30 L/min: **20 min**, humedad >=5 mg/L, temperatura >=20 °C, presión <**100 Pa**, CO₂ <1 %, espacio muerto <50 mL y sin gotas/partículas. Solo supervivientes repiten a 60 L/min con presión <**200 Pa** y demás puertas iguales. Las **tres réplicas** deben pasar ambos caudales.

validate_session_controls deriva los controles exactos desde la agenda y exige una observación por sequence_id, tipo y fase; no acepta conteos elegidos por caller. tested_unit_ids debe coincidir exactamente con unidades agendadas. Deriva provisional: humedad/temperatura <=0.5, CO₂ <=0.1 puntos, presión <=5 Pa a 30 o <=10 Pa a 60. Control inválido, faltante, extra, duplicado, gotas o partículas invalida sesión.

finalize_screening_session es la única salida: liga agenda, contextos, resultados y controles por SHA-256/session_id/sequence_id, y recién entonces deriva passed y discard_reasons. data/templates/cartridge_results.csv está vacío; hashes, IDs, flags de calibración/fuga y decisión son outputs, nunca entradas manuales.
