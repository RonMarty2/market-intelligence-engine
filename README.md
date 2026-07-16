# Market Intelligence Engine (MIE)

Motor de investigación de mercados con **evidencia trazable**, enfocado en
Latinoamérica (primer país: Bolivia). Es el "cerebro" que consume la WEBAPP
para llenar tesis, monografías y proyectos con datos reales — en modo
automático o guiado.

> **La promesa**: cualquier número que entregamos puede decir de dónde salió,
> qué tan confiable es, y por qué. Ninguna cifra sale sin su depuración paso
> a paso (`trace`) y sus fuentes (`evidence`).

## Documentación (leer en orden)

| Documento | Contenido |
|---|---|
| [01 · Plan general](docs/01-plan-general.md) | La visión en lenguaje claro: módulos, modos, fases |
| [02 · Inventario de datos](docs/02-inventario-datos-bolivia.md) | Fuentes de Bolivia y diseño del almacén censal propio |
| [03 · Arquitectura](docs/03-arquitectura.md) | Componentes, stack, el Panel de Inspección |
| [04 · Modelo de datos](docs/04-modelo-de-datos.md) | Entidades y almacenamiento |
| [05 · Contratos de API](docs/05-contratos-api.md) | Cómo la WEBAPP le habla a MIE |
| [06 · Motor censal](docs/06-census-engine.md) | Catálogo, diccionario, agregaciones y diferencia con Q-CensosBo |
| [07 · Aula MIE](docs/07-aula-docencia.md) | Panel docente `/aula`: temario, simuladores, caso de práctica malo/bueno |

## Estado actual

Funciona hoy, con datos reales del **Censo de Población y Vivienda 2024**:

- `GET /v1/geo` — división política completa (9 departamentos, 343 municipios)
- `GET /v1/geo/{code}/shape` — GeoJSON para departamentos y municipios con cobertura cartográfica
- `GET /v1/census/catalog` — catálogo censal preparado para 1976, 1992, 2001, 2012 y 2024
- `GET /v1/census/variables` — diccionario de variables consultable por año, tabla y búsqueda
- `GET /v1/census/variables/{variable}/categories` — categorías legibles de variables categóricas
- `POST /v1/census/aggregate` — agregaciones censales genéricas: conteo, media, mediana, suma, desviación, moda y porcentaje de categoría
- `POST /v1/census/academic-summary` — bloque académico breve a partir de un resultado censal
- `POST /v1/census/timeseries` — contrato de comparación temporal, actualmente `not_supported_yet` hasta armonizar variables
- `POST /v1/population` — población de cualquier unidad geográfica
- `POST /v1/segment` — segmentación con embudo de depuración paso a paso
- `POST /v1/visuals/population-map` — capa por municipio lista para mapas y gráficos
- `POST /v1/visuals/census-map` — mapa coroplético por variable censal y agregación segura
- `POST /v1/visuals/population-density-map` — densidad poblacional por municipio
- `POST /v1/visuals/market-snapshot` — paquete visual completo para la WEBAPP
- `POST /v1/tam-sam-som` — tamaño de mercado anual en 3 escenarios
- `POST /v1/survey/sample-size` — tamaño de muestra para encuesta
- `POST /v1/survey/generate` — cuestionario base editable para la WEBAPP
- `POST /v1/survey/import` — importa respuestas CSV/Google Forms y elimina columnas personales
- `POST /v1/survey/analyze` — analiza respuestas anonimizadas: distribuciones, medidas de tendencia central y dispersión, términos y correlaciones simples
- `GET /v1/survey/sampling-methods` — catálogo de técnicas de muestreo (probabilísticas y no probabilísticas) con errores comunes de cada una
- `POST /v1/survey/sampling-method` — simula la selección de una técnica de muestreo concreta, paso a paso
- `POST /v1/survey/crosstab` — tabulación cruzada con chi-cuadrado, grados de libertad, p-valor, Cramér's V y detección de la falacia "mayoría + mayoría"
- `POST /v1/survey/practice-dataset` — genera un caso de encuesta sintético en pares "recolección mala / recolección buena" para practicar
- `POST /v1/survey/sample-size-quick` — tamaño de muestra sin censo, para una o varias poblaciones (`populations`) a la vez, con finita e infinita mostradas juntas
- `POST /v1/survey/generate-quick` — boleta sin censo por cada población declarada, con modo `sensitive_topic` para preguntas indirectas
- `POST /v1/competition` — matriz competitiva con puntajes por precio, acceso, confianza, canales y diferenciación
- `POST /v1/signals` — agrega señales digitales permitidas con fiabilidad declarada
- `POST /v1/simulation` — crea job de simulación Monte Carlo con ≥10.000 corridas
- `GET /v1/jobs/{id}` — consulta resultado de jobs como simulaciones
- `POST /v1/validation` — sello de calidad metodológica 0–100 para una hipótesis del estudio
- `POST /v1/report` — crea job con borrador académico editable en Markdown/secciones
- `GET /inspector` — **Panel de Inspección**: mapa real + embudo + evidencia (equipo interno)
- `GET /aula` (alias `GET /estudiante`) — **Aula MIE**: panel docente de investigación de mercados, ver [docs/07-aula-docencia.md](docs/07-aula-docencia.md)

## Cómo correrlo

### Uso visual con doble clic (Windows)

Para probar MIE sin vincularlo a la WEBAPP/SaaS:

1. Haz doble clic en `Abrir Panel MIE.bat`.
2. Espera a que instale/prepare dependencias locales si es la primera vez.
3. Se abrirá el Panel de Inspección en el navegador.

Para actualizar desde GitHub y abrir en un solo paso:

1. Haz doble clic en `Actualizar y Abrir Panel MIE.bat`.

Para dar clase con el Aula MIE (panel docente, ver
[docs/07-aula-docencia.md](docs/07-aula-docencia.md)):

1. Haz doble clic en `Abrir Aula MIE.bat`.
2. Comparte con tus estudiantes el link de red local que imprime la
   consola (funciona en la misma WiFi del aula).

Para actualizar desde GitHub y abrir el Aula en un solo paso (trae todo lo
nuevo que se haya agregado al repositorio y reinicia MIE si ya estaba
corriendo):

1. Haz doble clic en `Actualizar y Abrir Aula MIE.bat`.

Para cerrar el servidor local cuando termines (sirve para ambos paneles):

1. Haz doble clic en `Cerrar Panel MIE.bat`.

### Aula MIE pública (internet, sin red local)

El Aula también se puede publicar como sitio público en Vercel para que
los estudiantes entren desde cualquier lugar (no solo la WiFi del aula).
El repo ya trae listo `api/index.py` + `vercel.json` + `requirements.txt`;
los pasos para conectar tu cuenta de Vercel están en
[docs/07-aula-docencia.md](docs/07-aula-docencia.md) §8. La URL pública
queda del tipo `tu-proyecto.vercel.app/estudiante`.

Notas:

- MIE sigue usando una API local internamente, pero queda limitada a
  `127.0.0.1`; no publica nada en internet.
- Los logs del servidor local quedan en `.mie-runtime/`.
- El panel visual disponible es el mismo que consumiría la WEBAPP después.

### Uso técnico

Windows (PowerShell):

```powershell
# 1. Instalar dependencias
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"

# 2. Descargar microdatos censales (ej.: Cochabamba y Santa Cruz)
.\.venv\Scripts\python.exe scripts\fetch_census_data.py --deps 03,07
#    (sin --deps descarga todo el pais, ~340 MB)

# 3. Levantar el servicio
.\.venv\Scripts\uvicorn.exe mie.main:app --port 8800
#    Visor:        http://localhost:8800/inspector
#    Docs OpenAPI: http://localhost:8800/docs

# 4. Pruebas
.\.venv\Scripts\python.exe -m pytest tests/
```

Para regenerar las capas GeoJSON desde censosbo:

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[geo]"
.\.venv\Scripts\python.exe scripts\fetch_geo_shapes.py
```

Linux/macOS:

```bash
# 1. Instalar dependencias
python -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"

# 2. Descargar microdatos censales (ej.: Cochabamba y Santa Cruz)
.venv/bin/python scripts/fetch_census_data.py --deps 03,07
#    (sin --deps descarga todo el pais, ~340 MB)

# 3. Levantar el servicio
.venv/bin/uvicorn mie.main:app --port 8800
#    Visor:        http://localhost:8800/inspector
#    Docs OpenAPI: http://localhost:8800/docs

# 4. Pruebas
.venv/bin/python -m pytest tests/
```

Para regenerar las capas GeoJSON desde censosbo:

```bash
.venv/bin/python -m pip install -e ".[geo]"
.venv/bin/python scripts/fetch_geo_shapes.py
```

Códigos de departamento: 01 Chuquisaca · 02 La Paz · 03 Cochabamba ·
04 Oruro · 05 Potosí · 06 Tarija · 07 Santa Cruz · 08 Beni · 09 Pando

## Fuentes y créditos

- **Datos originales**: Instituto Nacional de Estadística (INE), Bolivia —
  [CPV-2024](https://anda.ine.gob.bo/index.php/catalog/132).
- **Distribución de microdatos**: [censosbo](https://github.com/lab-tecnosocial/censosbo)
  de Lab TecnoSocial (Alex Ojeda Copa), licencia MIT. Gracias por abrir este
  trabajo.
- **Benchmark funcional**: [Q-CensosBo](https://github.com/lab-tecnosocial/q-censosbo)
  de Lab TecnoSocial, licencia GPL-3.0. Se usa solo como referencia de producto
  y experiencia; MIE no copia su código.
