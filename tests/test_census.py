"""Pruebas del almacén censal y de la API demográfica.

Las pruebas que requieren microdatos se saltan si el Parquet del
departamento no está descargado (scripts/fetch_census_data.py --deps 03).
"""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from mie.census.store import CensusError, CensusStore
from mie.main import app

DEP03 = Path("data/census/bo/cpv2024/v1/persona_dep03.parquet")
needs_dep03 = pytest.mark.skipif(
    not DEP03.exists(), reason="microdatos de Cochabamba no descargados"
)


@pytest.fixture(scope="module")
def store() -> CensusStore:
    return CensusStore()


@pytest.fixture(scope="module")
def client() -> TestClient:
    return TestClient(app)


# ------------------------------------------------------------- geografía

def test_geo_tree_completo(store):
    tree = store.geo_tree()
    assert len(tree) == 9
    municipios = sum(
        len(p["municipios"]) for d in tree for p in d["provincias"]
    )
    assert municipios == 343


def test_resolver_municipio_por_nombre(store):
    unit = store.resolve_geo({"municipality": "Tiquipaya"})
    assert (unit.idep, unit.iprov, unit.imun) == ("03", "09", "03")
    assert unit.nombre_dep == "Cochabamba"


def test_resolver_es_generico_no_solo_tiquipaya(store):
    for nombre in ("Sacaba", "El Alto", "Montero"):
        unit = store.resolve_geo({"municipality": nombre})
        assert unit.nombre_mun.lower() == nombre.lower()


def test_geo_inexistente(store):
    with pytest.raises(CensusError):
        store.resolve_geo({"municipality": "Gotham"})


# ------------------------------------------------- consultas con microdatos

@needs_dep03
def test_poblacion_tiquipaya_cpv2024(store):
    unit = store.resolve_geo({"municipality": "Tiquipaya"})
    assert store.population(unit) == 61840


@needs_dep03
def test_embudo_decreciente(store):
    unit = store.resolve_geo({"municipality": "Tiquipaya"})
    funnel = store.segment(
        unit,
        [
            {"variable": "edad", "between": [5, 45]},
            {"variable": "area", "equals": "urbana"},
        ],
    )
    counts = [f["conteo"] for f in funnel]
    assert counts[0] == 61840
    assert counts == sorted(counts, reverse=True)
    assert counts[-1] > 0


@needs_dep03
def test_filtro_categoria_por_nombre(store):
    unit = store.resolve_geo({"municipality": "Tiquipaya"})
    mujeres = store.segment(unit, [{"variable": "sexo", "equals": "mujer"}])
    hombres = store.segment(unit, [{"variable": "sexo", "equals": "hombre"}])
    assert mujeres[-1]["conteo"] + hombres[-1]["conteo"] == 61840


# --------------------------------------------------------------------- API

def test_health(client):
    assert client.get("/health").json()["status"] == "ok"


def test_api_geo_envuelto(client):
    data = client.get("/v1/geo").json()
    assert {"result", "trace", "evidence", "meta"} <= data.keys()
    assert len(data["result"]["departments"]) == 9


def test_inspector_disponible(client):
    response = client.get("/inspector")
    assert response.status_code == 200
    assert "Panel de Inspección" in response.text


@needs_dep03
def test_api_segment_con_trace_y_evidencia(client):
    response = client.post(
        "/v1/segment",
        json={
            "geo": {"municipality": "Tiquipaya"},
            "filters": [{"variable": "edad", "between": [5, 45]}],
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["result"]["base_population"] == 61840
    assert data["result"]["segment_size"] == 43239
    assert len(data["trace"]) >= 2
    assert data["evidence"][0]["confianza"] == 95
    assert data["meta"]["dataset_version"] == "bo/cpv2024/v1"


@needs_dep03
def test_api_variable_no_soportada(client):
    response = client.post(
        "/v1/segment",
        json={
            "geo": {"municipality": "Tiquipaya"},
            "filters": [{"variable": "ingresos", "equals": 1}],
        },
    )
    assert response.status_code == 400
    assert "no soportada" in response.json()["detail"]
