#!/usr/bin/env python3
"""Descarga y convierte geometria de Bolivia a GeoJSON.

Fuente: objetos `sf` publicados por censosbo (Lab TecnoSocial, licencia MIT),
derivados de cartografia electoral 2025. El runtime de MIE no necesita R ni
rdata; esta dependencia solo se usa para regenerar los archivos GeoJSON.

Uso:
    python scripts/fetch_geo_shapes.py
"""

import json
import tempfile
import urllib.request
import warnings
from pathlib import Path
from typing import Any

try:
    import numpy as np
    import rdata
except ImportError as exc:
    raise SystemExit(
        "Falta dependencia para convertir shapes. Instala con: "
        'python -m pip install -e ".[geo]"'
    ) from exc


BASE_URL = "https://raw.githubusercontent.com/lab-tecnosocial/censosbo/main"
DEST = Path("data/geo/bo")
LAYERS = {
    "departamentos": {
        "remote": "data/geo_departamentos.rda",
        "object": "geo_departamentos",
        "output": "departamentos.geojson",
    },
    "municipios": {
        "remote": "data/geo_municipios.rda",
        "object": "geo_municipios",
        "output": "municipios.geojson",
    },
}


def download(relative_path: str, dest: Path) -> Path:
    url = f"{BASE_URL}/{relative_path}"
    print(f"  descargando {relative_path} ...", flush=True)
    urllib.request.urlretrieve(url, dest)
    return dest


def geometry_to_geojson(value: Any) -> Any:
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, list):
        return [geometry_to_geojson(item) for item in value]
    return value


def feature_code(row: Any) -> str:
    parts = ["BO", str(row.idep)]
    if hasattr(row, "iprov"):
        parts.extend([str(row.iprov), str(row.imun)])
    return "-".join(parts)


def row_properties(row: Any) -> dict[str, str]:
    props = {
        "code": feature_code(row),
        "country": "BO",
        "department": str(row.nombre_dep),
        "department_code": str(row.idep),
    }
    if hasattr(row, "iprov"):
        props.update(
            {
                "province": str(row.nombre_prov),
                "province_code": str(row.iprov),
                "municipality": str(row.nombre_mun),
                "municipality_code": str(row.imun),
            }
        )
    return props


def convert_layer(source_path: Path, object_name: str) -> dict[str, Any]:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = rdata.parser.parse_file(source_path)
        frame = rdata.conversion.convert(parsed)[object_name]

    features = []
    for row in frame.itertuples(index=False):
        features.append(
            {
                "type": "Feature",
                "properties": row_properties(row),
                "geometry": {
                    "type": "MultiPolygon",
                    "coordinates": geometry_to_geojson(row.geometry),
                },
            }
        )

    return {
        "type": "FeatureCollection",
        "metadata": {
            "source": "censosbo geo layers, Lab TecnoSocial; cartografia electoral 2025",
            "license": "MIT",
            "crs": "EPSG:4326",
            "feature_count": len(features),
        },
        "features": features,
    }


def main() -> int:
    DEST.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        temp_dir = Path(tmp)
        for name, layer in LAYERS.items():
            source_path = download(layer["remote"], temp_dir / f"{name}.rda")
            geojson = convert_layer(source_path, layer["object"])
            output_path = DEST / layer["output"]
            output_path.write_text(
                json.dumps(geojson, ensure_ascii=False, separators=(",", ":")),
                encoding="utf-8",
            )
            print(
                f"  [ok] {output_path}:"
                f" {geojson['metadata']['feature_count']} features"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
