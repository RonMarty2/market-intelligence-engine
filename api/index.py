"""Entrypoint ASGI para el deploy serverless en Vercel.

Vercel detecta este archivo bajo `api/` y sirve el objeto `app` (ASGI)
directamente, sin uvicorn. El resto del proceso de publicacion esta en
docs/07-aula-docencia.md.

La version publicada en Vercel no trae los microdatos censales de Bolivia
(pesan cientos de MB y estan fuera del repo, ver .gitignore): el Aula MIE
funciona igual porque sus 11 temas ya no dependen del censo
(`/v1/survey/sample-size-quick`, `/v1/survey/generate-quick`). Los
endpoints que si consultan el censo real (`/v1/population`,
`/v1/survey/sample-size`, `/inspector`, etc.) siguen respondiendo, pero
sin datos devuelven un error claro en vez de una cifra — esa parte de MIE
sigue pensada para la version de escritorio.
"""

import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent.parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from mie.main import app  # noqa: E402
