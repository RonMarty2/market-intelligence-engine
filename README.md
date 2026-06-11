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

## Estado actual (Fase 1)

Funciona hoy, con datos reales del **Censo de Población y Vivienda 2024**:

- `GET /v1/geo` — división política completa (9 departamentos, 343 municipios)
- `POST /v1/population` — población de cualquier unidad geográfica
- `POST /v1/segment` — segmentación con embudo de depuración paso a paso
- `GET /inspector` — **Panel de Inspección**: el visor sin cajas negras

## Cómo correrlo

```bash
# 1. Instalar dependencias
uv venv .venv && uv pip install -p .venv -e ".[dev]"

# 2. Descargar los microdatos censales (ej.: Cochabamba y Santa Cruz)
.venv/bin/python scripts/fetch_census_data.py --deps 03,07
#    (sin --deps descarga todo el país, ~340 MB)

# 3. Levantar el servicio
.venv/bin/uvicorn mie.main:app --port 8800
#    Visor:        http://localhost:8800/inspector
#    Docs OpenAPI: http://localhost:8800/docs

# 4. Pruebas
.venv/bin/python -m pytest tests/
```

Códigos de departamento: 01 Chuquisaca · 02 La Paz · 03 Cochabamba ·
04 Oruro · 05 Potosí · 06 Tarija · 07 Santa Cruz · 08 Beni · 09 Pando

## Fuentes y créditos

- **Datos originales**: Instituto Nacional de Estadística (INE), Bolivia —
  [CPV-2024](https://anda.ine.gob.bo/index.php/catalog/132).
- **Distribución de microdatos**: [censosbo](https://github.com/lab-tecnosocial/censosbo)
  de Lab TecnoSocial (Alex Ojeda Copa), licencia MIT. Gracias por abrir este
  trabajo.
