"""Engine, sessão e inicialização do PostgreSQL."""

from __future__ import annotations

from collections.abc import Generator
from contextlib import contextmanager

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.db.base import Base

_engine: Engine | None = None
_SessionLocal: sessionmaker[Session] | None = None
_schema_ready: bool = False


def get_database_url() -> str:
    """Retorna DATABASE_URL normalizada para SQLAlchemy + psycopg."""
    settings = get_settings()
    url = (settings.database_url or "").strip()
    if not url:
        raise RuntimeError(
            "DATABASE_URL não configurada. Defina no arquivo .env, por exemplo:\n"
            "DATABASE_URL=postgresql+psycopg://postgres:SUA_SENHA@localhost:5433/cadastro_servidores\n"
            "Dica: execute configurar_postgres.bat na pasta do projeto."
        )
    if url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+psycopg://", 1)
    elif url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql+psycopg://", 1)
    return url


def get_engine() -> Engine:
    global _engine, _SessionLocal
    if _engine is None:
        url = get_database_url()
        settings = get_settings()
        # Pooler de transação do Supabase não combina bem com prepared statements.
        connect_args: dict = {"connect_timeout": 8}
        if "supabase.com" in url or "pooler.supabase" in url:
            connect_args["prepare_threshold"] = None
        # Nuvem Oregon↔Brasil: pool pequeno + recycle; pre_ping soma 1 RTT por checkout.
        if settings.is_cloud_runtime:
            _engine = create_engine(
                url,
                pool_pre_ping=False,
                pool_size=2,
                max_overflow=3,
                pool_recycle=280,
                pool_timeout=30,
                connect_args=connect_args,
            )
        else:
            _engine = create_engine(
                url,
                pool_pre_ping=True,
                pool_size=5,
                max_overflow=10,
                connect_args=connect_args,
            )
        _SessionLocal = sessionmaker(bind=_engine, autoflush=False, autocommit=False)
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    get_engine()
    assert _SessionLocal is not None
    return _SessionLocal


def ensure_schema() -> None:
    """Garante que as tabelas existam antes de qualquer operação."""
    global _schema_ready
    if _schema_ready:
        return
    init_db()


def get_session() -> Session:
    """Abre uma nova sessão (caller deve fechar ou usar session_scope)."""
    ensure_schema()
    return get_session_factory()()


@contextmanager
def session_scope() -> Generator[Session, None, None]:
    """Sessão com commit/rollback automático."""
    session = get_session()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def init_db() -> None:
    """Cria tabelas se não existirem e aplica migrações leves."""
    global _schema_ready
    # Importa modelos para registrar no metadata
    from app.db import models  # noqa: F401
    from app.db.migrate_estoque import migrate_estoque_schema
    from app.db.migrate_integridade import migrate_integridade_schema
    from app.db.migrate_pedagogico import migrate_pedagogico_schema

    engine = get_engine()
    Base.metadata.create_all(bind=engine)
    migrate_estoque_schema()
    migrate_integridade_schema()
    migrate_pedagogico_schema()
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
        conn.commit()
    _schema_ready = True


def reset_engine() -> None:
    """Fecha engine (útil em testes)."""
    global _engine, _SessionLocal, _schema_ready
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _SessionLocal = None
    _schema_ready = False
