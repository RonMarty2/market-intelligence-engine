"""Pruebas del almacén censal y de la API demográfica.

Las pruebas que requieren microdatos se saltan si el Parquet del
departamento no está descargado (scripts/fetch_census_data.py --deps 03).
"""

from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from mie.census.store import CensusError, CensusStore
from mie.geo_shapes import GeoShapeStore
from mie.main import app

DEP03 = Path("data/census/bo/cpv2024/v1/persona_dep03.parquet")
SHAPE_MUN = Path("data/geo/bo/municipios.geojson")
needs_dep03 = pytest.mark.skipif(
    not DEP03.exists(), reason="microdatos de Cochabamba no descargados"
)
needs_shapes = pytest.mark.skipif(
    not SHAPE_MUN.exists(), reason="GeoJSON municipal no generado"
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


def test_resolver_municipio_por_codigo_completo(store):
    unit = store.resolve_geo({"code": "BO-03-09-03"})
    assert unit.nombre_mun == "Tiquipaya"
    assert unit.code == "BO-03-09-03"


def test_resolver_departamento_por_codigo(store):
    unit = store.resolve_geo({"code": "BO-03"})
    assert unit.nombre_dep == "Cochabamba"
    assert unit.code == "BO-03"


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


@needs_dep03
def test_capa_visual_por_municipio(store):
    unit = store.resolve_geo({"department": "Cochabamba"})
    layer = store.population_map_layer(unit, [])
    tiquipaya = next(
        item for item in layer["items"] if item["municipality"] == "Tiquipaya"
    )
    assert layer["visual_type"] == "choropleth"
    assert layer["geo_level"] == "municipality"
    assert layer["metric"] == "population"
    assert len(layer["items"]) == 48
    assert layer["total"] == store.population(unit)
    assert tiquipaya["value"] == 61840
    assert 0 < tiquipaya["share"] < 1
    assert 0 < tiquipaya["intensity"] <= 1
    assert layer["encoding"]["join_key"] == "code"
    assert layer["encoding"]["geometry_status"] == "partial_geojson"
    assert tiquipaya["shape_url"] == "/v1/geo/BO-03-09-03/shape"


@needs_dep03
def test_capa_visual_segmentada_por_municipio(store):
    unit = store.resolve_geo({"department": "Cochabamba"})
    layer = store.population_map_layer(
        unit,
        [{"variable": "edad", "between": [5, 45]}],
    )
    tiquipaya = next(
        item for item in layer["items"] if item["municipality"] == "Tiquipaya"
    )
    assert layer["metric"] == "segment_size"
    assert layer["filters_applied"] == ["Filtro edad entre 5 y 45"]
    assert tiquipaya["value"] == 43239
    assert layer["total"] < store.population(unit)


# --------------------------------------------------------------------- API

def test_health(client):
    assert client.get("/health").json()["status"] == "ok"


def test_api_geo_envuelto(client):
    data = client.get("/v1/geo").json()
    assert {"result", "trace", "evidence", "meta"} <= data.keys()
    assert len(data["result"]["departments"]) == 9


def test_api_catalogo_censal_ampliado(client):
    data = client.get("/v1/census/catalog").json()
    result = data["result"]
    assert result["available_years"] == [1976, 1992, 2001, 2012, 2024]
    assert result["active_year"] == 2024
    tables_2024 = {
        table["name"]: table
        for year in result["years"]
        if year["year"] == 2024
        for table in year["tables"]
    }
    assert tables_2024["personas"]["status"] == "active"
    assert tables_2024["personas"]["variable_count"] >= 3
    assert any(
        variable["name"] == "p26_edad"
        for variable in tables_2024["personas"]["variables"]
    )
    assert "viviendas" in tables_2024
    assert data["trace"]
    assert data["evidence"]


def test_api_diccionario_variables_busqueda(client):
    data = client.get(
        "/v1/census/variables",
        params={"year": 2024, "table": "personas", "search": "educa"},
    ).json()
    variables = data["result"]["variables"]
    assert data["result"]["count"] >= 1
    assert any(item["name"] == "p41a_nivel" for item in variables)
    assert all(item["year"] == 2024 for item in variables)


def test_api_categorias_variable(client):
    data = client.get("/v1/census/variables/sexo/categories").json()
    assert data["result"]["categories"] == {"1": "Mujer", "2": "Hombre"}
    assert data["trace"][0]["accion"] == "Buscar categorias de variable censal"


def test_api_shape_departamento(client):
    response = client.get("/v1/geo/BO-03/shape")
    assert response.status_code == 200
    data = response.json()
    assert data["result"]["code"] == "BO-03"
    assert data["result"]["shape"]["type"] == "Feature"
    assert data["result"]["shape"]["geometry"]["type"] == "MultiPolygon"
    assert data["result"]["shape"]["properties"]["department"] == "Cochabamba"
    assert data["result"]["geometry_status"] == "available"
    assert data["evidence"][0]["confianza"] == 90


def test_api_shape_municipio(client):
    response = client.get("/v1/geo/BO-03-09-03/shape")
    assert response.status_code == 200
    data = response.json()
    props = data["result"]["shape"]["properties"]
    assert props["municipality"] == "Tiquipaya"
    assert props["province"] == "Quillacollo"
    assert props["department"] == "Cochabamba"


def test_api_shape_municipio_sin_cobertura(client):
    response = client.get("/v1/geo/BO-03-13-04/shape")
    assert response.status_code == 404
    assert "no tienen cobertura" in response.json()["detail"]


@needs_shapes
def test_area_shape_municipio_disponible():
    area = GeoShapeStore().area_km2("BO-03-09-03")
    assert area > 1


def test_inspector_disponible(client):
    response = client.get("/inspector")
    assert response.status_code == 200
    assert "Panel de Inspeccion" in response.text
    assert "mapSvg" in response.text
    assert "metricMode" in response.text
    assert "Densidad poblacional" in response.text
    assert "mapDetail" in response.text
    assert "missingShapes" in response.text
    assert "webappPackage" in response.text
    assert "snapshotJson" in response.text
    assert "/v1/visuals/market-snapshot" in response.text
    assert "marketSizing" in response.text
    assert "/v1/tam-sam-som" in response.text
    assert "Ticket promedio" in response.text
    assert "surveySample" in response.text
    assert "/v1/survey/sample-size" in response.text
    assert "Margen error" in response.text
    assert "surveyQuestionnaire" in response.text
    assert "/v1/survey/generate" in response.text
    assert "Objetivo encuesta" in response.text
    assert "surveyAnalysis" in response.text
    assert "/v1/survey/import" in response.text
    assert "/v1/survey/analyze" in response.text
    assert "competitionMatrix" in response.text
    assert "/v1/competition" in response.text
    assert "digitalSignals" in response.text
    assert "/v1/signals" in response.text
    assert "simulationPanel" in response.text
    assert "/v1/simulation" in response.text
    assert "status_url" in response.text
    assert "qualitySeal" in response.text
    assert "/v1/validation" in response.text
    assert "academicReport" in response.text
    assert "/v1/report" in response.text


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
def test_api_capa_visual_lista_para_mapa(client):
    response = client.post(
        "/v1/visuals/population-map",
        json={
            "geo": {"department": "Cochabamba"},
            "filters": [{"variable": "edad", "between": [5, 45]}],
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert {"result", "trace", "evidence", "meta"} <= data.keys()
    assert data["result"]["visual_type"] == "choropleth"
    assert data["result"]["geo_level"] == "municipality"
    assert data["result"]["metric"] == "segment_size"
    assert data["result"]["encoding"]["value_field"] == "value"
    assert data["result"]["encoding"]["shape_url_field"] == "shape_url"
    assert len(data["result"]["items"]) == 48
    assert len(data["trace"]) == 4
    assert data["evidence"][0]["confianza"] == 95


@needs_dep03
@needs_shapes
def test_api_capa_densidad_lista_para_mapa(client):
    response = client.post(
        "/v1/visuals/population-density-map",
        json={"geo": {"department": "Cochabamba"}},
    )
    assert response.status_code == 200
    data = response.json()
    layer = data["result"]
    tiquipaya = next(
        item for item in layer["items"] if item["municipality"] == "Tiquipaya"
    )
    assert layer["metric"] == "population_density_per_km2"
    assert layer["encoding"]["value_field"] == "density_per_km2"
    assert layer["encoding"]["area_field"] == "area_km2"
    assert layer["encoding"]["population_field"] == "population"
    assert tiquipaya["population"] == 61840
    assert tiquipaya["area_km2"] > 0
    assert tiquipaya["density_per_km2"] > 0
    assert tiquipaya["value"] == tiquipaya["density_per_km2"]
    assert len(data["trace"]) == 4
    assert len(data["evidence"]) == 2


@needs_dep03
def test_api_agregacion_censal_conteo_municipal(client):
    response = client.post(
        "/v1/census/aggregate",
        json={
            "year": 2024,
            "table": "personas",
            "geo_level": "municipal",
            "geo": {"department": "Cochabamba"},
            "aggregation": "conteo",
            "include_map": True,
        },
    )
    assert response.status_code == 200
    data = response.json()
    result = data["result"]
    tiquipaya = next(item for item in result["rows"] if "Tiquipaya" in item["label"])
    assert result["aggregation"] == "conteo"
    assert result["visual_type"] == "choropleth"
    assert result["map"]["encoding"]["join_key"] == "code"
    assert tiquipaya["value"] == 61840
    assert len(data["trace"]) == 4
    assert data["evidence"]


@needs_dep03
def test_api_agregacion_porcentaje_categoria(client):
    response = client.post(
        "/v1/census/aggregate",
        json={
            "year": 2024,
            "table": "personas",
            "geo_level": "municipal",
            "geo": {"code": "BO-03-09-03"},
            "variable": "sexo",
            "aggregation": "porcentaje_categoria",
            "category": "mujer",
        },
    )
    assert response.status_code == 200
    result = response.json()["result"]
    assert result["aggregation"] == "porcentaje_categoria"
    assert result["rows"][0]["code"] == "BO-03-09-03"
    assert 0 < result["rows"][0]["value"] < 100


@needs_dep03
def test_api_agregacion_media_con_mapa(client):
    response = client.post(
        "/v1/census/aggregate",
        json={
            "year": 2024,
            "table": "personas",
            "geo_level": "municipal",
            "geo": {"department": "Cochabamba"},
            "variable": "edad",
            "aggregation": "media",
            "include_map": True,
            "classification": "intervalos_iguales",
        },
    )
    assert response.status_code == 200
    result = response.json()["result"]
    assert result["variable"]["name"] == "p26_edad"
    assert result["map"]["legend"]["classification"]["method"] == "intervalos_iguales"
    assert result["map"]["legend"]["max"] > 0


@needs_dep03
def test_api_mapa_censal_por_variable_para_frontend(client):
    response = client.post(
        "/v1/visuals/census-map",
        json={
            "year": 2024,
            "table": "personas",
            "geo_level": "municipal",
            "geo": {"department": "Cochabamba"},
            "variable": "edad",
            "aggregation": "media",
            "classification": "intervalos_iguales",
        },
    )
    assert response.status_code == 200
    data = response.json()
    result = data["result"]
    tiquipaya = next(item for item in result["items"] if "Tiquipaya" in item["label"])
    assert result["visual_type"] == "choropleth"
    assert result["advanced_mode"] == "predefined_aggregations_only"
    assert result["encoding"]["join_key"] == "code"
    assert result["encoding"]["shape_url_field"] == "shape_url"
    assert result["variable"]["name"] == "p26_edad"
    assert tiquipaya["shape_url"] == "/v1/geo/BO-03-09-03/shape"
    assert len(data["trace"]) == 4
    assert len(data["evidence"]) == 2


def test_api_agregacion_rechaza_variable_inexistente(client):
    response = client.post(
        "/v1/census/aggregate",
        json={
            "year": 2024,
            "table": "personas",
            "geo_level": "municipal",
            "variable": "ingresos",
            "aggregation": "media",
        },
    )
    assert response.status_code == 400
    assert "Variable censal no encontrada" in response.json()["detail"]


def test_api_agregacion_rechaza_tabla_no_activa(client):
    response = client.post(
        "/v1/census/aggregate",
        json={
            "year": 2012,
            "table": "personas",
            "geo_level": "departamental",
            "aggregation": "conteo",
        },
    )
    assert response.status_code == 400
    assert "aun no esta activa" in response.json()["detail"]


@needs_dep03
def test_api_resumen_academico_censal(client):
    response = client.post(
        "/v1/census/academic-summary",
        json={
            "title": "Edad promedio municipal",
            "aggregate": {
                "year": 2024,
                "table": "personas",
                "geo_level": "municipal",
                "geo": {"code": "BO-03-09-03"},
                "variable": "edad",
                "aggregation": "media",
            },
        },
    )
    assert response.status_code == 200
    result = response.json()["result"]
    assert "CPV-2024" in result["paragraph"]
    assert "| Unidad | Valor | Registros |" in result["markdown_table"]
    assert "Fuente sugerida" in result["ready_block"]


def test_api_timeseries_declara_no_soportado(client):
    response = client.post(
        "/v1/census/timeseries",
        json={"variable": "nivel_educativo", "years": [2012, 2024]},
    )
    assert response.status_code == 200
    assert response.json()["result"]["status"] == "not_supported_yet"


@needs_dep03
@needs_shapes
def test_api_paquete_visual_para_webapp(client):
    response = client.post(
        "/v1/visuals/market-snapshot",
        json={
            "geo": {"code": "BO-03-09-03"},
            "filters": [{"variable": "edad", "between": [5, 45]}],
            "top_n": 5,
        },
    )
    assert response.status_code == 200
    data = response.json()
    result = data["result"]
    assert result["package_type"] == "visual_market_snapshot"
    assert result["geo"]["municipality"] == "Tiquipaya"
    assert result["scope"]["department"] == "Cochabamba"
    assert result["headline"]["base_population"] == 61840
    assert result["headline"]["segment_size"] == 43239
    assert 0 < result["headline"]["segment_share"] < 1
    assert result["headline"]["density_per_km2"] > 0
    assert result["selected_municipality"]["population"]["value"] == 61840
    assert result["selected_municipality"]["segment"]["value"] == 43239
    assert len(result["rankings"]["population_top"]) == 5
    assert len(result["rankings"]["segment_top"]) == 5
    assert len(result["rankings"]["density_top"]) == 5
    assert result["geometry"]["coverage_status"] == "partial"
    assert result["geometry"]["missing"] == 1
    assert result["export_hints"]["map_join_key"] == "code"
    assert set(result["visuals"]) == {
        "population_map",
        "segment_map",
        "density_map",
    }
    assert len(data["trace"]) == 4
    assert len(data["evidence"]) == 2


@needs_dep03
def test_api_paquete_visual_requiere_municipio(client):
    response = client.post(
        "/v1/visuals/market-snapshot",
        json={"geo": {"code": "BO-03"}},
    )
    assert response.status_code == 400
    assert "municipio concreto" in response.json()["detail"]


@needs_dep03
def test_api_tam_sam_som_con_supuestos_visibles(client):
    response = client.post(
        "/v1/tam-sam-som",
        json={
            "geo": {"code": "BO-03-09-03"},
            "filters": [{"variable": "edad", "between": [5, 45]}],
            "currency": "BOB",
            "assumptions": {
                "average_ticket": 80,
                "purchase_frequency_per_year": 12,
                "serviceable_share": 0.65,
            },
            "scenarios": [
                {"name": "conservador", "capture_rate": 0.02},
                {"name": "esperado", "capture_rate": 0.05},
                {"name": "optimista", "capture_rate": 0.1},
            ],
        },
    )
    assert response.status_code == 200
    data = response.json()
    result = data["result"]
    expected = result["scenarios"][1]
    assert result["market_type"] == "tam_sam_som"
    assert result["currency"] == "BOB"
    assert result["segment_size"] == 43239
    assert result["scenario_count"] == 3
    assert expected["assumptions"]["annual_spend_per_customer"] == 960
    assert expected["tam"]["annual_value"] == 41509440
    assert expected["sam"]["annual_value"] == 26981136
    assert expected["som"]["annual_value"] == 1349056.8
    assert "formula" in expected["tam"]
    assert len(data["trace"]) == 4
    assert len(data["evidence"]) == 2
    assert data["evidence"][1]["confianza"] == 55


@needs_dep03
def test_api_tam_sam_som_permite_escenario_con_override(client):
    response = client.post(
        "/v1/tam-sam-som",
        json={
            "geo": {"code": "BO-03-09-03"},
            "filters": [{"variable": "edad", "between": [5, 45]}],
            "assumptions": {
                "average_ticket": 100,
                "purchase_frequency_per_year": 10,
                "serviceable_share": 0.5,
            },
            "scenarios": [
                {"name": "bajo", "capture_rate": 0.01},
                {
                    "name": "medio",
                    "capture_rate": 0.03,
                    "average_ticket": 120,
                    "serviceable_share": 0.6,
                },
                {"name": "alto", "capture_rate": 0.08},
            ],
        },
    )
    assert response.status_code == 200
    medium = response.json()["result"]["scenarios"][1]
    assert medium["assumptions"]["average_ticket"] == 120
    assert medium["assumptions"]["serviceable_share"] == 0.6
    assert medium["assumptions"]["purchase_frequency_per_year"] == 10


@needs_dep03
def test_api_tamano_muestra_sobre_segmento(client):
    response = client.post(
        "/v1/survey/sample-size",
        json={
            "geo": {"code": "BO-03-09-03"},
            "filters": [{"variable": "edad", "between": [5, 45]}],
            "confidence_level": 0.95,
            "margin_error": 0.05,
            "expected_proportion": 0.5,
            "expected_response_rate": 0.7,
        },
    )
    assert response.status_code == 200
    data = response.json()
    result = data["result"]
    assert result["survey_type"] == "sample_size"
    assert result["target_population"] == 43239
    assert result["parameters"]["z_score"] == 1.96
    assert result["sample"]["completed_responses_required"] == 381
    assert result["sample"]["invitations_required"] == 545
    assert "finite_population" in result["formula"]
    assert len(data["trace"]) == 4
    assert len(data["evidence"]) == 2
    assert data["evidence"][1]["confianza"] == 85


@needs_dep03
def test_api_tamano_muestra_confianza_no_soportada(client):
    response = client.post(
        "/v1/survey/sample-size",
        json={
            "geo": {"code": "BO-03-09-03"},
            "filters": [{"variable": "edad", "between": [5, 45]}],
            "confidence_level": 0.92,
        },
    )
    assert response.status_code == 400
    assert "0.90, 0.95 o 0.99" in response.json()["detail"]


@needs_dep03
def test_api_genera_cuestionario_base(client):
    response = client.post(
        "/v1/survey/generate",
        json={
            "geo": {"code": "BO-03-09-03"},
            "filters": [{"variable": "edad", "between": [5, 45]}],
            "objective": "validar un centro de natacion familiar",
            "business_idea": "centro de natacion en Tiquipaya",
            "confidence_level": 0.95,
            "margin_error": 0.05,
            "expected_response_rate": 0.7,
        },
    )
    assert response.status_code == 200
    data = response.json()
    result = data["result"]
    block_ids = {block["id"] for block in result["blocks"]}
    questions = [
        question
        for block in result["blocks"]
        for question in block["questions"]
    ]
    assert result["survey_type"] == "questionnaire_draft"
    assert result["geo"]["municipality"] == "Tiquipaya"
    assert result["target_segment"]["target_population"] == 43239
    assert result["sample"]["completed_responses_required"] == 381
    assert result["sample"]["invitations_required"] == 545
    assert result["question_count"] == 10
    assert {
        "screening",
        "demand",
        "pricing",
        "channels",
        "competition",
        "open_feedback",
    } <= block_ids
    assert any(question["maps_to"] == "purchase_interest" for question in questions)
    assert result["export_hints"]["editable"] is True
    assert "telefonos" in result["export_hints"]["avoid_collecting"]
    assert len(data["trace"]) == 4
    assert len(data["evidence"]) == 3


@needs_dep03
def test_api_genera_cuestionario_sin_abiertas(client):
    response = client.post(
        "/v1/survey/generate",
        json={
            "geo": {"code": "BO-03-09-03"},
            "filters": [{"variable": "edad", "between": [5, 45]}],
            "objective": "validar comida premium para mascotas",
            "include_open_questions": False,
        },
    )
    assert response.status_code == 200
    result = response.json()["result"]
    assert result["question_count"] == 9
    assert "open_feedback" not in {block["id"] for block in result["blocks"]}


def test_api_importa_respuestas_csv_anonimiza(client):
    csv_text = "\n".join(
        [
            "Nombre,Correo,screen_age,interest_level,willingness_to_pay,preferred_channel,open_improvement",
            'Ana,ana@example.com,30,5,101 a 200,"WhatsApp; Redes sociales",Horarios flexibles',
            'Beto,beto@example.com,42,4,50 a 100,Redes sociales,"Que sea seguro y limpio"',
            'Ceci,ceci@example.com,25,5,101 a 200,WhatsApp,Profesores buenos',
        ]
    )
    response = client.post(
        "/v1/survey/import",
        json={
            "survey_id": "natacion-tiquipaya",
            "source": "google_forms_csv",
            "csv_text": csv_text,
            "questions": [
                {"id": "screen_age", "type": "number"},
                {
                    "id": "interest_level",
                    "type": "scale_1_5",
                    "maps_to": "purchase_interest",
                },
                {
                    "id": "willingness_to_pay",
                    "type": "single_choice",
                    "maps_to": "price_sensitivity",
                },
                {
                    "id": "preferred_channel",
                    "type": "multi_choice",
                    "maps_to": "channel_preference",
                },
                {"id": "open_improvement", "type": "open_text"},
            ],
        },
    )

    assert response.status_code == 200
    data = response.json()
    result = data["result"]
    assert result["survey_type"] == "response_import"
    assert result["rows_received"] == 3
    assert result["rows_imported"] == 3
    assert "Nombre" in result["quality"]["pii_columns_removed"]
    assert "Correo" in result["quality"]["pii_columns_removed"]
    assert result["quality"]["mapped_columns"]["interest_level"] == "interest_level"
    assert result["responses"][0]["answers"]["interest_level"] == "5"
    assert "Nombre" not in result["responses"][0]["answers"]
    assert result["idempotency_key"].startswith("survey:natacion-tiquipaya:")
    assert len(data["trace"]) == 4
    assert len(data["evidence"]) == 1


def test_api_analiza_respuestas_importadas(client):
    csv_text = "\n".join(
        [
            "Nombre,Correo,screen_age,interest_level,willingness_to_pay,preferred_channel,open_improvement",
            'Ana,ana@example.com,30,5,101 a 200,"WhatsApp; Redes sociales",Horarios flexibles',
            'Beto,beto@example.com,42,4,50 a 100,Redes sociales,"Que sea seguro y limpio"',
            'Ceci,ceci@example.com,25,5,101 a 200,WhatsApp,Profesores buenos',
        ]
    )
    import_response = client.post(
        "/v1/survey/import",
        json={
            "survey_id": "natacion-tiquipaya",
            "source": "google_forms_csv",
            "csv_text": csv_text,
            "questions": [
                {"id": "screen_age", "type": "number"},
                {
                    "id": "interest_level",
                    "type": "scale_1_5",
                    "maps_to": "purchase_interest",
                },
                {
                    "id": "willingness_to_pay",
                    "type": "single_choice",
                    "maps_to": "price_sensitivity",
                },
                {
                    "id": "preferred_channel",
                    "type": "multi_choice",
                    "maps_to": "channel_preference",
                },
                {"id": "open_improvement", "type": "open_text"},
            ],
        },
    )
    response = client.post(
        "/v1/survey/analyze",
        json={"response_set": import_response.json()},
    )

    assert response.status_code == 200
    data = response.json()
    result = data["result"]
    questions = {question["id"]: question for question in result["questions"]}
    assert result["survey_type"] == "response_analysis"
    assert result["response_count"] == 3
    assert result["completeness"]["answer_rate"] == 1
    assert questions["interest_level"]["summary"]["average"] == 4.667
    assert questions["willingness_to_pay"]["distribution"][0]["value"] == "101 a 200"
    assert questions["preferred_channel"]["distribution"][0]["count"] == 2
    assert questions["open_improvement"]["top_terms"]
    assert any("Interes promedio" in finding for finding in result["key_findings"])
    assert len(data["trace"]) == 5
    assert len(data["evidence"]) == 2


def test_api_competencia_genera_matriz(client):
    response = client.post(
        "/v1/competition",
        json={
            "category": "centro de natacion familiar",
            "geo": {"code": "BO-03-09-03"},
            "target_segment": "familias con ninos y jovenes en Tiquipaya",
            "target_channels": ["WhatsApp", "Redes sociales", "Google"],
            "own_offer": {
                "name": "Aqua Familia",
                "location": "Tiquipaya",
                "offer": "clases familiares y horarios extendidos",
                "price_min": 120,
                "price_max": 180,
                "channels": ["WhatsApp", "Redes sociales"],
                "strengths": ["horarios flexibles", "enfoque familiar"],
                "weaknesses": ["marca nueva"],
                "source": "supuesto del estudio",
            },
            "competitors": [
                {
                    "name": "Piscina A",
                    "location": "Quillacollo",
                    "price_min": 100,
                    "price_max": 150,
                    "channels": ["Facebook", "WhatsApp"],
                    "strengths": ["precio bajo", "experiencia"],
                    "weaknesses": ["lejos de Tiquipaya"],
                    "rating": 4.2,
                    "review_count": 50,
                    "source": "ficha manual",
                },
                {
                    "name": "Club B",
                    "location": "Cochabamba",
                    "price_min": 200,
                    "price_max": 300,
                    "channels": ["Google"],
                    "strengths": ["infraestructura"],
                    "weaknesses": ["precio alto"],
                    "rating": 4.6,
                    "review_count": 80,
                    "source": "ficha manual",
                },
                {
                    "name": "Escuela C",
                    "location": "Sacaba",
                    "channels": ["Redes sociales"],
                    "strengths": ["profesores conocidos"],
                    "weaknesses": ["sin precio publicado"],
                },
            ],
        },
    )

    assert response.status_code == 200
    data = response.json()
    result = data["result"]
    assert result["market_type"] == "competition_matrix"
    assert result["competitor_count"] == 3
    assert len(result["matrix"]) == 4
    assert result["matrix"][0]["rank"] == 1
    assert result["benchmarks"]["own_offer_score"] is not None
    assert result["opportunities"]
    assert any("sin fuente" in risk for risk in result["risks"])
    assert len(data["trace"]) == 4
    assert len(data["evidence"]) == 1


def test_api_validacion_emite_sello_calidad(client):
    response = client.post(
        "/v1/validation",
        json={
            "hypothesis": "Existe demanda viable para un centro de natacion familiar en Tiquipaya",
            "evidence": [
                {
                    "title": "Segmento censal",
                    "source_type": "census",
                    "confidence_score": 95,
                    "supports": True,
                    "weight": 1.2,
                },
                {
                    "title": "Encuesta analizada",
                    "source_type": "survey",
                    "confidence_score": 75,
                    "supports": True,
                    "weight": 1,
                },
                {
                    "title": "Matriz competitiva",
                    "source_type": "competitor",
                    "confidence_score": 65,
                    "supports": True,
                    "weight": 0.8,
                },
                {
                    "title": "TAM/SAM/SOM",
                    "source_type": "market_sizing",
                    "confidence_score": 85,
                    "supports": True,
                    "weight": 1,
                },
                {
                    "title": "Simulacion Monte Carlo",
                    "source_type": "simulation",
                    "confidence_score": 70,
                    "supports": True,
                    "weight": 0.8,
                },
            ],
            "methodology_checks": {
                "has_census_segment": True,
                "has_market_sizing": True,
                "has_survey_sample": True,
                "has_survey_analysis": True,
                "has_competition_matrix": True,
                "has_simulation": True,
                "has_traceability": True,
                "no_personal_data": False,
            },
            "minimum_quality_score": 70,
        },
    )

    assert response.status_code == 200
    data = response.json()
    result = data["result"]
    assert result["validation_type"] == "quality_seal"
    assert result["score"] >= 80
    assert result["score_label"] == "fuerte"
    assert result["passes_minimum"] is True
    assert result["verdict"] == "hipotesis fuerte"
    assert result["evidence_summary"]["total"] == 5
    assert any(not item["passed"] for item in result["methodology"])
    assert result["issues"]
    assert len(data["trace"]) == 5
    assert len(data["evidence"]) == 1


def test_api_senales_digitales_agrega_fiabilidad(client):
    response = client.post(
        "/v1/signals",
        json={
            "topic": "centro de natacion familiar",
            "geo": {"code": "BO-03-09-03"},
            "signals": [
                {
                    "source_name": "Google Trends",
                    "source_type": "trends",
                    "metric": "search_interest_index",
                    "value": 72,
                    "baseline": 50,
                    "method": "consulta manual exportada",
                    "reliability": 80,
                    "url": "https://trends.google.com/",
                    "geo_label": "Cochabamba",
                },
                {
                    "source_name": "Google Maps",
                    "source_type": "maps",
                    "metric": "nearby_competitor_count",
                    "value": 6,
                    "baseline": 3,
                    "method": "conteo manual de resultados visibles",
                    "reliability": 70,
                    "url": "https://maps.google.com/",
                    "geo_label": "Tiquipaya",
                },
                {
                    "source_name": "Facebook publico",
                    "source_type": "social",
                    "metric": "monthly_mentions",
                    "value": 35,
                    "baseline": 20,
                    "method": "conteo manual permitido",
                    "reliability": 45,
                },
            ],
        },
    )

    assert response.status_code == 200
    data = response.json()
    result = data["result"]
    assert result["signal_type"] == "digital_signals"
    assert result["signal_count"] == 3
    assert result["reliable_signal_count"] == 2
    assert result["digital_interest_score"] >= 70
    assert result["signals"][0]["rank"] == 1
    assert "trends" in result["source_summary"]
    assert result["opportunities"]
    assert any("baja fiabilidad" in risk for risk in result["risks"])
    assert len(data["trace"]) == 5
    assert len(data["evidence"]) == 1


def test_api_simulacion_monte_carlo_crea_job(client):
    response = client.post(
        "/v1/simulation",
        json={
            "study_id": "natacion-tiquipaya",
            "kind": "market",
            "currency": "BOB",
            "n_runs": 10000,
            "seed": 123,
            "target_population": {
                "low": 35000,
                "expected": 43239,
                "high": 50000,
            },
            "annual_spend_per_customer": {
                "low": 600,
                "expected": 960,
                "high": 1440,
            },
            "serviceable_share": {
                "low": 0.45,
                "expected": 0.65,
                "high": 0.8,
            },
            "capture_rate": {
                "low": 0.02,
                "expected": 0.05,
                "high": 0.1,
            },
        },
    )

    assert response.status_code == 202
    created = response.json()["result"]
    assert created["status"] == "completed"
    assert created["job_id"].startswith("sim-")
    job_response = client.get(created["status_url"])
    assert job_response.status_code == 200
    data = job_response.json()
    result = data["result"]["result"]
    revenue = result["results"]["annual_revenue"]
    customers = result["results"]["captured_customers"]
    assert result["simulation_type"] == "monte_carlo_market"
    assert result["n_runs"] == 10000
    assert revenue["p5"] < revenue["p50"] < revenue["p95"]
    assert customers["p5"] < customers["p50"] < customers["p95"]
    assert set(result["scenarios"]) == {"pesimista", "esperado", "optimista"}
    assert len(data["trace"]) == 4
    assert len(data["evidence"]) == 1


def test_api_simulacion_rechaza_rango_invalido(client):
    response = client.post(
        "/v1/simulation",
        json={
            "target_population": {"low": 50000, "expected": 43239, "high": 35000},
            "annual_spend_per_customer": {"low": 600, "expected": 960, "high": 1440},
            "serviceable_share": {"low": 0.45, "expected": 0.65, "high": 0.8},
            "capture_rate": {"low": 0.02, "expected": 0.05, "high": 0.1},
        },
    )

    assert response.status_code == 400
    assert "low <= expected <= high" in response.json()["detail"]


def test_api_reporte_academico_crea_job(client):
    package = {
        "visual_snapshot": {
            "result": {
                "headline": {
                    "base_population": 61840,
                    "segment_size": 43239,
                    "segment_share": 0.699207,
                },
                "geo": {
                    "label": "Tiquipaya, provincia Quillacollo, Cochabamba",
                },
            },
            "evidence": [
                {
                    "fuente": "Censo CPV-2024",
                    "metodo": "Conteo censal",
                    "confianza": 95,
                    "limitaciones": "No mide demanda.",
                }
            ],
        },
        "tam_sam_som": {
            "result": {
                "currency": "BOB",
                "scenarios": [
                    {
                        "name": "esperado",
                        "tam": {"annual_value": 41509440},
                        "sam": {"annual_value": 26981136},
                        "som": {"annual_value": 1349056.8},
                    }
                ],
            },
            "evidence": [
                {
                    "fuente": "Supuestos comerciales",
                    "metodo": "TAM/SAM/SOM",
                    "confianza": 55,
                }
            ],
        },
        "survey_sample_size": {
            "result": {
                "sample": {
                    "completed_responses_required": 381,
                    "invitations_required": 545,
                }
            }
        },
        "survey_response_analysis": {
            "result": {
                "response_count": 3,
                "key_findings": ["Interes promedio declarado: 4.667 / 5."],
            }
        },
        "competition_matrix": {
            "result": {
                "competitor_count": 3,
                "matrix": [{"name": "Aqua Familia", "weighted_score": 82}],
                "opportunities": ["Diferenciar por cercania."],
                "risks": [],
            }
        },
        "digital_signals": {
            "result": {
                "digital_interest_score": 89,
                "digital_interest_label": "alta",
                "signal_count": 3,
                "reliable_signal_count": 2,
            }
        },
        "simulation": {
            "job": {
                "result": {
                    "result": {
                        "n_runs": 10000,
                        "scenarios": {
                            "pesimista": {
                                "annual_revenue": 825081.16,
                                "captured_customers": 800,
                            },
                            "esperado": {
                                "annual_revenue": 1407548.29,
                                "captured_customers": 1466,
                            },
                            "optimista": {
                                "annual_revenue": 2249980.74,
                                "captured_customers": 2300,
                            },
                        },
                    }
                }
            }
        },
        "quality_seal": {
            "result": {
                "score": 88,
                "score_label": "fuerte",
                "verdict": "hipotesis fuerte",
                "recommendations": ["Conservar limitaciones."],
            }
        },
    }
    response = client.post(
        "/v1/report",
        json={
            "study_id": "natacion-tiquipaya",
            "title": "Centro de natacion familiar en Tiquipaya",
            "hypothesis": "Existe demanda viable para un centro de natacion familiar en Tiquipaya",
            "package": package,
        },
    )

    assert response.status_code == 202
    created = response.json()["result"]
    assert created["job_id"].startswith("rep-")
    job_response = client.get(created["status_url"])
    assert job_response.status_code == 200
    data = job_response.json()
    result = data["result"]["result"]
    section_ids = {section["id"] for section in result["sections"]}
    assert result["report_type"] == "academic_market_chapter"
    assert result["section_count"] >= 10
    assert "population" in section_ids
    assert "simulation" in section_ids
    assert "Centro de natacion familiar" in result["markdown"]
    assert len(result["references"]) >= 2
    assert result["export_hints"]["editable"] is True
    assert len(data["trace"]) == 4
    assert len(data["evidence"]) == 1


@needs_dep03
def test_api_segmento_y_mapa_en_paralelo(client):
    def pedir_segmento():
        return client.post(
            "/v1/segment",
            json={
                "geo": {"code": "BO-03-09-03"},
                "filters": [{"variable": "edad", "between": [5, 45]}],
            },
        )

    def pedir_mapa():
        return client.post(
            "/v1/visuals/population-map",
            json={
                "geo": {"department": "Cochabamba"},
                "filters": [{"variable": "edad", "between": [5, 45]}],
            },
        )

    with ThreadPoolExecutor(max_workers=2) as executor:
        segment_response, map_response = [
            future.result()
            for future in (
                executor.submit(pedir_segmento),
                executor.submit(pedir_mapa),
            )
        ]

    assert segment_response.status_code == 200
    assert map_response.status_code == 200
    assert segment_response.json()["result"]["segment_size"] == 43239
    assert map_response.json()["result"]["total"] == 1388559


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
