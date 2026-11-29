"""Enlace de los productos del catálogo con su id de SoloTodo (importación del catálogo general).

Bases ya creadas con ``create_all`` pueden tener la tabla: por eso se crea solo si falta.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261129_01_solotodo_products"
down_revision = "20261123_01_cuentas_pc_trazas"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if sa.inspect(op.get_bind()).has_table("solotodo_products"):
        return
    op.create_table(
        "solotodo_products",
        sa.Column("solotodo_id", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column("solotodo_category_id", sa.Integer(), nullable=False),
        sa.Column("imported_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rank", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("solotodo_id"),
    )
    op.create_index(op.f("ix_solotodo_products_product_id"), "solotodo_products", ["product_id"], unique=True)
    op.create_index(op.f("ix_solotodo_products_solotodo_category_id"), "solotodo_products", ["solotodo_category_id"], unique=False)
    op.create_index(op.f("ix_solotodo_products_checked_at"), "solotodo_products", ["checked_at"], unique=False)
    op.create_index(op.f("ix_solotodo_products_rank"), "solotodo_products", ["rank"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_solotodo_products_rank"), table_name="solotodo_products")
    op.drop_index(op.f("ix_solotodo_products_checked_at"), table_name="solotodo_products")
    op.drop_index(op.f("ix_solotodo_products_solotodo_category_id"), table_name="solotodo_products")
    op.drop_index(op.f("ix_solotodo_products_product_id"), table_name="solotodo_products")
    op.drop_table("solotodo_products")
