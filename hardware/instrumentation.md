# Instrumentación del banco respiratorio HME

## Cadena de medición

La cadena inspiratoria se monta en este orden exacto:

`recinto -> TRH-IN -> mascarilla/cabezal -> TRH-MASK -> pulmón`

Una rama de medición reúne `FLOW/DP/CO2/PART`. Sus tomas se ubican de forma que midan flujo, presión diferencial, CO2 inspirado y partículas sin introducir derivaciones o volúmenes que invaliden la medición del espacio muerto. La posición, longitud y volumen interno de cada toma se registran en la evidencia de la corrida.

Durante la exhalación, el retorno sigue esta dirección:

`pulmón -> EXH -> mascarilla`

## Adquisición y sincronización

- Registrar flujo, presión y CO2 a una frecuencia de al menos 10 Hz.
- Registrar TRH a la máxima frecuencia disponible del instrumento y documentar su tiempo de respuesta.
- Sincronizar los timestamps de todos los canales antes de cada corrida y conservar una referencia común de inicio y fin.
- Vincular los archivos, identificadores de instrumentos, ajustes, certificados y observaciones al identificador único de cada corrida.

## Cero, calibración y evidencia

Antes de cada corrida se ejecutan y documentan los ceros requeridos, incluido el cero de presión diferencial. Las calibraciones o comparaciones se realizan según `bom.csv`: patrones de flujo y temperatura, sales saturadas, gases de cero y patrón, pesas, blancos y verificaciones volumétricas. La evidencia por corrida incluye fecha, operador, instrumento, número de serie, vigencia de calibración, resultado del cero, configuración, condiciones ambientales y archivos crudos.

La colocación de sensores y tomas debe evitar alterar la resistencia, las fugas y el espacio muerto del sistema. Cualquier volumen añadido se mide y se incluye en el cálculo del espacio muerto; si la disposición impide demostrar el límite, la corrida no es válida.

Este banco y sus protocolos son exclusivamente preclínicos. Nada se prueba en humanos.
