# Diseño de mascarilla HME discreta para aire frío y seco

Fecha: 2026-06-20  
Estado: diseño aprobado para planificación de prototipo de banco  
Ámbito: investigación aplicada; no es un dispositivo autorizado para uso humano

## 1. Problema y objetivo

Personas con rinitis idiopática o hiperreactividad nasal pueden presentar rinorrea, congestión, irritación y sequedad ante aire frío o seco. El objetivo es investigar una mascarilla discreta que recupere parte del calor y la humedad del aire exhalado y los entregue al aire inspirado, reduciendo la carga de acondicionamiento sobre nariz, mucosas y garganta.

La hipótesis de producto es plausible, pero no está clínicamente demostrada para rinitis idiopática. La primera meta es probar rendimiento físico y seguridad respiratoria en banco, no eficacia médica.

## 2. Usuario y condiciones de diseño

- Adulto con diagnóstico médico compatible con rinitis idiopática inducida por frío o aire seco.
- Uso cotidiano en aire acondicionado de 16 a 22 °C y 20 a 30% de humedad relativa.
- Uso exterior con temperatura mínima de 6 °C.
- Actividad baja o moderada; no ejercicio máximo.
- Cobertura elegida: nariz y boca, para mantener función cuando aparece respiración oral y proteger también la garganta.
- Duración inicial de referencia: hasta cuatro horas por cartucho.
- Discreción: perfil bajo, apariencia textil y ausencia de electrónica visible.

## 3. Alcance y exclusiones

### Incluido

- Mascarilla pasiva de intercambio de calor y humedad (HME).
- Carcasa o cuerpo textil reutilizable.
- Cartucho HME central reemplazable.
- Bypass mecánico de emergencia.
- Prototipo instrumental y ensayos de banco.

### Excluido de la primera fase

- Inserto intranasal.
- Calentador eléctrico, batería o depósito de agua.
- Sales higroscópicas expuestas, nanopartículas, perfumes, aceites o fármacos.
- Uso durante sueño, crisis respiratoria o ejercicio intenso.
- Pruebas humanas antes de completar banco, revisión médica, ética y regulatoria.
- Afirmaciones terapéuticas o comerciales.

## 4. Evidencia y brecha de investigación

La exposición nasal a aire frío y seco aumenta síntomas, secreciones y mediadores en personas sensibles. Aire tibio y húmedo no produjo la misma reacción en un pequeño ensayo cruzado. Estudios de mascarillas HME en asma y ejercicio muestran que recuperar calor y humedad puede atenuar respuestas respiratorias, aunque esos resultados no prueban eficacia en rinitis idiopática.

Un diseño textil publicado en 2025 recuperó 82.1% del calor y 94.1% de la humedad a -20 °C, pero se estudió en adultos jóvenes sanos, no en pacientes con rinitis. La brecha concreta es determinar si una mascarilla HME discreta aporta humedad suficiente, con resistencia y reinhalación de CO₂ aceptables, bajo condiciones mucho menos extremas: 6 a 22 °C.

## 5. Alternativas consideradas

### Inserto intranasal vestibular

Máxima discreción, pero poco espacio de intercambio, alta sensibilidad a resistencia, contacto mucoso, expulsión y biocompatibilidad. Se descarta como primer prototipo.

### Dispositivo nasal externo

Buen equilibrio entre discreción y seguridad. Solo funciona con respiración nasal y protege peor la garganta cuando aparece respiración oral. Se conserva como futura miniaturización.

### Mascarilla naso-oral híbrida

Elegida. Cubre ambos flujos, ofrece más área de intercambio y permite separar cuerpo reutilizable de cartucho reemplazable. Es más visible que las otras opciones, por lo que el diseño debe ser textil, delgado y cercano al rostro.

## 6. Arquitectura aprobada

### Cuerpo textil reutilizable

Proporciona ajuste sobre puente nasal, mejillas y mentón. Debe minimizar fugas sin crear presión dolorosa. Su función es sostener y sellar; no contiene el medio HME.

### Cartucho HME reemplazable

Módulo frontal de perfil bajo. Contiene una matriz tridimensional hidrófila de celulosa y/o poliéster, encerrada entre mallas que evitan desprendimiento de fibras y emisión de gotas. La cara exterior incorpora una capa hidrófoba permeable al aire.

### Bypass mecánico

Dos pasos laterales normalmente cerrados abren por diferencia de presión si el cartucho se moja, se obstruye o aumenta demasiado el esfuerzo respiratorio. No dependen de software ni energía.

### Retención y contacto

Materiales finales candidatos: tejido técnico lavable, elastómero o silicona médica en zonas de sello y polipropileno o policarbonato para marco del cartucho. Estos candidatos requieren verificación posterior de biocompatibilidad y limpieza; no quedan autorizados para contacto humano por esta especificación.

## 7. Flujo respiratorio

Durante la exhalación, el aire cálido y húmedo atraviesa el cartucho. La matriz absorbe calor sensible y retiene agua por condensación. Durante la inhalación, aire frío o seco recorre la misma matriz en sentido inverso, recupera calor y evapora parte del agua retenida.

El flujo normal debe ser bidireccional a través del mismo cartucho. El bypass solo opera como mecanismo de fallo seguro. Una fuga reduce rendimiento, pero nunca debe convertir la mascarilla en una obstrucción.

## 8. Requisitos físicos provisionales

- Ganancia de humedad absoluta inspirada: al menos 5 mg/L frente al control sin dispositivo.
- Aire acondicionado a 16 °C: temperatura inspirada de al menos 20 °C.
- Aire exterior a 6 °C: temperatura inspirada de al menos 14 °C.
- Caída de presión: menos de 100 Pa a 30 L/min y menos de 200 Pa a 60 L/min.
- CO₂ inspirado medio: menos de 1% por volumen en el montaje de banco.
- Volumen interno añadido: menos de 50 mL.
- Sin gotas líquidas ni partículas visibles aguas abajo.
- Tras cuatro horas de ciclado: conservar al menos 80% de la ganancia térmica e hídrica inicial.

Estos valores son criterios de ingeniería para comparar prototipos. No sustituyen límites regulatorios ni validación clínica.

## 9. Protocolo de banco

### Montaje

- Simulador respiratorio con cabeza o interfaz naso-oral.
- Exhalación acondicionada a 34 °C y aproximadamente 100% de humedad relativa.
- Perfiles de reposo y actividad moderada.
- Sensores de temperatura, humedad, presión diferencial y CO₂.
- Medición de masa del cartucho antes y después para cuantificar condensación.

### Ambientes

1. Control: 22 °C y 50% HR.
2. Aire acondicionado moderado: 22 °C y 20 a 30% HR.
3. Aire acondicionado frío: 16 °C y 20 a 30% HR.
4. Exterior frío: 6 °C, registrando la humedad real de prueba.

### Comparadores

- Sin mascarilla.
- Mascarilla HME comercial de referencia.
- Prototipo híbrido con cada variante de cartucho.

### Mediciones

- Temperatura y humedad absoluta del aire inspirado y exhalado.
- Caída de presión a 15, 30 y 60 L/min.
- CO₂ reinhalado y volumen interno efectivo.
- Fugas alrededor del sello.
- Condensación, saturación, emisión de gotas y desprendimiento.
- Rendimiento durante cuatro horas.
- Apertura del bypass con cartucho mojado y con obstrucción parcial.

## 10. Criterios de descarte y fallos seguros

Una variante se descarta antes de cualquier consideración humana si:

- Supera límites provisionales de presión o CO₂.
- El bypass no abre de forma repetible ante obstrucción.
- Emite gotas, fibras o fragmentos.
- Pierde más de 20% del rendimiento en cuatro horas.
- Acumula líquido libre cerca de nariz o boca.
- No permite retirada inmediata con una mano.
- Presenta sellado tan deficiente que no supera al control sin dispositivo.

Ante fuga, saturación o fallo de cartucho, el sistema debe degradarse hacia respiración ambiental, no hacia bloqueo.

## 11. Variables experimentales del cartucho

El plan de prototipo comparará, sin aditivos farmacológicos:

- Matriz de celulosa corrugada.
- Tejido espaciador de poliéster hidrófilo.
- Matriz híbrida celulosa-poliéster.
- Dos o tres espesores y áreas efectivas por material.

La geometría ganadora será la que cumpla simultáneamente humedad, temperatura, resistencia, CO₂ y estabilidad; no la que maximice solo recuperación de humedad.

## 12. Riesgos principales

| Riesgo | Control de diseño |
|---|---|
| Resistencia excesiva | Matriz abierta, curva de presión y bypass mecánico |
| Reinhalación de CO₂ | Perfil bajo, volumen <50 mL y medición continua |
| Saturación o gotas | Capas de contención, drenaje pasivo y reemplazo del cartucho |
| Fibras inhalables | Mallas de retención y ensayo aguas abajo |
| Biocarga | Cartucho de un solo uso inicial; cuerpo lavable y secado completo |
| Irritación cutánea | Material de sello candidato a grado médico; evaluación posterior |
| Falsa seguridad | Etiquetado de investigación y ausencia de afirmaciones terapéuticas |
| Uso fuera de alcance | No sueño, crisis, ejercicio intenso ni uso humano sin autorización |

## 13. Ruta posterior al banco

Si una variante supera todos los criterios físicos, la siguiente fase requiere revisión conjunta con otorrinolaringología o alergología, ingeniería biomédica y especialista regulatorio. Después se define biocompatibilidad, limpieza, análisis de riesgos formal y protocolo clínico con aprobación ética.

Un eventual estudio humano debería ser cruzado y comparar dispositivo activo, control simulado y ausencia de dispositivo. Resultados incluirían síntomas nasales y faríngeos, secreción, flujo nasal, temperatura/humedad inspirada, tolerancia, CO₂ y eventos adversos.

## 14. Referencias principales

- Naclerio RM et al. Cold dry air-induced rhinitis: effect of inhalation and exhalation through the nose. <https://pubmed.ncbi.nlm.nih.gov/7592204/>
- Togias AG et al. Nasal challenge with cold, dry air results in release of inflammatory mediators. <https://pubmed.ncbi.nlm.nih.gov/2414318/>
- Braat JP et al. Intranasal cold dry air is superior to histamine challenge in determining nasal hyperreactivity. <https://pubmed.ncbi.nlm.nih.gov/9620901/>
- Jackson AR et al. Impact of a heat and moisture exchange mask on respiratory symptoms and airway response to exercise in asthma. <https://pubmed.ncbi.nlm.nih.gov/32775397/>
- Wu J et al. A heterogeneous-structure facial mask for thermal and humidity regulation in cold environments. <https://pubmed.ncbi.nlm.nih.gov/41271732/>
- Ostberg ON et al. Assessment of a cold air breathing aid. <https://pubmed.ncbi.nlm.nih.gov/15676677/>
- Assanasen P et al. Ipratropium bromide increases the ability of the nose to warm and humidify air. <https://pubmed.ncbi.nlm.nih.gov/10988126/>
- Tutt AS et al. A heat and moisture-exchanging mask impairs self-paced maximal running performance in a sub-zero environment. <https://pubmed.ncbi.nlm.nih.gov/33782715/>

## 15. Decisión de diseño

Se aprueba una mascarilla naso-oral híbrida, pasiva, discreta, con cuerpo textil reutilizable, cartucho HME central reemplazable y bypass mecánico. La primera implementación se limita a prototipos instrumentales y ensayos de banco bajo 6 a 22 °C; no incluye uso humano.
