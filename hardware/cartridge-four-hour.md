# Validación trazable de cuatro horas del cartucho HME

> **PENDIENTE DE ENSAYO FÍSICO. SOLO BANCO. NO USAR EN HUMANOS.**

Versión normativa: `cartridge-four-hour-v1`.

## Puerta de elegibilidad

Una variante entra a esta fase solo cuando sus tres unidades (`R1`, `R2` y `R3`) son réplicas físicas independientes y aparecen como aprobadas en artefactos `stage30` y `stage60` finalizados. Ambos artefactos, sus agendas, sus SHA-256 y todos los archivos referenciados deben abrirse y validarse con `verify_finalized_session_artifact`; un valor `passed` copiado a mano no constituye evidencia. El replay debe reconstruir exactamente los resultados y confirmar `session_valid=true` y `passed=true` para las mismas tres réplicas independientes en ambas etapas. Si falta un archivo, no coincide un SHA-256 o el replay falla, la variante no es elegible.

Antes de fabricar o ensayar, congelar en un manifiesto: versión de protocolo, commit Git, IDs de variante/unidad, lote y orientación del medio, geometría, masa seca inicial, agenda, semilla, bloque, instrumentos, calibraciones y controles. Preservar manifiesto y SHA-256.

## Caracterización puntual previa

Cada réplica elegible se caracteriza en `ac_22`, `ac_16` y `cold_6` exactamente a **30 L/min**, usando los perfiles respiratorios aprobados en el Plan 01. El control ambiental actual se mide durante cada punto; no se sustituye por el setpoint nominal. Aleatorizar el orden dentro de bloques y registrar bloque, secuencia, control, calibración, puesta a cero y prueba de fugas. Una sesión inválida no produce PASS.

En cada ambiente y réplica se aplican, sin promediar fallos, todos estos límites:

- ganancia de humedad ≥ 5 mg/L;
- temperatura inspirada en `ac_16` ≥ 20 °C y en `cold_6` ≥ 14 °C;
- caída de presión < 100 Pa a 30 L/min y < 200 Pa a 60 L/min;
- CO₂ inspirado < 1 %;
- espacio muerto añadido < 50 mL;
- cero gotas y cero partículas por encima del control.

## Selección predefinida del peor ambiente

El peor ambiente de una variante se congela **antes** del ensayo largo. Para cada ambiente se toma el menor `humidity_gain_mg_l` observado entre cualquiera de sus tres réplicas a la referencia de 30 L/min. Se elige el ambiente cuyo mínimo sea menor. En empate exacto, el orden conservador y determinista es `cold_6 > ac_16 > ac_22` (el primero gana). Registrar valores fuente, IDs de corrida y SHA-256 en el manifiesto. No se permite escoger o cambiar el ambiente después de ver el ensayo largo.

## Ensayo continuo de 240 minutos

Ensayar cada variante finalista con tres réplicas independientes durante cuatro horas, todas en el mismo peor ambiente predefinido. Ejecutar por bloques aleatorizados con controles intercalados; congelar antes del inicio la agenda y su hash. Documentar calibración, cero y fugas antes y después, condiciones ambientales reales y cualquier desviación. No hay sujetos humanos.

Conservar archivos separados, no vacíos y con SHA-256 para señales crudas continuas: FLOW/DP a 20 Hz, CO₂ a 10 Hz y temperatura/humedad (TRH) a la máxima frecuencia soportada y calibrada por el instrumento. Conservar además evidencia separada de gotas/partículas. La custodia de TRH registra instrumento, calibración, canal, ID de corrida y duración. El CSV agregado de 240 ventanas consecutivas de 60 s es un **derivado verificado**; no es señal cruda y nunca puede compartir ruta con FLOW/DP, CO₂, TRH ni evidencia visual. Generar resúmenes descriptivos en los timepoints 0, 30, 60, 90, 120, 150, 180, 210 y 240 minutos. Estos timepoints no definen ni desplazan las ventanas normativas y no se centran fuera del rango adquirido. Cada resumen referencia las rutas y hashes de sus señales crudas, evidencia y agenda.

Cada canal crudo usa CSV UTF-8 plano o `.csv.gz` con formato `HME_RAW_V1`. Primera línea: `# schema=HME_RAW_V1,channel=...,run_id=...,sample_rate_hz=...,duration_s=14400`; la segunda contiene encabezados exactos del canal. FLOW/DP usa `timestamp_s,flow_lpm,pressure_drop_pa`; CO₂ usa `timestamp_s,inspired_co2_percent`; TRH usa `timestamp_s,inlet_temp_c,inlet_rh_percent,inspired_temp_c,inspired_rh_percent`; seguridad usa `timestamp_s,droplets_detected,particles_above_control`. Los timestamps son crecientes, cubren las 240 ventanas semiabiertas y los booleanos son literalmente `true`/`false`. El replay vuelve a abrir estos mismos bytes, verifica hash, metadatos, frecuencia, conteos, huecos, dominios y conciliación contra cada ventana del derivado.

El espacio muerto se custodia aparte como JSON estricto `HME_DEAD_SPACE_V1`, ligado al `run_id`, instrumento, unidad `mL`, calibración SHA-256, medida e incertidumbre expandida (0–5 mL). La decisión usa siempre el límite superior `medida + incertidumbre`; 50 mL o más falla. Se prefiere `gas_displacement`, sin líquido en el cartucho. `volumetric_fixture` solo se admite sobre un útil geométrico fuera del cartucho y debe quedar documentado. La masa usa JSON `HME_MASS_V1`, unidad `g`, instrumento, calibración existente y nueve puntos 0–240 min cada 30 min; se preserva para custodia, pero no decide aceptación.

Registrar masa antes y después. Puede registrarse cada 30 minutos únicamente si el procedimiento congelado permite hacerlo sin romper el sello ni alterar el circuito. Si exige desmontaje, no realizar pesajes intermedios: justificarlo y conservar solo masa pre/post. Nunca abrir el conjunto para completar una celda.

## Cálculo y decisión por réplica

La retención se calcula como `(ganancia de humedad final / ganancia de humedad inicial) × 100`, es decir, **final / inicial**. La línea base usa exactamente `[0, 60 s]` y la ventana final exactamente `[14340, 14400 s]`, ambas a 30 L/min. La ganancia inicial debe ser positiva y trazable. Cada réplica debe conservar ≥ 80 %.

Una variante queda `DESCARTADA` si cualquiera de sus tres réplicas:

- retiene menos de 80 %;
- alcanza o supera el límite de presión o CO₂;
- presenta gotas o partículas sobre el control;
- incumple cualquier límite térmico, de humedad o espacio muerto aplicable.

No se usa el promedio para ocultar un fallo. Solo una variante cuyas tres réplicas cumplan todo recibe `APROBADA PARA INTEGRACIÓN`.

Una corrida inválida nunca cuenta como aprobada. Se permite máximo una repetición por causa predeclarada, identificable y corregida (por ejemplo, pérdida de energía o evidencia de calibración inválida); conservar ambos intentos y su causa. Una segunda invalidación por la misma causa, o una causa no predeclarada, deja la variante `DESCARTADA`. No borrar ni seleccionar intentos por conveniencia.

## Integridad y salida

El expediente contiene agenda, manifiesto, commit, versión, archivos crudos, CSV resumen, calibraciones, cero, fugas, controles ambientales, observaciones de gotas/partículas, masas, hashes y decisión reproducible. Los únicos estados de decisión son `DESCARTADA` y `APROBADA PARA INTEGRACIÓN`. La aprobación documental o un render CAD no reemplazan el ensayo físico. Plan 03 permanece bloqueado hasta disponer simultáneamente de cartucho y bypass físicamente aprobados.
