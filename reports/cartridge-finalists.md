# Informe de finalistas de cartucho HME

- Fecha de corte: 2026-06-21
- Versión del protocolo: `cartridge-four-hour-v1`
- Commit de evidencia física: **NO EXISTE**
- Estado: **PENDIENTE DE ENSAYO FÍSICO**
- Resultado actual: **0 finalistas**
- Dependencia: **bypass no aprobado físicamente**
- Siguiente fase: **Plan 03 BLOQUEADO**
- Uso: solo banco; no usar en humanos

## Resultados actuales

No hay candidatos con resultados publicables. No se recibieron artefactos `stage30`/`stage60` replay-verificados, datos crudos de caracterización ni corridas continuas de cuatro horas. Por tanto, esta sección no contiene filas de resultados, selección ni aprobación.

## Criterios de decisión futura

Los únicos estados finales permitidos por variante son:

- `DESCARTADA`: cualquier réplica falla retención ≥ 80 %, presión, CO₂, temperatura, humedad, espacio muerto, gotas o partículas; también aplica la regla conservadora de corridas inválidas.
- `APROBADA PARA INTEGRACIÓN`: las tres réplicas independientes cumplen todos los criterios y su evidencia completa se reproduce desde archivos crudos.

La decisión se toma por réplica; ningún promedio puede ocultar un fallo. El peor ambiente se predefine con el menor valor observado de ganancia de humedad a 30 L/min, con desempate `cold_6`, `ac_16`, `ac_22`.

## Evidencia faltante

- [ ] Artefactos finalizados `stage30` y `stage60`, agendas y replay válido para tres réplicas por variante.
- [ ] Commit y versión congelados en el manifiesto de ensayo.
- [ ] Caracterización en `ac_22`, `ac_16` y `cold_6` con controles ambientales actuales.
- [ ] Peor ambiente predefinido antes de cada ensayo largo.
- [ ] Tres corridas independientes de 240 min por variante.
- [ ] FLOW/DP continuo a 20 Hz, CO₂ a 10 Hz y TRH a máxima frecuencia soportada.
- [ ] Resúmenes al inicio y cada 30 minutos, masa pre/post, observaciones y SHA-256.
- [ ] Calibración, cero, fugas, controles, bloques y orden aleatorio trazables.
- [ ] Ensayo físico del bypass y decisión independiente.

## Comandos para la ejecución futura

```powershell
python -m pytest tests/test_screening_provenance.py tests/test_cartridge_screening.py -v
python -c "from hme_bench.screening import verify_finalized_session_artifact; from hme_bench.protocol import load_protocol; p=load_protocol('configs/bench_protocol.json'); verify_finalized_session_artifact('data/derived/stage30-finalized.csv','data/schedules/stage30.csv',p); verify_finalized_session_artifact('data/derived/stage60-finalized.csv','data/schedules/stage60.csv',p)"
python -m pytest tests/test_cartridge_four_hour_docs.py -v
```

Estos comandos solo verifican estructura y replay de evidencia suministrada; no crean mediciones, no simulan aprobación y no sustituyen el ensayo físico.
