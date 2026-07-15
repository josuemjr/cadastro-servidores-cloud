"""Testes de acesso por perfil."""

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


@pytest.fixture
def consulta_user(clean_db, tmp_dirs):
    svc = UsuarioService(tmp_dirs)
    svc.criar(UsuarioCreate(
        username="consulta_test",
        nome="Usuario Consulta",
        perfil=PerfilUsuario.CONSULTA,
        password="senha123",
    ))
    return svc


def _login_as(client, username: str, nome: str, perfil: PerfilUsuario):
    token = create_session_token({
        "username": username,
        "nome": nome,
        "perfil": perfil.value,
    })
    client.cookies.set("session_token", token)


def test_consulta_ve_mensagem_em_incluir(client, consulta_user):
    _login_as(client, "consulta_test", "Usuario Consulta", PerfilUsuario.CONSULTA)
    response = client.get("/cadastro/incluir")
    assert response.status_code == 200
    assert "somente para consulta" in response.text.lower()


def test_consulta_ve_mensagem_em_alterar(client, consulta_user):
    _login_as(client, "consulta_test", "Usuario Consulta", PerfilUsuario.CONSULTA)
    response = client.get("/cadastro/alterar")
    assert response.status_code == 200
    assert "somente para consulta" in response.text.lower()


def test_consulta_ve_mensagem_em_excluir(client, consulta_user):
    _login_as(client, "consulta_test", "Usuario Consulta", PerfilUsuario.CONSULTA)
    response = client.get("/cadastro/excluir")
    assert response.status_code == 200
    assert "somente para consulta" in response.text.lower()


def test_consulta_menu_sem_inclusao_nem_admin(client, consulta_user):
    _login_as(client, "consulta_test", "Usuario Consulta", PerfilUsuario.CONSULTA)
    response = client.get("/dashboard/")
    assert response.status_code == 200
    assert 'href="/cadastro/incluir"' not in response.text
    assert 'href="/cadastro/"' in response.text
    assert 'href="/usuarios/"' not in response.text
    assert 'href="/backup/"' not in response.text


def test_hub_cadastro_mostra_acoes_para_admin(client):
    _login_as(client, "admin_hub", "Admin Hub", PerfilUsuario.ADMINISTRADOR)
    r = client.get("/cadastro/")
    assert r.status_code == 200
    assert 'href="/cadastro/incluir"' in r.text
    assert 'href="/cadastro/alterar"' in r.text
    assert 'href="/cadastro/excluir"' in r.text
