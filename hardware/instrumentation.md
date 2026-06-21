# Instrumentación del banco respiratorio HME

## Topología y dirección del flujo

La cadena inspiratoria se monta en este orden:

recinto -> TRH-IN -> FLOW (inline) -> HEAD-01/mascarilla -> DP upstream -> cartucho -> DP downstream -> TRH-MASK -> CO2 -> pulmón

FLOW-01 se instala en línea. Las dos tomas de DP-01 quedan inmediatamente antes y después del cartucho. TRH-IN-01 queda upstream del conjunto. TRH-MASK-01 y CO2-01 quedan downstream del cartucho y antes del pulmón, en una sección de medición definida cuyo diámetro, longitud y volumen se mantienen entre corridas.

PART-01 usa dos puertos equivalentes: upstream como control y downstream del cartucho. Ambos muestreos usan el mismo caudal, tiempo, longitud y geometría de tubing; esos valores se registran. Se ejecutan blancos por sesión.

En inspiración la dirección es del recinto hacia el pulmón. En exhalación es inversa:

pulmón -> EXH -> sección downstream -> cartucho -> HEAD-01/mascarilla -> FLOW -> recinto

EXH-01 acondiciona la exhalación antes de su entrada a la mascarilla.

## Cabezal, sello y espacio muerto

HEAD-01 representa la interfaz naso-oral. Antes de cada corrida se registran su ID, geometría, volumen interno, orientación, fijación, sello, puertos y configuración de montaje. Se realiza una prueba de fuga previa: la fuga debe ser <=5% del volumen inspirado por ciclo o <=5% del flujo fijado en pruebas constantes. Si excede el umbral, la corrida es inválida.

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