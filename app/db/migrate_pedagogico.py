"""Migrações incrementais do módulo Pedagógico."""

from __future__ import annotations

from sqlalchemy import text

from app.db.session import get_engine

# Espelha DISCIPLINAS_PADRAO do serviço (evita import circular com session).
_DISCIPLINAS_SEED = (
    "Classe",
    "Educação Física",
    "Arte",
    "Língua Inglesa",
    "Sala de Recurso: DI",
    "Sala de Recurso: TEA",
)


def migrate_pedagogico_schema() -> None:
    """Garante coluna padrao em pedagogico_disciplinas e preenche legados."""
    engine = get_engine()
    with engine.begin() as conn:
        ja_existe = conn.execute(
            text(
                "SELECT 1 FROM information_schema.columns "
                "WHERE table_schema = 'public' "
                "AND table_name = 'pedagogico_disciplinas' "
                "AND column_name = 'padrao'"
            )
        ).scalar()
        conn.execute(
            text(
                "ALTER TABLE pedagogico_disciplinas "
                "ADD COLUMN IF NOT EXISTS padrao BOOLEAN NOT NULL DEFAULT false"
            )
        )
        conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_pedagogico_disciplinas_padrao "
                "ON pedagogico_disciplinas (padrao)"
            )
        )
        # Backfill apenas na criação da coluna — não sobrescreve escolhas do usuário.
        if ja_existe:
            return
        placeholders = ", ".join(f":n{i}" for i in range(len(_DISCIPLINAS_SEED)))
        params = {f"n{i}": nome for i, nome in enumerate(_DISCIPLINAS_SEED)}
        conn.execute(
            text(
                f"UPDATE pedagogico_disciplinas SET padrao = true "
                f"WHERE nome IN ({placeholders})"
            ),
            params,
        )
