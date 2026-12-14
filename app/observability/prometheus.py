"""Métricas de la API en formato Prometheus para el monitoreo continuo con Prometheus + Grafana.

Qué se mide:

* Tráfico HTTP: solicitudes por ruta, método y código (``todobarato_http_requests_total``), latencia en un histograma
  con los cortes de los objetivos de servicio (``todobarato_http_request_duration_seconds``) y solicitudes en curso.
  La ruta es la plantilla (``/api/v1/ml/match``), no la URL con datos, para no inflar la cardinalidad ni guardar datos
  personales.
* Modelo de emparejamiento: predicciones por decisión, probabilidad, latencia de la llamada al modelo y errores.
* Proceso: CPU, memoria y descriptores (los agrega ``prometheus_client`` en Linux).

``GET /metrics`` lo lee Prometheus. Con ``METRICS_TOKEN`` definido exige ``Authorization: Bearer <token>``; en
producción (``APP_ENV=production``) sin token responde 404, para no exponer las métricas a internet por descuido.
"""

from __future__ import annotations

import hmac
import os
import time

from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest

# Cortes alineados con los objetivos: 500 ms (requisito), 800 ms (aviso) y 1,5 s (crítico).
LATENCY_BUCKETS = (0.025, 0.05, 0.1, 0.25, 0.5, 0.8, 1.0, 1.5, 2.5, 5.0, 10.0, 30.0)

HTTP_REQUESTS = Counter("todobarato_http_requests", "Solicitudes HTTP atendidas", ["method", "route", "status"])
HTTP_LATENCY = Histogram("todobarato_http_request_duration_seconds", "Latencia de punta a punta de cada solicitud", ["method", "route"], buckets=LATENCY_BUCKETS)
HTTP_IN_PROGRESS = Gauge("todobarato_http_requests_in_progress", "Solicitudes en curso")

ML_PREDICTIONS = Counter("todobarato_ml_predictions", "Predicciones del modelo de emparejamiento", ["decision", "mode"])
ML_PROBABILITY = Histogram("todobarato_ml_probability", "Probabilidad de «mismo producto» que entrega el modelo", buckets=(0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0))
ML_MODEL_LATENCY = Histogram("todobarato_ml_model_latency_seconds", "Latencia de la llamada al modelo (local o contenedor SageMaker)", ["scorer"], buckets=LATENCY_BUCKETS)
ML_MODEL_ERRORS = Counter("todobarato_ml_model_errors", "Llamadas al modelo que fallaron (el endpoint no respondió)", ["scorer"])

EXCLUDED = {"/metrics"}


def record_prediction(predictions: list[dict], mode: str) -> None:
    for p in predictions:
        ML_PREDICTIONS.labels(decision=str(p.get("decision", "desconocida")), mode=mode).inc()
        if isinstance(p.get("probability"), (int, float)):
            ML_PROBABILITY.observe(float(p["probability"]))


class PrometheusMiddleware:
    """Middleware ASGI: mide cada solicitud HTTP (también las que terminan en error o se transmiten por partes)."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope.get("path") in EXCLUDED:
            await self.app(scope, receive, send)
            return
        code = {"status": 500}
        seen = {"route": None}

        async def send_wrapper(message):
            if message["type"] == "http.response.start":
                code["status"] = message["status"]
                seen["route"] = _route_template(scope)  # mientras responde, FastAPI aún tiene la ruta en el scope
            await send(message)

        start = time.perf_counter()
        HTTP_IN_PROGRESS.inc()
        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            HTTP_IN_PROGRESS.dec()
            route = seen["route"] if seen["route"] not in (None, "sin_ruta") else _route_template(scope)
            method = scope.get("method", "GET")
            HTTP_REQUESTS.labels(method=method, route=route, status=str(code["status"])).inc()
            HTTP_LATENCY.labels(method=method, route=route).observe(time.perf_counter() - start)


def _route_template(scope) -> str:
    """Plantilla de la ruta que atendió la solicitud (``/api/v1/ml/match``), que el enrutador deja en el mismo scope.

    FastAPI reciente guarda la ruta completa (con el prefijo del router incluido) en ``scope["fastapi"]`` mientras
    atiende; las versiones anteriores, en ``route``. Sin ruta (404) se agrupa en ``sin_ruta`` para no crear una serie
    por URL.
    """
    fastapi_scope = scope.get("fastapi")
    context = fastapi_scope.get("effective_route_context") if isinstance(fastapi_scope, dict) else None
    for holder in (context, scope.get("route")):
        path = getattr(holder, "path_format", None) or getattr(holder, "path", None)
        if path:
            return path
    return "sin_ruta"


router = APIRouter(tags=["system"])


def _authorize(request: Request) -> None:
    token = os.getenv("METRICS_TOKEN", "").strip()
    if not token:
        if os.getenv("APP_ENV", "").strip().lower() == "production":
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Not Found")
        return
    given = request.headers.get("authorization", "")
    if not hmac.compare_digest(given.encode(), f"Bearer {token}".encode()):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Token de métricas inválido", headers={"WWW-Authenticate": "Bearer"})


@router.get("/metrics", include_in_schema=False)
def metrics(request: Request) -> Response:
    _authorize(request)
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
