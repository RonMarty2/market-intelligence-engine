"""Almacén censal: consultas demográficas sobre los microdatos del CPV-2024.

Única puerta de acceso a los datos del censo (docs/04-modelo-de-datos.md §2).
Funciona para CUALQUIER unidad geográfica de Bolivia (9 departamentos,
112 provincias, 343 municipios) y cualquier combinación de filtros
soportados; ninguna geografía está cableada en el código.

Datos: Parquet del CPV-2024 (INE Bolivia), distribuidos por censosbo
(Lab TecnoSocial, licencia MIT). Descarga: scripts/fetch_census_data.py
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import duckdb

DATASET_VERSION = "bo/cpv2024/v1"
GEO_TABLE = Path("data/geo/bo/geo_bolivia_cpv2024.csv")
CENSUS_DIR = Path("data/census/bo/cpv2024/v1")

# Variables del cuestionario censal soportadas como filtros.
# Nombres públicos de la API -> columna del microdato.
FILTER_COLUMNS = {
    "edad": "p26_edad",
    "sexo": "p25_sexo",
    "area": "area",
}

# Códigos categóricos según el diccionario oficial del CPV-2024.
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
        geo_path = str(geo_table).replace("'", "''")
        self.con.execute(
            "CREATE VIEW geo AS SELECT * FROM"
            f" read_csv_auto('{geo_path}', all_varchar=true)"
        )

    # ----------------------------------------------------------- geografía

    def geo_tree(self) -> list[dict[str, Any]]:
        """Árbol completo: departamentos -> provincias -> municipios."""
        rows = self.con.execute(
            "SELECT idep, nombre_dep, iprov, nombre_prov, imun, nombre_mun"
            " FROM geo ORDER BY idep, iprov, imun"
        ).fetchall()
        deps: dict[str, dict] = {}
        for idep, ndep, iprov, nprov, imun, nmun in rows:
            dep = deps.setdefault(
                idep, {"codigo": idep, "nombre": ndep, "provincias": {}}
            )
            prov = dep["provincias"].setdefault(
                iprov, {"codigo": iprov, "nombre": nprov, "municipios": []}
            )
            prov["municipios"].append({"codigo": imun, "nombre": nmun})
        return [
            {**d, "provincias": list(d["provincias"].values())}
            for d in deps.values()
        ]

    def resolve_geo(self, geo: dict[str, str]) -> GeoUnit:
        """Ubica una unidad geográfica por nombre o código.

        Acepta: {"municipality": "..."} y/o {"department": "..."},
        por nombre (insensible a mayúsculas/tildes parciales) o código INE.
        """
        municipality = geo.get("municipality")
        department = geo.get("department")
        if not municipality and not department:
            raise CensusError(
                "Indica al menos 'municipality' o 'department' en 'geo'."
            )

        conditions, params = [], []
        if municipality:
            conditions.append(
                "(lower(nombre_mun) = lower(?) OR imun = ?)"
            )
            params += [municipality, municipality]
        if department:
            conditions.append(
                "(lower(nombre_dep) = lower(?) OR idep = ?)"
            )
            params += [department, department]

        rows = self.con.execute(
            "SELECT idep, nombre_dep, iprov, nombre_prov, imun, nombre_mun"
            f" FROM geo WHERE {' AND '.join(conditions)}",
            params,
        ).fetchall()

        if not rows:
            raise CensusError(
                f"No se encontró la unidad geográfica {geo!r} en el CPV-2024."
            )
        if municipality:
            if len(rows) > 1:
                opts = "; ".join(
                    f"{r[5]} ({r[3]}, {r[1]})" for r in rows
                )
                raise CensusError(
                    f"'{municipality}' es ambiguo. Coincidencias: {opts}."
                    " Agrega 'department' para precisar."
                )
            r = rows[0]
            return GeoUnit(r[0], r[1], r[2], r[3], r[4], r[5])
        r = rows[0]
        return GeoUnit(r[0], r[1])

    # ------------------------------------------------------------ consultas

    def _persona_file(self, geo_unit: GeoUnit) -> Path:
        path = self.census_dir / f"persona_dep{geo_unit.idep}.parquet"
        if not path.exists():
            raise CensusError(
                f"Microdatos de {geo_unit.nombre_dep} no descargados aún."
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

    def _count(self, path: Path, where: str, params: list) -> int:
        return self.con.execute(
            f"SELECT count(*) FROM read_parquet(?) WHERE {where}",
            [str(path), *params],
        ).fetchone()[0]

    def population(self, geo_unit: GeoUnit) -> int:
        where, params = self._geo_where(geo_unit)
        return self._count(self._persona_file(geo_unit), where, params)

    def segment(
        self, geo_unit: GeoUnit, filters: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        """Aplica filtros uno a uno y devuelve el embudo de depuración.

        Cada filtro: {"variable": <edad|sexo|area>, "between": [a, b]}
        o {"variable": ..., "equals": <valor o categoría>}.
        """
        path = self._persona_file(geo_unit)
        where, params = self._geo_where(geo_unit)
        funnel = [
            {
                "accion": f"Población total: {geo_unit.label} (CPV-2024)",
                "conteo": self._count(path, where, params),
            }
        ]
        for f in filters:
            variable = f.get("variable")
            column = FILTER_COLUMNS.get(variable)
            if column is None:
                supported = ", ".join(sorted(FILTER_COLUMNS))
                raise CensusError(
                    f"Variable no soportada: {variable!r}."
                    f" Disponibles: {supported}."
                )
            if "between" in f:
                lo, hi = f["between"]
                where += f" AND {column} BETWEEN ? AND ?"
                params += [lo, hi]
                desc = f"Filtro {variable} entre {lo} y {hi}"
            elif "equals" in f:
                value = f["equals"]
                codes = CATEGORY_CODES.get(variable, {})
                if isinstance(value, str) and value.lower() in codes:
                    value = codes[value.lower()]
                where += f" AND {column} = ?"
                params.append(value)
                desc = f"Filtro {variable} = {f['equals']}"
            else:
                raise CensusError(
                    f"El filtro de {variable!r} necesita 'between' o 'equals'."
                )
            funnel.append(
                {"accion": desc, "conteo": self._count(path, where, params)}
            )
        return funnel
