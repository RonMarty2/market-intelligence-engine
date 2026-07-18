#!/usr/bin/env python3
"""
Descarga masiva y en paralelo de los PDFs listados en:
https://sagaa.fcyt.umss.edu.bo/admision/examenes.php

Uso:
    pip install requests beautifulsoup4 tqdm
    python descargar_examenes_sagaa.py

Opciones:
    --url URL          Página a scrapear (default: examenes.php)
    --out DIR          Carpeta destino (default: ./examenes_sagaa)
    --workers N         Descargas simultáneas (default: 10)
"""

import argparse
import concurrent.futures
import re
import sys
import time
from pathlib import Path
from urllib.parse import urljoin, unquote

import requests
from bs4 import BeautifulSoup

try:
    from tqdm import tqdm
except ImportError:
    tqdm = None

DEFAULT_URL = "https://sagaa.fcyt.umss.edu.bo/admision/examenes.php"
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    )
}


def find_pdf_links(base_url: str, session: requests.Session) -> list[str]:
    resp = session.get(base_url, headers=HEADERS, timeout=30)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    links = set()

    # Caso 1: <a href="...pdf">
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if ".pdf" in href.lower():
            links.add(urljoin(base_url, href))

    # Caso 2: botones con onclick="...algo.pdf..." o "...descarga.php?archivo=..."
    for tag in soup.find_all(attrs={"onclick": True}):
        onclick = tag["onclick"]
        for m in re.findall(r"""['"]([^'"]+\.pdf[^'"]*)['"]""", onclick, re.I):
            links.add(urljoin(base_url, m))
        for m in re.findall(r"""location(?:\.href)?\s*=\s*['"]([^'"]+)['"]""", onclick, re.I):
            links.add(urljoin(base_url, m))

    # Caso 3: cualquier .pdf suelto en el HTML crudo (por si viene en JS externo embebido)
    for m in re.findall(r"""['"]([^'"]+\.pdf)['"]""", resp.text, re.I):
        links.add(urljoin(base_url, m))

    return sorted(links)


def download_one(session: requests.Session, url: str, out_dir: Path, retries: int = 3) -> tuple[str, bool, str]:
    filename = unquote(url.split("/")[-1].split("?")[0]) or "archivo.pdf"
    dest = out_dir / filename

    if dest.exists() and dest.stat().st_size > 0:
        return (filename, True, "ya existía")

    last_err = ""
    for attempt in range(1, retries + 1):
        try:
            with session.get(url, headers=HEADERS, timeout=60, stream=True) as r:
                r.raise_for_status()
                tmp = dest.with_suffix(dest.suffix + ".part")
                with open(tmp, "wb") as f:
                    for chunk in r.iter_content(chunk_size=1024 * 64):
                        if chunk:
                            f.write(chunk)
                tmp.rename(dest)
            return (filename, True, "ok")
        except Exception as e:  # noqa: BLE001
            last_err = str(e)
            time.sleep(2 * attempt)

    return (filename, False, last_err)


def main():
    parser = argparse.ArgumentParser(description="Descarga masiva de exámenes SAGAA-FCyT")
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--out", default="examenes_sagaa")
    parser.add_argument("--workers", type=int, default=10)
    args = parser.parse_args()

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    session = requests.Session()

    print(f"Buscando enlaces PDF en {args.url} ...")
    links = find_pdf_links(args.url, session)

    if not links:
        print("No se encontraron enlaces .pdf en la página. Revisá manualmente el HTML "
              "(puede que 'Descargar' dispare un POST de formulario en vez de un link).")
        sys.exit(1)

    print(f"{len(links)} archivos encontrados. Descargando con {args.workers} hilos en paralelo...")

    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(download_one, session, url, out_dir): url for url in links}
        iterator = concurrent.futures.as_completed(futures)
        if tqdm:
            iterator = tqdm(iterator, total=len(futures), unit="archivo")
        for fut in iterator:
            results.append(fut.result())

    ok = [r for r in results if r[1]]
    fail = [r for r in results if not r[1]]

    print(f"\nCompletado: {len(ok)} ok, {len(fail)} fallidos.")
    if fail:
        print("Fallaron:")
        for name, _, err in fail:
            print(f"  - {name}: {err}")


if __name__ == "__main__":
    main()
