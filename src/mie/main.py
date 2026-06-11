"""API de MIE (v1) — ver contrato en docs/05-contratos-api.md.

Endpoints demográficos de la Fase 1. Toda respuesta usa la envoltura
result + trace + evidence: ninguna cifra sale sin su paso a paso y fuente.
"""

from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from mie.census.store import (
    DATASET_VERSION,
    CensusError,
    CensusStore,
    GeoUnit,
)
from mie.envelope import Envelope, Evidence, Meta, TraceStep
from mie.inspector import INSPECTOR_HTML

app = FastAPI(
    title="Market Intelligence Engine",
    version="0.1.0",
    description=(
        "Motor de investigación de mercados con evidencia trazable. "
        "Consumido por la WEBAPP; explorable en /inspector."
    ),
)

_store: CensusStore | None = None


def store() -> CensusStore:
    global _store
    if _store is None:
        _store = CensusStore()
    return _store


CENSUS_EVIDENCE = Evidence(
    fuente=(
        "Censo de Población y Vivienda 2024, INE Bolivia"
        " (microdatos distribuidos por censosbo, Lab TecnoSocial, MIT)"
    ),
    metodo="Conteo directo sobre microdatos censales (sin estimaciones)",
    confianza=95,
    limitaciones=(
        "El censo describe a la población, no su intención de compra;"
        " es el universo demográfico, no la demanda."
    ),
)


class GeoQuery(BaseModel):
    municipality: str | None = None
    department: str | None = None

    def as_dict(self) -> dict[str, str]:
        return {k: v for k, v in self.model_dump().items() if v}


class PopulationRequest(BaseModel):
    geo: GeoQuery
    census: str = "cpv2024"


class SegmentFilter(BaseModel):
    variable: str
    between: list[int] | None = Field(default=None, min_length=2, max_length=2)
    equals: int | str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {k: v for k, v in self.model_dump().items() if v is not None}


class SegmentRequest(BaseModel):
    geo: GeoQuery
    census: str = "cpv2024"
    filters: list[SegmentFilter] = []


def _check_census(census: str) -> None:
    if census != "cpv2024":
        raise HTTPException(
            status_code=400,
            detail=f"Censo no disponible aún: {census!r}. Disponible: cpv2024.",
        )


def _geo_result(unit: GeoUnit) -> dict[str, Any]:
    return {
        "code": unit.code,
        "department": unit.nombre_dep,
        "province": unit.nombre_prov,
        "municipality": unit.nombre_mun,
        "label": unit.label,
    }


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "mie", "version": app.version}


@app.get("/v1/geo")
def geo_tree() -> Envelope:
    tree = store().geo_tree()
    return Envelope(
        result={"country": "BO", "departments": tree},
        trace=[
            TraceStep(
                paso=1,
                accion="Listar división política de Bolivia (CPV-2024)",
                salida=f"{len(tree)} departamentos",
                fuente="Tabla geográfica INE-Redatam",
            )
        ],
        evidence=[CENSUS_EVIDENCE],
        meta=Meta(dataset_version=DATASET_VERSION),
    )


@app.post("/v1/population")
def population(req: PopulationRequest) -> Envelope:
    _check_census(req.census)
    try:
        unit = store().resolve_geo(req.geo.as_dict())
        total = store().population(unit)
    except CensusError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    return Envelope(
        result={"population": total, "geo": _geo_result(unit)},
        trace=[
            TraceStep(
                paso=1,
                accion="Ubicar unidad geográfica",
                entrada=str(req.geo.as_dict()),
                salida=unit.label,
            ),
            TraceStep(
                paso=2,
                accion="Población total (CPV-2024)",
                salida=total,
                fuente="Conteo sobre microdatos censales",
            ),
        ],
        evidence=[CENSUS_EVIDENCE],
        meta=Meta(dataset_version=DATASET_VERSION),
    )


@app.post("/v1/segment")
def segment(req: SegmentRequest) -> Envelope:
    _check_census(req.census)
    try:
        unit = store().resolve_geo(req.geo.as_dict())
        funnel = store().segment(unit, [f.as_dict() for f in req.filters])
    except CensusError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    trace = [
        TraceStep(
            paso=1,
            accion="Ubicar unidad geográfica",
            entrada=str(req.geo.as_dict()),
            salida=unit.label,
        )
    ]
    previous: int | None = None
    for step in funnel:
        trace.append(
            TraceStep(
                paso=len(trace) + 1,
                accion=step["accion"],
                entrada=previous,
                salida=step["conteo"],
            )
        )
        previous = step["conteo"]

    return Envelope(
        result={
            "segment_size": funnel[-1]["conteo"],
            "base_population": funnel[0]["conteo"],
            "geo": _geo_result(unit),
            "funnel": funnel,
        },
        trace=trace,
        evidence=[CENSUS_EVIDENCE],
        meta=Meta(dataset_version=DATASET_VERSION),
    )


@app.get("/inspector", response_class=HTMLResponse)
def inspector() -> str:
    """Panel de Inspección: el visor sin cajas negras (docs/03 §5)."""
    return INSPECTOR_HTML
