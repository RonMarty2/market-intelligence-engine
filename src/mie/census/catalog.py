"""Catalogo censal propio de MIE.

No copia codigo de Q-CensosBo. Resume disponibilidad funcional inspirada en el
benchmark y expone una primera capa propia para la API SaaS.
"""

from __future__ import annotations

from typing import Any


SUPPORTED_YEAR = 2024
SUPPORTED_TABLE = "personas"


CENSUS_CATALOG: dict[int, dict[str, Any]] = {
    1976: {
        "status": "catalog_only",
        "tables": {
            "personas": {
                "label": "Personas/poblacion",
                "status": "planned",
                "geo_levels": ["departamental"],
                "notes": "Censo historico con nivel municipal no armonizado aun.",
            },
            "viviendas": {
                "label": "Viviendas",
                "status": "planned",
                "geo_levels": ["departamental"],
            },
        },
    },
    1992: {
        "status": "catalog_only",
        "tables": {
            "personas": {
                "label": "Personas",
                "status": "planned",
                "geo_levels": ["departamental", "municipal"],
            },
            "viviendas": {
                "label": "Viviendas",
                "status": "planned",
                "geo_levels": ["departamental", "municipal"],
            },
            "mortalidad": {
                "label": "Mortalidad",
                "status": "planned",
                "geo_levels": ["departamental", "municipal"],
            },
        },
    },
    2001: {
        "status": "catalog_only",
        "tables": {
            "personas": {
                "label": "Personas",
                "status": "planned",
                "geo_levels": ["departamental", "municipal"],
            },
            "viviendas": {
                "label": "Viviendas",
                "status": "planned",
                "geo_levels": ["departamental", "municipal"],
            },
        },
    },
    2012: {
        "status": "catalog_only",
        "tables": {
            "personas": {
                "label": "Personas",
                "status": "planned",
                "geo_levels": ["departamental", "municipal"],
            },
            "viviendas": {
                "label": "Viviendas",
                "status": "planned",
                "geo_levels": ["departamental", "municipal"],
            },
            "emigracion": {
                "label": "Emigracion",
                "status": "planned",
                "geo_levels": ["departamental", "municipal"],
            },
            "discapacidad": {
                "label": "Discapacidad",
                "status": "planned",
                "geo_levels": ["departamental", "municipal"],
            },
        },
    },
    2024: {
        "status": "active_partial",
        "tables": {
            "personas": {
                "label": "Personas",
                "status": "active",
                "geo_levels": ["nacional", "departamental", "municipal"],
                "local_storage": "data/census/bo/cpv2024/v1/persona_depXX.parquet",
            },
            "viviendas": {
                "label": "Viviendas",
                "status": "planned",
                "geo_levels": ["nacional", "departamental", "municipal"],
            },
            "emigracion": {
                "label": "Emigracion",
                "status": "planned",
                "geo_levels": ["nacional", "departamental", "municipal"],
            },
        },
    },
}


VARIABLES_2024_PERSONAS: list[dict[str, Any]] = [
    {
        "name": "p26_edad",
        "aliases": ["edad"],
        "label": "Edad",
        "type": "numerica",
        "table": "personas",
        "year": 2024,
        "description": "Edad en anos cumplidos declarada en el CPV-2024.",
        "categories": None,
    },
    {
        "name": "p25_sexo",
        "aliases": ["sexo"],
        "label": "Sexo",
        "type": "categorica",
        "table": "personas",
        "year": 2024,
        "description": "Sexo de la persona censada.",
        "categories": {
            "1": "Mujer",
            "2": "Hombre",
        },
    },
    {
        "name": "area",
        "aliases": ["area"],
        "label": "Area de residencia",
        "type": "categorica",
        "table": "personas",
        "year": 2024,
        "description": "Clasificacion urbano/rural usada por el censo.",
        "categories": {
            "1": "Urbana",
            "2": "Rural",
        },
    },
    {
        "name": "p38_asiste",
        "aliases": ["asistencia_educativa"],
        "label": "Asistencia educativa",
        "type": "categorica",
        "table": "personas",
        "year": 2024,
        "description": "Indica si la persona asiste a un establecimiento educativo.",
        "categories": {
            "1": "Si asiste",
            "2": "No asiste",
        },
    },
    {
        "name": "p40_lee",
        "aliases": ["alfabetismo"],
        "label": "Lectura y escritura",
        "type": "categorica",
        "table": "personas",
        "year": 2024,
        "description": "Aproxima alfabetismo: capacidad declarada de leer y escribir.",
        "categories": {
            "1": "Si",
            "2": "No",
        },
    },
    {
        "name": "p41a_nivel",
        "aliases": ["nivel_educativo", "educacion"],
        "label": "Nivel educativo",
        "type": "categorica",
        "table": "personas",
        "year": 2024,
        "description": "Nivel educativo declarado; requiere diccionario oficial completo para etiquetar todos los codigos.",
        "categories": None,
    },
    {
        "name": "p50_semp",
        "aliases": ["situacion_empleo"],
        "label": "Situacion en el empleo",
        "type": "categorica",
        "table": "personas",
        "year": 2024,
        "description": "Categoria ocupacional o situacion laboral declarada.",
        "categories": None,
    },
    {
        "name": "p53_ecivil",
        "aliases": ["estado_civil"],
        "label": "Estado civil",
        "type": "categorica",
        "table": "personas",
        "year": 2024,
        "description": "Estado civil o conyugal declarado.",
        "categories": None,
    },
    {
        "name": "g_edad",
        "aliases": ["grupo_edad"],
        "label": "Grupo de edad",
        "type": "categorica",
        "table": "personas",
        "year": 2024,
        "description": "Grupo de edad precalculado en la base censal.",
        "categories": None,
    },
]


def census_catalog() -> dict[str, Any]:
    years = []
    for year, payload in sorted(CENSUS_CATALOG.items()):
        tables = []
        for name, table in payload["tables"].items():
            table_payload = {"name": name, **table}
            if year == SUPPORTED_YEAR and name == SUPPORTED_TABLE:
                table_payload["variable_count"] = len(VARIABLES_2024_PERSONAS)
                table_payload["variables"] = [
                    {
                        "name": variable["name"],
                        "aliases": variable.get("aliases", []),
                        "label": variable["label"],
                        "type": variable["type"],
                    }
                    for variable in VARIABLES_2024_PERSONAS
                ]
            tables.append(table_payload)
        years.append(
            {
                "year": year,
                "status": payload["status"],
                "tables": tables,
            }
        )
    return {
        "country": "BO",
        "available_years": [item["year"] for item in years],
        "active_year": SUPPORTED_YEAR,
        "active_table": SUPPORTED_TABLE,
        "years": years,
        "notes": [
            "La arquitectura contempla 1976, 1992, 2001, 2012 y 2024.",
            "La consulta operativa inicial usa CPV-2024/personas en Parquet local.",
            "Las tablas historicas quedan registradas como catalogo hasta completar armonizacion.",
        ],
    }


def validate_year_table(year: int, table: str) -> None:
    year_payload = CENSUS_CATALOG.get(year)
    if not year_payload:
        supported = ", ".join(str(item) for item in sorted(CENSUS_CATALOG))
        raise ValueError(f"Anio censal no disponible: {year}. Disponibles: {supported}.")
    table_payload = year_payload["tables"].get(table)
    if not table_payload:
        supported = ", ".join(sorted(year_payload["tables"]))
        raise ValueError(f"Tabla no disponible para {year}: {table!r}. Disponibles: {supported}.")
    if table_payload["status"] != "active":
        raise ValueError(
            f"La tabla {table!r} del censo {year} esta catalogada pero aun no esta activa para consultas."
        )


def variables(year: int = SUPPORTED_YEAR, table: str = SUPPORTED_TABLE, search: str | None = None) -> list[dict[str, Any]]:
    if year != SUPPORTED_YEAR or table != SUPPORTED_TABLE:
        return []
    items = VARIABLES_2024_PERSONAS
    if search:
        needle = search.casefold()
        items = [
            item
            for item in items
            if needle in item["name"].casefold()
            or needle in item["label"].casefold()
            or needle in item["description"].casefold()
            or any(needle in alias.casefold() for alias in item.get("aliases", []))
        ]
    return [dict(item) for item in items]


def variable_by_name(variable: str, year: int = SUPPORTED_YEAR, table: str = SUPPORTED_TABLE) -> dict[str, Any] | None:
    normalized = variable.casefold()
    for item in variables(year, table):
        names = [item["name"], *item.get("aliases", [])]
        if normalized in {name.casefold() for name in names}:
            return item
    return None


def variable_categories(variable: str, year: int = SUPPORTED_YEAR, table: str = SUPPORTED_TABLE) -> dict[str, str]:
    item = variable_by_name(variable, year, table)
    if not item:
        raise ValueError(f"Variable no encontrada: {variable!r}.")
    return item.get("categories") or {}


def category_code(variable: dict[str, Any], value: Any) -> str:
    categories = variable.get("categories") or {}
    value_text = str(value)
    if value_text in categories:
        return value_text
    normalized = value_text.casefold()
    for code, label in categories.items():
        if normalized == str(label).casefold():
            return str(code)
    return value_text
