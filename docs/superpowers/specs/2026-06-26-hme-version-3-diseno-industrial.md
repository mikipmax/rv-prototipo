# Diseño industrial versión 3: wearable HME urbano discreto

Fecha: 2026-06-26  
Estado: concepto visual aprobado para especificación industrial  
Ámbito: investigación aplicada y prototipo de banco. **No es dispositivo médico aprobado, no se ha probado en humanos y no debe usarse en personas.**

## 1. Decisión de diseño

Se adopta la **versión 3** como dirección principal: una mascarilla naso-oral pasiva, compacta y de apariencia urbana, más cercana a un accesorio técnico/fashion que a un respirador médico.

El objetivo visual es que el cartucho HME y el bypass existan, pero no parezcan piezas añadidas. Deben integrarse en el lenguaje formal del producto: una pieza sobria, baja, textil, con un módulo central delgado que se lea como detalle estético y funcional a la vez.

## 2. Intención de producto

La pieza busca acondicionar aire frío o seco mediante recuperación pasiva de calor y humedad desde la exhalación. Debe cubrir nariz y boca para:

- funcionar si el usuario alterna respiración nasal y oral;
- proteger garganta además de mucosa nasal;
- permitir mayor área de intercambio que una solución solo nasal;
- reducir dependencia de sellos intranasales o componentes invasivos.

El producto no debe prometer alivio clínico. La primera meta sigue siendo verificar en banco humedad, temperatura, resistencia, CO₂, partículas, gotas, retención de cuatro horas y operación del bypass.

## 3. Lenguaje visual

### Dirección aprobada

- Silueta baja, siguiendo puente nasal, mejillas y mentón sin volumen tipo respirador.
- Cara exterior textil en grafito, carbón o gris cálido.
- Costuras limpias, bordes planos y transiciones suaves.
- Cartucho central visible pero discreto: una banda/rib vertical u ovalada con microperforación.
- Bypass lateral oculto como ranura técnica mínima, no como válvula grande.
- Sin estética hospitalaria, industrial pesada, deportiva extrema o sci-fi.

### Imagen mental

Una mezcla entre accesorio urbano de invierno, mascarilla textil premium y wearable técnico. Si alguien lo ve a distancia, debe parecer una mascarilla elegante; de cerca, debe revelar que tiene una arquitectura de cartucho reemplazable.

## 4. Arquitectura física

```mermaid
flowchart LR
    A["Aire frío/seco exterior"] --> B["Grilla discreta del cartucho"]
    B --> C["Medio HME reemplazable"]
    C --> D["Cámara interna de bajo volumen"]
    D --> E["Nariz y boca"]
    E --> D
    D --> C
    C --> B
    F["Bypass lateral pasivo"] -. "solo abre por alta presión u obstrucción" .-> D
```

### Piezas principales

1. **Cuerpo textil reutilizable**
   - Da forma, soporte y apariencia.
   - No debe contener el medio HME principal.
   - Debe permitir lavado o limpieza según material final validado.

2. **Sello interno blando**
   - Borde de silicona o elastómero candidato alrededor de nariz, mejillas y zona inferior.
   - Debe reducir fugas sin marcar demasiado la piel.
   - Debe poder retirarse rápido con una mano.

3. **Cartucho HME central**
   - Reemplazable, delgado, insertado desde exterior o interior según facilidad de sellado.
   - Geometría candidata compatible con áreas de 24 y 36 cm² ya exploradas en el proyecto.
   - El exterior funciona como elemento visual: grilla, nervadura o panel microperforado.

4. **Retenedor del cartucho**
   - Marco rígido o semirrígido que comprime el medio sin aplastarlo.
   - Debe impedir bypass no deseado alrededor del cartucho.
   - Debe permitir cambio sin herramientas.

5. **Bypass mecánico pasivo**
   - Ranuras laterales o inferiores normalmente cerradas.
   - Abren ante presión diferencial excesiva, cartucho mojado u obstrucción parcial.
   - Deben degradar el sistema hacia respiración ambiental, nunca hacia bloqueo.

6. **Sistema de sujeción**
   - Elástico plano ajustable detrás de orejas o cabeza.
   - Debe evitar presión excesiva sobre puente nasal.
   - Debe mantener el cartucho alineado durante conversación y movimiento bajo/moderado.

## 5. Flujo de aire

### Operación normal

Durante exhalación, aire cálido y húmedo atraviesa el cartucho desde adentro hacia afuera. El medio retiene calor y humedad. Durante inhalación, el aire frío/seco entra por la misma zona, recupera parte de ese calor y humedad, y llega más acondicionado a nariz y boca.

### Operación de fallo seguro

Si el cartucho aumenta demasiado la resistencia por humedad, deformación, suciedad u obstrucción, el bypass lateral debe abrir. El desempeño HME puede bajar, pero el usuario no debe enfrentar bloqueo respiratorio en banco.

## 6. Geometría provisional

Estas dimensiones son objetivos iniciales para CAD ergonómico, no medidas finales:

| Elemento | Objetivo provisional |
|---|---:|
| Volumen muerto añadido | < 50 mL |
| Área frontal de cartucho | 24 o 36 cm² |
| Espesor de medio HME | 4 u 8 mm |
| Saliente máximo frontal | preferible < 18 mm |
| Altura visual del cartucho | integrada en zona nariz-boca |
| Perfil lateral | lo más pegado posible a mejilla |

La prioridad no es hacer el objeto mínimo a toda costa. La prioridad es cumplir simultáneamente humedad, temperatura, presión, CO₂ y discreción.

## 7. Materiales candidatos

| Pieza | Material candidato | Motivo | Pendiente |
|---|---|---|---|
| Cuerpo exterior | tejido técnico lavable, poliéster/nylon | apariencia urbana, bajo peso | limpieza, irritación, estabilidad |
| Sello interno | silicona o elastómero candidato | confort y reducción de fugas | biocompatibilidad, limpieza |
| Marco cartucho | PP, PC o material imprimible para prototipo | rigidez, retención, fabricación | validación mecánica |
| Grilla exterior | plástico microperforado o malla retenida | protección del medio y estética | partículas, gotas |
| Medio HME | celulosa, poliéster espaciador o híbrido | intercambio de calor/humedad | selección por banco |
| Bypass | membrana elastomérica fina | apertura pasiva | 280 ciclos físicos |

Ningún material queda autorizado para contacto humano por esta especificación.

## 8. Cartucho integrado

El cartucho debe verse como parte del diseño, no como filtro externo. La propuesta base:

- panel central vertical/ovalado con grilla fina;
- borde perimetral oculto bajo labio textil;
- retén de clic o bayoneta suave;
- marca táctil discreta para orientar inserción;
- sello perimetral propio para que el aire no rodee el medio;
- extracción con una uña o pestaña interna no visible desde fuera.

El cartucho debe seguir siendo trazable experimentalmente: variante, material, espesor, área, lote, masa inicial/final y evidencias de banco.

## 9. Bypass invisible

El bypass debe integrarse como ranuras laterales pequeñas en la zona de mejilla o borde inferior del módulo central. Reglas:

- normalmente cerrado;
- no depender de batería, sensor ni software;
- apertura por diferencial de presión;
- flujo suficiente para reducir esfuerzo ante obstrucción;
- resellado verificable;
- no crear fuga dominante durante operación normal.

Visualmente debe parecer una línea de diseño o ventilación secundaria, no una pieza médica evidente.

## 10. Ergonomía y uso previsto de banco

La forma debe considerar:

- habla breve sin desplazamiento grande;
- respiración nasal y oral;
- actividad baja/moderada;
- exposición a aire acondicionado de 16 a 22 °C y frío exterior de 6 °C;
- retiro rápido con una mano;
- no uso durante sueño, crisis respiratoria o ejercicio intenso.

Pruebas humanas siguen fuera de alcance. Cualquier referencia a “comodidad” en esta fase significa hipótesis de diseño, no validación en usuario.

## 11. Criterios de ingeniería heredados

El concepto versión 3 debe mantener los mismos criterios de banco del proyecto:

- ganancia de humedad ≥ 5 mg/L;
- aire inspirado ≥ 20 °C desde ambiente de 16 °C;
- aire inspirado ≥ 14 °C desde ambiente de 6 °C;
- caída de presión < 100 Pa a 30 L/min y < 200 Pa a 60 L/min;
- CO₂ inspirado < 1 %;
- volumen muerto < 50 mL;
- retención ≥ 80 % tras cuatro horas;
- sin gotas ni partículas sobre control;
- bypass repetible y trazable.

## 12. Riesgos de diseño industrial

| Riesgo | Control propuesto |
|---|---|
| Que lo discreto reduzca demasiado área HME | mantener cartucho 24/36 cm² como base |
| Que el textil cause fugas | separar estética textil de sello interno técnico |
| Que el cartucho parezca voluminoso | integrarlo como rib/grilla central |
| Que el bypass genere fuga permanente | validarlo como mecanismo normalmente cerrado |
| Que se confunda con dispositivo aprobado | etiquetado interno de investigación y documentación clara |
| Que el cartucho sea difícil de cambiar | retén sin herramientas y orientación táctil |
| Que acumule condensación libre | malla de contención, ruta de drenaje pasivo y prueba de gotas |

## 13. Próximo entregable recomendado

Crear un **paquete CAD industrial versión 3** con:

1. modelo externo simplificado del cuerpo textil;
2. módulo central de cartucho integrado;
3. cavidad compatible con cartucho HME experimental;
4. bypass lateral oculto;
5. estimación de volumen muerto;
6. vistas frontal/lateral/explotada;
7. checklist contra criterios de banco.

Ese CAD no debe reemplazar el marco de cartucho ya creado; debe envolverlo o adaptarlo como arquitectura de producto.

## 14. Decisión final

La versión 3 queda como **dirección industrial preferida** para continuar: cobertura naso-oral, estética urbana discreta, cartucho HME central integrado, bypass mecánico lateral oculto, cuerpo textil reutilizable y sello interno blando.

El estado sigue siendo preclínico y de banco. No hay eficacia demostrada, no hay seguridad en humanos y no hay autorización de uso.
