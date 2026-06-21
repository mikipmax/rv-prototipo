# Ensamblaje del cartucho HME bipieza

> Prototipo de investigación para **solo banco**. **No usar en humanos**. No se afirma biocompatibilidad, esterilidad, seguridad clínica ni aptitud como dispositivo médico.

## Trazabilidad y tolerancia antes del montaje

Registrar variante, lote y réplica del cuerpo, retenedor, medio y mallas. Imprimir primero un **cupón de tolerancia** con el mismo material, orientación y parámetros. Verificar en el cupón que el ajuste friction-snap sea reversible antes de producir el marco; ajustar retainer_clearance_mm dentro de 0,15–0,40 mm según la medición, nunca por suposición.

Medir área abierta real, espesor, deadspace y masa. Medir también el stack real: espesor del medio más ambas mallas. Elegir axial_clearance_mm para que el espacio entre caras de retención sea:

    medium_thickness_mm + 2 × mesh_thickness_mm + axial_clearance_mm

Registrar holgura axial y **compresión objetivo**. La compresión no controlada está prohibida.

## Dimensiones de corte

Obtener chamber_width, chamber_height, cut_width y cut_height desde el ECHO de OpenSCAD para cada variante. Cortar medio y ambas mallas a cut_width × cut_height; el CAD calcula cada dimensión de corte como dimensión de cámara menos cut_tolerance_mm (0,4 mm total por defecto). Confirmar dimensiones reales con calibre. No reducir la abertura terminal: frontal_area_cm2 representa área libre después de labios.

## Secuencia y orientación obligatorias

Desde la cara interior hacia la cara exterior:

1. **Labio fijo del cuerpo**: orientar su abertura redondeada hacia el flujo inspirado.
2. **Malla interior antidesprendimiento**: apoyar plana contra el labio fijo, sin pliegues ni fibras sobre el sello.
3. **Medio HME**, sin sales, sin nanopartículas, sin perfumes, sin aceites y sin fármacos. Insertar plano, sin compresión no controlada.
4. **Malla exterior hidrófoba permeable**: orientar la cara hidrófoba hacia el exterior y mantener libre toda la apertura.
5. **Retenedor desmontable**: introducir desde la cara exterior, recto y por presión uniforme hasta el tope. El flange queda accesible para extracción.

Para desmontar, sujetar el flange por lados opuestos y extraer axialmente con movimiento uniforme. No hacer palanca contra la malla, no perforar el medio y no usar herramientas dentro del paso de aire.

## Acondicionado y masa

Acondicionar seco durante 24 h en recipiente cerrado, con desecante físicamente separado del cartucho. Después registrar **masa inicial con resolución de 0,01 g** antes de cada ensayo.

## Impresión para banco

- Material recomendado inicial: **PETG** u otro material documentado, siempre solo banco.
- Boquilla de 0,4 mm; altura de capa ≤ 0,2 mm; al menos **4 perímetros**.
- Imprimir cuerpo con labio fijo sobre la cama y retenedor con flange sobre la cama, salvo que el cupón demuestre otra orientación más precisa.
- Mantener soportes fuera del flujo. No permitir soportes ni adhesivo expuesto dentro de abertura o cámara.
- Imprimir y medir cupón de tolerancia por lote/material. Registrar contracción, clearance efectivo y fuerza cualitativa de inserción/extracción.
- Desbarbar solo superficies externas y lead-in. No agrandar la apertura a mano. Limpiar con método compatible documentado.

## Inspección y rechazo

Inspeccionar rebabas, grietas, fuga periférica, mesh capture y flange de extracción. Confirmar captura uniforme, apertura libre y retirada reversible sin daño.

Rechazar si existe **retenedor suelto**, **retenedor atascado**, **fibra atrapada**, malla plegada, fuga, grieta, gota, partícula o desprendimiento. Rechazar también si la compresión medida difiere de la compresión objetivo o si el ajuste necesita adhesivo.

## Límite de uso

Uso exclusivo en banco instrumentado y sin sujetos. No realizar pruebas de respiración humana, ajuste facial ni exposición clínica. Materiales y geometría solo permiten comparar variantes; no demuestran seguridad ni desempeño médico.
