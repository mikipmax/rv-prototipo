# Validación del cupón de bypass mecánico HME

> **PENDIENTE DE ENSAYO FÍSICO — NO APROBADO. SOLO BANCO. NO USAR EN HUMANOS.**

## Arquitectura e identidad congelada

El cupón usa asiento impreso, membrana flexible inerte de banco y clamp mecánico. El borde libre abre y resella. La membrana no se imprime: **el CAD no predice** presión de apertura ni desempeño. El CAD solo comprueba la colocación geométrica del asiento, la membrana y el clamp.

Cada `configuration_id` congela exactamente `coupon_id`, material del cupón, revisión CAD, lote/material/espesor de membrana, `clamp_id` y precarga del clamp. Las 280 filas deben repetir esa identidad sin cambios. No mezclar configuraciones.

La membrana se apoya en la cara superior del asiento. El clamp se coloca con compresión nominal de 0,05 mm, siempre mayor que cero y menor que el espesor real registrado de la membrana. Registrar la precarga en N; la compresión y la precarga son controles geométrico/mecánico, no predicciones de apertura.

Sin adhesivo en el flujo, sin sales, sin nanopartículas, sin perfumes, sin aceites y sin fármacos. Sin gotas, sin partículas ni debris.

## Evidencia previa a cada corrida

Registrar identificadores no vacíos y SHA-256 de 64 caracteres hexadecimales para datos crudos, calibración y prueba de fugas. `calibration_valid`, `zero_valid`, `leak_check_valid` y `run_valid` deben ser verdaderos. Una calibración, puesta a cero o prueba de fugas inválida invalida la observación.

Antes de cada rampa, el caudal inicial debe ser exactamente 0 L/min. La rampa parte desde cero hasta el flujo objetivo; no se admite comenzar con flujo residual. La fuga post-cierre se mide a **20 Pa**, con tolerancia de presión de **20 ± 0,5 Pa**, y debe ser **≤ 0,5 L/min**.

## Condiciones trazables

- `dry`: campos de humectación en cero/vacíos y campos de tapón vacíos/falsos.
- `wet`: aplicar una masa positiva de **agua purificada**. Registrar masa en g, ID no vacío del instrumento, SHA-256 de 64 hexadecimales de su evidencia y duración positiva de acondicionamiento en segundos. No producir aerosol hacia el flujo. Los campos de tapón permanecen vacíos/falsos.
- `blocked`: instalar un tapón impermeable con ID no vacío en la vía principal, sin bloquear el bypass, y verificarlo (`blocked_verified = true`). Los campos de humectación permanecen en cero/vacíos.

## Orden y cobertura de campaña

Una configuración contiene exactamente 280 observaciones: para cada flujo de 30 y 60 L/min, **100 ciclos secos**, **20 ciclos húmedos** y **20 ciclos con vía principal bloqueada**. Son 140 observaciones por flujo y **560 eventos medidos** (280 aperturas + 280 cierres).

Generar el orden aleatorio antes del ensayo con una semilla entera registrada e idéntica en todas las filas. Guardar `sequence_index` único y exactamente completo de 1 a 280. La semilla y el orden se congelan antes de medir; no reordenar, promediar ni omitir resultados.

## Aceptación

- Apertura y presión del sistema tras abrir **< 100 Pa** a 30 L/min y **< 200 Pa** a 60 L/min.
- Margen provisional de diseño **≤ 80 Pa** y **≤ 160 Pa**; no sustituye los límites estrictos.
- Cierre ≥ 0 y menor que apertura, sin atasco.
- Fuga post-cierre **≤ 0,5 L/min** durante prueba a **20 ± 0,5 Pa**.
- Sin gotas, sin partículas, sin debris y con toda la evidencia válida.

Cualquier observación fallida descarta la configuración completa. Conteos completos, no promedios. **PENDIENTE DE ENSAYO FÍSICO; NO APROBADO; NO USAR EN HUMANOS.**
