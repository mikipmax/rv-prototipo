# Ensamblaje del cartucho HME bipieza

> Investigación para **solo banco**. **No usar en humanos**. Sin afirmaciones de biocompatibilidad, esterilidad, seguridad clínica o eficacia médica.

## Trazabilidad y cupón de ajuste

Registrar variante, lote, réplica, impresora, material, orientación y proceso. Fabricar un **cupón de tolerancia** por cada lote/proceso con tres interferencias por lado: **0,05 / 0,10 / 0,15 mm**. Este diseño usa **ajuste por interferencia reversible**, no un snap certificado.

Ensayar cada cupón con dinamómetro: fuerza de **inserción ≤ 30 N**, fuerza de retención/remoción de **5–20 N**, durante **20 ciclos**. Aceptar solo si permanece sin grietas, sin debris, sin aflojamiento y sin deformación que invada el flujo. Elegir y registrar retainer_interference_mm según el cupón aceptado. Si cualquier fuerza queda fuera del rango, no usar: ajustar parámetro y reimprimir.

## Stack y compresión controlada

Medir el stack real: medio más dos mallas. La distancia fija entre el labio y la cara interior del retenedor es:

    medium_thickness_mm + 2 × mesh_thickness_mm − stack_compression_mm

Valor inicial de **compresión objetivo: 0,15 mm**, siempre medido y registrado. Confirmar espesor real antes del montaje. La compresión no controlada queda prohibida; si el stack no coincide, regenerar CAD o seleccionar otro espesor, nunca forzar.

## Dimensiones de corte y área libre

Leer chamber_width, chamber_height, cut_width y cut_height desde ECHO de OpenSCAD. Cortar medio y mallas a cut_width × cut_height; cada corte descuenta cut_tolerance_mm (0,4 mm total por defecto) de la cámara. Confirmar con calibre área abierta real, espesor, deadspace y masa. frontal_area_cm2 es área terminal libre después de labios.

## Secuencia y orientación

Desde interior hacia exterior:

1. **Labio fijo del cuerpo**, abertura redondeada hacia flujo inspirado.
2. **Malla interior antidesprendimiento**, plana y sin fibras sobre cierre.
3. **Medio HME**, sin sales, sin nanopartículas, sin perfumes, sin aceites y sin fármacos; plano.
4. **Malla exterior hidrófoba permeable**, cara hidrófoba al exterior.
5. **Retenedor desmontable**, punta con lead-in primero desde exterior; insertar recto y uniforme hasta que flange haga tope.

El lead-in comienza menor que cámara; sección de enganche supera cámara por interferencia registrada. Flange limita posición axial y permite extracción. Para retirar, sujetar flange por lados opuestos y tirar axialmente; no hacer palanca contra malla ni introducir herramientas en flujo.

## Acondicionado y masa

Acondicionar seco durante 24 h en recipiente cerrado con desecante separado. Registrar **masa inicial con resolución de 0,01 g** antes de cada ensayo.

## Impresión de banco

- **PETG** u otro material documentado, siempre solo banco.
- Boquilla de 0,4 mm; altura de capa ≤ 0,2 mm; mínimo **4 perímetros**.
- Cuerpo con labio fijo sobre cama; retenedor con flange sobre cama, salvo evidencia del cupón.
- Soportes fuera del flujo; ningún adhesivo o soporte expuesto en abertura/cámara.
- Registrar contracción y fuerzas del cupón por lote/proceso.
- Desbarbar solo exterior y lead-in. No agrandar apertura a mano. Limpieza compatible documentada.

## Inspección y rechazo

Inspeccionar rebabas, grietas, fuga, captura de malla y flange. Rechazar por retenedor suelto, retenedor atascado, fibra atrapada, pliegue, grieta, fuga, gota, partícula, debris o desprendimiento. Rechazar si compresión difiere de objetivo o si necesita adhesivo.

Uso exclusivo en banco instrumentado y sin sujetos. No realizar respiración humana, ajuste facial ni exposición clínica.
