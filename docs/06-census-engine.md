# Motor censal MIE — nuestro “Q-CensosBo para SaaS”

Este documento explica la capa censal nueva de MIE. La idea no es crear un
plugin de QGIS: MIE es un backend para WEBAPP. Su trabajo es entregar datos
censales, mapas, rankings, evidencia y textos académicos listos para usar en
tesis, monografías y estudios de mercado.

## 1. Diferencia con Q-CensosBo

Q-CensosBo es una referencia funcional valiosa: permite elegir año, tabla,
variable, agregación y nivel geográfico dentro de QGIS, y luego pintar mapas
coropléticos. MIE toma esa lógica de producto como benchmark, pero la adapta a
un SaaS:

| Tema | Q-CensosBo | MIE |
|---|---|---|
| Usuario principal | Analista en QGIS | WEBAPP / estudiante / SaaS académico |
| Salida | Capa QGIS y resumen | JSON trazable, mapa para frontend y texto académico |
| Licencia del código | GPL-3.0 | Código propio del repo MIE |
| Datos | censosbo + DuckDB | Parquet local controlado por MIE |
| Seguridad | Modo SQL avanzado en plugin | API con agregaciones permitidas; sin SQL crudo público |

Regla: Q-CensosBo se usa como inspiración funcional, no como fuente de código.

## 2. Fuentes y licencias

- **INE Bolivia**: fuente original de los Censos de Población y Vivienda.
- **censosbo / Lab TecnoSocial**: distribución Parquet y referencia técnica,
  licencia MIT.
- **Q-CensosBo / Lab TecnoSocial**: benchmark de experiencia, licencia GPL-3.0;
  no se copia código.

Toda respuesta censal de MIE mantiene `trace`, `evidence`, `meta`,
limitaciones, método y fuente.

## 3. Catálogo censal

`GET /v1/census/catalog`

Devuelve los años contemplados por la arquitectura:

- 1976
- 1992
- 2001
- 2012
- 2024

También devuelve tablas previstas por año: personas, viviendas, emigración,
mortalidad o discapacidad según disponibilidad. En esta etapa solo está activa
la consulta operativa de `2024/personas`; el resto queda catalogado para
planificar la expansión sin prometer algo que todavía no está armonizado.

## 4. Diccionario de variables

`GET /v1/census/variables?year=2024&table=personas&search=educa`

Devuelve variables con:

- nombre técnico;
- alias amigables;
- etiqueta legible;
- tipo: `categorica`, `numerica` o `texto`;
- tabla;
- año;
- descripción;
- categorías cuando están incorporadas.

`GET /v1/census/variables/{variable}/categories`

Ejemplo:

```json
{
  "result": {
    "variable": "sexo",
    "categories": {
      "1": "Mujer",
      "2": "Hombre"
    }
  }
}
```

## 5. Agregador censal genérico

`POST /v1/census/aggregate`

Acepta:

- `year`
- `table`
- `geo_level`: `nacional`, `departamental` o `municipal`
- `geo` opcional
- `variable`
- `aggregation`
- `category` cuando se pide porcentaje de categoría
- `filters`
- `ranking`
- `include_map`
- `classification`

Agregaciones soportadas:

- `conteo`
- `media`
- `mediana`
- `suma`
- `desviacion_estandar`
- `moda`
- `porcentaje_categoria`

Ejemplo:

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

La respuesta incluye:

- tabla (`rows`);
- ranking;
- metadata;
- fuente;
- método;
- confianza;
- limitaciones;
- mapa coroplético opcional para WEBAPP.

## 6. Mapas para frontend

Cuando `include_map=true`, la respuesta agrega:

- `visual_type: choropleth`;
- `items` con `code`, `label`, `value`, `intensity` y `shape_url`;
- `encoding` con `join_key`, `value_field`, `label_field` y `shape_url_field`;
- `legend` con mínimo, máximo, escala sugerida y clasificación.

La WEBAPP no tiene que saber de DuckDB ni de Parquet. Solo une `code` contra
GeoJSON servido por `/v1/geo/{code}/shape`.

También existe `POST /v1/visuals/census-map`, que devuelve directamente la capa
coroplética sin obligar a la WEBAPP a extraerla desde el resultado del
agregador. Es el camino recomendado para pintar mapas por variable censal:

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

La respuesta marca `advanced_mode: predefined_aggregations_only`: MIE no expone
SQL crudo a usuarios finales.

## 7. Resumen académico censal

`POST /v1/census/academic-summary`

Puede recibir un resultado censal ya calculado o una solicitud `aggregate`.
Devuelve:

- párrafo académico breve;
- tabla Markdown;
- interpretación metodológica;
- cita/fuente sugerida;
- limitaciones;
- bloque listo para pegar en capítulo de mercado, población de estudio o
  metodología.

## 8. Comparación temporal

`POST /v1/census/timeseries`

El contrato ya existe, pero responde `not_supported_yet`. La razón es
metodológica: antes de comparar 1976, 1992, 2001, 2012 y 2024 hay que armonizar
variables y geografías. MIE prefiere decir “todavía no” antes que mezclar
categorías incompatibles y entregar una cifra engañosa.

## 9. Pendientes

- Completar diccionarios oficiales de variables y categorías para más columnas.
- Activar `viviendas`, `emigracion`, `mortalidad` y censos históricos cuando
  los Parquet estén integrados y probados.
- Implementar armonización temporal real.
- Añadir clasificación `natural_breaks` real si se incorpora una implementación
  propia o una dependencia permisiva.
