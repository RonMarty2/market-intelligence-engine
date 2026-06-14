"""Almacen censal: consultas demograficas sobre microdatos CPV-2024.

Unica puerta de acceso a los datos del censo (docs/04-modelo-de-datos.md).
Funciona para cualquier unidad geografica de Bolivia disponible en la tabla
geo y para los filtros censales soportados. Ninguna geografia esta cableada.

Datos: Parquet del CPV-2024 (INE Bolivia), distribuidos por censosbo
(Lab TecnoSocial, licencia MIT). Descarga: scripts/fetch_census_data.py
"""

from dataclasses import dataclass
from pathlib import Path
from threading import RLock
from typing import Any

import duckdb

DATASET_VERSION = "bo/cpv2024/v1"
GEO_TABLE = Path("data/geo/bo/geo_bolivia_cpv2024.csv")
CENSUS_DIR = Path("data/census/bo/cpv2024/v1")

# Variables del cuestionario censal soportadas como filtros.
# Nombres publicos de la API -> columna del microdato.
FILTER_COLUMNS = {
    "edad": "p26_edad",
    "sexo": "p25_sexo",
    "area": "area",
}

# Codigos categoricos segun el diccionario oficial del CPV-2024.
CATEGORY_CODES = {
    "sexo": {"mujer": 1, "hombre": 2},
    "area": {"urbana": 1, "rural": 2},
}


class CensusError(Exception):
    """Error de consulta censal con mensaje apto para la API."""


@dataclass
class GeoUnit:
    idep: str
    nombre_dep: str
    iprov: str | None = None
    nombre_prov: str | None = None
    imun: str | None = None
    nombre_mun: str | None = None

    @property
    def label(self) -> str:
        if self.nombre_mun:
            return (
                f"{self.nombre_mun}, provincia {self.nombre_prov},"
                f" {self.nombre_dep}"
            )
        if self.nombre_prov:
            return f"provincia {self.nombre_prov}, {self.nombre_dep}"
        return self.nombre_dep

    @property
    def code(self) -> str:
        parts = ["BO", self.idep]
        if self.iprov:
            parts.append(self.iprov)
        if self.imun:
            parts.append(self.imun)
        return "-".join(parts)


class CensusStore:
    def __init__(
        self,
        census_dir: Path = CENSUS_DIR,
        geo_table: Path = GEO_TABLE,
    ) -> None:
        self.census_dir = census_dir
        self.con = duckdb.connect()
        self._lock = RLock()
        geo_path = str(geo_table).replace("'", "''")
        self.con.execute(
            "CREATE VIEW geo AS SELECT * FROM"
            f" read_csv_auto('{geo_path}', all_varchar=true)"
        )

    # ----------------------------------------------------------- geografia

    def geo_tree(self) -> list[dict[str, Any]]:
        """Arbol completo: departamentos -> provincias -> municipios."""
        with self._lock:
            rows = self.con.execute(
                "SELECT idep, nombre_dep, iprov, nombre_prov, imun, nombre_mun"
                " FROM geo ORDER BY idep, iprov, imun"
            ).fetchall()
        departments: dict[str, dict] = {}
        for idep, department_name, iprov, province_name, imun, town_name in rows:
            department = departments.setdefault(
                idep,
                {
                    "codigo": idep,
                    "nombre": department_name,
                    "provincias": {},
                },
            )
            province = department["provincias"].setdefault(
                iprov,
                {
                    "codigo": iprov,
                    "nombre": province_name,
                    "municipios": [],
                },
            )
            province["municipios"].append(
                {"codigo": imun, "nombre": town_name}
            )
        return [
            {**department, "provincias": list(department["provincias"].values())}
            for department in departments.values()
        ]

    def resolve_geo(self, geo: dict[str, str]) -> GeoUnit:
        """Ubica una unidad geografica por nombre o codigo.

        Acepta {"code": "BO-03-09-03"} o {"municipality": "..."} y/o
        {"department": "..."}, por nombre o codigo INE.
        """
        code = geo.get("code")
        municipality = geo.get("municipality")
        department = geo.get("department")
        if code:
            parts = code.upper().split("-")
            if len(parts) not in {2, 3, 4} or parts[0] != "BO":
                raise CensusError(
                    f"Codigo geografico invalido: {code!r}."
                    " Usa BO-<dep>, BO-<dep>-<prov> o BO-<dep>-<prov>-<mun>."
                )
            conditions = ["idep = ?"]
            params = [parts[1]]
            if len(parts) >= 3:
                conditions.append("iprov = ?")
                params.append(parts[2])
            if len(parts) == 4:
                conditions.append("imun = ?")
                params.append(parts[3])
            with self._lock:
                rows = self.con.execute(
                    "SELECT idep, nombre_dep, iprov, nombre_prov, imun, nombre_mun"
                    f" FROM geo WHERE {' AND '.join(conditions)}"
                    " ORDER BY idep, iprov, imun",
                    params,
                ).fetchall()
            if not rows:
                raise CensusError(
                    f"No se encontro la unidad geografica {code!r}"
                    " en el CPV-2024."
                )
            row = rows[0]
            if len(parts) == 4:
                return GeoUnit(row[0], row[1], row[2], row[3], row[4], row[5])
            if len(parts) == 3:
                return GeoUnit(row[0], row[1], row[2], row[3])
            return GeoUnit(row[0], row[1])

        if not municipality and not department:
            raise CensusError(
                "Indica 'code', 'municipality' o 'department' en 'geo'."
            )

        conditions, params = [], []
        if municipality:
            conditions.append("(lower(nombre_mun) = lower(?) OR imun = ?)")
            params += [municipality, municipality]
        if department:
            conditions.append("(lower(nombre_dep) = lower(?) OR idep = ?)")
            params += [department, department]

        with self._lock:
            rows = self.con.execute(
                "SELECT idep, nombre_dep, iprov, nombre_prov, imun, nombre_mun"
                f" FROM geo WHERE {' AND '.join(conditions)}",
                params,
            ).fetchall()

        if not rows:
            raise CensusError(
                f"No se encontro la unidad geografica {geo!r} en el CPV-2024."
            )
        if municipality:
            if len(rows) > 1:
                options = "; ".join(
                    f"{row[5]} ({row[3]}, {row[1]})" for row in rows
                )
                raise CensusError(
                    f"'{municipality}' es ambiguo. Coincidencias: {options}."
                    " Agrega 'department' para precisar."
                )
            row = rows[0]
            return GeoUnit(row[0], row[1], row[2], row[3], row[4], row[5])
        row = rows[0]
        return GeoUnit(row[0], row[1])

    # ------------------------------------------------------------ consultas

    def _persona_file(self, geo_unit: GeoUnit) -> Path:
        path = self.census_dir / f"persona_dep{geo_unit.idep}.parquet"
        if not path.exists():
            raise CensusError(
                f"Microdatos de {geo_unit.nombre_dep} no descargados aun."
                " Ejecuta: python scripts/fetch_census_data.py"
            )
        return path

    def _geo_where(self, geo_unit: GeoUnit) -> tuple[str, list[str]]:
        where, params = ["1=1"], []
        if geo_unit.iprov:
            where.append("iprov = ?")
            params.append(geo_unit.iprov)
        if geo_unit.imun:
            where.append("imun = ?")
            params.append(geo_unit.imun)
        return " AND ".join(where), params

    def _geo_catalog_where(self, geo_unit: GeoUnit) -> tuple[str, list[str]]:
        where, params = ["idep = ?"], [geo_unit.idep]
        if geo_unit.iprov:
            where.append("iprov = ?")
            params.append(geo_unit.iprov)
        if geo_unit.imun:
            where.append("imun = ?")
            params.append(geo_unit.imun)
        return " AND ".join(where), params

    def _count(self, path: Path, where: str, params: list) -> int:
        with self._lock:
            return self.con.execute(
                f"SELECT count(*) FROM read_parquet(?) WHERE {where}",
                [str(path), *params],
            ).fetchone()[0]

    def _filter_condition(
        self, census_filter: dict[str, Any]
    ) -> tuple[str, list[Any], str]:
        variable = census_filter.get("variable")
        column = FILTER_COLUMNS.get(variable)
        if column is None:
            supported = ", ".join(sorted(FILTER_COLUMNS))
            raise CensusError(
                f"Variable no soportada: {variable!r}."
                f" Disponibles: {supported}."
            )
        if "between" in census_filter:
            lower, upper = census_filter["between"]
            return (
                f"{column} BETWEEN ? AND ?",
                [lower, upper],
                f"Filtro {variable} entre {lower} y {upper}",
            )
        if "equals" in census_filter:
            value = census_filter["equals"]
            codes = CATEGORY_CODES.get(variable, {})
            if isinstance(value, str) and value.lower() in codes:
                value = codes[value.lower()]
            return (
                f"{column} = ?",
                [value],
                f"Filtro {variable} = {census_filter['equals']}",
            )
        raise CensusError(
            f"El filtro de {variable!r} necesita 'between' o 'equals'."
        )

    def population(self, geo_unit: GeoUnit) -> int:
        where, params = self._geo_where(geo_unit)
        return self._count(self._persona_file(geo_unit), where, params)

    def segment(
        self, geo_unit: GeoUnit, filters: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        """Aplica filtros uno a uno y devuelve el embudo de depuracion.

        Cada filtro: {"variable": <edad|sexo|area>, "between": [a, b]}
        o {"variable": ..., "equals": <valor o categoria>}.
        """
        path = self._persona_file(geo_unit)
        where, params = self._geo_where(geo_unit)
        funnel = [
            {
                "accion": f"Poblacion total: {geo_unit.label} (CPV-2024)",
                "conteo": self._count(path, where, params),
            }
        ]
        for census_filter in filters:
            condition, filter_params, description = self._filter_condition(
                census_filter
            )
            where += f" AND {condition}"
            params += filter_params
            funnel.append(
                {
                    "accion": description,
                    "conteo": self._count(path, where, params),
                }
            )
        return funnel

    def population_map_layer(
        self, geo_unit: GeoUnit, filters: list[dict[str, Any]]
    ) -> dict[str, Any]:
        """Devuelve una capa por municipio lista para mapas y graficos."""
        path = self._persona_file(geo_unit)
        person_where, person_params = self._geo_where(geo_unit)
        filter_descriptions = []
        for census_filter in filters:
            condition, filter_params, description = self._filter_condition(
                census_filter
            )
            person_where += f" AND {condition}"
            person_params += filter_params
            filter_descriptions.append(description)

        geo_where, geo_params = self._geo_catalog_where(geo_unit)
        with self._lock:
            rows = self.con.execute(
                "WITH counts AS ("
                " SELECT iprov, imun, count(*) AS value"
                " FROM read_parquet(?)"
                f" WHERE {person_where}"
                " GROUP BY iprov, imun"
                ")"
                " SELECT geo.idep, geo.nombre_dep, geo.iprov, geo.nombre_prov,"
                " geo.imun, geo.nombre_mun, coalesce(counts.value, 0) AS value"
                " FROM geo"
                " LEFT JOIN counts"
                " ON counts.iprov = geo.iprov AND counts.imun = geo.imun"
                f" WHERE {geo_where}"
                " ORDER BY value DESC, geo.nombre_mun",
                [str(path), *person_params, *geo_params],
            ).fetchall()

        total = sum(row[6] for row in rows)
        max_value = max((row[6] for row in rows), default=0)
        items = []
        for rank, row in enumerate(rows, start=1):
            item_unit = GeoUnit(row[0], row[1], row[2], row[3], row[4], row[5])
            value = int(row[6])
            items.append(
                {
                    "rank": rank,
                    "code": item_unit.code,
                    "department": item_unit.nombre_dep,
                    "province": item_unit.nombre_prov,
                    "municipality": item_unit.nombre_mun,
                    "label": item_unit.label,
                    "value": value,
                    "share": round(value / total, 6) if total else 0,
                    "intensity": round(value / max_value, 6)
                    if max_value
                    else 0,
                    "shape_url": f"/v1/geo/{item_unit.code}/shape",
                }
            )

        return {
            "visual_type": "choropleth",
            "geo_level": "municipality",
            "metric": "segment_size" if filters else "population",
            "scope": {
                "code": geo_unit.code,
                "label": geo_unit.label,
                "department": geo_unit.nombre_dep,
                "province": geo_unit.nombre_prov,
                "municipality": geo_unit.nombre_mun,
            },
            "filters_applied": filter_descriptions,
            "total": total,
            "max_value": int(max_value),
            "items": items,
            "encoding": {
                "join_key": "code",
                "value_field": "value",
                "label_field": "label",
                "intensity_field": "intensity",
                "shape_url_field": "shape_url",
                "geometry_status": "partial_geojson",
            },
            "legend": {
                "min": 0,
                "max": int(max_value),
                "method": "intensidad normalizada contra el municipio mayor",
            },
        }
