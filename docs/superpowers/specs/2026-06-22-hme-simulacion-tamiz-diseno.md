# Simulación tamiz de diseño HME (0-D + Monte Carlo)

Fecha: 2026-06-22
Estado: diseño aprobado, pendiente de plan de implementación.

> **SIMULADO — NO ES EVIDENCIA FÍSICA.** Esta herramienta NO valida el dispositivo ni
> sustituye el banco. Predice desempeño aproximado para *priorizar qué prototipar*; sus
> resultados no alimentan el gate de aceptación ni se usan para decisiones clínicas.

## Objetivo

Tamiz de diseño: estimar, con un modelo físico aproximado y propiedades de literatura
(inciertas), qué variantes de cartucho de `experiments/cartridge_matrix.csv` tienen mayor
probabilidad de cumplir los criterios provisionales, para **decidir cuáles fabricar y
ensayar primero** y **qué propiedad conviene medir primero** en el laboratorio. No busca
números absolutos confiables; busca ordenar apuestas y dirigir la medición.

## Contexto

- 12 variantes: 3 medios (`cellulose`, `polyester_spacer`, y el tercero presente en
  V09–V12) × 2 espesores (4/8 mm) × 2 áreas frontales (24/36 cm²).
- Criterios y ambientes en `configs/bench_protocol.json`:
  ganancia de humedad ≥ 5 mg/L; ΔP ≤ 100 Pa @ 30 L/min y ≤ 200 Pa @ 60 L/min;
  CO₂ inspirado < 1 %; espacio muerto < 50 mL; retención ≥ 80 % a 4 h;
  temperatura inspirada ≥ 20 °C desde ambiente de 16 °C (`ac_16`) y ≥ 14 °C desde 6 °C (`cold_6`).
- Física ya existente y reutilizable: `src/hme_bench/psychrometrics.py` (`absolute_humidity_mg_l`).
- No hay ninguna propiedad de medio medida: todas provienen de literatura con rangos amplios.

## No-objetivos (fuera de alcance v1)

- Modelar la **retención a 4 h** (requiere dinámica de saturación/condensación → justificaría
  el upgrade a 1-D, con datos). Se reporta explícitamente como "no modelada — requiere banco".
- Actividad alta (solo baja/moderada, consistente con el uso previsto).
- CFD / multifísica.
- Alimentar, tocar o influir el gate de aceptación de `hme_bench`.

## Arquitectura

Paquete nuevo `src/hme_sim/`, separado de `hme_bench`:

| Módulo | Responsabilidad | Depende de |
|---|---|---|
| `properties.py` | Distribuciones de propiedades por medio (capacidad térmica volumétrica, capacidad de sorción de humedad, permeabilidad, densidad/masa) con rangos de literatura **citados** y notas de fuente | — |
| `breathing.py` | Forma de onda respiratoria → flujo (volumen corriente, frecuencia → ventilación minuto; mapea a 30/60 L/min) | — |
| `model.py` | Modelo 0-D de efectividad: funciones puras que predicen temperatura inspirada, ganancia de humedad, ΔP y CO₂ por espacio muerto | `psychrometrics`, `properties`, `breathing` |
| `montecarlo.py` | Motor MC: muestrea propiedades (semilla fija), corre el modelo, calcula P(cumple), bandas por percentiles y sensibilidad por varianza | `model`, `properties` |
| `screen.py` | Orquesta: lee `cartridge_matrix.csv` + criterios de `bench_protocol.json`, corre MC por variante × ambiente, rankea y escribe salidas SIMULADO | `montecarlo`, `hme_bench.protocol` (solo lectura) |

### El muro de seguridad (invariante)

- **Dirección única de dependencia:** `hme_sim` puede *leer* `hme_bench.protocol` y
  `hme_bench.psychrometrics` (datos y física, fuente única de criterios). Los módulos del gate
  (`finalists`, `acceptance`, `campaign`, `screening`) **nunca** importan `hme_sim`.
- **Sello obligatorio** en toda salida: `SIMULADO — NO ES EVIDENCIA FÍSICA. No alimenta el
  gate de aceptación. No usar para decisiones clínicas.`
- Salidas a `simulation/` (nunca a `reports/`, validado como placeholder físico).

## Modelo físico 0-D

Para cada variante + propiedades muestreadas + ambiente + respiración, en estado cíclico estable:

- **Temperatura inspirada:** `T_insp = T_amb + ε_T · (T_exhalado − T_amb)`, con `ε_T` de
  correlación NTU (`NTU ∝ capacidad térmica del medio / flujo másico de aire`; `ε = f(NTU)`).
- **Ganancia de humedad (mg/L):** efectividad de sorción `ε_w` análoga; se calculan humedades
  absolutas con `absolute_humidity_mg_l` y se devuelve `AH_insp − AH_inlet`.
- **ΔP (Pa):** Darcy `ΔP = μ · v · L / k`, con `v` = caudal/área frontal, `L` = espesor,
  `k` = permeabilidad del medio. Escala con flujo y espesor; inverso a área y permeabilidad.
- **CO₂ inspirado (%):** de la fracción de espacio muerto reinhalada vs volumen corriente.

Todas las funciones son puras y deterministas dado su input; la incertidumbre entra solo por
el muestreo de propiedades en `montecarlo.py`.

## Monte Carlo, ranking y sensibilidad

- Por variante × ambiente: N muestras (semilla fija registrada) de las distribuciones de
  propiedades → corre el modelo → colecta cada métrica.
- **Ranking:** P(la variante cumple *todos* los criterios aplicables a la vez); ese valor ordena las 12.
- **Bandas:** percentiles p5/p50/p95 de cada métrica.
- **Sensibilidad (tornado):** fracción de la varianza de cada métrica atribuible a cada
  propiedad de entrada → indica qué medir primero en el laboratorio.

## Salidas

- `simulation/cartridge-screening-SIMULADO.md`: ranking, bandas, tornado de sensibilidad y
  recomendación de qué medir primero.
- `simulation/cartridge-screening-SIMULADO.csv`: una fila por variante × ambiente con
  P(cumple) y percentiles.
- Encabezado de ambas: sello SIMULADO + semilla + rangos de propiedades usados + git commit
  (reproducibilidad, mismo espíritu determinista que el resto del repo).

## Manejo de errores y reproducibilidad

- Validación estricta de entradas: filas de matriz completas, propiedades finitas y positivas,
  ambientes/criterios presentes en el protocolo. Fallo ruidoso si falta la matriz o el protocolo.
- RNG sembrado; la semilla se registra en la salida.

## Estrategia de pruebas (TDD)

- `model.py`: casos límite verificables — `ε=0` → inspirado = ambiente; `ε=1` → recuperación
  total; ΔP lineal en flujo y espesor, inverso en área y permeabilidad; CO₂ monótono en espacio
  muerto.
- `montecarlo.py`: con semilla fija, P(cumple) correcto sobre una distribución de juguete;
  la sensibilidad atribuye la varianza correctamente sobre una función sintética conocida.
- `breathing.py`: aritmética de ventilación minuto / mapeo a caudal.
- **Test-guardián del muro:** falla si algún módulo del gate importa `hme_sim` (chequeo del
  grafo de imports).
- **Test del sello:** toda salida contiene `SIMULADO`.

## Riesgos y mitigaciones

- *Falsa confianza:* el sello, las bandas (nunca puntos pelados), el muro y el alcance explícito
  (sin retención) mantienen la separación entre coherencia de software y validez física.
- *Garbage-in:* las propiedades son rangos citados de literatura; el tornado de sensibilidad
  expone cuánto pesa esa incertidumbre y qué medir para reducirla.
- *Deriva de criterios:* los umbrales se leen de `bench_protocol.json` (fuente única), no se
  duplican.
