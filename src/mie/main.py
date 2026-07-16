"""API de MIE (v1) — ver contrato en docs/05-contratos-api.md.

Endpoints de MIE v1. Toda respuesta usa la envoltura
result + trace + evidence: ninguna cifra sale sin su paso a paso y fuente.
"""

import csv
import hashlib
import json
import math
import os
import random
import re
import unicodedata
from collections import Counter
from io import StringIO
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from mie.census.catalog import (
    census_catalog as build_census_catalog,
    variable_categories,
    variables as census_variables_list,
)
from mie.census.store import (
    DATASET_VERSION,
    CensusError,
    CensusStore,
    GeoUnit,
)
from mie.envelope import Envelope, Evidence, Meta, TraceStep
from mie.geo_shapes import GeoShapeStore, ShapeError
from mie.aula import AULA_HTML, AULA_LOCKED_HTML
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
_shape_store: GeoShapeStore | None = None
_jobs: dict[str, Envelope] = {}


def store() -> CensusStore:
    global _store
    if _store is None:
        _store = CensusStore()
    return _store


def shape_store() -> GeoShapeStore:
    global _shape_store
    if _shape_store is None:
        _shape_store = GeoShapeStore()
    return _shape_store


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

GEOGRAPHY_EVIDENCE = Evidence(
    fuente=(
        "Capas geograficas de censosbo, Lab TecnoSocial, derivadas de"
        " cartografia electoral 2025"
    ),
    metodo="Conversion de objetos sf/RData a GeoJSON EPSG:4326",
    confianza=90,
    limitaciones=(
        "La fuente actual cubre 339 de 343 municipios del catalogo CPV-2024;"
        " algunos municipios especiales no tienen geometria disponible."
    ),
)


MARKET_ASSUMPTIONS_EVIDENCE = Evidence(
    fuente="Supuestos comerciales ingresados por la WEBAPP o el usuario",
    metodo=(
        "TAM = segmento x gasto anual; SAM = TAM x porcentaje alcanzable; "
        "SOM = SAM x porcentaje capturable"
    ),
    confianza=55,
    limitaciones=(
        "Estos valores no vienen del censo: dependen de precio, frecuencia,"
        " capacidad comercial y captura esperada definidos para el estudio."
    ),
)


SURVEY_METHOD_EVIDENCE = Evidence(
    fuente="Formula estadistica de tamano de muestra para poblacion finita",
    metodo=(
        "n0 = z^2*p*(1-p)/e^2; "
        "n = N*n0/(n0+N-1), redondeado hacia arriba"
    ),
    confianza=85,
    limitaciones=(
        "Calcula respuestas necesarias, no garantiza representatividad si el"
        " muestreo real no es aleatorio o tiene sesgos de recoleccion."
    ),
)


SURVEY_DESIGN_EVIDENCE = Evidence(
    fuente="Plantilla metodologica MIE para validacion de mercado",
    metodo=(
        "Cuestionario estructurado por bloques: elegibilidad, necesidad,"
        " intencion, precio, canales, competencia y comentario abierto"
    ),
    confianza=70,
    limitaciones=(
        "Es un borrador metodologico editable; no reemplaza la revision final"
        " del investigador ni una prueba piloto con encuestados reales."
    ),
)


SURVEY_IMPORT_EVIDENCE = Evidence(
    fuente="Archivo CSV o filas estructuradas entregadas por la WEBAPP",
    metodo=(
        "Lectura tabular, eliminacion de columnas personales comunes,"
        " normalizacion de campos y hash SHA-256 para idempotencia"
    ),
    confianza=75,
    limitaciones=(
        "La calidad depende de que las columnas del formulario correspondan"
        " al cuestionario usado y de que no se incluyan datos personales en"
        " respuestas abiertas."
    ),
)


SURVEY_ANALYSIS_EVIDENCE = Evidence(
    fuente="Respuestas anonimizadas importadas por MIE",
    metodo=(
        "Conteo de frecuencias, resumen numerico, terminos frecuentes en"
        " preguntas abiertas y correlacion Pearson cuando hay datos suficientes"
    ),
    confianza=70,
    limitaciones=(
        "Describe respuestas recolectadas; no corrige sesgos de muestreo ni"
        " reemplaza la interpretacion metodologica final."
    ),
)


SAMPLING_METHOD_EVIDENCE = Evidence(
    fuente="Catalogo metodologico MIE de tecnicas de muestreo",
    metodo=(
        "Simulacion parametrica de la tecnica elegida (aleatorio simple,"
        " sistematico, estratificado, conglomerados) o descripcion del"
        " procedimiento cuando la tecnica es no probabilistica"
    ),
    confianza=80,
    limitaciones=(
        "Simula la logica de seleccion con los parametros dados; no"
        " reemplaza el marco muestral real ni corrige un mal diseño de"
        " estudio."
    ),
)


NON_PROBABILISTIC_EVIDENCE = Evidence(
    fuente="Definicion metodologica de muestreo no probabilistico",
    metodo="Descripcion del procedimiento de seleccion, sin aleatorizacion",
    confianza=40,
    limitaciones=(
        "Esta tecnica no asigna probabilidad conocida de seleccion a cada"
        " unidad: no permite calcular un margen de error valido ni"
        " generalizar los resultados a la poblacion con la formula de"
        " muestra finita."
    ),
)


CROSSTAB_EVIDENCE = Evidence(
    fuente="Respuestas anonimizadas importadas por MIE",
    metodo=(
        "Tabla de contingencia con chi-cuadrado de independencia, grados de"
        " libertad, p-valor (gamma incompleta regularizada) y Cramer's V"
    ),
    confianza=75,
    limitaciones=(
        "El chi-cuadrado pierde validez si hay celdas con frecuencia"
        " esperada menor a 5 o si la muestra es demasiado chica; una"
        " asociacion significativa no implica causalidad."
    ),
)


PRACTICE_DATASET_EVIDENCE = Evidence(
    fuente="Datos sinteticos generados por MIE con fines docentes",
    metodo=(
        "Generacion aleatoria parametrizada (semilla reproducible) que"
        " imita, a proposito, una recoleccion metodologicamente mala"
        " (muestreo por conveniencia, alta dispersion, sesgo de canal) y"
        " una buena (tamano de muestra calculado, baja dispersion)"
    ),
    confianza=100,
    limitaciones=(
        "Son datos ficticios para practicar: no describen un mercado real"
        " y no deben citarse como evidencia de un estudio."
    ),
)


COMPETITION_EVIDENCE = Evidence(
    fuente="Perfiles de competidores ingresados por la WEBAPP o el usuario",
    metodo=(
        "Matriz comparativa por precio, accesibilidad, confianza, canales y"
        " diferenciacion, con puntajes deterministas por criterio"
    ),
    confianza=65,
    limitaciones=(
        "No descubre competidores automaticamente; la calidad depende de que"
        " la WEBAPP entregue competidores reales y fuentes verificables."
    ),
)


QUALITY_SEAL_EVIDENCE = Evidence(
    fuente="Reglas internas MIE de calidad metodologica",
    metodo=(
        "Score 0-100 calculado con confianza de evidencias, balance de soporte"
        " y checks metodologicos minimos del estudio"
    ),
    confianza=80,
    limitaciones=(
        "El sello detecta solidez metodologica; no garantiza exito comercial"
        " ni reemplaza la revision del tutor o tribunal."
    ),
)


DIGITAL_SIGNALS_EVIDENCE = Evidence(
    fuente="Senales digitales entregadas por la WEBAPP desde fuentes permitidas",
    metodo=(
        "Normalizacion por metrica, ajuste por fiabilidad declarada y lectura"
        " agregada por tipo de fuente"
    ),
    confianza=60,
    limitaciones=(
        "MIE no hace scraping en esta etapa; solo analiza senales capturadas"
        " legalmente y con metodo declarado por la WEBAPP."
    ),
)


SIMULATION_EVIDENCE = Evidence(
    fuente="Supuestos de simulacion ingresados por la WEBAPP o el usuario",
    metodo=(
        "Monte Carlo con distribuciones triangulares; resultados reportados"
        " como percentiles p5, p50 y p95"
    ),
    confianza=70,
    limitaciones=(
        "La simulacion explora incertidumbre de supuestos; no predice el futuro"
        " ni corrige supuestos mal definidos."
    ),
)


REPORT_EVIDENCE = Evidence(
    fuente="Resultados trazables generados por los modulos de MIE",
    metodo=(
        "Ensamblado deterministico de secciones academicas: poblacion,"
        " metodologia, resultados, limitaciones, conclusiones y fuentes"
    ),
    confianza=75,
    limitaciones=(
        "Entrega un borrador academico editable; la WEBAPP, el estudiante o"
        " el tutor deben revisar estilo, normas de cita y redaccion final."
    ),
)


class SurveyError(Exception):
    """Error de encuesta con mensaje apto para la API."""


class GeoQuery(BaseModel):
    code: str | None = None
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


class PopulationMapRequest(BaseModel):
    geo: GeoQuery
    census: str = "cpv2024"
    filters: list[SegmentFilter] = []


class CensusAggregateRequest(BaseModel):
    year: int = 2024
    table: str = "personas"
    geo_level: str = "municipal"
    geo: GeoQuery | None = None
    variable: str | None = None
    aggregation: str = "conteo"
    category: int | float | str | None = None
    filters: list[SegmentFilter] = []
    ranking: bool = True
    include_map: bool = False
    classification: str = "quantiles"


class CensusMapRequest(BaseModel):
    year: int = 2024
    table: str = "personas"
    geo: GeoQuery
    geo_level: str = "municipal"
    variable: str | None = None
    aggregation: str = "conteo"
    category: int | float | str | None = None
    filters: list[SegmentFilter] = []
    classification: str = "quantiles"


class CensusAcademicSummaryRequest(BaseModel):
    title: str | None = None
    result: dict[str, Any] | None = None
    aggregate: CensusAggregateRequest | None = None


class CensusTimeSeriesRequest(BaseModel):
    years: list[int] = Field(default=[1976, 1992, 2001, 2012, 2024], min_length=2)
    table: str = "personas"
    variable: str = Field(min_length=1)
    geo_level: str = "departamental"
    geo: GeoQuery | None = None


class VisualSnapshotRequest(BaseModel):
    geo: GeoQuery
    census: str = "cpv2024"
    filters: list[SegmentFilter] = []
    top_n: int = Field(default=7, ge=1, le=25)


class MarketAssumptions(BaseModel):
    average_ticket: float = Field(gt=0)
    purchase_frequency_per_year: float = Field(gt=0)
    serviceable_share: float = Field(gt=0, le=1)


class MarketScenario(BaseModel):
    name: str
    capture_rate: float = Field(ge=0, le=1)
    average_ticket: float | None = Field(default=None, gt=0)
    purchase_frequency_per_year: float | None = Field(default=None, gt=0)
    serviceable_share: float | None = Field(default=None, gt=0, le=1)


class TamSamSomRequest(BaseModel):
    geo: GeoQuery
    census: str = "cpv2024"
    currency: str = "BOB"
    filters: list[SegmentFilter] = []
    assumptions: MarketAssumptions
    scenarios: list[MarketScenario] = Field(min_length=3, max_length=3)


class SurveySampleSizeRequest(BaseModel):
    geo: GeoQuery
    census: str = "cpv2024"
    filters: list[SegmentFilter] = []
    confidence_level: float = Field(default=0.95, gt=0, lt=1)
    margin_error: float = Field(default=0.05, gt=0, lt=1)
    expected_proportion: float = Field(default=0.5, gt=0, lt=1)
    expected_response_rate: float = Field(default=0.7, gt=0, le=1)


class SurveyGenerateRequest(SurveySampleSizeRequest):
    objective: str = Field(min_length=5)
    business_idea: str | None = Field(default=None, min_length=3)
    include_open_questions: bool = True


class PopulationDefinition(BaseModel):
    name: str = Field(min_length=1)
    role: str | None = None
    population_size: int = Field(gt=0)


class SampleSizeQuickRequest(BaseModel):
    population_size: int | None = Field(default=None, gt=0)
    populations: list[PopulationDefinition] = []
    confidence_level: float = Field(default=0.95, gt=0, lt=1)
    margin_error: float = Field(default=0.05, gt=0, lt=1)
    expected_proportion: float = Field(default=0.5, gt=0, lt=1)
    expected_response_rate: float = Field(default=0.7, gt=0, le=1)


class SurveyGenerateQuickRequest(SampleSizeQuickRequest):
    objective: str = Field(min_length=5)
    business_idea: str | None = Field(default=None, min_length=3)
    location_label: str | None = Field(default=None, min_length=2)
    include_open_questions: bool = True
    sensitive_topic: bool = False


class SurveyQuestionDefinition(BaseModel):
    id: str = Field(min_length=1)
    text: str | None = None
    type: str = "single_choice"
    options: list[str] = []
    maps_to: str | None = None


class SurveyImportRequest(BaseModel):
    survey_id: str = Field(default="draft", min_length=1)
    source: str = Field(default="csv", min_length=2)
    csv_text: str | None = Field(default=None, min_length=1)
    rows: list[dict[str, Any]] | None = None
    question_map: dict[str, str] = {}
    questions: list[SurveyQuestionDefinition] = []
    anonymize_fields: list[str] = []
    missing_values: list[str] = [
        "",
        "na",
        "n/a",
        "no responde",
        "prefiero no decir",
    ]


class SurveyAnalyzeRequest(BaseModel):
    survey_id: str = Field(default="draft", min_length=1)
    response_set: dict[str, Any] | None = None
    responses: list[dict[str, Any]] = []
    questions: list[SurveyQuestionDefinition] = []


class SamplingStratum(BaseModel):
    name: str = Field(min_length=1)
    population_share: float = Field(gt=0, le=1)


class SamplingMethodRequest(BaseModel):
    method: str = Field(min_length=2)
    population_size: int = Field(gt=0)
    sample_size: int = Field(gt=0)
    strata: list[SamplingStratum] = []
    cluster_count: int | None = Field(default=None, gt=0)
    random_seed: int | None = None


class CrosstabRequest(SurveyAnalyzeRequest):
    row_question: str = Field(min_length=1)
    column_question: str = Field(min_length=1)


class PracticeDatasetRequest(BaseModel):
    scenario: str = Field(default="mascotas_premium", min_length=2)
    quality: str = Field(default="ambos")
    respondent_count: int = Field(default=40, gt=4, le=2000)
    random_seed: int | None = None


class CompetitorProfile(BaseModel):
    name: str = Field(min_length=2)
    location: str | None = None
    offer: str | None = None
    price_min: float | None = Field(default=None, ge=0)
    price_max: float | None = Field(default=None, ge=0)
    channels: list[str] = []
    strengths: list[str] = []
    weaknesses: list[str] = []
    rating: float | None = Field(default=None, ge=0, le=5)
    review_count: int | None = Field(default=None, ge=0)
    source: str | None = None


class CompetitionRequest(BaseModel):
    category: str = Field(min_length=3)
    geo: GeoQuery | None = None
    target_segment: str | None = None
    target_channels: list[str] = []
    own_offer: CompetitorProfile | None = None
    competitors: list[CompetitorProfile] = Field(min_length=1)
    criteria_weights: dict[str, float] = {}


class DigitalSignalItem(BaseModel):
    source_name: str = Field(min_length=2)
    source_type: str = Field(default="other", min_length=2)
    metric: str = Field(min_length=2)
    value: float = Field(ge=0)
    baseline: float | None = Field(default=None, ge=0)
    direction: str = "positive"
    method: str = Field(min_length=3)
    reliability: int = Field(ge=0, le=100)
    url: str | None = None
    captured_at: str | None = None
    geo_label: str | None = None
    notes: str | None = None


class DigitalSignalsRequest(BaseModel):
    topic: str = Field(min_length=3)
    geo: GeoQuery | None = None
    signals: list[DigitalSignalItem] = Field(min_length=1)
    source_weights: dict[str, float] = {}


class SimulationRange(BaseModel):
    low: float = Field(ge=0)
    expected: float = Field(ge=0)
    high: float = Field(ge=0)


class SimulationRequest(BaseModel):
    study_id: str = Field(default="draft", min_length=1)
    kind: str = "market"
    currency: str = "BOB"
    n_runs: int = Field(default=10000, ge=10000, le=100000)
    seed: int = 42
    target_population: SimulationRange
    annual_spend_per_customer: SimulationRange
    serviceable_share: SimulationRange
    capture_rate: SimulationRange


class ReportRequest(BaseModel):
    study_id: str = Field(default="draft", min_length=1)
    title: str = Field(min_length=5)
    hypothesis: str | None = None
    author_context: str | None = None
    package: dict[str, Any] = Field(default_factory=dict)
    format: str = "markdown"


class ValidationEvidenceItem(BaseModel):
    title: str = Field(min_length=3)
    source_type: str = Field(default="other", min_length=2)
    confidence_score: int = Field(ge=0, le=100)
    supports: bool = True
    weight: float = Field(default=1, gt=0)
    limitations: str | None = None


class ValidationRequest(BaseModel):
    hypothesis: str = Field(min_length=8)
    evidence: list[ValidationEvidenceItem] = Field(min_length=1)
    methodology_checks: dict[str, bool] = {}
    minimum_quality_score: int = Field(default=70, ge=0, le=100)


def _check_census(census: str) -> None:
    if census != "cpv2024":
        raise HTTPException(
            status_code=400,
            detail=f"Censo no disponible aún: {census!r}. Disponible: cpv2024.",
        )


def _aggregate_from_request(request: CensusAggregateRequest) -> dict[str, Any]:
    return store().aggregate(
        year=request.year,
        table=request.table,
        geo_level=request.geo_level,
        geo=request.geo.as_dict() if request.geo else None,
        variable=request.variable,
        aggregation=request.aggregation,
        category=request.category,
        filters=[census_filter.as_dict() for census_filter in request.filters],
        ranking=request.ranking,
        include_map=request.include_map,
        classification=request.classification,
    )


def _markdown_table(rows: list[dict[str, Any]], limit: int = 8) -> str:
    if not rows:
        return "| Unidad | Valor |\n|---|---:|"
    visible = rows[:limit]
    lines = ["| Unidad | Valor | Registros |", "|---|---:|---:|"]
    for row in visible:
        lines.append(
            f"| {row.get('label', row.get('code', 'Unidad'))} |"
            f" {row.get('value', '')} | {row.get('records', '')} |"
        )
    return "\n".join(lines)


def _census_academic_summary(
    result: dict[str, Any], title: str | None
) -> dict[str, Any]:
    rows = result.get("rows") or result.get("ranking") or []
    first = rows[0] if rows else {}
    variable = result.get("variable") or {}
    variable_label = variable.get("label") or "la variable censal seleccionada"
    aggregation = result.get("aggregation", "agregacion")
    scope = result.get("scope", {}).get("label", "Bolivia")
    heading = title or f"Resultado censal: {variable_label}"
    top_label = first.get("label", "la unidad con mayor valor")
    top_value = first.get("value", "sin valor")
    paragraph = (
        f"Para {scope}, el CPV-2024 permite analizar {variable_label.lower()} "
        f"mediante {aggregation}. En el resultado tabular, {top_label} presenta "
        f"el valor principal observado ({top_value}), calculado directamente "
        "sobre microdatos censales locales y no como estimacion generativa."
    )
    method = (
        "El calculo agrupa registros censales por el nivel geografico solicitado, "
        "aplica filtros declarados y devuelve ranking, metadatos, fuente y "
        "limitaciones para que la WEBAPP pueda justificar la cifra en un documento."
    )
    citation = (
        "Instituto Nacional de Estadistica de Bolivia, Censo de Poblacion y "
        "Vivienda 2024; microdatos en formato Parquet distribuidos por "
        "censosbo/Lab TecnoSocial."
    )
    limitations = result.get("limitations") or [
        "El censo mide caracteristicas poblacionales; no mide demanda ni intencion de compra."
    ]
    ready_block = (
        f"### {heading}\n\n{paragraph}\n\n"
        f"{_markdown_table(rows)}\n\n"
        f"**Interpretacion metodologica.** {method}\n\n"
        f"**Fuente sugerida.** {citation}\n\n"
        f"**Limitaciones.** {' '.join(limitations)}"
    )
    return {
        "summary_type": "census_academic_summary",
        "title": heading,
        "paragraph": paragraph,
        "markdown_table": _markdown_table(rows),
        "methodological_interpretation": method,
        "suggested_citation": citation,
        "limitations": limitations,
        "ready_block": ready_block,
    }


def _geo_result(unit: GeoUnit) -> dict[str, Any]:
    return {
        "code": unit.code,
        "department": unit.nombre_dep,
        "province": unit.nombre_prov,
        "municipality": unit.nombre_mun,
        "label": unit.label,
    }


def _density_layer(layer: dict[str, Any]) -> dict[str, Any]:
    areas = shape_store().areas_km2(item["code"] for item in layer["items"])
    items = []
    for item in layer["items"]:
        population = item["value"]
        area = areas.get(item["code"])
        density = population / area if area else None
        items.append(
            {
                **item,
                "population": population,
                "area_km2": round(area, 3) if area else None,
                "density_per_km2": round(density, 3)
                if density is not None
                else None,
                "value": round(density, 3) if density is not None else 0,
            }
        )

    max_density = max((item["value"] for item in items), default=0)
    items = sorted(items, key=lambda item: (-item["value"], item["municipality"]))
    for rank, item in enumerate(items, start=1):
        item["rank"] = rank
        item["intensity"] = (
            round(item["value"] / max_density, 6) if max_density else 0
        )

    metric = (
        "segment_density_per_km2"
        if layer["metric"] == "segment_size"
        else "population_density_per_km2"
    )
    return {
        **layer,
        "metric": metric,
        "total_population": layer["total"],
        "max_value": max_density,
        "items": items,
        "encoding": {
            **layer["encoding"],
            "value_field": "density_per_km2",
            "area_field": "area_km2",
            "population_field": "population",
        },
        "legend": {
            "min": 0,
            "max": round(max_density, 3),
            "unit": "habitantes por km2",
            "method": "poblacion dividida entre area aproximada del poligono",
        },
    }


def _department_scope(unit: GeoUnit) -> GeoUnit:
    return GeoUnit(unit.idep, unit.nombre_dep)


def _find_item(layer: dict[str, Any], code: str) -> dict[str, Any] | None:
    return next((item for item in layer["items"] if item["code"] == code), None)


def _top_items(layer: dict[str, Any], top_n: int) -> list[dict[str, Any]]:
    return layer["items"][:top_n]


def _geometry_summary(layer: dict[str, Any]) -> dict[str, Any]:
    areas = shape_store().areas_km2(item["code"] for item in layer["items"])
    missing = [
        {
            "code": item["code"],
            "municipality": item["municipality"],
            "province": item["province"],
            "population": item["value"],
            "shape_url": item["shape_url"],
        }
        for item in layer["items"]
        if item["code"] not in areas
    ]
    return {
        "available": len(layer["items"]) - len(missing),
        "missing": len(missing),
        "missing_items": missing,
        "coverage_status": "complete" if not missing else "partial",
    }


def _visual_snapshot(
    unit: GeoUnit,
    filters: list[dict[str, Any]],
    top_n: int,
) -> dict[str, Any]:
    scope = _department_scope(unit)
    funnel = store().segment(unit, filters)
    population_layer = store().population_map_layer(scope, [])
    segment_layer = store().population_map_layer(scope, filters)
    density_layer = _density_layer(population_layer)

    selected_population = _find_item(population_layer, unit.code)
    selected_segment = _find_item(segment_layer, unit.code)
    selected_density = _find_item(density_layer, unit.code)
    base_population = funnel[0]["conteo"]
    segment_size = funnel[-1]["conteo"]
    segment_share = round(segment_size / base_population, 6) if base_population else 0

    return {
        "package_type": "visual_market_snapshot",
        "geo": _geo_result(unit),
        "scope": _geo_result(scope),
        "headline": {
            "title": f"Resumen visual de mercado: {unit.label}",
            "base_population": base_population,
            "segment_size": segment_size,
            "segment_share": segment_share,
            "density_per_km2": selected_density["density_per_km2"]
            if selected_density
            else None,
        },
        "selected_municipality": {
            "population": selected_population,
            "segment": selected_segment,
            "density": selected_density,
        },
        "funnel": funnel,
        "rankings": {
            "population_top": _top_items(population_layer, top_n),
            "segment_top": _top_items(segment_layer, top_n),
            "density_top": _top_items(density_layer, top_n),
        },
        "visuals": {
            "population_map": population_layer,
            "segment_map": segment_layer,
            "density_map": density_layer,
        },
        "geometry": _geometry_summary(population_layer),
        "export_hints": {
            "intended_consumer": "WEBAPP",
            "map_join_key": "code",
            "shape_url_field": "shape_url",
            "recommended_cards": [
                "base_population",
                "segment_size",
                "segment_share",
                "density_per_km2",
            ],
        },
    }


def _market_amount(value: float) -> float:
    return round(value, 2)


def _scenario_assumptions(
    base: MarketAssumptions, scenario: MarketScenario
) -> dict[str, float]:
    average_ticket = (
        scenario.average_ticket
        if scenario.average_ticket is not None
        else base.average_ticket
    )
    purchase_frequency = (
        scenario.purchase_frequency_per_year
        if scenario.purchase_frequency_per_year is not None
        else base.purchase_frequency_per_year
    )
    serviceable_share = (
        scenario.serviceable_share
        if scenario.serviceable_share is not None
        else base.serviceable_share
    )
    return {
        "average_ticket": average_ticket,
        "purchase_frequency_per_year": purchase_frequency,
        "serviceable_share": serviceable_share,
        "capture_rate": scenario.capture_rate,
        "annual_spend_per_customer": _market_amount(
            average_ticket * purchase_frequency
        ),
    }


def _tam_sam_som(
    unit: GeoUnit,
    filters: list[dict[str, Any]],
    assumptions: MarketAssumptions,
    scenarios: list[MarketScenario],
    currency: str,
) -> dict[str, Any]:
    funnel = store().segment(unit, filters)
    base_population = funnel[0]["conteo"]
    segment_size = funnel[-1]["conteo"]
    scenario_results = []
    for scenario in scenarios:
        values = _scenario_assumptions(assumptions, scenario)
        tam_value = segment_size * values["annual_spend_per_customer"]
        sam_value = tam_value * values["serviceable_share"]
        som_value = sam_value * values["capture_rate"]
        scenario_results.append(
            {
                "name": scenario.name,
                "assumptions": values,
                "tam": {
                    "people": segment_size,
                    "annual_value": _market_amount(tam_value),
                    "formula": (
                        "segment_size * average_ticket"
                        " * purchase_frequency_per_year"
                    ),
                },
                "sam": {
                    "people_basis": segment_size,
                    "serviceable_share": values["serviceable_share"],
                    "annual_value": _market_amount(sam_value),
                    "formula": "tam.annual_value * serviceable_share",
                },
                "som": {
                    "capture_rate": values["capture_rate"],
                    "annual_value": _market_amount(som_value),
                    "formula": "sam.annual_value * capture_rate",
                },
            }
        )

    return {
        "market_type": "tam_sam_som",
        "geo": _geo_result(unit),
        "currency": currency.upper(),
        "base_population": base_population,
        "segment_size": segment_size,
        "segment_share": round(segment_size / base_population, 6)
        if base_population
        else 0,
        "funnel": funnel,
        "scenario_count": len(scenario_results),
        "scenarios": scenario_results,
        "notes": [
            "TAM/SAM/SOM es una estimacion comercial sobre el segmento censal.",
            "El censo aporta poblacion; precio, frecuencia y captura son supuestos.",
        ],
    }


def _z_score(confidence_level: float) -> float:
    z_scores = {
        0.90: 1.645,
        0.95: 1.960,
        0.99: 2.576,
    }
    key = round(confidence_level, 2)
    if key not in z_scores:
        raise SurveyError(
            "Nivel de confianza no soportado aun."
            " Usa 0.90, 0.95 o 0.99."
        )
    return z_scores[key]


def _sample_size_formula(
    target_population: int,
    confidence_level: float,
    margin_error: float,
    expected_proportion: float,
    expected_response_rate: float,
) -> dict[str, Any]:
    """Formula de muestra finita e infinita, sin depender del censo (reusa `_z_score`).

    Calcula ambas a proposito: la diferencia entre poblacion finita e infinita
    casi siempre es chica, y la justificacion de cual usar importa mas que el
    umbral exacto de algun autor (docs/07-aula-docencia.md).
    """
    z_score = _z_score(confidence_level)
    infinite_sample = (
        (z_score**2) * expected_proportion * (1 - expected_proportion) / (margin_error**2)
    )
    infinite_population_estimate = math.ceil(infinite_sample)
    if target_population == 0:
        completed_responses = 0
        raw_sample_size = 0.0
    else:
        raw_sample_size = (
            target_population
            * infinite_sample
            / (infinite_sample + target_population - 1)
        )
        completed_responses = math.ceil(raw_sample_size)

    invitations_required = (
        math.ceil(completed_responses / expected_response_rate)
        if completed_responses
        else 0
    )

    if infinite_population_estimate:
        pct_difference = round(
            abs(infinite_population_estimate - completed_responses)
            / infinite_population_estimate
            * 100,
            1,
        )
    else:
        pct_difference = 0.0
    if pct_difference <= 5:
        comparison_note = (
            f"Poblacion finita ({completed_responses}) y poblacion infinita"
            f" ({infinite_population_estimate}) dan un resultado casi identico"
            f" (diferencia de {pct_difference}%): no importa tanto cual elijas,"
            " lo que te van a pedir es que justifiques tu eleccion, no que"
            " adivines el umbral exacto de un autor."
        )
    else:
        comparison_note = (
            f"Poblacion finita ({completed_responses}) y poblacion infinita"
            f" ({infinite_population_estimate}) difieren bastante"
            f" ({pct_difference}%): con una poblacion tan chica, usar la formula"
            " finita es la eleccion correcta -- te ahorra encuestas innecesarias."
        )

    return {
        "z_score": z_score,
        "completed_responses": completed_responses,
        "invitations_required": invitations_required,
        "raw_sample_size": round(raw_sample_size, 3),
        "infinite_population_estimate": infinite_population_estimate,
        "comparison_note": comparison_note,
    }


def _survey_sample_size(
    unit: GeoUnit,
    filters: list[dict[str, Any]],
    confidence_level: float,
    margin_error: float,
    expected_proportion: float,
    expected_response_rate: float,
) -> dict[str, Any]:
    funnel = store().segment(unit, filters)
    target_population = funnel[-1]["conteo"]
    formula = _sample_size_formula(
        target_population,
        confidence_level,
        margin_error,
        expected_proportion,
        expected_response_rate,
    )
    return {
        "survey_type": "sample_size",
        "geo": _geo_result(unit),
        "base_population": funnel[0]["conteo"],
        "target_population": target_population,
        "funnel": funnel,
        "parameters": {
            "confidence_level": confidence_level,
            "z_score": formula["z_score"],
            "margin_error": margin_error,
            "expected_proportion": expected_proportion,
            "expected_response_rate": expected_response_rate,
        },
        "sample": {
            "completed_responses_required": formula["completed_responses"],
            "invitations_required": formula["invitations_required"],
            "raw_sample_size": formula["raw_sample_size"],
            "infinite_population_estimate": formula["infinite_population_estimate"],
            "comparison_note": formula["comparison_note"],
        },
        "formula": {
            "infinite_population": "z^2 * p * (1-p) / e^2",
            "finite_population": "N * n0 / (n0 + N - 1)",
            "invitation_adjustment": "ceil(completed_responses / response_rate)",
        },
        "notes": [
            "El tamano de muestra se calcula sobre el segmento filtrado.",
            "Usar p=0.5 es conservador cuando aun no se conoce la proporcion esperada.",
        ],
    }


POPULATION_COUNT_GUIDANCE = {
    1: (
        "Un solo grupo alcanza cuando quien usa el producto o servicio es tambien"
        " quien decide comprarlo (ej.: alguien que compra ropa deportiva para si"
        " mismo)."
    ),
    2: (
        "Dos grupos hacen falta cuando quien usa el producto no es quien decide o"
        " paga la compra (ej.: tenis ortopedicos para ninos -- los ninos los usan,"
        " pero los padres deciden, pagan y eligen donde comprarlos). Cada grupo"
        " necesita su propia muestra y su propia boleta, no se mezclan."
    ),
    3: (
        "Tres grupos o mas aparecen cuando el mismo producto llega al mercado por"
        " canales distintos con logicas de compra distintas (ej.: se vende a la vez"
        " a consumidores finales, a tiendas intermediarias y a empresas). Trata cada"
        " canal como una investigacion separada, con su propia muestra y su propia"
        " boleta."
    ),
}


def _population_count_guidance(count: int) -> str:
    if count in POPULATION_COUNT_GUIDANCE:
        return POPULATION_COUNT_GUIDANCE[count]
    return (
        f"Tienes {count} grupos definidos. Confirma que cada uno responde a una"
        " logica de decision distinta (usuario, comprador, canal, etc.); si dos"
        " grupos deciden igual, probablemente sea el mismo grupo repetido."
    )


def _resolve_populations(
    population_size: int | None, populations: list[PopulationDefinition]
) -> list[PopulationDefinition]:
    if populations:
        return populations
    if population_size:
        return [PopulationDefinition(name="poblacion", population_size=population_size)]
    raise SurveyError("Debes indicar population_size o una lista de populations.")


def _population_sample_result(
    population: PopulationDefinition,
    confidence_level: float,
    margin_error: float,
    expected_proportion: float,
    expected_response_rate: float,
) -> dict[str, Any]:
    formula = _sample_size_formula(
        population.population_size,
        confidence_level,
        margin_error,
        expected_proportion,
        expected_response_rate,
    )
    return {
        "name": population.name,
        "role": population.role,
        "population_size": population.population_size,
        "parameters": {
            "confidence_level": confidence_level,
            "z_score": formula["z_score"],
            "margin_error": margin_error,
            "expected_proportion": expected_proportion,
            "expected_response_rate": expected_response_rate,
        },
        "sample": {
            "completed_responses_required": formula["completed_responses"],
            "invitations_required": formula["invitations_required"],
            "raw_sample_size": formula["raw_sample_size"],
            "infinite_population_estimate": formula["infinite_population_estimate"],
            "comparison_note": formula["comparison_note"],
        },
    }


def _survey_sample_size_quick(request: SampleSizeQuickRequest) -> dict[str, Any]:
    """Mismo calculo que `_survey_sample_size`, sin depender del censo.

    Acepta una o varias poblaciones (`request.populations`): un proyecto puede
    necesitar mas de un grupo objeto de estudio (ej. ninos que usan un producto
    vs padres que lo compran) -- cada grupo tiene su propia muestra.
    """
    populations = _resolve_populations(request.population_size, request.populations)
    results = [
        _population_sample_result(
            population,
            request.confidence_level,
            request.margin_error,
            request.expected_proportion,
            request.expected_response_rate,
        )
        for population in populations
    ]
    return {
        "survey_type": "sample_size_quick",
        "population_count": len(results),
        "results": results,
        "guidance": _population_count_guidance(len(results)),
        "formula": {
            "infinite_population": "z^2 * p * (1-p) / e^2",
            "finite_population": "N * n0 / (n0 + N - 1)",
            "invitation_adjustment": "ceil(completed_responses / response_rate)",
        },
        "notes": [
            "Este calculo no consulta el censo: cada poblacion objetivo la declara"
            " quien pregunta.",
            "Usar p=0.5 es conservador cuando aun no se conoce la proporcion esperada.",
        ],
    }


def _filter_label(census_filter: dict[str, Any]) -> str:
    variable = census_filter.get("variable")
    if "between" in census_filter:
        lower, upper = census_filter["between"]
        return f"{variable} entre {lower} y {upper}"
    if "equals" in census_filter:
        return f"{variable} = {census_filter['equals']}"
    return str(variable)


def _question(
    question_id: str,
    text: str,
    question_type: str,
    *,
    required: bool = True,
    options: list[str] | None = None,
    rationale: str,
    maps_to: str,
) -> dict[str, Any]:
    question = {
        "id": question_id,
        "text": text,
        "type": question_type,
        "required": required,
        "rationale": rationale,
        "maps_to": maps_to,
    }
    if options is not None:
        question["options"] = options
    return question


def _survey_blocks(
    location_label: str,
    objective: str,
    business_idea: str | None,
    include_open_questions: bool,
    sensitive_topic: bool = False,
) -> list[dict[str, Any]]:
    idea = business_idea or objective
    if sensitive_topic:
        need_question = _question(
            "need_frequency",
            f"¿Qué tan comun crees que es, entre las personas que conoces, la"
            f" necesidad relacionada con {objective}?",
            "single_choice",
            options=["Nada comun", "Poco comun", "Algo comun", "Comun", "Muy comun"],
            rationale=(
                "Pregunta indirecta: mide la necesidad percibida en el entorno en"
                " vez de preguntar directamente por la situacion personal del"
                " encuestado -- tecnica recomendada para temas sensibles (imagen,"
                " salud, autoestima, finanzas personales, etc.)."
            ),
            maps_to="need_frequency",
        )
        interest_question = _question(
            "interest_level",
            "¿Qué tan probable crees que es que alguien en tu entorno busque una"
            f" solucion como: {idea}?",
            "scale_1_5",
            options=["1", "2", "3", "4", "5"],
            rationale=(
                "Pregunta indirecta: pide una estimacion sobre 'los demas' en vez"
                " de exponer directamente al encuestado, reduciendo el sesgo de"
                " deseabilidad social en temas delicados."
            ),
            maps_to="purchase_interest",
        )
    else:
        need_question = _question(
            "need_frequency",
            f"¿Con qué frecuencia tienes una necesidad relacionada con {objective}?",
            "single_choice",
            options=[
                "Nunca",
                "Rara vez",
                "A veces",
                "Frecuentemente",
                "Muy frecuentemente",
            ],
            rationale="Aproxima intensidad de necesidad antes de hablar de compra.",
            maps_to="need_frequency",
        )
        interest_question = _question(
            "interest_level",
            f"¿Qué tan interesante te parece una solución como: {idea}?",
            "scale_1_5",
            options=["1", "2", "3", "4", "5"],
            rationale="Mide interes declarado de forma comparable.",
            maps_to="purchase_interest",
        )
    blocks = [
        {
            "id": "screening",
            "title": "Elegibilidad del encuestado",
            "purpose": "Confirmar que la persona pertenece al segmento definido.",
            "questions": [
                _question(
                    "screen_residence",
                    f"¿Resides actualmente en {location_label}?",
                    "single_choice",
                    options=["Si", "No"],
                    rationale="Evita respuestas fuera del territorio estudiado.",
                    maps_to="geo_eligibility",
                ),
                _question(
                    "screen_age",
                    "¿Cuál es tu edad?",
                    "number",
                    rationale="Permite verificar el filtro de edad si aplica.",
                    maps_to="demographic_screening",
                ),
            ],
        },
        {
            "id": "demand",
            "title": "Necesidad e interes",
            "purpose": "Medir si el problema u oportunidad existe en el segmento.",
            "questions": [need_question, interest_question],
        },
        {
            "id": "pricing",
            "title": "Precio y disposicion de pago",
            "purpose": "Explorar si el precio supuesto para TAM/SAM/SOM es razonable.",
            "questions": [
                _question(
                    "willingness_to_pay",
                    "¿Cuánto estarías dispuesto/a a pagar por una oferta de este tipo?",
                    "single_choice",
                    options=[
                        "Nada",
                        "Menos de 50",
                        "50 a 100",
                        "101 a 200",
                        "Mas de 200",
                    ],
                    rationale="Contrasta el ticket supuesto con disposición declarada.",
                    maps_to="price_sensitivity",
                ),
                _question(
                    "purchase_frequency",
                    "¿Cada cuánto comprarías o usarías esta solución si cumple tus expectativas?",
                    "single_choice",
                    options=[
                        "Una vez al año",
                        "Cada semestre",
                        "Cada trimestre",
                        "Cada mes",
                        "Varias veces al mes",
                    ],
                    rationale="Contrasta la frecuencia anual usada en el mercado estimado.",
                    maps_to="purchase_frequency",
                ),
            ],
        },
        {
            "id": "channels",
            "title": "Canales y acceso",
            "purpose": "Identificar cómo llegar al segmento sin asumir canales.",
            "questions": [
                _question(
                    "preferred_channel",
                    "¿Por qué canal preferirías informarte o contratar esta solución?",
                    "multi_choice",
                    options=[
                        "Redes sociales",
                        "Google / buscador",
                        "Recomendacion de conocidos",
                        "WhatsApp",
                        "Punto fisico",
                        "Otro",
                    ],
                    rationale="Apoya decisiones de distribución y comunicación.",
                    maps_to="channel_preference",
                )
            ],
        },
        {
            "id": "competition",
            "title": "Alternativas y competencia",
            "purpose": "Saber si ya existe una alternativa en la mente del usuario.",
            "questions": [
                _question(
                    "current_solution",
                    "¿Actualmente usas alguna alternativa para resolver esta necesidad?",
                    "single_choice",
                    options=["Si", "No", "No estoy seguro/a"],
                    rationale="Distingue mercado nuevo de reemplazo o mejora.",
                    maps_to="current_alternative",
                ),
                _question(
                    "decision_factor",
                    "¿Qué factor pesaría más para elegir una solución de este tipo?",
                    "single_choice",
                    options=[
                        "Precio",
                        "Ubicacion",
                        "Confianza",
                        "Calidad",
                        "Rapidez",
                        "Atencion",
                    ],
                    rationale="Identifica atributos de decisión para propuesta de valor.",
                    maps_to="decision_driver",
                ),
            ],
        },
    ]
    if include_open_questions:
        blocks.append(
            {
                "id": "open_feedback",
                "title": "Comentario abierto",
                "purpose": "Capturar señales que las opciones cerradas no cubren.",
                "questions": [
                    _question(
                        "open_improvement",
                        "¿Qué tendría que ofrecer esta propuesta para que la consideres realmente valiosa?",
                        "open_text",
                        required=False,
                        rationale="Recoge lenguaje del usuario para mejorar la oferta.",
                        maps_to="qualitative_insight",
                    )
                ],
            }
        )
    return blocks


def _survey_generate(
    unit: GeoUnit,
    filters: list[dict[str, Any]],
    request: SurveyGenerateRequest,
) -> dict[str, Any]:
    sample_result = _survey_sample_size(
        unit=unit,
        filters=filters,
        confidence_level=request.confidence_level,
        margin_error=request.margin_error,
        expected_proportion=request.expected_proportion,
        expected_response_rate=request.expected_response_rate,
    )
    blocks = _survey_blocks(
        location_label=unit.nombre_mun or unit.label,
        objective=request.objective,
        business_idea=request.business_idea,
        include_open_questions=request.include_open_questions,
    )
    question_count = sum(len(block["questions"]) for block in blocks)
    return {
        "survey_type": "questionnaire_draft",
        "objective": request.objective,
        "business_idea": request.business_idea,
        "geo": _geo_result(unit),
        "target_segment": {
            "filters": [_filter_label(census_filter) for census_filter in filters],
            "target_population": sample_result["target_population"],
        },
        "sample": sample_result["sample"],
        "sample_parameters": sample_result["parameters"],
        "blocks": blocks,
        "question_count": question_count,
        "export_hints": {
            "intended_consumer": "WEBAPP",
            "editable": True,
            "can_export_to": ["WEBAPP form builder", "Google Forms", "CSV template"],
            "avoid_collecting": [
                "nombres completos",
                "telefonos",
                "documentos de identidad",
            ],
        },
        "analysis_plan": [
            "Cruzar interes declarado con disposicion de pago.",
            "Comparar frecuencia declarada con supuesto de TAM/SAM/SOM.",
            "Identificar canales preferidos para estrategia comercial.",
            "Revisar comentarios abiertos para ajustar propuesta de valor.",
        ],
    }


def _survey_generate_quick(request: SurveyGenerateQuickRequest) -> dict[str, Any]:
    """Igual que `_survey_generate`, sin depender del censo.

    Genera una boleta por cada poblacion declarada (una o varias, ver
    `_resolve_populations`): un estudio con mas de un grupo objeto de estudio
    (ej. ninos que usan un producto vs padres que lo compran) necesita una
    boleta distinta por grupo, no una sola mezclada.
    """
    populations = _resolve_populations(request.population_size, request.populations)
    location_label = request.location_label or "tu zona objetivo"
    export_hints = {
        "intended_consumer": "WEBAPP",
        "editable": True,
        "can_export_to": ["WEBAPP form builder", "Google Forms", "CSV template"],
        "avoid_collecting": ["nombres completos", "telefonos", "documentos de identidad"],
    }
    analysis_plan = [
        "Cruzar interes declarado con disposicion de pago.",
        "Comparar frecuencia declarada con supuesto de TAM/SAM/SOM.",
        "Identificar canales preferidos para estrategia comercial.",
        "Revisar comentarios abiertos para ajustar propuesta de valor.",
    ]

    results = []
    for population in populations:
        sample = _population_sample_result(
            population,
            request.confidence_level,
            request.margin_error,
            request.expected_proportion,
            request.expected_response_rate,
        )
        blocks = _survey_blocks(
            location_label=location_label,
            objective=request.objective,
            business_idea=request.business_idea,
            include_open_questions=request.include_open_questions,
            sensitive_topic=request.sensitive_topic,
        )
        question_count = sum(len(block["questions"]) for block in blocks)
        results.append(
            {
                "name": population.name,
                "role": population.role,
                "population_size": population.population_size,
                "sample": sample["sample"],
                "sample_parameters": sample["parameters"],
                "blocks": blocks,
                "question_count": question_count,
            }
        )

    return {
        "survey_type": "questionnaire_draft_quick",
        "objective": request.objective,
        "business_idea": request.business_idea,
        "location_label": location_label,
        "sensitive_topic": request.sensitive_topic,
        "population_count": len(results),
        "results": results,
        "guidance": _population_count_guidance(len(results)),
        "export_hints": export_hints,
        "analysis_plan": analysis_plan,
    }


PII_COLUMN_PATTERNS = (
    r"(^|_)nombre(s)?($|_)",
    r"(^|_)apellido(s)?($|_)",
    r"correo",
    r"email",
    r"e_mail",
    r"telefono",
    r"celular",
    r"whatsapp",
    r"(^|_)ci($|_)",
    r"cedula",
    r"documento",
    r"direccion",
    r"contacto",
)

OPEN_TEXT_STOPWORDS = {
    "para",
    "pero",
    "como",
    "esta",
    "este",
    "esto",
    "esas",
    "esos",
    "tiene",
    "tener",
    "seria",
    "porque",
    "cuando",
    "donde",
    "solo",
    "todo",
    "todos",
    "todas",
    "algo",
    "mucho",
    "mucha",
    "mas",
    "menos",
}


def _plain_text(value: Any) -> str:
    text = str(value or "").strip().lower()
    normalized = unicodedata.normalize("NFKD", text)
    return "".join(
        character
        for character in normalized
        if not unicodedata.combining(character)
    )


def _slug(value: Any) -> str:
    plain = _plain_text(value)
    slug = re.sub(r"[^a-z0-9]+", "_", plain).strip("_")
    return slug or "respuesta"


def _json_hash(value: Any) -> str:
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _csv_rows(csv_text: str) -> tuple[list[dict[str, Any]], list[str]]:
    reader = csv.DictReader(StringIO(csv_text.lstrip("\ufeff")))
    if not reader.fieldnames:
        raise SurveyError("El CSV no tiene encabezados.")
    rows = [
        {str(key): value for key, value in row.items() if key is not None}
        for row in reader
    ]
    return rows, [str(field) for field in reader.fieldnames]


def _survey_input_rows(
    request: SurveyImportRequest,
) -> tuple[list[dict[str, Any]], list[str], str]:
    has_csv = request.csv_text is not None
    has_rows = request.rows is not None
    if has_csv == has_rows:
        raise SurveyError("Envia csv_text o rows, pero no ambos.")
    if has_csv:
        rows, columns = _csv_rows(request.csv_text or "")
        source_payload = request.csv_text
    else:
        rows = request.rows or []
        columns = sorted({str(key) for row in rows for key in row})
        source_payload = rows
    if not rows:
        raise SurveyError("No hay respuestas para importar.")
    return rows, columns, _json_hash(source_payload)


def _missing_set(values: list[str]) -> set[str]:
    return {_plain_text(value) for value in values}


def _is_missing(value: Any, missing_values: set[str]) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return _plain_text(value) in missing_values
    if isinstance(value, list):
        return not any(not _is_missing(item, missing_values) for item in value)
    return False


def _normalize_answer(value: Any, missing_values: set[str]) -> Any:
    if _is_missing(value, missing_values):
        return None
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, list):
        normalized = [
            _normalize_answer(item, missing_values)
            for item in value
            if not _is_missing(item, missing_values)
        ]
        return normalized or None
    return value


def _column_aliases(question_map: dict[str, str]) -> dict[str, str]:
    aliases: dict[str, str] = {}
    for source, target in question_map.items():
        aliases[str(source)] = target
        aliases[_plain_text(source)] = target
        aliases[_slug(source)] = target
    return aliases


def _canonical_question_id(column: str, aliases: dict[str, str]) -> str:
    return (
        aliases.get(column)
        or aliases.get(_plain_text(column))
        or aliases.get(_slug(column))
        or _slug(column)
    )


def _is_pii_column(column: str, anonymize_fields: list[str]) -> bool:
    plain = _plain_text(column)
    slug = _slug(column)
    manual = {_plain_text(field) for field in anonymize_fields} | {
        _slug(field) for field in anonymize_fields
    }
    if plain in manual or slug in manual:
        return True
    return any(
        re.search(pattern, plain) or re.search(pattern, slug)
        for pattern in PII_COLUMN_PATTERNS
    )


def _question_definitions(
    questions: list[SurveyQuestionDefinition] | list[dict[str, Any]],
) -> list[dict[str, Any]]:
    definitions = []
    for question in questions:
        if isinstance(question, SurveyQuestionDefinition):
            definitions.append(question.model_dump())
        elif isinstance(question, dict) and question.get("id"):
            definitions.append(question)
    return definitions


def _survey_import(request: SurveyImportRequest) -> dict[str, Any]:
    rows, columns, import_hash = _survey_input_rows(request)
    aliases = _column_aliases(request.question_map)
    missing_values = _missing_set(request.missing_values)
    dropped_columns: set[str] = set()
    mapped_columns: dict[str, str] = {}
    responses = []

    for row in rows:
        answers: dict[str, Any] = {}
        for column, raw_value in row.items():
            column_name = str(column).strip()
            if not column_name:
                continue
            if _is_pii_column(column_name, request.anonymize_fields):
                dropped_columns.add(column_name)
                continue
            question_id = _canonical_question_id(column_name, aliases)
            mapped_columns[column_name] = question_id
            answer = _normalize_answer(raw_value, missing_values)
            if answer is not None:
                answers[question_id] = answer
        if answers:
            fingerprint = _json_hash(answers)[:16]
            responses.append(
                {
                    "row_id": f"r{len(responses) + 1:04d}",
                    "fingerprint": fingerprint,
                    "answers": answers,
                }
            )

    if not responses:
        raise SurveyError(
            "Despues de limpiar datos personales y vacios no quedaron respuestas."
        )

    return {
        "survey_type": "response_import",
        "survey_id": request.survey_id,
        "source": request.source,
        "import_hash": import_hash,
        "idempotency_key": f"survey:{request.survey_id}:{import_hash}",
        "rows_received": len(rows),
        "rows_imported": len(responses),
        "columns_received": columns,
        "question_ids": sorted(
            {question_id for row in responses for question_id in row["answers"]}
        ),
        "question_definitions": _question_definitions(request.questions),
        "responses": responses,
        "quality": {
            "empty_rows_skipped": len(rows) - len(responses),
            "pii_columns_removed": sorted(dropped_columns),
            "mapped_columns": mapped_columns,
        },
        "notes": [
            "No se guardan nombres, correos, telefonos ni documentos.",
            "El import_hash permite detectar si la WEBAPP intenta importar el mismo archivo otra vez.",
        ],
    }


def _analysis_rows(
    request: SurveyAnalyzeRequest,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], str]:
    response_set = request.response_set or {}
    payload = response_set.get("result", response_set)
    survey_id = str(payload.get("survey_id") or request.survey_id)
    source_questions = payload.get("question_definitions") or []
    questions = _question_definitions(source_questions) + _question_definitions(
        request.questions
    )
    raw_rows = payload.get("responses") or request.responses
    rows = []
    for row in raw_rows:
        if isinstance(row, dict) and isinstance(row.get("answers"), dict):
            rows.append(row["answers"])
        elif isinstance(row, dict):
            rows.append(row)
    if not rows:
        raise SurveyError("No hay respuestas anonimizadas para analizar.")
    return rows, questions, survey_id


def _as_float(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int | float):
        return float(value)
    if isinstance(value, str):
        text = value.strip().replace(",", ".")
        if re.fullmatch(r"-?\d+(\.\d+)?", text):
            return float(text)
    return None


def _split_multi(value: Any, question_type: str) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    text = str(value).strip()
    if ";" in text:
        return [part.strip() for part in text.split(";") if part.strip()]
    if question_type == "multi_choice" and "," in text:
        return [part.strip() for part in text.split(",") if part.strip()]
    return [text] if text else []


def _infer_question_type(
    question_id: str,
    values: list[Any],
    declared_type: str | None,
) -> str:
    if declared_type:
        return declared_type
    numeric = [_as_float(value) for value in values]
    if values and all(value is not None for value in numeric):
        if all(value is not None and 1 <= value <= 5 for value in numeric):
            return "scale_1_5"
        return "number"
    if any(isinstance(value, list) or ";" in str(value) for value in values):
        return "multi_choice"
    average_length = (
        sum(len(str(value)) for value in values) / len(values) if values else 0
    )
    unique_share = len({str(value) for value in values}) / len(values) if values else 0
    if average_length > 35 and unique_share > 0.6:
        return "open_text"
    if "open" in question_id:
        return "open_text"
    return "single_choice"


def _distribution(values: list[str]) -> list[dict[str, Any]]:
    counts = Counter(values)
    total = sum(counts.values()) or 1
    return [
        {"value": value, "count": count, "share": round(count / total, 4)}
        for value, count in counts.most_common()
    ]


def _top_terms(values: list[Any]) -> list[dict[str, Any]]:
    tokens: list[str] = []
    for value in values:
        text = _plain_text(value)
        tokens.extend(
            token
            for token in re.findall(r"[a-z0-9]{4,}", text)
            if token not in OPEN_TEXT_STOPWORDS
        )
    counts = Counter(tokens)
    return [
        {"term": term, "count": count}
        for term, count in counts.most_common(12)
    ]


def _median(values: list[float]) -> float:
    ordered = sorted(values)
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2


def _mode(values: list[float]) -> float | None:
    if not values:
        return None
    counts = Counter(values)
    max_count = max(counts.values())
    if max_count == 1:
        return None
    return min(value for value, count in counts.items() if count == max_count)


def _stdev(values: list[float]) -> float | None:
    if len(values) < 2:
        return None
    mean = sum(values) / len(values)
    variance = sum((value - mean) ** 2 for value in values) / (len(values) - 1)
    return math.sqrt(variance)


def _decision_reliability(
    average: float, stdev: float | None
) -> tuple[float | None, str, str]:
    """Traduce dispersion en un veredicto util para decidir (precio, demanda, etc.)."""
    if stdev is None or average == 0:
        return None, "no_determinada", (
            "No hay suficiente variacion o datos para evaluar la dispersion."
        )
    cv = round(stdev / abs(average), 3)
    if cv > 0.5:
        return cv, "baja", (
            f"Dispersion alta respecto al promedio (CV={cv}): media, mediana"
            " y moda pueden no coincidir. Antes de usar esta cifra para"
            " decidir (precio, demanda, etc.) revisa la tecnica de muestreo"
            " y el tamano de muestra."
        )
    return cv, "alta", (
        f"Dispersion baja respecto al promedio (CV={cv}): media, mediana y"
        " moda son consistentes entre si y son una base razonable para"
        " tomar una decision."
    )


def _pearson(left: list[float], right: list[float]) -> float | None:
    if len(left) < 3 or len(left) != len(right):
        return None
    left_mean = sum(left) / len(left)
    right_mean = sum(right) / len(right)
    numerator = sum(
        (left_value - left_mean) * (right_value - right_mean)
        for left_value, right_value in zip(left, right, strict=True)
    )
    left_denominator = math.sqrt(
        sum((left_value - left_mean) ** 2 for left_value in left)
    )
    right_denominator = math.sqrt(
        sum((right_value - right_mean) ** 2 for right_value in right)
    )
    denominator = left_denominator * right_denominator
    if denominator == 0:
        return None
    return round(numerator / denominator, 4)


def _question_catalog(questions: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {str(question["id"]): question for question in questions if question.get("id")}


def _analyze_question(
    question_id: str,
    rows: list[dict[str, Any]],
    catalog: dict[str, dict[str, Any]],
) -> tuple[dict[str, Any], dict[int, float]]:
    metadata = catalog.get(question_id, {})
    raw_values = [row.get(question_id) for row in rows]
    values = [value for value in raw_values if value is not None]
    question_type = _infer_question_type(
        question_id,
        values,
        metadata.get("type"),
    )
    base = {
        "id": question_id,
        "text": metadata.get("text"),
        "type": question_type,
        "maps_to": metadata.get("maps_to"),
        "answered_count": len(values),
        "missing_count": len(rows) - len(values),
        "answer_rate": round(len(values) / len(rows), 4) if rows else 0,
    }

    numeric_by_row: dict[int, float] = {}
    if question_type in {"number", "scale_1_5"}:
        numeric_values = []
        for index, value in enumerate(raw_values):
            number = _as_float(value)
            if number is not None:
                numeric_values.append(number)
                numeric_by_row[index] = number
        if numeric_values:
            average = sum(numeric_values) / len(numeric_values)
            stdev_value = _stdev(numeric_values)
            cv, reliability, interpretation = _decision_reliability(
                average, stdev_value
            )
            base["summary"] = {
                "average": round(average, 3),
                "median": round(_median(numeric_values), 3),
                "mode": _mode(numeric_values),
                "stdev": round(stdev_value, 3) if stdev_value is not None else None,
                "min": min(numeric_values),
                "max": max(numeric_values),
                "range": round(max(numeric_values) - min(numeric_values), 3),
                "coefficient_of_variation": cv,
                "decision_reliability": reliability,
                "interpretation": interpretation,
            }
            base["distribution"] = _distribution(
                [str(int(value)) if value.is_integer() else str(value) for value in numeric_values]
            )
        base["invalid_count"] = len(values) - len(numeric_values)
        return base, numeric_by_row

    if question_type == "multi_choice":
        options = [
            option
            for value in values
            for option in _split_multi(value, question_type)
        ]
        base["distribution"] = _distribution(options)
        return base, numeric_by_row

    if question_type == "open_text":
        base["top_terms"] = _top_terms(values)
        base["response_count"] = len(values)
        return base, numeric_by_row

    base["distribution"] = _distribution([str(value).strip() for value in values])
    return base, numeric_by_row


def _numeric_correlations(
    numeric_values: dict[str, dict[int, float]],
) -> list[dict[str, Any]]:
    result = []
    question_ids = sorted(numeric_values)
    for left_index, left_id in enumerate(question_ids):
        for right_id in question_ids[left_index + 1 :]:
            common_rows = sorted(
                set(numeric_values[left_id]) & set(numeric_values[right_id])
            )
            correlation = _pearson(
                [numeric_values[left_id][row] for row in common_rows],
                [numeric_values[right_id][row] for row in common_rows],
            )
            if correlation is not None:
                result.append(
                    {
                        "left": left_id,
                        "right": right_id,
                        "n": len(common_rows),
                        "pearson": correlation,
                    }
                )
    return sorted(result, key=lambda item: abs(item["pearson"]), reverse=True)[:10]


def _key_findings(questions: list[dict[str, Any]]) -> list[str]:
    findings = []
    for question in questions:
        maps_to = question.get("maps_to") or ""
        question_id = question["id"]
        if (
            maps_to == "purchase_interest" or "interest" in question_id
        ) and question.get("summary"):
            findings.append(
                "Interes promedio declarado: "
                f"{question['summary']['average']} / 5."
            )
        if maps_to == "channel_preference" and question.get("distribution"):
            top = question["distribution"][0]
            findings.append(
                "Canal preferido principal: "
                f"{top['value']} ({top['count']} respuestas)."
            )
        if maps_to == "price_sensitivity" and question.get("distribution"):
            top = question["distribution"][0]
            findings.append(
                "Rango de pago mas frecuente: "
                f"{top['value']} ({top['share'] * 100:.1f}%)."
            )
    if not findings:
        findings.append(
            "La encuesta ya tiene distribuciones base; faltan mas respuestas o"
            " metadatos de preguntas para generar hallazgos especificos."
        )
    return findings[:6]


def _survey_analyze(request: SurveyAnalyzeRequest) -> dict[str, Any]:
    rows, questions, survey_id = _analysis_rows(request)
    catalog = _question_catalog(questions)
    question_ids = sorted({question_id for row in rows for question_id in row})
    analyzed_questions = []
    numeric_values: dict[str, dict[int, float]] = {}
    for question_id in question_ids:
        analysis, numeric_by_row = _analyze_question(question_id, rows, catalog)
        analyzed_questions.append(analysis)
        if numeric_by_row:
            numeric_values[question_id] = numeric_by_row

    total_cells = len(rows) * len(question_ids)
    answered_cells = sum(question["answered_count"] for question in analyzed_questions)
    return {
        "survey_type": "response_analysis",
        "survey_id": survey_id,
        "response_count": len(rows),
        "question_count": len(question_ids),
        "completeness": {
            "answered_cells": answered_cells,
            "missing_cells": total_cells - answered_cells,
            "answer_rate": round(answered_cells / total_cells, 4)
            if total_cells
            else 0,
        },
        "questions": analyzed_questions,
        "correlations": _numeric_correlations(numeric_values),
        "key_findings": _key_findings(analyzed_questions),
        "limitations": [
            "Los resultados describen a quienes respondieron, no necesariamente a todo el mercado.",
            "Si el levantamiento no fue aleatorio, el margen de error calculado antes puede no cumplirse.",
            "Las respuestas abiertas se resumen por terminos frecuentes para evitar republicar texto sensible.",
        ],
    }


SAMPLING_METHODS_CATALOG: list[dict[str, Any]] = [
    {
        "id": "aleatorio_simple",
        "nombre": "Aleatorio simple",
        "tipo": "probabilistico",
        "definicion": (
            "Cada unidad de la poblacion tiene la misma probabilidad de ser"
            " seleccionada; se elige al azar sin ningun criterio adicional."
        ),
        "cuando_usarla": (
            "Cuando existe un marco muestral completo (lista de toda la"
            " poblacion) y esta es razonablemente homogenea para lo que se"
            " quiere medir."
        ),
        "ventajas": [
            "Base teorica mas simple para calcular margen de error.",
            "Sin sesgo de seleccion si el marco muestral es completo.",
        ],
        "riesgos": [
            "Requiere un listado completo de la poblacion, que no siempre existe.",
            "Puede subrepresentar grupos minoritarios por azar si son pequeños.",
        ],
        "error_comun": (
            "Aplicarlo sobre una poblacion muy heterogenea (ej. un"
            " departamento entero) sin estratificar antes: la muestra puede"
            " quedar sin representar segmentos clave del estudio."
        ),
    },
    {
        "id": "sistematico",
        "nombre": "Sistematico",
        "tipo": "probabilistico",
        "definicion": (
            "Se ordena la poblacion, se calcula un intervalo k=N/n, se"
            " elige un arranque aleatorio entre 1 y k, y luego se selecciona"
            " cada k-esima unidad."
        ),
        "cuando_usarla": (
            "Cuando hay una lista ordenada de la poblacion (ej. base de"
            " clientes, padron) y no se sospecha un patron periodico en ese"
            " orden."
        ),
        "ventajas": [
            "Facil de aplicar en campo sin generar numeros aleatorios para cada unidad.",
            "Distribuye la muestra de forma pareja a lo largo de la lista.",
        ],
        "riesgos": [
            "Si la lista tiene un patron periodico oculto, el intervalo k puede coincidir con el y sesgar la muestra.",
        ],
        "error_comun": (
            "Elegir un intervalo k que coincide con un patron periodico de"
            " la lista (ej. listas ordenadas por turno o por dia de la"
            " semana): introduce un sesgo sistematico dificil de detectar."
        ),
    },
    {
        "id": "estratificado",
        "nombre": "Estratificado",
        "tipo": "probabilistico",
        "definicion": (
            "Se divide la poblacion en estratos (grupos internamente"
            " homogeneos, ej. por edad o zona) y se selecciona una muestra"
            " aleatoria dentro de cada estrato, en proporcion a su peso en"
            " la poblacion."
        ),
        "cuando_usarla": (
            "Cuando hay subgrupos claramente distintos entre si que"
            " conviene comparar o representar de forma garantizada (ej."
            " comparar Cochabamba urbano vs rural)."
        ),
        "ventajas": [
            "Garantiza representacion de cada estrato, incluso los pequeños.",
            "Reduce el error estandar frente al aleatorio simple si los estratos son homogeneos.",
        ],
        "riesgos": [
            "Requiere conocer de antemano el peso real de cada estrato en la poblacion.",
            "Mal definidos, los estratos no mejoran nada frente al aleatorio simple.",
        ],
        "error_comun": (
            "Definir los estratos despues de ver resultados preliminares"
            " (para 'acomodar' un hallazgo) en vez de definirlos antes por"
            " el marco teorico: rompe la validez del diseño y del sello de"
            " calidad metodologica."
        ),
    },
    {
        "id": "conglomerados",
        "nombre": "Por conglomerados",
        "tipo": "probabilistico",
        "definicion": (
            "Se divide la poblacion en grupos naturales (conglomerados, ej."
            " manzanas o barrios), se seleccionan algunos conglomerados al"
            " azar y se encuesta a todas o casi todas las unidades dentro"
            " de los conglomerados elegidos."
        ),
        "cuando_usarla": (
            "Cuando no existe un listado individual de la poblacion pero si"
            " de sus grupos naturales, y el costo de dispersar la muestra"
            " geograficamente es alto."
        ),
        "ventajas": [
            "Reduce costos y tiempo de campo frente a visitar unidades dispersas.",
            "No requiere un marco muestral individual, solo de conglomerados.",
        ],
        "riesgos": [
            "Si los conglomerados son muy homogeneos internamente, el error real es mayor al que arroja la formula simple.",
        ],
        "error_comun": (
            "Elegir pocos conglomerados muy homogeneos entre si (ej. un"
            " solo barrio de nivel socioeconomico alto) y generalizar el"
            " resultado a todo el municipio: el error estandar real es"
            " mucho mayor al calculado."
        ),
    },
    {
        "id": "conveniencia",
        "nombre": "Por conveniencia",
        "tipo": "no_probabilistico",
        "definicion": (
            "Se encuesta a quien esta disponible y accesible para el"
            " investigador (ej. la puerta de la propia tienda, contactos"
            " cercanos), sin ningun mecanismo de aleatorizacion."
        ),
        "cuando_usarla": (
            "Solo para exploracion rapida o pilotaje de un cuestionario;"
            " nunca para afirmar cifras de mercado representativas."
        ),
        "ventajas": [
            "Muy rapido y barato de levantar.",
            "Util para probar que un cuestionario se entiende antes de salir a campo en serio.",
        ],
        "riesgos": [
            "No hay forma de saber que tan sesgada esta la muestra.",
            "No permite calcular un margen de error valido.",
        ],
        "error_comun": (
            "Presentar una muestra por conveniencia como si fuera"
            " representativa de todo el mercado, y calcularle un margen de"
            " error formal: ese margen de error no es valido para muestreo"
            " no probabilistico."
        ),
    },
    {
        "id": "cuotas",
        "nombre": "Por cuotas",
        "tipo": "no_probabilistico",
        "definicion": (
            "Se fijan cuotas (cantidades objetivo) por caracteristica"
            " conocida de la poblacion (ej. genero, edad) y el encuestador"
            " completa cada cuota con quien encuentre disponible, sin"
            " aleatorizar dentro de la cuota."
        ),
        "cuando_usarla": (
            "Cuando se quiere que la muestra 'se parezca' a la poblacion en"
            " variables clave, sin tener tiempo o presupuesto para un"
            " diseño probabilistico."
        ),
        "ventajas": [
            "Mas barato y rapido que un diseño probabilistico.",
            "Evita distorsiones evidentes de composicion (ej. solo un genero).",
        ],
        "riesgos": [
            "Dentro de cada cuota la seleccion sigue sin ser aleatoria: puede haber sesgo invisible.",
        ],
        "error_comun": (
            "Tratar los resultados por cuotas como si tuvieran el mismo"
            " sustento estadistico que un muestreo probabilistico, incluido"
            " reportar un 'margen de error' que en rigor no aplica."
        ),
    },
    {
        "id": "juicio_experto",
        "nombre": "Por juicio o experto",
        "tipo": "no_probabilistico",
        "definicion": (
            "Un experto en el tema selecciona deliberadamente a las"
            " unidades que considera mas informativas o representativas,"
            " segun su criterio."
        ),
        "cuando_usarla": (
            "Estudios exploratorios o cualitativos, validacion con actores"
            " clave (ej. entrevistas a duenos de tiendas del rubro), no"
            " para estimar cifras de mercado."
        ),
        "ventajas": [
            "Aprovecha conocimiento experto del contexto.",
            "Util cuando la poblacion de interes es pequeña y especializada.",
        ],
        "riesgos": [
            "Depende totalmente del criterio (y sesgo) del experto que selecciona.",
        ],
        "error_comun": (
            "Usar un puñado de entrevistas por juicio experto como base"
            " para afirmar el tamaño o comportamiento de todo un mercado."
        ),
    },
    {
        "id": "bola_de_nieve",
        "nombre": "Bola de nieve",
        "tipo": "no_probabilistico",
        "definicion": (
            "Los primeros encuestados recomiendan a otros participantes con"
            " caracteristicas similares, y asi la muestra 'crece' por"
            " referencia en cadena."
        ),
        "cuando_usarla": (
            "Poblaciones dificiles de listar o contactar directamente (ej."
            " comunidades muy especificas o de dificil acceso)."
        ),
        "ventajas": [
            "Permite llegar a poblaciones que de otra forma serian casi inaccesibles.",
        ],
        "riesgos": [
            "La muestra queda concentrada en una misma red social: baja diversidad real.",
        ],
        "error_comun": (
            "Extender bola de nieve dentro de un solo circulo social (ej."
            " los mismos amigos y conocidos) y presentarlo como si cubriera"
            " la diversidad del mercado."
        ),
    },
]

_SAMPLING_METHODS_BY_ID = {entry["id"]: entry for entry in SAMPLING_METHODS_CATALOG}


def _sampling_methods_catalog() -> list[dict[str, Any]]:
    return SAMPLING_METHODS_CATALOG


def _stratum_allocation(
    strata: list[SamplingStratum], sample_size: int
) -> list[dict[str, Any]]:
    if not strata:
        raise SurveyError("El muestreo estratificado necesita al menos un estrato.")
    total_share = sum(stratum.population_share for stratum in strata)
    if abs(total_share - 1) > 0.01:
        raise SurveyError(
            "Los population_share de los estratos deben sumar 1"
            f" (suman {round(total_share, 3)})."
        )
    raw = [
        (stratum.name, stratum.population_share, sample_size * stratum.population_share)
        for stratum in strata
    ]
    allocation = [
        {
            "name": name,
            "population_share": share,
            "assigned_sample": math.floor(exact),
            "_remainder": exact - math.floor(exact),
        }
        for name, share, exact in raw
    ]
    assigned = sum(item["assigned_sample"] for item in allocation)
    missing = sample_size - assigned
    allocation.sort(key=lambda item: item["_remainder"], reverse=True)
    for item in allocation[:missing]:
        item["assigned_sample"] += 1
    for item in allocation:
        item.pop("_remainder")
    return allocation


def _simulate_sampling_method(request: SamplingMethodRequest) -> dict[str, Any]:
    method_id = _slug(request.method)
    entry = _SAMPLING_METHODS_BY_ID.get(method_id)
    if entry is None:
        raise SurveyError(
            f"Tecnica de muestreo desconocida: {request.method}. Usa"
            " GET /v1/survey/sampling-methods para ver el catalogo."
        )
    if request.sample_size > request.population_size:
        raise SurveyError("El tamano de muestra no puede superar a la poblacion.")

    rng = random.Random(request.random_seed)
    parameters: dict[str, Any] = {}
    selection: dict[str, Any] = {}
    procedure_steps: list[str] = []
    representativity_warning: str | None = None

    if method_id == "aleatorio_simple":
        chosen = sorted(rng.sample(range(1, request.population_size + 1), request.sample_size))
        parameters = {"population_size": request.population_size, "sample_size": request.sample_size}
        selection = {
            "selected_positions": chosen[:30],
            "truncated": len(chosen) > 30,
            "selected_count": len(chosen),
        }
        procedure_steps = [
            f"Numerar del 1 al {request.population_size} a toda la poblacion (marco muestral)",
            f"Elegir {request.sample_size} numeros al azar, sin repetir, con la misma"
            " probabilidad cada uno",
            f"Encuestar a las {len(chosen)} unidades cuyo numero salio elegido",
        ]
    elif method_id == "sistematico":
        k = max(1, request.population_size // request.sample_size)
        start = rng.randint(1, k)
        positions = [
            start + i * k
            for i in range(request.sample_size)
            if start + i * k <= request.population_size
        ]
        parameters = {"k": k, "start": start}
        selection = {
            "selected_positions": positions[:30],
            "truncated": len(positions) > 30,
            "selected_count": len(positions),
        }
        procedure_steps = [
            f"Calcular intervalo k = N/n = {request.population_size}/{request.sample_size} = {k}",
            f"Elegir arranque aleatorio entre 1 y {k}: sale {start}",
            f"Seleccionar cada k-esima unidad a partir del arranque: {len(positions)} unidades elegidas",
        ]
    elif method_id == "estratificado":
        allocation = _stratum_allocation(request.strata, request.sample_size)
        parameters = {"strata": [s.model_dump() for s in request.strata]}
        selection = {"strata_allocation": allocation}
        procedure_steps = [
            "Confirmar que los estratos cubren el 100% de la poblacion",
            f"Repartir la muestra ({request.sample_size}) proporcionalmente al peso de cada estrato",
        ] + [
            f"Estrato '{item['name']}' ({item['population_share'] * 100:.1f}% de la poblacion):"
            f" {item['assigned_sample']} encuestas"
            for item in allocation
        ]
    elif method_id == "conglomerados":
        cluster_count = request.cluster_count
        if not cluster_count:
            raise SurveyError(
                "El muestreo por conglomerados necesita cluster_count"
                " (numero total de conglomerados disponibles)."
            )
        avg_units_per_cluster = request.population_size / cluster_count
        clusters_needed = max(
            1, math.ceil(request.sample_size / max(avg_units_per_cluster, 1))
        )
        clusters_needed = min(clusters_needed, cluster_count)
        chosen = sorted(rng.sample(range(1, cluster_count + 1), clusters_needed))
        parameters = {
            "cluster_count": cluster_count,
            "avg_units_per_cluster": round(avg_units_per_cluster, 2),
        }
        selection = {"clusters_selected": chosen, "clusters_needed": clusters_needed}
        procedure_steps = [
            f"Estimar unidades promedio por conglomerado: {request.population_size}/{cluster_count}"
            f" = {round(avg_units_per_cluster, 2)}",
            f"Calcular cuantos conglomerados hacen falta para llegar a {request.sample_size}"
            f" unidades: {clusters_needed}",
            f"Elegir al azar {clusters_needed} conglomerados de {cluster_count}: {chosen}",
            "Encuestar a todas (o casi todas) las unidades dentro de cada conglomerado elegido",
        ]
    else:
        representativity_warning = (
            "Esta tecnica no es probabilistica: no se puede calcular un"
            " margen de error estadisticamente valido ni generalizar el"
            " resultado a la poblacion con la formula de muestra finita."
        )
        if method_id == "cuotas":
            if not request.strata:
                raise SurveyError(
                    "El muestreo por cuotas necesita al menos una cuota (usa 'strata')."
                )
            allocation = _stratum_allocation(request.strata, request.sample_size)
            selection = {"quota_allocation": allocation}
            procedure_steps = [
                "Definir cuotas por caracteristica conocida de la poblacion",
            ] + [
                f"Cuota '{item['name']}': completar {item['assigned_sample']} encuestas con quien este disponible"
                for item in allocation
            ]
        elif method_id == "conveniencia":
            procedure_steps = [
                f"Encuestar a las primeras {request.sample_size} personas disponibles y accesibles",
                "No se aplica ningun mecanismo de aleatorizacion",
            ]
        elif method_id == "juicio_experto":
            procedure_steps = [
                f"Un experto en el tema selecciona deliberadamente {request.sample_size} unidades",
                "El criterio de seleccion es la relevancia percibida, no el azar",
            ]
        else:  # bola_de_nieve
            procedure_steps = [
                "Contactar a un pequeño grupo semilla con la caracteristica buscada",
                f"Pedir referidos en cadena hasta llegar a {request.sample_size} participantes",
            ]

    return {
        "method": entry["id"],
        "nombre": entry["nombre"],
        "tipo": entry["tipo"],
        "population_size": request.population_size,
        "sample_size": request.sample_size,
        "parameters": parameters,
        "selection": selection,
        "procedure_steps": procedure_steps,
        "error_comun": entry["error_comun"],
        "representativity_warning": representativity_warning,
        "ficha": {
            "definicion": entry["definicion"],
            "cuando_usarla": entry["cuando_usarla"],
            "ventajas": entry["ventajas"],
            "riesgos": entry["riesgos"],
        },
    }


def _gammainc_lower_reg(a: float, x: float) -> float:
    """P(a, x): gamma incompleta inferior regularizada (serie o fraccion continua)."""
    if x <= 0:
        return 0.0
    if x < a + 1:
        term = 1.0 / a
        total = term
        n = a
        for _ in range(200):
            n += 1
            term *= x / n
            total += term
            if abs(term) < abs(total) * 1e-12:
                break
        return total * math.exp(-x + a * math.log(x) - math.lgamma(a))
    return 1.0 - _gammaincc_continued_fraction(a, x)


def _gammaincc_continued_fraction(a: float, x: float) -> float:
    tiny = 1e-300
    b = x + 1 - a
    c = 1 / tiny
    d = 1 / b
    h = d
    for i in range(1, 200):
        an = -i * (i - a)
        b += 2
        d = an * d + b
        if abs(d) < tiny:
            d = tiny
        c = b + an / c
        if abs(c) < tiny:
            c = tiny
        d = 1 / d
        delta = d * c
        h *= delta
        if abs(delta - 1) < 1e-12:
            break
    return math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def _chi2_sf(chi2: float, dof: int) -> float:
    """p-valor de cola derecha de una chi-cuadrado con `dof` grados de libertad."""
    if chi2 <= 0 or dof <= 0:
        return 1.0
    p_lower = _gammainc_lower_reg(dof / 2, chi2 / 2)
    return max(0.0, min(1.0, 1 - p_lower))


CROSSTAB_COMMON_MISTAKES = [
    "La falacia de 'mayoria + mayoria': si la mayoria respondio X en una pregunta y la"
    " mayoria respondio Y en otra, asumir sin cruzar que 'la mayoria que dijo X tambien"
    " dijo Y' (ej.: la mayoria son mujeres y la mayoria dijo que compraria, no implica"
    " que la mayoria de compradoras sean mujeres comprando para si mismas -- pueden estar"
    " comprando para otra persona).",
    "Interpretar un chi-cuadrado significativo como si probara causalidad (solo describe asociacion).",
    "Ignorar que varias celdas tienen frecuencia esperada menor a 5, lo que invalida la prueba.",
    "Cruzar dos preguntas que miden casi lo mismo y presentarlo como un hallazgo nuevo.",
    "Usar una muestra tan chica que cualquier diferencia parece significativa sin serlo en la practica.",
    "Cruzar variables sin ninguna relacion logica solo porque salio 'significativo' (ej.: raza de"
    " perro y modelo de auto) y construir una estrategia comercial sobre esa correlacion espuria.",
]


def _majority_conjunction_fallacy(
    row_categories: list[str],
    col_categories: list[str],
    row_totals: dict[str, int],
    col_totals: dict[str, int],
    counts: dict[str, dict[str, int]],
    n: int,
) -> str | None:
    """Detecta la falacia de Diego: 'mayoria de fila' + 'mayoria de columna' no implica
    que esa mayoria de fila sea, a su vez, mayoria en esa columna."""
    majority_row = max(row_categories, key=lambda r: row_totals[r])
    majority_col = max(col_categories, key=lambda c: col_totals[c])
    row_share = row_totals[majority_row] / n
    col_share = col_totals[majority_col] / n
    if row_share <= 0.5 or col_share <= 0.5:
        return None
    joint = counts[majority_row][majority_col]
    joint_share_of_row_majority = joint / row_totals[majority_row]
    if joint_share_of_row_majority >= 0.6:
        return None
    return (
        "Ojo con la falacia de 'mayoria + mayoria': la mayoria respondio"
        f" '{majority_row}' en la primera pregunta ({row_share * 100:.0f}%) y la"
        f" mayoria respondio '{majority_col}' en la segunda ({col_share * 100:.0f}%),"
        f" pero solo el {joint_share_of_row_majority * 100:.0f}% de quienes respondieron"
        f" '{majority_row}' tambien respondio '{majority_col}'. Sin cruzar las variables,"
        " asumir que ambas mayorias son el mismo grupo es un error comun (el mismo que"
        " concluir que la mayoria de compradoras compra para si misma solo porque la"
        " mayoria de encuestadas son mujeres)."
    )


def _crosstab_values(
    question_id: str, rows: list[dict[str, Any]]
) -> list[str | None]:
    values: list[str | None] = []
    for row in rows:
        raw = row.get(question_id)
        if raw is None or (isinstance(raw, str) and not raw.strip()):
            values.append(None)
        elif isinstance(raw, list):
            values.append(", ".join(str(item) for item in raw))
        else:
            values.append(str(raw).strip())
    return values


def _survey_crosstab(request: CrosstabRequest) -> dict[str, Any]:
    rows, questions, survey_id = _analysis_rows(request)
    known_ids = {key for row in rows for key in row} | set(_question_catalog(questions))
    if request.row_question not in known_ids:
        raise SurveyError(f"No se encontro la pregunta '{request.row_question}' en las respuestas.")
    if request.column_question not in known_ids:
        raise SurveyError(f"No se encontro la pregunta '{request.column_question}' en las respuestas.")

    row_values = _crosstab_values(request.row_question, rows)
    col_values = _crosstab_values(request.column_question, rows)
    pairs = [
        (r, c)
        for r, c in zip(row_values, col_values, strict=True)
        if r is not None and c is not None
    ]
    if len(pairs) < 5:
        raise SurveyError("Se necesitan al menos 5 respuestas validas en ambas preguntas para cruzar.")

    row_categories = sorted({r for r, _ in pairs})
    col_categories = sorted({c for _, c in pairs})
    counts = {r: {c: 0 for c in col_categories} for r in row_categories}
    for r, c in pairs:
        counts[r][c] += 1

    n = len(pairs)
    row_totals = {r: sum(counts[r].values()) for r in row_categories}
    col_totals = {c: sum(counts[r][c] for r in row_categories) for c in col_categories}

    chi_square = 0.0
    low_expected_cells = 0
    expected_table: dict[str, dict[str, float]] = {}
    for r in row_categories:
        expected_table[r] = {}
        for c in col_categories:
            expected = row_totals[r] * col_totals[c] / n
            expected_table[r][c] = round(expected, 3)
            if expected < 5:
                low_expected_cells += 1
            if expected > 0:
                chi_square += (counts[r][c] - expected) ** 2 / expected

    degrees_of_freedom = (len(row_categories) - 1) * (len(col_categories) - 1)
    p_value = _chi2_sf(chi_square, degrees_of_freedom) if degrees_of_freedom > 0 else 1.0
    min_dim = min(len(row_categories), len(col_categories))
    cramers_v = (
        round(math.sqrt(chi_square / (n * (min_dim - 1))), 4) if min_dim > 1 else None
    )
    significant = p_value < 0.05

    warnings: list[str] = []
    total_cells = len(row_categories) * len(col_categories)
    if total_cells and low_expected_cells / total_cells > 0.2:
        warnings.append(
            f"{low_expected_cells} de {total_cells} celdas tienen frecuencia esperada"
            " menor a 5: el chi-cuadrado pierde validez con una muestra tan chica o"
            " tan repartida."
        )
    if n < 30:
        warnings.append(
            f"Solo hay {n} respuestas validas en el cruce: cualquier diferencia puede"
            " parecer 'significativa' sin serlo en la practica."
        )
    fallacy_warning = _majority_conjunction_fallacy(
        row_categories, col_categories, row_totals, col_totals, counts, n
    )
    if fallacy_warning:
        warnings.append(fallacy_warning)

    interpretation = (
        f"Hay asociacion estadisticamente significativa entre ambas preguntas"
        f" (p={p_value:.4f} < 0.05)."
        if significant
        else f"No hay evidencia suficiente de asociacion entre ambas preguntas"
        f" (p={p_value:.4f} >= 0.05)."
    )

    table = [
        {"category": r, "counts": counts[r], "row_total": row_totals[r]}
        for r in row_categories
    ]

    return {
        "survey_id": survey_id,
        "row_question": request.row_question,
        "column_question": request.column_question,
        "row_categories": row_categories,
        "column_categories": col_categories,
        "table": table,
        "column_totals": col_totals,
        "grand_total": n,
        "expected": expected_table,
        "chi_square": round(chi_square, 4),
        "degrees_of_freedom": degrees_of_freedom,
        "p_value": round(p_value, 4),
        "cramers_v": cramers_v,
        "significant": significant,
        "interpretation": interpretation,
        "warnings": warnings,
        "malas_decisiones_comunes": CROSSTAB_COMMON_MISTAKES,
    }


PRACTICE_SCENARIOS: dict[str, dict[str, Any]] = {
    "mascotas_premium": {
        "nombre": "Comida premium para mascotas en Cochabamba",
        "narrativa": (
            "El mismo caso guia del plan general de MIE: Maria, estudiante"
            " en Cochabamba, investiga si vale la pena lanzar una linea de"
            " comida premium para mascotas."
        ),
        "questions": [
            {
                "id": "precio_similar",
                "text": "Cuanto pagas actualmente por un producto similar (Bs/mes)?",
                "type": "number",
                "maps_to": "price_reference",
            },
            {
                "id": "precio_dispuesto",
                "text": "Cuanto pagarias por esta comida premium para mascotas (Bs/mes)?",
                "type": "number",
                "maps_to": "price_sensitivity",
            },
            {
                "id": "interes_compra",
                "text": "Que tan interesado estarias en comprarla? (1-5)",
                "type": "scale_1_5",
                "maps_to": "purchase_interest",
            },
            {
                "id": "canal_preferido",
                "text": "Donde preferirias comprarla?",
                "type": "single_choice",
                "options": [
                    "Tienda fisica",
                    "Redes sociales",
                    "Marketplace",
                    "Veterinaria",
                    "Recomendacion",
                ],
                "maps_to": "channel_preference",
            },
            {
                "id": "genero",
                "text": "Genero",
                "type": "single_choice",
                "options": ["Mujer", "Hombre"],
            },
            {
                "id": "comentario",
                "text": "Algun comentario adicional?",
                "type": "open_text",
            },
        ],
        "price_reference": {"precio_similar": 45.0, "precio_dispuesto": 60.0},
        "channel_weights_bueno": [0.30, 0.25, 0.20, 0.15, 0.10],
        "channel_weights_malo": [0.85, 0.05, 0.05, 0.03, 0.02],
        "comment_pool": [
            "Me interesa si es realmente natural.",
            "Depende del precio final.",
            "Lo probaria si hay envio a domicilio.",
            "Prefiero ver primero opiniones de otros clientes.",
            "",
        ],
    },
}


def _generate_quality_rows(
    scenario: dict[str, Any], quality: str, respondent_count: int, rng: random.Random
) -> tuple[list[dict[str, Any]], str]:
    options = next(
        q["options"] for q in scenario["questions"] if q["id"] == "canal_preferido"
    )
    genders = next(q["options"] for q in scenario["questions"] if q["id"] == "genero")
    ref = scenario["price_reference"]
    rows: list[dict[str, Any]] = []

    if quality == "bueno":
        procedimiento = (
            "Se calculo el tamano de muestra con la formula de poblacion finita"
            " (ver /v1/survey/sample-size), se aplico muestreo probabilistico"
            " sobre el segmento objetivo y se validaron las respuestas de precio"
            " antes de cerrar la recoleccion."
        )
        weights = scenario["channel_weights_bueno"]
        for _ in range(respondent_count):
            rows.append(
                {
                    "precio_similar": round(
                        max(5.0, rng.gauss(ref["precio_similar"], ref["precio_similar"] * 0.08)), 1
                    ),
                    "precio_dispuesto": round(
                        max(5.0, rng.gauss(ref["precio_dispuesto"], ref["precio_dispuesto"] * 0.08)), 1
                    ),
                    "interes_compra": rng.choices(
                        [2, 3, 4, 5], weights=[0.05, 0.20, 0.40, 0.35]
                    )[0],
                    "canal_preferido": rng.choices(options, weights=weights)[0],
                    "genero": rng.choice(genders),
                    "comentario": rng.choice(scenario["comment_pool"]) or None,
                }
            )
    elif quality == "malo":
        procedimiento = (
            "Se encuesto por conveniencia a las primeras personas disponibles"
            " cerca de un solo punto de venta, sin calcular tamano de muestra ni"
            " definir cuotas por segmento; no se validaron las respuestas de"
            " precio."
        )
        weights = scenario["channel_weights_malo"]
        for _ in range(max(6, min(respondent_count, 14))):
            row = {
                "precio_similar": round(max(1.0, rng.uniform(5, 150)), 1),
                "precio_dispuesto": round(max(1.0, rng.uniform(5, 200)), 1),
                "interes_compra": rng.choice([1, 2, 3, 4, 5]),
                "canal_preferido": rng.choices(options, weights=weights)[0],
                "genero": rng.choices(genders, weights=[0.9, 0.1])[0],
                "comentario": rng.choice(scenario["comment_pool"]) or None,
            }
            if rng.random() < 0.15:
                row["precio_dispuesto"] = None
            if rng.random() < 0.1:
                row["precio_similar"] = None
            rows.append(row)
    else:
        raise SurveyError("quality debe ser 'malo', 'bueno' o 'ambos'.")
    return rows, procedimiento


def _generate_practice_dataset(request: PracticeDatasetRequest) -> dict[str, Any]:
    scenario = PRACTICE_SCENARIOS.get(request.scenario)
    if scenario is None:
        raise SurveyError(
            f"Escenario desconocido: {request.scenario}. Disponibles:"
            f" {', '.join(PRACTICE_SCENARIOS)}"
        )
    if request.quality not in {"malo", "bueno", "ambos"}:
        raise SurveyError("quality debe ser 'malo', 'bueno' o 'ambos'.")
    qualities = ["malo", "bueno"] if request.quality == "ambos" else [request.quality]

    rng = random.Random(request.random_seed)
    questions = scenario["questions"]
    catalog = _question_catalog(_question_definitions(questions))

    datasets: dict[str, Any] = {}
    for quality in qualities:
        rows, procedimiento = _generate_quality_rows(
            scenario, quality, request.respondent_count, rng
        )
        vista_rapida: dict[str, Any] = {}
        for question_id in ("precio_similar", "precio_dispuesto", "interes_compra"):
            analysis, _ = _analyze_question(question_id, rows, catalog)
            vista_rapida[question_id] = analysis.get("summary")
        seed_suffix = request.random_seed if request.random_seed is not None else "auto"
        datasets[quality] = {
            "survey_id": f"practica_{request.scenario}_{quality}_{seed_suffix}",
            "quality": quality,
            "respondent_count": len(rows),
            "responses": rows,
            "procedimiento": procedimiento,
            "vista_rapida": vista_rapida,
        }

    comparacion = None
    if request.quality == "ambos":
        malo_precio = datasets["malo"]["vista_rapida"].get("precio_dispuesto")
        bueno_precio = datasets["bueno"]["vista_rapida"].get("precio_dispuesto")
        if malo_precio and bueno_precio:
            conclusion = (
                "Con la recoleccion mala, el precio sugerido varia demasiado"
                f" (CV={malo_precio.get('coefficient_of_variation')}) y no"
                " deberias fijar un precio con ese numero. Con la recoleccion"
                " buena, media, mediana y moda convergen cerca de Bs"
                f" {bueno_precio.get('median')}: es un precio de lanzamiento"
                " defendible."
            )
        else:
            conclusion = "No hay suficientes datos numericos para comparar."
        comparacion = {
            "precio_dispuesto": {"malo": malo_precio, "bueno": bueno_precio},
            "conclusion": conclusion,
        }

    return {
        "scenario": request.scenario,
        "nombre": scenario["nombre"],
        "narrativa": scenario["narrativa"],
        "questions": questions,
        "datasets": datasets,
        "comparacion": comparacion,
    }


DEFAULT_COMPETITION_WEIGHTS = {
    "price": 0.25,
    "access": 0.20,
    "trust": 0.20,
    "channel_fit": 0.15,
    "differentiation": 0.20,
}


QUALITY_RULE_LABELS = {
    "has_census_segment": "Segmento censal definido",
    "has_market_sizing": "TAM/SAM/SOM calculado",
    "has_survey_sample": "Tamano de muestra calculado",
    "has_survey_analysis": "Respuestas de encuesta analizadas",
    "has_competition_matrix": "Competencia comparada",
    "has_simulation": "Simulacion Monte Carlo ejecutada",
    "has_traceability": "Resultados con trace y evidence",
    "no_personal_data": "Sin datos personales en respuestas",
}


def _bounded_score(value: float) -> int:
    return round(max(0, min(100, value)))


def _price_midpoint(profile: CompetitorProfile) -> float | None:
    if profile.price_min is None and profile.price_max is None:
        return None
    if profile.price_min is None:
        return profile.price_max
    if profile.price_max is None:
        return profile.price_min
    return (profile.price_min + profile.price_max) / 2


def _competition_weights(overrides: dict[str, float]) -> dict[str, float]:
    weights = DEFAULT_COMPETITION_WEIGHTS | {
        key: value
        for key, value in overrides.items()
        if key in DEFAULT_COMPETITION_WEIGHTS and value > 0
    }
    total = sum(weights.values())
    return {key: value / total for key, value in weights.items()}


def _trust_score(profile: CompetitorProfile) -> int:
    if profile.rating is None:
        source_bonus = 10 if profile.source else 0
        return 45 + source_bonus
    review_bonus = min(profile.review_count or 0, 100) / 100 * 25
    return _bounded_score((profile.rating / 5) * 75 + review_bonus)


def _access_score(profile: CompetitorProfile) -> int:
    location_bonus = 25 if profile.location else 0
    channel_bonus = min(len(profile.channels), 4) * 15
    source_bonus = 5 if profile.source else 0
    return _bounded_score(35 + location_bonus + channel_bonus + source_bonus)


def _channel_fit_score(
    profile: CompetitorProfile,
    target_channels: list[str],
) -> int:
    if not profile.channels:
        return 35
    if not target_channels:
        return _bounded_score(45 + min(len(profile.channels), 4) * 12)
    profile_channels = {_plain_text(channel) for channel in profile.channels}
    target = {_plain_text(channel) for channel in target_channels}
    overlap = len(profile_channels & target)
    return _bounded_score(35 + (overlap / len(target)) * 65)


def _differentiation_score(profile: CompetitorProfile) -> int:
    strength_score = min(len(profile.strengths), 5) * 12
    weakness_penalty = min(len(profile.weaknesses), 5) * 6
    offer_bonus = 8 if profile.offer else 0
    return _bounded_score(45 + strength_score + offer_bonus - weakness_penalty)


def _price_score(
    profile: CompetitorProfile,
    all_prices: list[float],
) -> int:
    midpoint = _price_midpoint(profile)
    if midpoint is None or not all_prices:
        return 50
    min_price = min(all_prices)
    max_price = max(all_prices)
    if max_price == min_price:
        return 80
    return _bounded_score(100 - ((midpoint - min_price) / (max_price - min_price)) * 70)


def _profile_payload(profile: CompetitorProfile) -> dict[str, Any]:
    return profile.model_dump(exclude_none=True)


def _score_competitor(
    profile: CompetitorProfile,
    all_prices: list[float],
    target_channels: list[str],
    weights: dict[str, float],
) -> dict[str, Any]:
    criteria = {
        "price": _price_score(profile, all_prices),
        "access": _access_score(profile),
        "trust": _trust_score(profile),
        "channel_fit": _channel_fit_score(profile, target_channels),
        "differentiation": _differentiation_score(profile),
    }
    total = _bounded_score(
        sum(criteria[key] * weights[key] for key in DEFAULT_COMPETITION_WEIGHTS)
    )
    return {
        "name": profile.name,
        "profile": _profile_payload(profile),
        "criteria": criteria,
        "weighted_score": total,
        "price_midpoint": _price_midpoint(profile),
        "evidence_level": "verifiable" if profile.source else "declared",
    }


def _common_items(
    profiles: list[CompetitorProfile],
    field_name: str,
) -> list[dict[str, Any]]:
    counts = Counter(
        _plain_text(item)
        for profile in profiles
        for item in getattr(profile, field_name)
        if _plain_text(item)
    )
    return [
        {"item": item, "count": count}
        for item, count in counts.most_common(8)
    ]


def _competition_opportunities(
    request: CompetitionRequest,
    matrix: list[dict[str, Any]],
) -> list[str]:
    opportunities = []
    profiles = request.competitors
    common_weaknesses = _common_items(profiles, "weaknesses")
    if common_weaknesses:
        top = common_weaknesses[0]
        opportunities.append(
            "Diferenciar la propuesta atacando la debilidad repetida: "
            f"{top['item']} ({top['count']} competidores)."
        )
    target_channels = {_plain_text(channel) for channel in request.target_channels}
    competitor_channels = {
        _plain_text(channel)
        for profile in profiles
        for channel in profile.channels
    }
    missing_channels = sorted(channel for channel in target_channels - competitor_channels)
    if missing_channels:
        opportunities.append(
            "Explorar canales poco cubiertos por competidores: "
            + ", ".join(missing_channels)
            + "."
        )
    if request.own_offer:
        own_score = next(
            (
                item["weighted_score"]
                for item in matrix
                if item["name"] == request.own_offer.name
            ),
            None,
        )
        best_competitor = max(
            (item for item in matrix if item["name"] != request.own_offer.name),
            key=lambda item: item["weighted_score"],
            default=None,
        )
        if own_score is not None and best_competitor:
            delta = own_score - best_competitor["weighted_score"]
            if delta >= 0:
                opportunities.append(
                    "La oferta propia queda competitiva en la matriz inicial; validar si esa ventaja se sostiene con encuestas."
                )
            else:
                opportunities.append(
                    "La oferta propia queda por debajo del competidor mejor puntuado; revisar precio, canales o confianza antes de concluir."
                )
    if not opportunities:
        opportunities.append(
            "Completar precios, canales, fortalezas, debilidades y fuentes para afinar oportunidades."
        )
    return opportunities[:5]


def _competition_risks(profiles: list[CompetitorProfile]) -> list[str]:
    risks = []
    without_source = [profile.name for profile in profiles if not profile.source]
    without_price = [
        profile.name
        for profile in profiles
        if profile.price_min is None and profile.price_max is None
    ]
    if without_source:
        risks.append(
            "Hay competidores sin fuente verificable: "
            + ", ".join(without_source[:5])
            + "."
        )
    if without_price:
        risks.append(
            "Hay competidores sin precio declarado: "
            + ", ".join(without_price[:5])
            + "."
        )
    if len(profiles) < 3:
        risks.append(
            "La matriz tiene menos de 3 competidores; sirve como exploracion, no como lectura concluyente."
        )
    return risks


def _competition_analysis(request: CompetitionRequest) -> dict[str, Any]:
    profiles = list(request.competitors)
    if request.own_offer:
        profiles.append(request.own_offer)
    prices = [
        price
        for profile in profiles
        for price in [_price_midpoint(profile)]
        if price is not None
    ]
    weights = _competition_weights(request.criteria_weights)
    matrix = [
        _score_competitor(
            profile=profile,
            all_prices=prices,
            target_channels=request.target_channels,
            weights=weights,
        )
        for profile in profiles
    ]
    matrix.sort(key=lambda item: item["weighted_score"], reverse=True)
    for rank, item in enumerate(matrix, start=1):
        item["rank"] = rank

    competitor_scores = [
        item["weighted_score"]
        for item in matrix
        if not request.own_offer or item["name"] != request.own_offer.name
    ]
    own_score = next(
        (
            item["weighted_score"]
            for item in matrix
            if request.own_offer and item["name"] == request.own_offer.name
        ),
        None,
    )
    return {
        "market_type": "competition_matrix",
        "category": request.category,
        "geo": request.geo.as_dict() if request.geo else None,
        "target_segment": request.target_segment,
        "competitor_count": len(request.competitors),
        "criteria_weights": weights,
        "matrix": matrix,
        "benchmarks": {
            "best_competitor_score": max(competitor_scores) if competitor_scores else None,
            "average_competitor_score": round(sum(competitor_scores) / len(competitor_scores), 2)
            if competitor_scores
            else None,
            "own_offer_score": own_score,
        },
        "opportunities": _competition_opportunities(request, matrix),
        "risks": _competition_risks(request.competitors),
        "notes": [
            "La matriz ordena informacion declarada; no reemplaza verificacion de campo.",
            "Los puntajes son comparativos dentro de los competidores enviados.",
        ],
    }


DEFAULT_SIGNAL_WEIGHTS = {
    "trends": 1.00,
    "maps": 0.95,
    "search": 0.90,
    "social": 0.75,
    "news": 0.70,
    "other": 0.60,
}


def _signal_source_weight(source_type: str, overrides: dict[str, float]) -> float:
    key = _plain_text(source_type) or "other"
    if key in overrides and overrides[key] > 0:
        return overrides[key]
    return DEFAULT_SIGNAL_WEIGHTS.get(key, DEFAULT_SIGNAL_WEIGHTS["other"])


def _metric_score(signal: DigitalSignalItem) -> int:
    metric = _plain_text(signal.metric)
    value = signal.value
    if signal.baseline and signal.baseline > 0:
        ratio = (value - signal.baseline) / signal.baseline
        score = 50 + ratio * 60
    elif "rating" in metric:
        score = (min(value, 5) / 5) * 100
    elif "index" in metric or "score" in metric or "interest" in metric:
        score = value
    elif "presence" in metric or "available" in metric:
        score = 100 if value > 0 else 0
    else:
        score = min(math.log10(value + 1) / 3, 1) * 100
    if _plain_text(signal.direction) in {"negative", "riesgo", "risk"}:
        score = 100 - score
    if _plain_text(signal.direction) in {"neutral", "context"}:
        score = 50 + (score - 50) * 0.5
    return _bounded_score(score)


def _signal_label(score: int) -> str:
    if score >= 75:
        return "alta"
    if score >= 55:
        return "media"
    if score >= 35:
        return "baja"
    return "muy baja"


def _analyze_signal(
    signal: DigitalSignalItem,
    source_weights: dict[str, float],
) -> dict[str, Any]:
    signal_score = _metric_score(signal)
    source_weight = _signal_source_weight(signal.source_type, source_weights)
    reliability_factor = signal.reliability / 100
    weighted_score = _bounded_score(signal_score * reliability_factor * source_weight)
    return {
        "id": _slug(f"{signal.source_name}-{signal.metric}"),
        "source_name": signal.source_name,
        "source_type": _plain_text(signal.source_type) or "other",
        "metric": signal.metric,
        "value": signal.value,
        "baseline": signal.baseline,
        "direction": signal.direction,
        "method": signal.method,
        "reliability": signal.reliability,
        "source_weight": round(source_weight, 3),
        "signal_score": signal_score,
        "weighted_score": weighted_score,
        "label": _signal_label(signal_score),
        "url": signal.url,
        "captured_at": signal.captured_at,
        "geo_label": signal.geo_label,
        "notes": signal.notes,
    }


def _aggregate_signals(items: list[dict[str, Any]]) -> dict[str, Any]:
    by_type: dict[str, list[dict[str, Any]]] = {}
    for item in items:
        by_type.setdefault(item["source_type"], []).append(item)
    summary = {}
    for source_type, source_items in by_type.items():
        summary[source_type] = {
            "count": len(source_items),
            "average_signal_score": round(
                sum(item["signal_score"] for item in source_items)
                / len(source_items),
                2,
            ),
            "average_weighted_score": round(
                sum(item["weighted_score"] for item in source_items)
                / len(source_items),
                2,
            ),
            "average_reliability": round(
                sum(item["reliability"] for item in source_items)
                / len(source_items),
                2,
            ),
        }
    return summary


def _digital_interest_score(items: list[dict[str, Any]]) -> int:
    total_weight = sum(max(item["reliability"], 1) for item in items)
    if not total_weight:
        return 0
    return _bounded_score(
        sum(item["signal_score"] * max(item["reliability"], 1) for item in items)
        / total_weight
    )


def _signals_opportunities(items: list[dict[str, Any]], topic: str) -> list[str]:
    opportunities = []
    top = max(items, key=lambda item: item["weighted_score"], default=None)
    if top:
        opportunities.append(
            f"La senal mas fuerte para {topic} viene de {top['source_name']} "
            f"({top['metric']}, {top['signal_score']}/100)."
        )
    source_types = {item["source_type"] for item in items}
    if "maps" in source_types:
        opportunities.append(
            "Usar presencia en mapas como evidencia de busqueda local y cercania."
        )
    if "trends" in source_types or "search" in source_types:
        opportunities.append(
            "Cruzar interes de busqueda con encuesta antes de asumir demanda real."
        )
    if "social" in source_types:
        opportunities.append(
            "Revisar comentarios o engagement social solo si la fuente permite uso estable."
        )
    return opportunities[:5]


def _signals_risks(items: list[dict[str, Any]]) -> list[str]:
    risks = []
    low_reliability = [
        item["source_name"]
        for item in items
        if item["reliability"] < 50
    ]
    missing_url = [
        item["source_name"]
        for item in items
        if not item.get("url")
    ]
    source_types = {item["source_type"] for item in items}
    if low_reliability:
        risks.append(
            "Hay senales de baja fiabilidad: "
            + ", ".join(low_reliability[:5])
            + "."
        )
    if missing_url:
        risks.append(
            "Hay senales sin URL o referencia verificable: "
            + ", ".join(missing_url[:5])
            + "."
        )
    if len(items) < 3:
        risks.append(
            "Menos de 3 senales digitales: usar como indicio, no como conclusion."
        )
    if len(source_types) == 1:
        risks.append(
            "Todas las senales vienen del mismo tipo de fuente; falta contraste."
        )
    return risks


def _digital_signals(request: DigitalSignalsRequest) -> dict[str, Any]:
    analyzed = [
        _analyze_signal(signal, request.source_weights)
        for signal in request.signals
    ]
    analyzed.sort(key=lambda item: item["weighted_score"], reverse=True)
    for rank, item in enumerate(analyzed, start=1):
        item["rank"] = rank

    score = _digital_interest_score(analyzed)
    return {
        "signal_type": "digital_signals",
        "topic": request.topic,
        "geo": request.geo.as_dict() if request.geo else None,
        "signal_count": len(analyzed),
        "reliable_signal_count": sum(
            1 for item in analyzed if item["reliability"] >= 70
        ),
        "digital_interest_score": score,
        "digital_interest_label": _signal_label(score),
        "signals": analyzed,
        "source_summary": _aggregate_signals(analyzed),
        "opportunities": _signals_opportunities(analyzed, request.topic),
        "risks": _signals_risks(analyzed),
        "rules": {
            "scraping": "MIE no scrapea; la WEBAPP debe entregar senales permitidas.",
            "score": "promedio ponderado por fiabilidad de cada senal",
            "weighted_score": "signal_score * reliability * source_weight",
        },
    }


def _validate_range(name: str, value: SimulationRange, *, is_share: bool = False) -> None:
    if value.low > value.expected or value.expected > value.high:
        raise SurveyError(
            f"Rango invalido para {name}: debe cumplir low <= expected <= high."
        )
    if is_share and value.high > 1:
        raise SurveyError(
            f"Rango invalido para {name}: las proporciones deben estar entre 0 y 1."
        )


def _sample_triangular(rng: random.Random, value: SimulationRange) -> float:
    if value.low == value.high:
        return value.low
    return rng.triangular(value.low, value.high, value.expected)


def _percentile(sorted_values: list[float], pct: float) -> float:
    if not sorted_values:
        return 0
    position = (len(sorted_values) - 1) * pct
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return sorted_values[lower]
    weight = position - lower
    return sorted_values[lower] * (1 - weight) + sorted_values[upper] * weight


def _percentile_summary(values: list[float], *, money: bool = False) -> dict[str, Any]:
    ordered = sorted(values)
    formatter = _market_amount if money else (lambda value: round(value, 3))
    return {
        "p5": formatter(_percentile(ordered, 0.05)),
        "p50": formatter(_percentile(ordered, 0.50)),
        "p95": formatter(_percentile(ordered, 0.95)),
        "mean": formatter(sum(ordered) / len(ordered) if ordered else 0),
        "min": formatter(ordered[0] if ordered else 0),
        "max": formatter(ordered[-1] if ordered else 0),
    }


def _range_payload(value: SimulationRange) -> dict[str, float]:
    return {
        "low": value.low,
        "expected": value.expected,
        "high": value.high,
    }


def _simulation_job_id(request: SimulationRequest) -> str:
    payload = request.model_dump()
    payload_hash = _json_hash(payload)[:16]
    return f"sim-{payload_hash}"


def _report_job_id(request: ReportRequest) -> str:
    payload = request.model_dump()
    payload_hash = _json_hash(payload)[:16]
    return f"rep-{payload_hash}"


def _market_simulation(request: SimulationRequest) -> dict[str, Any]:
    _validate_range("target_population", request.target_population)
    _validate_range("annual_spend_per_customer", request.annual_spend_per_customer)
    _validate_range("serviceable_share", request.serviceable_share, is_share=True)
    _validate_range("capture_rate", request.capture_rate, is_share=True)

    rng = random.Random(request.seed)
    customers: list[float] = []
    annual_revenue: list[float] = []
    serviceable_people: list[float] = []
    total_market_value: list[float] = []
    for _ in range(request.n_runs):
        population = _sample_triangular(rng, request.target_population)
        annual_spend = _sample_triangular(rng, request.annual_spend_per_customer)
        serviceable_share = _sample_triangular(rng, request.serviceable_share)
        capture_rate = _sample_triangular(rng, request.capture_rate)
        serviceable = population * serviceable_share
        captured = serviceable * capture_rate
        total_value = population * annual_spend
        revenue = captured * annual_spend
        serviceable_people.append(serviceable)
        customers.append(captured)
        total_market_value.append(total_value)
        annual_revenue.append(revenue)

    return {
        "simulation_type": "monte_carlo_market",
        "study_id": request.study_id,
        "kind": request.kind,
        "currency": request.currency.upper(),
        "n_runs": request.n_runs,
        "seed": request.seed,
        "inputs": {
            "target_population": _range_payload(request.target_population),
            "annual_spend_per_customer": _range_payload(
                request.annual_spend_per_customer
            ),
            "serviceable_share": _range_payload(request.serviceable_share),
            "capture_rate": _range_payload(request.capture_rate),
        },
        "results": {
            "captured_customers": _percentile_summary(customers),
            "serviceable_people": _percentile_summary(serviceable_people),
            "total_market_value": _percentile_summary(
                total_market_value,
                money=True,
            ),
            "annual_revenue": _percentile_summary(annual_revenue, money=True),
        },
        "scenarios": {
            "pesimista": {
                "captured_customers": round(_percentile(sorted(customers), 0.05)),
                "annual_revenue": _market_amount(
                    _percentile(sorted(annual_revenue), 0.05)
                ),
            },
            "esperado": {
                "captured_customers": round(_percentile(sorted(customers), 0.50)),
                "annual_revenue": _market_amount(
                    _percentile(sorted(annual_revenue), 0.50)
                ),
            },
            "optimista": {
                "captured_customers": round(_percentile(sorted(customers), 0.95)),
                "annual_revenue": _market_amount(
                    _percentile(sorted(annual_revenue), 0.95)
                ),
            },
        },
        "notes": [
            "Cada corrida combina supuestos bajos, esperados y altos.",
            "Los percentiles p5/p50/p95 expresan rango probable bajo los supuestos ingresados.",
        ],
    }


def _unwrap_result(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {}
    result = payload.get("result")
    if isinstance(result, dict):
        return result
    return payload


def _nested_result(payload: Any) -> dict[str, Any]:
    result = _unwrap_result(payload)
    nested = result.get("result")
    if isinstance(nested, dict):
        nested_result = nested.get("result")
        if isinstance(nested_result, dict):
            return nested_result
        return nested
    return result


def _report_package(request: ReportRequest) -> dict[str, Any]:
    package = request.package or {}
    return {
        "visual": _unwrap_result(package.get("visual_snapshot")),
        "market": _unwrap_result(package.get("tam_sam_som")),
        "sample": _unwrap_result(package.get("survey_sample_size")),
        "questionnaire": _unwrap_result(package.get("survey_questionnaire")),
        "survey_import": _unwrap_result(package.get("survey_response_import")),
        "survey_analysis": _unwrap_result(package.get("survey_response_analysis")),
        "competition": _unwrap_result(package.get("competition_matrix")),
        "signals": _unwrap_result(package.get("digital_signals")),
        "simulation": _nested_result(package.get("simulation")),
        "quality": _unwrap_result(package.get("quality_seal")),
    }


def _paragraph(text: str) -> str:
    return " ".join(text.split())


def _report_population_section(data: dict[str, Any]) -> str:
    visual = data["visual"]
    headline = visual.get("headline", {})
    geo = visual.get("geo", {})
    if not visual:
        return "No se adjunto paquete demografico suficiente para redactar esta seccion."
    return _paragraph(
        "La poblacion de estudio se ubica en "
        f"{geo.get('label', 'la unidad geografica seleccionada')}. "
        f"El universo censal base reportado es de {headline.get('base_population', 'n/d')} personas, "
        f"del cual el segmento filtrado alcanza {headline.get('segment_size', 'n/d')} personas. "
        f"La participacion del segmento sobre la poblacion base es {headline.get('segment_share', 'n/d')}. "
        "Estos valores provienen del conteo directo sobre microdatos censales y deben interpretarse como universo demografico, no como demanda observada."
    )


def _report_market_section(data: dict[str, Any]) -> str:
    market = data["market"]
    if not market:
        return "No se adjunto TAM/SAM/SOM para redactar el tamano de mercado."
    scenarios = {scenario["name"]: scenario for scenario in market.get("scenarios", [])}
    expected = scenarios.get("esperado") or (market.get("scenarios") or [{}])[1 if len(market.get("scenarios", [])) > 1 else 0]
    return _paragraph(
        f"El tamano de mercado fue estimado en {market.get('currency', 'BOB')} "
        "a partir del segmento censal, el ticket promedio, la frecuencia anual de compra, "
        "el porcentaje alcanzable y la tasa de captura esperada. "
        f"En el escenario esperado, el TAM anual es {expected.get('tam', {}).get('annual_value', 'n/d')}, "
        f"el SAM anual es {expected.get('sam', {}).get('annual_value', 'n/d')} y "
        f"el SOM anual es {expected.get('som', {}).get('annual_value', 'n/d')}. "
        "Estas cifras dependen de supuestos comerciales editables, por lo que se reportan como estimaciones y no como ventas garantizadas."
    )


def _report_survey_section(data: dict[str, Any]) -> str:
    sample = data["sample"]
    analysis = data["survey_analysis"]
    if not sample:
        return "No se adjunto calculo de muestra para redactar la metodologia de encuesta."
    response_count = analysis.get("response_count", 0)
    findings = analysis.get("key_findings", [])
    finding_text = " ".join(findings[:3]) if findings else "Aun no se adjuntaron hallazgos de respuestas."
    return _paragraph(
        f"Para la encuesta se calculo una muestra minima de {sample.get('sample', {}).get('completed_responses_required', 'n/d')} "
        f"respuestas completas, con {sample.get('sample', {}).get('invitations_required', 'n/d')} invitaciones sugeridas. "
        f"El analisis incorporado contiene {response_count} respuestas anonimizadas. "
        f"{finding_text} "
        "Las respuestas se trataron sin nombres, correos, telefonos ni documentos personales."
    )


def _report_competition_section(data: dict[str, Any]) -> str:
    competition = data["competition"]
    if not competition:
        return "No se adjunto matriz competitiva."
    best = (competition.get("matrix") or [{}])[0]
    opportunities = " ".join(competition.get("opportunities", [])[:2])
    risks = " ".join(competition.get("risks", [])[:2])
    return _paragraph(
        f"La matriz competitiva comparo {competition.get('competitor_count', 0)} competidores. "
        f"El perfil con mayor puntaje fue {best.get('name', 'n/d')} con {best.get('weighted_score', 'n/d')}/100. "
        f"{opportunities} {risks}"
    )


def _report_signals_section(data: dict[str, Any]) -> str:
    signals = data["signals"]
    if not signals:
        return "No se adjuntaron senales digitales."
    return _paragraph(
        f"Las senales digitales muestran un interes agregado de {signals.get('digital_interest_score', 'n/d')}/100 "
        f"con etiqueta {signals.get('digital_interest_label', 'n/d')}. "
        f"Se analizaron {signals.get('signal_count', 0)} senales, de las cuales "
        f"{signals.get('reliable_signal_count', 0)} alcanzan fiabilidad alta o media. "
        "Estas senales se consideran indicios y se cruzan con encuesta, competencia y censo antes de formular conclusiones."
    )


def _report_simulation_section(data: dict[str, Any]) -> str:
    simulation = data["simulation"]
    if not simulation:
        return "No se adjunto simulacion Monte Carlo."
    scenarios = simulation.get("scenarios", {})
    expected = scenarios.get("esperado", {})
    low = scenarios.get("pesimista", {})
    high = scenarios.get("optimista", {})
    return _paragraph(
        f"La simulacion Monte Carlo ejecuto {simulation.get('n_runs', 'n/d')} corridas. "
        f"El escenario pesimista estima ingresos anuales de {low.get('annual_revenue', 'n/d')}, "
        f"el escenario esperado {expected.get('annual_revenue', 'n/d')} y "
        f"el escenario optimista {high.get('annual_revenue', 'n/d')}. "
        f"En el escenario esperado se estiman {expected.get('captured_customers', 'n/d')} clientes capturados. "
        "Los percentiles expresan incertidumbre de supuestos, no prediccion exacta."
    )


def _report_quality_section(data: dict[str, Any]) -> str:
    quality = data["quality"]
    if not quality:
        return "No se adjunto sello de calidad metodologica."
    recommendations = " ".join(quality.get("recommendations", [])[:3])
    return _paragraph(
        f"El sello de calidad metodologica obtenido es {quality.get('score', 'n/d')}/100 "
        f"({quality.get('score_label', 'n/d')}). "
        f"El veredicto es: {quality.get('verdict', 'n/d')}. "
        f"{recommendations}"
    )


def _report_references(package: dict[str, Any]) -> list[dict[str, Any]]:
    references: dict[str, dict[str, Any]] = {}
    for payload in package.values():
        if not isinstance(payload, dict):
            continue
        for evidence in payload.get("evidence", []):
            if not isinstance(evidence, dict):
                continue
            source = evidence.get("fuente")
            if not source:
                continue
            references[source] = {
                "fuente": source,
                "metodo": evidence.get("metodo"),
                "confianza": evidence.get("confianza"),
                "limitaciones": evidence.get("limitaciones"),
            }
    return list(references.values())


def _report_markdown(title: str, sections: list[dict[str, str]]) -> str:
    body = [f"# {title}"]
    for section in sections:
        body.append(f"## {section['title']}")
        body.append(section["body"])
    return "\n\n".join(body)


def _academic_report(request: ReportRequest) -> dict[str, Any]:
    data = _report_package(request)
    package = request.package or {}
    sections = [
        {
            "id": "executive_summary",
            "title": "Resumen ejecutivo",
            "body": _paragraph(
                f"Este borrador presenta el analisis de mercado para {request.title}. "
                f"{'La hipotesis evaluada fue: ' + request.hypothesis + '. ' if request.hypothesis else ''}"
                "El documento integra demografia censal, tamano de mercado, encuesta, competencia, senales digitales, simulacion y sello de calidad."
            ),
        },
        {
            "id": "population",
            "title": "Poblacion de estudio",
            "body": _report_population_section(data),
        },
        {
            "id": "methodology",
            "title": "Metodologia",
            "body": _paragraph(
                "La metodologia combina conteo censal directo, supuestos comerciales explicitos, "
                "calculo de muestra finita, analisis de respuestas anonimizadas, matriz competitiva, "
                "senales digitales con fiabilidad declarada y simulacion Monte Carlo. "
                "Cada resultado conserva trace y evidence para auditoria."
            ),
        },
        {
            "id": "market_sizing",
            "title": "Tamano de mercado",
            "body": _report_market_section(data),
        },
        {
            "id": "survey_results",
            "title": "Encuesta",
            "body": _report_survey_section(data),
        },
        {
            "id": "competition",
            "title": "Competencia",
            "body": _report_competition_section(data),
        },
        {
            "id": "digital_signals",
            "title": "Senales digitales",
            "body": _report_signals_section(data),
        },
        {
            "id": "simulation",
            "title": "Simulacion de escenarios",
            "body": _report_simulation_section(data),
        },
        {
            "id": "quality",
            "title": "Sello de calidad",
            "body": _report_quality_section(data),
        },
        {
            "id": "limitations",
            "title": "Limitaciones",
            "body": _paragraph(
                "El censo describe poblacion, no intencion de compra. "
                "TAM/SAM/SOM y Monte Carlo dependen de supuestos comerciales. "
                "La encuesta describe a quienes respondieron y puede contener sesgos de recoleccion. "
                "Las senales digitales son indicios, no prueba definitiva de demanda."
            ),
        },
        {
            "id": "conclusions",
            "title": "Conclusiones preliminares",
            "body": _paragraph(
                "La evidencia reunida permite formular conclusiones preliminares siempre que se conserven "
                "las limitaciones metodologicas declaradas. La recomendacion es usar este borrador como base "
                "editable para el capitulo academico y revisar redaccion, citas y normas institucionales antes de presentar."
            ),
        },
    ]
    references = _report_references(package)
    return {
        "report_type": "academic_market_chapter",
        "study_id": request.study_id,
        "title": request.title,
        "format": request.format,
        "section_count": len(sections),
        "sections": sections,
        "markdown": _report_markdown(request.title, sections),
        "references": references,
        "export_hints": {
            "intended_consumer": "WEBAPP",
            "editable": True,
            "can_export_to": ["WEBAPP editor", "DOCX", "PDF"],
        },
    }


def _quality_label(score: int) -> str:
    if score >= 85:
        return "fuerte"
    if score >= 70:
        return "moderado"
    if score >= 50:
        return "debil"
    return "insuficiente"


def _validation_verdict(score: int, support_ratio: float) -> str:
    if score >= 80 and support_ratio >= 0.75:
        return "hipotesis fuerte"
    if score >= 65 and support_ratio >= 0.6:
        return "hipotesis moderada"
    if score >= 45 and support_ratio >= 0.45:
        return "hipotesis debil"
    return "hipotesis no sostenida"


def _methodology_items(checks: dict[str, bool]) -> list[dict[str, Any]]:
    return [
        {
            "id": check_id,
            "label": QUALITY_RULE_LABELS.get(check_id, check_id),
            "passed": bool(checks.get(check_id, False)),
        }
        for check_id in QUALITY_RULE_LABELS
    ]


def _weighted_evidence_score(evidence: list[ValidationEvidenceItem]) -> float:
    total_weight = sum(item.weight for item in evidence)
    return (
        sum(item.confidence_score * item.weight for item in evidence) / total_weight
        if total_weight
        else 0
    )


def _support_ratio(evidence: list[ValidationEvidenceItem]) -> float:
    total_weight = sum(item.weight for item in evidence)
    support_weight = sum(item.weight for item in evidence if item.supports)
    return support_weight / total_weight if total_weight else 0


def _quality_issues(
    methodology: list[dict[str, Any]],
    evidence: list[ValidationEvidenceItem],
    support_ratio: float,
) -> list[dict[str, Any]]:
    issues = [
        {
            "severity": "medium",
            "message": f"Falta: {item['label']}.",
            "recommendation": "Completar este bloque antes de presentar conclusiones fuertes.",
        }
        for item in methodology
        if not item["passed"]
    ]
    if len(evidence) < 3:
        issues.append(
            {
                "severity": "medium",
                "message": "La hipotesis tiene menos de 3 evidencias vinculadas.",
                "recommendation": "Agregar al menos evidencia demografica, encuesta y competencia.",
            }
        )
    if support_ratio < 0.6:
        issues.append(
            {
                "severity": "high",
                "message": "El soporte neto de evidencia es bajo o contradictorio.",
                "recommendation": "Separar evidencias que apoyan y contradicen antes de redactar el veredicto.",
            }
        )
    if any(item.confidence_score < 50 for item in evidence):
        issues.append(
            {
                "severity": "low",
                "message": "Hay evidencias de baja confianza.",
                "recommendation": "No usarlas como argumento principal sin otra fuente de respaldo.",
            }
        )
    return issues


def _quality_recommendations(issues: list[dict[str, Any]], score: int) -> list[str]:
    recommendations = [issue["recommendation"] for issue in issues]
    if score >= 85:
        recommendations.append(
            "El estudio puede sostener conclusiones fuertes si el texto final conserva las limitaciones."
        )
    elif score >= 70:
        recommendations.append(
            "El estudio puede presentar conclusiones moderadas y señalar supuestos pendientes."
        )
    else:
        recommendations.append(
            "Evitar conclusiones definitivas hasta completar evidencia faltante."
        )
    deduplicated = []
    for recommendation in recommendations:
        if recommendation not in deduplicated:
            deduplicated.append(recommendation)
    return deduplicated[:6]


def _quality_validation(request: ValidationRequest) -> dict[str, Any]:
    methodology = _methodology_items(request.methodology_checks)
    evidence_score = _weighted_evidence_score(request.evidence)
    support_ratio = _support_ratio(request.evidence)
    methodology_score = (
        sum(1 for item in methodology if item["passed"]) / len(methodology) * 100
        if methodology
        else 0
    )
    support_score = support_ratio * 100
    final_score = _bounded_score(
        evidence_score * 0.45 + methodology_score * 0.35 + support_score * 0.20
    )
    issues = _quality_issues(methodology, request.evidence, support_ratio)
    return {
        "validation_type": "quality_seal",
        "rules_version": "mie-quality-v1",
        "hypothesis": request.hypothesis,
        "score": final_score,
        "score_label": _quality_label(final_score),
        "minimum_quality_score": request.minimum_quality_score,
        "passes_minimum": final_score >= request.minimum_quality_score,
        "verdict": _validation_verdict(final_score, support_ratio),
        "components": {
            "evidence_confidence": round(evidence_score, 2),
            "methodology_completeness": round(methodology_score, 2),
            "support_balance": round(support_score, 2),
        },
        "methodology": methodology,
        "evidence_summary": {
            "total": len(request.evidence),
            "supports": sum(1 for item in request.evidence if item.supports),
            "contradicts": sum(1 for item in request.evidence if not item.supports),
            "support_ratio": round(support_ratio, 4),
            "average_confidence": round(evidence_score, 2),
        },
        "issues": issues,
        "recommendations": _quality_recommendations(issues, final_score),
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


@app.get("/v1/geo/{code}/shape")
def geo_shape(code: str) -> Envelope:
    try:
        feature = shape_store().get_shape(code)
    except ShapeError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e

    return Envelope(
        result={
            "code": code,
            "shape": feature,
            "geometry_status": "available",
        },
        trace=[
            TraceStep(
                paso=1,
                accion="Buscar geometria por codigo geografico",
                entrada=code,
                salida=feature["properties"].get("code"),
            ),
            TraceStep(
                paso=2,
                accion="Preparar Feature GeoJSON para mapa",
                salida=feature["geometry"].get("type"),
                fuente="data/geo/bo/*.geojson",
            ),
        ],
        evidence=[GEOGRAPHY_EVIDENCE],
        meta=Meta(dataset_version=DATASET_VERSION),
    )


@app.get("/v1/census/catalog")
def census_catalog() -> Envelope:
    catalog = build_census_catalog()
    return Envelope(
        result=catalog,
        trace=[
            TraceStep(
                paso=1,
                accion="Construir catalogo censal MIE",
                salida=f"{len(catalog['available_years'])} anios censales",
                fuente="Inventario interno basado en INE Bolivia y censosbo",
            )
        ],
        evidence=[CENSUS_EVIDENCE],
        meta=Meta(dataset_version=DATASET_VERSION),
    )


@app.get("/v1/census/variables")
def census_variables(
    year: int = 2024,
    table: str = "personas",
    search: str | None = None,
) -> Envelope:
    items = census_variables_list(year=year, table=table, search=search)
    return Envelope(
        result={
            "year": year,
            "table": table,
            "search": search,
            "variables": items,
            "count": len(items),
            "status": "active" if items else "empty_or_not_active_yet",
        },
        trace=[
            TraceStep(
                paso=1,
                accion="Consultar diccionario censal disponible",
                entrada=f"year={year}, table={table}, search={search}",
                salida=f"{len(items)} variables",
            )
        ],
        evidence=[CENSUS_EVIDENCE],
        meta=Meta(dataset_version=DATASET_VERSION),
    )


@app.get("/v1/census/variables/{variable}/categories")
def census_variable_categories(
    variable: str,
    year: int = 2024,
    table: str = "personas",
) -> Envelope:
    try:
        categories = variable_categories(variable, year=year, table=table)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e

    return Envelope(
        result={
            "year": year,
            "table": table,
            "variable": variable,
            "categories": categories,
            "count": len(categories),
        },
        trace=[
            TraceStep(
                paso=1,
                accion="Buscar categorias de variable censal",
                entrada=variable,
                salida=f"{len(categories)} categorias",
            )
        ],
        evidence=[CENSUS_EVIDENCE],
        meta=Meta(dataset_version=DATASET_VERSION),
    )


@app.post("/v1/census/aggregate")
def census_aggregate(req: CensusAggregateRequest) -> Envelope:
    try:
        result = _aggregate_from_request(req)
    except CensusError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    return Envelope(
        result=result,
        trace=[
            TraceStep(
                paso=1,
                accion="Validar anio, tabla, variable y agregacion",
                entrada=f"{req.year}/{req.table}/{req.variable}/{req.aggregation}",
                salida="consulta aceptada",
            ),
            TraceStep(
                paso=2,
                accion="Aplicar filtros y scope geografico",
                entrada=str(req.geo.as_dict() if req.geo else {"country": "BO"}),
                salida=f"{len(req.filters)} filtros",
            ),
            TraceStep(
                paso=3,
                accion="Ejecutar agregacion censal generica",
                salida=f"{len(result['rows'])} filas",
                fuente="DuckDB sobre Parquet local",
            ),
            TraceStep(
                paso=4,
                accion="Preparar ranking y capa visual opcional",
                salida=result.get("visual_type", "tabla"),
            ),
        ],
        evidence=[CENSUS_EVIDENCE],
        meta=Meta(dataset_version=DATASET_VERSION),
    )


@app.post("/v1/census/academic-summary")
def census_academic_summary(req: CensusAcademicSummaryRequest) -> Envelope:
    if req.aggregate is None and req.result is None:
        raise HTTPException(
            status_code=400,
            detail="Envia 'aggregate' para calcular o 'result' para resumir.",
        )
    try:
        aggregate_result = (
            _aggregate_from_request(req.aggregate)
            if req.aggregate is not None
            else req.result
        )
    except CensusError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    summary = _census_academic_summary(aggregate_result or {}, req.title)
    return Envelope(
        result=summary,
        trace=[
            TraceStep(
                paso=1,
                accion="Recibir o calcular resultado censal",
                salida="resultado disponible",
            ),
            TraceStep(
                paso=2,
                accion="Convertir tabla censal a bloque academico",
                salida="parrafo, tabla markdown, cita y limitaciones",
            ),
        ],
        evidence=[CENSUS_EVIDENCE, REPORT_EVIDENCE],
        meta=Meta(dataset_version=DATASET_VERSION),
    )


@app.post("/v1/census/timeseries")
def census_timeseries(req: CensusTimeSeriesRequest) -> Envelope:
    return Envelope(
        result={
            "status": "not_supported_yet",
            "requested_years": req.years,
            "table": req.table,
            "variable": req.variable,
            "geo_level": req.geo_level,
            "geo": req.geo.as_dict() if req.geo else None,
            "explanation": (
                "La comparacion temporal requiere armonizar variables entre "
                "1976, 1992, 2001, 2012 y 2024. La estructura de contrato queda "
                "lista, pero MIE todavia no mezcla series historicas en produccion."
            ),
        },
        trace=[
            TraceStep(
                paso=1,
                accion="Registrar solicitud de serie temporal censal",
                entrada=f"{req.years} / {req.variable}",
                salida="not_supported_yet",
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


@app.post("/v1/visuals/population-map")
def population_map(req: PopulationMapRequest) -> Envelope:
    _check_census(req.census)
    try:
        unit = store().resolve_geo(req.geo.as_dict())
        layer = store().population_map_layer(
            unit, [census_filter.as_dict() for census_filter in req.filters]
        )
    except CensusError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    filters_summary = (
        f"{len(req.filters)} filtros aplicados"
        if req.filters
        else "sin filtros demograficos"
    )
    return Envelope(
        result=layer,
        trace=[
            TraceStep(
                paso=1,
                accion="Ubicar unidad geografica",
                entrada=str(req.geo.as_dict()),
                salida=unit.label,
            ),
            TraceStep(
                paso=2,
                accion="Preparar metrica visual",
                entrada=filters_summary,
                salida=layer["metric"],
            ),
            TraceStep(
                paso=3,
                accion="Agregar valores por municipio",
                salida=f"{len(layer['items'])} municipios",
                fuente="Conteo sobre microdatos censales",
            ),
            TraceStep(
                paso=4,
                accion="Preparar capa para mapa y graficos",
                salida="join_key=code, value_field=value, intensity_field=intensity",
            ),
        ],
        evidence=[CENSUS_EVIDENCE],
        meta=Meta(dataset_version=DATASET_VERSION),
    )


@app.post("/v1/visuals/population-density-map")
def population_density_map(req: PopulationMapRequest) -> Envelope:
    _check_census(req.census)
    try:
        unit = store().resolve_geo(req.geo.as_dict())
        base_layer = store().population_map_layer(
            unit, [census_filter.as_dict() for census_filter in req.filters]
        )
        layer = _density_layer(base_layer)
    except CensusError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    filters_summary = (
        f"{len(req.filters)} filtros aplicados"
        if req.filters
        else "sin filtros demograficos"
    )
    return Envelope(
        result=layer,
        trace=[
            TraceStep(
                paso=1,
                accion="Ubicar unidad geografica",
                entrada=str(req.geo.as_dict()),
                salida=unit.label,
            ),
            TraceStep(
                paso=2,
                accion="Agregar poblacion por municipio",
                entrada=filters_summary,
                salida=f"{len(base_layer['items'])} municipios",
                fuente="Conteo sobre microdatos censales",
            ),
            TraceStep(
                paso=3,
                accion="Calcular area aproximada desde GeoJSON",
                salida="km2 por municipio con geometria disponible",
                fuente="data/geo/bo/*.geojson",
            ),
            TraceStep(
                paso=4,
                accion="Preparar densidad visual",
                salida="habitantes por km2",
            ),
        ],
        evidence=[CENSUS_EVIDENCE, GEOGRAPHY_EVIDENCE],
        meta=Meta(dataset_version=DATASET_VERSION),
    )


@app.post("/v1/visuals/census-map")
def census_map(req: CensusMapRequest) -> Envelope:
    aggregate_request = CensusAggregateRequest(
        year=req.year,
        table=req.table,
        geo_level=req.geo_level,
        geo=req.geo,
        variable=req.variable,
        aggregation=req.aggregation,
        category=req.category,
        filters=req.filters,
        ranking=True,
        include_map=True,
        classification=req.classification,
    )
    try:
        aggregate_result = _aggregate_from_request(aggregate_request)
    except CensusError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    layer = {
        **aggregate_result["map"],
        "metric": aggregate_result["aggregation"],
        "aggregation": aggregate_result["aggregation"],
        "variable": aggregate_result["variable"],
        "scope": aggregate_result["scope"],
        "filters_applied": aggregate_result["filters_applied"],
        "source": aggregate_result["source"],
        "method": aggregate_result["method"],
        "confidence": aggregate_result["confidence"],
        "limitations": aggregate_result["limitations"],
        "rows": aggregate_result["rows"],
        "advanced_mode": "predefined_aggregations_only",
    }

    return Envelope(
        result=layer,
        trace=[
            TraceStep(
                paso=1,
                accion="Validar mapa censal solicitado",
                entrada=f"{req.year}/{req.table}/{req.variable}/{req.aggregation}",
                salida="agregacion segura predefinida",
            ),
            TraceStep(
                paso=2,
                accion="Ejecutar agregacion censal para mapa",
                salida=f"{len(layer['items'])} unidades geograficas",
                fuente="DuckDB sobre Parquet local",
            ),
            TraceStep(
                paso=3,
                accion="Preparar codigos de union y URLs de geometria",
                salida="join_key=code, shape_url_field=shape_url",
            ),
            TraceStep(
                paso=4,
                accion="Entregar coropleta lista para frontend",
                salida=layer["legend"]["classification"]["method"],
            ),
        ],
        evidence=[CENSUS_EVIDENCE, GEOGRAPHY_EVIDENCE],
        meta=Meta(dataset_version=DATASET_VERSION),
    )


@app.post("/v1/visuals/market-snapshot")
def market_snapshot(req: VisualSnapshotRequest) -> Envelope:
    _check_census(req.census)
    try:
        unit = store().resolve_geo(req.geo.as_dict())
        if not unit.imun:
            raise CensusError(
                "El paquete visual necesita un municipio concreto."
                " Usa geo.code con formato BO-<dep>-<prov>-<mun>."
            )
        filters = [census_filter.as_dict() for census_filter in req.filters]
        snapshot = _visual_snapshot(unit, filters, req.top_n)
    except CensusError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    return Envelope(
        result=snapshot,
        trace=[
            TraceStep(
                paso=1,
                accion="Ubicar municipio del estudio",
                entrada=str(req.geo.as_dict()),
                salida=unit.label,
            ),
            TraceStep(
                paso=2,
                accion="Calcular embudo del segmento",
                entrada=f"{len(req.filters)} filtros",
                salida=snapshot["headline"]["segment_size"],
                fuente="Conteo sobre microdatos censales",
            ),
            TraceStep(
                paso=3,
                accion="Preparar mapas y rankings departamentales",
                salida="poblacion, segmento y densidad",
            ),
            TraceStep(
                paso=4,
                accion="Empaquetar insumo visual para WEBAPP",
                salida="visual_market_snapshot",
            ),
        ],
        evidence=[CENSUS_EVIDENCE, GEOGRAPHY_EVIDENCE],
        meta=Meta(dataset_version=DATASET_VERSION),
    )


@app.post("/v1/tam-sam-som")
def tam_sam_som(req: TamSamSomRequest) -> Envelope:
    _check_census(req.census)
    try:
        unit = store().resolve_geo(req.geo.as_dict())
        filters = [census_filter.as_dict() for census_filter in req.filters]
        result = _tam_sam_som(
            unit=unit,
            filters=filters,
            assumptions=req.assumptions,
            scenarios=req.scenarios,
            currency=req.currency,
        )
    except CensusError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    annual_spend = (
        req.assumptions.average_ticket
        * req.assumptions.purchase_frequency_per_year
    )
    return Envelope(
        result=result,
        trace=[
            TraceStep(
                paso=1,
                accion="Ubicar unidad geografica del mercado",
                entrada=str(req.geo.as_dict()),
                salida=unit.label,
            ),
            TraceStep(
                paso=2,
                accion="Calcular segmento censal",
                entrada=f"{len(req.filters)} filtros",
                salida=result["segment_size"],
                fuente="Conteo sobre microdatos censales",
            ),
            TraceStep(
                paso=3,
                accion="Calcular gasto anual por cliente",
                entrada=(
                    f"ticket={req.assumptions.average_ticket}, "
                    f"frecuencia={req.assumptions.purchase_frequency_per_year}"
                ),
                salida=str(_market_amount(annual_spend)),
            ),
            TraceStep(
                paso=4,
                accion="Aplicar TAM/SAM/SOM en escenarios",
                entrada=f"{len(req.scenarios)} escenarios",
                salida="tam, sam y som anuales",
            ),
        ],
        evidence=[CENSUS_EVIDENCE, MARKET_ASSUMPTIONS_EVIDENCE],
        meta=Meta(dataset_version=DATASET_VERSION),
    )


@app.post("/v1/survey/sample-size")
def survey_sample_size(req: SurveySampleSizeRequest) -> Envelope:
    _check_census(req.census)
    try:
        unit = store().resolve_geo(req.geo.as_dict())
        filters = [census_filter.as_dict() for census_filter in req.filters]
        result = _survey_sample_size(
            unit=unit,
            filters=filters,
            confidence_level=req.confidence_level,
            margin_error=req.margin_error,
            expected_proportion=req.expected_proportion,
            expected_response_rate=req.expected_response_rate,
        )
    except CensusError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except SurveyError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    return Envelope(
        result=result,
        trace=[
            TraceStep(
                paso=1,
                accion="Ubicar unidad geografica de la encuesta",
                entrada=str(req.geo.as_dict()),
                salida=unit.label,
            ),
            TraceStep(
                paso=2,
                accion="Calcular poblacion objetivo",
                entrada=f"{len(req.filters)} filtros",
                salida=result["target_population"],
                fuente="Conteo sobre microdatos censales",
            ),
            TraceStep(
                paso=3,
                accion="Aplicar formula de muestra finita",
                entrada=(
                    f"confianza={req.confidence_level}, "
                    f"error={req.margin_error}, p={req.expected_proportion}"
                ),
                salida=result["sample"]["completed_responses_required"],
            ),
            TraceStep(
                paso=4,
                accion="Ajustar por tasa esperada de respuesta",
                entrada=str(req.expected_response_rate),
                salida=result["sample"]["invitations_required"],
            ),
        ],
        evidence=[CENSUS_EVIDENCE, SURVEY_METHOD_EVIDENCE],
        meta=Meta(dataset_version=DATASET_VERSION),
    )


@app.post("/v1/survey/generate")
def survey_generate(req: SurveyGenerateRequest) -> Envelope:
    _check_census(req.census)
    try:
        unit = store().resolve_geo(req.geo.as_dict())
        filters = [census_filter.as_dict() for census_filter in req.filters]
        result = _survey_generate(unit, filters, req)
    except CensusError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except SurveyError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    return Envelope(
        result=result,
        trace=[
            TraceStep(
                paso=1,
                accion="Ubicar segmento objetivo de encuesta",
                entrada=str(req.geo.as_dict()),
                salida=unit.label,
            ),
            TraceStep(
                paso=2,
                accion="Calcular muestra requerida",
                entrada=f"{len(req.filters)} filtros",
                salida=result["sample"]["completed_responses_required"],
                fuente="Formula de muestra finita",
            ),
            TraceStep(
                paso=3,
                accion="Seleccionar bloques metodologicos",
                entrada=req.objective,
                salida=f"{len(result['blocks'])} bloques",
            ),
            TraceStep(
                paso=4,
                accion="Empaquetar cuestionario editable",
                salida=f"{result['question_count']} preguntas",
            ),
        ],
        evidence=[CENSUS_EVIDENCE, SURVEY_METHOD_EVIDENCE, SURVEY_DESIGN_EVIDENCE],
        meta=Meta(dataset_version=DATASET_VERSION),
    )


@app.post("/v1/survey/sample-size-quick")
def survey_sample_size_quick(req: SampleSizeQuickRequest) -> Envelope:
    """Igual que /v1/survey/sample-size, sin consultar el censo (Aula MIE)."""
    try:
        result = _survey_sample_size_quick(req)
    except SurveyError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    return Envelope(
        result=result,
        trace=[
            TraceStep(
                paso=1,
                accion="Recibir poblacion(es) objetivo declaradas",
                entrada=result["population_count"],
                salida=result["population_count"],
            ),
            TraceStep(
                paso=2,
                accion="Aplicar formula de muestra finita e infinita por poblacion",
                entrada=(
                    f"confianza={req.confidence_level}, "
                    f"error={req.margin_error}, p={req.expected_proportion}"
                ),
                salida=", ".join(
                    f"{item['name']}={item['sample']['completed_responses_required']}"
                    for item in result["results"]
                ),
            ),
            TraceStep(
                paso=3,
                accion="Ajustar por tasa esperada de respuesta",
                entrada=str(req.expected_response_rate),
                salida=", ".join(
                    f"{item['name']}={item['sample']['invitations_required']}"
                    for item in result["results"]
                ),
            ),
        ],
        evidence=[SURVEY_METHOD_EVIDENCE],
        meta=Meta(dataset_version=DATASET_VERSION),
    )


@app.post("/v1/survey/generate-quick")
def survey_generate_quick(req: SurveyGenerateQuickRequest) -> Envelope:
    """Igual que /v1/survey/generate, sin consultar el censo (Aula MIE)."""
    try:
        result = _survey_generate_quick(req)
    except SurveyError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    return Envelope(
        result=result,
        trace=[
            TraceStep(
                paso=1,
                accion="Recibir poblacion(es) objetivo declaradas",
                entrada=result["population_count"],
                salida=result["location_label"],
            ),
            TraceStep(
                paso=2,
                accion="Calcular muestra requerida por poblacion",
                salida=", ".join(
                    f"{item['name']}={item['sample']['completed_responses_required']}"
                    for item in result["results"]
                ),
                fuente="Formula de muestra finita",
            ),
            TraceStep(
                paso=3,
                accion="Seleccionar bloques metodologicos por poblacion",
                entrada=req.objective,
                salida=f"{len(result['results'])} boleta(s) generadas",
            ),
            TraceStep(
                paso=4,
                accion="Empaquetar cuestionario(s) editable(s)",
                salida=", ".join(
                    f"{item['name']}={item['question_count']} preguntas"
                    for item in result["results"]
                ),
            ),
        ],
        evidence=[SURVEY_METHOD_EVIDENCE, SURVEY_DESIGN_EVIDENCE],
        meta=Meta(dataset_version=DATASET_VERSION),
    )


@app.post("/v1/survey/import")
def survey_import(req: SurveyImportRequest) -> Envelope:
    try:
        result = _survey_import(req)
    except SurveyError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    return Envelope(
        result=result,
        trace=[
            TraceStep(
                paso=1,
                accion="Recibir archivo o filas de encuesta",
                entrada=req.source,
                salida=result["rows_received"],
            ),
            TraceStep(
                paso=2,
                accion="Eliminar columnas personales comunes",
                entrada=", ".join(result["columns_received"]),
                salida=", ".join(result["quality"]["pii_columns_removed"])
                or "sin columnas personales detectadas",
            ),
            TraceStep(
                paso=3,
                accion="Normalizar respuestas y mapear columnas",
                entrada=f"{len(result['quality']['mapped_columns'])} columnas",
                salida=f"{result['rows_imported']} respuestas importadas",
            ),
            TraceStep(
                paso=4,
                accion="Calcular hash idempotente",
                salida=result["import_hash"],
            ),
        ],
        evidence=[SURVEY_IMPORT_EVIDENCE],
        meta=Meta(dataset_version=DATASET_VERSION),
    )


@app.post("/v1/survey/analyze")
def survey_analyze(req: SurveyAnalyzeRequest) -> Envelope:
    try:
        result = _survey_analyze(req)
    except SurveyError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    return Envelope(
        result=result,
        trace=[
            TraceStep(
                paso=1,
                accion="Leer respuestas anonimizadas",
                salida=result["response_count"],
            ),
            TraceStep(
                paso=2,
                accion="Calcular completitud de la encuesta",
                salida=f"{result['completeness']['answer_rate'] * 100:.1f}%",
            ),
            TraceStep(
                paso=3,
                accion="Calcular distribuciones por pregunta",
                salida=result["question_count"],
            ),
            TraceStep(
                paso=4,
                accion="Buscar correlaciones numericas",
                salida=len(result["correlations"]),
            ),
            TraceStep(
                paso=5,
                accion="Generar hallazgos base",
                salida=len(result["key_findings"]),
            ),
        ],
        evidence=[SURVEY_IMPORT_EVIDENCE, SURVEY_ANALYSIS_EVIDENCE],
        meta=Meta(dataset_version=DATASET_VERSION),
    )


@app.get("/v1/survey/sampling-methods")
def sampling_methods_catalog() -> Envelope:
    catalog = _sampling_methods_catalog()
    return Envelope(
        result={"methods": catalog, "count": len(catalog)},
        trace=[
            TraceStep(
                paso=1,
                accion="Listar catalogo de tecnicas de muestreo",
                salida=len(catalog),
            ),
        ],
        evidence=[SAMPLING_METHOD_EVIDENCE],
        meta=Meta(dataset_version=DATASET_VERSION),
    )


@app.post("/v1/survey/sampling-method")
def sampling_method_simulate(req: SamplingMethodRequest) -> Envelope:
    try:
        result = _simulate_sampling_method(req)
    except SurveyError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    evidence = [SAMPLING_METHOD_EVIDENCE]
    if result["tipo"] == "no_probabilistico":
        evidence.append(NON_PROBABILISTIC_EVIDENCE)

    return Envelope(
        result=result,
        trace=[
            TraceStep(paso=index + 1, accion=step)
            for index, step in enumerate(result["procedure_steps"])
        ],
        evidence=evidence,
        meta=Meta(dataset_version=DATASET_VERSION),
    )


@app.post("/v1/survey/crosstab")
def survey_crosstab(req: CrosstabRequest) -> Envelope:
    try:
        result = _survey_crosstab(req)
    except SurveyError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    return Envelope(
        result=result,
        trace=[
            TraceStep(
                paso=1,
                accion="Construir tabla de contingencia",
                entrada=f"{req.row_question} x {req.column_question}",
                salida=result["grand_total"],
            ),
            TraceStep(
                paso=2,
                accion="Calcular frecuencias esperadas y chi-cuadrado",
                salida=str(result["chi_square"]),
            ),
            TraceStep(
                paso=3,
                accion="Calcular grados de libertad y p-valor",
                entrada=result["degrees_of_freedom"],
                salida=str(result["p_value"]),
            ),
            TraceStep(
                paso=4,
                accion="Calcular Cramer's V e interpretar asociacion",
                salida=str(result["cramers_v"]) if result["cramers_v"] is not None else None,
            ),
        ],
        evidence=[CROSSTAB_EVIDENCE],
        meta=Meta(dataset_version=DATASET_VERSION),
    )


@app.post("/v1/survey/practice-dataset")
def survey_practice_dataset(req: PracticeDatasetRequest) -> Envelope:
    try:
        result = _generate_practice_dataset(req)
    except SurveyError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    return Envelope(
        result=result,
        trace=[
            TraceStep(
                paso=1,
                accion="Elegir escenario de practica",
                entrada=req.scenario,
                salida=result["nombre"],
            ),
            TraceStep(
                paso=2,
                accion="Generar respuestas sinteticas por escenario de calidad",
                entrada=req.quality,
                salida=", ".join(
                    f"{quality}={dataset['respondent_count']}"
                    for quality, dataset in result["datasets"].items()
                ),
            ),
            TraceStep(
                paso=3,
                accion="Calcular vista rapida de precio e interes",
                salida="media, mediana, moda y desviacion por dataset",
            ),
        ],
        evidence=[PRACTICE_DATASET_EVIDENCE],
        meta=Meta(dataset_version=DATASET_VERSION),
    )


@app.post("/v1/competition")
def competition(req: CompetitionRequest) -> Envelope:
    result = _competition_analysis(req)
    return Envelope(
        result=result,
        trace=[
            TraceStep(
                paso=1,
                accion="Recibir perfiles de competidores",
                entrada=req.category,
                salida=result["competitor_count"],
            ),
            TraceStep(
                paso=2,
                accion="Normalizar criterios comparativos",
                entrada=", ".join(result["criteria_weights"].keys()),
                salida="pesos normalizados",
            ),
            TraceStep(
                paso=3,
                accion="Calcular matriz competitiva",
                entrada=f"{len(result['matrix'])} perfiles",
                salida="ranking competitivo",
            ),
            TraceStep(
                paso=4,
                accion="Detectar oportunidades y riesgos",
                salida=f"{len(result['opportunities'])} oportunidades",
            ),
        ],
        evidence=[COMPETITION_EVIDENCE],
        meta=Meta(dataset_version=DATASET_VERSION),
    )


@app.post("/v1/signals")
def signals(req: DigitalSignalsRequest) -> Envelope:
    result = _digital_signals(req)
    return Envelope(
        result=result,
        trace=[
            TraceStep(
                paso=1,
                accion="Recibir senales digitales permitidas",
                entrada=req.topic,
                salida=result["signal_count"],
            ),
            TraceStep(
                paso=2,
                accion="Normalizar metricas a escala 0-100",
                entrada=", ".join(signal.metric for signal in req.signals),
                salida="signal_score",
            ),
            TraceStep(
                paso=3,
                accion="Ajustar por fiabilidad y tipo de fuente",
                salida=f"{result['reliable_signal_count']} senales confiables",
            ),
            TraceStep(
                paso=4,
                accion="Calcular interes digital agregado",
                salida=f"{result['digital_interest_score']}/100",
            ),
            TraceStep(
                paso=5,
                accion="Detectar oportunidades y riesgos digitales",
                salida=f"{len(result['opportunities'])} oportunidades",
            ),
        ],
        evidence=[DIGITAL_SIGNALS_EVIDENCE],
        meta=Meta(dataset_version=DATASET_VERSION),
    )


@app.post("/v1/simulation", status_code=202)
def simulation(req: SimulationRequest) -> Envelope:
    try:
        result = _market_simulation(req)
    except SurveyError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    job_id = _simulation_job_id(req)
    job_envelope = Envelope(
        result={
            "job_id": job_id,
            "status": "completed",
            "result": result,
        },
        trace=[
            TraceStep(
                paso=1,
                accion="Recibir supuestos de simulacion",
                entrada=req.kind,
                salida=f"{req.n_runs} corridas",
            ),
            TraceStep(
                paso=2,
                accion="Validar rangos bajo, esperado y alto",
                salida="rangos validos",
            ),
            TraceStep(
                paso=3,
                accion="Ejecutar Monte Carlo",
                entrada=f"seed={req.seed}",
                salida=f"{req.n_runs} corridas completas",
            ),
            TraceStep(
                paso=4,
                accion="Calcular percentiles",
                salida="p5, p50, p95",
            ),
        ],
        evidence=[SIMULATION_EVIDENCE],
        meta=Meta(dataset_version=DATASET_VERSION),
    )
    _jobs[job_id] = job_envelope
    return Envelope(
        result={
            "job_id": job_id,
            "status": "completed",
            "kind": req.kind,
            "n_runs": req.n_runs,
            "status_url": f"/v1/jobs/{job_id}",
        },
        trace=[
            TraceStep(
                paso=1,
                accion="Crear job de simulacion",
                entrada=req.kind,
                salida=job_id,
            ),
            TraceStep(
                paso=2,
                accion="Ejecutar job en memoria",
                salida="completed",
            ),
        ],
        evidence=[SIMULATION_EVIDENCE],
        meta=Meta(dataset_version=DATASET_VERSION),
    )


@app.get("/v1/jobs/{job_id}")
def job_status(job_id: str) -> Envelope:
    if job_id not in _jobs:
        raise HTTPException(status_code=404, detail="Job no encontrado.")
    return _jobs[job_id]


@app.post("/v1/report", status_code=202)
def report(req: ReportRequest) -> Envelope:
    result = _academic_report(req)
    job_id = _report_job_id(req)
    job_envelope = Envelope(
        result={
            "job_id": job_id,
            "status": "completed",
            "result": result,
        },
        trace=[
            TraceStep(
                paso=1,
                accion="Recibir paquete trazable del estudio",
                entrada=req.study_id,
                salida=f"{len(req.package)} bloques",
            ),
            TraceStep(
                paso=2,
                accion="Construir secciones academicas",
                salida=result["section_count"],
            ),
            TraceStep(
                paso=3,
                accion="Extraer fuentes y limitaciones",
                salida=len(result["references"]),
            ),
            TraceStep(
                paso=4,
                accion="Empaquetar borrador editable",
                salida=result["report_type"],
            ),
        ],
        evidence=[REPORT_EVIDENCE],
        meta=Meta(dataset_version=DATASET_VERSION),
    )
    _jobs[job_id] = job_envelope
    return Envelope(
        result={
            "job_id": job_id,
            "status": "completed",
            "format": req.format,
            "section_count": result["section_count"],
            "status_url": f"/v1/jobs/{job_id}",
        },
        trace=[
            TraceStep(
                paso=1,
                accion="Crear job de reporte academico",
                entrada=req.study_id,
                salida=job_id,
            ),
            TraceStep(
                paso=2,
                accion="Ejecutar job en memoria",
                salida="completed",
            ),
        ],
        evidence=[REPORT_EVIDENCE],
        meta=Meta(dataset_version=DATASET_VERSION),
    )


@app.post("/v1/validation")
def validation(req: ValidationRequest) -> Envelope:
    result = _quality_validation(req)
    return Envelope(
        result=result,
        trace=[
            TraceStep(
                paso=1,
                accion="Recibir hipotesis y evidencias",
                entrada=req.hypothesis,
                salida=result["evidence_summary"]["total"],
            ),
            TraceStep(
                paso=2,
                accion="Promediar confianza ponderada de evidencias",
                salida=f"{result['components']['evidence_confidence']}/100",
            ),
            TraceStep(
                paso=3,
                accion="Evaluar checks metodologicos",
                salida=f"{result['components']['methodology_completeness']}/100",
            ),
            TraceStep(
                paso=4,
                accion="Medir balance de soporte",
                salida=f"{result['components']['support_balance']}/100",
            ),
            TraceStep(
                paso=5,
                accion="Emitir sello de calidad",
                salida=f"{result['score']}/100 - {result['verdict']}",
            ),
        ],
        evidence=[QUALITY_SEAL_EVIDENCE],
        meta=Meta(dataset_version=DATASET_VERSION),
    )


@app.get("/inspector", response_class=HTMLResponse)
def inspector() -> str:
    """Panel de Inspección: el visor sin cajas negras (docs/03 §5)."""
    return INSPECTOR_HTML


@app.get("/aula", response_class=HTMLResponse)
def aula(codigo: str | None = None) -> str:
    """Panel Aula: modulo docente de investigacion de mercados (docs/07)."""
    access_code = os.environ.get("AULA_ACCESS_CODE")
    if access_code and codigo != access_code:
        return AULA_LOCKED_HTML
    return AULA_HTML


@app.get("/estudiante", response_class=HTMLResponse)
def estudiante(codigo: str | None = None) -> str:
    """Alias de /aula: mismo panel, URL corta para compartir con estudiantes."""
    return aula(codigo)
