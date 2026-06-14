"""Lectura de GeoJSON para pintar mapas en la WEBAPP."""

import json
import math
from collections.abc import Iterable
from pathlib import Path
from typing import Any

GEO_DIR = Path("data/geo/bo")
EARTH_RADIUS_KM = 6371.0088
SHAPE_FILES = (
    GEO_DIR / "departamentos.geojson",
    GEO_DIR / "municipios.geojson",
)


class ShapeError(Exception):
    """Error de shapes geograficos con mensaje apto para la API."""


def _ring_area_km2(ring: list[list[float]]) -> float:
    if len(ring) < 3:
        return 0
    points = ring if ring[0] == ring[-1] else [*ring, ring[0]]
    total = 0.0
    for start, end in zip(points, points[1:]):
        lon1, lat1 = math.radians(start[0]), math.radians(start[1])
        lon2, lat2 = math.radians(end[0]), math.radians(end[1])
        total += (lon2 - lon1) * (2 + math.sin(lat1) + math.sin(lat2))
    return abs(total * EARTH_RADIUS_KM * EARTH_RADIUS_KM / 2)


def _polygon_area_km2(polygon: list[list[list[float]]]) -> float:
    if not polygon:
        return 0
    outer = _ring_area_km2(polygon[0])
    holes = sum(_ring_area_km2(ring) for ring in polygon[1:])
    return max(outer - holes, 0)


def _geometry_area_km2(geometry: dict[str, Any]) -> float:
    geometry_type = geometry.get("type")
    coordinates = geometry.get("coordinates", [])
    if geometry_type == "Polygon":
        return _polygon_area_km2(coordinates)
    if geometry_type == "MultiPolygon":
        return sum(_polygon_area_km2(polygon) for polygon in coordinates)
    return 0


class GeoShapeStore:
    def __init__(self, shape_files: tuple[Path, ...] = SHAPE_FILES) -> None:
        self.shape_files = shape_files
        self._features_by_code: dict[str, dict[str, Any]] | None = None
        self._metadata: list[dict[str, Any]] | None = None

    def _load(self) -> None:
        features_by_code = {}
        metadata = []
        for path in self.shape_files:
            if not path.exists():
                continue
            data = json.loads(path.read_text(encoding="utf-8"))
            metadata.append(
                {
                    "file": str(path),
                    **data.get("metadata", {}),
                }
            )
            for feature in data.get("features", []):
                code = feature.get("properties", {}).get("code")
                if code:
                    features_by_code[code] = feature
        self._features_by_code = features_by_code
        self._metadata = metadata

    @property
    def metadata(self) -> list[dict[str, Any]]:
        if self._metadata is None:
            self._load()
        return self._metadata or []

    def get_shape(self, code: str) -> dict[str, Any]:
        if self._features_by_code is None:
            self._load()
        if not self._features_by_code:
            raise ShapeError(
                "No hay GeoJSON cargado. Ejecuta: "
                "python scripts/fetch_geo_shapes.py"
            )
        feature = self._features_by_code.get(code)
        if feature is None:
            raise ShapeError(
                f"No hay geometria disponible para {code!r}."
                " Algunos municipios especiales no tienen cobertura"
                " cartografica en la fuente actual."
            )
        return feature

    def area_km2(self, code: str) -> float:
        feature = self.get_shape(code)
        return _geometry_area_km2(feature.get("geometry", {}))

    def areas_km2(self, codes: Iterable[str]) -> dict[str, float]:
        if self._features_by_code is None:
            self._load()
        features = self._features_by_code or {}
        return {
            code: _geometry_area_km2(feature.get("geometry", {}))
            for code in codes
            if (feature := features.get(code)) is not None
        }
