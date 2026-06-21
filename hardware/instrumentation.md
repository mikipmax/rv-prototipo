# Instrumentación del banco respiratorio HME

## Topología y dirección del flujo

La mascarilla con su cartucho se monta y sella sobre HEAD-01. Las rutas exactas son:

Inspiración: ambiente/recinto -> TRH-IN -> FLOW inline bidireccional -> DP-up cara externa -> cartucho integrado en mascarilla montada en HEAD-01 -> DP-down cara interna -> TRH-MASK + CO2 en zona respiratoria -> vía aérea HEAD-01 -> pulmón.

Exhalación, reversa exacta: pulmón -> vía aérea HEAD-01 -> zona respiratoria -> DP-down/cara interna -> cartucho -> DP-up/cara externa -> FLOW -> ambiente/recinto.

FLOW-01 se instala en línea y es bidireccional. DP-up y DP-down son tomas inmediatamente adyacentes a las caras externa e interna del cartucho. La convención de signo es DP = P_up - P_down: positiva durante inspiración y negativa durante exhalación. TRH-IN-01 queda upstream del conjunto; TRH-MASK-01 y CO2-01 comparten una zona respiratoria definida entre la cara interna y la vía aérea de HEAD-01. EXH-01 acondiciona el flujo generado por el pulmón antes de que ingrese a esa vía aérea durante exhalación.

PART-01 usa puertos de muestreo matched: upstream/control en la cara externa y downstream en la cara interna. Ambos puertos tienen igual geometría, diámetro, longitud de tubing, caudal y tiempo de muestreo; se registran sus IDs y valores. Se ejecutan blancos por sesión.

## Cabezal, sello y espacio muerto

HEAD-01 representa la interfaz naso-oral. Antes de cada corrida se registran su ID, geometría, volumen interno, orientación, fijación, sello, puertos y configuración de montaje.

El leak-check se ejecuta antes de cada corrida y sin desmontar ni mover después la interfaz mascarilla-cabezal:

1. Instalar una placa impermeable temporal que selle completamente cartucho y bypass. Verificar y registrar primero la fuga propia de la placa.
2. Conectar LFLOW-01 en la línea de pulmón/compensación y, mediante esa línea, aplicar en la zona respiratoria una presión relativa al ambiente de -100 Pa.
3. Estabilizar durante 10 s y después mantener y medir durante 30 s. Registrar presión zona-respiratoria versus ambiente y Q_makeup medido explícitamente por LFLOW-01 en la línea de pulmón/compensación. FLOW-01 permanece en la ruta externa y no se usa para Q_makeup.
4. Repetir el procedimiento a +100 Pa.
5. Calcular por dirección: leak% = abs(Q_makeup) / 30 L/min * 100.
6. Cada dirección debe cumplir leak% <=5%, equivalente a abs(Q_makeup) <=1.5 L/min. Si cualquiera falla, la corrida es inválida.
7. Registrar temperatura y HR, montaje, presión media y dispersión, caudal de compensación medio y dispersión, sentido de presión e ID de la placa.
8. Retirar la placa y colocar cartucho y bypass en el estado de ensayo sin mover el sello mascarilla-cabezal. Cualquier movimiento del sello obliga a repetir el leak-check.

Por cada leak-check se registran ID y número de serie de LFLOW-01, calibración vigente, resultado del cero y canal de adquisición. Después del leak-check, LFLOW-01 se retira o se aísla mediante una válvula sin volumen comunicado; no añade volumen a la ruta respiratoria durante el ensayo normal.

Para cada sensor y toma se registran posición, ID y longitud de tubing, diámetro y volumen interno. Todos los volúmenes añadidos se suman al cálculo del espacio muerto. Ninguna toma puede puentear el cartucho ni alterar la comparación entre configuraciones.

## Adquisición y sincronización

- Registrar FLOW-01 y DP-01 a >=20 Hz, con ancho de banda útil >=5 Hz.
- Registrar CO2-01 a >=10 Hz o a la máxima frecuencia del equipo si es menor; medir y corregir su retardo de transporte y respuesta.
- Registrar TRH a la máxima frecuencia disponible y documentar tiempo de respuesta.
- Sincronizar los timestamps de todos los canales antes de cada corrida.
- Conservar señales crudas y corregidas, factores de calibración, retardos y trazabilidad del procesamiento.

La ventana primaria de análisis es el 50% central de cada fase inspiratoria, después de corregir retardos de transporte y respuesta. Se documentan la detección de fase, corrección aplicada, número de ciclos, tiempo de respuesta y método de promedio. Los resultados de cada canal se promedian dentro de esa ventana y luego entre los ciclos válidos.

## Cero, calibración y evidencia

Antes de cada corrida se documentan los ceros requeridos. DP-01 se verifica en -200, -100, 0, +100 y +200 Pa contra un patrón y se pone a cero por corrida. CO2-01 se calibra con gas cero y gas certificado que incluya o acote 1.0%. Las demás calibraciones o comparaciones siguen bom.csv.

La evidencia por corrida incluye fecha, operador, identificadores y números de serie, vigencia de calibración, ceros, span, configuración, condiciones ambientales, leak-check, montaje y archivos crudos.

## Criterio de partículas

Para cada bin de tamaño se calcula:

delta = downstream - upstream

particles_above_control es verdadero cuando delta supera el mayor valor entre la incertidumbre expandida al 95% y 3σ del blanco para ese bin. El caudal y tiempo upstream/downstream deben coincidir y quedar registrados. Si la incertidumbre, el blanco o la comparación por bin no pueden cuantificarse, la corrida es inválida y no puede clasificarse como PASS.

Este banco y sus protocolos son exclusivamente preclínicos. Nada se prueba en humanos.

## Agregados de campaña y trazabilidad cruda

El CSV de campaña contiene agregados de los canales fuente FLOW, DP y CO2. Cada fila declara window_start_s, window_end_s y source_sample_count, además del timestamp representativo y los valores agregados. Las ventanas deben cubrir las cuatro horas de forma continua, sin huecos ni solapamientos, y el conteo debe demostrar una frecuencia fuente de al menos 10 Hz.

Los archivos crudos muestreados a 10 Hz o más se conservan junto con calibraciones, correcciones y trazabilidad del procesamiento. El gate automático verifica continuidad y conteo de los agregados; no reemplaza ni elimina la evidencia cruda necesaria para auditoría.

Las ventanas inicial y final de retención son agregados dedicados de 60 s a 30 L/min. Las ventanas intermedias no pueden superar 3600 s. Cada agregado registra max_source_gap_s y debe cumplir un hueco máximo de 0.2 s, además del conteo mínimo a 10 Hz. Los archivos crudos se preservan íntegros para trazabilidad.
