#!/usr/bin/env python3
"""Descarga los microdatos del CPV-2024 al almacén censal local.

Fuente: release `data-v1.0.0` de censosbo (Lab TecnoSocial, licencia MIT);
datos originales del INE Bolivia (https://anda.ine.gob.bo/index.php/catalog/132).

Uso:
    python scripts/fetch_census_data.py            # todo el país (~340 MB)
    python scripts/fetch_census_data.py --deps 03,07   # solo esos departamentos

Verifica integridad contra el manifest: primero por sha256 y, si la huella
no coincide (el manifest de la fuente quedó desfasado tras re-subir archivos),
por número exacto de filas. Solo si ambas verificaciones fallan, el archivo
queda en cuarentena con sufijo .unverified.
"""

import argparse
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

RELEASE = (
    "https://github.com/lab-tecnosocial/censosbo/releases/download/data-v1.0.0"
)
DEST = Path("data/census/bo/cpv2024/v1")


def download(name: str, dest: Path) -> Path:
    path = dest / name
    print(f"  descargando {name} ...", flush=True)
    urllib.request.urlretrieve(f"{RELEASE}/{name}", path)
    return path


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def row_count(path: Path) -> int | None:
    try:
        import duckdb
    except ImportError:
        return None
    return duckdb.sql(
        f"SELECT count(*) FROM read_parquet('{path}')"
    ).fetchone()[0]


def verification_method(path: Path, item: dict) -> str | None:
    if sha256(path) == item["sha256"]:
        return "verificado por sha256"
    rows = row_count(path) if path.suffix == ".parquet" else None
    if rows is not None and rows == item.get("filas"):
        return (
            f"verificado por filas ({rows:,};"
            " sha256 del manifest desfasado)"
        )
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--deps",
        help="Departamentos a descargar (códigos separados por coma, ej: 03,07)",
    )
    args = parser.parse_args()
    wanted = set(args.deps.split(",")) if args.deps else None

    DEST.mkdir(parents=True, exist_ok=True)
    manifest_path = DEST / "manifest.json"
    if not manifest_path.exists():
        download("manifest.json", DEST)
    manifest = json.loads(manifest_path.read_text())
    print(f"Fuente declarada: {manifest['fuente']}")

    failures = []
    for item in manifest["archivos"]:
        name = item["archivo"]
        idep = item.get("idep")
        if wanted is not None and (idep is None or idep not in wanted):
            continue
        path = DEST / name
        if path.exists():
            print(f"  {name}: ya existe, se verifica")
        else:
            path = download(name, DEST)
        verified_by = verification_method(path, item)
        if verified_by:
            print(f"  [ok] {name}: {verified_by}")
            continue
        failures.append(name)
        path.rename(path.with_suffix(path.suffix + ".unverified"))
        print(f"  [warn] {name}: ni sha256 ni filas coinciden con el manifest")

    if failures:
        print(
            "\nArchivos sin verificar (huella distinta al manifest):"
            f" {', '.join(failures)}\n"
            "Pueden corresponder a una actualización del release posterior"
            " al manifest; valida el número de filas antes de usarlos"
            " y renómbralos quitando el sufijo .unverified."
        )
        return 1
    print("\nListo. Almacén censal en", DEST)
    return 0


if __name__ == "__main__":
    sys.exit(main())
