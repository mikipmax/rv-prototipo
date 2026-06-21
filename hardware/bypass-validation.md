# Validación del cupón de bypass mecánico HME

> **PENDIENTE DE ENSAYO FÍSICO — NO APROBADO. SOLO BANCO. NO USAR EN HUMANOS.**

## Arquitectura
Asiento impreso, membrana flexible inerte de banco y clamp de raíz. El borde libre abre y resella. La membrana no se imprime; el CAD no predice presión de apertura. Sin adhesivo en el flujo, sin sales, sin nanopartículas, sin perfumes, sin aceites y sin fármacos. Sin gotas, sin partículas ni debris.

## Matriz trazable
Cada configuration_id identifica cupón (lote, material, revisión), membrana (lote, material, espesor) y clamp (ID, precarga). No mezclar configuraciones.

## Evidencia y acondicionamiento
Registrar calibración, puesta a cero y prueba de fugas; una inválida invalida la corrida. Conservar SHA-256 del crudo y evidencia. Para húmedo aplicar agua purificada con micropipeta o masa registrada, anotar cantidad, instrumento y tiempo, sin aerosol hacia el flujo. Para blocked instalar tapón impermeable verificado en vía principal sin bloquear bypass.

## Campaña por configuración
En cada flujo de 30 y 60 L/min: **100 ciclos secos**, **20 ciclos húmedos** y **20 ciclos con vía principal bloqueada**. Son 140 ciclos por flujo, 280 ciclos totales y **560 eventos medidos** (280 aperturas + 280 cierres). Secuencia aleatoria reproducible con semilla; alternar flujo inicial. No promediar ni omitir.

## Aceptación
- Apertura y presión del sistema tras abrir **< 100 Pa** a 30 L/min y **< 200 Pa** a 60 L/min.
- Margen provisional de diseño **≤ 80 Pa** y **≤ 160 Pa**; no sustituye límites estrictos.
- Cierre ≥ 0 y menor que apertura, sin atasco.
- Fuga post-cierre **≤ 0,5 L/min** a **20 Pa**.
- Sin gotas, sin partículas, sin debris; evidencia válida.

Cualquier fallo descarta configuración. Conteos completos, no promedios. **PENDIENTE DE ENSAYO FÍSICO; NO APROBADO.**
