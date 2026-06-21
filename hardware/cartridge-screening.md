# Cribado corto de cartuchos HME

> **PENDIENTE DE ENSAYO FÍSICO.** Solo banco instrumentado. Sin uso humano ni afirmaciones clínicas.

## Unidades y agenda congelada

Hay 12 variantes por triplicado: **36 cartuchos físicos** V01-R1 a V12-R3. Controles fuera de esos 36. Registrar semilla antes de observar resultados.

Etapa 30 L/min:

    python experiments/generate_screening_schedule.py --stage 30 --seed 20260621 --output data/schedules/stage30.csv

Etapa 60 L/min, solo supervivientes y con semilla distinta registrada:

    python experiments/generate_screening_schedule.py --stage 60 --seed 20260622 --prior-seed 20260621 --survivors data/derived/stage30_survivors.csv --output data/schedules/stage60.csv

El generador rechaza una etapa 60 sin --prior-seed o con una semilla igual a la de etapa 30; ambas quedan registradas. Con cero supervivientes, etapa 60 genera controles pre/post solamente. Cada etapa siempre inicia con blank+commercial, intercala commercial después de cada bloque de hasta 12 variantes y termina con blank+commercial. sequence_id es único.

## Controles y deriva de sesión

Los mismos controles se aplican en 30 y 60 L/min. Se requieren siempre blank y HME comercial pre y post, y commercial intercalado cada 12 variantes. Comparar cada post/intercalado con su pre del mismo tipo:

- |deriva de ganancia de humedad| <= 0.5 mg/L;
- |deriva de temperatura inspirada| <= 0.5 °C;
- |deriva de CO₂| <= 0.1 puntos porcentuales;
- |deriva de presión| <= 5 Pa a 30 L/min o <= 10 Pa a 60 L/min.

Gotas, partículas o control inválido invalidan la sesión. validate_session_controls deriva la decisión. Si la sesión es inválida, ninguna variante puede declararse PASS. Los controles no aprueban variantes.

## Raw temporal y validez

Cada corrida usa ventanas contiguas de máximo 60 s desde t=0 hasta al menos 1200 s, timestamps crecientes y frontera exacta en t=120 s. Cada ventana exige FLOW/DP >=20 Hz, CO₂ >=10 Hz, gaps <=0.1/0.2 s, calibración y leak-check vigentes. Ambiente real ac_16: 16 ±0.5 °C, RH 20–30 %, flujo objetivo 30 o 60 dentro de tolerancia.

Los primeros 120 s estabilizan: transitorios numéricos no deciden, pero gotas o partículas sí fallan por seguridad. El análisis cubre continuamente 120..1200 s. evaluate_screening_csv lee el raw, recalcula humedad desde canales primarios y revalida tipos, dominios, caches, ventanas, conteos, gaps, ambiente y flujo. No se confía en resúmenes manuales.

Raw inmutable en data/raw/ con SHA-256. data/templates/cartridge_results.csv es un esquema vacío. passed, discard_reasons, worst-case, analysis_start_s, analysis_end_s y source_windows son OUTPUT derivados por screening_result_to_record; no entradas editables.

## Puertas

Cada unidad corre **20 min** en ac_16 a 30 L/min. Cualquier ventana de análisis descarta inmediatamente por gotas, partículas, presión >= **100 Pa**, CO₂ >=1 %, humedad <5 mg/L, temperatura <20 °C, espacio muerto >=50 mL o invalidez.

Solo supervivientes repiten 20 min a 60 L/min; presión < **200 Pa**, demás criterios idénticos. Se usa peor caso temporal, nunca promedio que oculte fallo. Las **tres réplicas** independientes deben pasar ambas etapas y la sesión debe ser válida. Un fallo descarta la variante. Superar esta pantalla solo habilita ensayo de cuatro horas.
