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
    # Garante SECRET_KEY válida nos testes (validator rejeita default em DEBUG=false)
    os.environ.setdefault(
        "SECRET_KEY",
        "test-secret-key-at-least-32-characters-long!!",
    )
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
    import app.services.contagem_regras_service as cr
    import app.services.contagem_tempo_service as ct

    srv._servidor_service = None
    lista._lista_service = None
    lista._LISTA_CACHE.clear()
    lista._LISTA_FORM_CACHE.clear()
    sei._svc = None
    pf._svc = None
    pf._PF_CACHE.clear()
    vf._svc = None
    vf._VF_CACHE.clear()
    ct._svc = None
    cr._svc = None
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
    """Trunca tabelas de dados, reinsere seeds e reinicia singletons.

    Segurança: só roda em banco de teste explícito (TEST_DATABASE_URL) ou
    URL local contendo '_test' / 'localhost'/'127.0.0.1'. Nunca no Supabase/produção.
    """
    from app.core.config import get_settings
    from app.db.base import Base
    from app.db.bootstrap import bootstrap_database
    from app.db.session import get_engine

    settings = get_settings()
    url = (settings.database_url or os.environ.get("DATABASE_URL") or "").lower()
    test_url = (os.environ.get("TEST_DATABASE_URL") or "").lower()
    permitido = bool(test_url) or ("_test" in url) or (
        ("localhost" in url or "127.0.0.1" in url) and "supabase" not in url
    )
    if "supabase.com" in url or "onrender.com" in url or not permitido:
        pytest.skip(
            "clean_db bloqueado: DATABASE_URL parece produção/Supabase. "
            "Defina TEST_DATABASE_URL apontando para um banco de teste isolado."
        )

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
    from types import SimpleNamespace

    from app.core.config import get_settings

    data_path = tmp_path / "data"
    backups_path = tmp_path / "backups"
    data_path.mkdir()
    backups_path.mkdir()
    base = get_settings()

    mock = SimpleNamespace(
        data_dir=data_path,
        backups_dir=backups_path,
        backup_retention_days=getattr(base, "backup_retention_days", 90),
        excel_path=tmp_path / "x.xlsx",
        protocolo_sei_excel_path=tmp_path / "Protocolo SEI.xlsx",
        database_url=base.database_url,
        is_cloud_runtime=False,
        secret_key=getattr(base, "secret_key", "test-secret-key-at-least-32-characters-long!!"),
        debug=getattr(base, "debug", True),
    )
    for target in (
        "app.services.backup_service.get_settings",
        "app.services.servidor_service.get_settings",
        "app.services.lista_service.get_settings",
        "app.services.usuario_service.get_settings",
        "app.services.pedagogico_service.get_settings",
        "app.services.protocolo_sei_service.get_settings",
        "app.services.prontuario_funcional_service.get_settings",
        "app.services.vantagens_funcionais_service.get_settings",
        "app.services.contagem_tempo_service.get_settings",
        "app.services.banco_horas_service.get_settings",
        "app.services.auditoria_service.get_settings",
        "app.services.excel_service.get_settings",
    ):
        monkeypatch.setattr(target, lambda: mock)
    return mock


def csrf_token_for(client) -> str:
    """Garante cookie CSRF e retorna o token para incluir em POSTs de teste."""
    from app.core.security import generate_csrf_token

    token = client.cookies.get("csrf_token")
    if not token:
        client.get("/health")
        token = client.cookies.get("csrf_token")
    if not token:
        token = generate_csrf_token()
        client.cookies.set("csrf_token", token)
    return token


def with_csrf(client, data: dict | None = None) -> dict:
    payload = dict(data or {})
    payload["csrf_token"] = csrf_token_for(client)
    return payload
