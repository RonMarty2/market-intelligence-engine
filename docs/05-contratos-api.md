# Contratos de API de MIE

> Plano técnico: cómo la WEBAPP (y el Panel de Inspección) le hablan a MIE.
> Incluye el ejemplo completo "centro de natación en Tiquipaya".

---

## 1. Convenciones generales

- Base: `https://<host>/v1/` — versionado en la ruta.
- Autenticación: header `Authorization: Bearer <api-key>` (clave de la WEBAPP).
- Toda respuesta exitosa tiene la misma envoltura:

```json
{
  "result":   { },
  "trace":    [ ],
  "evidence": [ ],
  "meta": {
    "request_id": "uuid",
    "dataset_version": "bo/cpv2024/v1",
    "computed_at": "2026-06-11T22:10:00Z"
  }
}
```

- Errores: `{ "error": { "code", "message", "details" } }` con HTTP 4xx/5xx.
- Operaciones lentas (simulación, reporte) devuelven `202 { "job_id" }`;
  se consultan en `GET /v1/jobs/{id}`.
- Las consultas geográficas aceptan `geo.code` cuando se conoce el código
  oficial de MIE (`BO-03`, `BO-03-09-03`). También se aceptan nombres como
  `department` y `municipality`, pero el código es preferible para interfaces
  visuales porque evita ambigüedades.

## 2. Endpoints

| Endpoint | Qué hace | Modo |
|---|---|---|
| `GET  /v1/geo` | Árbol geográfico (país→departamento→provincia→municipio) | síncrono |
| `GET  /v1/geo/{code}/shape` | GeoJSON de la unidad, listo para pintar mapas | síncrono |
| `POST /v1/population` | Población de una unidad geográfica, por censo | síncrono |
| `POST /v1/segment` | Aplica filtros demográficos y devuelve el embudo de depuración | síncrono |
| `POST /v1/visuals/population-map` | Capa por municipio para mapas de población o segmento | síncrono |
| `POST /v1/visuals/population-density-map` | Capa de densidad poblacional por municipio | síncrono |
| `POST /v1/visuals/market-snapshot` | Paquete visual completo para la WEBAPP | síncrono |
| `POST /v1/tam-sam-som` | Tamaño de mercado en 3 escenarios con supuestos | síncrono |
| `POST /v1/survey/sample-size` | Tamaño de muestra sobre el segmento censal | síncrono |
| `POST /v1/survey/generate` | Cuestionario sugerido + tamaño de muestra | síncrono |
| `POST /v1/survey/import` | Importa respuestas (CSV/Google Forms) anonimizando | síncrono |
| `POST /v1/survey/analyze` | Distribuciones, correlaciones, segmentos | síncrono |
| `POST /v1/competition` | Registra/analiza competidores, matriz comparativa | síncrono |
| `POST /v1/signals` | Registra señales digitales con método y fiabilidad | síncrono |
| `POST /v1/proxy-analysis` | Estimación indirecta con explicación y confianza | síncrono |
| `POST /v1/validation` | Evalúa una hipótesis contra su evidencia | síncrono |
| `POST /v1/simulation` | Monte Carlo ≥10.000 corridas | **job** |
| `POST /v1/report` | Salida académica (población, muestra, metodología…) | **job** |
| `GET  /v1/jobs/{id}` | Estado y resultado de un job | síncrono |
| `GET  /v1/studies/{id}/evidence` | Todo el grafo de evidencia del estudio | síncrono |

### 2.1. Insumo visual base

`POST /v1/visuals/population-map` entrega una capa de datos lista para que la
WEBAPP pinte mapas coropléticos, rankings o barras por municipio. Cada fila
incluye la llave geográfica (`code`), el valor (`value`), el porcentaje dentro
del territorio consultado (`share`), una intensidad normalizada (`intensity`)
y un `shape_url` para pedir el polígono GeoJSON cuando exista.

La cobertura cartográfica actual viene de censosbo: 9 departamentos y 339 de
343 municipios del catálogo CPV-2024. Si una unidad no tiene geometría, el
endpoint de shape responde 404 con la limitación explícita.

`POST /v1/visuals/population-density-map` usa la misma base, pero cambia la
métrica visual a habitantes por km2. Para cada municipio devuelve población,
área aproximada del polígono y densidad. El Panel de Inspección alterna entre
segmento filtrado, población total y densidad poblacional. También lista las
unidades que existen en el censo pero todavía no tienen geometría disponible.

Ejemplo de respuesta resumida:

```json
{
  "result": {
    "visual_type": "choropleth",
    "geo_level": "municipality",
    "metric": "segment_size",
    "total": 1388559,
    "items": [
      {
        "code": "BO-03-09-03",
        "municipality": "Tiquipaya",
        "value": 43239,
        "share": 0.031139,
        "intensity": 0.094648,
        "shape_url": "/v1/geo/BO-03-09-03/shape"
      }
    ],
    "encoding": {
      "join_key": "code",
      "value_field": "value",
      "intensity_field": "intensity",
      "shape_url_field": "shape_url",
      "geometry_status": "partial_geojson"
    }
  }
}
```

### 2.2. Paquete visual para WEBAPP

`POST /v1/visuals/market-snapshot` junta en una sola respuesta los insumos que
la WEBAPP necesita para pintar una primera pantalla de estudio: resumen del
municipio, embudo del segmento, rankings departamentales, tres mapas
coropléticos (población, segmento y densidad), geometrías faltantes y pistas de
exportación. No redacta el capítulo académico; solo entrega datos trazables y
listos para interfaz.

Petición mínima:

```json
{
  "geo": { "code": "BO-03-09-03" },
  "filters": [
    { "variable": "edad", "between": [5, 45] }
  ],
  "top_n": 7
}
```

Respuesta resumida:

```json
{
  "result": {
    "package_type": "visual_market_snapshot",
    "geo": { "code": "BO-03-09-03", "municipality": "Tiquipaya" },
    "headline": {
      "base_population": 61840,
      "segment_size": 43239,
      "segment_share": 0.699207,
      "density_per_km2": 194.71
    },
    "rankings": {
      "population_top": [ ],
      "segment_top": [ ],
      "density_top": [ ]
    },
    "visuals": {
      "population_map": { },
      "segment_map": { },
      "density_map": { }
    },
    "geometry": {
      "coverage_status": "partial",
      "missing_items": [ ]
    }
  }
}
```

### 2.3. Shape GeoJSON

`GET /v1/geo/{code}/shape` devuelve una unidad geográfica como Feature GeoJSON,
envuelta igual que las demás respuestas. Códigos actuales:

- Departamento: `BO-03`
- Municipio: `BO-03-09-03`

Ejemplo resumido:

```json
{
  "result": {
    "code": "BO-03-09-03",
    "geometry_status": "available",
    "shape": {
      "type": "Feature",
      "properties": {
        "code": "BO-03-09-03",
        "department": "Cochabamba",
        "province": "Quillacollo",
        "municipality": "Tiquipaya"
      },
      "geometry": { "type": "MultiPolygon", "coordinates": [] }
    }
  }
}
```

### 2.4. TAM/SAM/SOM básico

`POST /v1/tam-sam-som` convierte un segmento censal en tamaño de mercado anual.
La población sale de microdatos del censo; el precio, la frecuencia, el
porcentaje alcanzable y la captura esperada son supuestos comerciales
ingresados por la WEBAPP o el usuario.

Fórmulas:

- `gasto_anual_cliente = average_ticket * purchase_frequency_per_year`
- `TAM = segment_size * gasto_anual_cliente`
- `SAM = TAM * serviceable_share`
- `SOM = SAM * capture_rate`

Petición:

```json
{
  "geo": { "code": "BO-03-09-03" },
  "filters": [
    { "variable": "edad", "between": [5, 45] }
  ],
  "currency": "BOB",
  "assumptions": {
    "average_ticket": 80,
    "purchase_frequency_per_year": 12,
    "serviceable_share": 0.65
  },
  "scenarios": [
    { "name": "conservador", "capture_rate": 0.02 },
    { "name": "esperado", "capture_rate": 0.05 },
    { "name": "optimista", "capture_rate": 0.1 }
  ]
}
```

Respuesta resumida:

```json
{
  "result": {
    "market_type": "tam_sam_som",
    "currency": "BOB",
    "segment_size": 43239,
    "scenarios": [
      {
        "name": "esperado",
        "assumptions": {
          "annual_spend_per_customer": 960,
          "serviceable_share": 0.65,
          "capture_rate": 0.05
        },
        "tam": { "annual_value": 41509440 },
        "sam": { "annual_value": 26981136 },
        "som": { "annual_value": 1349056.8 }
      }
    ]
  }
}
```

Limitación: TAM/SAM/SOM no mide demanda observada. Es una estimación comercial
trazable que combina población censal con supuestos explícitos.

### 2.5. Tamaño de muestra para encuesta

`POST /v1/survey/sample-size` calcula cuántas respuestas completas necesita una
encuesta sobre el segmento filtrado. También estima cuántas invitaciones habría
que enviar si se informa una tasa esperada de respuesta.

Fórmulas:

- `n0 = z^2 * p * (1-p) / e^2`
- `n = N * n0 / (n0 + N - 1)`
- `invitaciones = ceil(respuestas_completas / tasa_respuesta)`

Petición:

```json
{
  "geo": { "code": "BO-03-09-03" },
  "filters": [
    { "variable": "edad", "between": [5, 45] }
  ],
  "confidence_level": 0.95,
  "margin_error": 0.05,
  "expected_proportion": 0.5,
  "expected_response_rate": 0.7
}
```

Respuesta resumida:

```json
{
  "result": {
    "survey_type": "sample_size",
    "target_population": 43239,
    "parameters": {
      "confidence_level": 0.95,
      "z_score": 1.96,
      "margin_error": 0.05
    },
    "sample": {
      "completed_responses_required": 381,
      "invitations_required": 545
    }
  }
}
```

Limitación: el cálculo indica tamaño mínimo de muestra; la calidad real depende
de cómo se reclute a las personas y de si el levantamiento evita sesgos.

### 2.6. Cuestionario base editable

`POST /v1/survey/generate` genera un borrador metodológico de encuesta para que
la WEBAPP lo muestre, edite y eventualmente exporte a su propio constructor de
formularios, Google Forms o CSV. MIE no publica ni recolecta la encuesta en esta
etapa: solo entrega estructura, preguntas, muestra requerida y trazabilidad.

Petición:

```json
{
  "geo": { "code": "BO-03-09-03" },
  "filters": [
    { "variable": "edad", "between": [5, 45] }
  ],
  "objective": "validar un centro de natacion familiar",
  "business_idea": "centro de natacion en Tiquipaya",
  "confidence_level": 0.95,
  "margin_error": 0.05,
  "expected_response_rate": 0.7
}
```

Respuesta resumida:

```json
{
  "result": {
    "survey_type": "questionnaire_draft",
    "objective": "validar un centro de natacion familiar",
    "target_segment": {
      "target_population": 43239
    },
    "sample": {
      "completed_responses_required": 381,
      "invitations_required": 545
    },
    "blocks": [
      {
        "id": "demand",
        "title": "Necesidad e interes",
        "questions": [
          {
            "id": "interest_level",
            "type": "scale_1_5",
            "maps_to": "purchase_interest"
          }
        ]
      }
    ],
    "export_hints": {
      "editable": true,
      "can_export_to": ["WEBAPP form builder", "Google Forms", "CSV template"]
    }
  }
}
```

Limitación: el cuestionario es una base inicial. La WEBAPP o el investigador
deben revisar lenguaje, orden, sesgos y pertinencia antes de publicar.

### 2.7. Importación de respuestas anonimizadas

`POST /v1/survey/import` recibe respuestas recolectadas fuera de MIE
(por ejemplo Google Forms exportado a CSV, o filas ya parseadas por la WEBAPP).
MIE no distribuye la encuesta: toma las respuestas, elimina columnas personales
comunes y devuelve un paquete limpio para analizar.

Petición con CSV:

```json
{
  "survey_id": "natacion-tiquipaya",
  "source": "google_forms_csv",
  "csv_text": "Nombre,Correo,interest_level\nAna,ana@example.com,5",
  "questions": [
    {
      "id": "interest_level",
      "type": "scale_1_5",
      "maps_to": "purchase_interest"
    }
  ]
}
```

Respuesta resumida:

```json
{
  "result": {
    "survey_type": "response_import",
    "survey_id": "natacion-tiquipaya",
    "rows_received": 1,
    "rows_imported": 1,
    "import_hash": "sha256...",
    "idempotency_key": "survey:natacion-tiquipaya:sha256...",
    "quality": {
      "pii_columns_removed": ["Correo", "Nombre"],
      "mapped_columns": {
        "interest_level": "interest_level"
      }
    },
    "responses": [
      {
        "row_id": "r0001",
        "fingerprint": "hash corto",
        "answers": {
          "interest_level": "5"
        }
      }
    ]
  }
}
```

Regla: si el CSV trae nombre, correo, teléfono, documento o dirección, MIE los
descarta. Las respuestas abiertas siguen siendo responsabilidad de la WEBAPP y
del investigador: no deben pedir datos personales dentro del texto libre.

### 2.8. Análisis de respuestas

`POST /v1/survey/analyze` recibe el resultado de `/v1/survey/import` o una lista
de respuestas anonimizadas. Devuelve conteos, porcentajes, resúmenes numéricos,
términos frecuentes en abiertas y correlaciones simples cuando hay suficientes
datos numéricos.

Petición:

```json
{
  "response_set": {
    "result": {
      "survey_type": "response_import",
      "survey_id": "natacion-tiquipaya",
      "responses": [
        {
          "answers": {
            "interest_level": "5",
            "preferred_channel": "WhatsApp; Redes sociales"
          }
        }
      ],
      "question_definitions": [
        {
          "id": "interest_level",
          "type": "scale_1_5",
          "maps_to": "purchase_interest"
        },
        {
          "id": "preferred_channel",
          "type": "multi_choice",
          "maps_to": "channel_preference"
        }
      ]
    }
  }
}
```

Respuesta resumida:

```json
{
  "result": {
    "survey_type": "response_analysis",
    "response_count": 1,
    "completeness": {
      "answer_rate": 1
    },
    "questions": [
      {
        "id": "interest_level",
        "type": "scale_1_5",
        "summary": {
          "average": 5,
          "median": 5
        }
      }
    ],
    "key_findings": [
      "Interes promedio declarado: 5 / 5."
    ]
  }
}
```

Limitación: el análisis describe a quienes respondieron. Si la recolección fue
sesgada, MIE lo informa como limitación; no convierte una mala muestra en una
muestra representativa.

### 2.9. Matriz competitiva

`POST /v1/competition` recibe competidores que la WEBAPP o el usuario ya
identificaron. MIE no hace scraping automático en esta etapa: ordena la
información recibida, calcula una matriz y marca oportunidades/riesgos.

Petición resumida:

```json
{
  "category": "centro de natacion familiar",
  "geo": { "code": "BO-03-09-03" },
  "target_channels": ["WhatsApp", "Redes sociales", "Google"],
  "own_offer": {
    "name": "Aqua Familia",
    "price_min": 120,
    "price_max": 180,
    "channels": ["WhatsApp", "Redes sociales"],
    "strengths": ["enfoque familiar"],
    "weaknesses": ["marca nueva"],
    "source": "supuesto editable"
  },
  "competitors": [
    {
      "name": "Piscina A",
      "location": "Quillacollo",
      "price_min": 100,
      "price_max": 150,
      "channels": ["Facebook", "WhatsApp"],
      "strengths": ["precio bajo"],
      "weaknesses": ["distancia"],
      "rating": 4.2,
      "review_count": 50,
      "source": "ficha manual"
    }
  ]
}
```

Respuesta resumida:

```json
{
  "result": {
    "market_type": "competition_matrix",
    "competitor_count": 1,
    "matrix": [
      {
        "rank": 1,
        "name": "Aqua Familia",
        "criteria": {
          "price": 70,
          "access": 80,
          "trust": 55,
          "channel_fit": 78,
          "differentiation": 81
        },
        "weighted_score": 73,
        "evidence_level": "verifiable"
      }
    ],
    "opportunities": [
      "Diferenciar la propuesta atacando la debilidad repetida..."
    ],
    "risks": [
      "Hay competidores sin fuente verificable..."
    ]
  }
}
```

Limitación: la matriz depende de los competidores enviados. Si la WEBAPP carga
competidores incompletos o inventados, MIE lo marca como riesgo, pero no puede
volver confiable una base de comparación débil.

### 2.10. Señales digitales

`POST /v1/signals` recibe señales ya capturadas por la WEBAPP desde fuentes
permitidas: tendencias, mapas, búsquedas, redes o noticias. MIE no hace scraping
en esta etapa. Su trabajo es normalizar métricas distintas, ponderarlas por
fiabilidad y devolver una lectura agregada.

Petición resumida:

```json
{
  "topic": "centro de natacion familiar",
  "geo": { "code": "BO-03-09-03" },
  "signals": [
    {
      "source_name": "Google Trends",
      "source_type": "trends",
      "metric": "search_interest_index",
      "value": 72,
      "baseline": 50,
      "method": "consulta manual exportada",
      "reliability": 80,
      "url": "https://trends.google.com/",
      "geo_label": "Cochabamba"
    },
    {
      "source_name": "Google Maps",
      "source_type": "maps",
      "metric": "nearby_competitor_count",
      "value": 6,
      "baseline": 3,
      "method": "conteo manual de resultados visibles",
      "reliability": 70,
      "url": "https://maps.google.com/"
    }
  ]
}
```

Respuesta resumida:

```json
{
  "result": {
    "signal_type": "digital_signals",
    "topic": "centro de natacion familiar",
    "signal_count": 2,
    "reliable_signal_count": 2,
    "digital_interest_score": 78,
    "digital_interest_label": "alta",
    "signals": [
      {
        "rank": 1,
        "source_name": "Google Trends",
        "metric": "search_interest_index",
        "signal_score": 76,
        "reliability": 80,
        "weighted_score": 61
      }
    ],
    "opportunities": [
      "Cruzar interes de busqueda con encuesta antes de asumir demanda real."
    ],
    "risks": []
  }
}
```

Regla: una señal digital es indicio, no prueba final de demanda. Debe cruzarse
con censo, encuesta, competencia y supuestos comerciales.

### 2.11. Simulación Monte Carlo

`POST /v1/simulation` crea un job de simulación. En esta versión inicial MIE lo
ejecuta inmediatamente y guarda el resultado en memoria; la WEBAPP igualmente
practica el flujo correcto: crear job → consultar `GET /v1/jobs/{id}`.

Petición resumida:

```json
{
  "study_id": "natacion-tiquipaya",
  "kind": "market",
  "currency": "BOB",
  "n_runs": 10000,
  "seed": 123,
  "target_population": {
    "low": 35000,
    "expected": 43239,
    "high": 50000
  },
  "annual_spend_per_customer": {
    "low": 600,
    "expected": 960,
    "high": 1440
  },
  "serviceable_share": {
    "low": 0.45,
    "expected": 0.65,
    "high": 0.8
  },
  "capture_rate": {
    "low": 0.02,
    "expected": 0.05,
    "high": 0.1
  }
}
```

Respuesta de creación:

```json
{
  "result": {
    "job_id": "sim-...",
    "status": "completed",
    "kind": "market",
    "n_runs": 10000,
    "status_url": "/v1/jobs/sim-..."
  }
}
```

Consulta del resultado:

```json
GET /v1/jobs/sim-...
{
  "result": {
    "job_id": "sim-...",
    "status": "completed",
    "result": {
      "simulation_type": "monte_carlo_market",
      "results": {
        "captured_customers": {
          "p5": 720,
          "p50": 1500,
          "p95": 3100
        },
        "annual_revenue": {
          "p5": 690000,
          "p50": 1440000,
          "p95": 4464000
        }
      },
      "scenarios": {
        "pesimista": { "annual_revenue": 690000 },
        "esperado": { "annual_revenue": 1440000 },
        "optimista": { "annual_revenue": 4464000 }
      }
    }
  }
}
```

Regla: Monte Carlo no reemplaza el criterio. Sirve para mostrar qué pasa si
precio, población alcanzable y captura real se mueven dentro de rangos
razonables.

### 2.12. Sello de calidad metodológica

`POST /v1/validation` evalúa una hipótesis contra evidencias y checks
metodológicos. Devuelve un sello 0–100: visible para la WEBAPP y útil para
saber si el estudio ya puede sostener conclusiones fuertes.

Petición resumida:

```json
{
  "hypothesis": "Existe demanda viable para un centro de natacion familiar en Tiquipaya",
  "evidence": [
    {
      "title": "Segmento censal",
      "source_type": "census",
      "confidence_score": 95,
      "supports": true,
      "weight": 1.2
    },
    {
      "title": "Encuesta analizada",
      "source_type": "survey",
      "confidence_score": 75,
      "supports": true
    }
  ],
  "methodology_checks": {
    "has_census_segment": true,
    "has_market_sizing": true,
    "has_survey_sample": true,
    "has_survey_analysis": true,
    "has_competition_matrix": true,
    "has_traceability": true,
    "no_personal_data": true
  }
}
```

Respuesta resumida:

```json
{
  "result": {
    "validation_type": "quality_seal",
    "score": 86,
    "score_label": "fuerte",
    "passes_minimum": true,
    "verdict": "hipotesis fuerte",
    "components": {
      "evidence_confidence": 82,
      "methodology_completeness": 100,
      "support_balance": 100
    },
    "issues": [],
    "recommendations": [
      "El estudio puede sostener conclusiones fuertes si el texto final conserva las limitaciones."
    ]
  }
}
```

Regla: el sello no mide si el negocio será exitoso. Mide si la investigación
tiene evidencia suficiente, metodología completa y trazabilidad defendible.

### 2.13. Reporte académico básico

`POST /v1/report` crea un job de salida académica. En esta versión devuelve un
borrador editable en secciones y Markdown; la WEBAPP decide si lo muestra en su
editor, lo exporta a DOCX o lo convierte a PDF.

Petición resumida:

```json
{
  "study_id": "natacion-tiquipaya",
  "title": "Centro de natacion familiar en Tiquipaya",
  "hypothesis": "Existe demanda viable para un centro de natacion familiar en Tiquipaya",
  "format": "markdown",
  "package": {
    "visual_snapshot": { "...": "respuesta de /v1/visuals/market-snapshot" },
    "tam_sam_som": { "...": "respuesta de /v1/tam-sam-som" },
    "survey_response_analysis": { "...": "respuesta de /v1/survey/analyze" },
    "competition_matrix": { "...": "respuesta de /v1/competition" },
    "digital_signals": { "...": "respuesta de /v1/signals" },
    "simulation": { "...": "job de /v1/simulation" },
    "quality_seal": { "...": "respuesta de /v1/validation" }
  }
}
```

Respuesta de creación:

```json
{
  "result": {
    "job_id": "rep-...",
    "status": "completed",
    "format": "markdown",
    "section_count": 11,
    "status_url": "/v1/jobs/rep-..."
  }
}
```

Consulta del resultado:

```json
GET /v1/jobs/rep-...
{
  "result": {
    "job_id": "rep-...",
    "status": "completed",
    "result": {
      "report_type": "academic_market_chapter",
      "sections": [
        {
          "id": "population",
          "title": "Poblacion de estudio",
          "body": "..."
        }
      ],
      "markdown": "# Centro de natacion familiar...",
      "references": [
        {
          "fuente": "Censo CPV-2024",
          "metodo": "Conteo censal",
          "confianza": 95
        }
      ]
    }
  }
}
```

Regla: es un borrador académico, no una tesis terminada. Debe revisarse estilo,
normas de cita, redacción institucional y coherencia final antes de presentar.

## 3. Ejemplo completo: centro de natación en Tiquipaya

El caso que ilustra todo el diseño. La WEBAPP (en automático o guiado) o el
Panel de Inspección hacen la misma llamada:

**Petición**

```json
POST /v1/segment
{
  "study_id": "est-123",
  "geo": { "code": "BO-03-09-03" },
  "census": "cpv2024",
  "filters": [
    { "variable": "edad", "between": [5, 45] },
    { "variable": "area", "equals": "urbana" }
  ]
}
```

**Respuesta** (cifras ilustrativas — las reales saldrán del Parquet)

```json
{
  "result": {
    "segment_size": 38420,
    "geo": {
      "municipality": "Tiquipaya",
      "province": "Quillacollo",
      "department": "Cochabamba",
      "shape_url": "/v1/geo/BO-03-09-03/shape"
    }
  },
  "trace": [
    { "paso": 1, "accion": "Ubicar unidad geográfica",
      "salida": "Tiquipaya, provincia Quillacollo, Cochabamba (código INE)" },
    { "paso": 2, "accion": "Población total del municipio (CPV-2024)",
      "salida": 57340 },
    { "paso": 3, "accion": "Filtro edad entre 5 y 45",
      "entrada": 57340, "salida": 41980 },
    { "paso": 4, "accion": "Filtro área urbana",
      "entrada": 41980, "salida": 38420 }
  ],
  "evidence": [
    { "fuente": "Censo de Población y Vivienda 2024, INE Bolivia",
      "metodo": "Conteo directo sobre microdatos censales",
      "confianza": 95,
      "limitaciones": "El censo no registra interés en natación; este es el universo demográfico, no la demanda." }
  ],
  "meta": { "dataset_version": "bo/cpv2024/v1" }
}
```

Ese `trace` es el **embudo de depuración**: el modo guiado lo muestra paso a
paso al estudiante, el modo automático lo deja registrado en el documento, y
el Panel de Inspección lo pinta como embudo visual sobre el mapa de Tiquipaya.

De aquí el flujo sigue con los mismos patrones:
`/v1/survey/generate` (¿cuántas encuestas necesita en Tiquipaya?) →
`/v1/tam-sam-som` (¿cuánto vale el mercado?) → `/v1/simulation` (escenarios)
→ `/v1/report` (capítulo académico con todas las fuentes).

## 4. Reglas del contrato

1. **Ningún endpoint devuelve cifras sin `trace` y `evidence`.** Si un motor
   no puede explicar su resultado, el resultado no sale.
2. **Compatibilidad**: cambios incompatibles → nueva versión de ruta (`/v2`),
   nunca cambios silenciosos.
3. **Idempotencia en importaciones**: `survey/import` usa hash del archivo
   para no duplicar respuestas.
4. El contrato completo se publicará como **OpenAPI** generado por FastAPI;
   este documento fija las decisiones de diseño.

## 5. Motor censal genérico

Esta sección agrega la capa tipo “Q-CensosBo para SaaS”, con código propio y
salida JSON para WEBAPP.

### 5.1. Catálogo censal

`GET /v1/census/catalog`

Devuelve años, tablas, niveles geográficos y estado de disponibilidad. La
arquitectura contempla 1976, 1992, 2001, 2012 y 2024; la consulta operativa
inicial está activa para `2024/personas`.

### 5.2. Diccionario de variables

`GET /v1/census/variables?year=2024&table=personas&search=educa`

Respuesta resumida:

```json
{
  "result": {
    "year": 2024,
    "table": "personas",
    "variables": [
      {
        "name": "p41a_nivel",
        "aliases": ["nivel_educativo", "educacion"],
        "label": "Nivel educativo",
        "type": "categorica"
      }
    ]
  }
}
```

`GET /v1/census/variables/{variable}/categories` devuelve códigos y etiquetas
cuando la variable ya tiene categorías incorporadas.

### 5.3. Agregación censal

`POST /v1/census/aggregate`

Petición:

```json
{
  "year": 2024,
  "table": "personas",
  "geo_level": "municipal",
  "geo": { "department": "Cochabamba" },
  "variable": "edad",
  "aggregation": "media",
  "include_map": true,
  "classification": "intervalos_iguales"
}
```

Respuesta resumida:

```json
{
  "result": {
    "census_engine": "mie_census_engine",
    "year": 2024,
    "table": "personas",
    "geo_level": "municipal",
    "aggregation": "media",
    "rows": [
      {
        "rank": 1,
        "code": "BO-03-09-03",
        "label": "Tiquipaya, Cochabamba",
        "value": 29.4,
        "records": 61840
      }
    ],
    "map": {
      "visual_type": "choropleth",
      "encoding": {
        "join_key": "code",
        "value_field": "value",
        "shape_url_field": "shape_url"
      }
    }
  },
  "trace": [],
  "evidence": []
}
```

Agregaciones permitidas: `conteo`, `media`, `mediana`, `suma`,
`desviacion_estandar`, `moda` y `porcentaje_categoria`.

### 5.4. Resumen académico censal

`POST /v1/census/academic-summary`

Puede recibir un resultado ya calculado o un bloque `aggregate`. Devuelve
párrafo académico, tabla Markdown, interpretación metodológica, cita sugerida,
limitaciones y bloque listo para WEBAPP.

### 5.5. Mapa censal para frontend

`POST /v1/visuals/census-map`

Es el endpoint visual especializado para mapas coropléticos por variable. Usa el
mismo motor seguro de `/v1/census/aggregate`, pero devuelve directamente una
capa lista para WEBAPP.

Petición:

```json
{
  "year": 2024,
  "table": "personas",
  "geo_level": "municipal",
  "geo": { "department": "Cochabamba" },
  "variable": "edad",
  "aggregation": "media",
  "classification": "intervalos_iguales"
}
```

Respuesta resumida:

```json
{
  "result": {
    "visual_type": "choropleth",
    "metric": "media",
    "advanced_mode": "predefined_aggregations_only",
    "encoding": {
      "join_key": "code",
      "value_field": "value",
      "label_field": "label",
      "shape_url_field": "shape_url"
    },
    "legend": {
      "color_scale": ["#dbeafe", "#38bdf8", "#059669"]
    },
    "items": []
  }
}
```

No acepta SQL crudo de usuario final; solo agregaciones permitidas y filtros
censales validados.

### 5.6. Comparación temporal

`POST /v1/census/timeseries`

El contrato existe y responde `not_supported_yet` hasta que MIE tenga
armonización real de variables entre censos.
