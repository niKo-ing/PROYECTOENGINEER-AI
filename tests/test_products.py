from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base, get_db
from app.main import app
from app.models.catalog import Category, CategorySpecificationDefinition, PriceHistory, Product, ProductSpecValue, ProductSpecValueHistory, Store, StoreOffer

engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSession = sessionmaker(bind=engine)
Base.metadata.create_all(engine)


def override_get_db():
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()


client = TestClient(app)


def setup_function():
    app.dependency_overrides[get_db] = override_get_db
    with TestingSession() as db:
        for model in (PriceHistory, StoreOffer, ProductSpecValueHistory, ProductSpecValue, Product, Store, CategorySpecificationDefinition, Category):
            db.execute(delete(model))
        db.commit()


def teardown_function():
    app.dependency_overrides.pop(get_db, None)


def test_create_and_filter_products():
    created = client.post("/api/v1/products", json={"name": "Notebook Gamer", "brand": "Solo", "category": "notebook", "price_clp": 899990, "rating": 4.5})
    assert created.status_code == 201

    result = client.get("/api/v1/products", params={"query": "gamer", "max_price_clp": 900000})
    assert result.status_code == 200
    assert result.json()["total"] == 1
    assert result.json()["items"][0]["name"] == "Notebook Gamer"


def test_product_not_found():
    response = client.get("/api/v1/products/9999")
    assert response.status_code == 404


def test_el_listado_muestra_solo_productos_con_stock_salvo_que_se_pida():
    with TestingSession() as db:
        tienda = Store(name="PC Factory", domain="www.pcfactory.cl")
        con_stock, agotado = Product(name="Notebook con stock"), Product(name="Notebook agotado")
        db.add_all([
            tienda, con_stock, agotado,
            StoreOffer(product=con_stock, store=tienda, price=500000, currency="CLP", url="https://www.pcfactory.cl/a", availability=True),
            StoreOffer(product=agotado, store=tienda, price=400000, currency="CLP", url="https://www.pcfactory.cl/b", availability=False),
        ])
        db.commit()

    def nombres(**params):
        respuesta = client.get("/api/v1/products", params={"query": "Notebook", **params})
        assert respuesta.status_code == 200
        return sorted(p["name"] for p in respuesta.json()["items"])

    assert nombres() == ["Notebook con stock"]
    assert nombres(in_stock="false") == ["Notebook agotado", "Notebook con stock"]


def test_orden_mas_tiendas():
    with TestingSession() as db:
        tienda_a, tienda_b = Store(name="Tienda A", domain="a.cl"), Store(name="Tienda B", domain="b.cl")
        en_dos, en_una = Product(name="Monitor en dos tiendas"), Product(name="Monitor en una tienda")
        db.add_all([
            tienda_a, tienda_b, en_dos, en_una,
            StoreOffer(product=en_dos, store=tienda_a, price=200000, currency="CLP", url="https://a.cl/1"),
            StoreOffer(product=en_dos, store=tienda_b, price=210000, currency="CLP", url="https://b.cl/1"),
            StoreOffer(product=en_una, store=tienda_a, price=100000, currency="CLP", url="https://a.cl/2"),
        ])
        db.commit()
    respuesta = client.get("/api/v1/products", params={"query": "Monitor", "sort": "stores"})
    assert respuesta.status_code == 200
    assert [p["name"] for p in respuesta.json()["items"]] == ["Monitor en dos tiendas", "Monitor en una tienda"]
