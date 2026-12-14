import logging
import os
import threading
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI

from app import models  # noqa: F401 - registers SQLAlchemy models
from app.db import Base, SessionLocal, engine
from app.routers.products import router as products_router
from app.routers.categories import router as categories_router
from app.routers.user_profile import router as user_profile_router
from app.routers.ai import router as ai_router
from app.agent.security import enable_agent_rls
from app.routers.agent import router as agent_router
from app.routers.admin import router as admin_router
from app.routers.ml import router as ml_router
from app.routers.eventos import router as eventos_router
from app.routers.auth import router as auth_router
from app.routers.pc import router as pc_router
from app.routers.observability import router as observability_router
from app.routers.privacy import router as privacy_router
from app.observability.prometheus import PrometheusMiddleware, router as prometheus_router
from app.core.security_headers import SecurityHeadersMiddleware

log = logging.getLogger(__name__)


def _run_store_sync(store_id: int) -> None:
    """Callback invoked by the scheduler for each store sync job."""
    from app.ingestion.runner import IngestionRunner
    from app.models.catalog import Store
    from sqlalchemy import select

    db = SessionLocal()
    try:
        store = db.get(Store, store_id)
        if store is None or not store.sync_enabled:
            return

        config = store.sync_config or {}
        mode = config.get("mode", "urls")

        # Determine connector class from domain
        connector_cls = _get_connector_class(store.domain)
        if connector_cls is None:
            log.error("No connector registered for domain %s", store.domain)
            return

        runner = IngestionRunner()

        if mode == "discovery":
            # Discovery mode: categories → discover URLs → connector → pipeline
            categories = config.get("categories", [])
            if not categories:
                log.warning("Store %s has discovery mode but no categories", store.domain)
                return

            url_discovery = _get_url_discovery(store.domain)
            if url_discovery is None:
                log.error("No URL discovery registered for domain %s", store.domain)
                return

            mapper = _get_category_mapper(store.domain)
            from app.ingestion.category import CategoryFilter
            category_filter = CategoryFilter()

            log.info("Starting discovery sync for %s (%d categories)", store.domain, len(categories))
            run = runner.run_with_discovery(
                db=db,
                connector_factory=connector_cls,
                url_discovery=url_discovery,
                category_mapper=mapper,
                category_filter=category_filter,
                categories=categories,
                store_domain=store.domain,
                max_urls_per_category=config.get("max_urls_per_category", 20),
            )
        else:
            # Legacy mode: manual URL list
            urls = config.get("urls", [])
            if not urls:
                log.warning("Store %s has no URLs configured in sync_config", store.domain)
                return

            connector = connector_cls(urls=urls)
            log.info("Starting sync for %s (%d URLs)", store.domain, len(urls))
            run = runner.run(db, connector, urls)

        log.info(
            "Sync finished for %s: status=%s processed=%d errors=%d duration=%dms",
            store.domain, run.status, run.urls_processed, run.errors_count, run.duration_ms or 0,
        )
    except Exception:
        log.exception("Unhandled error in sync job for store_id=%d", store_id)
    finally:
        db.close()


def _get_connector_class(domain: str):
    """Map a store domain to its connector class. Returns None if unknown."""
    from app.ingestion.connectors.paris.connector import ParisConnector

    registry: dict[str, type] = {
        "www.paris.cl": ParisConnector,
    }
    return registry.get(domain)


def _get_url_discovery(domain: str):
    """Map a store domain to its URLDiscovery instance. Returns None if unknown."""
    from app.ingestion.connectors.paris.url_discovery import ParisURLDiscovery

    registry: dict[str, object] = {
        "www.paris.cl": ParisURLDiscovery(),
    }
    return registry.get(domain)


def _get_category_mapper(domain: str):
    """Map a store domain to its CategoryMapper."""
    from app.ingestion.category import CategoryMapper

    mappers = {
        "www.paris.cl": CategoryMapper.build("www.paris.cl", {
            "Computación": "notebooks",
            "Procesadores": "procesadores",
            "Tarjetas de Video": "tarjetas-graficas",
            "Memoria RAM": "memoria-ram",
            "SSD": "almacenamiento-ssd",
            "Monitores": "monitores",
            "Placas Madre": "placas-madre",
            "Escritorio": "pcs-de-escritorio",
            "Celulares": "celulares",
            "Consolas": "consolas",
        }),
    }
    return mappers.get(domain, CategoryMapper(domain))


def _warm_agent_checkpointer() -> None:
    """Abre el historial del agente al arrancar: la primera petición no paga la conexión (~3 s a Supabase)."""
    try:
        from app.agent.service import default_checkpointer

        default_checkpointer()
    except Exception:
        log.warning("No se pudo preparar el historial del agente al arrancar", exc_info=True)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """FastAPI lifespan — start/stop the ingestion scheduler."""
    from app.ingestion.scheduler import IngestionScheduler

    scheduler = IngestionScheduler(
        session_factory=SessionLocal,
        job_callback=_run_store_sync,
    )
    # Con varias réplicas detrás del balanceador solo el worker de ingesta programa las sincronizaciones:
    # las réplicas de la API arrancan con INGESTION_SCHEDULER_ENABLED=false para no duplicarlas.
    if os.getenv("INGESTION_SCHEDULER_ENABLED", "true").strip().lower() in {"1", "true", "yes", "on"}:
        try:
            scheduler.start()
        except Exception:
            log.warning("Ingestion scheduler could not start", exc_info=True)
    else:
        log.info("Ingestion scheduler disabled on this replica (INGESTION_SCHEDULER_ENABLED=false)")
    app.state.ingestion_scheduler = scheduler
    threading.Thread(target=_warm_agent_checkpointer, name="agent-warmup", daemon=True).start()
    if os.getenv("PC_SEED_ON_START", "true").strip().lower() in {"1", "true", "yes", "on"}:
        try:
            from app.pcbuilder.catalog import ensure_seeded

            with SessionLocal() as db:
                ensure_seeded(db)
        except Exception:
            log.warning("No se pudo sembrar el catálogo del armador", exc_info=True)
    from app.pcbuilder.solotodo_catalogo import catalogo_activo

    if catalogo_activo() == "solotodo" and os.getenv("SOLOTODO_SYNC", "true").strip().lower() in {"1", "true", "yes", "on"}:
        from app.pcbuilder.solotodo import sincronizar_periodicamente

        threading.Thread(target=sincronizar_periodicamente, name="solotodo-sync", daemon=True).start()
    if catalogo_activo() == "solotodo" and os.getenv("SOLOTODO_CATALOGO", "true").strip().lower() in {"1", "true", "yes", "on"}:
        from app.catalog.importar_solotodo import importar_periodicamente

        threading.Thread(target=importar_periodicamente, name="solotodo-catalogo", daemon=True).start()
    try:
        yield
    finally:
        scheduler.shutdown()


def create_app() -> FastAPI:
    app = FastAPI(title="TodoBarato AI", version="0.2.0", description="API REST de TodoBarato AI: catálogo (precios de tiendas chilenas vía SoloTodo), asistente (agente LangGraph) y modelo de emparejamiento de productos (/ml).", lifespan=lifespan)
    app.include_router(auth_router, prefix="/api/v1")
    app.include_router(products_router, prefix="/api/v1")
    app.include_router(pc_router, prefix="/api/v1")
    app.include_router(privacy_router, prefix="/api/v1")
    app.include_router(observability_router, prefix="/api/v1")
    app.include_router(categories_router, prefix="/api/v1")
    app.include_router(user_profile_router, prefix="/api/v1")
    app.include_router(ai_router, prefix="/api/v1")
    app.include_router(agent_router, prefix="/api/v1")
    app.include_router(ml_router, prefix="/api/v1")
    app.include_router(admin_router, prefix="/api/v1")
    app.include_router(eventos_router, prefix="/api/v1")
    app.include_router(prometheus_router)  # GET /metrics para Prometheus (protegido con METRICS_TOKEN)
    app.add_middleware(PrometheusMiddleware)
    app.add_middleware(SecurityHeadersMiddleware)  # nosniff, anti-clickjacking, no-referrer, no-store en /api

    @app.get("/health", tags=["system"])
    def health() -> dict[str, str]:
        # INSTANCIA, ZONA y ROL los fija el arranque de cada EC2 (IMDSv2): muestran qué instancia respondió detrás del
        # ALB. Fuera de AWS no existen y no se inventan.
        datos = {"status": "ok"}
        for clave, variable in (("instancia", "INSTANCIA"), ("zona", "ZONA"), ("rol", "ROL")):
            if valor := os.getenv(variable):
                datos[clave] = valor
        return datos

    return app


Base.metadata.create_all(bind=engine)
enable_agent_rls(engine)
app = create_app()
