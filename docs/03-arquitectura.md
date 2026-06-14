# Arquitectura de MIE

> Plano técnico. Acompaña al `01-plan-general.md` (la visión en lenguaje claro).

---

## 1. Posición en el ecosistema

MIE es un **servicio independiente** con repositorio propio. La WEBAPP lo
consume por API. Esa independencia es deliberada:

- Se desarrolla, versiona, prueba y despliega por separado de la WEBAPP.
- Puede servir a otros productos en el futuro sin tocar la WEBAPP.
- Se puede operar y demostrar **sin** la WEBAPP, gracias al Panel de
  Inspección (sección 5).

```
                 ┌──────────────────────┐
                 │        WEBAPP        │  (SaaS: tesis, monografías,
                 │  automático | guiado │   proyectos — otro repositorio)
                 └──────────┬───────────┘
                            │  HTTPS / API v1 (JSON)
                            ▼
┌─────────────────────────────────────────────────────────┐
│                    MIE (este repositorio)               │
│                                                         │
│  ┌────────────┐   ┌──────────────────────────────────┐  │
│  │  API REST  │──▶│  Motores                         │  │
│  │  (FastAPI) │   │  demografía · tam-sam-som ·      │  │
│  └────────────┘   │  encuestas · competencia ·       │  │
│  ┌────────────┐   │  señales · proxy · validación ·  │  │
│  │  Panel de  │──▶│  monte carlo · calidad · salida  │  │
│  │ Inspección │   │  académica                       │  │
│  └────────────┘   └───────┬──────────────┬───────────┘  │
│                           ▼              ▼              │
│                 ┌──────────────┐  ┌───────────────────┐ │
│                 │ PostgreSQL   │  │ Almacén censal    │ │
│                 │ (evidencia,  │  │ (Parquet + DuckDB │ │
│                 │  estudios,   │  │  + shapefiles/    │ │
│                 │  encuestas…) │  │  GeoJSON)         │ │
│                 └──────────────┘  └───────────────────┘ │
│                 ┌─────────────────────────────────────┐ │
│                 │ Worker async (simulaciones, reportes)│ │
│                 └─────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────┘
```

## 2. Principio rector: sin cajas negras

Toda respuesta de la API tiene tres partes, siempre:

```json
{
  "result":   { "...": "el dato o cálculo pedido" },
  "trace":    [ { "paso": 1, "accion": "...", "entrada": "...", "salida": "...", "fuente": "..." } ],
  "evidence": [ { "fuente": "Censo INE 2024", "metodo": "...", "confianza": 95, "limitaciones": "..." } ]
}
```

- `result`: lo que se pidió.
- `trace`: la **depuración paso a paso** — cómo se llegó al resultado
  (cada filtro aplicado, cada cifra intermedia).
- `evidence`: fuentes, método, confianza y limitaciones.

El mismo `trace` alimenta tres consumidores: el **modo guiado** de la WEBAPP
(el estudiante ve cada paso), el **modo automático** (queda registrado en el
documento final) y el **Panel de Inspección** (el dueño lo ve en vivo).

## 3. Stack tecnológico

| Capa | Tecnología | Razón |
|---|---|---|
| API | Python 3.12 + FastAPI | Contrato OpenAPI automático; ecosistema científico |
| Motores estadísticos | NumPy, SciPy, pandas | Estándar para muestreo, distribuciones, Monte Carlo |
| Base operacional | PostgreSQL 16 + SQLAlchemy + Alembic | Evidencia, estudios, encuestas; grafo de evidencia con tablas de aristas + CTEs recursivas (sin base de grafos dedicada en V1) |
| Almacén censal | Parquet (zstd) + DuckDB | Consultas analíticas sobre 11M+ registros sin cargarlos a Postgres |
| Geografía | GeoJSON derivado de shapefiles INE | La API sirve formas listas para pintar mapas |
| Jobs async | Redis + arq | Monte Carlo (≥10.000 simulaciones) y reportes no pueden ser síncronos |
| Panel de Inspección | Página servida por FastAPI + SVG propio | Visor ligero, sin framework de frontend pesado |

## 4. Modos automático y guiado: misma API

Los dos modos de la WEBAPP usan **los mismos endpoints**; cambia el orquestador:

**Modo guiado** — la WEBAPP llama paso a paso según avanza el estudiante:

```
Estudiante           WEBAPP                    MIE
    │ elige lugar       │                        │
    │──────────────────▶│ POST /v1/population    │
    │                   │───────────────────────▶│ consulta censo
    │   ve resultado    │◀───────────────────────│ result+trace+evidence
    │◀──────────────────│                        │
    │ ajusta segmento   │ POST /v1/segment       │
    │──────────────────▶│───────────────────────▶│ aplica filtros
    │   ve cada filtro  │◀───────────────────────│ trace con la depuración
    │        ...        │          ...           │
```

**Modo automático** — la WEBAPP (o una "receta" en MIE) encadena los mismos
endpoints sin intervención, y el documento final incluye todos los traces.

La orquestación de recetas vive en la WEBAPP en V1 (ella conoce la estructura
del documento académico). Si se repite mucho, MIE puede ofrecer después un
endpoint `POST /v1/study/run` que ejecute una receta completa.

## 5. Panel de Inspección (el visor — sin cajas negras)

Interfaz web mínima **incluida en MIE**, para el dueño y el equipo (no para
estudiantes). Permite ver y demostrar el motor sin necesidad de la WEBAPP:

- **Explorador geográfico**: mapa SVG del departamento seleccionado con
  municipios pintados por población, segmento o densidad poblacional, usando
  el mismo GeoJSON que consume la WEBAPP.
- **Probador de segmentos**: se escribe o selecciona un caso (ej.: *"centro
  de natación en Tiquipaya"* → municipio Tiquipaya, Cochabamba) y se ve la
  **depuración en embudo**: población total → filtro de edad → filtro de
  ocupación/educación → segmento final, con la cifra en cada paso.
- **Tarjetas de evidencia**: fuente, año, confianza y limitaciones de cada
  dato mostrado.
- **JSON para WEBAPP**: muestra el paquete `visual_market_snapshot` que la
  interfaz puede consumir directamente para pintar tarjetas, rankings y mapas.
- **TAM/SAM/SOM visible**: calcula tres escenarios comerciales con ticket,
  frecuencia, porcentaje alcanzable y captura esperada editables desde el panel.
- **Tamaño de muestra**: calcula respuestas completas e invitaciones sugeridas
  con confianza, margen de error y tasa esperada de respuesta editables.
- **Cuestionario base**: muestra bloques y preguntas sugeridas para que la
  WEBAPP las edite o exporte a un constructor de formularios.
- **Respuestas de encuesta**: MIE importa CSV/filas anonimizadas, quita
  columnas personales comunes y analiza distribuciones sin publicar texto
  sensible de respuestas abiertas.
- **Competencia**: compara perfiles enviados por la WEBAPP con una matriz de
  precio, acceso, confianza, canales y diferenciación.
- **Señales digitales**: agrega tendencias, mapas, búsquedas o redes que la
  WEBAPP capture por fuentes permitidas; cada señal conserva método y
  fiabilidad.
- **Simulación Monte Carlo**: corre ≥10.000 escenarios con supuestos bajos,
  esperados y altos, y devuelve p5/p50/p95 mediante flujo de job.
- **Sello de calidad**: convierte trazabilidad, evidencia y checks
  metodológicos en un puntaje 0–100 con problemas y recomendaciones.
- **Salida académica**: arma un borrador editable con población, metodología,
  resultados, limitaciones, conclusiones y fuentes trazables.
- **Inspector de llamadas**: las últimas consultas que hizo la WEBAPP, con
  su trace completo.

Decisión: el Panel **lee la misma API pública** (no rutas privilegiadas).
Así, todo lo que el Panel puede mostrar, la WEBAPP también puede pintarlo
para el estudiante con su propio diseño. MIE entrega datos + formas
(GeoJSON) + traces; cada interfaz decide cómo lucirlos.

## 6. Autenticación y tenancy

- **V1**: API key servicio-a-servicio (la WEBAPP es el único consumidor).
  El Panel de Inspección se protege con login simple de administrador.
- MIE no gestiona estudiantes: cada estudio lleva un `external_owner_ref`
  (el ID que la WEBAPP use). MIE es "headless" respecto a usuarios finales.
- Datos de encuestados: se almacenan **anonimizados** (sin nombres ni
  contactos); la ética de investigación es parte del producto.

## 7. Trabajo asíncrono

`POST /v1/simulation` y `POST /v1/report` devuelven un `job_id`;
el estado se consulta en `GET /v1/jobs/{id}` (o webhook a la WEBAPP).
Todo lo demás responde síncrono (<2s objetivo; las consultas censales con
DuckDB sobre Parquet están dentro de ese presupuesto).

## 8. Escalabilidad y riesgos (resumen)

- **Escala**: API sin estado (replicable), jobs en cola, datos censales
  inmutables y cacheables agresivamente. Bolivia completa cabe en disco
  local; otros países se agregan como datasets independientes.
- **Riesgo datos INE**: el sitio bloquea acceso automatizado → etapa 1 usa
  los Parquet de censosbo (MIT, con atribución); etapa 2 descarga manual de
  originales y pipeline propio (ver `02-inventario-datos-bolivia.md`).
- **Riesgo señales digitales**: APIs de redes sociales hostiles o de pago →
  pospuestas a fases tardías; política: solo fuentes con acceso estable, y
  toda señal guarda método y fiabilidad.
- **Riesgo IA**: la generación de texto (encuestas, conclusiones) opera
  solo sobre números ya calculados; el texto generado se valida contra los
  datos antes de entregarse (regla "la IA redacta, las matemáticas calculan").
- **Pendiente matemático**: fórmula de propagación de confianza
  multi-fuente — se especifica y aprueba antes de implementar el grafo.
