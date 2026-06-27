# Tamiz de diseño de cartuchos HME (SIMULADO)

> SIMULADO — NO ES EVIDENCIA FÍSICA. No alimenta el gate de aceptación. No usar para decisiones clínicas.

- Muestras Monte-Carlo por variante×ambiente: 4000
- Semilla: 2026
- Commit: `desconocido`
- Propiedades: estimación de literatura — rango amplio, calibrar con banco
- Ambientes tamizados: ac_22, ac_16, cold_6 (inlet conservador = rh_max).

## Ranking por margen de robustez al peor ambiente
Ordenado por el margen normalizado más ajustado a cualquier criterio (banda conservadora) en el peor ambiente. Mayor margen = cumple con más holgura. La columna P(peor amb.) es la probabilidad de cumplir TODOS los criterios; satura en 1.00 cuando el diseño pasa cómodo, por eso el orden lo fija la robustez, no P.
| # | variante | medio | espesor mm | área cm² | robustez (peor) | peor amb. | limita | P(peor amb.) |
| - | - | - | - | - | - | - | - | - |
| 1 | V12 | hybrid | 8 | 36 | +0.60 | ac_16 | temp_inspirada | 1.00 |
| 2 | V02 | cellulose | 4 | 36 | +0.50 | ac_16 | temp_inspirada | 1.00 |
| 3 | V11 | hybrid | 8 | 24 | +0.49 | ac_16 | temp_inspirada | 1.00 |
| 4 | V08 | polyester_spacer | 8 | 36 | +0.43 | ac_16 | temp_inspirada | 1.00 |
| 5 | V10 | hybrid | 4 | 36 | +0.40 | ac_16 | temp_inspirada | 1.00 |
| 6 | V04 | cellulose | 8 | 36 | +0.38 | cold_6 | ΔP@30 | 1.00 |
| 7 | V01 | cellulose | 4 | 24 | +0.37 | ac_16 | temp_inspirada | 1.00 |
| 8 | V07 | polyester_spacer | 8 | 24 | +0.29 | ac_16 | temp_inspirada | 1.00 |
| 9 | V09 | hybrid | 4 | 24 | +0.27 | ac_16 | temp_inspirada | 1.00 |
| 10 | V06 | polyester_spacer | 4 | 36 | +0.21 | ac_16 | temp_inspirada | 1.00 |
| 11 | V05 | polyester_spacer | 4 | 24 | +0.09 | cold_6 | temp_inspirada | 1.00 |
| 12 | V03 | cellulose | 8 | 24 | +0.07 | cold_6 | ΔP@30 | 1.00 |

## Chequeo de armazón (independiente de la variante)
- Espacio muerto p95: 44.9 mL (límite < 50 mL)
- CO₂ inspirado p95: 0.441 % (límite < 1 %)
Dependen de la geometría del armazón, no del medio: se evalúan una vez para el aparato.

## Sensibilidad: qué medir primero en el laboratorio
Propiedades ordenadas por cuánto mueven los resultados (swing normalizado, one-at-a-time). La de arriba es la que más conviene medir primero para reducir incertidumbre.

| # | propiedad | influencia (u.a.) |
| - | - | - |
| 1 | moisture_transfer | 36.719 |
| 2 | dead_space_ml | 18.740 |
| 3 | permeability_m2 | 14.329 |
| 4 | thermal_transfer | 11.208 |

**Qué medir primero:** `moisture_transfer`.

## Alcance y advertencia
- Las propiedades de los medios son estimaciones de literatura con rangos amplios, no mediciones; los números son para **priorizar qué prototipar**, no para predecir desempeño real.
- La **retención a 4 h** NO está modelada (requiere dinámica de saturación/condensación → banco físico). Este tamiz cubre solo el desempeño por respiración en estado estable.
- SIMULADO: no alimenta el gate de aceptación ni sustituye el ensayo físico. NO USAR EN HUMANOS.
