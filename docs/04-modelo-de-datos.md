# Modelo de Datos de MIE

> Plano técnico: entidades, relaciones y diseño de almacenamiento.
> Dos mundos separados a propósito: **PostgreSQL** (lo que el sistema
> produce) y el **almacén censal** (lo que el sistema consulta).

---

## 1. PostgreSQL — lo que el sistema produce

### 1.1. Núcleo de evidencia

```
research_project (proyecto del estudiante, referencia externa a la WEBAPP)
 ├─ id, external_owner_ref, title, topic, geo_scope, status, created_at
 │
 └── market_study (un estudio de mercado dentro del proyecto)
      ├─ id, project_id, stage (definición→hipótesis→…→conclusiones)
      │
      ├── claim (afirmación a sostener)
      │    ├─ id, study_id, statement, strength (none|weak|moderate|strong)
      │    │
      │    └── evidence_link (aristas del grafo de evidencia)
      │         ├─ claim_id, evidence_id, relation (supports|contradicts)
      │         └─ weight
      │
      └── evidence (todo hallazgo, de cualquier motor)
           ├─ id, study_id, title, description, methodology
           ├─ confidence_score (0-100), confidence_level (low|med|high)
           ├─ limitations, payload (JSONB: result+trace del motor)
           ├─ dataset_version_id  ← qué versión de datos lo respaldó
           └── evidence_source (n:m)
                └─ source: id, name, type (census|gov|survey|trends|social|
                          competitor|proxy), base_reliability (0-100), url
```

El grafo claim→evidence→source se recorre con CTEs recursivas. La fórmula de
**propagación de confianza** (cómo combinar evidencias de distinta calidad en
la fuerza de un claim) queda como spec matemático pendiente de aprobación;
el esquema ya guarda los insumos (scores, pesos, relaciones).

### 1.2. Encuestas

```
survey: id, study_id, objective, target_segment (JSONB),
        sample_size_required, confidence_level, margin_of_error, status
 ├── question: id, survey_id, order, text, type (single|multi|scale|open),
 │             options (JSONB), bias_flags (JSONB)
 └── response_set (una importación de respuestas: Google Forms/CSV)
      ├─ id, survey_id, imported_at, source_file_hash, n_responses
      └── response: id, response_set_id, answers (JSONB, anonimizado)
```

Sin datos personales de encuestados: ni nombres, ni contactos. Si el archivo
importado los trae, se descartan en la importación.

### 1.3. Mercado, competencia, señales, simulación

```
market_sizing: id, study_id, tam, sam, som (cada uno {conservador, esperado,
               optimista}), assumptions (JSONB), formulas (JSONB),
               evidence_id

competitor: id, study_id, name, location, products (JSONB), pricing (JSONB),
            strengths, weaknesses, channels, value_proposition, evidence_id

signal: id, study_id, source_id, captured_at, method, reliability,
        payload (JSONB)

proxy_model: id, study_id, target_variable, inputs (JSONB: qué fuentes usó),
             estimate, explanation, confidence_score, evidence_id

simulation: id, study_id, kind (demand|sales|growth|adoption),
            params (JSONB: distribuciones), n_runs (≥10000),
            results (JSONB: percentiles p5/p50/p95), status, evidence_id

quality_report: id, study_id, score (0-100), issues (JSONB),
                recommendations (JSONB), rules_version
```

Todo resultado de motor relevante crea su `evidence`: la evidencia es la
moneda común del sistema.

### 1.4. Catálogos de datos

```
dataset: id, name (ej. "CPV-2024"), country, kind (census|survey|geo),
         origin (INE|censosbo), license, attribution
 └── dataset_version: id, dataset_id, version, ingested_at,
                      files_manifest (JSONB con hashes), validation_report
```

Cada respuesta del motor demográfico referencia la `dataset_version` exacta
que la respaldó → reproducibilidad real.

### 1.5. Geografía

```
geo_unit: id, country, level (department|province|municipality),
          code (código INE), name, parent_id, geometry_ref
```

Jerarquía: Bolivia → 9 departamentos → provincias → 343 municipios en el
catálogo CPV-2024. `geometry_ref` apunta al GeoJSON servido por la API para
pintar mapas cuando la unidad tiene cobertura cartográfica.
Niveles inferiores (distrito, zona) se agregan si el microdato del INE los
trae (pendiente de verificación, ver documento 02).

## 2. Almacén censal — lo que el sistema consulta

Separado de PostgreSQL a propósito: son datos **inmutables y grandes**
(11M+ filas por censo) con uso analítico, no transaccional.

```
data/census/bo/
  cpv2024/ v1/ personas.parquet, viviendas.parquet, emigracion.parquet,
               diccionario.json, manifest.json
  cpv2012/ v1/ ...
  cpv2001/ v1/ ...   (igual 1992 y 1976)
data/geo/bo/
  departamentos.geojson, municipios.geojson
```

- Consulta vía **DuckDB** directamente sobre Parquet (sin servidor extra).
- Cada carpeta de versión es inmutable; actualizar = nueva versión + registro
  en `dataset_version` con su validación contra cifras oficiales del INE.
- El motor demográfico es el **único** módulo que lee este almacén; los demás
  le preguntan a él (una sola puerta, un solo formato de trace).

## 3. Reglas transversales

1. **Nada se borra**: evidencia y estudios se archivan (soft delete), nunca
   se destruyen — la trazabilidad lo exige.
2. **JSONB con esquema**: todo campo JSONB tiene esquema Pydantic versionado;
   no es un cajón de sastre.
3. **Toda cifra entregada** debe poder reconstruirse con: dataset_version +
   filtros aplicados (trace) + fórmula. Si no se puede, no se entrega.
