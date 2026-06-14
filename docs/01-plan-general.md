# Plan General — Market Intelligence Engine (MIE)

> Documento de planificación en lenguaje claro. Versión para revisión y aprobación.
> Aquí no hay código: primero se aprueba el plan, después se construye.

---

## 1. Qué es MIE, en una frase

MIE es la **caja de módulos de investigación de mercados** que usa la WEBAPP para
llenar tesis, monografías, proyectos y planes de negocio **con datos reales y
verificables**, en lugar de texto inventado.

La WEBAPP es el restaurante (donde el estudiante se sienta y pide).
MIE es la cocina (donde se prepara todo con ingredientes reales).
El estudiante nunca ve a MIE, pero la calidad de su documento depende de él.

## 2. La promesa de oro

> **"Cualquier número que te demos, te podemos decir de dónde salió,
> qué tan confiable es, y por qué."**

Esa es la pregunta más temida de un tribunal de tesis o de un inversionista:
*"¿y este número de dónde lo sacaste?"*. MIE existe para que esa pregunta
siempre tenga respuesta. Todo módulo que construyamos debe fortalecer esta
promesa; si no la fortalece, no es prioridad.

Reglas que se cumplen siempre:

1. **La IA redacta, las matemáticas calculan.** La inteligencia artificial
   nunca inventa un número; solo explica con palabras los números que ya
   calcularon los módulos con datos reales.
2. **Toda respuesta lleva su etiqueta**: fuente, año, método y nivel de
   confianza. Sin excepciones.
3. **Todo es reproducible**: si se repite la misma pregunta con los mismos
   datos, sale el mismo resultado.

## 3. Los dos modos de la WEBAPP (y por qué a MIE no le afectan)

| | Modo automático | Modo guiado |
|---|---|---|
| ¿Quién pregunta a los módulos? | El sistema solo, sin intervención del estudiante | El estudiante, paso a paso, llenando y avanzando |
| ¿Qué hace la WEBAPP? | Decide segmento, calcula, redacta y entrega el documento | Muestra opciones, el estudiante elige, ve resultados y aprende |
| ¿De dónde salen los números? | De los módulos de MIE | De los mismos módulos de MIE |

**Conclusión de diseño:** los módulos se construyen **una sola vez**. MIE
responde preguntas; la WEBAPP decide si las hace sola (automático) o si el
estudiante las va haciendo (guiado). Por eso ningún módulo de MIE tiene
pantallas: solo respuestas.

## 4. La historia que guía todo (ejemplo de punta a punta)

María, estudiante en Cochabamba, hace su tesis sobre comida premium para
mascotas:

1. **Población**: la WEBAPP pregunta a MIE *"¿cuánta gente de 20 a 45 años
   vive en Cochabamba?"* → MIE responde con el Censo 2024 del INE, citando
   fuente y año.
2. **Segmento**: se filtra por edad, sexo, educación y ocupación →
   MIE devuelve el tamaño del segmento con su nivel de confianza.
3. **Tamaño de mercado**: MIE calcula TAM / SAM / SOM en tres escenarios
   (conservador, esperado, optimista), mostrando cada supuesto usado.
4. **Encuesta**: MIE sugiere el cuestionario, calcula cuántas respuestas
   necesita María y, cuando ella las recolecta, las analiza.
5. **Competencia y señales**: MIE arma el cuadro de competidores y suma
   señales digitales (tendencias, presencia en mapas y redes).
6. **Simulación**: MIE corre miles de escenarios (Monte Carlo) y entrega
   demanda pesimista / esperada / optimista.
7. **Documento**: la WEBAPP arma el capítulo de la tesis donde **cada cifra
   tiene su fuente y su nivel de confianza**, más un **sello de calidad
   (0–100)** que evalúa la solidez metodológica del estudio.

En modo automático, los 7 pasos ocurren solos. En modo guiado, María avanza
paso a paso. Mismo motor, dos experiencias.

## 5. Los módulos (qué pregunta responde cada uno)

| Módulo | Pregunta que responde |
|---|---|
| **Núcleo de Evidencia** (Evidence Core + Graph) | "¿De dónde salió este dato y qué lo respalda?" — guarda todo hallazgo con fuente, método, confianza y limitaciones, y los encadena |
| **Censo y Demografía** (nuestro propio "censosbo") | "¿Cuánta gente con estas características vive en este lugar?" — ver documento `02-inventario-datos-bolivia.md` |
| **Tamaño de mercado** (TAM/SAM/SOM) | "¿Cuánto vale este mercado?" — en 3 escenarios, con supuestos visibles |
| **Encuestas** | "¿Qué pregunto, a cuántos, y qué dicen las respuestas?" — genera cuestionarios, calcula muestra y margen de error, analiza resultados |
| **Competencia** | "¿Quiénes ya venden esto y cómo?" — perfiles, comparativas, posicionamiento |
| **Señales digitales** | "¿Qué interés se ve en internet?" — tendencias, mapas, redes sociales (cada señal con su fiabilidad) |
| **Inferencia proxy** | "¿Y si no existe el dato directo?" — estima con datos indirectos, explicando el razonamiento y su confianza |
| **Validación de hipótesis** | "¿Mi idea se sostiene?" — problema → hipótesis → evidencia → veredicto (nula / débil / moderada / fuerte) |
| **Simulación** (Monte Carlo) | "¿Qué puede pasar?" — miles de escenarios de demanda, ventas, crecimiento |
| **Calidad de investigación** | "¿Este estudio resiste un tribunal?" — sello 0–100 con problemas detectados y recomendaciones |
| **Salida académica** | "¿Cómo queda en mi documento?" — población de estudio, muestra, metodología, resultados y conclusiones en formato académico |

## 6. El sello de calidad: nuestro diferenciador visible

La trazabilidad es invisible; el sello la hace visible. Como la etiqueta
nutricional de un alimento: *"este estudio tiene muestra suficiente, fuentes
confiables y metodología correcta — 87/100"*. El estudiante lo presenta en su
tesis; el emprendedor, a su inversionista. Nadie más en el mercado ofrece esto.

El sello se calcula con reglas concretas y verificables (no con opiniones de
IA), por ejemplo:

- ¿La muestra alcanza para el margen de error declarado?
- ¿El segmento se definió antes de encuestar (no después, para acomodar)?
- ¿Hay afirmaciones sin evidencia enlazada?
- ¿Las fuentes usadas tienen confianza suficiente para las conclusiones?

## 7. Orden de construcción

La regla: **un viaje completo de María antes que doce módulos a medias.**

| Fase | Qué se construye | Qué puede hacer la WEBAPP al terminarla |
|---|---|---|
| **0. Diseño** *(cerrado en V1 local)* | Este plan + inventario de datos + planos técnicos (arquitectura, modelo de datos, contratos de conexión) | Base de trabajo aprobable y trazable |
| **1. Cimientos** *(implementado)* | Núcleo de Evidencia + base de datos del censo propia (etapa 1 del inventario) | Preguntar población y segmentos reales de Bolivia |
| **2. El primer viaje** *(implementado)* | Demografía completa + TAM/SAM/SOM + Monte Carlo + salida académica básica | Generar el capítulo de mercado completo (modo automático) y el recorrido paso a paso (modo guiado) |
| **3. Encuestas** *(implementado)* | Generación de cuestionarios, cálculo de muestra, importación de respuestas (Google Forms/CSV) y análisis | Todo el ciclo de encuesta dentro de la tesis |
| **4. Competencia + sello** *(implementado)* | Perfiles de competidores, matrices comparativas, sello de calidad | Estudio completo con sello 0–100 |
| **5. Señales digitales** *(implementado base)* | Tendencias, mapas, redes (empezando por las fuentes con acceso oficial) | Evidencia digital sumada al estudio |
| **6. Expansión** | Validación de hipótesis avanzada, inferencia proxy, más países (Perú, Chile, Argentina) | Crecimiento regional |

Notas sobre decisiones de alcance:

- **Encuestas**: en la fase 3 se **importan** respuestas (Google Forms, CSV).
  Construir nuestra propia plataforma de distribución de encuestas es un
  producto entero aparte; queda para más adelante si el uso lo justifica.
- **Señales digitales**: se prioriza lo que tiene acceso estable y legal.
  Las fuentes frágiles o contra términos de servicio se evalúan caso por caso
  y siempre guardando método y fiabilidad de cada señal.

## 8. Decisiones ya tomadas

1. MIE es un servicio sin pantallas; la WEBAPP es el único consumidor inicial.
2. Los datos del censo serán **propios** (copia y proceso bajo nuestro
   control) — ver `02-inventario-datos-bolivia.md`.
3. La IA solo redacta sobre números ya calculados.
4. Toda respuesta sale con fuente, método y confianza.
5. Primer país: Bolivia. La receta queda lista para repetirse en otros países.

## 9. Pendientes posteriores al primer viaje completo

- [ ] Integración real con la WEBAPP.
- [ ] Persistencia en PostgreSQL para estudios, encuestas, evidencias y jobs.
- [ ] Cola real de jobs async (Redis/arq) para simulaciones y reportes.
- [ ] Exportación DOCX/PDF desde el borrador académico.
- [ ] Definición matemática final del cálculo de confianza compuesto.
- [ ] Revisión de producción: auth, despliegue, monitoreo y manejo de errores.
