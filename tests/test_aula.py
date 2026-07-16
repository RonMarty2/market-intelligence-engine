"""Pruebas del modulo Aula: muestreo, tabulacion cruzada y datos de practica.

No requieren microdatos censales (a diferencia de tests/test_census.py):
todo el modulo Aula opera sobre respuestas de encuesta, no sobre el censo.
"""

import pytest
from fastapi.testclient import TestClient

from mie.main import _analyze_question, _question_catalog, _question_definitions, app

SAMPLING_METHOD_IDS = {
    "aleatorio_simple",
    "sistematico",
    "estratificado",
    "conglomerados",
    "conveniencia",
    "cuotas",
    "juicio_experto",
    "bola_de_nieve",
}


@pytest.fixture(scope="module")
def client() -> TestClient:
    return TestClient(app)


# --------------------------------------------------------- catalogo de muestreo

def test_catalogo_muestreo_completo(client):
    response = client.get("/v1/survey/sampling-methods")
    assert response.status_code == 200
    methods = response.json()["result"]["methods"]
    ids = {m["id"] for m in methods}
    assert ids == SAMPLING_METHOD_IDS
    probabilisticos = {m["id"] for m in methods if m["tipo"] == "probabilistico"}
    assert probabilisticos == {
        "aleatorio_simple",
        "sistematico",
        "estratificado",
        "conglomerados",
    }
    for method in methods:
        assert method["error_comun"]


# ------------------------------------------------------- simulador de muestreo

def test_muestreo_sistematico_calcula_k_correcto(client):
    response = client.post(
        "/v1/survey/sampling-method",
        json={
            "method": "sistematico",
            "population_size": 4000,
            "sample_size": 200,
            "random_seed": 42,
        },
    )
    assert response.status_code == 200
    result = response.json()["result"]
    assert result["parameters"]["k"] == 4000 // 200
    assert 1 <= result["parameters"]["start"] <= result["parameters"]["k"]
    assert result["representativity_warning"] is None

    response_repeat = client.post(
        "/v1/survey/sampling-method",
        json={
            "method": "sistematico",
            "population_size": 4000,
            "sample_size": 200,
            "random_seed": 42,
        },
    )
    assert response_repeat.json()["result"]["parameters"] == result["parameters"]


def test_muestreo_estratificado_asigna_el_total_pedido(client):
    response = client.post(
        "/v1/survey/sampling-method",
        json={
            "method": "estratificado",
            "population_size": 4000,
            "sample_size": 197,
            "strata": [
                {"name": "Urbano", "population_share": 0.7},
                {"name": "Rural", "population_share": 0.3},
            ],
        },
    )
    assert response.status_code == 200
    allocation = response.json()["result"]["selection"]["strata_allocation"]
    assert sum(item["assigned_sample"] for item in allocation) == 197


def test_muestreo_aleatorio_simple_no_usa_pasos_de_bola_de_nieve(client):
    """Regresion: aleatorio_simple caia en la rama por defecto (bola de nieve)."""
    response = client.post(
        "/v1/survey/sampling-method",
        json={"method": "aleatorio_simple", "population_size": 4000, "sample_size": 196, "random_seed": 1},
    )
    assert response.status_code == 200
    result = response.json()["result"]
    assert result["tipo"] == "probabilistico"
    assert result["representativity_warning"] is None
    assert result["selection"]["selected_count"] == 196
    assert not any("bola de nieve" in step.lower() for step in result["procedure_steps"])


def test_muestreo_no_probabilistico_advierte_representatividad(client):
    response = client.post(
        "/v1/survey/sampling-method",
        json={"method": "conveniencia", "population_size": 4000, "sample_size": 20},
    )
    assert response.status_code == 200
    result = response.json()["result"]
    assert result["tipo"] == "no_probabilistico"
    assert result["representativity_warning"]


def test_muestreo_metodo_desconocido_da_error(client):
    response = client.post(
        "/v1/survey/sampling-method",
        json={"method": "inventado", "population_size": 100, "sample_size": 10},
    )
    assert response.status_code == 400


# --------------------------------------------------------- dataset de practica

def test_practice_dataset_genera_par_malo_bueno(client):
    response = client.post(
        "/v1/survey/practice-dataset",
        json={
            "scenario": "mascotas_premium",
            "quality": "ambos",
            "respondent_count": 40,
            "random_seed": 7,
        },
    )
    assert response.status_code == 200
    result = response.json()["result"]
    assert set(result["datasets"]) == {"malo", "bueno"}
    assert result["datasets"]["bueno"]["respondent_count"] == 40
    assert 5 <= result["datasets"]["malo"]["respondent_count"] <= 14

    malo_precio = result["datasets"]["malo"]["vista_rapida"]["precio_dispuesto"]
    bueno_precio = result["datasets"]["bueno"]["vista_rapida"]["precio_dispuesto"]
    assert malo_precio["coefficient_of_variation"] > bueno_precio["coefficient_of_variation"]
    assert malo_precio["decision_reliability"] == "baja"
    assert bueno_precio["decision_reliability"] == "alta"
    assert result["comparacion"]["conclusion"]


def test_practice_dataset_es_compatible_con_analyze(client):
    generated = client.post(
        "/v1/survey/practice-dataset",
        json={"scenario": "mascotas_premium", "quality": "bueno", "respondent_count": 20},
    ).json()["result"]
    dataset = generated["datasets"]["bueno"]

    response = client.post(
        "/v1/survey/analyze",
        json={
            "survey_id": dataset["survey_id"],
            "responses": dataset["responses"],
            "questions": generated["questions"],
        },
    )
    assert response.status_code == 200
    assert response.json()["result"]["response_count"] == 20


def test_practice_dataset_escenario_desconocido(client):
    response = client.post(
        "/v1/survey/practice-dataset",
        json={"scenario": "no_existe", "quality": "bueno"},
    )
    assert response.status_code == 400


# --------------------------------------------------------------- crosstab

def test_crosstab_valores_conocidos_2x2():
    """Tabla 2x2 con chi-cuadrado calculado a mano: obs [[10,20],[20,10]], exp=15 en las 4 celdas."""
    rows = (
        [{"a": "x", "b": "p"}] * 10
        + [{"a": "x", "b": "q"}] * 20
        + [{"a": "y", "b": "p"}] * 20
        + [{"a": "y", "b": "q"}] * 10
    )
    from mie.main import CrosstabRequest, _survey_crosstab

    request = CrosstabRequest(survey_id="manual", responses=rows, row_question="a", column_question="b")
    result = _survey_crosstab(request)
    assert result["chi_square"] == pytest.approx(6.6667, abs=0.001)
    assert result["degrees_of_freedom"] == 1
    assert result["cramers_v"] == pytest.approx(0.3333, abs=0.001)
    assert result["significant"] is True


def test_crosstab_detecta_falacia_mayoria_mas_mayoria():
    """El ejemplo del docente: mayoria mujeres + mayoria dijo 'si' no implica que la
    mayoria de mujeres haya dicho 'si' -- aqui solo el 55.6% de las mujeres lo hizo."""
    rows = (
        [{"genero": "mujer", "compra": "si"}] * 50
        + [{"genero": "mujer", "compra": "no"}] * 40
        + [{"genero": "hombre", "compra": "si"}] * 10
    )
    from mie.main import CrosstabRequest, _survey_crosstab

    request = CrosstabRequest(
        survey_id="manual", responses=rows, row_question="genero", column_question="compra"
    )
    result = _survey_crosstab(request)
    assert any("falacia de 'mayoria + mayoria'" in w for w in result["warnings"])


def test_crosstab_no_marca_falacia_cuando_la_mayoria_si_coincide():
    rows = [{"genero": "mujer", "compra": "si"}] * 90 + [{"genero": "hombre", "compra": "no"}] * 10
    from mie.main import CrosstabRequest, _survey_crosstab

    request = CrosstabRequest(
        survey_id="manual", responses=rows, row_question="genero", column_question="compra"
    )
    result = _survey_crosstab(request)
    assert not any("falacia de 'mayoria + mayoria'" in w for w in result["warnings"])


def test_crosstab_pregunta_inexistente_da_error(client):
    generated = client.post(
        "/v1/survey/practice-dataset",
        json={"scenario": "mascotas_premium", "quality": "bueno", "respondent_count": 20},
    ).json()["result"]
    dataset = generated["datasets"]["bueno"]
    response = client.post(
        "/v1/survey/crosstab",
        json={
            "survey_id": dataset["survey_id"],
            "responses": dataset["responses"],
            "questions": generated["questions"],
            "row_question": "no_existe",
            "column_question": "genero",
        },
    )
    assert response.status_code == 400


# ------------------------------------------------- estadistica descriptiva

def test_analyze_question_calcula_moda_y_desviacion():
    rows = [{"precio": value} for value in [10, 10, 20, 30, 40]]
    catalog = _question_catalog(
        _question_definitions([{"id": "precio", "text": "Precio", "type": "number"}])
    )
    analysis, _ = _analyze_question("precio", rows, catalog)
    summary = analysis["summary"]
    assert summary["mode"] == 10
    assert summary["stdev"] == pytest.approx(13.038, abs=0.01)
    assert summary["decision_reliability"] in {"alta", "baja"}


def test_analyze_question_sin_moda_cuando_todos_distintos():
    rows = [{"precio": value} for value in [10, 20, 30, 40]]
    catalog = _question_catalog(
        _question_definitions([{"id": "precio", "text": "Precio", "type": "number"}])
    )
    analysis, _ = _analyze_question("precio", rows, catalog)
    assert analysis["summary"]["mode"] is None


# ---------------------------------------- tamano de muestra y boleta sin censo

def test_sample_size_quick_sin_censo(client):
    response = client.post(
        "/v1/survey/sample-size-quick",
        json={
            "population_size": 12000,
            "confidence_level": 0.95,
            "margin_error": 0.05,
            "expected_proportion": 0.5,
            "expected_response_rate": 0.7,
        },
    )
    assert response.status_code == 200
    result = response.json()["result"]
    assert result["population_count"] == 1
    item = result["results"][0]
    assert item["population_size"] == 12000
    assert item["sample"]["completed_responses_required"] > 0
    assert item["sample"]["invitations_required"] >= item["sample"]["completed_responses_required"]
    assert item["sample"]["infinite_population_estimate"] > 0
    assert item["sample"]["comparison_note"]


def test_sample_size_quick_coincide_con_formula_geografica():
    """Con la misma poblacion objetivo, la version rapida y la formula interna coinciden."""
    from mie.main import SampleSizeQuickRequest, _sample_size_formula, _survey_sample_size_quick

    quick = _survey_sample_size_quick(
        SampleSizeQuickRequest(population_size=4000, confidence_level=0.95, margin_error=0.05)
    )
    formula = _sample_size_formula(4000, 0.95, 0.05, 0.5, 0.7)
    assert quick["results"][0]["sample"]["completed_responses_required"] == formula["completed_responses"]


def test_sample_size_quick_finita_e_infinita_casi_iguales_con_poblacion_grande(client):
    """Con una poblacion grande, finita e infinita deben ser casi iguales (tal como se enseña)."""
    response = client.post(
        "/v1/survey/sample-size-quick",
        json={"population_size": 500000, "confidence_level": 0.95, "margin_error": 0.05},
    )
    sample = response.json()["result"]["results"][0]["sample"]
    finita = sample["completed_responses_required"]
    infinita = sample["infinite_population_estimate"]
    assert abs(finita - infinita) / infinita <= 0.05


def test_sample_size_quick_multipoblacion(client):
    """Dos poblaciones (ej. ninos que usan vs padres que compran) devuelven dos resultados."""
    response = client.post(
        "/v1/survey/sample-size-quick",
        json={
            "populations": [
                {"name": "Ninos", "role": "usuario", "population_size": 50000},
                {"name": "Padres de familia", "role": "comprador", "population_size": 250000},
            ],
            "confidence_level": 0.95,
            "margin_error": 0.05,
        },
    )
    assert response.status_code == 200
    result = response.json()["result"]
    assert result["population_count"] == 2
    names = {item["name"] for item in result["results"]}
    assert names == {"Ninos", "Padres de familia"}
    assert "Dos grupos" in result["guidance"]


def test_sample_size_quick_sin_poblacion_da_error(client):
    response = client.post("/v1/survey/sample-size-quick", json={})
    assert response.status_code == 400


def test_generate_quick_sin_censo(client):
    response = client.post(
        "/v1/survey/generate-quick",
        json={
            "population_size": 12000,
            "location_label": "Cochabamba",
            "objective": "Validar demanda de comida premium para mascotas",
            "business_idea": "Linea de comida premium para mascotas",
        },
    )
    assert response.status_code == 200
    result = response.json()["result"]
    assert result["population_count"] == 1
    item = result["results"][0]
    assert item["question_count"] > 0
    assert "Cochabamba" in item["blocks"][0]["questions"][0]["text"]


def test_generate_quick_usa_etiqueta_generica_si_no_se_da_zona(client):
    response = client.post(
        "/v1/survey/generate-quick",
        json={"population_size": 5000, "objective": "Validar una idea de negocio"},
    )
    assert response.status_code == 200
    result = response.json()["result"]
    assert result["location_label"] == "tu zona objetivo"


def test_generate_quick_multipoblacion_dos_boletas(client):
    """El caso de Diego: tenis ortopedicos -- ninos (usan) y padres (compran), dos boletas."""
    response = client.post(
        "/v1/survey/generate-quick",
        json={
            "populations": [
                {"name": "Ninos", "role": "usuario", "population_size": 50000},
                {"name": "Padres de familia", "role": "comprador", "population_size": 250000},
            ],
            "objective": "Validar demanda de tenis ortopedicos infantiles",
        },
    )
    assert response.status_code == 200
    result = response.json()["result"]
    assert result["population_count"] == 2
    assert len(result["results"]) == 2
    for item in result["results"]:
        assert item["question_count"] > 0


def test_generate_quick_tema_sensible_usa_preguntas_indirectas(client):
    response = client.post(
        "/v1/survey/generate-quick",
        json={
            "population_size": 5000,
            "objective": "Validar demanda de asesoria de imagen personal",
            "sensitive_topic": True,
        },
    )
    assert response.status_code == 200
    demand_block = next(
        block
        for block in response.json()["result"]["results"][0]["blocks"]
        if block["id"] == "demand"
    )
    interest_question = next(q for q in demand_block["questions"] if q["id"] == "interest_level")
    assert "Pregunta indirecta" in interest_question["rationale"]
    assert "tu entorno" in interest_question["text"]


# ------------------------------------------------------------------ /aula

def test_aula_sirve_html_sin_codigo_por_defecto(client):
    response = client.get("/aula")
    assert response.status_code == 200
    assert "Aula" in response.text


def test_aula_pide_codigo_si_esta_configurado(client, monkeypatch):
    monkeypatch.setenv("AULA_ACCESS_CODE", "clase123")
    try:
        locked = client.get("/aula")
        assert "Ingresa el codigo" in locked.text

        unlocked = client.get("/aula", params={"codigo": "clase123"})
        assert "Ingresa el codigo" not in unlocked.text
    finally:
        monkeypatch.delenv("AULA_ACCESS_CODE", raising=False)


def test_estudiante_es_alias_de_aula(client):
    aula_response = client.get("/aula")
    estudiante_response = client.get("/estudiante")
    assert estudiante_response.status_code == 200
    assert estudiante_response.text == aula_response.text
