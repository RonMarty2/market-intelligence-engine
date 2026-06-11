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

## 2. Endpoints

| Endpoint | Qué hace | Modo |
|---|---|---|
| `GET  /v1/geo` | Árbol geográfico (país→departamento→provincia→municipio) | síncrono |
| `GET  /v1/geo/{code}/shape` | GeoJSON de la unidad, listo para pintar mapas | síncrono |
| `POST /v1/population` | Población de una unidad geográfica, por censo | síncrono |
| `POST /v1/segment` | Aplica filtros demográficos y devuelve el embudo de depuración | síncrono |
| `POST /v1/tam-sam-som` | Tamaño de mercado en 3 escenarios con supuestos | síncrono |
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

## 3. Ejemplo completo: centro de natación en Tiquipaya

El caso que ilustra todo el diseño. La WEBAPP (en automático o guiado) o el
Panel de Inspección hacen la misma llamada:

**Petición**

```json
POST /v1/segment
{
  "study_id": "est-123",
  "geo": { "country": "BO", "municipality": "Tiquipaya" },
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
      "shape_url": "/v1/geo/BO-CBBA-QUI-TIQ/shape"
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
