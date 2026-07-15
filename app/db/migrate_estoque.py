"""Migrações incrementais do módulo Estoque (ADD COLUMN IF NOT EXISTS)."""

from __future__ import annotations

from sqlalchemy import text

from app.db.session import get_engine


_PRODUTO_COLS = (
    ("descricao", "TEXT"),
    ("codigo_barras", "VARCHAR(64)"),
    ("categoria_id", "VARCHAR(64)"),
    ("tipo_item", "VARCHAR(32) NOT NULL DEFAULT 'consumo'"),
    ("unidade_medida", "VARCHAR(32) NOT NULL DEFAULT 'Unidade'"),
    ("estoque_maximo", "INTEGER NOT NULL DEFAULT 0"),
    ("localizacao_fisica", "VARCHAR(255)"),
    ("lote", "VARCHAR(64)"),
    ("data_validade", "DATE"),
    ("data_fabricacao", "DATE"),
    ("fornecedor_id", "VARCHAR(64)"),
    ("origem_recurso", "VARCHAR(64)"),
    ("usuario_cadastro", "VARCHAR(64)"),
    ("usuario_alteracao", "VARCHAR(64)"),
)

_MOVIMENTO_COLS = (
    ("numero_nota_fiscal", "VARCHAR(64)"),
    ("motivo", "VARCHAR(128)"),
)


def migrate_estoque_schema() -> None:
    """Garante colunas novas em tabelas já existentes (create_all não altera)."""
    engine = get_engine()
    with engine.begin() as conn:
        for col, ddl in _PRODUTO_COLS:
            conn.execute(
                text(
                    f"ALTER TABLE estoque_produtos "
                    f"ADD COLUMN IF NOT EXISTS {col} {ddl}"
                )
            )
        for col, ddl in _MOVIMENTO_COLS:
            conn.execute(
                text(
                    f"ALTER TABLE estoque_movimentos "
                    f"ADD COLUMN IF NOT EXISTS {col} {ddl}"
                )
            )
        conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_estoque_produtos_codigo_barras "
                "ON estoque_produtos (codigo_barras)"
            )
        )
        conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_estoque_produtos_categoria_id "
                "ON estoque_produtos (categoria_id)"
            )
        )
        conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_estoque_produtos_tipo_item "
                "ON estoque_produtos (tipo_item)"
            )
        )
