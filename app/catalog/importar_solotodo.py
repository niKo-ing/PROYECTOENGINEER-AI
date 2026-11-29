"""Catálogo general desde SoloTodo: los productos de tecnología que hoy vende alguna tienda chilena.

    python -m app.catalog.importar_solotodo                          # las 13 categorías (~8 min a 1 consulta/s)
    python -m app.catalog.importar_solotodo --categorias 1 6 --maximo 50

Usa la API JSON pública de SoloTodo (no se raspa HTML), con una pausa entre consultas y el mismo User-Agent que el
armador. Por categoría: lista los productos disponibles (``/categories/<id>/browse/``, en el orden de popularidad de
SoloTodo), trae sus ofertas por tienda en lotes de 20 (``/products/available_entities/``) y publica solo las ofertas
vigentes de tiendas chilenas, nuevas y sin plan de telefonía. Un producto sin ninguna oferta así no entra al catálogo. Cada producto queda enlazado a
su id de SoloTodo (``solotodo_products``): una segunda importación actualiza precios en vez de duplicar, y lo que dejó
de venderse queda sin stock (el historial se conserva). Los precios son siempre los de las tiendas.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import re
import tempfile
import time
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
from sqlalchemy import func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.catalog import Category, Product, SoloTodoProduct, Store
from app.pcbuilder.solotodo import API, HEADERS, LOTE, MAPA, PAUSA_S, aplicar_ofertas, disponibles, tiendas_chilenas

log = logging.getLogger(__name__)

# Id de categoría en SoloTodo → slug de nuestra taxonomía (app/catalog/taxonomy.py). El orden es también el desempate
# de «Más populares» entre categorías: lo primero que se ve en el inicio son equipos completos, luego componentes.
CATEGORIAS: dict[int, str] = {
    1: "notebooks", 6: "celulares", 14: "tablets", 4: "monitores",
    3: "procesadores", 2: "tarjetas-graficas", 5: "placas-madre", 7: "memoria-ram", 39: "almacenamiento-ssd",
    8: "discos-duros", 9: "fuentes-de-poder", 10: "gabinetes", 12: "refrigeracion-pc",
}
POR_PAGINA = 50
# Campos «pretty_*» de SoloTodo que se muestran en la ficha; los demás no tienen etiqueta en español y se omiten
ETIQUETAS = {
    "pretty_ram": "Memoria RAM", "pretty_dedicated_video_card": "Tarjeta de video", "pretty_battery": "Batería",
    "pretty_dimensions": "Dimensiones", "pretty_weight": "Peso", "pretty_contrast": "Contraste", "pretty_brightness": "Brillo",
    "pretty_video_ports": "Puertos de video", "pretty_sequential_read_speed": "Lectura secuencial",
    "pretty_sequential_write_speed": "Escritura secuencial",
}
CANDADO_PG = 731_032  # una sola importación a la vez entre réplicas (el armador usa 731_031)


def _texto(valor: Any) -> str | None:
    if valor is None or isinstance(valor, (dict, list)):
        return None
    limpio = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", str(valor))).strip()
    return limpio if limpio and limpio.upper() not in {"N/A", "NONE", "-"} else None


def ficha(info: dict[str, Any]) -> dict[str, Any] | None:
    """Ficha legible (``Product.specs``): lo destacado de SoloTodo y los datos con etiqueta en español."""
    specs = info.get("specs") or {}
    items = [{"label": etiqueta, "value": valor} for clave, etiqueta in ETIQUETAS.items() if (valor := _texto(specs.get(clave)))]
    if parte := _texto(specs.get("part_number")):
        items.append({"label": "Número de parte", "value": parte})
    destacados = [t.strip() for t in (info.get("short_description") or "").split(",") if t.strip()][:6]
    if not items and not destacados:
        return None
    return {"highlights": destacados, "sections": [{"title": "Ficha", "items": items}] if items else []}


def listar(cliente: httpx.Client, categoria: int, maximo: int | None, pausa: float, por_pagina: int = POR_PAGINA) -> list[dict[str, Any]]:
    """Productos disponibles de una categoría de SoloTodo, en su orden de popularidad."""
    productos: list[dict[str, Any]] = []
    pagina = 1
    while maximo is None or len(productos) < maximo:
        if pagina > 1:
            time.sleep(pausa)
        respuesta = cliente.get(f"{API}/categories/{categoria}/browse/", params={"page_size": por_pagina, "page": pagina})
        respuesta.raise_for_status()
        datos = respuesta.json()
        resultados = datos.get("results") or []
        productos.extend(e["product"] for r in resultados for e in (r.get("product_entries") or [])[:1])
        if not resultados or len(productos) >= datos.get("count", 0):
            break
        pagina += 1
    return productos[:maximo] if maximo is not None else productos


def piezas_del_armador() -> dict[int, str]:
    """Id de SoloTodo → nombre de la pieza del armador: esas piezas se reutilizan en vez de duplicarse."""
    from app.pcbuilder.solotodo_catalogo import mapa_instantanea

    mapa = {**json.loads(MAPA.read_text(encoding="utf-8")), **mapa_instantanea()} if MAPA.exists() else mapa_instantanea()
    return {datos["solotodo_id"]: nombre for nombre, datos in mapa.items()}


def comparables(entidades: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Ofertas que se pueden comparar con el precio de compra de un equipo nuevo. Se excluyen los precios atados a un
    plan de telefonía (``cell_plan``: el equipo a $19.990 más la cuota mensual) y lo usado o reacondicionado."""
    return [
        e for e in entidades
        if not e.get("cell_plan") and str(e.get("condition") or "NewCondition").rsplit("/", 1)[-1] == "NewCondition"
    ]


def _chilenas(entidades: Iterable[dict[str, Any]], tiendas: dict[int, str]) -> bool:
    return any(
        e.get("store_id") in tiendas and e.get("is_visible", True) and (e.get("active_registry") or {}).get("is_available")
        for e in entidades
    )


def _enlazar(db: Session, info: dict[str, Any], categoria_st: int, armador: dict[int, str]) -> tuple[SoloTodoProduct, bool]:
    """El enlace del producto de SoloTodo: el que ya existe, la pieza del armador o un producto nuevo."""
    if enlace := db.get(SoloTodoProduct, info["id"]):
        return enlace, False
    producto = None
    if nombre := armador.get(info["id"]):
        candidato = db.scalar(select(Product).where(Product.name == nombre).limit(1))
        # Una pieza ya enlazada a otro producto de SoloTodo no se reutiliza (el enlace es uno a uno)
        if candidato is not None and db.scalar(select(SoloTodoProduct.solotodo_id).where(SoloTodoProduct.product_id == candidato.id)) is None:
            producto = candidato
    nuevo = producto is None
    if nuevo:
        producto = Product(name=str(info.get("name") or f"Producto {info['id']}")[:255])
        db.add(producto)
    enlace = SoloTodoProduct(solotodo_id=info["id"], product=producto, solotodo_category_id=categoria_st)
    db.add(enlace)
    return enlace, nuevo


def _completar(producto: Product, info: dict[str, Any], categoria: Category | None, nuevo: bool) -> None:
    """Datos de la ficha. A una pieza del armador no se le cambian nombre ni categoría (el armador los usa)."""
    marca = (info.get("brand") or {}).get("name")
    if nuevo:
        producto.brand = (marca or "")[:120] or None
        if marca and producto.name.lower().startswith(marca.lower()):
            producto.model = producto.name[len(marca):].strip()[:160] or None
        producto.category_id = categoria.id if categoria else None
    elif producto.category_id is None and categoria:
        producto.category_id = categoria.id
    if imagen := info.get("picture_url"):
        if producto.image_url != imagen:
            producto.image_url, producto.images = imagen, [imagen]
    if corto := _texto(info.get("short_description")):
        producto.description = producto.description or corto
    if nuevo or not producto.specs:
        producto.specs = ficha(info)


def importar(
    db: Session,
    cliente: httpx.Client | None = None,
    categorias: Iterable[int] | None = None,
    maximo: int | None = None,
    pausa: float = PAUSA_S,
    armador: dict[int, str] | None = None,
    por_pagina: int = POR_PAGINA,
) -> dict[str, Any]:
    """Importa o actualiza el catálogo. Guarda cada lote de productos (transacciones cortas: con SQLite no bloquea las
    escrituras de la app mientras se consulta SoloTodo); una categoría que falla no detiene las demás."""
    categorias = list(categorias or CATEGORIAS)
    armador = piezas_del_armador() if armador is None else armador
    propio = cliente is None
    cliente = cliente or httpx.Client(headers=HEADERS, timeout=60, follow_redirects=True)
    resumen: dict[str, Any] = {"categorias": 0, "listados": 0, "productos": 0, "nuevos": 0, "sin_stock": 0, "ofertas": 0, "errores": []}
    cache: dict[str, Store] = {}
    try:
        tiendas = tiendas_chilenas(cliente)
        slugs = {c.slug: c for c in db.scalars(select(Category))}
        for categoria_st in categorias:
            try:
                _importar_categoria(db, cliente, categoria_st, slugs.get(CATEGORIAS.get(categoria_st, "")), tiendas, cache,
                                    maximo, pausa, armador, por_pagina, resumen)
                db.commit()
                resumen["categorias"] += 1
            except (httpx.HTTPError, SQLAlchemyError, ValueError, KeyError) as error:
                db.rollback()
                cache.clear()  # una tienda creada en lo que se deshizo ya no existe
                log.warning("SoloTodo: no se pudo importar la categoría %s", categoria_st, exc_info=True)
                resumen["errores"].append({"categoria": categoria_st, "error": type(error).__name__})
            time.sleep(pausa)
    finally:
        if propio:
            cliente.close()
    log.info("Catálogo SoloTodo: %s", resumen)
    return resumen


def _importar_categoria(db, cliente, categoria_st, categoria, tiendas, cache, maximo, pausa, armador, por_pagina, resumen) -> None:
    infos = {info["id"]: info for info in listar(cliente, categoria_st, maximo, pausa, por_pagina)}
    puestos = {solotodo_id: puesto for puesto, solotodo_id in enumerate(infos, start=1)}
    resumen["listados"] += len(infos)
    ahora = datetime.now(timezone.utc)
    vistos: set[int] = set()
    ids = list(infos)
    for inicio in range(0, len(ids), LOTE):
        if inicio:
            time.sleep(pausa)
        lote = disponibles(cliente, ids[inicio:inicio + LOTE], pausa)  # primero la red, sin escribir en la base
        for item in lote:
            info = infos.get((item.get("product") or {}).get("id"))
            if info is None:
                continue
            entidades = comparables(item.get("entities") or [])
            if not _chilenas(entidades, tiendas) and db.get(SoloTodoProduct, info["id"]) is None:
                resumen["sin_stock"] += 1
                continue
            enlace, nuevo = _enlazar(db, info, categoria_st, armador)
            _completar(enlace.product, info, categoria, nuevo)
            db.flush()
            vistas, publicadas, _ = aplicar_ofertas(db, enlace.product, entidades, tiendas, cache, ahora)
            enlace.checked_at, enlace.rank = ahora, puestos[info["id"]]
            vistos.add(info["id"])
            resumen["nuevos"] += int(nuevo)
            resumen["productos"] += int(bool(vistas))
            resumen["ofertas"] += publicadas
        db.commit()
    if maximo is None:
        # Lo que ya no aparece en el listado de SoloTodo dejó de venderse: sus ofertas quedan sin stock
        for enlace in db.scalars(select(SoloTodoProduct).where(SoloTodoProduct.solotodo_category_id == categoria_st,
                                                               SoloTodoProduct.solotodo_id.not_in(vistos))):
            aplicar_ofertas(db, enlace.product, [], tiendas, cache, ahora)
            enlace.checked_at, enlace.rank = ahora, None


def importado_hace_poco(db: Session, horas: float) -> bool:
    ultima = db.scalar(select(func.max(SoloTodoProduct.checked_at)))
    if ultima is None:
        return False
    if ultima.tzinfo is None:
        ultima = ultima.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc) - ultima < timedelta(hours=horas * 0.8)


@contextmanager
def _turno() -> Iterator[bool]:
    """True si este proceso puede importar ahora. En Postgres, candado de sesión en una conexión propia (entre réplicas);
    en SQLite (una sola máquina), un archivo con ``flock`` que comparten los procesos de uvicorn."""
    from app.db import engine

    if engine.dialect.name == "postgresql":
        with engine.connect() as conexion:
            libre = bool(conexion.execute(text("SELECT pg_try_advisory_lock(:k)"), {"k": CANDADO_PG}).scalar())
            conexion.commit()  # el candado es de sesión: no deja una transacción abierta mientras dura la importación
            try:
                yield libre
            finally:
                if libre:
                    conexion.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": CANDADO_PG})
                    conexion.commit()
        return
    import fcntl

    with open(os.path.join(tempfile.gettempdir(), "solotodo-catalogo.lock"), "w") as archivo:
        try:
            fcntl.flock(archivo, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            yield False
            return
        yield True


def importar_periodicamente(horas: float | None = None) -> None:
    """Hilo de fondo en producción: importa al arrancar (tras una espera al azar) y luego cada ``SOLOTODO_CATALOGO_HORAS``
    horas (12 por defecto). Entre réplicas y procesos importa uno solo por ciclo. Un fallo solo se registra."""
    import random

    from app.db import SessionLocal

    horas = horas or float(os.getenv("SOLOTODO_CATALOGO_HORAS", "12"))
    time.sleep(random.uniform(30, 120))
    while True:
        try:
            with _turno() as puedo, SessionLocal() as db:
                if puedo and not importado_hace_poco(db, horas):
                    importar(db)
        except Exception:  # noqa: BLE001 — sin SoloTodo la app sigue con el último catálogo; se reintenta en el próximo ciclo
            log.warning("No se pudo importar el catálogo de SoloTodo", exc_info=True)
        time.sleep(horas * 3600)

if __name__ == "__main__":
    from app.db import SessionLocal

    parser = argparse.ArgumentParser(description="Importa el catálogo de tecnología con stock en Chile desde SoloTodo.")
    parser.add_argument("--categorias", type=int, nargs="*", help=f"ids de SoloTodo (por defecto: {sorted(CATEGORIAS)})")
    parser.add_argument("--maximo", type=int, help="máximo de productos por categoría (por defecto, todos)")
    argumentos = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    with SessionLocal() as sesion:
        print(json.dumps(importar(sesion, categorias=argumentos.categorias, maximo=argumentos.maximo), ensure_ascii=False, indent=1))
