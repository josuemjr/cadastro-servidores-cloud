"""Fixtures compartilhadas — testes exigem PostgreSQL.

Defina DATABASE_URL ou TEST_DATABASE_URL no ambiente / .env, por exemplo:
  DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5432/cadastro_servidores_test
"""

from __future__ import annotations

import os

import pytest
from sqlalchemy import text

# Preferir URL de teste isolada
if os.environ.get("TEST_DATABASE_URL") and not os.environ.get("DATABASE_URL"):
    os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]


def pytest_configure(config):
    from app.core.config import get_settings

    get_settings.cache_clear()
    url = (get_settings().database_url or os.environ.get("DATABASE_URL") or "").strip()
    if not url:
        pytest.exit(
            "DATABASE_URL ou TEST_DATABASE_URL é obrigatória para os testes.\n"
            "Ex.: postgresql+psycopg://postgres:postgres@localhost:5432/cadastro_servidores_test",
            returncode=1,
        )


@pytest.fixture(scope="session", autouse=True)
def _init_database():
    from app.core.config import get_settings
    from app.db.bootstrap import bootstrap_database
    from app.db.session import reset_engine

    get_settings.cache_clear()
    reset_engine()
    bootstrap_database()
    yield
    reset_engine()
    get_settings.cache_clear()


def _reset_singletons() -> None:
    import app.routers.auth as auth_r
    import app.routers.configuracoes as cfg_r
    import app.routers.pedagogico as ped_r
    import app.services.banco_horas_service as bh
    import app.services.estoque_service as est
    import app.services.lista_service as lista
    import app.services.protocolo_sei_service as sei
    import app.services.prontuario_funcional_service as pf
    import app.services.servidor_service as srv
    import app.services.vantagens_funcionais_service as vf

    srv._servidor_service = None
    lista._lista_service = None
    sei._svc = None
    pf._svc = None
    vf._svc = None
    bh._svc = None
    est._svc = None
    for svc in (
        getattr(auth_r, "usuario_service", None),
        getattr(cfg_r, "usuario_service", None),
        getattr(ped_r, "pedagogico", None),
    ):
        if svc is not None and hasattr(svc, "_seeded"):
            svc._seeded = False


@pytest.fixture
def clean_db():
    """Trunca tabelas de dados, reinsere seeds e reinicia singletons."""
    from app.db.base import Base
    from app.db.bootstrap import bootstrap_database
    from app.db.session import get_engine

    engine = get_engine()
    table_names = ", ".join(f'"{t.name}"' for t in Base.metadata.sorted_tables)
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE TABLE {table_names} RESTART IDENTITY CASCADE"))
    _reset_singletons()
    bootstrap_database()
    yield
    _reset_singletons()


@pytest.fixture
def tmp_dirs(tmp_path, monkeypatch):
    """data/backups temporários; persistência permanece no Postgres."""
    data_dir = tmp_path / "data"
    backups_dir = tmp_path / "backups"
    data_dir.mkdir()
    backups_dir.mkdir()
    from app.core.config import get_settings

    base = get_settings()

    class _S:
        data_dir = data_dir
        backups_dir = backups_dir
        backup_retention_days = getattr(base, "backup_retention_days", 90)
        excel_path = tmp_path / "x.xlsx"
        protocolo_sei_excel_path = tmp_path / "Protocolo SEI.xlsx"
        database_url = base.database_url

    mock = _S()
    for target in (
        "app.services.backup_service.get_settings",
        "app.services.servidor_service.get_settings",
        "app.services.lista_service.get_settings",
        "app.services.usuario_service.get_settings",
        "app.services.pedagogico_service.get_settings",
        "app.services.protocolo_sei_service.get_settings",
        "app.services.prontuario_funcional_service.get_settings",
        "app.services.vantagens_funcionais_service.get_settings",
        "app.services.banco_horas_service.get_settings",
        "app.services.auditoria_service.get_settings",
        "app.services.excel_service.get_settings",
    ):
        monkeypatch.setattr(target, lambda: mock)
    return mock
