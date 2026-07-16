"""Migrações incrementais: CPF único, soft-delete em módulos auxiliares."""

from __future__ import annotations

from sqlalchemy import text

from app.db.session import get_engine


def migrate_integridade_schema() -> None:
    """Aplica colunas/índices de integridade sem Alembic."""
    engine = get_engine()
    with engine.begin() as conn:
        conn.execute(
            text(
                "ALTER TABLE servidores "
                "ADD COLUMN IF NOT EXISTS cpf_digitos VARCHAR(11)"
            )
        )
        conn.execute(
            text(
                "UPDATE servidores SET cpf_digitos = regexp_replace(COALESCE(cpf, ''), '[^0-9]', '', 'g') "
                "WHERE cpf IS NOT NULL AND (cpf_digitos IS NULL OR cpf_digitos = '')"
            )
        )
        conn.execute(
            text(
                "UPDATE servidores SET cpf_digitos = NULL "
                "WHERE cpf_digitos IS NOT NULL AND cpf_digitos = ''"
            )
        )
        conn.execute(
            text(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_servidores_cpf_digitos_ativo "
                "ON servidores (cpf_digitos) "
                "WHERE ativo IS TRUE AND cpf_digitos IS NOT NULL AND length(cpf_digitos) = 11"
            )
        )

        for table in (
            "protocolo_sei",
            "pedagogico_turmas",
            "pedagogico_disciplinas",
            "pedagogico_atribuicoes",
            "banco_horas_contas",
            "banco_horas_movimentos",
        ):
            conn.execute(
                text(
                    f"ALTER TABLE {table} "
                    f"ADD COLUMN IF NOT EXISTS ativo BOOLEAN NOT NULL DEFAULT TRUE"
                )
            )
            conn.execute(
                text(
                    f"CREATE INDEX IF NOT EXISTS ix_{table}_ativo ON {table} (ativo)"
                )
            )
