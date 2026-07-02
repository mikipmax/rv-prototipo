# Especificación visual — HME versión 3

Fecha: 2026-07-01
Estado: dirección de forma y color aprobada para concepto. **Investigación de banco. No es dispositivo médico, no se ha probado en humanos, no debe usarse en personas.**

Este documento acompaña al concepto navegable `reports/hme-v3-concept.html` y captura la
intención de forma y color para quien lleve el diseño a una herramienta de modelado
industrial (Blender, Fusion, Rhino). No es CAD manufacturable ni sustituye el marco de
cartucho de banco (`cad/cartridge_frame.scad`), que sigue siendo la pieza funcional real.

Referencia de producto: `docs/superpowers/specs/2026-06-26-hme-version-3-diseno-industrial.md`.

## 1. Qué es y qué no es

- **Es:** una dirección de forma/color para una mascarilla naso-oral pasiva, discreta, de
  perfil bajo, con cartucho HME central reemplazable y bypass lateral oculto.
- **No es:** un modelo con dimensiones finales, ni una malla imprimible, ni una validación
  de ajuste, confort, sellado o eficacia. Toda referencia a "comodidad" o "discreción" es
  hipótesis de diseño, no medición en usuario.

## 2. Lenguaje visual

- Silueta **baja y conforme a la cara**: sigue puente nasal, mejillas y mentón sin volumen
  tipo respirador. La lectura debe ser "cáscara fina que abraza la cara", no "pod" macizo.
- Cara exterior textil, mate, en grafito / carbón / gris cálido.
- Costuras limpias, bordes planos, transiciones suaves; una costura central vertical sutil.
- Cartucho central visible pero integrado como **nervadura o panel microperforado**, leído
  como detalle estético, no como filtro pegado.
- Bypass como **ranura técnica mínima** en la mejilla/borde inferior, no como válvula.
- Evitar: estética hospitalaria, industrial pesada, deportiva extrema o sci-fi.

## 3. Perfil y proporción (objetivos de concepto, no medidas finales)

El aprendizaje central de la iteración: **la discreción se logra por la forma, no solo por
el número de grosor.** El cuerpo debe ser una cáscara delgada casi plana en los pómulos, con
la profundidad concentrada únicamente en el módulo central sobre nariz y boca.

| Elemento | Objetivo de concepto |
|---|---:|
| Ancho facial (oreja a oreja de cobertura) | ~13 cm |
| Alto (puente nasal a mentón) | ~12 cm |
| Profundidad en pómulos/bordes | casi plana, pocos mm |
| Profundidad frontal central (cuerpo) | perfil bajo, ~15–18 mm sobre nariz/boca |
| Saliente del módulo de cartucho | < 18 mm (heredado del spec) |
| Perfil lateral | lo más pegado posible a la mejilla |

El **piso físico** está en el módulo central: aloja el medio HME (4–8 mm) más malla,
retenedor y una cámara de aire de bajo volumen. Por eso ese punto no puede ser tan fino como
un tapaboca de tela. El resto de la pieza sí puede ser casi plano.

## 4. Cartucho central

- Reemplazable sin herramientas, orientación táctil discreta, retén de clic o bayoneta suave.
- Dos tratamientos visuales candidatos (ambos en el concepto navegable):
  - **nervadura vertical** microperforada;
  - **panel ovalado** microperforado.
- Debe verse como parte del diseño, con sello perimetral propio para que el aire no rodee el
  medio. Compatible con áreas de cartucho de 24 y 36 cm² ya exploradas en el proyecto.

## 5. Bypass invisible

- Ranuras laterales/inferiores normalmente cerradas, que se lean como línea de ventilación
  secundaria, no como pieza médica.
- Mecánico y pasivo: sin batería, sensor ni software. Abre por diferencial de presión.
- No debe crear fuga dominante en operación normal.

## 6. Colorways

Grafito (base), carbón (más oscuro), gris cálido. Textil mate; el módulo de cartucho en
antracita con grilla microperforada como contraste sutil; correas en elastómero oscuro.

## 7. Sujeción

Correas elásticas planas, ajustables, detrás de orejas o cabeza; sin presión excesiva sobre
el puente nasal; mantienen el cartucho alineado en habla y movimiento bajo/moderado.

## 8. Criterios de ingeniería heredados (no negociables por estética)

La forma debe seguir permitiendo cumplir, en banco: ganancia de humedad ≥ 5 mg/L; aire
inspirado ≥ 20 °C desde 16 °C y ≥ 14 °C desde 6 °C; caída de presión < 100 Pa a 30 L/min y
< 200 Pa a 60 L/min; CO₂ inspirado < 1 %; volumen muerto < 50 mL; retención ≥ 80 % tras 4 h;
sin gotas ni partículas sobre control; bypass repetible y trazable.

## 9. Cómo ver el concepto

Abrir `reports/hme-v3-concept.html` en un navegador (requiere internet: carga Three.js por
CDN). Controles: rotar/zoom con el mouse; toggles de forma de cartucho, colorway y vista
explotada (muestra el cartucho central saliendo como pieza reemplazable). Es un concepto para
decidir dirección de forma y color; se verifica a ojo, no con pruebas.

## 10. Próximo paso sugerido para un diseñador industrial

Reconstruir el cuerpo como superficie orgánica conforme a un escaneo/antropometría real de
cara, envolviendo (no reemplazando) el alojamiento del cartucho, y verificar el volumen muerto
resultante contra el límite de 50 mL antes de cualquier prototipo. El estado sigue siendo
preclínico: no hay eficacia demostrada ni seguridad en humanos.
