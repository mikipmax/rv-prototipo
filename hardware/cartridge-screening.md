# Cribado corto HME: protocolo replayable

> **PENDIENTE DE ENSAYO FÍSICO.** Solo banco instrumentado. Sin uso humano, resultados simulados ni afirmaciones clínicas.

## Agenda congelada

Stage30 genera 12 variantes x tres unidades = **36 cartuchos físicos**:

    python experiments/generate_screening_schedule.py --stage 30 --seed 20260621 --output data/schedules/stage30.csv

La agenda empieza con blank+commercial, intercala commercial cada bloque de hasta 12 unidades y termina blank+commercial. Stage30 exige exactamente 36 IDs únicos, flujo30 y campos prior vacíos. Stage60 usa flujo60, permite cero supervivientes y exige prior_seed/prior_schedule_sha256 constantes.

## Bundle obligatorio por entrada

Cada sequence_id, incluidos controles, necesita un ScreeningRunInput con:

- raw CSV calibrado de 20 min y su SHA-256;
- evidencia no vacía de calibración y su SHA-256;
- evidencia no vacía de leak-check y su SHA-256;
- ScreeningRunContext con run/session/sequence, identidad, hashes y flags true.

finalize_screening_session reabre todos esos archivos. No acepta ScreeningRunResult ni observaciones de control construidas por caller. Rechaza entradas faltantes, extra, duplicadas, IDs o flujo distintos de agenda, hashes alterados y run_id repetido.

Cada raw cubre exactamente t=0..1200 s, frontera exacta en120, ventanas contiguas <=60 s, FLOW/DP >=20 Hz, CO₂ >=10 Hz, gaps <=0.1/0.2 s, ac_16 16±0.5 °C/RH20–30 y valores físicos válidos. Los primeros120 s excluyen transitorios numéricos; gotas/partículas siempre fallan.

## Criterios y controles derivados

Unidades: humedad >=5 mg/L, temperatura >=20 °C, CO₂ <1 %, espacio muerto <50 mL, sin gotas/partículas y presión <100 Pa a30 o <200 Pa a60. Se usa peor ventana; nunca un promedio que oculte fallo.

Los controles se evalúan desde sus raw. Blank no necesita cumplir ganancia de humedad de candidato. Gotas/partículas o raw inválido fallan. La deriva contra pre debe ser <=0.5 mg/L humedad, <=0.5 °C, <=0.1 puntos CO₂ y <=5 Pa a30 o <=10 Pa a60. Sesión inválida impide PASS.

## Artefacto finalizado y promoción

    write_finalized_session("data/derived/stage30-finalized.csv", finalized)

El CSV usa HME_SCREENING_FINALIZED_V1 e incluye agenda, semillas, sequence, raw, evidencias, hashes, IDs, peor caso y decisiones derivadas. verify_finalized_session_artifact no confía en sus booleanos: reconstruye inputs, reabre archivos, repite todo y compara registros exactos.

Stage60 solo se genera desde ese replay:

    python experiments/generate_screening_schedule.py --stage 60 --seed 20260622 --prior-schedule data/schedules/stage30.csv --stage30-finalized data/derived/stage30-finalized.csv --output data/schedules/stage60.csv

Solo unidades con passed=true y session_valid=true derivados son promovidas. Cambiar agenda, artefacto, raw o evidencias invalida el replay. Esto no es firma criptográfica: es trazabilidad por hashes y recomputación; los archivos deben custodiarse fuera de edición.

data/templates/cartridge_results.csv contiene únicamente el schema del artefacto, sin filas ni PASS inventados.
