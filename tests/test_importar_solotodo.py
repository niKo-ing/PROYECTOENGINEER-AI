"""Catálogo general desde SoloTodo: solo productos con stock en tiendas chilenas, sin duplicar y sin red."""

import httpx
import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.catalog.importar_solotodo import ficha, importar
from app.db import Base
from app.models.catalog import Category, PriceHistory, Product, SoloTodoProduct, StoreOffer

TIENDAS = [{"id": 12, "name": "PC Factory", "country_id": 1}, {"id": 99, "name": "Tienda de Perú", "country_id": 2}]
NOTEBOOK = {
    "id": 501, "name": "Lenovo LOQ 15AHP10 [83JG0019CL]", "brand": {"id": 801, "name": "Lenovo"},
    "picture_url": "https://media.solotodo.com/loq.png",
    "short_description": 'Ryzen 7, RTX 5060 8GB, pantalla 15.6" 144Hz',
    "specs": {"pretty_ram": "16 GB DDR5 (5600 MHz)", "pretty_brightness": "300 cd/m<sup>2</sup>", "part_number": "83JG0019CL",
              "pretty_algo_sin_etiqueta": "no se muestra"},
}
SIN_STOCK_CHILE = {"id": 502, "name": "Notebook solo en Perú", "brand": {"id": 1, "name": "Marca"}, "specs": {}}


def _entidad(tienda: int, precio: str, url: str, disponible: bool = True) -> dict:
    return {"id": tienda * 10, "store_id": tienda, "is_visible": True, "external_url": url,
            "condition": "https://schema.org/NewCondition",
            "active_registry": {"is_available": disponible, "offer_price": precio, "normal_price": precio}}


def _cliente(listados: dict[int, list[dict]], entidades: dict[int, list[dict]], fallan: set[int] = frozenset(),
            tiendas: list[dict] = TIENDAS) -> httpx.Client:
    def responder(pedido: httpx.Request) -> httpx.Response:
        ruta = pedido.url.path
        if ruta == "/stores/":
            return httpx.Response(200, json=tiendas)
        if ruta.startswith("/categories/") and ruta.endswith("/browse/"):
            categoria = int(ruta.split("/")[2])
            if categoria in fallan:
                return httpx.Response(503)
            productos = listados.get(categoria, [])
            tam, pagina = int(pedido.url.params["page_size"]), int(pedido.url.params["page"])
            trozo = productos[(pagina - 1) * tam: pagina * tam]
            return httpx.Response(200, json={"count": len(productos), "results": [{"product_entries": [{"product": p}]} for p in trozo]})
        if ruta == "/products/available_entities/":
            ids = [int(i) for i in pedido.url.params.get_list("ids")]
            return httpx.Response(200, json={"results": [{"product": {"id": i}, "entities": entidades.get(i, [])} for i in ids]})
        raise AssertionError(f"ruta inesperada: {ruta}")
    return httpx.Client(transport=httpx.MockTransport(responder), base_url="https://publicapi.solotodo.com")


@pytest.fixture
def Session():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    fabrica = sessionmaker(bind=engine)
    with fabrica() as db:
        db.add_all([Category(name="Notebooks", slug="notebooks"), Category(name="Celulares", slug="celulares")])
        db.commit()
    return fabrica


def _producto(db, solotodo_id: int) -> Product | None:
    enlace = db.get(SoloTodoProduct, solotodo_id)
    return enlace.product if enlace else None


def test_importa_solo_productos_con_stock_en_tiendas_chilenas(Session):
    entidades = {501: [_entidad(12, "999990.00", "https://www.pcfactory.cl/loq")], 502: [_entidad(99, "1000.00", "https://tienda.pe/x")]}
    with Session() as db:
        resumen = importar(db, cliente=_cliente({1: [NOTEBOOK, SIN_STOCK_CHILE]}, entidades), categorias=[1], pausa=0, armador={})
        assert resumen["productos"] == 1 and resumen["nuevos"] == 1 and resumen["sin_stock"] == 1 and resumen["errores"] == []
        producto = _producto(db, 501)
        assert producto.name == "Lenovo LOQ 15AHP10 [83JG0019CL]"  # el número de parte distingue configuraciones
        assert (producto.brand, producto.model) == ("Lenovo", "LOQ 15AHP10 [83JG0019CL]")
        assert producto.category_entity.slug == "notebooks"
        assert producto.image_url == "https://media.solotodo.com/loq.png"
        assert producto.description == 'Ryzen 7, RTX 5060 8GB, pantalla 15.6" 144Hz'
        oferta = producto.offers[0]
        assert (oferta.store.name, oferta.price, oferta.availability, oferta.source) == ("PC Factory", 999990, True, "solotodo")
        assert _producto(db, 502) is None


def test_ficha_legible_en_espanol_sin_html():
    datos = ficha(NOTEBOOK)
    assert datos["highlights"] == ["Ryzen 7", "RTX 5060 8GB", 'pantalla 15.6" 144Hz']
    items = {i["label"]: i["value"] for i in datos["sections"][0]["items"]}
    assert items == {"Memoria RAM": "16 GB DDR5 (5600 MHz)", "Brillo": "300 cd/m2", "Número de parte": "83JG0019CL"}
    assert ficha({"specs": {}}) is None


def test_segunda_importacion_actualiza_sin_duplicar_y_marca_sin_stock(Session):
    with Session() as db:
        importar(db, cliente=_cliente({1: [NOTEBOOK]}, {501: [_entidad(12, "999990.00", "https://www.pcfactory.cl/loq")]}), categorias=[1], pausa=0, armador={})
        resumen = importar(db, cliente=_cliente({1: [NOTEBOOK]}, {501: [_entidad(12, "949990.00", "https://www.pcfactory.cl/loq")]}), categorias=[1], pausa=0, armador={})
        assert resumen["nuevos"] == 0
        assert db.scalar(select(func.count()).select_from(Product)) == 1
        producto = _producto(db, 501)
        assert producto.offers[0].price == 949990
        assert [h.price for h in db.scalars(select(PriceHistory).order_by(PriceHistory.id))] == [999990, 949990]
        # Deja de venderse: la oferta queda sin stock (no se borra) y el producto no muestra precio
        importar(db, cliente=_cliente({1: [NOTEBOOK]}, {501: [_entidad(12, "949990.00", "https://www.pcfactory.cl/loq", disponible=False)]}),
                 categorias=[1], pausa=0, armador={})
        db.refresh(producto)
        assert producto.offers[0].availability is False and producto.lowest_price is None


def test_producto_que_sale_del_listado_queda_sin_stock(Session):
    with Session() as db:
        importar(db, cliente=_cliente({1: [NOTEBOOK]}, {501: [_entidad(12, "999990.00", "https://www.pcfactory.cl/loq")]}), categorias=[1], pausa=0, armador={})
        importar(db, cliente=_cliente({1: []}, {}), categorias=[1], pausa=0, armador={})
        assert _producto(db, 501).offers[0].availability is False


def test_reutiliza_la_pieza_del_armador_en_vez_de_duplicarla(Session):
    with Session() as db:
        pieza = Product(name="Lenovo LOQ 15AHP10", brand="Lenovo")
        db.add(pieza)
        db.commit()
        resumen = importar(db, cliente=_cliente({1: [NOTEBOOK]}, {501: [_entidad(12, "999990.00", "https://www.pcfactory.cl/loq")]}),
                           categorias=[1], pausa=0, armador={501: "Lenovo LOQ 15AHP10"})
        assert resumen["nuevos"] == 0
        assert _producto(db, 501).id == pieza.id
        assert pieza.name == "Lenovo LOQ 15AHP10"  # el nombre del armador no cambia


def test_maximo_por_categoria_y_paginas(Session):
    muchos = [{**NOTEBOOK, "id": 600 + i, "name": f"Notebook {i}"} for i in range(7)]
    entidades = {600 + i: [_entidad(12, "100000.00", f"https://www.pcfactory.cl/n{i}")] for i in range(7)}
    with Session() as db:
        resumen = importar(db, cliente=_cliente({1: muchos}, entidades), categorias=[1], maximo=5, pausa=0, armador={}, por_pagina=2)
        assert resumen["listados"] == 5 and resumen["productos"] == 5


def test_una_categoria_que_falla_no_detiene_las_demas(Session):
    celular = {**NOTEBOOK, "id": 700, "name": "Samsung Galaxy S25"}
    with Session() as db:
        resumen = importar(db, cliente=_cliente({6: [celular]}, {700: [_entidad(12, "799990.00", "https://www.pcfactory.cl/s25")]}, fallan={1}),
                           categorias=[1, 6], pausa=0, armador={})
        assert resumen["productos"] == 1
        assert [e["categoria"] for e in resumen["errores"]] == [1]
        assert _producto(db, 700).category_entity.slug == "celulares"
        assert db.scalar(select(func.count()).select_from(StoreOffer)) == 1


def test_orden_popular_sigue_el_puesto_de_solotodo(Session):
    from app.repositories.product_repository import ProductRepository

    primero, segundo = {**NOTEBOOK, "id": 801, "name": "Notebook popular"}, {**NOTEBOOK, "id": 802, "name": "Notebook barato"}
    entidades = {801: [_entidad(12, "900000.00", "https://www.pcfactory.cl/p")], 802: [_entidad(12, "300000.00", "https://www.pcfactory.cl/b")]}
    with Session() as db:
        db.add(Product(name="Notebook sin SoloTodo"))
        importar(db, cliente=_cliente({1: [primero, segundo]}, entidades), categorias=[1], pausa=0, armador={})
        assert [db.get(SoloTodoProduct, i).rank for i in (801, 802)] == [1, 2]
        buscar = ProductRepository(db).search
        populares, _ = buscar(query="Notebook", category=None, min_price_clp=None, max_price_clp=None, limit=10, offset=0, sort="popular")
        baratos, _ = buscar(query="Notebook", category=None, min_price_clp=None, max_price_clp=None, limit=10, offset=0)
        assert [p.name for p in populares] == ["Notebook popular", "Notebook barato"]
        assert [p.name for p in baratos] == ["Notebook barato", "Notebook popular"]


def test_dos_productos_de_solotodo_no_comparten_la_misma_pieza_del_armador(Session):
    otro = {**NOTEBOOK, "id": 503, "name": "Lenovo LOQ 15AHP10 [OTRA-CONFIG]"}
    entidades = {501: [_entidad(12, "999990.00", "https://www.pcfactory.cl/loq")], 503: [_entidad(12, "899990.00", "https://www.pcfactory.cl/loq2")]}
    with Session() as db:
        db.add(Product(name="Lenovo LOQ 15AHP10"))
        db.commit()
        resumen = importar(db, cliente=_cliente({1: [NOTEBOOK, otro]}, entidades), categorias=[1], pausa=0,
                           armador={501: "Lenovo LOQ 15AHP10", 503: "Lenovo LOQ 15AHP10"})
        assert resumen["errores"] == [] and resumen["productos"] == 2 and resumen["nuevos"] == 1
        assert _producto(db, 501).id != _producto(db, 503).id


def test_no_publica_precios_con_plan_de_telefonia_ni_reacondicionados(Session):
    celular = {**NOTEBOOK, "id": 900, "name": "Apple iPhone 15 (128 GB / Black)"}
    con_plan = {**_entidad(12, "19990.00", "https://tienda.cl/plan"), "cell_plan": {"id": 1, "name": "Plan Libre 1000 (con cuota de arriendo)"}}
    reacondicionado = {**_entidad(13, "649990.00", "https://reuse.cl/iphone"), "condition": "https://schema.org/RefurbishedCondition"}
    libre = _entidad(14, "699990.00", "https://tienda.cl/libre")
    tiendas = [*TIENDAS, {"id": 13, "name": "Reuse", "country_id": 1}, {"id": 14, "name": "Tienda Libre", "country_id": 1}]
    with Session() as db:
        importar(db, cliente=_cliente({6: [celular]}, {900: [con_plan, reacondicionado, libre]}, tiendas=tiendas), categorias=[6], pausa=0, armador={})
        producto = _producto(db, 900)
        assert [(o.store.name, o.price) for o in producto.offers] == [("Tienda Libre", 699990)]
        assert producto.lowest_price == 699990


def test_a_igual_puesto_primero_equipos_completos(Session):
    from app.repositories.product_repository import ProductRepository

    celular, notebook = {**NOTEBOOK, "id": 811, "name": "Equipo celular"}, {**NOTEBOOK, "id": 812, "name": "Equipo notebook"}
    entidades = {811: [_entidad(12, "500000.00", "https://www.pcfactory.cl/c")], 812: [_entidad(12, "900000.00", "https://www.pcfactory.cl/n")]}
    with Session() as db:
        # El celular se importa primero (id menor), pero los notebooks van antes en el inicio
        importar(db, cliente=_cliente({6: [celular], 1: [notebook]}, entidades), categorias=[6, 1], pausa=0, armador={})
        populares, _ = ProductRepository(db).search(query="Equipo", category=None, min_price_clp=None, max_price_clp=None,
                                                    limit=10, offset=0, sort="popular")
        assert [p.name for p in populares] == ["Equipo notebook", "Equipo celular"]
