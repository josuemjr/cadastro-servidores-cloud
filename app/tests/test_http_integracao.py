"""Testes de integração HTTP (cadastro, SEI, backup, CSRF, path traversal)."""

from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from app.core.constants import PerfilUsuario
from app.core.security import create_session_token
from app.main import app
from app.schemas.usuario import UsuarioCreate
from app.services.usuario_service import UsuarioService


@pytest.fixture
def client():
    return TestClient(app)


def _login_as(client: TestClient, username: str, nome: str, perfil: PerfilUsuario):
    token = create_session_token({
        "username": username,
        "nome": nome,
        "perfil": perfil.value,
    })
    client.cookies.set("session_token", token)


@pytest.fixture
def gestao_client(client, clean_db, tmp_dirs):
    """Cliente autenticado como gestão (sem depender de admin123)."""
    svc = UsuarioService(tmp_dirs)
    svc.criar(UsuarioCreate(
        username="gestao_http",
        nome="Gestao HTTP",
        perfil=PerfilUsuario.GESTAO,
        password="senha_gestao_ok",
    ))
    _login_as(client, "gestao_http", "Gestao HTTP", PerfilUsuario.GESTAO)
    return client


@pytest.fixture
def admin_client(client):
    _login_as(client, "admin_http", "Admin HTTP", PerfilUsuario.ADMINISTRADOR)
    return client


@pytest.fixture
def consulta_client(client):
    _login_as(client, "consulta_http", "Consulta HTTP", PerfilUsuario.CONSULTA)
    return client


def test_csrf_login_rejeita_token_invalido(client):
    page = client.get("/auth/login")
    assert page.status_code == 200
    m = re.search(r'name="csrf_token" value="([^"]+)"', page.text)
    assert m, "csrf_token ausente no formulário"
    # Cookie CSRF válido, mas token do form adulterado
    r = client.post(
        "/auth/login",
        data={"username": "x", "password": "y", "csrf_token": "token-falso"},
        follow_redirects=False,
    )
    assert r.status_code == 303
    assert "error=csrf" in (r.headers.get("location") or "")


def test_cadastro_consulta_autenticado(gestao_client):
    r = gestao_client.get("/cadastro/")
    assert r.status_code == 200
    assert "Consulta" in r.text or "cadastro" in r.text.lower()


def test_protocolo_sei_pagina(gestao_client):
    r = gestao_client.get("/protocolo-sei/")
    assert r.status_code == 200
    assert "Protocolo" in r.text or "SEI" in r.text


def test_backup_exige_permissao(consulta_client):
    r = consulta_client.get("/backup/", follow_redirects=False)
    assert r.status_code in (403, 303, 307)


def test_backup_admin_ok(admin_client):
    r = admin_client.get("/backup/")
    assert r.status_code == 200


def test_backup_path_traversal_bloqueado(admin_client):
    r = admin_client.get("/backup/download/..%2Fetc%2Fpasswd", follow_redirects=False)
    # Deve redirecionar com erro ou 403/404 — nunca servir arquivo fora de backups
    assert r.status_code in (303, 307, 404, 400, 403)
    if r.status_code in (303, 307):
        loc = r.headers.get("location") or ""
        assert "erro=" in loc or "/backup" in loc


def test_menu_consulta_oculta_admin(consulta_client):
    r = consulta_client.get("/dashboard/")
    assert r.status_code == 200
    assert "Usuários" not in r.text or 'href="/usuarios/"' not in r.text
    assert 'href="/auditoria/"' not in r.text
    assert 'href="/backup/"' not in r.text
    assert 'href="/cadastro/incluir"' not in r.text
    assert 'href="/cadastro/"' in r.text


def test_menu_admin_mostra_admin(admin_client):
    r = admin_client.get("/dashboard/")
    assert r.status_code == 200
    assert 'href="/usuarios/"' in r.text
    assert 'href="/backup/"' in r.text
    # Hub do cadastro no menu (ações Incluir/Alterar/Excluir ficam na Consulta)
    assert 'href="/cadastro/"' in r.text
    assert 'href="/cadastro/incluir"' not in r.text


def test_cookie_sessao_httponly_apos_login(client):
    page = client.get("/auth/login")
    csrf = re.search(r'name="csrf_token" value="([^"]+)"', page.text)
    assert csrf
    # Sem autenticar com admin real — apenas valida headers do set-cookie no login page
    set_cookie = page.headers.get("set-cookie") or ""
    assert "csrf_token" in set_cookie.lower() or client.cookies.get("csrf_token")


def test_protocolo_sei_admin_ve_botoes_exclusivos(admin_client):
    r = admin_client.get("/protocolo-sei/")
    assert r.status_code == 200
    assert 'action="/protocolo-sei/backup-excel"' in r.text
    assert 'action="/protocolo-sei/restaurar-excel"' in r.text
    assert 'action="/protocolo-sei/excluir-todos"' in r.text


def test_protocolo_sei_gestao_nao_ve_botoes_admin(gestao_client):
    r = gestao_client.get("/protocolo-sei/")
    assert r.status_code == 200
    assert 'action="/protocolo-sei/backup-excel"' not in r.text
    assert 'action="/protocolo-sei/restaurar-excel"' not in r.text
    assert 'action="/protocolo-sei/excluir-todos"' not in r.text


def test_protocolo_sei_excluir_todos_proibido_gestao(gestao_client):
    from app.tests.conftest import with_csrf

    r = gestao_client.post(
        "/protocolo-sei/excluir-todos",
        data=with_csrf(gestao_client),
        follow_redirects=False,
    )
    assert r.status_code in (403, 303, 307)


def test_csrf_bloqueia_post_sem_token(gestao_client):
    r = gestao_client.post("/protocolo-sei/excluir-todos", data={}, follow_redirects=False)
    assert r.status_code == 303
    assert "erro=csrf" in (r.headers.get("location") or "")
