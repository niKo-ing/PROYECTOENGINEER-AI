"""Métricas para Prometheus: protección de /metrics, tráfico HTTP por ruta y predicciones del modelo."""

import pytest
from fastapi.testclient import TestClient
from prometheus_client.parser import text_string_to_metric_families

from app.db import get_db
from app.main import app

PAIR = {"a": "Samsung Galaxy A54 128GB Negro", "b": "Celular Galaxy A54 5G 128 GB Negro"}
KEY = {"X-API-Key": "llave-de-prueba"}


@pytest.fixture()
def client(monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from app.db import Base

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)
    monkeypatch.setenv("ML_API_KEYS", "llave-de-prueba")
    monkeypatch.setenv("ML_RATE_LIMIT_PER_MINUTE", "1000")
    monkeypatch.delenv("METRICS_TOKEN", raising=False)
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.delenv("MATCH_MODEL_URL", raising=False)

    def override_db():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_db
    yield TestClient(app)
    app.dependency_overrides.pop(get_db, None)


def sample(text: str, name: str, **labels) -> float:
    total = 0.0
    for family in text_string_to_metric_families(text):
        for s in family.samples:
            if s.name == name and all(s.labels.get(k) == v for k, v in labels.items()):
                total += s.value
    return total


def test_metrics_open_in_development(client):
    response = client.get("/metrics")
    assert response.status_code == 200
    assert "todobarato_http_requests_total" in response.text


def test_metrics_hidden_in_production_without_token(client, monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    assert client.get("/metrics").status_code == 404


def test_metrics_require_the_token(client, monkeypatch):
    monkeypatch.setenv("METRICS_TOKEN", "secreto-de-prueba")
    assert client.get("/metrics").status_code == 401
    assert client.get("/metrics", headers={"Authorization": "Bearer otro"}).status_code == 401
    assert client.get("/metrics", headers={"Authorization": "Bearer secreto-de-prueba"}).status_code == 200


def test_http_requests_are_counted_by_route_template_and_status(client):
    before = client.get("/metrics").text
    client.get("/health")
    client.post("/api/v1/ml/match", json=PAIR)  # sin llave: 401
    client.get("/no-existe/123")
    after = client.get("/metrics").text
    assert sample(after, "todobarato_http_requests_total", route="/health", status="200") == sample(before, "todobarato_http_requests_total", route="/health", status="200") + 1
    assert sample(after, "todobarato_http_requests_total", route="/api/v1/ml/match", status="401") == sample(before, "todobarato_http_requests_total", route="/api/v1/ml/match", status="401") + 1
    # una URL desconocida no crea una serie propia
    assert "/no-existe/123" not in after
    assert sample(after, "todobarato_http_requests_total", route="sin_ruta", status="404") >= 1
    assert sample(after, "todobarato_http_request_duration_seconds_count", route="/health") >= 1


def test_predictions_and_model_latency_are_recorded(client):
    before = client.get("/metrics").text
    response = client.post("/api/v1/ml/match", json=PAIR, headers=KEY)
    assert response.status_code == 200
    decision = response.json()["decision"]
    after = client.get("/metrics").text
    assert sample(after, "todobarato_ml_predictions_total", decision=decision, mode="sync") == sample(before, "todobarato_ml_predictions_total", decision=decision, mode="sync") + 1
    assert sample(after, "todobarato_ml_model_latency_seconds_count", scorer="local") == sample(before, "todobarato_ml_model_latency_seconds_count", scorer="local") + 1
    assert sample(after, "todobarato_ml_probability_count") == sample(before, "todobarato_ml_probability_count") + 1
